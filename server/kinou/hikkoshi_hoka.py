"""本人のターミナル (Windows Terminal・iTerm2 など) で動いているセッションを、GoalDesk に移す。順番・進み具合・やめる処理は hikkoshi.py の物を使う。

移す = 続きから開くための控え (data/neru.json) を書いて、そのプロセスを終わらせる。ターミナルのウィンドウには触らない。会話は、休んでいるセッション (nemuri.py) として一覧に残る。
mycmux のタブと違い、ターミナルが勝手に起動し直すことは無いので、閉じたあとの見張りは要らない。
"""
from __future__ import annotations

import contextlib
import os
import signal
import time
from typing import TYPE_CHECKING

import ai_shurui as AS
import hikkoshi as HK
import jimae as JM
import nemuri as NE
import nyuuryoku as NY
import okuri as OK
import soto as SO
import ugoku_seki as US

if TYPE_CHECKING:
    from hikkoshi import Hikkoshi

OWARU = {"Codex": "/quit"}                       # 終わらせるコマンド。Claude と claude-codex は /exit
NOKORU = "ターミナルのプログラムが終わらない"


def aru(h: Hikkoshi, i: str = "") -> list[US.Seki]:
    """移せるセッション。i = その会話だけ。どこで動いているか分からない物は、ほかのプログラムが起動した物かもしれないので除く"""
    return [s for s in list(h.soto.gb.seki.values()) if i in ("", s.id) and s.k and not any(s.g.get(x) for x in ("ji", "ne", "yomu")) and s.g.get("soto") != SO.BASHO_FUMEI and not h.hon._seki(s.id)]


def susumeru(h: Hikkoshi, s: US.Seki) -> str:
    """1 本を移す。まだ移せなければ、その理由"""
    pid = SO.Kawari.pid(s.g["session_id"])
    if w := h.mada(s, pid) or h.dame(s, pid):
        return w
    j = h.soto.td._hitotsu(s.id)
    with h.hitotsu(s.id) as ok:
        if not ok or not j.acquire(blocking=False):      # ちょうど、何かを送っている
            return HK.SAGYOU
        try:
            return _utsusu(h, s, pid)
        finally:
            j.release()


def _utsusu(h: Hikkoshi, s: US.Seki, pid: int) -> str:
    with JM.JOU:
        if s.id not in h.nokori:                 # ちょうど、やめた
            return HK.SAGYOU
        NE.ireru({s.sid: HK.hikitsugu(s, pid)}, oko=0)      # 先に書く。どこで止まっても、会話が一覧から消えないように
    if not owaraseru(h, s, pid):
        NE.nuku(s.sid)
        return NOKORU
    h.soto.gb.ichiran()
    print(time.strftime("%m/%d %H:%M:%S"), "移した", s.id, s.g["soto"], flush=True)
    if t := h.soto.gb.seki.get(s.sid):
        h.soto.gb.hitotsu(t)
        h.soto.td.neru.okoshite_oku(t)           # 決めた時刻に動く予約があれば、すぐに起動し直す
    return ""


def owaraseru(h: Hikkoshi, s: US.Seki, pid: int) -> bool:
    """プロセスを終わらせる。自分で片付けて終わるように頼む。いきなり止めると、ターミナルにマウスやフォーカスの合図が残って、そのあとに変な字が出る"""
    if not SO.WIN:
        os.kill(pid, signal.SIGTERM)
    elif c := "/exit" if AS.claude_gata(s.ai) else OWARU.get(s.ai):
        with contextlib.suppress(Exception):     # 終わると、画面を読めなくなる
            t = h.soto.td._te(s)
            if AS.claude_gata(s.ai):
                NY.ireru(t.b, t.c, t.p, ai=s.ai)
            t.meirei(c)
    if OK.matsu(lambda: not JM.umare(pid), 12, .3):
        return True
    if h.mada(s, pid):                           # 待っている間に、動き出した
        return False
    for i in JM._naka(JM.hitotoori(), pid):
        with contextlib.suppress(OSError):       # もう終わった
            os.kill(i, 9)
    return bool(OK.matsu(lambda: not JM.umare(pid), 8, .3))
