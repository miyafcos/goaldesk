"""席が裏で動かしているエージェントを、1 体ずつ「何をしていて、どこまで進んだか」に直す。どれも読むだけ。

サブエージェント   会話の記録の隣の subagents フォルダ (Claude)・親の番号の付いた記録 (Codex)
別の CLI           席の環境変数 (mycmux の MYCMUX_PANE_SESSION_ID か、GoalDesk の GOALDESK_SEKI) を引き継いだ codex exec・agy -p・grok -p・claude -p。1 本の台本が 3 体を動かせば 3 行になる
プロセスを数えるのは別スレッド (Mimawari)。PC が混んでいると何秒もかかるので、席の見回りを待たせない
"""
from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any, Iterator

import psutil

import cmd_yomi as CY
import kishu as KS
import kotoba as KO
import moderu as MO
import yomu as Y
import yomu_hoka as YH

CLI = {"codex": "Codex", "agy": "agy", "grok": "Grok", "claude": "Claude", AS.CC: AS.CC, "claude-codex-native": AS.CC}
OOKII = 8_000_000                                # これより大きい記録は、近い所だけを読む
SHIZUKA = 900                                    # 道具を動かしていない記録が、これより長く増えなければ、もう動いていないとみなす
NAGAI = 2 * 3600
HAJIME = 180                                     # CLI は、動き出してからこの秒数の間に記録を作る
ATAI = {"-p", "--profile", "-c", "--config", "-m", "--model", "-s", "--sandbox", "-a", "--ask-for-approval", "-C", "--cd", "--add-dir", "--local-provider", "--enable", "--disable", "-i", "--image"}
EXEC_ATAI = ATAI | {"-o", "--output-last-message", "--output-schema", "--color", "--remote", "--remote-auth-token-env"}
CLAUDE_ATAI = {"--tools", "--allowed-tools", "--allowedTools", "--disallowed-tools", "--disallowedTools", "--model", "--fallback-model", "--effort", "--agent", "--agents",
               "--system-prompt", "--system-prompt-file", "--append-system-prompt", "--append-system-prompt-file", "--prompt", "--prompt-file", "--prompt-json",
               "--input-format", "--output-format", "--json-schema", "--settings", "--setting-sources", "--mcp-config", "--permission-mode", "--permission-prompt-tool",
               "--add-dir", "--plugin-dir", "--session-id", "--max-turns", "--max-budget-usd", "--debug-file", "--name", "-n", "--file", "--betas"}
KAIWA_NO = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
KIRI = {"-p", "--print", "--exec", "--single", "--prompt", "--prompt-file", "--prompt-json"}      # 1 回だけ答えて終わる起動の印
FUTSUU = {"作業している", "コマンドを動かしている", "タスクの一覧を更新している"}      # 中身の分からない言い方。AI が自分で言った言葉があれば、そちらを出す


class Ko(Y.Kaiwa):
    """サブエージェントの記録。親の会話と同じ書き方で、枝の印だけが付いている"""

    def __post_init__(self) -> None:
        super().__post_init__()
        self.kaeshita = False                    # 1 度でも返したか

    def _gyou(self, ln: bytes, at: int, owari: bool | None = None) -> None:
        super()._gyou(ln.replace(b'"isSidechain":true', b'"isSidechain":false', 1), at, owari)
        # GPT の返す道具は結果の行で確定する。他の形式では従来どおり呼び出しでも確定する。
        handback = owari is None and b'"type":"assistant"' in ln and b'"name":"SubagentHandback"' in ln
        if b'"toolEndsTurn":true' in ln or handback:
            self.owatta, self.kaeshita = True, True
            self.aki.clear()


def _hikisuu(a: list[str], atai: set[str]) -> Iterator[tuple[str, str | None]]:
    """-- より前の引数。値がない物 (None) と、空の値を区別する"""
    it = iter(a[1:])
    for x in it:
        if x == "--":
            break
        if x in atai:
            v = next(it, None)
            if v == "--":
                break
            yield x, v
        elif x.startswith("-") and "=" in x:
            k, w = x.split("=", 1)
            yield k, w
        else:
            yield x, None


