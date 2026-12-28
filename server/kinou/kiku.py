"""AI (Claude か Codex) に 1 回だけ聞いて、JSON の答えを受け取る。会話の記録は残さず、ファイルの書き換えもさせない"""
from __future__ import annotations

import ai_shurui as AS
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

Era = tuple[str, str, str]                          # AI、モデルの元の名前、effort (空 = モデルの既定)
KITEI: Era = ("Claude", "opus", "high")             # 選んでいないとき。opus は、そのとき一番新しい Opus になる


def _claude(mo: str, ef: str, system: str = "You answer with JSON only.") -> list[str]:
    return [shutil.which("claude") or "claude", "-p", "--model", mo, *(["--effort", ef] if ef else []), "--no-session-persistence", "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--system-prompt", system, "--output-format", "json"]


def _codex(mo: str, ef: str, de: str) -> list[str]:
    """本人の設定ファイルは読ませない (fast モードや MCP が入り込まないように)"""
    return [shutil.which("codex") or "codex", "exec", "--model", mo, *(["-c", f"model_reasoning_effort={ef}"] if ef else []), "-c", "features.fast_mode=false", "--ignore-user-config", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", "-C", tempfile.gettempdir(), "-o", de, "-"]


def _hashiru(c: list[str], t: str, byou: int) -> tuple[int, str, str]:
    """時間切れのときは、起動したプロセスを子まで止める (codex は .cmd の下で動くので、親だけ止めても残る)"""
    p = subprocess.Popen(c, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=tempfile.gettempdir(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         env={k: v for k, v in os.environ.items() if not k.upper().startswith("MYCMUX")})      # サーバーを起動したセッションの子として数えられないように (agento.py)
    try:
        o, e = p.communicate(t, timeout=byou)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        else:
            p.kill()
        p.communicate()
        raise
    return p.returncode, o, e


def _json(a: str) -> Any:
    i = min(x for x in (a.find("["), a.find("{")) if x >= 0)
    return json.loads(a[i:max(a.rfind("]"), a.rfind("}")) + 1])


def hashiraseru(era: Era, t: str, byou: int, system: str) -> tuple[int, str, str]:
    ai, mo, ef = era
    if ai == AS.CLAUDE:
        return _hashiru(_claude(mo, ef, system), t, byou)
    if ai != "Codex":
        raise ValueError("選べない AI")
    f, de = tempfile.mkstemp(suffix=".txt")
    os.close(f)
    try:
        rc, o, e = _hashiru(_codex(mo, ef, de), "ツールは使わず、この文だけを読んで、JSON だけを答える。\n\n" + t, byou)
        a = Path(de).read_text(encoding="utf-8")
        return rc, json.dumps({"result": a}), e
    finally:
        Path(de).unlink(missing_ok=True)


def kiku(t: str, era: Era = KITEI, byou: int = 900) -> Any:
    """読める JSON が返らなければ None"""
    try:
        rc, o, _ = hashiraseru(era, t, byou, "You answer with JSON only.")
        return _json(json.loads(o)["result"]) if not rc else None
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired):
        return None
