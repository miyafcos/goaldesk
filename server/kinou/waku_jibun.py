"""mycmux が動いていない PC で、使える枠のうち使った分を、それぞれの CLI に聞く。ログイン情報は読まない。AI も動かさない。

waku(待つ秒)  → dougu.waku と同じ形 [[AI, 1, 5 時間の枠の %, 週の枠の %, 週の枠が戻る時刻 (秒), 1], …]
torinaoshi() → いま聞いている途中の AI

  Claude    `claude -p /usage` は、取った値を ~/.claude.json に残す。残った所で止める (そのあとは過去の会話の集計で、何分もかかる)
  Codex     `codex app-server` に聞く
  agy・Grok 見えないターミナルで起動し、/usage の画面を読む
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import queue
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import jimae as JM

Gyou = tuple[int | None, int | None, int | None]      # 5 時間の枠の %・週の枠の %・週の枠が戻る時刻
P = JM.kako.DATA / "waku.json"                    # {AI: [聞いた時刻, 5 時間の %, 週の %, 戻る時刻]}
CLAUDE_KARA = 0.0  # ログイン後は、前のアカウントで取った控えを使わない
FURUI, YARINAOSHI = 300, 60                      # これより古ければ聞き直す秒・聞けなかったあとに、また聞くまでの秒
MIENAI = 0x08000000 if JM.WIN else 0             # CREATE_NO_WINDOW
JOU, DOUJI = threading.Lock(), threading.Semaphore(2)      # CLI を同時に起動するのは 2 つまで。4 つだと、混んだ PC では時間切れになる
KIITA: dict[str, list[Any]] = {}
IMA: dict[str, threading.Thread] = {}
DAME: dict[str, float] = {}


def okiba(d: Path) -> None:
    """起動時に枠の読み書きを同じ場所へ向ける。前の場所の値は混ぜない"""
    global P
    P = d / "waku.json"
    KIITA.clear()
    with contextlib.suppress(OSError, ValueError):
        KIITA.update(json.loads(P.read_text(encoding="utf-8")))


okiba(P.parent)


def _matsu(f: Callable[[], Any], byou: float, aida: float = .4) -> Any:
    t = time.time()
    while not (r := f()) and time.time() - t < byou:
        time.sleep(aida)
    return r


# ---------- Claude ----------
def _claude_hikae() -> tuple[float, Gyou] | None:
    """Claude が残した値と、取った時刻"""
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        o = json.loads((JM.HOME / ".claude.json").read_text(encoding="utf-8"))["cachedUsageUtilization"]
        u = o["utilization"]
        h, d = u.get("five_hour") or {}, u.get("seven_day") or {}
        itsu = round(dt.datetime.fromisoformat(d["resets_at"]).timestamp()) if d.get("resets_at") else None
        wari = [None if x.get("utilization") is None else round(x["utilization"]) for x in (h, d)]
        return o["fetchedAtMs"] / 1000, (wari[0], wari[1], itsu)
    return None


def _claude() -> Gyou | None:
    t0 = time.time()
    if (x := _claude_hikae()) and x[0] >= CLAUDE_KARA and t0 - x[0] < FURUI:      # 開いている Claude が、少し前に取っている
        return x[1]
    p = subprocess.Popen([JM.doko("claude"), "-p", "/usage", "--strict-mcp-config", "--setting-sources", "", "--tools", "", "--no-session-persistence"],
                         cwd=JM.HOME, env=JM.kankyou({}), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=MIENAI)
    try:
        r = _matsu(lambda: (y := _claude_hikae()) and y[0] > t0 - 5 and y, 45, 1)
        return r[1] if r else None
    finally:
        time.sleep(1)                                # 設定ファイルの続きを書いていることがある
        p.kill()
        p.wait()


# ---------- Codex ----------
@contextlib.contextmanager
def app_server():
    """公式の枠と券で共用。応答待ちが続いても、子を残さない"""
    p = subprocess.Popen([JM.doko("codex"), "-c", "mcp_servers={}", "-c", "features.fast_mode=false", "--disable", "plugins", "--disable", "hooks", "app-server"], cwd=JM.HOME, env=JM.kankyou({}), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=MIENAI)
    assert p.stdin and p.stdout
    q: queue.Queue[str | None] = queue.Queue()
    so = p.stdout

    def yomu() -> None:
        try:
            for x in so:
                q.put(x)
        finally:
            q.put(None)

    def kiku(i: int, na: str, **a: Any) -> dict[str, Any]:
        assert p.stdin
        p.stdin.write(json.dumps({"id": i, "method": na, **({"params": a} if a else {})}) + "\n")
        p.stdin.flush()
        owari = time.monotonic() + 35
        while True:
            try:
                x = q.get(timeout=max(0, owari - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("Codex からの返事が無い") from None
            if x is None:
                raise ConnectionError("Codex との接続が切れた")
            o = json.loads(x)
            if o.get("id") == i:
                if "error" in o or not isinstance(o.get("result"), dict):
                    raise RuntimeError("Codex から結果を受け取れなかった")
                return o["result"]
    try:
        threading.Thread(target=yomu, daemon=True).start()
        kiku(1, "initialize", clientInfo={"name": "goaldesk", "title": "GoalDesk", "version": "1"})
        p.stdin.write('{"method": "initialized"}\n')
        p.stdin.flush()
        yield kiku
    finally:
        with contextlib.suppress(OSError):
            p.stdin.close()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        so.close()


def _codex() -> Gyou | None:
    with app_server() as kiku:
        l = kiku(2, "account/rateLimits/read")["rateLimits"]
        w = {x.get("windowDurationMins"): x for x in (l.get("primary"), l.get("secondary")) if x}
        h, d = w.get(300) or {}, w.get(10080) or {}
        return h.get("usedPercent"), d.get("usedPercent"), d.get("resetsAt")


# ---------- agy・Grok ----------
def agy_yomu(w: str, ima: float) -> Gyou | None:
    """「Models & Quota」の画面。先に出る Gemini の組を読む。残りの % で書いてある"""
    def wari(na: str) -> tuple[int | None, int | None]:
        m = re.search(na + r" Limit Remaining\s+\[[^\]]*\]\s*([\d.]+)%(?:\s*Refreshes in ((?:\d+[dhm]\s?)+))?", w)
        if not m:
            return None, None
        ato = sum(int(n) * {"d": 86400, "h": 3600, "m": 60}[t] for n, t in re.findall(r"(\d+)([dhm])", m[2] or ""))
        return round(100 - float(m[1])), round(ima + ato) if ato else None
    d, itsu = wari("Weekly")
    return None if d is None else (wari("Five Hour")[0], d, itsu)


def grok_yomu(w: str, ima: float) -> Gyou | None:
    m = re.search(r"Weekly limit.*?(\d+)%", w, re.S)
    if not m:
        return None
    itsu = None
    if t := re.search(r"Resets: (\w+ \d+), (\d+:\d+)", w):
        with contextlib.suppress(ValueError):
            n = dt.datetime.fromtimestamp(ima)
            x = dt.datetime.strptime(f"{n.year} {t[1]} {t[2]}", "%Y %B %d %H:%M")
            itsu = round((x if x > n - dt.timedelta(days=1) else x.replace(year=n.year + 1)).timestamp())
    return None, int(m[1]), itsu


def _gamen(ai: str, yomu: Callable[[str, float], Gyou | None]) -> Gyou | None:
    import soto as SO                                # soto も dougu を通してこのファイルを読む
    for i in [i for i, x in JM.D.items() if x.get("ura") and x.get("na") != "login" and x["ai"] == ai]:      # 前に聞いている途中で、サーバーが止まった
        JM.tojiru(i, SO._hitotoori())
    k = SO.Kawari()
    p = k.send_request("pane.spawn_tab", {"target": ai, "label": "usage", "cwd": str(JM.HOME), "ura": 1})["sessionId"]

    def miru() -> str:
        with contextlib.suppress(RuntimeError):      # 立ち上がりの途中
            return "\n".join(x for x in k.read(p)["lines"] if x.strip())
        return ""
    try:
        mae = [""]

        def tatta() -> bool:
            g = miru()
            r = bool(JM.HAJIMETE.search(g)) or bool(g) and g == mae[0] and "Starting session" not in g and bool(re.search(r"^[ │]*>", g, re.M))
            mae[0] = g
            return r
        if not _matsu(tatta, 45, 1.5):               # 立ち上がらない
            return None
        if JM.HAJIMETE.search(mae[0]):               # ログインが切れている。起動するたびにブラウザを開く CLI があるので、1 日は聞き直さない
            DAME[next(a for a, (na, _) in KIKU.items() if na == ai)] = time.time() + 86400
            return None
        k.send_request("pane.send_text", {"sessionId": p, "text": "/usage"})
        if not _matsu(lambda: "/usage" in miru(), 10):
            return None
        k.send_request("pane.send_text", {"sessionId": p, "key": "enter"})
        r: Gyou | None = _matsu(lambda: yomu(miru(), time.time()), 25, .8)
        return r
    finally:
        JM.tojiru(SO.Kawari.pid(p), SO._hitotoori())


KIKU: dict[str, tuple[str, Callable[[], Gyou | None]]] = {
    "Claude": ("claude", _claude), "Codex": ("codex", _codex),
    "Grok": ("grok", lambda: _gamen("grok", grok_yomu)), "agy": ("agy", lambda: _gamen("agy", agy_yomu))}


# 1 回もログインしていない AI は、起動すると勝手にログインのページを開くことがあるので、聞かない。控えのファイルがあるかだけを見て、中身は読まない
HAITTA = {"Grok": JM.HOME / ".grok" / "auth.json", "agy": JM.HOME / ".gemini" / "antigravity-cli" / "conversations"}


# ---------- まとめ ----------
def kikeru(ai: str) -> bool:
    return ai in KIKU and bool(JM.doko(KIKU[ai][0])) and (ai not in HAITTA or HAITTA[ai].exists())


def _suru(ai: str) -> None:
    r = None
    try:
        with DOUJI:
            r = KIKU[ai][1]()
    except Exception as e:  # noqa: BLE001  1 つの AI に聞けなくても、ほかは出す
        print("usage を聞けなかった", ai, type(e).__name__, str(e)[:200], flush=True)
    with JOU:
        if r:
            KIITA[ai] = [round(time.time()), *r]
            t = P.with_suffix(".tmp")
            t.write_text(json.dumps(KIITA), encoding="utf-8")
            t.replace(P)
        else:
            DAME[ai] = max(DAME.get(ai, 0), time.time())      # ponytail: ログインが切れていた AI は、入り直しても最長 1 日は出ない。サーバーを起動し直せばすぐ出る
        IMA.pop(ai, None)


def torinaoshi() -> list[str]:
    with JOU:
        return list(IMA)


def waku(byou: float = 0, dake: str = "") -> list[list[Any]]:
    """古い分を裏で聞き直し、いま分かっている値を返す。byou = 聞き終わるのを待つ秒。dake = この AI だけ"""
    now = time.time()
    with JOU:
        for ai, (na, _) in KIKU.items():
            if dake in ("", ai) and ai not in IMA and now - KIITA.get(ai, [0])[0] > FURUI and now - DAME.get(ai, 0) > YARINAOSHI and kikeru(ai):
                IMA[ai] = threading.Thread(target=_suru, args=(ai,), daemon=True)
                IMA[ai].start()
        l = [t for ai, t in IMA.items() if dake in ("", ai)]
    for t in l:
        t.join(max(0, now + byou - time.time()))
    with JOU:
        return [[ai, 1, *KIITA[ai][1:], 1] for ai, (na, _) in KIKU.items() if dake in ("", ai) and ai in KIITA and time.time() - KIITA[ai][0] < 86400 and JM.doko(na)]


if __name__ == "__main__":
    t0 = time.time()
    print(waku(100, sys.argv[1] if len(sys.argv) > 1 else ""), round(time.time() - t0, 1), "秒", torinaoshi())
