"""mycmux の外で開いている CLI (GoalDesk が起動した物・Windows Terminal・Warp・VS Code・コンソールなど) を、mycmux のセッションと同じ形にして一覧に足す。

narabe()   mycmux の一覧と同じ形の、外のセッションの一覧。番号は「soto:<プロセスの番号>:<始まった時刻>」。プロセスを止めてある物は「neru:<会話の番号>:<止めた時刻>」 (nemuri.py)
Kawari     mycmux の代わり。外のターミナルの画面を読み、字を打つ (soto_te.py)。本体の送信の手順 (okuri.py) を、そのまま使える
Soto       上の 2 つで、本体の Genba (様子を読む) と Todokeru (届ける) を動かし、答えに混ぜる
Jibun      頼みを受けて、新しいセッションを起動する (jimae.py)。起動したあとは、外のターミナルの 1 つとして扱う。
           Mac では、本人が開いたターミナルに字を打てないので、送るときに、会話ごと GoalDesk に移す (utsusu)

プロセスの親をたどって mycmux に着き、自分のウィンドウを持たない物は、mycmux の席なので出さない。スクリプトが起動した物 (claude -p など) も出さない。
"""
from __future__ import annotations

import contextlib
import json
import re
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psutil

import ai_shurui as AS
import jimae as JM
import kako  # noqa: F401  本体のフォルダを読めるようにする
import kotoba as KO
import kura as KU
import nemuri as NE
import okuri as OK
import okuri_moto as OM
import todokeru as TO
import ugoku_seki as US
import yomu as Y
import yomu_hoka as YH
from jimae import claude_ima, hitotoori as _hitotoori
from soto_shita import Te, _dare, _na, cc_ima, hosoku, kakunin_no, kotae_kata, matsu_codex, oya, soroeru, tsukamu
from soto_te import KAWATTA, umare

HOME, WIN = Path.home(), sys.platform == "win32"
MITA_P = kako.DATA / "soto_mita.json"
CLI = {"claude": "claude", "codex": "codex", "agy": "agy", "grok": "grok"}
TANMATSU = {"windowsterminal": "Windows Terminal", "warp": "Warp", "code": "VS Code", "cursor": "Cursor", "windsurf": "Windsurf", "chatgpt": "ChatGPT", "wezterm-gui": "WezTerm", "alacritty": "Alacritty", "tabby": "Tabby", "hyper": "Hyper",
            "idea64": "IntelliJ", "pycharm64": "PyCharm", "terminal": "ターミナル", "iterm2": "iTerm2", "ghostty": "Ghostty", "kitty": "kitty"}
JOU = threading.RLock()
KOTAENAI = 10.0                                  # 打ったキーを CLI が受け取るのを待つ秒
BASHO_FUMEI = "場所が分からない"
ISOGASHII = "{} で作業しているか、確認を待っているので、送っていない。終わってから送る。すぐに送るときは、先に「止める」を押す"
SEN = re.compile("─{4,}")                        # Claude Code の画面の区切り線
TOKIDOKI = 10                                    # 画面を閉じている間に、一覧と会話を読む間隔 (秒)。質問が来たら通知を出し (tsuchi.py)、手の空いたセッションを休ませるため。50 本で、1 回に CPU 0.07 秒 (12/28)


def mycmux_iru() -> bool:
    """mycmux が、この PC で動いているか"""
    return any(_na(x[1]) == "mycmux" for x in _hitotoori().values())


# ---------- 外のターミナルを読み書きする ----------
TE = Te()


