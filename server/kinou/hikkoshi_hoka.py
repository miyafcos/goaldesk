"""本人のターミナル (Windows Terminal・iTerm2 など) で動いているセッションを、GoalDesk に移す。順番・進み具合・やめる処理は hikkoshi.py の物を使う。

移す = 続きから開くための控え (data/neru.json) を書いて、そのプロセスを終わらせる。ターミナルのウィンドウには触らない。会話は、休んでいるセッション (nemuri.py) として一覧に残る。
終わらせる手順
  1 終わるように頼む。/exit か /quit を打つ (Mac は合図を送る)。いきなり止めると、ターミナルにマウスやフォーカスの合図が残って、そのあとに変な字が出る
  2 PC が混んでいると、終わるまでに 1 分を超えることがある。頼んだことを Hikkoshi.tanonda と、控えの ma = 2・pro = [プロセスの番号, 始まった時刻] に残し、サーバーを起動し直しても、終わるまで何回でも見に来る。頼んだあとは、控えを消さない。先に消すと、あとから終わった会話が、どの一覧からも消える
  3 手が空いたままなのに終わらなければ、本人の書きかけや裏の作業が無いことを見直してから、もう 1 回頼む。それでも終わらなければ、止める
mycmux のタブと違い、ターミナルが勝手に起動し直すことは無いので、閉じたあとの見直しは要らない。
"""
from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import ai_shurui as AS
import hikkoshi as HK
import jimae as JM
import nemuri as NE
import nyuuryoku as NY
import okuri as OK
import soto as SO
import soto_shita as SS
import ugoku_seki as US
import yomu_hoka as YH

if TYPE_CHECKING:
    from hikkoshi import Hikkoshi

OWARU = {"Codex": "/quit"}                       # 終わらせるコマンド。Claude と claude-codex は /exit。ほかの AI は、見直したあと、待たずに止める
MATSU, KAI = 12, 2                               # 終わるように頼んでから、その場で待つ秒と、頼む回数。手が空いてから、この秒を過ぎても終わらなければ、また頼む。KAI 回頼んでも終わらなければ、止める
OWARI = 60                                       # 会話は閉じたのにプロセスが残っているとき、終わるのを待つ秒。過ぎたら、止めずに、移したことにする
NOKORU = "ターミナルのプログラムが終わるのを待っている"
UTENAI = "終わらせるコマンドを打てなかった。もう一度試している"


class Ugoita(Exception):
    """見直してから終わらせるまでの間に、本人が答えたか、次の頼みを送った。まだ何もしていない"""


@dataclass
class Tanomi:
    """終わるように頼んだプロセス"""
    pid: int
    umare: int                                   # 始まった時刻。番号は使い回されるので、同じ物かをこれで見分ける
    ai: str
    toki: float                                  # 頼んだ時刻
    mae: dict[str, Any] | None = None            # 頼む前からあった控え
    kai: int = 0                                 # 頼んだ回数
    tojita: float = 0                            # 会話を閉じたのに、プロセスが残っているのを、初めて見た時刻


def aru(h: Hikkoshi, i: str = "") -> list[US.Seki]:
    """移せるセッション。i = その会話だけ。どこで動いているか分からない物は、ほかのプログラムが起動した物かもしれないので除く"""
    return [s for s in list(h.soto.gb.seki.values()) if i in ("", s.id) and s.k and not any(s.g.get(x) for x in ("ji", "ne", "yomu")) and s.g.get("soto") != SO.BASHO_FUMEI and not h.hon._seki(s.id)]


def susumu(h: Hikkoshi, i: str) -> str | None:
    """会話 i を 1 歩進める。まだなら、その理由。済んだら空。本人のターミナルの物でなければ None"""
    s = next(iter(aru(h, i)), None)
    sid = s.sid if s else next((k for k in [*h.tanonda, *NE.N] if YH.mijika(k) == i), "")
    if s:
        h.kieta.pop(i, None)
    if t := _omoidasu(h, sid):
        return _matsu(h, sid, s, t)
    if not s or i not in h.nokori:
        return None
    pid = SO.Kawari.pid(s.g["session_id"])
    if w := h.mada(s, pid) or h.dame(s, pid):
        return w
    with _kagi(h, i) as ok:
        return _utsusu(h, s, pid) if ok else HK.SAGYOU