def ura(ai: str, a: list[str], *, toi_mo: bool = False) -> bool:
    """裏で動く CLI か。親をたどるときだけ、問い合わせも含める"""
    if AS.claude_gata(ai):
        kiri = False
        for k, v in _hikisuu(a, CLAUDE_ATAI):
            if not toi_mo and k == "--tools" and v == "":
                return False
            if k in KIRI:
                kiri = True
        return kiri
    if ai != "Codex":
        return any(x.split("=")[0] in KIRI for x in a[1:])
    jikkou = kari = False
    mode = None
    for k, v in _hikisuu(a, EXEC_ATAI):
        if not jikkou and not k.startswith("-"):
            if k not in ("exec", "e"):
                return k == "review"
            jikkou = True
        elif k == "--ephemeral" and v is None:
            kari = True
        elif k in ("--sandbox", "-s"):
            mode = v
        elif k in ("-c", "--config") and v and v.startswith("sandbox_mode="):
            mode = v.removeprefix("sandbox_mode=")
    return jikkou and (toi_mo or not (kari and mode in ("read-only", '"read-only"')))


def tanomi_arg(ai: str, a: list[str]) -> str:
    """起動の引数に書かれた頼み"""
    if ai == "Codex":
        return a[-1] if len(a) > 2 and not a[-1].startswith("-") and a[-2] not in ATAI and a[-1] not in ("exec", "e", "review", "resume") and not KAIWA_NO.fullmatch(a[-1]) else ""
    i = next((n for n, x in enumerate(a) if x.split("=")[0] in KIRI), -1)
    if i < 0:
        return ""
    w = a[i].partition("=")[2] or (a[i + 1] if i < len(a) - 1 and not a[i + 1].startswith("-") else "")
    if a[i].startswith("--prompt-file") and w:
        try:
            return Path(w).read_text(encoding="utf-8", errors="replace")[:4000]
        except OSError:
            return ""
    return w


def dai(w: str) -> str:
    """頼みの 1 行目を、行の題にする"""
    x = next((re.sub(r"^[#>\s*-]+", "", y).strip() for y in w.split("\n") if y.strip()), "")
    return x if len(x) < 61 else x[:60] + "…"


def ichiran() -> list[tuple[int, int, str]]:
    """動いているプロセスの [番号, 親, 名前]。psutil は 1 つずつ開いて名前を聞くので、600 個で何秒もかかる。Windows では一覧を 1 回で取る"""
    if KS.MAC:
        return [(p.pid, p.info["ppid"] or 0, p.info["name"] or "") for p in psutil.process_iter(["name", "ppid"])]
    import ctypes as C
    from ctypes import wintypes as W

    class Pe(C.Structure):
        _fields_ = [("size", W.DWORD), ("u", W.DWORD), ("pid", W.DWORD), ("heap", C.c_size_t), ("mod", W.DWORD), ("th", W.DWORD), ("oya", W.DWORD), ("pri", C.c_long), ("fl", W.DWORD), ("na", W.WCHAR * 260)]
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = W.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, C.POINTER(Pe)]
    k.CloseHandle.argtypes = [W.HANDLE]
    h, e, r = k.CreateToolhelp32Snapshot(2, 0), Pe(), []
    if h == W.HANDLE(-1).value:
        raise C.WinError(C.get_last_error())
    try:
        e.size = C.sizeof(Pe)
        ok = k.Process32FirstW(h, C.byref(e))
        while ok:
            r.append((e.pid, e.oya, e.na))
            ok = k.Process32NextW(h, C.byref(e))
    finally:
        k.CloseHandle(h)
    return r


def cli_no(x: dict[str, Any]) -> str:
    """別の CLI の番号。プロセスの番号は使い回されるので、始まった時刻を付ける"""
    return f"{x['pid']}-{int(x['t'])}"


