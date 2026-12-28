"""画面・会話の形式と、使う枠を別々に判定する。"""
import re
from pathlib import Path

CLAUDE = "Claude"
CC = "claude-codex"
AI5 = ("Claude", "Codex", CC, "agy", "Grok")
HOME = Path.home()
NE = {"Claude": HOME / ".claude", CC: HOME / ".claude-codex/config"}


def claude_gata(ai: str) -> bool:
    return ai in NE


def _cc_waku(mo: str) -> tuple[str, ...]:
    """起動側の dispatcher/routes.py と同じく、明示した送り先を優先する。"""
    m = mo.strip().lower() if isinstance(mo, str) else ""
    if m.startswith("anthropic/gateway/"):
        family, _, name = m.removeprefix("anthropic/gateway/").partition("/")
        if name:
            return {"codex": ("Codex",), "claude": (CLAUDE,), "fugu": (),
                    "fcc": (), "opencode-go": ()}.get(family, ("Codex", CLAUDE))
    if m.startswith("claude"):
        return (CLAUDE,)
    if m.startswith("gpt-"):
        return ("Codex",)
    # 会話の記録には提供元を省いたモデル名だけが残ることがある。
    if m.startswith(("gemini", "fugu", "opencode-go/", "open_router/", "ollama/", "fcc-",
                     "glm", "qwen", "kimi", "deepseek", "minimax", "mimo")):
        return ()
    return ("Codex", CLAUDE)


def codex_waku(ai: str, mo: str = "") -> bool:
    return ai == "Codex" or ai == CC and "Codex" in _cc_waku(mo)


def claude_waku(ai: str, mo: str = "") -> bool:
    return ai == CLAUDE or ai == CC and CLAUDE in _cc_waku(mo)


def kiroku_ne() -> list[Path]:
    return [d / "projects" for d in NE.values() if (d / "projects").is_dir()]


def kiroku_ai(p: Path) -> str:
    return CC if p.is_relative_to(NE[CC]) else "Claude"


def atarashii(p: Path) -> int:
    try:
        return p.stat().st_mtime_ns
    except OSError:
        return -1


def kiroku(i: str) -> Path | None:
    if not re.fullmatch(r"[a-f0-9]{8}", i):
        return None
    return max((p for d in kiroku_ne() for p in d.glob(f"*/{i}-*.jsonl")), key=atarashii, default=None)


def sessions_ne() -> list[tuple[str, Path]]:
    return [(ai, d / "sessions") for ai, d in NE.items()]
