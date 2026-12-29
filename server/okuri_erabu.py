"""席に開いた一覧から選ぶ・閉じる (okuri_moto.py の Seki に混ぜて使う)"""
from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from typing import Any

from mycmux_yomu import matsu
from okuri_kotoba import HIRAITA, TOI_KAWATTA, Kotowari

OKURE = 2.5                                      # 席の画面は、混んでいると遅れて映る。質問が替わったりしたあとは、これだけ待ってから見る
HOOK = 10                                        # 自分が開いた確認が閉じたあと、その確認の通知の hook が mycmux に届くまでの秒 (12/28 に測って 0.3 秒。混んでいるときのために長くしてある)
JIBUN: dict[str, tuple[float, float]] = {}       # 席 → モデルを替えていた時刻の (初め, 終わり)。この間に、自分が確認を開いている
JIBUN_JI: dict[str, tuple[Any, int] | None] = {}      # 席 → 最後に書いたのが、自分の字 (Enter でなく) なら、そのあとの (ターミナルの番号, 入力の版)
SUMI: dict[str, str] = {}                        # 席 → 自分が開いた確認に付いた番号で、もう閉じていると確かめた物


def hiraite(st: dict[str, Any]) -> str:
    """席で開いている確認か質問の番号。無ければ ""。「終わった」「失敗」「枠の上限」の印は、答えを待っている物ではない"""
    a = st["view"].get("attention") or {}
    return str(a.get("attention_id") or "?") if a.get("kind") in ("input", "approval") else ""


def tsuita(st: dict[str, Any]) -> float:
    """その番号が付いた時刻。分からなければ 0"""
    return float((st["view"].get("attention") or {}).get("state_since") or 0) / 1000


class Erabu:
    p: str
    att: str | None
    deteru: Callable[[], Any] | None
    _uchi1: Callable[..., None]
    yousu: Callable[[], dict[str, Any]]
    yomeru: Callable[[], Any]

    def ugokasu(self, ima: Callable[[], int], saki: int, ue: str = "up", shita: str = "down", kai: int = 40) -> None:
        """選んでいる行を saki まで動かす。1 つ動くたびに画面で確かめる"""
        for _ in range(kai):
            n = (matsu(lambda: (x := ima()) >= 0 and (x,), 2) or (-1,))[0]
            if n < 0:
                raise Kotowari("ターミナルの一覧を読み取れなかった")
            if n == saki:
                return
            if not self.susumu(shita if saki > n else ue, ima):
                break
        raise Kotowari("ターミナルの一覧で、選びたい行まで動けなかった")

    def susumu(self, key: str, ima: Callable[[], Any], byou: float = 12) -> bool:
        """キーを 1 回押して、選んでいる所 (ima) が変わるまで待つ。変わらないうちにもう一度押すと、混んでいるときは、あとから 2 つ動いてしまう"""
        mae = (matsu(lambda: (x := ima()) not in (-1, "", None) and (x,), 1) or (None,))[0]
        self._uchi1(key=key)
        return bool(matsu(lambda: (x := ima()) != mae and x not in (-1, "", None), byou))

    def hikae_kesu(self, yoi: Callable[[], Any]) -> None:
        """mycmux (0.91.5 から) は、一覧で押した s や、字で書いた送るキーも「Enter を待っている文」として、70 秒覚える。その間は次の文を断り、セッションの状態が変われば Enter も断る。
        消すキーを 1 つ書くと忘れる。空の欄 (か、一覧・確認) で打つので、何も消えない"""
        with contextlib.suppress(Kotowari, RuntimeError):
            self._uchi1("\x7f", yoi)

    def jibun_no(self, deteru: Callable[[], Any], key: str) -> None:
        """自分が開いた確認か一覧 (deteru) に、キーを 1 回押す。Claude Code は、モデルを替えてよいかを聞くときにも通知の hook を動かすので、mycmux は、その確認に番号を付ける。
        番号が付いていれば、付いてから OKURE 秒たっても、画面に自分の物が出たままなのを見てから押す。AI の確認に替わったのに、前の画面が遅れて映っていることがある"""
        mae = self.att
        try:
            for i in range(4):                   # 見てから押すまでの間に、番号が付いたか、付け替わった
                for _ in range(20):
                    self.att = hiraite(st := self.yousu())
                    if not self.att or (nokori := tsuita(st) + OKURE - time.time()) <= 0:
                        break
                    time.sleep(min(nokori + .05, .5))
                try:
                    return self._uchi1("", deteru, key)
                except Kotowari as e:
                    if e.wakaranai or i == 3 or e.w not in (HIRAITA, TOI_KAWATTA):
                        raise
        finally:
            self.att = mae

    def ichiran_no(self, st: dict[str, Any]) -> bool:
        """自分が開いた一覧か確認 (deteru) が、まだ画面に出ているか。出ていれば、番号が付いていても、押したキーは自分の物に入る。AI の許可・質問が画面に出るのは、閉じたあと (2.1.358)。
        mycmux (0.91.5 から) は、読まれるのを待っている文があると、人が開いた一覧にも番号を付ける。前の画面が遅れて映っていることがあるので、番号が付いてから OKURE 秒たっても出たままなのを見る"""
        if not self.deteru:
            return False
        time.sleep(min(OKURE, max(0, (tsuita(st) or time.time()) + OKURE - time.time())))
        return bool(matsu(self.deteru, 1))

    def jibun_sumi(self, n: str, st: dict[str, Any]) -> bool:
        """番号 n が、自分が開いて、もう閉じた確認に付いた物か。確認が閉じたあとに hook が届くと、次の文が渡るまで番号が残る。
        AI の確認なら入力欄は出ていないので、OKURE 秒たってから 1 秒の間、入力欄が出たままなのを見て決める"""
        a, z = JIBUN.get(self.p, (9e15, 0))
        if n == "?" or not a < (t := tsuita(st)) < z + HOOK:
            return False
        time.sleep(max(0, t + OKURE - time.time()))
        if self.yomeru() is None or matsu(lambda: self.yomeru() is None, 1):
            return False
        SUMI[self.p] = n
        return True

    def tojiru(self, deteru: Callable[[], Any]) -> None:
        """自分が開いた一覧か確認 (deteru) を、何も変えずに閉じる。画面に出ているのが自分の物でなければ、押さない"""
        with contextlib.suppress(Kotowari, RuntimeError):      # 閉じられなくても、閉じる前の失敗の理由を出す
            toi = False
            for _ in range(3):
                if not (x := matsu(deteru, 1)):
                    return
                toi |= x is True                 # 「替えてよいか」の確認には、番号が付く
                (self.jibun_no if toi else lambda d, k: self._uchi1("", d, k))(deteru, "esc")
                matsu(lambda: deteru() != x, 12)      # noqa: B023  画面に出る前にもう一度押すと、作業を止めてしまう