class Mimawari:
    """席ごとの裏の CLI を数え続ける。{席 (PTY の番号): [{pid, t, ai, a, home, ko}]}"""

    def __init__(self) -> None:
        self.r: dict[str, list[dict[str, Any]]] = {}
        self.mi: dict[tuple[int, float], dict[str, Any] | None] = {}
        self.mawatta = False

    def hajimeru(self) -> None:
        if not self.mawatta:
            self.mawatta = True
            threading.Thread(target=self.mawaru, daemon=True).start()

    def mawaru(self) -> None:
        while True:
            t = time.time()
            try:
                self.r = self.kazoeru()
            except Exception as e:              # noqa: BLE001  数え損ねで止まらない
                print("裏の CLI を数え損ねた", type(e).__name__, e, flush=True)
            time.sleep(max(3, (time.time() - t) * 4))

    def kazoeru(self) -> dict[str, list[dict[str, Any]]]:
        oya: dict[int, int] = {}
        l = []
        for i, o, n in ichiran():
            oya[i] = o
            if ai := CLI.get(n.lower().removesuffix(".exe")):
                l.append((i, ai))
        mi: dict[tuple[int, float], dict[str, Any] | None] = {}
        cc = {i for i, ai in l if ai == AS.CC}
        for i, ai in l:
            if ai == AS.CLAUDE and oya.get(i) in cc:
                ai = AS.CC
            with contextlib.suppress(psutil.Error, OSError):
                p = psutil.Process(i)
                k = (p.pid, p.create_time())
                mi[k] = self.mi[k] if k in self.mi else self.shiraberu(p, ai, k[1])
        self.mi = mi
        ima = {x["pid"]: x for x in mi.values() if x}
        r: dict[str, list[dict[str, Any]]] = {}
        for x in sorted(ima.values(), key=lambda x: x["t"]):
            if not x.get("toi") and not any(i in ima for i in self.sosen(oya, x["pid"])):      # CLI が自分で動かした分は、その CLI の仕事
                r.setdefault(x["seki"], []).append({**x, "ko": [i for i in oya if i == x["pid"] or x["pid"] in self.sosen(oya, i)]})
        return r

    @staticmethod
    def sosen(oya: dict[int, int], i: int) -> list[int]:
        r: list[int] = []
        while (i := oya.get(i, 0)) and i not in r:
            r.append(i)
        return r

    @staticmethod
    def shiraberu(p: psutil.Process, ai: str, t: float) -> dict[str, Any] | None:
        a = p.cmdline()
        if not ura(ai, a, toi_mo=True):
            return None
        e = p.environ()
        s = SEKI(e.get("GOALDESK_SEKI") or "") or e.get("MYCMUX_PANE_SESSION_ID") or ""
        if s and not ura(ai, a):                 # 問い合わせの下の CLI が、1 体で出ないようにする
            return {"pid": p.pid, "t": t, "toi": True}
        return {"pid": p.pid, "t": t, "ai": ai, "a": a, "home": e.get("CODEX_HOME") or "", "seki": s} if s else None


SEKI: Callable[[str], str] = lambda ban: ""      # GOALDESK_SEKI の値 → 席の番号。kinou_tsunagu.py が、調べる関数を入れる
MW = Mimawari()
_KIROKU: dict[tuple[int, float], tuple[Path | None, float]] = {}
_YOMI: dict[Path, tuple[Y.Kaiwa, float]] = {}
_OYA: dict[Path, tuple[str, str]] = {}           # Codex の記録 → (親の会話, 付いた名前)
_CODEX: tuple[float, list[Path]] = (0.0, [])
_MEMO: dict[Path, dict[str, Any]] = {}


def umare(p: Path) -> float:
    s = p.stat()
    return float(getattr(s, "st_birthtime", s.st_ctime))


def kiroku(x: dict[str, Any]) -> Path | None:
    """CLI が書いている会話の記録。そのプロセスがつかんでいるファイルで決める。つかまない CLI は、同じころにできた記録が 1 つだけのときに限る"""
    k = (x["pid"], x["t"])
    p, t = _KIROKU.get(k, (None, 0.0))
    if p or time.time() - t < (3 if time.time() - x["t"] < HAJIME else 60):
        return p
    ai, h = x["ai"], time.localtime(x["t"])
    if ai == "Codex":
        d = Path(x["home"]) / "sessions" if x["home"] else YH.CODEX
        if "resume" in x["a"] and (s := next((a for a in x["a"][x["a"].index("resume"):] if KAIWA_NO.fullmatch(a)), "")):      # 前の会話の続き。記録は、起動より前にできている
            r = next(d.glob(f"20*/*/*/rollout-*{s}.jsonl"), None)
            _KIROKU[k] = (r, time.time())
            return r
        l = [y for n in (0, 86400) for y in (d / time.strftime("%Y/%m/%d", time.localtime(time.mktime(h) + n))).glob("rollout-*.jsonl")]
    elif ai == "agy":
        l = list((YH.AGY / "conversations").glob("*.db"))
    elif ai == "Grok":
        l = [y / "updates.jsonl" for y in YH.GROK.glob("*/*") if y.is_dir()]
    else:
        l = [y for y in (AS.NE[ai] / "projects").glob("*/*.jsonl")]
    if ai == "Grok":                             # 動いている会話の一覧に、プロセスの番号がある
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            for z in json.loads((YH.GROK.parent / "active_sessions.json").read_text(encoding="utf-8")):
                if z["pid"] in x["ko"] and (r := YH.basho("Grok", z["session_id"])):
                    _KIROKU[k] = (r, time.time())
                    return r
    if ai in ("Grok", "Claude", AS.CC) and (s := next((a.partition("=")[2] or b for a, b in zip(x["a"], [*x["a"][1:], ""]) if a.split("=")[0] in ("--session-id", "--resume", "-r", "-s")), "")):      # 会話の番号を渡した起動
        l = [y for y in l if s in (y.stem, y.parent.name)] or l
        if len(l) == 1:
            _KIROKU[k] = (l[0], time.time())
            return l[0]
    m = []
    for y in l:
        with contextlib.suppress(OSError):
            if x["t"] - 2 <= umare(y) <= x["t"] + HAJIME:
                m.append((umare(y), y))
    m.sort()
    r = next((y for _, y in m[:32] if any(set(YH._tsukamu(z)) & set(x["ko"]) for z in (y, *(y.with_name(n) for n in ("updates.jsonl.lock", "summary.json.lock") if ai == "Grok")) if z.exists())), None)
    if not r and ai in ("Grok", "Claude", AS.CC) and len(m) == 1:
        r = m[0][1]
    if r and ai == "agy":
        r = YH.basho("agy", r.stem)
    _KIROKU[k] = (r, time.time())
    return r