def _omoidasu(h: Hikkoshi, sid: str) -> Tanomi | None:
    """会話 sid を動かしていて、終わるように頼んだプロセス。頼んだあとでサーバーを起動し直していれば、控えから作り直す。コマンドがもう届いているかもしれないので、1 回は頼んだ物とみなす"""
    with JM.JOU:
        x = NE.N.get(sid) or {}
        if sid not in h.tanonda and x.get("pro") and HK.ma(sid) > 1:
            h.tanonda[sid] = Tanomi(*x["pro"], US.AI_NA[x["ai"]], time.time(), kai=1)
        return h.tanonda.get(sid)


@contextlib.contextmanager
def _kagi(h: Hikkoshi, i: str) -> Iterator[bool]:
    """この間は、会話 i に文を送らせない。ちょうど何かを送っていれば False"""
    j = h.soto.td._hitotsu(i)
    with h.hitotsu(i) as ok:
        if not ok or not j.acquire(blocking=False):
            yield False
            return
        try:
            yield True
        finally:
            j.release()


def _minaosu(h: Hikkoshi, s: US.Seki, pid: int) -> str:
    """終わらせる直前の見直し。ここまでに何秒もたっているので、一覧も記録も古い。まだ終わらせられなければ、その理由"""
    h.soto.gb.hitotsu(s)                         # 記録を、いまの分まで読む
    if h.soto.hirakinaoshita(s):                 # 同じプロセスで、本人が別の会話を開いた。止めると、そちらが消える
        return HK.SAGYOU
    if w := h.mada(s, pid):
        return w
    if s.g.get("utsu") or s.k and s.k.toi_hiraki():      # 質問の画面では、キーを押さない
        return ""
    h.soto.gb.b.kakikake(s.g["session_id"])      # 欄の頭に戻した書きかけは、これで見える
    return h.mada(s, pid)


def yousu(s: US.Seki, pid: int) -> tuple[Any, ...]:
    """本人が答えるか、次の頼みを送ると変わる物"""
    o = JM.claude_ima(pid) if AS.claude_gata(s.ai) else {}
    return o.get("sessionId"), o.get("status"), o.get("statusUpdatedAt"), s.k.path.stat().st_size if s.k else 0


def _utsusu(h: Hikkoshi, s: US.Seki, pid: int, t: Tanomi | None = None) -> str:
    """終わらせる。t = もう頼んである"""
    t0 = JM.umare(pid)
    if t0 <= 0 or SO.WIN and t0 != int(s.g["session_id"].split(":")[2]):
        return HK.NAI
    y = yousu(s, pid)
    if w := _minaosu(h, s, pid):
        return w
    o = HK.hikitsugu(s, pid)
    with JM.JOU:
        if s.id not in h.nokori:                 # ちょうど、やめた
            return HK.SAGYOU
        t = t or _hikaeru(h, s, pid, t0, o)
    try:
        if t.kai >= KAI or not _tanomu(h, s, t, lambda: yousu(s, pid) == y):
            _tomeru(t, lambda: yousu(s, pid) == y)
    except Exception as e:                       # noqa: BLE001  まだ何もしていないか、打った字を消した
        if not t.kai:
            _modosu(h, s.sid)
        if isinstance(e, Ugoita):
            return h.mada(s, pid) or HK.SAGYOU
        h.hon.gb.sokoneta(f"終わるように頼む {s.id}", e)
        return h.mada(s, pid) or UTENAI
    t.kai, t.toki = t.kai + 1, time.time()
    return _oeru(h, s.sid) if OK.matsu(lambda: not JM.iru(pid, t0), MATSU, .3) else NOKORU


def _hikaeru(h: Hikkoshi, s: US.Seki, pid: int, t0: int, o: dict[str, Any], **shirushi: Any) -> Tanomi:
    """終わるように頼む前に、続きから開くための控え o を書く。どこで止まっても、会話が一覧から消えないように"""
    t = h.tanonda[s.sid] = Tanomi(pid, t0, s.ai, time.time(), NE.N.get(s.sid))
    NE.ireru({s.sid: o}, oko=0, ma=2, pro=[pid, t0], **shirushi)
    return t


