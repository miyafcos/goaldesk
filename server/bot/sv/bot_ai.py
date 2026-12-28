"""1 回ごとに空の場所で、会話を引き継がずに起動する。JSON の中身の検査は bot_kotae。"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

from . import bot_process
from .bot_settei import ai_ok
from .bot_tsunagi import Tsunagi, codex_dame

Era = tuple[str, str, str]
SONNET: Era = ("Claude", "claude-sonnet-5-6", "medium")
ICHIRAN = ("Claude", "Codex", "agy", "Grok")
SYSTEM = "Answer with one JSON object only. No tools, no external access."
# 読む・書く・コマンドを頼んでも起きないことを、2026-12-28 に作り物の文で確かめた。使えなくなった AI は、ここに理由を書く。
KAKUNIN: dict[str, str] = {"Claude": "", "Codex": "", "agy": "", "Grok": ""}
# agy はツールの一覧を起動の引数では絞れない。作業フォルダに置いた定義の tools を空にして絞る。
AGENTO = "bot-answer"
KAI = "kai-"  # 1 回ごとの作業フォルダの頭の字
AGENTO_BUN = f"""---
name: {AGENTO}
description: Answers with one JSON object only
mainAgent: true
subagent: false
tools: []
---
{SYSTEM}
"""
# Grok は Claude・Cursor・Codex の設定 (hook・MCP・skill・決まり) も読み込む。読ませない。
# ~/.grok/config.toml に書いた自分の hook だけは、-p では止める引数が無い。いまあるのは mycmux の 1 本で、kankyo が値を渡さないので何もせずに終わる。
GROK_NASHI = {f"GROK_{ta}_{na}_ENABLED": "false" for ta in ("CLAUDE", "CURSOR", "CODEX")
              for na in ("AGENTS", "HOOKS", "MCPS", "RULES", "SKILLS")} | {
                  "GROK_SESSION_SEARCH": "0", "GROK_WORKFLOWS": "0"}
# 前の物から見て、初めに当たった理由を画面に出す。英語の文と終了番号は出さない。
RIYUU = ((r"usage.?limit|out of (?:extra )?usage|credit balance|rate.?limit|quota|\b429\b|limit reached|hit your .{0,20}limit", "{} の枠を使い切っている"),
         (r"overloaded|\b529\b|\b503\b|high demand|at capacity", "{} が混み合っている。少し待ってから、もう一度動かしてほしい"),
         (r"\blog ?in\b|logged out|unauthori[sz]ed|(?<![:\d])\b401\b|authenticat|(?:token|session|credentials?|login)\b.{0,30}\bexpired", "{} のログインが切れている"))
# AI が使う自分の会社の分だけを残し、ほかの鍵を渡さない。
KAGI = re.compile(r"TOKEN|SECRET|PASSW|API_?KEY|CREDENTIAL")
JIBUN = {"Claude": ("ANTHROPIC_", "CLAUDE_"), "Codex": ("OPENAI_", "CODEX_"),
         "agy": ("GEMINI_", "GOOGLE_", "ANTIGRAVITY_"), "Grok": ("GROK_", "XAI_")}


def jikkou(ai: str) -> str:
    if os.name != "nt":  # Mac は、シェルを通さずに開ける
        if ai in ICHIRAN and (path := shutil.which(ai.lower())):
            return path
    elif ai == "Codex":
        # .cmd 経由では引数をシェルが解釈する。npm の現行版が使う本体だけを直接開く。
        if bat := shutil.which("codex.cmd"):
            vendor = Path(bat).parent / "node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor"
            for p in (vendor / "x86_64-pc-windows-msvc/bin/codex.exe", vendor / "x86_64-pc-windows-msvc/codex/codex.exe"):
                if p.is_file():
                    return str(p)
    if os.name == "nt" and ai in ICHIRAN and (path := shutil.which(ai.lower() + ".exe")):
        return path
    raise ValueError(f"{ai} の起動に必要なファイルがない")


def eraberu() -> dict[str, dict[str, Any]]:
    d = {}
    for ai in ICHIRAN:
        dame = KAKUNIN[ai]
        try:
            jikkou(ai)
        except ValueError as e:
            dame = str(e)
        d[ai] = {"dame": dame, "web": False}
    return d


def hikisu(era: Era, cwd: Path) -> list[str]:
    ai, mo, ef = era
    exe = jikkou(ai)
    model = ["--model", mo, *(["--effort", ef] if ef else [])]
    if ai == "Claude":
        return [exe, "-p", *model, "--no-session-persistence", "--tools", "", "--setting-sources", "",
                "--disable-slash-commands", "--no-chrome", "--permission-mode", "dontAsk",
                "--permission-prompts", "none", "--strict-mcp-config", "--system-prompt", SYSTEM,
                "--output-format", "json"]
    if ai == "Codex":
        nashi = ("fast_mode", "ultrafast_mode", "shell_tool", "unified_exec", "shell_snapshot",
                 "apps", "plugins", "browser_use", "browser_use_external", "computer_use",
                 "in_app_browser", "image_generation", "multi_agent", "multi_agent_v2", "memories",
                 "view_image", "goals", "sleep_tool", "hooks", "tool_suggest")
        return [exe, "exec", "--model", mo, *(["-c", f'model_reasoning_effort="{ef}"'] if ef else []),
                "--ignore-user-config", "--ephemeral", "--no-subagents", "--sandbox", "read-only", "--skip-git-repo-check",
                "-c", 'approval_policy="never"', "-c", 'web_search="disabled"', "-c", "project_doc_max_bytes=0",
                *(item for feature in nashi for item in ("-c", f"features.{feature}=false")),
                "-C", str(cwd), "--json", "-"]
    if ai == "agy":
        settings = {"toolPermission": "strict", "permissions": {"allow": [], "ask": [], "deny": [
            "command(*)", "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "mcp(*)"]}}
        return [exe, *model, "--no-server", "--disable-slash-commands", "--sandbox", "--agent", AGENTO,
                "--settings", json.dumps(settings, separators=(",", ":")),
                "--input-format", "stream-json", "--output-format", "stream-json", "-p="]
    if ai == "Grok":
        # --tools を空にすると全部のツールが残る。害の無いメモ用の 1 つだけを名指しする。
        return [exe, "-p", "-", "--cwd", str(cwd), *model, "--permission-mode", "dontAsk", "--tools", "todo_write",
                "--disallowed-tools", "search_tool,use_tool", "--deny", "MCPTool(*)",
                "--no-subagents", "--no-memory", "--disable-web-search", "--system-prompt", SYSTEM,
                "--max-turns", "2", "--output-format", "json"]
    raise ValueError("使えない AI が選ばれている")


def nyuryoku(ai: str, w: str) -> str:
    """agy は 1 行 1 件の JSON で受け取る。ほかは文のまま渡す。"""
    if ai == "agy":
        return json.dumps({"event": "user", "message": {"role": "user", "content": w}}) + "\n"
    return w


def kankyo(ai: str) -> dict[str, str]:
    """この会話の席として扱われないよう、mycmux と Orca の値を渡さない (agy の hook は、Orca の値が無ければ何もしない)。"""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("MYCMUX", "ORCA"))
           and (not KAGI.search(k.upper()) or k.upper().startswith(JIBUN[ai]))}
    return env | GROK_NASHI if ai == "Grok" else env


def naze(ai: str, bun: str) -> RuntimeError:
    return RuntimeError(next((w.format(ai) for k, w in RIYUU if re.search(k, bun, re.I)), f"{ai} が途中で止まった"))


def _gyou(stdout: str) -> list[dict[str, Any]]:
    """agy の 1 行 1 件の出力。更新の知らせなど、JSON でない行は飛ばす。"""
    rows = []
    for s in stdout.splitlines():
        try:
            rows.append(json.loads(s, object_pairs_hook=_hitotsu))
        except json.JSONDecodeError:
            continue
    return [r for r in rows if isinstance(r, dict)]


def _honbun(ai: str, stdout: str) -> str:
    """Grok は答えの前に知らせの行が付くことがある。行の頭から始まる JSON だけを見る。"""
    m = re.search(r"^\{", stdout, re.M) if ai == "Grok" else None
    return stdout[m.start():] if m else stdout


def dekita(ai: str, stdout: bytes) -> bool:
    """答えを最後まで受け取れたか。書きかけの JSON は読めないので、False のまま待つ。"""
    try:
        s = stdout.decode("utf-8-sig")
        if ai == "agy":
            return any(r.get("event") == "result" for r in _gyou(s))
        return isinstance(json.loads(_honbun(ai, s)), dict)
    except (ValueError, AttributeError, RecursionError):
        return False


def _hitotsu(items: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


def hodoku(w: str) -> str:
    """答えの全体を 1 つのコード枠で包む AI がある。外側の枠だけを外し、前後に文があれば触らない。"""
    m = re.fullmatch(r"\s*```(?:json)?[ \t]*\r?\n(\{.*\})\s*```\s*", w, re.S | re.I)
    return m[1] if m else w


def yomitoru(ai: str, stdout: str) -> str:
    """起動直後の警告や途中の出力から、答えに似た部分を拾わない。"""
    try:
        if ai == "Codex":
            rows = [json.loads(s, object_pairs_hook=_hitotsu) for s in stdout.splitlines() if s.strip()]
            if any(r.get("type") in ("turn.failed", "error") for r in rows):
                raise naze(ai, stdout)
            if (not rows or rows[-1].get("type") != "turn.completed"
                    or sum(r.get("type") == "turn.completed" for r in rows) != 1):
                raise ValueError
            items = [r["item"] for r in rows if r.get("type") == "item.completed"]
            if any(r.get("item", {}).get("type") not in ("agent_message", "reasoning")
                   for r in rows if str(r.get("type")).startswith("item.")):
                raise RuntimeError("許可していない操作があったので、中止した")
            ans = [x.get("text") for x in items if x["type"] == "agent_message"]
            if len(ans) != 1:
                raise ValueError
            w = ans[0]
        elif ai == "agy":
            rows = _gyou(stdout)
            if any(r["step_update"].get("step_type") not in ("user_input", "agent_response")
                   for r in rows if r.get("event") == "step_update"):
                raise RuntimeError("許可していない操作があったので、中止した")
            owari = [r["result"] for r in rows if r.get("event") == "result"]
            if len(owari) != 1:
                raise ValueError
            if owari[0].get("status") != "SUCCESS":
                raise naze(ai, json.dumps(owari[0]))
            w = owari[0].get("response")
        else:
            o = json.loads(_honbun(ai, stdout), object_pairs_hook=_hitotsu)
            if o.get("is_error") or o.get("error"):
                raise naze(ai, stdout)
            w = o.get("result")
        if not isinstance(w, str):
            raise ValueError
        return hodoku(w)
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError):
        raise ValueError(f"{ai} から答えを読み取れなかった") from None


class Ai:
    def __init__(self, data: Path, tsunagi: Tsunagi):
        self.ne = data / "ai"
        self.ts = tsunagi
        self.era = eraberu()

    def katazukeru(self) -> None:
        """強制終了で残った、前の回の作業フォルダを消す。保存先を開けたあと (ほかに動いていないとき) だけ呼ぶ。"""
        for p in self.ne.glob(KAI + "*"):
            shutil.rmtree(p, ignore_errors=True)

    def kiku(self, w: str, era: Era, byou: float, tome: threading.Event) -> str:
        ai_ok(*era, self.era)
        ai = era[0]
        if ai == "Codex":
            try:
                waku = self.ts.waku()
            except (RuntimeError, OSError, ValueError):
                waku = []
            if dame := codex_dame(waku):
                raise RuntimeError(dame + "、始めていない")
        if tome.is_set():
            raise InterruptedError
        self.ne.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=KAI, dir=self.ne) as tmp:
            cwd = Path(tmp).resolve()
            if ai == "agy":
                (cwd / ".agents/agents").mkdir(parents=True)
                (cwd / ".agents/agents" / f"{AGENTO}.md").write_text(AGENTO_BUN, encoding="utf-8", newline="\n")
            r = bot_process.ugokasu(hikisu(era, cwd), cwd, nyuryoku(ai, w), byou, tome, kankyo(ai),
                                    (lambda b: dekita(ai, b)) if ai in ("agy", "Grok") else None)
        if r.returncode:
            raise naze(ai, r.stderr + r.stdout[-4000:])
        return yomitoru(ai, r.stdout)