def yomu(ai: str, p: Path) -> Y.Kaiwa | None:
    """記録の続きを読む"""
    now = time.time()
    for q in [q for q, (_, t) in _YOMI.items() if now - t > 600]:
        del _YOMI[q]
    try:
        if p in _YOMI:
            k = _YOMI[p][0]
        else:
            k = Ko(p.stem, p) if AS.claude_gata(ai) else YH.hiraku(ai, p.stem, p)
            if p.stat().st_size > OOKII:
                k.off = YH.ichi(ai, p, now - 3600)
        _YOMI[p] = (k, now)
        while k.tsuzuki():
            pass
    except OSError:
        return None
    return k


def gyou(i: str, ai: str, k: Y.Kaiwa | None, h: float, n: str = "", tano: str = "") -> dict[str, Any]:
    """エージェント 1 体を、画面に渡す形にする"""
    r: dict[str, Any] = {"i": i, "a": ai, "n": n, "h": round(h), "w": "", "s": 0, "mo": "", "u": 1, "p": None, "q": "", "l": []}
    if k:
        te = [y for y in k.te if y.k != "kan"]
        iu = next((y.w for y in reversed(te) if y.k == "iu" and CY.WABUN.search(y.w)), "")
        x = k.ima()
        w = x.w if x and x.k not in ("iu", "kan") and x.w not in FUTSUU else ""
        d = [y["s"] for y in k.dan.values() if y["s"] != "deleted"]
        tano = tano or (k.tano[1] if k.tano else k.say[0]["w"] if k.say else "")
        r.update(w=KO.hitokoto(KO.fuseru(w or iu))[:160] or (x.w if x and x.w in FUTSUU else "考えている"), s=round(k.saigo), u=int(bool(k.aki) or time.time() - k.saigo < 120), mo=k.model if ai == AS.CC else MO.na(k.model),
                 p=[d.count("completed") + d.count("done"), len(d)] if d else None,
                 l=[[round(y.t), KO.hitokoto(KO.fuseru(y.w))[:160]] for y in te[-6:]])
    r["q"] = KO.fuseru(tano.strip())[:400]
    r["n"] = KO.fuseru(n) or dai(r["q"]) or ai
    return r


def ugoiteru(k: Y.Kaiwa | None, p: Path) -> bool:
    try:
        t = time.time() - p.stat().st_mtime
    except OSError:
        return False
    return bool(k) and not k.owatta and t < (NAGAI if k.aki else SHIZUKA)


