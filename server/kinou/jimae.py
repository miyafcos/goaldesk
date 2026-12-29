"""GoalDesk が、自分でセッションを起動する。

CLI (claude・codex・agy・grok) を、ウィンドウの無いターミナルで動かす。
  Windows   見えないコンソール。読み書きは soto_te.py
  Mac       GoalDesk のターミナル (tan_mac.py)。CLI 1 つにつき 1 つ起動し、ソケットで読み書きする
起動したあとの一覧・送信・止める・質問への答えは、mycmux の外のターミナルと同じ手順 (soto.py) に乗る。閉じる・名前を変える・続きから開くのは、ここで起動した物だけ。

data/jimae.json   起動した物 {プロセスの番号: {t: 始まった時刻, ai, na: 名前, tm: ターミナルのソケット, ura: usage を聞くために裏で起動した物, cwd, sid: 会話の番号, mo・ef: モデルと effort,
                  ken: 権限の引数, env: 一緒に使う AI の指定, ban: 環境変数 GOALDESK_SEKI の値}}。サーバーを起動し直しても、動いているセッションを引き継ぐ。sid からあとは、プロセスが無くなったときに続きから開くため (nemuri.py)
data/jimae_tanomi/ 起動するときに渡した頼みの文
"""
from __future__ import annotations

import contextlib
import ctypes as C
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes as W
from pathlib import Path
from typing import Any

import ai_shurui as AS
import kako  # 本体のフォルダを読めるようにする
import agento as AG
from hikae import JOU, Hikae
from soto_te import KAWATTA, onaji

HOME, WIN = Path.home(), sys.platform == "win32"
P, BUN_D = kako.DATA / "jimae.json", kako.DATA / "jimae_tanomi"
NA, PORT = "GoalDesk", 0                         # PORT = このサーバーのポート。kinou_tsunagu.py が入れる
RETSU, GYOU = 140, 50                            # ターミナルの大きさ。選択肢の多い質問も、1 画面に入る
SOKETTO = HOME / ".goaldesk"                      # Mac のターミナルのソケット。道が長いと作れないので、ホームのすぐ下に置く
# mycmux や Claude Code の中から起動されたサーバーの環境変数。渡すと、CLI が自分を子のセッションや mycmux のタブだと思う
TSURERU = re.compile(r"MYCMUX_COLLAB|MYCMUX_SUBAGENT|(?:CODEX|AGY|GROK)_COLLAB$")      # 一緒に使う AI の指定。会話を開き直すときに引き継ぐ
KESU = re.compile(r"_*MYCMUX|(?:CODEX|AGY|GROK)_COLLAB$|GOALDESK_(?:SEKI|PORT|CLI|PYTHON)$|BASH_FUNC_|CLAUDECODE$|CLAUDE_(?:PID|EFFORT)$|CLAUDE_CODE_(?:CHILD|SESSION|ENTRYPOINT|EXECPATH|MESSAGING|SSE_PORT)|AI_AGENT$|TMUX|TERM_|ITERM|LC_TERMINAL")
CWD = re.compile(rb'"cwd":("(?:[^"\\]|\\.)*")')
HAJIMETE = re.compile(r"trust (?:this|the files in this) folder|Do you trust|Select login method|Choose the text style|sign(?:ing)?[ -]in\b|Log in to|login reached its time limit", re.I)      # 初めて使うときの、本人が決める画面


def umare(pid: int) -> int:
    """プロセスが始まった時刻。もう終わっていれば 0。OS が答えなければ -1 (Windows で、メモリが足りないときなど)"""
    if WIN:
        return _umare_win(pid)
    w = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout.strip()
    return int(time.mktime(time.strptime(w))) if w else 0


def _umare_win(pid: int) -> int:
    k = C.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = W.HANDLE
    h = k.OpenProcess(0x00100000 | 0x1000, False, pid)      # SYNCHRONIZE・PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return 0 if C.get_last_error() in (5, 87) else -1      # 87 = その番号のプロセスは無い。5 = 開けない。ここで起動した物は必ず開けるので、番号を使い回した別の物
    try:
        if k.WaitForSingleObject(W.HANDLE(h), 0) != 0x102:      # WAIT_TIMEOUT = まだ動いている。終わったプロセスも、だれかがつかんでいる間は、始まった時刻を答える
            return 0
        t = [W.FILETIME() for _ in range(4)]
        return t[0].dwHighDateTime << 32 | t[0].dwLowDateTime if k.GetProcessTimes(W.HANDLE(h), *map(C.byref, t)) else -1
    finally:
        k.CloseHandle(W.HANDLE(h))


