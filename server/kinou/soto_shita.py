"""soto.py の部品。画面にも一覧にも触らない物だけを置く。

oya          プロセスの親の名前
Te           外のターミナルを読み書きするプロセス (soto_te.py) とのやりとり
soroeru      画面の行を、ほかのターミナルと同じ書き方にそろえる
hosoku       この画面から起動したセッションのフォントを直す
kotae_kata   質問に答える手順 (mycmux-bridge) を読む
tsukamu      どのファイルを、どのプロセスが開いたままにしているか。Codex の会話を、プロセスと結びつけるため
"""
from __future__ import annotations

import contextlib
import importlib.util
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import jimae as JM
import kishu as KS
import mycmux_yomu as MY
from jimae import claude_ima

WIN = sys.platform == "win32"
KOMOJI = re.compile(r"^(\s*)>(?=\s|$)")
SUKIMA = re.compile(r"^(─+) ?([↑↓]) ?(\d+) ?(more(?: lines?)?) ?(─+)$")


def _na(w: str) -> str:
    return w.lower().removesuffix(".exe")


def oya(P: dict[int, tuple[int, str]], pid: int) -> list[str]:
    """親の名前を、近い順に"""
    r: list[str] = []
    while pid in P and len(r) < 20:
        pid = P[pid][0]
        if pid in P:
            r.append(_na(P[pid][1]))
    return r


def cc_ima(pid: int) -> dict[str, Any]:
    """起動した claude-codex の中で動いている、対話用の Claude の様子"""
    return claude_ima(JM.hontai(pid))


def kakunin_no(st: str, toki: Any, mae: dict[str, Any]) -> dict[str, Any]:
    """開いている確認。開いた時刻を番号にして、見えている字が同じ次の確認と区別する。mae = 前に見たときの物"""
    if st != "waiting":
        return {}
    if not isinstance(toki, (int, float)) or toki <= 0:      # 時刻を書かない版の Claude。毎回いまにすると、押してよくなるまでの 2.5 秒がいつまでも過ぎない
        return mae or {"kind": "approval", "attention_id": "soto", "state_since": time.time() * 1000}
    return {"kind": "approval", "attention_id": f"soto{int(toki)}", "state_since": toki}


def soroeru(w: str) -> str:
    """Claude Code の画面の 1 行を、ほかのターミナルと同じ書き方にそろえる。TERM も WT_SESSION も無い Windows のコンソールでは、「❯」を「>」で描く。日本語のフォントでは「↑」が 2 桁になり、
    長い文の入った欄の上の線「─── ↑ 20 more ───」の、空白のどれかが消える"""
    return SUKIMA.sub(r"\1 \2 \3 \4 \5", KOMOJI.sub(r"\1❯", w))


def hosoku(te: Any, pid: int, umareta: int) -> None:
    """起動した CLI が画面を描き始める前に、フォントを直す。別画面に切り替えるまでの時間は、PC の混み方で 0.5〜5 秒と変わるので、20 秒の間は見続ける"""
    t = time.time()
    while umareta and time.time() - t < 20:
        with contextlib.suppress(RuntimeError):
            te("font", pid, t=umareta)
        time.sleep(.1)


class Te:
    """soto_te.py とのやりとり。返事が来なければ、起動し直す"""

    def __init__(self) -> None:
        self.p: subprocess.Popen[bytes] | None = None
        self.jou = threading.Lock()

    def __call__(self, k: str, pid: int, **o: Any) -> dict[str, Any]:
        if not WIN:
            return JM.mac(k, pid, **o)
        with self.jou:
            byou = 90 if k == "utsu" else 12         # 打っている途中で止めると、文の終わりが欠ける
            if not self.p or self.p.poll() is not None:
                byou += 30                           # PC が混んでいると、起動するだけで何秒もかかる
                self.p = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).with_name("soto_te.py"))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            p = self.p
            assert p.stdin and p.stdout
            mi = threading.Timer(byou, p.kill)
            mi.start()
            try:
                p.stdin.write(json.dumps({"k": k, "pid": pid, **o}).encode() + b"\n")
                p.stdin.flush()
                ln = p.stdout.readline()
            except OSError:
                ln = b""
            finally:
                mi.cancel()
        r = json.loads(ln) if ln else {"ok": False, "w": "ターミナルから返事が無い"}
        if not r["ok"]:
            raise RuntimeError(("" if ln else "mycmux socket request failed: ") + r["w"])
        return r


def kotae_kata() -> Any:
    """質問に答える手順の入ったモジュール (mycmux-bridge)。mycmux が入っていない PC では、この画面と一緒に置いた物を使う"""
    if "mycmux_bridge" not in sys.modules:
        sp = importlib.util.spec_from_file_location("mycmux_bridge", KS.bridge())
        assert sp and sp.loader
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        MY.semai_toi(m)
        sys.modules["mycmux_bridge"] = m
    return sys.modules["mycmux_bridge"]


def tsukamu(l: list[Path], pid: set[int], m: dict[Path, tuple[float, int, str]], now: float) -> list[Path]:
    """l のうち、pid のどれかがつかんでいるファイル。1 本ずつ聞くと遅いので、まとめて聞いて、当たった組だけを半分に割っていく"""
    if not l:
        return []
    if not WIN:                                      # lsof は、どのファイルをだれがつかんでいるかを、1 回で全部答える
        d = KS.tsukamu(l)
        m.update({f: (now, next((i for i, *_ in d.get(str(f), []) if i in pid), 0), "") for f in l})
        return [f for f in l if m[f][1]]
    i = next((x for x in _dare(l) if x in pid), 0)
    if not i or len(l) == 1:
        m.update({f: (now, i, "") for f in l})
        return l if i else []
    n = len(l) // 2
    return tsukamu(l[:n], pid, m, now) + tsukamu(l[n:], pid, m, now)


def _dare(l: list[Path]) -> list[int]:
    """どれかのファイルを開いたままにしているプロセスの番号 (Windows の Restart Manager・Mac の lsof)"""
    if not WIN:
        return [i for x in KS.tsukamu(l).values() for i, *_ in x]
    import ctypes as C
    from ctypes import wintypes as W

    class Pi(C.Structure):
        _fields_ = [("pid", W.DWORD), ("t", W.FILETIME), ("app", W.WCHAR * 256), ("svc", W.WCHAR * 64), ("ty", C.c_int), ("st", W.ULONG), ("ts", W.DWORD), ("re", W.BOOL)]
    rm, h, b, k = C.windll.rstrtmgr, W.DWORD(), (Pi * 64)(), W.UINT(64)
    if rm.RmStartSession(C.byref(h), 0, C.create_unicode_buffer(33)):
        return []
    try:
        if rm.RmRegisterResources(h, len(l), (W.LPCWSTR * len(l))(*map(str, l)), 0, None, 0, None) or rm.RmGetList(h, C.byref(W.UINT()), C.byref(k), b, C.byref(W.DWORD())):
            return []
        return [x.pid for x in b[:k.value]]
    finally:
        rm.RmEndSession(h)