def sugu(h: Hikkoshi, s: US.Seki, pid: int, y: tuple[Any, ...], tomeru: bool) -> str:
    """手が空くのを待たずに終わらせて移す (Mac だけ)。12 秒で終わらなければ、その理由を返し、あとは移すボタンを押したときと同じに、終わるまで見に来る。
    y = 送ってよいかを決める前の様子 (yousu)。そのあとに番が始まっていれば、何もせずに HK.SAGYOU を返す。tomeru = 本人が止めた。作業中でも終わらせる"""
    t0, o, tome = JM.umare(pid), HK.hikitsugu(s, pid), {"tome": 1} if tomeru else {}
    if t0 <= 0:
        return HK.NAI
    with JM.JOU:
        if t := _omoidasu(h, s.sid):             # もう頼んである
            t.toki = time.time()
            NE.shirusu(s.sid, **tome)
        else:
            t = _hikaeru(h, s, pid, t0, o, **tome)
    ima = yousu(s, pid)
    if ima[0] != y[0] or not tomeru and ima != y:
        if not t.kai:
            _modosu(h, s.sid)
        return HK.SAGYOU
    t.kai += 1
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGTERM)
    return _oeru(h, s.sid) if OK.matsu(lambda: not JM.iru(pid, t0), MATSU, .3) else NOKORU


def _tanomu(h: Hikkoshi, s: US.Seki, x: Tanomi, onaji: Callable[[], bool]) -> bool:
    """自分で片付けて終わるように、プロセス x に頼む。頼み方が無ければ False。例外は、何も届いていないと言い切れるときだけ。onaji = 見直したときのままか"""
    pid = x.pid
    if not SO.WIN:
        if not onaji():
            raise Ugoita
        with contextlib.suppress(ProcessLookupError):      # ちょうど終わった
            os.kill(pid, signal.SIGTERM)
        return True
    t, c = h.soto.td._te(s), "/exit" if AS.claude_gata(s.ai) else OWARU.get(s.ai)
    if not c or s.k and s.k.toi_hiraki():        # 質問を開いている間は、コマンドを打てない
        return False

    def nokoru() -> bool:
        """欄にあるのが、終わらせるコマンドだけか"""
        return (t.ran() or "").strip() in ("/exit", "/quit")

    def aiteru() -> bool:
        """打っている間に、本人が次の頼みを送っていないか。キーを押すたびに見る"""
        if AS.claude_gata(s.ai):
            o = JM.claude_ima(pid)
            return o.get("status") == "idle" and o.get("sessionId") == s.sid
        h.soto.gb.hitotsu(s)
        return bool(s.k and s.k.owatta)
    t.mada = aiteru
    try:
        if nokoru():                             # 前に打って、Enter を押す前に止まった (サーバーを起動し直した、など)。打ち直さずに、Enter だけを押す
            t._uchi1("", nokoru, "enter")
            return True
        if AS.claude_gata(s.ai):
            NY.ireru(t)
        t.meirei(c)
    except Exception:
        if not t.fureta:
            raise
        if t.utta and not t.kimeta:              # 欄に残った自分の字を消す。もう終わりかけていれば、画面を読めない
            t.mada = lambda: True
            with contextlib.suppress(Exception):
                t._modosu(c)
    return True                                  # 1 字でも打ったあとは、頼んだ物とみなす。Enter を押す前に、本人が押したかもしれない


def _hiraiteru(t: Tanomi, sid: str) -> bool:
    """プロセス t が、まだ会話 sid を開いているか。一覧では決めない。サーバーを起動し直したあと、Codex が一覧に出るまでに何分もかかる。分からなければ、開いているとみなす"""
    if AS.claude_gata(t.ai):
        return JM.claude_ima(t.pid).get("sessionId") == sid
    l = SS.codex_hiraku(sid) if t.ai == "Codex" else None
    return l is None or t.pid in l