def iru(pid: int, t: int) -> bool:
    """時刻 t に始まったプロセス pid が、まだ動いているか。OS が答えないとき (-1) は、動いているとみなす。終わったとみなすと、同じ会話を 2 つ目のプロセスで開いてしまう"""
    return bool(t and (u := umare(pid)) and (u == t or -1 in (u, t)))


def hitotoori() -> dict[int, tuple[int, str]]:
    """番号 → (親, 名前)。Windows では 1 回の呼び出しで全部とる (psutil は、混んでいると 1 分かかる)"""
    if not WIN:
        r = {}
        for ln in subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=10).stdout.splitlines():
            a, b, c = ln.split(None, 2)
            r[int(a)] = (int(b), c.rsplit("/", 1)[-1])
        return r
    return {i: (o, n) for i, o, n in AG.ichiran()}


def claude_ima(pid: int) -> dict[str, Any]:
    """Claude と claude-codex が自分で書いている、いまの様子 (会話の番号・状態・状態が変わった時刻)。ai = どちらの物か。無いか、書いている途中なら空"""
    for ai, d in AS.sessions_ne():
        with contextlib.suppress(OSError, ValueError):
            o = json.loads((d / f"{pid}.json").read_text(encoding="utf-8"))
            if isinstance(o, dict) and o.get("sessionId"):
                return {**o, "ai": ai}
    return {}


def hontai(pid: int) -> int:
    """ここで起動したプロセス pid のうち、会話を開いている物の番号。claude-codex は、起動した物の中で Claude が動く。別の起動や、裏で動く -p は除く。見つからなければ 0"""
    if (D.get(pid) or {}).get("ai") != AS.CC:
        return pid
    ps = hitotoori()
    for i in _naka(ps, pid):
        if ps.get(i, (0, ""))[1].lower().removesuffix(".exe") == "claude" and ne(ps, i) == pid:
            o = claude_ima(i)
            if o.get("ai") == AS.CC and o.get("kind") == "interactive" and o.get("entrypoint") == "cli":
                return i
    return 0


def hiraiteru(sid: str) -> int:
    """Claude か claude-codex の会話 sid を開いている、動いているプロセスの番号。無ければ 0。異常終了すると、書いた様子だけが残るので、プロセスが同じ物かも見る"""
    for f in [f for _, d in AS.sessions_ne() for f in d.glob("*.json")]:
        if f.stem.isdigit() and (o := claude_ima(int(f.stem))).get("sessionId") == sid and (u := umare(int(f.stem))) and (not WIN or u == -1 or str(o.get("procStart") or u) == str(u)):
            return int(f.stem)
    return 0


def matsu_tojiru(sid: str, byou: float = 15) -> None:
    """会話 sid を開いているプロセスが終わるまで待つ。同じ会話を 2 つのプロセスで開くと、記録が混ざる"""
    t = time.time()
    while i := hiraiteru(sid):
        if time.time() - t > byou:
            raise RuntimeError(f"mycmux rejected the request: この会話は、ほかのプロセス ({i}) がまだ開いている")
        time.sleep(.5)


# ---------- 起動した物の控え ----------
YOMUDAKE = False                                 # 検査用のサーバー。本番と同じ控えを使うので、書かない
D = Hikae(lambda: P, int, lambda: YOMUDAKE)


