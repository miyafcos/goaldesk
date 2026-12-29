"""入力欄に残っている書きかけを消す (画面の「消す」)。okuri_moto.Seki に混ぜて使う"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from mycmux_yomu import SEN, matsu, tokei
from okuri_ji import MUKOU, tsumeru
from okuri_kotoba import FURUI, HIRAITA, HIRAITERU, KAKI, Kotowari

NOKORI: dict[str, tuple[str, set[int]]] = {}     # 席 → (欄に入れたのに送れなかった文, そのときの入力の版)。次に送るときに、版が同じなら (だれも席で打っていなければ) 消す
KIETA_T: dict[str, float] = {}                   # 席 → NOKORI に入れた時刻
NOKORI_U: dict[str, tuple[str, Any]] = {}        # 席 → (NOKORI に入れた文, そのときのターミナルの番号)。番号が替わっていれば、文はもう欄に無い
NOKORI_K: dict[str, set[int]] = {}               # 席 → 確認が開いて文が残ったとき、本人がそれに 1 回のキーで答えたあとの、入力の版
ANNAI: dict[str, str] = {}                      # 席 → 空の欄に出ていた案内の字 (空白を詰めた物)。色の付かない読み方 (gamen_yomu の moji) では、案内と打った字を見分けられないので、これと比べる


class Arau:
    # Seki の側にある物
    ai: str
    nuki_ok: bool
    nama: dict[str, Any]
    han: set[int] | None
    p: str
    umare: Any
    ran: Callable[[], str | None]
    aru: Callable[[], bool]
    yomeru: Callable[..., str | None]
    yousu: Callable[[], dict[str, Any]]
    shirushi: Callable[[], tuple[str, str, str]]
    _uchi1: Callable[..., None]
    _jibun: Callable[..., bool]
    _miru: Callable[[Callable[[], Any]], Callable[[], Any]]

    def kesu(self, bun: str, han: set[int] | None = None) -> bool:
        """入れた文を、1 字ずつ消すキーで消す。欄にあるのが、その文だけのときに限る。ctrl-c は、作業まで止まる AI があるので使わない。han = 入力の版がこの中にあるときだけ消す"""
        self.han = han or self.han
        for _ in range(4):
            if matsu(lambda: 1 if self._jibun(bun) else 2 if self.ran() == "" else 0, 2) != 1:
                break
            try:
                self._uchi1("\x7f" * min(9000, len(bun) + 5), self._miru(lambda: self._jibun(bun)))
            except Kotowari:                     # 人が席で書き足した・確認が開いた
                break
            matsu(lambda: self.ran() == "" and not self.aru(), 8)
        return bool(matsu(lambda: self.ran() == "" and not self.aru(), 2))

    def _nokosu(self, w: str, wake: str = "") -> None:
        """欄に入れた文 w を控える。送れずに残っていれば、次に送るときに消す。wake = 送れなかった理由。確認が開いていれば、本人がそれに答えるキーの分だけ、版が進む"""
        NOKORI[self.p], KIETA_T[self.p], NOKORI_U[self.p] = (w, self.han or set()), time.time(), (w, self.umare)
        NOKORI_K[self.p] = {v + 1 for v in self.han or ()} if wake.startswith((HIRAITA, HIRAITERU)) else set()

    def kaki(self) -> list[str]:
        """欄に残っている書きかけの [字, 印]。印は、消すときに、本人が見た物のままかを確かめるのに使う"""
        n = self.yousu()["input_revision"]
        a, _, w = self.shirushi()
        return [w, f"{a}.{n}"]

    def _mieru(self) -> tuple[str | None, str]:
        """欄に見えている字と、隠れている行の数の表示。欄が空なら ("", "")"""
        r = self.ran()
        n = next((w for x in reversed(self.nama["lines"]) if "more" in (w := "".join(y[2] for y in x)) and SEN.match(w)), "")
        return ("", "") if r == "" and not self.aru() else (r, n or "字")

    def _shizumaru(self) -> None:
        """欄が空になるか、欄の字が変わり終わるまで待つ"""
        t = k = tokei()
        mae: tuple[str | None, str] = ("", "")
        while (x := self._mieru()) != ("", "") and tokei() - k < .8 and tokei() - t < 40:
            if x != mae:
                mae, k = x, tokei()
            time.sleep(.15)

    def arau(self, mi: str, mode: Callable[[], Any]) -> None:
        """欄の書きかけを全部消す。mi = 本人が見て「消す」を押した書きかけの印。そのあとに席で何か打たれていれば、消さない。mode = 字を消せる入力モードにする (書くのは uchi だけ)"""
        a, _, n = mi.partition(".")
        v, r = self.yousu()["input_revision"], self.yomeru(2)
        if r is None:
            raise Kotowari(self.nai())
        if r and (self.shirushi()[0] != a or str(v) != n):
            raise Kotowari("セッションの入力欄が、見ていたときから変わっている。いまは「{}」", ka=self.kaki())
        self.han = {v}
        self.nuki_ok = self.ai != "agy"         # 画面側だけが古い席でも、書きかけを消せるようにする (文を送るときと同じ条件)。送るキーは押さない
        mode()
        yoi: Callable[[], Any] | None = self._miru(lambda: self.shirushi()[0] == a)
        semai = self.nama["mienai"]              # 欄の字が「…」に縮められていて、減ったかが見えない
        for _ in range(12 if semai else 60):
            r = self._mieru()
            if r == ("", ""):
                break
            k = 1000 if semai else min(400, len(r[0] or "") + 5)      # 多く送ると、席がさばき終わるまで、次に打つ字が出ない
            try:                                 # カーソルの前を消す。消すキーだけの字は、ほかの文が Enter を待っている間も、mycmux に断られない
                self._uchi1("\x7f" * k, yoi)
                yoi = None                       # 2 回目からは、欄の字は自分が消した分だけ変わる。人が席で打つと版が変わるので、uchi が断る
                if not matsu(lambda: self._mieru() != r, 2):      # noqa: B023  変わらないのは、カーソルが頭にあるから。後ろを消す
                    self._uchi1(MUKOU * k)
                    self._uchi1("\x7f")          # 後ろを消すキーは「Enter を待っている文」とみなされる。消すキーを 1 回押すと、次の文が断られない
            except Kotowari as e:
                if e.w == HIRAITA:
                    raise Kotowari("セッションで確認か質問が開いた", e.aya) from e
                if e.w == FURUI:                 # 何回押しても消せない。消し方を伝える
                    raise
                break
            if not matsu(lambda: self._mieru() != r, 2 if semai else 12):      # noqa: B023  この行の中で呼ばれる
                if semai:
                    continue
                if self.nama.get("moji") and r[0]:       # 色を読めない間に見えていた字が、消すキーで変わらない。打った字ではなく、案内
                    ANNAI[self.p] = tsumeru(r[0])
                break
            self._shizumaru()
        if self._mieru() != ("", ""):
            raise Kotowari(self.nai()) if self.ran() is None else Kotowari("消しきれていない。セッションの入力欄は、いまは「{}」", ka=self.kaki())
        NOKORI.pop(self.p, None)
