"""PC が落ちたときのように、サーバーと Claude のプロセスを一度に強制終了する。起動し直したあとに、セッションが一覧に残り、続きから動くかを、偽の Claude で通す。Windows と Mac で動く。

    python -X utf8 kensa/kensa_ochiru.py [--nokosu]
"""
from __future__ import annotations

import contextlib
import sys
import time

import psutil

from kensa_dai import Dai, dai, ima, matsu, miru, owari, rep, tanomu, ugoku


def claude(d: Dai) -> list[str]:
    return [p.name() for p in ugoku(d.ne) if "claude" in p.name().lower()]


def tooshi(d: Dai) -> None:
    hima, sagyou, toi = (str(tanomu("/api/tanomu", w=w, n=n, ai="Claude").get("id") or "") for w, n in (("先に終わる仕事", "手の空いたセッション"), ("SLEEP: 600", "作業中のセッション"), ("ASK", "質問のあるセッション")))
    miru("手の空いた物・作業中の物・質問を開いた物を 1 本ずつ始める", matsu(lambda: rep(hima) and ima().get(sagyou, {}).get("st") == "ugo" and ima().get(toi, {}).get("st") == "toi", 60), [z.get("st") for z in ima().values()])
    mae = {i: ima()[i] for i in (hima, sagyou, toi)}
    for p in ugoku(d.ne, shita=True):
        with contextlib.suppress(psutil.Error):
            p.kill()
    miru("サーバーも Claude も、全部止まった", matsu(lambda: not ugoku(d.ne), 20), [p.cmdline() for p in ugoku(d.ne)])

    d.hajimeru()
    z = matsu(lambda: (y := ima()).keys() >= mae.keys() and y[sagyou].get("st") == "kire" and y, 40) or ima()
    miru("起動し直すと、3 本とも一覧に残っている", z.keys() >= mae.keys(), (list(z), d.log()[-1500:]))
    miru("作業の途中だった物は「続けるか決める」に出る", z.get(sagyou, {}).get("st") == "kire" and "作業の途中で" in z[sagyou].get("q", ""), z.get(sagyou))
    miru("開いたままだった質問も残る", z.get(toi, {}).get("st") == "toi", z.get(toi))
    miru("手の空いていた物は、前のまま", z.get(hima, {}).get("st") == mae[hima]["st"], (mae[hima], z.get(hima)))
    miru("名前・モデル・effort も、前のまま", all(z.get(i, {}).get(k) == x.get(k) for i, x in mae.items() for k in ("t", "mid", "ef")), [(x.get("t"), x.get("mid"), x.get("ef"), z.get(i)) for i, x in mae.items()])
    miru("返事を書くまで、Claude は起動しない", not claude(d), claude(d))

    for i, w, nani in ((sagyou, "続けて", "「続ける」を押すと、続きから動く"), (hima, "次の仕事", "手の空いていた物も、返事を書くと続きから動く")):      # 「続ける」のボタンは「続けて」と送る
        n = len(rep(i))
        r = tanomu("/api/okuru", s=i, w=w)
        miru(nani, r["ok"] and matsu(lambda i=i, n=n, w=w: len(rep(i)) > n and w in rep(i)[-1], 40), (r, rep(i), d.log()[-1200:]))
    miru("質問のあるセッションは、止まったまま待っている", ima().get(toi, {}).get("st") == "toi" and len(claude(d)) == 2, (ima().get(toi), claude(d)))


def main() -> int:
    t = time.monotonic()
    try:
        with dai() as d:
            tooshi(d)
    finally:
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