def ikiteru() -> set[int]:
    """控えにある物のうち、まだ動いているプロセスの番号"""
    l = {i: x["t"] for i, x in list(D.items())}
    if WIN or not l:
        return {i for i, t in l.items() if iru(i, t)}
    w = subprocess.run(["ps", "-o", "pid=,lstart=", "-p", ",".join(map(str, l))], capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout
    return {int(a) for a, b in (ln.split(None, 1) for ln in w.splitlines() if ln.strip()) if int(time.mktime(time.strptime(b.strip()))) == l.get(int(a))}


def ne(oya: dict[int, tuple[int, str]], pid: int) -> int:
    """pid が、ここで起動した物 (かその中) なら、起動したプロセスの番号。違えば 0。oya = 番号 → (親, 名前)"""
    for _ in range(20):
        if (x := D.get(pid)) and iru(pid, x["t"]):
            return pid
        if pid not in oya:
            break
        pid = oya[pid][0]
    return 0


def naka(oya: dict[int, tuple[int, str]], pid: int, n: int) -> bool:
    """CLI の pid が、ここで起動したセッション n の AI が中で動かした物か (codex exec など)。セッションとして出すと、閉じたときに親ごと終わる"""
    def na(i: int) -> str:
        return oya.get(i, (0, ""))[1].lower().removesuffix(".exe")
    ai = na(pid)
    while pid != n:
        pid = oya.get(pid, (n, ""))[0]
        if na(pid) in ("claude", "codex", "agy", "grok") and (na(pid) != ai or ai != "agy"):      # agy は、会話を受け持つプロセスを、同じ名前で自分の下に作る
            return True
    return False


def kakitome(pid: int, **o: str) -> None:
    """起動したあとに分かったこと (会話の番号・モデル・effort) を控える"""
    def kawaru() -> bool:
        x = D.get(pid)
        return bool(x and any(v and x.get(k) != v for k, v in o.items()))
    if kawaru():
        with JOU:
            if kawaru():                         # 鍵を待つ間に、読み直しで入れ替わることがある
                D[pid].update({k: v for k, v in o.items() if v})
                D.nokosu()


def seki(ban: str) -> str:
    """環境変数 GOALDESK_SEKI の値から、席の番号。裏で動く CLI が、どのセッションの物かを見分ける (agento.py)"""
    return next((f"soto:{i}:{x['t']}" for i, x in list(D.items()) if ban and x.get("ban") == ban), "")


# ---------- 起動する ----------
def doko(ai: str) -> str:
    """CLI の場所。無ければ空。ログイン時に起動したサーバーの PATH には、CLI の場所が入っていないことがある"""
    if ai == AS.CC:
        native = HOME / "bin" / "claude-codex-native.exe"
        if WIN and native.is_file():
            return str(native)
        f = shutil.which("claude-codex.exe" if WIN else ai) or shutil.which(ai) or ""
        return "" if f.lower().endswith((".bat", ".cmd")) else f
    f = f"{ai}.exe" if WIN else ai
    l = [HOME / ".local" / "bin" / f, HOME / ".grok" / "bin" / f, HOME / "AppData" / "Local" / "agy" / "bin" / f]
    return next((str(p) for p in l if p.is_file()), "") or shutil.which(ai) or ""


def hikisuu(ai: str, a: dict[str, Any]) -> list[str]:
    """CLI に渡す引数。a = mycmux の pane.spawn_tab と同じ引数。bun = 起動してすぐに渡す文 (Claude だけ)"""
    mo, ef, sid = a.get("model") or "", a.get("effort") or "", a.get("resumeSessionId") or ""
    w = f"Read '{a['promptFile']}' and follow the instructions in it." if a.get("promptFile") else ""
    r = ["--model", mo] if mo else []
    if ai == AS.CC:
        r = ["--backend", "gpt", *r]
    if ai == "codex":
        return [*r, *(["-c", f"model_reasoning_effort={ef}"] if ef else []), "-c", "check_for_update_on_startup=false", *(["resume", sid] if sid else []), *([w] if w else [])]
    if ai == "agy":
        return [*r, *(["-i", w] if w else [])]
    return [*r, *(["--effort" if ai in ("claude", AS.CC) else "--reasoning-effort", ef] if ef else []), *(["--resume", sid] if sid else []), *(["--", str(a["bun"])] if a.get("bun") else [w] if w else [])]


def login_ran(l: list[str], retsu: int) -> dict[str, Any]:
    """ログインの画面なら、開くページ (url) と、コードを貼る欄があるか (moji)。l = 画面の行"""
    w = "\n".join(l)
    if not re.search(r"sign(?:ing)?[ -]in\b|log ?in|authenticate|paste (?:the )?(?:authorization )?code", w, re.I):
        return {}
    r: dict[str, Any] = {}
    for n, x in enumerate(l):
        if m := re.search(r"https://(?:[\w-]+\.)*(?:claude\.ai|claude\.com|anthropic\.com|openai\.com|chatgpt\.com|google\.com|x\.ai|grok\.com)/\S+", x):
            r["url"] = m[0]
            while len(x.rstrip()) >= retsu - 3 and n + 1 < len(l) and re.fullmatch(r"\s*\S+\s*", l[n + 1]):      # 長いアドレスは、右端で折り返している
                n += 1
                x = l[n]
                r["url"] += x.strip()
            break
    if re.search(r"paste (?:the )?(?:authorization )?code", w, re.I):
        r["moji"] = 1
    return r


# 本人が起動するときに付けた、権限の引数。会話を移しても同じ条件で続ける (= は、値が付く物)。フォルダの追加 (--add-dir) は引き継がない。AI が使う前に聞く
KENGEN = {"claude": "--dangerously-skip-permissions --allow-dangerously-skip-permissions --permission-mode=", "agy": "--dangerously-skip-permissions",
          "codex": "--approve-for-me --dangerously-bypass-approvals-and-sandbox --sandbox= -s= --ask-for-approval= -a=", "grok": "--always-approve --permission-mode= --sandbox="}


KENGEN[AS.CC] = KENGEN["claude"]


def kengen(ai: str, l: list[str]) -> list[str]:
    """起動の引数 l のうち、権限の物"""
    r, m, n = [], set(KENGEN[ai].split()), 1
    while n < len(l) and l[n] != "--":
        if l[n] in m or l[n].split("=")[0] + "=" in m and "=" in l[n]:
            r.append(l[n])
        elif l[n] + "=" in m and n + 1 < len(l):
            r += l[n:n + 2]
            n += 1
        n += 1
    return r


def hikisuu_mac(pid: int) -> list[str]:
    """Mac で動いているプロセスの、起動の引数。ps の文字列では、頼みの文の中の字と引数を見分けられないので、OS から 1 つずつ取る"""
    n, b = C.c_size_t(1 << 20), C.create_string_buffer(1 << 20)
    if C.CDLL(None).sysctl((C.c_int * 3)(1, 49, pid), 3, b, C.byref(n), None, 0):      # KERN_PROCARGS2
        return []
    w = b.raw[4:n.value]
    w = w[w.index(b"\0"):].lstrip(b"\0")
    return [x.decode("utf-8", "replace") for x in w.split(b"\0")[:int.from_bytes(b.raw[:4], "little")]]


def kankyou(a: dict[str, Any]) -> dict[str, str]:
    """CLI に渡す環境変数。編成で一緒に使う AI の指定は、mycmux と同じ名前で渡す"""
    e = {k: v for k, v in os.environ.items() if not KESU.match(k)}
    if not WIN and "UTF-8" not in (e.get("LC_ALL") or e.get("LC_CTYPE") or e.get("LANG") or "").upper():      # Finder やログイン時から起動すると、文字コードの指定が無い
        e["LC_CTYPE"] = "UTF-8"
    e.update(TERM="xterm-256color", COLORTERM="truecolor")      # mycmux と同じ値。スタートメニューやログイン時から起動すると TERM が無く、Windows の Claude Code は、入力欄や一覧の「❯」を「>」で描く
    for k, v in a.items():
        if m := re.fullmatch(r"collab(?:(Codex|Agy|Grok)(Model|Effort))?", k):
            e["MYCMUX_COLLAB" + (f"_{m[1].upper()}_{'MODELS' if m[2] == 'Model' else 'EFFORT'}" if m[1] else "")] = str(v)
        elif k == "subagentModel":
            e["MYCMUX_SUBAGENT_MODELS"] = str(v)
    for k in a.get("unset") or []:
        e.pop(k, None)
    return {**e, **(a.get("env") or {})}


def hajimeta(sid: str, cwd: str) -> str:
    """Claude の会話 sid を始めたフォルダ。途中で移ったフォルダ (cwd) から続きを開くと、使ってよいと答えていないフォルダでは、確認の画面で止まる。
    会話の記録は、始めたフォルダの英数字のほかを - にした名前のフォルダに置いてある。その名前に合う物を、cwd とその親・ホーム・記録の中の順に探す。無ければ空"""
    f = next((f for d in AS.kiroku_ne() for f in d.glob(f"*/{sid}.jsonl")), None)

    def au(d: str) -> bool:
        return bool(f and d) and re.sub(r"[^A-Za-z0-9]", "-", d).lower() == f.parent.name.lower() and Path(d).is_dir()
    if d := next((str(x) for x in ([Path(cwd), *Path(cwd).parents] if cwd else []) + [HOME] if au(str(x))), ""):
        return d
    mita: set[bytes] = set()
    with contextlib.suppress(OSError, ValueError):
        if f:
            with open(f, "rb") as h:
                while (ln := h.readline()) and h.tell() < 10_000_000:      # ponytail: 頭の 10MB だけを見る。閉じた会話 665 本では、いちばん遅い物で 5.3MB の所で合った
                    for m in CWD.finditer(ln):
                        if m[1] not in mita:
                            mita.add(m[1])
                            if au(d := str(json.loads(m[1]))):
                                return d
    return ""


def hajimeru(a: dict[str, Any]) -> int:
    """CLI を起動して、プロセスの番号を返す。a = mycmux の pane.spawn_tab と同じ引数"""
    ai, hiki = str((a.get("commandArgv") or [a.get("target")])[0]), list(a.get("commandArgv") or [])[1:]
    exe = doko(ai)
    if not exe:
        raise RuntimeError(f"mycmux rejected the request: {ai} が、この PC に入っていない")
    cwd = str(a.get("cwd") or "")
    if ai in ("claude", AS.CC) and a.get("resumeSessionId"):
        cwd = hajimeta(str(a["resumeSessionId"]), cwd) or cwd
        matsu_tojiru(str(a["resumeSessionId"]))
    cwd = cwd if cwd and Path(cwd).is_dir() else str(HOME)
    ken, sid, e, ban = list(a.get("kengen") or []), str(a.get("sid") or a.get("resumeSessionId") or ""), kankyou(a), uuid.uuid4().hex[:12]
    hiki, e["GOALDESK_SEKI"] = [*ken, *(hiki or hikisuu(ai, a))], ban
    if PORT:                                     # セッションの中の AI が、別のセッションを始めるコマンド (../goaldesk_seki.py)
        e.update(GOALDESK_PORT=str(PORT), GOALDESK_CLI=(Path(__file__).resolve().parents[1] / "goaldesk_seki.py").as_posix(), GOALDESK_PYTHON=Path(sys.executable).as_posix().replace("pythonw.exe", "python.exe"))
    if ai == "codex":                         # 新規・再開・commandArgv の全経路
        hiki = ["-c", "features.fast_mode=false", *hiki]
    with JOU:
        if WIN:
            pid, tm = _windows([exe, *hiki], cwd, e), ""
        else:
            pid, tm = _mac([exe, *hiki], cwd, e)
        t = time.time()
        while (u := umare(pid)) < 0 and time.time() - t < 5:
            time.sleep(.1)
        for i in [i for i in D if not iru(i, D[i]["t"]) and not D[i].get("sid")]:      # もう終わった物。会話のある物は、nemuri.py が引き継ぐ
            D.pop(i)
        moto = {"cwd": cwd, "sid": sid, "mo": str(a.get("model") or ""), "ef": str(a.get("effort") or ""), "ken": ken, "env": {k: v for k, v in e.items() if TSURERU.match(k)}, "tm": tm, "ura": int(bool(a.get("ura")))}
        D[pid] = {"t": u, "ai": ai, "na": str(a.get("label") or ""), "ban": ban, **{k: v for k, v in moto.items() if v}}      # t = 0 は、もう終わった物。iru が「動いていない」と答える
        D.nokosu()
    return pid


def _windows(c: list[str], cwd: str, env: dict[str, str]) -> int:
    """見えないコンソールで起動する。SW_HIDE を付けると、Windows Terminal に引き渡されない"""
    si = subprocess.STARTUPINFO()                # type: ignore[attr-defined]
    si.dwFlags, si.wShowWindow = 1, 0            # STARTF_USESHOWWINDOW・SW_HIDE
    f = 0x10 | 0x20                              # CREATE_NEW_CONSOLE・NORMAL_PRIORITY_CLASS (サーバーの低い優先度を引き継がせない)
    try:
        return subprocess.Popen(c, cwd=cwd, env=env, startupinfo=si, creationflags=f | 0x01000000).pid      # CREATE_BREAKAWAY_FROM_JOB。サーバーを止めても、セッションは残す
    except PermissionError:                      # 抜けられないジョブの中
        return subprocess.Popen(c, cwd=cwd, env=env, startupinfo=si, creationflags=f).pid


# ---------- Mac のターミナル ----------
def _mac(c: list[str], cwd: str, env: dict[str, str]) -> tuple[int, str]:
    """CLI のプロセスの番号と、ターミナルのソケット。ターミナルは別のセッションにして、サーバーを止めても残す"""
    SOKETTO.mkdir(mode=0o700, exist_ok=True)
    s = str(SOKETTO / f"{uuid.uuid4().hex[:12]}.sock")
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).with_name("tan_mac.py")), s, str(RETSU), str(GYOU), cwd, *c], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    assert p.stdout
    w = p.stdout.readline().strip()
    p.stdout.close()
    threading.Thread(target=p.wait, daemon=True).start()      # 終わったターミナルを、サーバーの下に残さない
    if not w:
        raise RuntimeError("mycmux rejected the request: ターミナルを起動できなかった")
    return int(w), s


