"""Codex・Grok・agy の会話の記録を、Claude Code の記録 (yomu.Kaiwa) と同じ「いま何をしているか」に直す。どれも読むだけ。

hiraku(AI, 番号, 場所)   その AI の読み手を返す
sagasu_*()               会話の番号 → 記録の場所
agy_no_seki()            席 (PTY の番号) → agy の会話の番号。agy だけは mycmux が会話の番号を知らないので、agy の記録から結び付ける
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any
from urllib.parse import unquote

import cmd_yomi as CY
import kishu as KS
import kotoba as KO
import yomu as Y

HOME = Path.home()
FURUI = Path(__file__).resolve().parent / "data" / "codex_furui"      # この PC から消えた Codex の会話を、Drive の控えから写した物
CODEX, GROK, AGY = HOME / ".codex" / "sessions", HOME / ".grok" / "sessions", HOME / ".gemini" / "antigravity-cli"
TS = re.compile(rb'"timestamp":\s*"([^"]+)"')
KOTAE_CODEX = re.compile(r"^\s*<send_user_message_question_reply>")
URA_CODEX = re.compile(r'\\*"session_id\\*":\s*(\d{1,9})(?!\d)|\bsession ID (\d{1,9})\b')      # コマンドの答えに付く、まだ動き続けている印。終わった物には付かない
OSUSUME = re.compile(r"^\s*\(Recommended\)\s*")


def mijika(sid: str) -> str:
    """画面で使う 8 字の番号。頭が時刻の番号 (UUIDv7) は、近い時刻の物どうしで頭が同じになるので、終わりの 8 字を使う"""
    return sid[-8:] if sid[14:15] == "7" else sid[:8]


def sentaku(s: str) -> list[str]:
    """選択肢の 1 行を、[名前, 説明] に分ける"""
    s = s.strip()
    o = bool(OSUSUME.match(s))
    s = OSUSUME.sub("", s)
    m = re.match(r"^(.{1,24}?)(?:\s+[-–—:：]\s*|[:：]\s*|(?<=[）)])\s+|\s+)(.{4,})$", s)
    return [(m[1] if m else s) + ("（推奨）" if o else ""), m[2] if m else ""]


class Hoka(Y.Kaiwa):
    """3 つに共通の部分"""

    def sunda(self, a: float) -> bool:           # 作業が動き始めた時刻は、記録に出ない
        return self.owatta and self.saigo > a

    def onaji(self, a: float) -> bool:           # 同じ確認の番号が替わるのは、Claude だけ
        return False

    def hajimaru(self, t: float) -> None:
        if self.owatta:
            self.owatta, self.tometa, self.hajime = False, False, t

    def suru(self, t: float, k: str, w: str, i: str = "", f: str = "", b: str = "") -> Y.Ima:
        self.hajimaru(t)
        x = Y.Ima(t, k, KO.fuseru(w), id=i, f=f, b=b)
        self.ev.append((t, "x" if k == "m" else k))
        self.te.append(x)
        if i:
            self.aki[i] = x
        self.sawaru(t, f, k)
        return x

    def sumu(self, i: str, t: float, b: str = "") -> Y.Ima | None:
        x = self.aki.pop(i, None)
        if x:
            x.owari = t
            self.tabu(x, b.encode())
            if b and not x.b and x.k in ("x", "r"):
                x.b = b[:1600]
        return x

    def owaru(self, t: float, w: str = "", riyuu: str = "", tometa: bool = False) -> None:
        """番の終わり。w = 返事、riyuu = 途中で止まった理由"""
        if w.strip():
            self.rep.append([t, w.strip()])
        elif riyuu:
            self.rep.append([t, riyuu, 1])
        self.owatta, self.tometa = True, tometa
        self.toi = None if tometa else self.toi
        self.aki.clear()

    def kiku(self, t: float, i: str, q: list[dict[str, Any]]) -> None:
        self.toi = {"t": t, "id": i, "q": q}


class Codex(Hoka):
    def __post_init__(self) -> None:
        super().__post_init__()
        self.ura: dict[str, float] = {}          # 裏で動き続けたコマンドの番号 → 始めた時刻。終わったかは、記録では分からないことがあるので、消さない (hikkoshi.py が、プロセスの方を見る)
        self.ura_mita = 0                        # 起動したところから ura を読んだプロセス

    def gyou(self, ln: bytes, at: int) -> None:
        h = ln[:260]
        m = TS.search(h)
        if not m or b'"world_state"' in h or b'"additional_tools"' in h or b'"token_usage_record"' in h:
            return
        t = Y.epoch(m[1].decode())
        try:
            if b'"response_item"' in h:
                self.item(t, json.loads(ln)["payload"])
            elif b'"event_msg"' in h:
                self.dekigoto(t, json.loads(ln)["payload"])
            elif b'"turn_context"' in h or b'"session_meta"' in h:
                q = json.loads(ln)["payload"]
                self.cwd, self.model, self.effort = q.get("cwd") or self.cwd, q.get("model") or self.model, q.get("effort") or self.effort
        except (ValueError, KeyError, TypeError, AttributeError):
            return

    def item(self, t: float, q: dict[str, Any]) -> None:
        ty = q.get("type")
        if ty == "message" and q.get("role") == "assistant":
            self.saigo = max(self.saigo, t)
            w = "\n".join(x.get("text") or "" for x in q.get("content") or []).strip()
            if w and q.get("phase") != "final_answer":
                self.hajimaru(t)
                self.te.append(Y.Ima(t, "iu", w))
        elif ty == "custom_tool_call":
            self.saigo = max(self.saigo, t)
            c = str(q.get("input") or "")
            k, w, f, b = CY.js_yomi(c, self.cwd) if q.get("name") == "exec" else CY.yomi(c, self.cwd)
            self.suru(t, k, w, str(q.get("call_id") or ""), f, b)
            for p in CY.hirou(c, self.cwd):
                self.sawaru(t, p, "r")
        elif ty == "function_call":
            self.saigo = max(self.saigo, t)
            self.yobu(t, str(q.get("name") or ""), str(q.get("call_id") or ""), str(q.get("arguments") or ""))
        elif ty in ("custom_tool_call_output", "function_call_output"):
            self.saigo = max(self.saigo, t)
            if x := self.sumu(str(q.get("call_id") or ""), t):
                w = str(q.get("output") or "")
                self.tabu(x, w.encode())
                for m in URA_CODEX.finditer(w):
                    self.ura.setdefault(m[1] or m[2], x.t)

    def yobu(self, t: float, n: str, i: str, a: str) -> None:
        try:
            o = json.loads(a) if a else {}
        except ValueError:
            o = {}
        if n.startswith("request_user_input"):
            self.hajimaru(t)
            q = [{"question": str(x.get("title") or x.get("question") or ""), "header": str(x.get("header") or ""), "multiSelect": False,
                  "options": [dict(zip(("label", "description"), sentaku(y) if isinstance(y, str) else [str(y.get("label") or ""), str(y.get("description") or "")])) for y in x.get("options") or []]} for x in o.get("questions") or []]
            if n == "request_user_input_async":
                for question in q:
                    question["async"] = True
            self.kiku(t, i, q)
            self.te.append(Y.Ima(t, "x", "あなたに聞いている"))
        elif n == "update_plan":
            self.dan = {str(z): {"w": str(y.get("step") or ""), "s": str(y.get("status") or "")} for z, y in enumerate(o.get("plan") or [])}
        elif n in ("spawn_agent", "send_message", "followup_task", "send_input", "resume_agent"):
            self.suru(t, "a", "サブエージェントに頼んでいる", i)
        elif n in ("wait", "wait_agent", "sleep", "list_agents", "close_agent"):
            if not self.toi:                    # 質問を出したあとの待ちは、答えを待っているだけ
                self.suru(t, "m", "バックグラウンドタスクが終わるのを待っている", i)
        else:
            self.suru(t, "x", "作業している", i)

    def dekigoto(self, t: float, q: dict[str, Any]) -> None:
        ty = q.get("type")
        if ty == "task_started":
            self.owatta = True
            self.hajimaru(t)
        elif ty == "task_complete":
            self.owaru(t, str(q.get("last_agent_message") or ""), "" if q.get("last_agent_message") or self.toi else "返事を出さずに終わった")
        elif ty == "turn_aborted":
            self.owaru(t, tometa=True)
        elif ty == "error":
            self.owaru(t, riyuu=self.riyuu(str(q.get("message") or "")))
        elif ty == "thread_settings_applied":
            s = q.get("thread_settings") or {}
            self.model, self.effort, self.cwd = s.get("model") or self.model, s.get("reasoning_effort") or self.effort, s.get("cwd") or self.cwd
        elif ty == "token_count":
            i = q.get("info") or {}
            a, b = (i.get("last_token_usage") or {}).get("total_tokens"), i.get("model_context_window")
            if a and b:
                self.mado = (int(a), int(b))
        elif ty == "item_completed":
            self.dekita(t, q.get("item") or {})
        self.saigo = max(self.saigo, t)

    @staticmethod
    def riyuu(w: str) -> str:
        return "使える枠の上限に達して止まった" if re.search(r"usage limit|rate limit|quota", w, re.I) else "通信が切れて止まった" if re.search(r"stream|connect|network|timed? ?out", w, re.I) else "AI のサーバーの不具合で止まった"

    def dekita(self, t: float, o: dict[str, Any]) -> None:
        ty = o.get("type")
        if ty == "UserMessage":
            c = o.get("content") or []
            w = "\n".join(x.get("text") or "" for x in c if x.get("type") == "text").strip()
            if KOTAE_CODEX.match(w):
                self.kotaeta(t, w)
                return
            if self.toi:                         # 言葉で答えた分。番が終わったあとは質問の欄が開かないので、次の言葉がそのまま答えになる
                q = [str(x["question"]) for x in self.toi["q"]]
                l = [[x, y] for x, y in re.findall(r"^「(.+)」には: (.+)$", w, re.M) if x in q]
                if l:
                    self.kota.append((t, l))
                if l or self.toi["t"] < self.hajime:
                    self.toi = None
                if len(l) == len(w.splitlines()):
                    self.hajimaru(t)
                    return
            n = sum(x.get("type") in ("local_image", "image") for x in c) - w.count("[Image #")
            self.hajimaru(t)
            self.iu(t, w + " [Image #1]" * max(0, n))
        elif ty == "FileChange":
            for p, x in (o.get("changes") or {}).items():
                b = str(x.get("content") or "") or "\n".join(y[1:] for y in str(x.get("unified_diff") or "").split("\n") if y.startswith("+") and not y.startswith("+++"))
                y = Y.Ima(t, "w", KO.fuseru(f"{CY.na(p)} を{'書いて' if x.get('type') == 'add' else '直して'}いる"), f=p.replace("\\", "/"), b=b[:1600], owari=t)
                self.te.append(y)
                self.ev.append((t, "w"))
                self.sawaru(t, y.f, "w")
        elif ty == "ImageView":
            p = re.sub(r"^file:///", "", unquote(str(o.get("path") or "")))
            self.te.append(Y.Ima(t, "r", f"{CY.na(p)} を見ている", f=p, owari=t))
            self.sawaru(t, p, "r")
        elif ty == "Extension" and o.get("kind") == "web.search" and o.get("query"):
            self.te.append(Y.Ima(t, "r", KO.fuseru(f"「{str(o['query'])[:40]}」を調べている"), owari=t))
            self.ev.append((t, "r"))
        elif ty == "CommandExecution":
            c, b = o.get("command") or [], str(o.get("aggregated_output") or "")
            for p in CY.hirou(str(c[-1]) if c else "", self.cwd):
                self.sawaru(t, p, "r")
            x = next(reversed(self.aki.values()), None)
            if x and b and not x.b and x.k in ("x", "r"):
                x.b = b[:1600]

    def kotaeta(self, t: float, w: str) -> None:
        """非同期の回答は、全問まとめて届くときと、1 問ずつ届くときがある。"""
        try:
            a = json.loads(re.sub(r"</?send_user_message_question_reply>", "", w).strip())
        except ValueError:
            return
        rows = [x for x in (a if isinstance(a, list) else [a]) if isinstance(x, dict)]
        if not rows:
            return
        self.kota.append((t, [[str(x.get("question") or ""), str(x.get("answer") or "")] for x in rows]))
        if not (toi := self.toi):
            return
        # 会話の記録の番号は、答えた問を外しても詰め直さない。
        nokori = dict(zip(toi.get("indices", range(len(toi["q"]))), toi["q"]))
        for row in rows:
            item = row.get("questionItemId")
            if item == toi["id"]:               # 問ごとの番号を付けない一括の答え
                nokori.clear()
                break
            if not item:                         # 旧形式。問の文が一意に一致するものだけ
                ii = [i for i, q in nokori.items() if q["question"] == row.get("question")]
                if len(ii) == 1:
                    nokori.pop(ii[0])
                continue
            try:
                key = json.loads(item) if isinstance(item, str) else item
            except ValueError:
                continue
            if isinstance(key, list) and len(key) == 3 and key[:2] == ["request_user_input_async", toi["id"]] and type(key[2]) is int:
                nokori.pop(key[2], None)
        if not nokori:
            self.toi = None
        elif len(nokori) != len(toi["q"]):
            # 送信中は同じ質問の組。画面では別の組にし、前の選択や二度押しを残りの問に転用しない。
            self.toi = {**toi, "q": list(nokori.values()), "indices": list(nokori),
                        "view_id": toi["id"] + ":" + ",".join(map(str, nokori))}


KOTAETA = re.compile(rb'"ts":"([^"]+)"')          # Grok が確認の時刻を書く行


class Grok(Hoka):
    def __post_init__(self) -> None:
        self.bun: list[str] = []
        self.t_matome = 0.0

    def sunda(self, a: float) -> bool:
        """確認に答えた時刻は、同じフォルダの events.jsonl に出る。続けて開いた確認が残っていれば、まだ。止めた番の確認は、開いたまま終わる"""
        if super().sunda(a):
            return True
        try:
            with open(self.path.with_name("events.jsonl"), "rb") as f:
                f.seek(max(0, f.seek(0, 2) - 200_000))
                l = [ln for ln in f.read().splitlines() if (b'"type":"permission_re' in ln or b'"type":"turn_' in ln) and ln.endswith(b"}")]
        except OSError:
            return False
        aki, t = 0, 0.0
        for ln in l:
            if b'"type":"turn_' in ln:
                aki = 0
            elif b'"permission_requested"' in ln:
                aki += 1
            elif m := KOTAETA.search(ln):
                aki, t = max(0, aki - 1), Y.epoch(m[1].decode())
        return not aki and t > a

    def tsuzuki(self, kagiri: int = Y.KAI) -> bool:
        r = super().tsuzuki(kagiri)
        p = self.path.with_name("summary.json")
        try:                                    # 題と effort は、別のファイルにだけある
            m = p.stat().st_mtime
            if m != self.t_matome:
                o = json.loads(p.read_text(encoding="utf-8"))
                self.t_matome = m
                self.dai, self.cwd = str(o.get("generated_title") or o.get("session_summary") or self.dai), str((o.get("info") or {}).get("cwd") or self.cwd)
                self.model, self.effort = str(o.get("current_model_id") or self.model), str(o.get("reasoning_effort") or self.effort)
        except (OSError, ValueError):
            pass
        return r

    def gyou(self, ln: bytes, at: int) -> None:
        if b'"hook_execution"' in ln[:200] or b'"available_commands' in ln[:300]:
            return
        try:
            o = json.loads(ln)
            t, u = float(o["timestamp"]), o["params"]["update"]
            s = u["sessionUpdate"]
        except (ValueError, KeyError, TypeError):
            return
        c = u.get("content")
        w = str(c.get("text") or "") if isinstance(c, dict) else ""
        self.saigo = max(self.saigo, t)
        if s == "user_message_chunk":
            self.bun = []
            self.hajimaru(t)
            self.iu(t, w)
        elif s == "agent_thought_chunk":
            self.hajimaru(t)
            self.kangae = w.strip()
            self.te.append(Y.Ima(t, "kan", KO.hitokoto(self.kangae)))
        elif s == "agent_message_chunk":
            self.hajimaru(t)
            self.bun.append(w)
            if w.strip():
                self.te.append(Y.Ima(t, "iu", w.strip()))
        elif s == "tool_call":
            self.bun = []
            self.yobu(t, str(u.get("toolCallId") or ""), str(u.get("title") or ""), u.get("rawInput") or {})
        elif s == "tool_call_update" and u.get("status") in ("completed", "failed"):
            i = str(u.get("toolCallId") or "")
            b = "\n".join(str((x.get("content") or {}).get("text") or "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
            self.sumu(i, t, b)
            if self.toi and self.toi["id"] == i:
                l = ((u.get("rawOutput") or {}).get("UserAnswered") or {}).get("answers")      # 選んだ物 (picked) と、言葉で答えた文 (typed)
                m = [(x.get("question"), "、".join(str(y) for y in [*(x.get("picked") or []), x.get("typed")] if y)) for x in l if isinstance(x, dict)] if isinstance(l, list) else re.findall(r'"((?:[^"\\]|\\.)*)"="((?:[^"\\]|\\.)*)"', b)
                self.kota.append((t, [[str(q or ""), str(a)] for q, a in m]))
                self.toi = None
        elif s == "plan":
            self.dan = {str(n): {"w": str(x.get("content") or ""), "s": str(x.get("status") or "")} for n, x in enumerate(u.get("entries") or [])}
        elif s == "task_backgrounded":
            x = next((y for y in reversed(self.te) if y.id == u.get("tool_call_id")), None)
            self.hai[str(u.get("task_id"))] = (t, x.w if x else "コマンドを動かしている")
        elif s == "task_completed":
            self.hai.pop(str((u.get("task_snapshot") or {}).get("task_id")), None)
        elif s == "turn_completed":
            r, b = u.get("stop_reason"), "".join(self.bun)
            self.owaru(t, b if r != "cancelled" else "", "" if r in ("end_turn", "cancelled") else "AI のサーバーの不具合で止まった", tometa=r == "cancelled")
            self.bun = []

    def yobu(self, t: float, i: str, n: str, a: dict[str, Any]) -> None:
        f = str(a.get("target_file") or a.get("file_path") or "")
        if n == "ask_user_question":
            self.hajimaru(t)
            self.kiku(t, i, [{"question": str(x.get("question") or ""), "header": str(x.get("header") or ""), "multiSelect": bool(x.get("multi_select") or x.get("multiSelect")), "options": x.get("options") or []} for x in a.get("questions") or []])
            self.te.append(Y.Ima(t, "x", "あなたに聞いている"))
        elif n == "run_terminal_command":
            c = str(a.get("command") or "")
            k, w, g, b = CY.yomi(c, self.cwd)
            d = str(a.get("description") or "")
            self.suru(t, k, KO.teiru(d) if CY.WABUN.search(d) else w, i, g, b)
            for p in CY.hirou(c, self.cwd):
                self.sawaru(t, p, "r")
        elif n == "read_file":
            x = KO.shite("Read", {"file_path": f})
            self.suru(t, "r", x[0], i, x[1])
        elif n in ("search_replace", "write"):
            x = KO.shite("Edit" if n == "search_replace" else "Write", {"file_path": f, "new_string": a.get("new_string"), "content": a.get("content")})
            self.suru(t, "w", x[0], i, x[1], x[2])
        elif n == "grep":
            w = str(a.get("pattern") or "")
            self.suru(t, "r", f"「{w[:24]}」を探している" if CY.WABUN.search(w) else "ファイルの中を探している", i)
        elif n == "list_dir":
            self.suru(t, "r", "ファイルを探している", i)
        elif n.startswith(("Web search", "X search")):
            self.suru(t, "r", "X で調べている" if n[0] == "X" else "ウェブで調べている", i)
        elif n == "web_fetch":
            m = re.search(r"https?://([^/]+)", str(a.get("url") or ""))
            self.suru(t, "r", f"{m[1] if m else 'ページ'} を読んでいる", i)
        elif n in ("get_command_or_subagent_output", "wait"):
            self.suru(t, "m", "バックグラウンドタスクが終わるのを待っている", i)
        elif n == "todo_write":
            self.suru(t, "x", "タスクの一覧を更新している", i)
        elif "subagent" in n or n in ("task", "agent"):
            self.suru(t, "a", "サブエージェントに頼んでいる", i)
        else:
            self.suru(t, "x", "作業している", i)


class Agy(Hoka):
    def gyou(self, ln: bytes, at: int) -> None:
        try:
            o = json.loads(ln)
            t = Y.epoch(str(o["created_at"]))
        except (ValueError, KeyError, TypeError):
            return
        ty, st, n = o.get("type"), o.get("status"), o.get("step_index")
        w = str(o.get("content") or "")
        if "content" in (o.get("truncated_fields") or []) and ty in ("USER_INPUT", "PLANNER_RESPONSE"):
            w = self.zenbun(n) or w
        self.saigo = max(self.saigo, t)
        if ty == "USER_INPUT":
            m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", w)
            self.hajimaru(t)
            self.iu(t, m[1] if m else w)
        elif ty == "PLANNER_RESPONSE":
            self.kotae(t, o, w, n)
        elif ty in ("GENERIC", "ERROR_MESSAGE"):
            i = next(iter(self.aki), "")
            if self.toi and (not i or self.toi["id"] == i):
                a = re.findall(r"^A\d+:\s*(.+)$", w, re.M)
                self.kota.append((t, [[q["question"], n if (n := sentaku(x)[0]) in [str(y["label"]) for y in q["options"]] else x.strip()] for q, x in zip(self.toi["q"], a)]))      # 選択肢でなければ、言葉で答えた文
                self.toi = None
            if st == "RUNNING":
                m = re.search(r"task id: (\S+)", w)
                x = self.sumu(i, t)
                if m and x:
                    self.hai[m[1]] = (x.t, x.w)
            else:
                self.sumu(i, t, re.sub(r"\A(?:(?:Created At|Completed At|Duration|Showing lines|Command exited|Command output)[^\n]*\n?)+", "", w))
            if st == "CANCELED":
                self.owaru(t, tometa=True)
        elif ty == "SYSTEM_MESSAGE":
            m = re.search(r'Task id "([^"]+)" finished', w)
            if m:
                self.hai.pop(m[1], None)
                self.hajimaru(t)
            elif "have been stopped" in w:
                self.hai.clear()

    def zenbun(self, n: Any) -> str:
        """長い文は、別のファイルにだけ全部が残っている"""
        try:
            with open(self.path.with_name("transcript_full.jsonl"), "rb") as f:
                for ln in f:
                    if ln.startswith(b'{"step_index":%d,' % n):
                        return str(json.loads(ln).get("content") or "")
        except (OSError, ValueError, TypeError):
            pass
        return ""

    def kotae(self, t: float, o: dict[str, Any], w: str, n: Any) -> None:
        m = re.match(r"(.+?)-(low|medium|high|xhigh|max)$", str(o.get("model") or ""))
        self.model, self.effort = (m[1], m[2]) if m else (str(o.get("model") or self.model), "" if o.get("model") else self.effort)
        l, st = o.get("tool_calls") or [], o.get("status")
        if str(o.get("thinking") or "").strip():
            self.kangae = o["thinking"].strip()
            self.te.append(Y.Ima(t, "kan", KO.hitokoto(self.kangae)))
        if l:
            self.hajimaru(t)
            if w.strip():
                self.te.append(Y.Ima(t, "iu", w.strip()))
            for z, x in enumerate(l):
                self.yobu(t, f"{n}:{z}", str(x.get("name") or ""), {k: self.hodoku(v) for k, v in (x.get("args") or {}).items()})
        else:
            self.owaru(t, w if st != "CANCELED" else "", "AI のサーバーの不具合で止まった" if st == "ERROR" else "", tometa=st == "CANCELED")

    @staticmethod
    def hodoku(v: Any) -> Any:
        try:
            return json.loads(v) if isinstance(v, str) else v
        except ValueError:
            return v

    def yobu(self, t: float, i: str, n: str, a: dict[str, Any]) -> None:
        f = str(a.get("Path") or a.get("TargetFile") or "")
        if n == "ask_question":
            q = a.get("questions") if isinstance(a.get("questions"), list) else []
            self.aki[i] = Y.Ima(t, "x", "あなたに聞いている", id=i)
            self.te.append(self.aki[i])
            self.kiku(t, i, [{"question": str(x.get("question") or ""), "header": "", "multiSelect": bool(x.get("is_multi_select")), "options": [dict(zip(("label", "description"), sentaku(str(y)))) for y in x.get("options") or []]} for x in q])
        elif n == "run_command":
            c = str(a.get("CommandLine") or "")
            k, w, g, b = CY.yomi(c, self.cwd)
            d = str(a.get("toolSummary") or "")
            self.suru(t, k, KO.teiru(d) if CY.WABUN.search(d) else w, i, g, b)
            for p in CY.hirou(c, self.cwd):
                self.sawaru(t, p, "r")
        elif n == "read_file":
            x = KO.shite("Read", {"file_path": f})
            self.suru(t, "r", x[0], i, x[1])
        elif n in ("edit_file", "write_file"):
            e = a.get("Edits") if isinstance(a.get("Edits"), list) else []
            x = KO.shite("Edit" if n == "edit_file" else "Write", {"file_path": f, "new_string": "\n".join(str(y.get("Replacement") or "") for y in e), "content": a.get("Content")})
            self.suru(t, "w", x[0], i, x[1], x[2])
        elif n == "search_web":
            self.suru(t, "r", f"「{str(a.get('query') or '')[:40]}」を調べている", i)
        elif n == "update_steps":
            l = a.get("steps") if isinstance(a.get("steps"), list) else []
            self.dan = {str(z): {"w": str(x.get("title") or ""), "s": str(x.get("status") or "")} for z, x in enumerate(l)}
            self.suru(t, "x", "タスクの一覧を更新している", i)
        elif n in ("manage_task", "schedule"):
            self.suru(t, "m", "バックグラウンドタスクが終わるのを待っている", i)
        elif "subagent" in n:
            self.suru(t, "a", "サブエージェントに頼んでいる", i)
        else:
            self.suru(t, "x", "作業している", i)


KATA = {"Codex": Codex, "Grok": Grok, "agy": Agy}


def hiraku(ai: str, i: str, p: Path, **k: Any) -> Y.Kaiwa:
    return KATA.get(ai, Y.Kaiwa)(i, p, **k)


def ichi(ai: str, p: Path, t: float) -> int:
    """時刻 t より前の、いちばん近い行。Grok と agy の記録は小さいので、頭から読む"""
    return Y.ichi(p, t) if ai in ("Claude", "Codex", AS.CC) else 0


def ura_codex(p: Path, kara: float, made: float) -> dict[str, float]:
    """Codex の会話の記録 p のうち、時刻 kara から made までに始まった、裏で動き続けたコマンド (Codex.ura)"""
    k, owari = Codex("", p), min(ichi("Codex", p, made) + 2_000_000, p.stat().st_size)      # ichi が答えるのは、その時刻より前の、2 MB 以内の所
    k.off = ichi("Codex", p, kara)
    while k.off < owari:
        a = k.off
        k.tsuzuki(min(Y.KAI, owari - a))
        if k.off == a:
            break
    return k.ura


# ---------- 記録の場所 ----------
def codex_no(sid: str) -> Path | None:
    """Codex の会話の記録。番号の頭 12 桁が始めた時刻なので、その日のフォルダだけを見る"""
    try:
        t = time.localtime(int(sid.replace("-", "")[:12], 16) / 1000)
        byou = time.mktime(t)
        hi = [time.strftime("%Y/%m/%d", time.localtime(byou + d)) for d in (0, -86400, 86400)]
    except (ValueError, OSError, OverflowError):      # 頭が時刻でない番号 (claude-codex など)
        return None
    for d in hi:
        x = next((CODEX / d).glob(f"rollout-*-{sid}.jsonl"), None) if (CODEX / d).is_dir() else None
        if x:
            return x
    return next(FURUI.glob(f"rollout-*-{sid}.jsonl"), None)


def basho(ai: str, sid: str) -> Path | None:
    """会話の番号から、記録のファイル"""
    if not re.fullmatch(r"[0-9a-f-]{36}", sid):
        return None
    if AS.claude_gata(ai):
        return Y.sagasu().get(sid)
    if ai == "Codex":
        return codex_no(sid)
    if ai == "Grok":
        return next((p for d in GROK.iterdir() if d.is_dir() and (p := d / sid / "updates.jsonl").is_file()), None) if GROK.is_dir() else None
    p = AGY / "brain" / sid / ".system_generated" / "logs" / "transcript.jsonl"
    return p if p.is_file() else None


TABU = HOME / ".mycmux" / "pane-sessions"         # mycmux が、タブごとに、続きから開く会話を書いておくファイル (codex:<会話の番号>)
_TABU: dict[tuple[str, bool], tuple[float, str, float]] = {}      # (タブ, 動いているか) → (ファイルの時刻, 会話の番号, 調べた時刻)


def codex_no_tabu(p: str, ugoku: bool) -> str:
    """mycmux が会話の番号を付け損ねた Codex のタブ p の、会話の番号。分からなければ空。ugoku = 動いている。番号のファイルは、本人が /new や /resume で会話を替えても、そのまま。前の会話の番号が残っていることがあるので、そのタブのプロセスが、その会話を開いているときだけ返す"""
    import psutil

    def hiraku(i: int) -> bool:
        with contextlib.suppress(psutil.Error, OSError):
            return psutil.Process(i).environ().get("MYCMUX_PANE_SESSION_ID") == p
        return False
    f = TABU / f"{p[-36:]}.txt"
    try:
        t, z = f.stat().st_mtime, _TABU.get((p, ugoku))
        if not z or z[0] != t or (ugoku or not z[1]) and time.time() - z[2] > (20 if z[1] else 60):      # 1 回に 0.1〜5 秒かかるので、毎回は見ない
            t0 = time.time()
            ai, _, sid = f.read_text(encoding="utf-8").strip().partition(":")
            b = basho("Codex", sid) if ai == "codex" else None
            z = _TABU[p, ugoku] = (t, sid if b and (not ugoku or any(map(hiraku, _tsukamu(b)))) else "", time.time() + 9 * (time.time() - t0))      # PC が混んでいて、時間がかかったときほど、間を空ける
        return z[1]
    except (OSError, ValueError):                # まだ何も始めていないタブ
        return ""
    except subprocess.SubprocessError:           # Mac の lsof が、時間内に答えなかった
        return z[1] if z else ""


# ---------- agy の席と会話 ----------
PID = re.compile(rb"Starting language server process with pid (\d+)")
PORT = re.compile(rb"listening on \w+ port at (\d+)")
KAIWA_AGY = re.compile(rb"(?:Created|Forwarding user message to|Resum\w+|Load\w+|Switch\w+ to) conversation ([0-9a-f]{8}-[0-9a-f-]{27})")
_AGY: dict[Path, list[Any]] = {}                # 起動ごとの記録 → [読んだ所, PTY の番号, いまの会話, 生きているか]


def fumi_no_kaiwa(ai: str, na: str, kara: float) -> str:
    """渡したファイル (na) を最初に読ませた会話の番号。kara より後に書かれた記録だけを見る"""
    l = [p for d in sorted(CODEX.glob("20*/*/*"))[-2:] for p in d.glob("rollout-*.jsonl")] if ai == "Codex" else [d / ".system_generated" / "logs" / "transcript.jsonl" for d in (AGY / "brain").iterdir()]
    for p in l:
        try:
            if p.stat().st_mtime < kara:
                continue
            with open(p, "rb") as f:
                if na.encode() in f.read(400_000):
                    return p.stem[-36:] if ai == "Codex" else p.parents[2].name
        except OSError:
            continue
    return ""


def _agy_pid(port: int) -> int | None:
    """そのポート (か次のポート) で待っている agy のプロセスの番号"""
    for n in (port, port + 1):
        try:
            return int(json.loads((AGY / "daemon" / f"cli_{n}.json").read_text(encoding="utf-8"))["pid"])
        except (OSError, ValueError, KeyError):
            continue
    return 0


def _tsukamu(p: Path) -> list[int]:
    """そのファイルを開いたままにしているプロセスの番号 (Windows は Restart Manager、Mac は lsof に聞く)"""
    if KS.MAC:
        return [i for i, *_ in KS.tsukamu([p]).get(str(p), [])]
    import ctypes as C
    from ctypes import wintypes as W

    class Pi(C.Structure):
        _fields_ = [("pid", W.DWORD), ("t", W.FILETIME), ("app", W.WCHAR * 256), ("svc", W.WCHAR * 64), ("ty", C.c_int), ("st", W.ULONG), ("ts", W.DWORD), ("re", W.BOOL)]
    rm, h, l = C.windll.rstrtmgr, W.DWORD(), (Pi * 8)()
    if rm.RmStartSession(C.byref(h), 0, C.create_unicode_buffer(33)):
        return []
    try:
        if rm.RmRegisterResources(h, 1, C.byref(W.LPCWSTR(str(p))), 0, None, 0, None) or rm.RmGetList(h, C.byref(W.UINT()), C.byref(k := W.UINT(8)), l, C.byref(W.DWORD())):
            return []
        return [x.pid for x in l[:k.value]]
    finally:
        rm.RmEndSession(h)


_HIRAKI: tuple[float, dict[str, list[str]]] = (0.0, {})
_KAGI: dict[Path, list[str]] = {}                # つかまれているファイル → 席。つかまれている間は変わらないので、調べ直さない


def _agy_kagi() -> dict[str, list[str]]:
    """席 → 開いている会話 (新しい順)。agy は、会話の番号のファイルを、開いている間つかんだままにする。調べるのは 5 秒に 1 回まで"""
    global _HIRAKI
    import psutil
    if time.time() - _HIRAKI[0] < 5:
        return _HIRAKI[1]
    r: dict[str, list[str]] = {}
    l = []
    for e in os.scandir(AGY / "presence") if (AGY / "presence").is_dir() else ():
        p = Path(e.path)
        try:
            if time.time() - (t := e.stat().st_mtime) < 86400 * 7:
                l.append((t, p))
                if KS.MAC:                       # Mac では、開いている物も読めるので、あとで lsof にまとめて聞く
                    continue
                p.read_bytes()
                l.pop()                          # 読めた物は、だれも開いていない
                _KAGI.pop(p, None)
        except OSError:
            continue
    if KS.MAC:
        ima = KS.tsukamu(p for _, p in l)
        l = [x for x in l if str(x[1]) in ima]
        for p in [x for x in _KAGI if str(x) not in ima]:
            _KAGI.pop(p)
    for _, p in sorted(l, reverse=True):
        if p not in _KAGI:
            _KAGI[p] = []
            for i in _tsukamu(p):
                with contextlib.suppress(psutil.Error):
                    q = psutil.Process(i)
                    if q.name().lower().startswith("agy"):      # 同じ瞬間に読んでいるだけの物を除く
                        _KAGI[p].append(q.environ().get("MYCMUX_PANE_SESSION_ID") or "")
        for s in filter(None, _KAGI[p]):
            r.setdefault(s, []).append(p.stem)
    _HIRAKI = (time.time(), r)
    return r


def agy_no_seki() -> dict[str, str]:
    """席 (PTY の番号) → agy の会話の番号。起動ごとの記録にあるプロセスの環境変数から、席を見分ける。
    同じ秒に 2 つ立つと、記録が 1 つに混ざる。記録の会話を開いていない席は、いま開いている会話の方をとる"""
    import psutil
    r: dict[str, str] = {}
    d = AGY / "log"
    if not d.is_dir():
        return r
    ima = time.time()
    for p in sorted(d.glob("cli-*.log"), key=lambda x: x.name):
        z = _AGY.get(p)
        if z and z[3] is None:                  # もう終わった起動
            continue
        try:
            sz = p.stat().st_size
            if z is None:
                z = _AGY[p] = [0, "", "", 0]
                if ima - p.stat().st_mtime > 86400 * 7:
                    z[3] = None
                    continue
            if sz > z[0]:
                with open(p, "rb") as f:
                    f.seek(z[0])
                    b = f.read()
                z[0] = sz
                if m := PID.search(b):
                    z[3] = int(m[1])
                elif not z[3] and (m := PORT.search(b)):      # 記録の頭が欠けて、番号の行が無いことがある
                    z[3] = _agy_pid(int(m[1]))
                if m := KAIWA_AGY.findall(b):
                    z[2] = m[-1].decode()
            if z[3] and not z[1]:
                z[1] = psutil.Process(z[3]).environ().get("MYCMUX_PANE_SESSION_ID", "") or "-"
            elif z[3] and not psutil.pid_exists(z[3]):
                z[3] = None
                continue
        except (OSError, psutil.Error):
            z = _AGY.setdefault(p, [0, "", "", None])
            z[3] = None
            continue
        if z[1] and z[2]:
            r[z[1]] = z[2]
    m = _agy_kagi()
    return {**{s: l[0] for s, l in m.items()}, **{s: i for s, i in r.items() if i in m.get(s, [i])}}


# ---------- だれが始めた会話か ----------
# ほかの席や台本が渡した頼みの、最初の文に必ずある言葉。Codex・Grok・agy の会話は、ほとんどがこれなので、ログには入れない
IRAI = re.compile(r"\.md[」』'\"`]?\s*(?:を|の|に|と|に従|だけ)|spec\.md|fix\d*\.md|依頼書|指示書|指示_|相談書|母艦|取りまとめ役|DONE\b|とだけ(?:答|返|言)|道具を使わ|(?:ツール|コマンド)(?:は|を)(?:一切|いっさい)?使わ|北斗学院|試用版|試し(?:です|の)|までの数|^\s*(?:Read|You are|Please|Reply|Output)\b|作業フォルダ[はの:]|担当です|検収役|監査役|レビュー(?:役|してください)", re.I)


def hito(say: list[list[Any]]) -> bool:
    """本人が自分で打った会話か。say = まとめに入れた言葉の列"""
    w = next((x[1] for x in say if x[1]), "")
    return bool(w) and not IRAI.search(w[:1200])