class Kawari:
    """mycmux と mycmux-bridge の代わり。席の番号は「soto:<プロセスの番号>:<始まった時刻>」。番号は使い回されるので、読んだ相手と打つ相手が同じかを、時刻まで入れて見分ける"""

    def __init__(self) -> None:
        self.han: dict[str, int] = {}                # 席 → この画面から書いた回数。ターミナルで人が打ったことは分からないので、欄の字で見る
        self.yousu: dict[str, dict[str, Any]] = {}      # 席 → 開いている確認
        self.nemoto: dict[int, int] = {}             # CLI のプロセス → この画面から起動した物なら、起動したプロセス
        self.mae: Callable[[str], object] = str      # 会話の続きを起動する直前に呼ぶ物 (hikkoshi.py が入れる)。起動してはいけなければ RuntimeError
        self.claude: set[str] = set()                # Claude Code (と claude-codex) の席
        self.mita = threading.local()                # d = この処理が最後に見た、入力欄の行とカーソル。文を打つ直前に、変わっていないかを確かめる。kore = この処理が相手にしてよい席

    @staticmethod
    def pid(p: str) -> int:
        return int(p.split(":")[1])

    @contextlib.contextmanager
    def kimeru(self, p: str) -> Iterator[None]:
        """この間は、席 p だけを相手にする。途中で一覧が替わって、別のターミナルになっても、そちらは読まない・打たない"""
        self.mita.kore, self.mita.d = p, {}          # 前の頼みで見た行とは照らさない
        try:
            yield
        finally:
            self.mita.kore = ""

    def te(self, k: str, p: str, **o: Any) -> dict[str, Any]:
        """番号が使い回されていないかを確かめてから、読むか打つ"""
        if NE.sid_of(p):
            raise RuntimeError("mycmux rejected the request: このセッションは、いまプロセスが無い")
        t = int(p.split(":")[2])
        if (x := getattr(self.mita, "kore", "")) and x != p or k == "utsu" and not t:
            raise RuntimeError("mycmux rejected the request: " + ("相手が替わったので、打っていない" if t else "相手のプロセスを確かめられないので、打っていない"))
        try:
            return TE(k, self.pid(p), t=t, **o, **({"font": 1} if WIN and k == "yomu" and (self.ne(p) or self.pid(p) in JM.D) else {}))
        except RuntimeError as e:
            if KAWATTA not in str(e):
                raise
            self.han[p] = self.han.get(p, 0) + 1     # 本人がターミナルで打ったのと同じに扱う
            raise RuntimeError("mycmux rejected the request: 相手の画面が変わったので、打っていない") from e

    def kakikake(self, p: str) -> None:
        """カーソルが欄の頭にあって字が出ているとき、CLI の案内か、本人の書きかけかを、End キーで見分ける。書きかけなら、カーソルが字の終わりへ動くので、このあとの gamen が書いた字として読む"""
        def mieru(r: dict[str, Any]) -> bool:
            y, x = r["kasoru"]
            return 0 <= y < len(r["l"]) and x <= 2 and bool(re.match(r"\s*[❯›>]\s+\S", r["l"][y]))
        if p in self.claude and claude_ima(self.pid(p)).get("status") == "waiting":      # 質問か確認が開いている。入力欄は出ていない
            return
        if mieru(self.te("yomu", p)):
            self.te("utsu", p, w="", key="end")
            t, n = time.time(), 0
            while n < 12:                            # CLI が End を受け取ってから 12 回見て、動かなければ案内。PC が混んでいると、受け取るまでに何秒もかかる
                time.sleep(.12)
                if not mieru(r := self.te("yomu", p)):
                    return
                n = n + 1 if not r["nokori"] else 0
                if not n and time.time() - t > KOTAENAI:
                    raise RuntimeError("mycmux rejected the request: ターミナルが応えないので、書きかけがあるかを確かめられない")

    def gyou(self, p: str, l: list[str]) -> list[str]:
        return [soroeru(w) for w in l] if WIN and p in self.claude else l

    def gamen(self, p: str) -> dict[str, Any]:
        r = self.te("yomu", p)
        g, (y, x) = self.gyou(p, r["l"]), r["kasoru"]
        l = [OM.haba(w) for w in g]
        self.mita.d = {p: {"gyou": r["l"][y] if 0 <= y < len(l) else "", "kasoru": [y, x]}}      # 打つ直前に本物の画面と照らすので、そろえる前の字
        if 0 <= y < len(l) and x <= 2 and (m := re.match(r"\s*[❯›>]\s", g[y])):      # 薄い字かは読めない。カーソルが欄の頭にあれば、出ている字は CLI の案内とみなす。送る前には、kakikake で確かめる
            l[y] = [[0, 1, m[0].rstrip(), None, None, 0], *([z[0] + m.end(), z[1], z[2], None, None, OM.USUI] for z in OM.haba(g[y][m.end():]))]
        return {"lines": l, "rows": len(l), "cols": r["retsu"], "cursor": {"row": y, "col": x, "visible": True}, "atBottom": True}

    def send_request(self, na: str, a: dict[str, Any]) -> Any:
        p = str(a.get("sessionId") or "")
        if na == "pane.screen":
            return self.gamen(p)
        if na == "pane.read":
            return {"lines": self.gyou(p, self.te("yomu", p)["l"]), "sessionId": p}
        if na == "pane.send_text":
            mita = getattr(self.mita, "d", {}).pop(p, {})
            self.te("utsu", p, w=a.get("text") or "", key=a.get("key") or "", **(mita if a.get("text") else {}))
            self.han[p] = self.han.get(p, 0) + 1
            return {"sent": True, "textWritten": bool(a.get("text")), "enterWritten": a.get("key") == "enter", "outcome": "ok", "ok": True, "confirmed": True}
        if na == "pane.spawn_tab":
            if not a.get("mita"):                    # 鍵を持ったまま mycmux と話さないように、先に確かめてから呼ぶことがある (nemuri.okosu)
                self.mae(str(a.get("sid") or a.get("resumeSessionId") or next(iter((a.get("commandArgv") or [])[2:3]), "")))      # agy の会話の番号は、引数の中にある
                if a.get("target") == "codex" and a.get("resumeSessionId"):
                    matsu_codex(str(a["resumeSessionId"]))
            pid = JM.hajimeru(a)
            for _ in range(20 if WIN else 0):        # 起動した直後は、まだつなげないことがある。小さいままでも動くので、変えられなくても続ける
                with contextlib.suppress(RuntimeError):
                    TE("ookisa", pid, haba=JM.RETSU, takasa=JM.GYOU)
                    threading.Thread(target=hosoku, args=(TE, pid, JM.D[pid]["t"]), daemon=True).start()
                    break
                time.sleep(.2)
            return {"sessionId": f"soto:{pid}:{JM.D[pid]['t']}"}
        if na in ("pane.close_tab", "pane.rename_tab") and (i := NE.sid_of(p)):
            if na == "pane.rename_tab":
                NE.nazukeru(i, a["label"])
            else:
                with contextlib.suppress(RuntimeError):      # 同じ会話のタブが mycmux に残っていると、閉じたのに、休止した席として一覧に戻る
                    self.mae(i)
                NE.nuku(i)
            return {}
        if na == "pane.rename_tab" and (n := self.ne(p)):
            JM.nazukeru(n, a["label"])
            return {}
        if na == "pane.close_tab" and (n := self.ne(p)):
            with JM.JOU:                             # 起動したばかりの物は、休んでいるセッションの控えにもまだある。残すと、閉じたのに一覧へ戻る
                i = str((JM.D.get(n) or {}).get("sid") or "")
                JM.tojiru(n, _hitotoori())
                NE.nuku(i)
            return {}
        raise RuntimeError(f"mycmux rejected the request: {na} は、mycmux の外では使えない")

    request = send_request
    write_prompt = staticmethod(JM.tanomi_kaku)

    def ne(self, p: str) -> int:
        """席 p が、この画面から起動した物なら、起動したプロセスの番号。違えば 0"""
        return self.nemoto.get(self.pid(p), 0)

    def answer_ask(self, p: str, k: dict[str, Any], expected_target: dict[str, Any]) -> dict[str, Any]:
        """Claude の質問に答える。画面を 1 手ずつ確かめる手順は、mycmux-bridge の物をそのまま使う"""
        f = self

        class Kotae(kotae_kata().Bridge):           # type: ignore[misc, name-defined]
            def _exact_registry_entry(self, p: str) -> dict[str, Any]:
                return f._exact_registry_entry(p)

            def _status_entry(self, p: str) -> dict[str, Any]:
                return f._status_entry(p)

            def read(self, p: str, lines: int = 0) -> dict[str, Any]:      # mycmux は、行の頭の空白と空の行を外して返す
                return {"lines": [w for x in f.read(p)["lines"] if (w := x.strip())]}
        return Kotae(self.send_request).answer_ask(p, k, expected_target=expected_target)      # type: ignore[no-any-return]

    @staticmethod
    def _exact_registry_entry(p: str) -> dict[str, Any]:
        return {"tab_id": p, "session_id": p}

    def read(self, p: str) -> dict[str, Any]:
        return self.send_request("pane.read", {"sessionId": p})

    def _status_entry(self, p: str) -> dict[str, Any]:
        if (o := claude_ima(self.pid(p))).get("status"):      # 一覧は数秒おきなので古い。キーを打つ直前に、いま開いている確認を見直す
            # 「/model」などの一覧は、許可でも質問でもない (mycmux も数えない)。数えると、この画面が自分で開いた一覧まで操作できない。開いている間は入力欄が無いので、文は送られない
            self.yousu[p] = kakunin_no("" if o.get("waitingFor") == "dialog open" else o["status"], o.get("statusUpdatedAt"), self.yousu.get(p) or {})
        a = self.yousu.get(p) or {}
        if a and (t := getattr(self.mita, "toi", ("", "")))[0] == p:      # 質問に答えている途中。番号を質問の物に固定する (時刻は、答えている間にも変わる)
            a = {**a, "kind": "input", "attention_id": t[1]}
        return {"input_revision": self.han.get(p, 0), "session_id": p, "view": {"session_id": p, "lifecycle": "alive", "health": "fresh", "session_epoch": 0, "session_revision": 0, "attention": {**a, "sources": ["hook"]} if a else {"kind": "none", "attention_id": None, "sources": []}}}

    @staticmethod
    def _send_args(p: str, text: str = "", key: str = "", state: Any = None) -> dict[str, Any]:
        return {"sessionId": p, "text": text, "key": key}


