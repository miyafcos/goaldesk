"""閉じた会話に残っている、答えていない質問。「要確認」に残すために、会話ごとに 1 つ持つ。

開いているセッションの質問を、出ている間は控えておき (data/noko.json)、セッションが一覧から消えたら、画面に渡す。
見るのは、mycmux のセッション (gb) と、GoalDesk が起動した物・mycmux の外のターミナルで開いた物 (soto)。
控えを消すのは、答えた後 (同じセッションが次に進んだとき・同じ会話に次の指示か返事が付いたとき)。
「要確認から外す」を押した物は、画面には出さず、「元に戻す」のために 10 分だけ控えを残す。
"""
from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any

import kura as KU

if TYPE_CHECKING:
    import ugoku_seki as US

NOKO_P = KU.DATA / "noko.json"
MODOSU = 600                                    # 「要確認から外す」を押した控えを、残しておく秒数


class Noko:
    def __init__(self, gb: US.Genba, soto: Any = None) -> None:
        self.gb, self.soto = gb, soto            # soto = kinou/soto.py の Genba
        try:
            self.d: dict[str, dict[str, Any]] = json.loads(NOKO_P.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.d = {}
        self.l: list[dict[str, Any]] = []        # 画面に渡す分
        self.ver = 0
        self.sumi: dict[str, float] = {}         # 会話 → 外したのに気付いた時刻

    def toi(self, i: str) -> bool:
        """選択肢つきの質問を、閉じた会話の物として画面に渡しているか"""
        return any(x["id"] == i and x["st"] == "toi" for x in self.l)

    def _susunda(self, i: str, at: float) -> bool:
        """その会話に、at より後の指示か返事があるか"""
        z = self.gb.z.get(i) or {}
        return any(l and l[-1][0] * 60 + KU.BASE > at + 1.5 for l in (z.get("say"), z.get("rep")))

    def _soto(self) -> tuple[dict[str, dict[str, Any]], dict[str, float], bool]:
        """mycmux の外のセッションの様子・読んだ印・一覧を読めているか。画面を開くまで一覧を読まないので、読む前に「閉じた」と決めない"""
        if not self.soto:
            return {}, {}, True
        with self.soto.jou:
            return {s.id: s.gata for s in self.soto.seki.values()}, dict(self.soto.mita), self.soto.yonda

    def miru(self) -> None:
        """1 秒ごとに、控えを今の様子に合わせる"""
        gb, now = self.gb, time.time()
        if gb.aya:                               # mycmux につながらない間は、どのセッションが閉じたかが分からない
            return
        so, so_mita, yonda = self._soto()
        with gb.jou:
            hon = {s.id: s.gata for s in gb.seki.values()}
            d, aite = dict(self.d), {**so, **hon}
            mita = {i: max(gb.mita.get(i, 0), so_mita.get(i, 0)) for i in {*d, *aite}}
            for i, g in aite.items():
                if g.get("st") in ("toi", "mon"):
                    d[i] = {"id": i, "st": g["st"], "at": g["at"], "q": g.get("q") or "", "fs": g.get("fs") or [], **({"toi": g["toi"]} if g["st"] == "toi" else {}), **({} if i in hon else {"so": 1})}
                elif g:
                    d.pop(i, None)
            for i, x in list(d.items()):
                if i in aite or (x.get("so") and not yonda):
                    self.sumi.pop(i, None)
                elif i not in gb.z or self._susunda(i, x["at"]):
                    del d[i]
                elif mita[i] < x["at"]:
                    self.sumi.pop(i, None)
                elif now - self.sumi.setdefault(i, now) > MODOSU:
                    del d[i]
            l = [x for i, x in d.items() if i not in aite and mita[i] < x["at"] and (yonda or not x.get("so"))]
            if l != self.l:
                gb.ver += 1
                self.l, self.ver = l, gb.ver
            kawatta, self.d = d != self.d, d
        if kawatta and not gb.yomudake:
            KU.kaku(d, NOKO_P)