def memo(p: Path) -> dict[str, Any]:
    """サブエージェントの題と、頼んだ作業の番号"""
    q = p.with_suffix("").with_suffix(".meta.json") if p.name.endswith(".jsonl") else p
    if q not in _MEMO:
        try:
            _MEMO[q] = json.loads(q.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return _MEMO[q]


def sabu_claude(k: Y.Kaiwa) -> list[dict[str, Any]]:
    d = k.path.with_suffix("") / "subagents"
    l: dict[Path, float] = {}
    na: dict[Path, str] = {}                     # Workflow の中の物 → Workflow の番号
    for i, (t, _) in list(k.hai.items()):
        s, _, f = k.haik.get(i, ("", "", ""))
        if s == "a":
            l[d / f"agent-{i}.jsonl"] = t
        elif s == "f" and f:                     # workflow。中のエージェントは、動いている物だけ
            for p in (d / "workflows" / f).glob("agent-*.jsonl"):
                with contextlib.suppress(OSError):
                    if time.time() - p.stat().st_mtime < NAGAI:
                        l[p], na[p] = umare(p), f
    if aki := {i: x.t for i, x in list(k.aki.items()) if x.k == "a"}:      # 親が終わるのを待っている物は、メモにある作業の番号から
        for q in d.glob("agent-*.meta.json"):
            i = str(memo(q).get("toolUseId") or "")
            if i in aki:
                l[q.with_name(q.name.replace(".meta.json", ".jsonl"))] = aki[i]
    tsuzuki = set(mata(d)) - set(l)              # 返したあとで、続きを頼まれた物
    r = []
    for p, t in sorted([*l.items(), *((p, 0.0) for p in tsuzuki)], key=lambda x: x[1]):
        ai = AS.kiroku_ai(k.path)
        x = yomu(ai, p)
        if x and ugoiteru(x, p) and (p not in tsuzuki or x.kaeshita and x.saigo > k.yameta.get(p.stem[6:], 0.0)):      # type: ignore[attr-defined]
            r.append({**gyou(p.stem[6:], ai, x, x.hajime if p in tsuzuki else t, str(memo(p).get("description") or "")), **({"wf": na[p]} if p in na else {})})
    return r


_MATA: dict[Path, tuple[float, list[Path]]] = {}


def mata(d: Path) -> list[Path]:
    """この 15 分に増えたサブエージェントの記録。5 秒に 1 回だけ見る"""
    now = time.time()
    if d not in _MATA or now - _MATA[d][0] > 5:
        r = []
        with contextlib.suppress(OSError):
            for p in d.glob("agent-*.jsonl"):
                if now - p.stat().st_mtime < SHIZUKA:
                    r.append(p)
        _MATA[d] = (now, r)
    return _MATA[d][1]


def oya_codex(p: Path) -> tuple[str, str]:
    """Codex の記録の 1 行目にある (親の会話, 付いた名前)"""
    if p not in _OYA:
        try:
            with open(p, "rb") as f:
                h = f.read(4000)
        except OSError:
            return "", ""
        m, n = re.search(rb'"parent_thread_id":"([^"]+)"', h), re.search(rb'"agent_path":"/root/([^"]+)"', h)
        _OYA[p] = (m[1].decode() if m else "", n[1].decode("utf-8", "replace") if n else "")
    return _OYA[p]


def sabu_codex(sid: str) -> list[dict[str, Any]]:
    """Codex のサブエージェント。記録の 1 行目に、親の会話の番号がある"""
    global _CODEX
    now = time.time()
    if now - _CODEX[0] > 5:
        l = []
        for n in (86400, 0):
            for p in (YH.CODEX / time.strftime("%Y/%m/%d", time.localtime(now - n))).glob("rollout-*.jsonl"):
                with contextlib.suppress(OSError):
                    if now - p.stat().st_mtime < NAGAI:
                        l.append(p)
        _CODEX = (now, l)
    r = []
    for p in _CODEX[1]:
        if oya_codex(p)[0] == sid:
            k = yomu("Codex", p)
            if ugoiteru(k, p):
                r.append(gyou(p.stem[-8:], "Codex", k, umare(p), _OYA[p][1]))
    return r


def narabe(ai: str, sid: str, pty: str, k: Y.Kaiwa | None) -> list[dict[str, Any]]:
    """席 1 つが動かしているエージェント。始めた順"""
    MW.hajimeru()
    r = sabu_claude(k) if AS.claude_gata(ai) and k else sabu_codex(sid) if ai == "Codex" else []
    for x in MW.r.get(pty, []):
        p = kiroku(x)
        a = tanomi_arg(x["ai"], x["a"])
        y = yomu(x["ai"], p) if p else None
        z = gyou(cli_no(x), x["ai"], y, x["t"], tano=a)
        if not z["w"]:
            z["w"] = "動いている"
        r.append(z)
    return sorted(r, key=lambda x: x["h"])


IRO = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")


def deta(f: str) -> list[str]:
    """コマンドの出力の、終わりの 4 行"""
    try:
        with open(f, "rb") as g:
            g.seek(max(0, g.seek(0, 2) - 4000))
            w = g.read().decode("utf-8", "replace")
    except OSError:
        return []
    l = [x.split("\r")[-1].strip() for x in IRO.sub("", w).replace("\ufffd", "").split("\n")]
    return [KO.fuseru(x)[:160] for x in l if x][-4:]


def komando(k: Y.Kaiwa, kagiri: float) -> list[dict[str, Any]]:
    """エージェントではない、裏のコマンドと監視"""
    r = []
    for i, (t, w) in list(k.hai.items()):
        s, _, f = k.haik.get(i, ("x", "", ""))
        if s not in ("a", "f") and time.time() - t < kagiri:
            r.append({"i": i, "n": w, "h": round(t), "l": deta(f) if f else []})
    return r