# ---------- 一覧 ----------
class Ichiran:
    def __init__(self, k: Kawari) -> None:
        self.k = k
        self.basho_m: dict[int, str] = {}
        self.dare_m: dict[int, bool] = {}
        self.soto_m: dict[int, bool] = {}
        self.codex_t, self.codex_th, self.t0 = 0.0, threading.Thread(), 0.0
        self.codex_m: dict[Path, tuple[float, int, str]] = {}      # 記録のファイル → (調べた時刻, つかんでいるプロセス, 会話の番号)
        self.codex_n = 0                             # 8 日より前の記録を、どこまで調べたか
        self.umare: dict[int, int] = {}              # 前に見た CLI のプロセス → 始まった時刻

    def soto_da(self, P: dict[int, tuple[int, str]], pid: int) -> bool:
        """mycmux の外か。mycmux の席から起動しても、自分のウィンドウを開いていれば外とみなす"""
        if pid not in self.soto_m:
            n = JM.ne(P, pid)
            self.k.nemoto[pid] = 0 if n and JM.naka(P, pid, n) else n
            self.soto_m[pid] = bool(self.k.nemoto[pid]) or not n and "mycmux" not in oya(P, pid)
            if not self.soto_m[pid] and WIN:
                if time.time() - self.t0 > 1:        # mycmux の中の何十本もを 1 度に調べると、何十秒もかかる。残りは次の一覧で調べ、ほかのセッションを待たせない
                    return bool(self.soto_m.pop(pid))
                with contextlib.suppress(RuntimeError):
                    x = TE("basho", pid)
                    self.soto_m[pid] = bool(x["mieru"]) and _na(x["exe"]) != "mycmux"
        return self.soto_m[pid]

    def basho(self, P: dict[int, tuple[int, str]], pid: int) -> str:
        """どのターミナルで開いているか。スクリプトが裏で動かしていて、映しているウィンドウが無い物は空"""
        if pid in self.basho_m:
            return self.basho_m[pid]
        if n := self.k.nemoto.get(pid):              # usage を聞くために裏で起動した物は、出さない
            r = self.basho_m[pid] = "" if JM.D.get(n, {}).get("ura") else JM.NA
            return r
        r = next((TANMATSU[x] for x in oya(P, pid) if x in TANMATSU), "")
        if not r and WIN:                            # Windows 11 では、親をたどってもターミナルに着かないことがある。ウィンドウの持ち主を見る
            try:
                x = TE("basho", pid)
            except RuntimeError:                     # 画面に触れない。次に見たときに調べ直す
                return ""
            r = TANMATSU.get(_na(x["exe"]), "") or ("コンソール" if x["mieru"] else "")
            if not r:
                return ""
        r = self.basho_m[pid] = r or BASHO_FUMEI
        return r

    def _g(self, P: dict[int, tuple[int, str]], pid: int, kind: str, sid: str, na: str = "", cwd: str = "", st: str = "", toki: Any = None, machi: str = "") -> dict[str, Any]:
        b, n = self.basho(P, pid), self.k.nemoto.get(pid, 0)
        p = f"soto:{pid}:{self.umare.get(pid, 0)}"
        if kind.startswith("claude"):
            self.k.claude.add(p)
        if n:
            JM.kakitome(n, sid=sid)
        self.k.yousu[p] = kakunin_no(st, toki, self.k.yousu.get(p) or {})
        return {"session_id": p, "agent_kind": kind, "agent_session_id": sid, "lifecycle": "alive", "ui_state": {"busy": "working", "shell": "idle"}.get(st, st), "attention": "" if st != "waiting" else "input" if machi == "input needed" else "approval", "na": JM.D.get(n, {}).get("na") or na, "cwd": cwd,
                "workspace": {"name": "" if n else b}, "soto": b, "tsu": f"ji:{sid}" if n else f"{p}:{sid}", "yomu": int(not n and b == "ChatGPT"), "utsu": int(not n and not WIN and b != "ChatGPT"), "ji": int(bool(n))}

    def narabe(self, shitteru: set[str]) -> list[dict[str, Any]]:
        """shitteru = mycmux の一覧にある会話の、8 字の番号"""
        P, self.t0 = _hitotoori(), time.time()
        JM.D.yominaosu()
        mae, self.umare = self.umare, {i: umare(i) if WIN else JM.D[i]["t"] if i in JM.D else 1 for i, x in P.items() if _na(x[1]) in CLI}
        onaji = {i for i, t in self.umare.items() if t and mae.get(i, t) == t}      # 番号が使い回された物は、前に調べたことを捨てる
        self.basho_m = {i: b for i, b in self.basho_m.items() if i in onaji}
        self.dare_m = {i: b for i, b in self.dare_m.items() if i in onaji}
        self.soto_m = {i: b for i, b in self.soto_m.items() if i in onaji}
        self.k.nemoto = {i: n for i, n in self.k.nemoto.items() if i in onaji}
        self.codex_m = {f: x for f, x in self.codex_m.items() if not x[1] or x[1] in onaji}
        kou = {i: CLI[_na(x[1])] for i, x in P.items() if _na(x[1]) in CLI and self.soto_da(P, i) and self.basho(P, i)}
        r = [*self._claude(P, kou), *self._codex(P, kou), *self._agy(P, kou), *self._grok(P, kou)]
        ne = NE.narabe({x["agent_session_id"] for x in r})
        self.k.nemoto.update({i: i for x in ne if not x.get("ne") for i in [Kawari.pid(x["session_id"])]})      # 起動したばかりで、CLI がまだ会話を開いていない物
        r += ne
        return [x for x in r if YH.mijika(x["agent_session_id"]) not in shitteru]

    def _claude(self, P: dict[int, tuple[int, str]], kou: dict[int, str]) -> list[dict[str, Any]]:
        r = []
        cc = {}
        for ai, d in AS.sessions_ne():
            for f in d.glob("*.json"):
                if not f.stem.isdigit() or kou.get(int(f.stem)) != "claude":
                    continue
                with contextlib.suppress(OSError, ValueError):
                    o = json.loads(f.read_text(encoding="utf-8"))
                    if not isinstance(o, dict) or o.get("kind") != "interactive" or o.get("entrypoint") != "cli" or not o.get("sessionId"):
                        continue
                    sid = o["sessionId"]
                    x = self._g(P, int(f.stem), ai.lower(), sid, o.get("name") or "", (o.get("cwd") or "").replace("\\", "/"), o.get("status") or "", o.get("statusUpdatedAt"), o.get("waitingFor") or "")
                    if ai != AS.CC:
                        r.append(x)
                    elif sid not in cc or x["ji"] > cc[sid]["ji"]:
                        cc[sid] = x
        return [*r, *cc.values()]

    def _codex(self, P: dict[int, tuple[int, str]], kou: dict[int, str]) -> list[dict[str, Any]]:
        """Codex は、開いている会話の記録をつかんだままにする。つかんでいるプロセスで見分ける"""
        pid = {i for i, k in kou.items() if k == "codex"}
        if pid and time.time() - self.codex_t > 10 and not self.codex_th.is_alive():      # 初めは何百本も調べて、1 分近くかかる。ほかのセッションを待たせない
            self.codex_th = threading.Thread(target=self._codex_miru, args=(pid,), daemon=True)
            self.codex_th.start()
        l = [(i, sid) for _, i, sid in list(self.codex_m.values()) if i in pid and sid]
        l += [(i, sid) for i in sorted(pid - {i for i, _ in l}) if (sid := str((JM.D.get(self.k.nemoto.get(i, 0)) or {}).get("sid") or ""))]      # サーバーを起動し直したすぐあとは、まだ調べ終わっていない。この画面から起動した物は、控えの会話とみなす
        return [{**g, "yomu": 1, "utsu": 0} if not g["ji"] and self.ura(i) else g for i, sid in l for g in [self._g(P, i, "codex", sid)]]

    def ura(self, pid: int) -> bool:
        """ほかのプログラム (Claude・VS Code など) が動かしている Codex か。文を打つ画面が無く、止めると、そのプログラムの仕事も止まるので、見るだけにする"""
        if pid not in self.dare_m:
            try:
                self.dare_m[pid] = not {"exec", "mcp-server", "app-server"}.isdisjoint(psutil.Process(pid).cmdline()[1:])
            except psutil.Error:                     # 次に見たときに調べ直す
                return False
        return self.dare_m[pid]

    def _codex_miru(self, pid: set[int]) -> None:
        """pid の Codex が、どの会話の記録をつかんでいるかを調べ直す"""
        now, hi = time.time(), sorted(YH.CODEX.glob("20*/*/*"))
        l = [f for d in hi[-7:] for f in d.glob("rollout-*.jsonl")]
        m = {f: x for f, x in list(self.codex_m.items()) if (x[1] in _dare([f]) if x[1] in pid else now - x[0] < 60)}      # つかんだままかを毎回見る (同じプロセスが、別の会話を開き直すことがある)。だれもつかんでいない物は、1 分ごとに調べ直す
        l = [f for x in list(JM.D.values()) if x.get("ai") == "codex" and (f := YH.basho("Codex", str(x.get("sid") or ""))) and f not in m] + sorted((f for f in l if f not in m), key=lambda f: -f.stat().st_mtime)[:200]
        if pid - {x[1] for x in m.values() if x[2]}:      # 会話の分からない Codex が残っている。古い日の記録も、新しい方から 200 本ずつ調べる
            furui = [f for d in reversed(hi[:-7]) for f in sorted(d.glob("rollout-*.jsonl"), reverse=True)]
            l += [f for f in furui[self.codex_n:self.codex_n + 200] if f not in m]
            self.codex_n = self.codex_n + 200 if self.codex_n + 200 < len(furui) else 0
        for f in tsukamu(list(dict.fromkeys(l)), pid, m, now):
            with contextlib.suppress(OSError, ValueError, KeyError), open(f, encoding="utf-8") as h:
                o = json.loads(h.readline())["payload"]
                if not isinstance(o.get("source"), dict):      # dict = サブエージェントの会話
                    m[f] = (now, m[f][1], o["id"])
        self.codex_m, self.codex_t = m, time.time()

    def _agy(self, P: dict[int, tuple[int, str]], kou: dict[int, str]) -> list[dict[str, Any]]:
        pid = {i for i, k in kou.items() if k == "agy"}
        if not pid:
            return []
        YH.agy_no_seki()                             # 起動ごとの記録を読み進める。中の控えに [位置, 席, 会話, プロセス] が入る
        return [self._g(P, z[3], "agy", z[2]) for z in list(YH._AGY.values()) if z[3] in pid and z[2]]

    def _grok(self, P: dict[int, tuple[int, str]], kou: dict[int, str]) -> list[dict[str, Any]]:
        try:
            l = json.loads((HOME / ".grok" / "active_sessions.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [self._g(P, x["pid"], "grok", x["session_id"], "", str(x.get("cwd") or "").replace("\\", "/")) for x in l if kou.get(x.get("pid")) == "grok"]


# ---------- 本体の Genba を、外のセッションだけで動かす ----------
class Genba(US.Genba):
    yonda = False                                    # この PC の一覧を、1 回でも読めたか (noko.py が使う)
    yomudake = True                                  # 会話のまとめ (kura.json) は、本体だけが書く

    def __init__(self, hon: US.Genba | None = None) -> None:
        self.hon = hon                               # 本体。会話のまとめを持っている
        self.jou, self.ver, self.z = threading.RLock(), int(time.time()), {}      # 版は時刻から始める。起動し直しても、画面が持つ版より大きい
        self.ichi, self.kver, self.rver = KU.seki_ichiran(), {}, {}
        self.seki, self.jun, self.tanomi, self.tojita, self.kaeta, self.sokone, self.files = {}, [], {}, set(), {}, {}, {}
        self.nemu, self.nemu_deta = {}, set()        # 休止は mycmux の席だけにある。ここでは空のまま
        self.tsu = hon.tsu if hon else US.TG.Tsunagari(US.DATA / "oyako.json")      # 別のタブの作業者。決めるのは本体で、ここは読むだけ
        self.mita = {}
        with contextlib.suppress(OSError, ValueError, TypeError):      # 読めなくても、サーバーは起動する。報告が、まだ読んでいない物に戻るだけ
            self.mita.update(json.loads(MITA_P.read_text(encoding="utf-8")))
        self.tomare, self.aya, self.t_ichiran = threading.Event(), "", 0.0
        self.t_files = self.t_hoka = self.t_kaku = 9e15      # 記録の一覧の取り直し・席でない会話・保存は、本体がしている
        self.b = self.cli = Kawari()
        self.jou_n, self.jou_i = threading.Lock(), threading.Lock()
        self.l, self.shitteru = Ichiran(self.b), None      # shitteru = 本体の一覧。まだ読んでいなければ None
        self.toi_mita: dict[str, list[Any]] = {}     # 確認を待っているセッション → [確認の番号, 画面を読んだ回数, 読んだ時刻, 質問の画面か]
        self.utsutta: set[str] = set()               # mycmux から移した会話 (hikkoshi.py)。本体の一覧から消えるより先に、こちらの一覧に入れておく

    def narabe(self) -> list[dict[str, Any]]:
        if self.shitteru is None:
            return []
        with self.jou_n:                             # 一覧の見回りと、起動したセッションを待つ処理が、同時に呼ぶ
            self.utsutta &= self.shitteru            # 本体の一覧からも消えた。あとで mycmux で開き直したときは、本体の分を出す
            l = self.l.narabe(self.shitteru - self.utsutta)
        for x in l:                                  # 本体は Claude の記録を全部の一覧から引く。ここでは、要る物だけを探す
            s = x["agent_session_id"]
            ai = US.AI_NA.get(x["agent_kind"], "")
            if AS.claude_gata(ai) and s not in self.files:
                d = AS.NE[ai] / "projects"
                f = d / re.sub(r"[^A-Za-z0-9]", "-", x["cwd"].replace("/", "\\") if WIN else x["cwd"]) / f"{s}.jsonl"
                if f.is_file() or (f := next(d.glob(f"*/{s}.jsonl"), None)):
                    self.files[s] = f
        return l

    def utsusu(self, i: str) -> None:
        """会話 i のまとめを、本体から写す。無いまま開くと、記録を 12/8 から全部読む。サーバーを起動し直すたびに、大きい会話で何分もかかる"""
        if self.hon and i in self.hon.z:
            with self.hon.jou:
                w = json.dumps(self.hon.z[i])
            self.z[i] = json.loads(w)
            self.watashinaosu(i)

    def watashinaosu(self, i: str) -> None:
        """会話 i を、画面に初めから渡し直す。受け持ちが本体から替わる前後の分が、抜けないように"""
        with self.jou:
            self.ver += 1
            if i in self.z:
                self.kver[i], self.rver[i] = self.ver, (self.ver, 0, 0)
            for s in self.seki.values():
                if s.id == i:
                    s.ver = self.ver

    def yomikomi(self, s: US.Seki) -> None:
        if s.id not in self.z:
            self.utsusu(s.id)
        super().yomikomi(s)

    def oitsuku(self, i: str, z: dict[str, Any], k: Y.Kaiwa) -> bool:
        """ログに出す会話は、本体のまとめ (kura.json) にも入れる。入れないと、閉じてサーバーを起動し直したあとに、ログから消える"""
        r = super().oitsuku(i, z, k)
        if r and self.hon and i not in self.hon.z:
            self.hon.morau(self.z[i])
        return r

    def sagasu(self) -> dict[str, Path]:
        return self.files                            # 全部の一覧は取り直さない

    def ichiran(self) -> None:
        with self.jou_i:                             # 見回りと、休ませた・頼まれたときの取り直しが重なると、古い一覧が後から入る
            k, yomeru = self.b, self.shitteru is not None
            try:
                super().ichiran()
                self.yonda = self.yonda or (yomeru and not self.aya)
            finally:
                if self.b is not k:                  # 一覧を取り損ねると、本体は mycmux につなぎ直そうとする。ここでは、外のターミナルのままにする
                    self.b = self.cli = k
                    print("外のターミナルの一覧を取り損ねた", self.aya, flush=True)

    def tsunagu_gamen(self) -> None:
        pass

    def ikiteru(self, p: str) -> bool:
        return p not in self.tojita and Kawari.pid(p) in JM.ikiteru()

    def kakunin(self, s: US.Seki) -> str:
        """外の席は、入力欄が映っていれば答えを待っていない。

        質問 (input) は、ふつうは会話の記録から読む (toi_hiraki)。Claude Code 2.1.358 は、開いた質問を記録に書かず、閉じたときに書くことがある。その間は、ターミナルの画面から選んでもらう"""
        k = str(s.g.get("attention") or "")
        if not k or (s.k and s.k.toi_hiraki()):
            s.kaku = ("", 0.0)
            return ""
        if s.kaku[0] != k:
            s.kaku = (k, time.time())
        if time.time() - s.kaku[1] <= 2:
            return ""
        return "input" if k == "approval" and self.toi_gamen(s) else k

    def toi_gamen(self, s: US.Seki) -> bool:
        """確認を待っている Claude のターミナルに出ているのは、質問か。Haiku 5.5 の質問は、記録に出ないうえに、待っている理由にも質問と書かれないことがある。描き終わる前のこともあるので、確認 1 つにつき 3 回まで読む"""
        p = s.g["session_id"]
        if not AS.claude_gata(s.ai) or s.g.get("utsu") or s.g.get("yomu"):      # 画面を読めない
            return False
        i = str((self.b.yousu.get(p) or {}).get("attention_id"))
        m = self.toi_mita.get(p)
        if not m or m[0] != i:
            m = self.toi_mita[p] = [i, 0, 0.0, False]
        if not m[3] and m[1] < 3 and time.time() - m[2] > 3:
            m[1], m[2] = m[1] + 1, time.time()
            with contextlib.suppress(RuntimeError, OSError):
                l = [w for x in self.b.read(p)["lines"] if (w := x.strip())]
                n = max((n for n, w in enumerate(l) if SEN.fullmatch(w)), default=-1)      # 質問の欄は、最後の区切り線の下に出る
                m[3] = "".join(l[n + 1:n + 2]).startswith(("Ask · ", "Ask  "))
        return bool(m[3])

    def gata(self, s: US.Seki) -> dict[str, Any]:
        ne = s.g.get("ne")
        if ne:
            NE.tomatta(self, s)
        r = {**super().gata(s), "soto": s.g["soto"], "tsu": s.g["tsu"], **({"yomu": 1} if s.g["yomu"] else {}), **({"utsu": 1} if s.g["utsu"] else {}), **({"ji": 1} if s.g["ji"] else {})}
        if ne:
            return NE.kasaneru(self, s, r)
        if s.g["ji"] and s.ai != "agy":          # agy の記録のモデルは、起動の引数に使えない
            JM.kakitome(self.b.ne(s.g["session_id"]), mo=r["mid"], ef=r["ef"])
        return r

    def yomi(self, i: str, t: float) -> None:
        with self.jou:                               # 2 つの画面から同時に来ると、古い方で上書きする
            super().yomi(i, t)
            KU.nokosu(self.mita, MITA_P)


class Jibun(TO.Todokeru):
    """mycmux の席を開く手順 (todokeru.py) のまま、この PC でセッションを起動する。hon = mycmux のセッションに届ける物。会話のまとめと、頼んだ物の控えは、そちらと同じ物を使う"""

    def __init__(self, gb: Genba, okuranai: bool, hon: TO.Todokeru) -> None:
        super().__init__(gb, True)                   # True で作るのは、本体の控え (kitei.json) を 2 つ目に読まないため
        self.okuranai, self.hon, self.kitei = okuranai, hon, hon.kitei
        gb.tanomi = hon.gb.tanomi
        self.dame: dict[str, str] = {}               # 起動した席 → 会話を始められなかった理由
        self.hajime: dict[str, US.Seki] = {}         # 初めて使うときの確認かログインを待っている席。会話がまだ無いので、一覧には出ない
        self.neru = NE.Nemuri(self)
        self.owaraseru: Callable[[US.Seki, int, str, bool], str] = lambda *a: "移す機能が動いていないので、送っていない"      # hikkoshi.py が入れる

    def _heya(self) -> str:
        return ""

    def tanomu(self, *a: Any, **k: Any) -> dict[str, Any]:
        i = str(k.get("tsuzuki") or (a[6] if len(a) > 6 else ""))
        if i and not self._seki(i) and any(YH.mijika(x) == i for x in list(NE.N)):      # 休んでいるのに、まだ一覧に出ていない (mycmux が終わったすぐあとなど)
            self.gb.ichiran()
        if i and i not in self.gb.z:                 # 閉じた会話のまとめは、本体が持っている
            self.gb.utsusu(i)
        r = super().tanomu(*a, **k)
        if w := self.dame.pop(str(r.get("pty") or ""), ""):
            return {"ok": False, "w": w}
        if h := next((s for s in self.hajime.values() if s.g["session_id"] == r.get("pty")), None):
            r = {k: x for k, x in r.items() if k not in ("mata", "matsu")}      # 本人が済ませるまで進まないので、自動でやり直さずに知らせる
            return {**r, "hajimete": h.id, "w": f"{h.ai} が、初めて使うときの確認かログインを待っている"}
        if not r["ok"] and "rejected the request: " in str(r.get("aya")):      # CLI が入っていない、など
            r["w"] += "。" + str(r["aya"]).split("request: ", 1)[1]
        return r

    def _mou(self, l: list[dict[str, Any]], sid: str, i: str) -> list[dict[str, Any]]:
        """続きのために起動して、まだ会話の番号が付いていない物も数える。一覧 (narabe) には番号が付くまで出ないので、数えないと、同じ会話の CLI を 2 つ目に起動する"""
        r, p = super()._mou(l, sid, i), self.hiraki.get(i, ("",))[0]
        if r or not p or p in self.gb.tojita or any(y["session_id"] == p for y in l):
            return r
        n = Kawari.pid(p)
        return [{"session_id": p, "lifecycle": "alive"}] if n in JM.D and JM.umare(n) == JM.D[n]["t"] else r

    def _machi(self, pty: str, ai: str = "Claude", fu: str = "", t0: float = 0, byou: float = 70) -> str:
        """会話が始まるまで待つ。初めて使う PC では、CLI がフォルダの確認やログインの画面で止まるので、そこで分かるようにする"""
        n, t = Kawari.pid(pty), time.time()
        self.hajime = {i: s for i, s in self.hajime.items() if JM.iru(p := Kawari.pid(s.g["session_id"]), JM.D.get(p, {}).get("t", 0))}
        while time.time() - t < byou:
            time.sleep(.5)
            if not JM.iru(n, JM.D.get(n, {}).get("t", 0)):
                self.dame[pty] = f"{ai} が、起動してすぐに終わった"
                return ""
            with contextlib.suppress(Exception):     # 立ち上がりの途中。もう一度見る
                if s := (cc_ima(n) if ai == AS.CC else claude_ima(n)).get("sessionId") if AS.claude_gata(ai) else "":      # 一覧は、PC が混んでいると何秒もかかる
                    return str(s)
                if ai in ("Codex", "agy") and fu and (s := YH.fumi_no_kaiwa(ai, Path(fu).name, t0)):
                    return s
                if x := next((y for y in self.gb.narabe() if self.gb.b.ne(y["session_id"]) == n and (ai != AS.CC or y.get("agent_kind") == AS.CC) and y.get("agent_session_id")), None):
                    return str(x["agent_session_id"])
                if f"h{n}" not in self.hajime and time.time() - t > 6 and JM.HAJIMETE.search("\n".join(self.gb.b.read(pty)["lines"])):
                    self.hajime[f"h{n}"] = US.Seki({"session_id": pty, "agent_kind": ai.lower(), "agent_session_id": "", "soto": JM.NA, "tsu": f"{pty}:", "yomu": 0, "utsu": 0, "ji": 1, "attention": "", "cwd": ""}, f"h{n}", None)
                    return ""                        # 画面で済ませてもらう。会話が始まるのは、tanomu が別に待っている
        return ""

    def _seki(self, i: str) -> US.Seki | None:
        return self.hajime.get(i) or super()._seki(i)

    def gamen(self, i: str) -> dict[str, Any] | None:
        g, s = super().gamen(i), self._seki(i)
        return {**g, **JM.login_ran(self.gb.b.read(s.g["session_id"])["lines"], g["w"])} if g and s and s.g["ji"] else g

    def moji(self, i: str, w: str) -> dict[str, Any]:
        """ログインのコードを、貼る欄に入れて決める。その欄が出ていなければ、入れない"""
        s, w = self._seki(i), w.strip()
        if not s or not re.fullmatch(r"[\x21-\x7e]{4,2000}", w):
            return {"ok": False, "w": "コードに使えない字が入っている。もう一度コピーして貼る"}
        if self.okuranai:
            return {"ok": True, "w": "コードを入れた", "mane": 1}
        p, b = s.g["session_id"], self.gb.b
        try:
            g = b.gamen(p)
            if not JM.login_ran(b.read(p)["lines"], g["cols"]).get("moji"):
                return {"ok": False, "w": "コードを貼る欄が、もう出ていない。いまの画面を見る"}
            b.send_request("pane.send_text", {"sessionId": p, "text": w})
            time.sleep(.6)
            b.send_request("pane.send_text", {"sessionId": p, "key": "enter"})
        except RuntimeError:
            return {"ok": False, "w": "画面が変わったので、入れていない。いまの画面を見て、もう一度貼る"}
        return {"ok": True, "w": "コードを入れた"}

    def isogashii(self, s: US.Seki, pid: int) -> bool:
        """本人のターミナルの会話 s が、作業しているか、確認を待っているか。終わらせると、途中で切れる"""
        if not AS.claude_gata(s.ai):
            return bool(s.k and not s.k.owatta)
        st = claude_ima(pid).get("status")
        return st == "busy" or st == "waiting" and not self._toi(s)

    def utsusu(self, i: str, tomeru: bool = False) -> dict[str, Any] | None:
        """本人のターミナルで開いている会話を終わらせて、GoalDesk の休んでいるセッションにする。同じ会話を 2 つのプロセスで開かないため。
        移したら None。移していないか、止めるだけなら、画面に返す答え"""
        with self._hitotsu("utsusu " + i):
            s = self._seki(i)
            if not s or s.g["ji"]:                   # 待っている間に、もう移っている
                return None if s else {"ok": False, "w": "このセッションは、もう開いていない"}
            b, pid = s.g["soto"] if s.g["soto"] != BASHO_FUMEI else "元のターミナル", Kawari.pid(s.g["session_id"])
            if self.okuranai:
                return {"ok": True, "w": "GoalDesk に移した", "mane": 1}
            if not tomeru and self.isogashii(s, pid):
                return {"ok": False, "w": ISOGASHII.format(b)}
            exe = "claude" if AS.claude_gata(s.ai) else s.ai.lower()
            ima = claude_ima(pid) if AS.claude_gata(s.ai) else {}
            if _na(_hitotoori().get(pid, (0, ""))[1]) != exe or AS.claude_gata(s.ai) and (ima.get("sessionId") != s.g["agent_session_id"] or ima.get("ai") != s.ai):
                return {"ok": False, "w": f"{b} では、もう別の会話を開いている。まだ{'止めて' if tomeru else '送って'}いない"}
            if w := self.owaraseru(s, pid, b, tomeru):
                return {"ok": False, "w": w}
            return {"ok": True, "w": "止めて、GoalDesk に移した"} if tomeru else None

    def _watasu(self, s: US.Seki, t: OK.Seki, bun: str) -> None:
        if not s.g.get("ne"):
            return super()._watasu(s, t, bun)
        if self.neru.tsukete(s, bun):                # 休んでいた。文を付けて起動した
            return None
        with self.gb.b.kimeru(self.neru.hiraku(s)):      # 付けられないときは、起動してから打つ
            y = self._te(s, (t.b, t.c), t.made)
            try:
                return super()._watasu(s, y, bun)
            finally:
                t.fureta |= y.fureta
                t.naoshi.update(y.naoshi)

    def _hiraita(self, i: str, p: str, byou: float = 150) -> bool:
        s = OK.matsu(lambda: self._seki(i), byou, .5)
        return bool(s) and super()._hiraita(i, s.g["session_id"], byou)

    def _hiraita2(self, i: str, p: str, ai: str, byou: float = 150) -> bool:
        s = OK.matsu(lambda: self._seki(i), byou, .5)
        return bool(s) and super()._hiraita2(i, s.g["session_id"], ai, byou)

    def _musubu(self, sid: str, h: dict[str, Any]) -> str:
        i = self.hon._musubu(sid, h)
        self.hajimeta[i] = self.hon.hajimeta.pop(i)      # 一覧に載るまで待つのは、こちら (_noru)
        self.gb.ichi = self.hon.gb.ichi
        return i

    def tojiru(self, i: str, mada: Any = None) -> dict[str, Any]:
        r = super().tojiru(i, mada)
        return {**r, "w": "セッションのプログラムが終わらなかった。もう一度閉じる"} if "aya" in r else r

    def nazukeru(self, i: str, na: str) -> dict[str, Any]:
        if i in self.hon.gb.z:
            self.hon.nazukeru(i, na)
        return super().nazukeru(i, na)


class Soto:
    def __init__(self, okuranai: bool, miteru: Callable[[], bool], hon: TO.Todokeru) -> None:
        self.gb, self.miteru = Genba(hon.gb), miteru
        hon.gb.tsu.hoka = lambda: self.gb.seki
        self.jun: list[str] | None = None            # 本体の一覧。まだ読んでいなければ None
        self.chuu: list[str] = []                    # 済ませている途中の頼み。起動したことは一覧で確かめるので、画面を閉じていても取り直す
        self.td, JM.YOMUDAKE = Jibun(self.gb, okuranai, hon), okuranai
        if not okuranai:
            NE.hajimeru(self.td.neru)
        for f, byou in ((self.gb.ichiran, 2.0), (self.yomu, 1.0)):      # 一覧は、PC が混んでいると何秒もかかる。会話の続きを読むのを待たせない
            threading.Thread(target=self.mawaru, args=(f, byou), daemon=True).start()

    def junbi(self) -> None:
        """画面を配り始める前に、1 回読む。配り始めてから読むと、サーバーを起動し直すたびに、GoalDesk が起動したセッションが、閉じたように見える"""
        self.gb.shitteru = {s.id for s in list(self.td.hon.gb.seki.values())}
        try:
            self.gb.ichiran()
        except Exception as e:  # noqa: BLE001  読めなくても、画面は配る
            self.gb.sokoneta("外のターミナル", e)
        self.yomu()

    def yomu(self) -> None:
        for s in list(self.gb.seki.values()):
            try:
                self.gb.hitotsu(s)
            except Exception as e:  # noqa: BLE001  1 本の読み損ねで、ほかを止めない
                self.gb.sokoneta(f"外のセッション {s.id}", e)

    def mawaru(self, f: Callable[[], None], byou: float) -> None:
        """画面を開いている間は byou 秒ごとに、閉じている間は、ときどき読む"""
        mae = 0.0
        while True:
            t = time.time()
            if self.miteru() or self.chuu or t - mae > TOKIDOKI:
                mae = t
                if (self.gb.shitteru is None or not self.miteru()) and self.td.hon.gb.t_ichiran:      # 画面を開いている間は、画面に渡した一覧 (mazeru) に合わせる
                    self.gb.shitteru = {s.id for s in list(self.td.hon.gb.seki.values())}
                try:
                    f()
                except Exception as e:  # noqa: BLE001  1 回の読み損ねで、止まらない
                    self.gb.sokoneta("外のターミナル", e)
                if time.time() - t > 8:
                    print(f"外のターミナルの {f.__name__} に {time.time() - t:.0f} 秒かかった", flush=True)
            time.sleep(max(.3, byou - (time.time() - t)))

    def kawatta(self, jun: list[str]) -> None:
        """本体の一覧が、jun に変わった。外れた会話がこちらの一覧にあれば、画面に初めから渡し直す。本体の一覧にある間は、こちらの分を渡していないため"""
        mae, self.jun = set(self.jun or ()) - set(jun), jun
        for s in list(self.gb.seki.values()):
            if s.id in mae:
                self.gb.watashinaosu(s.id)

    def mazeru(self, o: dict[str, Any], v: int) -> None:
        """本体の答え (api/ima) に、外のセッションを混ぜる。v = 画面が持っている、外の分の版"""
        with JOU:
            if "jun" in o:
                ima = {s.id for s in list(self.td.hon.gb.seki.values())}      # o は、ほかの画面が先に取った、古い一覧のことがある。もう無い会話を残すと、GoalDesk に移した会話へ送れない
                o["jun"] = [i for i in o["jun"] if i in ima]
                self.kawatta(list(o["jun"]))
                self.gb.shitteru = set(o["jun"])
            if self.jun is None:                     # 起動した直後。本体の一覧が来るまで、画面の持つ版を進めない
                o["sv"] = v
                return
            r = self.gb.ima(v)
            o["sv"] = r["v"]
            if "jun" not in o and "jun" not in r:
                return
            s = [x for x in (r.get("jun") or [z.id for z in self.gb.seki.values()]) if x not in self.jun]
            o["jun"] = [*self.jun, *s]
            o["seki"] = [*(o.get("seki") or []), *(x for x in r.get("seki") or [] if x["id"] in s)]
            # 本体のまとめにも入っている会話 (Genba.oitsuku) は、本体の方が最大 1 分遅れている。開いている間は、こちらの分だけを渡す
            o["kaiwa"] = [*(x for x in o.get("kaiwa") or [] if x["id"] not in s), *(x for x in r.get("kaiwa") or [] if x["id"] not in self.jun)]
            o["rep"] = {**{i: x for i, x in (r.get("rep") or {}).items() if i not in self.jun}, **{i: x for i, x in (o.get("rep") or {}).items() if i not in s}}

    def kore(self, i: str) -> US.Seki | None:
        """外のセッション。同じ会話が mycmux でも開いていれば、画面に出ているのは mycmux の方なので、外へは渡さない"""
        with JOU:
            return self.td.hajime.get(i) or None if i in (self.jun or []) or i in self.td.hajime else next((x for x in self.gb.seki.values() if x.id == i), None)

    def gamen(self, i: str) -> dict[str, Any] | None:
        """外のセッションの画面。tsu = どのターミナルの、どの会話か。押すときに、見ていた物と同じかを照らす"""
        s = self.kore(i)
        if not s:
            return None
        x = dict(s.g)
        if x.get("ne"):                              # 休んでいる。画面は、これを見て起動し直しを頼む
            return {"l": [], "w": 0, "t": round(time.time()), "mi": "", "mo": "", "ka": "", "ne": 1, "tsu": x["tsu"]}
        with self.gb.b.kimeru(x["session_id"]):
            g = self.td.gamen(i)
        return {**g, "tsu": x["tsu"]} if g else g

    def hirakinaoshita(self, s: US.Seki) -> bool:
        """この会話をもう開いていないか (同じプロセスで、別の会話を開き直した)"""
        p = Kawari.pid(s.g["session_id"])
        if not s.g["agent_session_id"]:              # まだ会話が無い
            return False
        if AS.claude_gata(s.ai):
            return (claude_ima(p).get("sessionId") or s.g["agent_session_id"]) != s.g["agent_session_id"]
        return bool(s.ai == "Codex" and s.k and p not in _dare([s.k.path]))

    def ukeru(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        self.chuu.append(p)
        try:
            return self._ukeru(p, o)
        finally:
            self.chuu.remove(p)

    def _ukeru(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        """外のセッションへの頼みなら、ここで済ませる。違えば None。
        o["tsu"] = 画面が見ていた相手 (mycmux の物は空)。いまの相手と違えば、どちらにも渡さない"""
        i = str(o.get("s") or "")
        s = self.kore(i) or (self.kore(i) if self.td._noru(i) else None)      # 始めたばかりで、まだ一覧に載っていないことがある
        g = dict(s.g) if s else {}
        if str(o.get("tsu") or "") != g.get("tsu", "") and not (g.get("ji") and not o.get("tsu")):      # この画面から起動した物は、ほかのターミナルに映っていないので、番号の無い頼みも受ける
            return {"ok": False, "w": "この会話を開いているターミナルが替わったので、送っていない。いまの画面を見て、もう一度送る"}
        if not s:
            return None
        if g["ji"] and p != "/api/yonda":
            p, s = self.td.neru.uketa(p, o, s)
            g = dict(s.g)
        if g.get("ne"):
            return self.td.neru.ukeru(p, o, s)
        if g["utsu"] and p != "/api/yonda":
            if p == "/api/kotaeru":
                if not s.k or not s.k.toi or s.k.toi.get("view_id", s.k.toi["id"]) != str(o["toi"]):
                    return {"ok": False, "w": TO.TOJITA}
                p, o = "/api/okuru", {**o, "w": KO.kotae_bun(s.k.toi["q"], o["k"])}
                if not o["w"]:
                    return {"ok": False, "w": "選んだ番号が、選択肢に無い"}
            if r := self.td.utsusu(i, p == "/api/tomeru"):
                return r
            if not (s := self.kore(i)) or not s.g["ji"]:
                return {"ok": False, "w": "GoalDesk に移したが、まだ一覧に出ていない。出てから、もう一度送る"}
            return self._ukeru(p, {**o, "tsu": s.g["tsu"]})
        with self.gb.b.kimeru(g["session_id"]):
            r = self.suru(p, o, i, s)
        return {**r, "g": {**r["g"], "tsu": g["tsu"]}} if r.get("g") else r

    def suru(self, p: str, o: dict[str, Any], i: str, s: US.Seki) -> dict[str, Any]:
        """外のセッション s への頼みを 1 つ済ませる"""
        if p == "/api/yonda":
            self.gb.yomi(i, float(o["at"]))
            return {"ok": True}
        b = s.g["soto"]
        if s.g["yomu"]:
            return {"ok": False, "w": f"このセッションは {b} で開いているので、ここからは送れない"}
        if self.hirakinaoshita(s):
            return {"ok": False, "w": f"{b} では、もう別の会話を開いている。まだ送っていない"}
        if p in ("/api/okuru", "/api/meirei", "/api/kaeru") and not self.td.okuranai:
            try:
                self.gb.b.kakikake(s.g["session_id"])
            except RuntimeError:                     # 本人の書きかけがあるかを確かめられない
                return {"ok": False, "w": f"{b} の入力欄を読めなかったので、送っていない。もう一度送る", **({"mata": 60, "matsu": "ターミナルを読めるのを待っている"} if p == "/api/okuru" else {})}
        if p == "/api/okuru":
            return self.td.okuru(i, str(o["w"]), str(o.get("waza") or ""))
        if p == "/api/tomeru":
            return self.td.tomeru(i)
        if p == "/api/meirei":
            return self.td.meirei(i, str(o["w"]))
        if p == "/api/kaeru":
            return self.td.kaeru(i, str(o["mo"]), str(o.get("ef") or ""))
        if p == "/api/kagi":
            return self.td.kagi(i, str(o["k"]), str(o["mi"]), str(o.get("mo") or ""))
        if p == "/api/kotaeru":
            if AS.claude_gata(s.ai):
                try:
                    kotae_kata()
                except OSError:
                    return {"ok": False, "w": "質問に答える部品 (bridge のフォルダ) が、この PC に無い。「ターミナルを見る」で選ぶ"}
            self.gb.b.mita.toi = (s.g["session_id"], str(o["toi"]))
            try:
                return self.td.kotaeru(i, str(o["toi"]), o["k"])
            finally:
                self.gb.b.mita.toi = ("", "")
        if p == "/api/arau":
            return self.td.arau(i, str(o["mi"]))
        if s.g["ji"] and p == "/api/okosu":          # もう起動している
            return {"ok": True, "w": "起動した"}
        if s.g["ji"] and p == "/api/moji":
            return self.td.moji(i, str(o["w"]))
        if s.g["ji"] and p == "/api/tojiru":
            return self.td.tojiru(i, o.get("mada"))
        if s.g["ji"] and p == "/api/nazukeru":
            return self.td.nazukeru(i, str(o["n"]))
        return {"ok": False, "w": f"{b} で開いているセッションでは、これは使えない。{b} でする"}


if __name__ == "__main__":                           # 外で開いている CLI の一覧を出す
    t0 = time.time()
    for g in Ichiran(Kawari()).narabe(set()):
        print(g["session_id"], g["agent_kind"], g["agent_session_id"][:13], g["soto"], g["ui_state"], g["na"], g["cwd"])
    print(round(time.time() - t0, 2), "秒")