def _kiku(s: str, **o: Any) -> dict[str, Any]:
    """Mac のターミナルに 1 つ頼む"""
    try:
        with socket.socket(socket.AF_UNIX) as h:     # type: ignore[attr-defined]
            h.settimeout(6)
            h.connect(s)
            h.sendall(json.dumps(o).encode() + b"\n")
            with h.makefile("rb") as f:
                return dict(json.loads(f.readline()))
    except (OSError, ValueError) as e:
        raise RuntimeError("mycmux socket request failed: ターミナルから返事が無い") from e


def mac(k: str, pid: int, **o: Any) -> dict[str, Any]:
    """soto_te.py と同じ頼みを、Mac のターミナルで受ける。ここで起動した物だけ"""
    x = D.get(pid) or {}
    s = x.get("tm")
    if not s:
        raise RuntimeError("mycmux rejected the request: このターミナルは、Mac では読めない")
    if k == "basho":
        return {"ok": True, "exe": NA, "pid": pid, "mado": "", "mieru": False, "dai": ""}

    def miru(_: Any = None) -> dict[str, Any]:
        if o.get("t") not in (None, 0, x["t"]):
            raise RuntimeError(f"{KAWATTA} プロセス")
        return {"ok": True, **_kiku(s, k="yomu")}
    if k == "yomu":
        return miru()
    if "gyou" in o and not onaji(miru, o):
        raise RuntimeError(f"{KAWATTA} 入力欄")
    w = str(o.get("w") or "")
    _kiku(s, k="utsu", w=w, key=str(o.get("key") or ""))
    return {"ok": True, "n": len(w)}