def _matsu(h: Hikkoshi, sid: str, s: US.Seki | None, t: Tanomi) -> str:
    """終わるように頼んだ会話 sid を見に来た。まだなら、その理由。s = 一覧にある、そのセッション"""
    now = time.time()
    if not JM.iru(t.pid, t.umare):
        return _oeru(h, sid)
    if not _hiraiteru(t, sid):                   # 終わりかけているか、本人が、同じプロセスで別の会話を開いた
        t.tojita = t.tojita or now
        return NOKORU if now - t.tojita < OWARI else _oeru(h, sid)
    t.tojita = 0
    if not s:                                    # まだ一覧に出ていない
        return NOKORU
    if AS.claude_gata(s.ai):
        o = JM.claude_ima(t.pid)
        ato, st = float(o.get("statusUpdatedAt") or 0) / 1000, o.get("status")
    else:
        h.soto.gb.hitotsu(s)
        ato, st = (s.k.saigo, "idle" if s.k.owatta else "busy") if s.k else (now, "")
    if s.id not in h.nokori:                     # 移すのをやめた。打ったコマンドは、番が終わるまで列で待っていることがあるので、手が空いてから数える。それでも終わらなければ、ターミナルの物のままにする
        if st == "idle" and now - max(t.toki, ato) > HK.AKIRAME:
            _modosu(h, sid)
            return ""
        return NOKORU
    if st != "idle" and not (st == "waiting" and s.k and s.k.toi_hiraki()):
        return HK.KAKUNIN if st == "waiting" else HK.SAGYOU
    if now - max(t.toki, ato) < MATSU:
        return NOKORU
    with _kagi(h, s.id) as ok:
        return _utsusu(h, s, t.pid, t) if ok else HK.SAGYOU


def _tomeru(t: Tanomi, onaji: Callable[[], bool]) -> None:
    """プロセスを、中で動いている物ごと止める。onaji = 見直したときのままか。変わっていれば、止めない"""
    naka = {i: JM.umare(i) for i in JM._naka(JM.hitotoori(), t.pid)}
    if naka.get(t.pid) != t.umare:               # もう終わって、番号が使い回された
        return
    if not onaji():
        raise Ugoita
    for i, u in naka.items():
        with contextlib.suppress(OSError, subprocess.SubprocessError):      # もう終わった。1 つでも止めたあとは、例外を上へ返さない。返すと、控えが消える
            if u > 0 and JM.umare(i) == u:
                os.kill(i, 9)


def _modosu(h: Hikkoshi, sid: str) -> None:
    """頼むのをやめて、控えを頼む前に戻す"""
    with JM.JOU:
        t = h.tanonda.pop(sid, None)
        NE.nuku(sid)
        if t and t.mae:
            NE.N[sid] = t.mae
            NE.N.nokosu()


def _oeru(h: Hikkoshi, sid: str) -> str:
    """ターミナルの方は終わった。会話 sid を、GoalDesk の休んでいるセッションにする"""
    with JM.JOU:
        mada = h.tanonda.pop(sid, None)          # 無ければ、別のスレッドが、ちょうど済ませた
        NE.shirusu(sid, ma=None, pro=None)
    h.soto.gb.ichiran()
    if not mada:
        return ""
    print(time.strftime("%m/%d %H:%M:%S"), "移した", YH.mijika(sid), flush=True)
    if s := h.soto.gb.seki.get(sid):
        h.soto.gb.hitotsu(s)
        h.soto.td.neru.okoshite_oku(s)           # 決めた時刻に動く予約があれば、すぐに起動し直す
    return ""


def owaru_made(h: Hikkoshi, sid: str) -> None:
    """会話 sid の続きを、GoalDesk が起動する直前。終わるように頼んであれば、終わるのを待つ。終わらなければ、起動させない"""
    t = _omoidasu(h, sid)
    if not t:
        return
    if not OK.matsu(lambda: not JM.iru(t.pid, t.umare), 15, .3):
        raise RuntimeError(f"mycmux rejected the request: {NOKORU}")
    with JM.JOU:
        h.tanonda.pop(sid, None)
        NE.shirusu(sid, ma=None, pro=None)
        h.sumi(YH.mijika(sid))
