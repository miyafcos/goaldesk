"""画面から届いた頼みの番号 (ban) と、その結果。同じ番号の頼みは、2 回動かさない。

画面は、返事が来なければ、同じ番号で頼み直す。サーバーを起動し直しても覚えているように、番号と結果をファイルにも残す。
起動し直している間に押した頼みは、新しいサーバーが初めて受ける。前のサーバーが動かし終えた頼みは、その結果を返す。どちらでも、動くのは 1 回だけ。
書いた言葉・入力欄の書きかけ・ターミナルの画面の中身は残さない。
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

KAZU = 500                                       # 覚えておく数
NOKOSU = {"ok", "wakaranai", "w", "id", "pty", "mada", "mane", "hajimete", "yame", "keshita"}      # 起動し直したあとに、もう一度返す分
HABUKU = {"aya", "keika", "ka", "g", "modoshi", "mae"}      # 残さなくても、結果は伝わる分。ka と modoshi は入力欄の字、g は画面の中身
KIETA = {"ok": False, "wakaranai": 1, "w": "途中でサーバーが再起動した"}
NAKATTA = {"ok": False, "w": "サーバーに届かなかった"}
WASURETA = {"ok": False, "wakaranai": 1, "w": "サーバーに記録が残っていない"}


@dataclass(eq=False)
class Tanomi:
    t: float                                     # 受けた時刻
    r: dict[str, Any] | None = None              # 結果
    sumi: threading.Event = field(default_factory=threading.Event)      # 終わった合図


def riyuu(r: dict[str, Any]) -> str:
    """結果の理由。入力欄の書きかけの字は出さない"""
    return "セッションの入力欄に書きかけがある" if r.get("ka") else str(r.get("w") or "")


class Uketsuke:
    def __init__(self) -> None:
        self.d: dict[str, Tanomi] = {}
        self.jou = threading.Lock()
        self.tochuu: set[int] = set()            # 動かしている途中の頼み
        self.owari = threading.Event()           # 止まる前。新しい頼みは受けない
        self.kara = time.time()                  # この時刻よりあとに押した頼みは、受けていれば必ず覚えている
        self.p: Path | None = None               # 番号と結果を残すファイル
        self.f: IO[str] | None = None
        self.tamari: list[str] = []              # まだファイルに書けていない行
        self.yomenai = 0.0                       # 前のサーバーの控えを読めなかったときの、起動した時刻

    def hiraku(self, p: Path) -> None:
        """前のサーバーが残した分を読み戻し、続きを残せるようにする。結果の無い頼みは、動かしている途中でサーバーが止まった物。
        ほかのプログラム (バックアップやウイルスの検査) が開いていると、読むことも置き換えることもできないことがある。読めるまで 5 秒待ち、置き換えられなければ、前の中身のうしろに足す"""
        self.p, l, aya = p, None, None
        for _ in range(20):
            try:
                l = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.exists() else []
                break
            except OSError as e:
                aya = e
                time.sleep(.25)
        if l is None:
            print("頼みの番号のファイルを読めなかった", aya, flush=True)
            self.yomenai = self.kara
        for ln in l or ():
            try:
                o = json.loads(ln)
                if "b" not in o:
                    self.kara = float(o["kara"])
                elif "r" in o:
                    self.d[o["b"]].r = o["r"]
                else:
                    self.d[o["b"]] = Tanomi(float(o["t"]))
            except (ValueError, KeyError, TypeError):      # 書いている途中で落ちた行
                continue
        for y in self.d.values():
            y.r = y.r or dict(KIETA)
            y.sumi.set()
        self._herasu()
        try:
            q = p.with_suffix(".tmp")
            if l is None:
                raise OSError("前の中身を読めていないので、置き換えない")
            q.write_text(self._gyou(kara=self.kara) + "".join(self._gyou(b=b, t=y.t) + self._gyou(b=b, r=y.r) for b, y in self.d.items()), encoding="utf-8")      # ponytail: 縮めるのは起動したときだけ。1 件 200 バイトほどなので、起動したままで 1 か月使っても数 MB
            q.replace(p)
        except OSError as e:
            print("頼みの番号のファイルを縮められなかった。うしろに足していく", e, flush=True)
            self.tamari.append("\n")              # 前の中身が、行の途中で終わっているかもしれない
        self._akeru()

    def _akeru(self) -> bool:
        """ファイルを開いておく。開けなければ、次に残すときにもう一度開く。その間も、頼みは動かす"""
        try:
            self.f = self.f or (open(self.p, "a", encoding="utf-8") if self.p else None)      # noqa: SIM115  サーバーが止まるまで開いておく
        except OSError as e:
            print("頼みの番号のファイルを開けなかった", e, flush=True)
        return bool(self.f)

    @staticmethod
    def _gyou(**o: Any) -> str:
        return json.dumps(o, ensure_ascii=False) + "\n"

    def _nokosu(self, **o: Any) -> None:
        if not (self.p and o["b"]):
            return
        self.tamari.append(self._gyou(**o))
        if self._akeru():
            try:
                self.f.write("".join(self.tamari))      # type: ignore[union-attr]
                self.f.flush()                   # type: ignore[union-attr]
                self.tamari.clear()
            except OSError as e:
                print("頼みの番号を残せなかった", e, flush=True)

    def _herasu(self) -> None:
        """古い物から忘れる。動かしている途中の物は残す"""
        for b in [b for b, y in self.d.items() if y.sumi.is_set()][:max(0, len(self.d) - KAZU)]:
            self.kara = max(self.kara, self.d.pop(b).t)

    def _ireru(self, ban: str) -> Tanomi:
        y = Tanomi(time.time())
        if ban:
            self.d[ban] = y
            self._herasu()
            self._nokosu(b=ban, t=y.t)
        return y

    def ukeru(self, ban: str, itsu: float = 0.0) -> tuple[Tanomi | None, bool]:
        """頼みを 1 つ受ける。(頼み, 初めてか)。止まる前なら、前に受けた物のほかは None。itsu = 画面で押した時刻 (分からなければ 0)。
        前のサーバーの控えを読めなかったときは、起動する前に押した頼みを動かさない。前のサーバーがもう動かしていれば、2 回になる"""
        with self.jou:
            if y := self.d.get(ban):
                return y, False
            if self.owari.is_set():
                return None, False
            y = self._ireru(ban)
            if ban and 0 < itsu < self.yomenai:
                y.r = dict(WASURETA)
                y.sumi.set()
                self._nokosu(b=ban, r=y.r)
                return y, False
            self.tochuu.add(id(y))
            return y, True

    def sumu(self, ban: str, y: Tanomi, r: dict[str, Any] | None) -> None:
        """頼みが終わった"""
        with self.jou:
            y.r = r
            if r and set(r) <= NOKOSU | HABUKU:  # ほかの物が付いた結果 (直したファイルの中身など) は、それが無いと画面が使えないので、「途中で再起動した」のままにする
                self._nokosu(b=ban, r={**{k: v for k, v in r.items() if k in NOKOSU}, **({"w": riyuu(r)} if "w" in r else {})})
            self.tochuu.discard(id(y))
            y.sumi.set()

    def kekka(self, ban: str, t: float) -> dict[str, Any] | None:
        """頼み ban の結果。まだ動いている途中なら None。t = 画面で押した時刻。
        受けていなければ「届かなかった」に決め、あとから届いても動かさない。画面は、書いた文を欄に戻すので、あとから動くと 2 回渡る"""
        with self.jou:
            y = self.d.get(ban)
            if not y:
                y = self._ireru(ban)
                y.r = dict(NAKATTA if t > self.kara else WASURETA)
                y.sumi.set()
                self._nokosu(b=ban, r=y.r)
            return (y.r or {"ok": False, "w": "受け付けられなかった"}) if y.sumi.is_set() else None