# ---------- 閉じる・名前 ----------
def _naka(oya: dict[int, tuple[int, str]], pid: int) -> list[int]:
    """pid と、その下で動いているプロセス。番号は使い回されるので、親より先に始まった物は子とみなさない。始まった時刻の分からない物の下は、たどらない"""
    r = [pid]
    for i in r:
        if (u := umare(i)) > 0:
            r += [k for k, (o, _) in oya.items() if o == i and k not in r and umare(k) >= u]
    return r


def tojiru(pid: int, oya: dict[int, tuple[int, str]]) -> None:
    """起動したセッションを、中で動いている物ごと終わらせる。oya = 番号 → (親, 名前)"""
    with JOU:
        x = D.get(pid)
        if x and iru(pid, x["t"]):               # 番号が使い回された、別のプロセスは止めない
            naka, t = {i: umare(i) for i in _naka(oya, pid)}, time.time()
            if x.get("tm"):                      # Mac は、ウィンドウを閉じたときと同じ合図を先に送り、CLI に片付けさせる
                with contextlib.suppress(RuntimeError):
                    _kiku(x["tm"], k="owari")
                while iru(pid, x["t"]) and time.time() - t < 3:
                    time.sleep(.1)
            for i, u in naka.items():
                with contextlib.suppress(OSError):      # もう終わった
                    if u > 0 and umare(i) == u:
                        os.kill(i, 9)
            while iru(pid, x["t"]):
                if time.time() - t > 15:
                    raise RuntimeError("mycmux rejected the request: プロセスが終わらない")
                time.sleep(.2)
        if D.pop(pid, None):
            D.nokosu()


def nazukeru(pid: int, na: str) -> None:
    with JOU:
        if pid in D:
            D[pid]["na"] = na
            D.nokosu()


def tanomi_kaku(bun: str) -> str:
    """頼みの文をファイルに置く。長い文や改行を、起動の引数に入れないため"""
    BUN_D.mkdir(exist_ok=True)
    p = BUN_D / f"{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}.md"
    p.write_text(bun, encoding="utf-8", newline="\n")
    return str(p)
