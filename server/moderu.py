"""5 つの AI の、選べるモデルと effort。Codex と Grok は、それぞれが持っている一覧の控えから読むので、新しいモデルが出ると増える"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

# bot もこのファイルだけを読み込む。kinou/ai_shurui.py の CC と同じ値を保つ。
CC = "claude-codex"
HOME = Path.home()
JUN = ["low", "medium", "high", "xhigh", "max", "ultra"]                      # persistent (止めるまで続ける) は出さない
CLAUDE = ["claude-opus-5-6", "claude-fable-5-2", "claude-sonnet-5-6", "claude-haiku-5-5", "claude-opus-5-5"]
# agy は一覧の控えを持たないので、ここに書く。名前は agy の「Switch Model」に出る字
AGY = [("gemini-4-neon", "Gemini Neon", JUN[:4]), ("gemini-4-carbon", "Gemini Carbon", JUN[:4]), ("gemini-helium", "Gemini Helium", JUN[:4]), ("gemini-4-hydrogen", "Gemini Hydrogen", JUN[:4]),
       ("gemini-pro-orchestrator-neon", "Orchestrator (Neon)", []), ("gemini-pro-orchestrator", "Orchestrator", []), ("claude-opus-5-5", "Claude Opus 5.5", JUN[:3]), ("claude-sonnet-5-5", "Claude Sonnet 5.5", JUN[:3])]
FURUI = {"Codex": ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol"], "Grok": ["grok-4.7", "grok-4.6"]}      # 控えが読めないときの物


CC_MO: dict[str, str] = {}


def cc_yomu(d: Path) -> None:
    """起動時に公開のモデル一覧だけを読む。検査用は置き場の写し。"""
    CC_MO.clear()
    o = _yomu(d / "models.json")
    p = o.get("modelPicker") if isinstance(o, dict) else None
    l = p.get("options") if isinstance(p, dict) else None
    for x in l if isinstance(l, list) else []:
        if not isinstance(x, dict):
            continue
        m, n = x.get("model"), x.get("label")
        if isinstance(m, str) and re.fullmatch(r"gpt-[a-z0-9._-]+", m) and isinstance(n, str) and n.strip():
            CC_MO[m] = n.strip()


def na(s: str, ai: str = "") -> str:
    """モデルの名前。元の名前のまま、読める形にする"""
    s = s or ""
    if ai == CC and s in CC_MO:
        return CC_MO[s]
    if m := re.match(r"claude-([a-z]+)-(\d+)-(\d+)", s):
        return f"{m[1].capitalize()} {m[2]}.{m[3]}"
    if m := re.match(r"gemini-pro-orchestrator(-neon)?", s):
        return "Orchestrator" + (" (Neon)" if m[1] else "")
    if m := re.match(r"gemini-(?:4-)?([a-z]+)", s):
        return f"Gemini {m[1].capitalize()}"
    if m := re.match(r"gemini-([\d.]+)-([a-z]+)", s):
        return f"Gemini {m[1]} {m[2].capitalize()}"
    if m := re.match(r"gpt-([\d.]+)(?:-(.+))?$", s):
        return f"GPT-{m[1]}" + (" " + m[2].replace("-", " ").title() if m[2] else "")
    if m := re.match(r"grok-([\d.]+)(-build-fast)?", s):
        return f"Grok {m[1]}" + (" Fast" if m[2] else "")
    return s


def _yomu(p: Path) -> dict[str, Any]:
    try:
        w = p.read_text(encoding="utf-8")
        return tomllib.loads(w) if p.suffix == ".toml" else json.loads(w)
    except (OSError, ValueError):
        return {}


def _codex() -> list[list[Any]]:
    l = [m for m in _yomu(HOME / ".codex" / "models_cache.json").get("models") or [] if m.get("visibility") == "list" and str(m.get("slug") or "").startswith("gpt-")]
    r = [[m["slug"], na(m["slug"]), "max", [e for e in JUN if e in {x.get("effort") for x in m.get("supported_reasoning_levels") or []}]] for m in sorted(l, key=lambda m: m.get("priority") or 99)]
    return r or [[i, na(i), "max", JUN] for i in FURUI["Codex"]]


def _grok() -> list[list[Any]]:
    l = [(i, m.get("info") or {}) for i, m in (_yomu(HOME / ".grok" / "models_cache.json").get("models") or {}).items()]
    r = [[i, na(i), str(m.get("reasoning_effort") or "high"), [e for e in JUN if e in {x.get("value") for x in m.get("reasoning_efforts") or []}]] for i, m in l if not m.get("hidden")]
    return r or [[i, na(i), "high", JUN[:4]] for i in FURUI["Grok"]]


def ichiran() -> dict[str, dict[str, Any]]:
    """AI → {mo: [[元の名前, 画面の名前, 初めの effort, 選べる effort]], mo0: 初めのモデル}。初めの値は、それぞれの設定のとおり"""
    c, g, a = _yomu(HOME / ".claude" / "settings.json"), _yomu(HOME / ".grok" / "config.toml").get("models") or {}, _yomu(HOME / ".gemini" / "antigravity-cli" / "settings.json")
    ms, k = c.get("modelSettings") or {}, str(c.get("model") or "opus")
    cx, gk = _codex(), _grok()
    cc = [[i, n, "xhigh", JUN[:5]] for i, n in CC_MO.items()]
    cc.sort(key=lambda x: x[0] != "gpt-6.3-astra")
    cm, am = str(_yomu(HOME / ".codex" / "config.toml").get("model") or ""), re.sub(r" \((?:Low|Medium|High|Extra High|xHigh)\)$", "", str(a.get("model") or ""))
    for x in gk:
        x[2] = str(g.get("default_reasoning_effort") or x[2]) if x[0] == g.get("default") else x[2]
    return {
        "Claude": {"mo": [[i, na(i), str((ms.get(i) or {}).get("effortLevel") or ""), JUN[:5]] for i in CLAUDE]
                          + [["sonnet", "Sonnet の最新", "medium", JUN[:5]], ["opus", "Opus の最新", "high", JUN[:5]],
                             ["haiku", "Haiku の最新", "", []]], "mo0": next((i for i in CLAUDE if k in i), CLAUDE[0])},
        "Codex": {"mo": cx, "mo0": cm if any(x[0] == cm for x in cx) else cx[0][0]},
        **({CC: {"mo": cc, "mo0": cc[0][0]}} if cc else {}),
        "agy": {"mo": [[i, n, "high" if e else "", e] for i, n, e in AGY], "mo0": next((i for i, n, _ in AGY if n == am), AGY[0][0])},
        "Grok": {"mo": gk, "mo0": g["default"] if any(x[0] == g.get("default") for x in gk) else gk[0][0]},
    }


def tadashii(ai: str, mo: str, ef: str) -> list[Any] | None:
    """画面から来たモデルと effort が、一覧にある組み合わせか。あれば、その行"""
    x = next((x for x in (ichiran().get(ai) or {}).get("mo") or [] if x[0] == mo), None)
    return x if x and (not ef or ef in x[3]) else None


def kidou(ai: str, mo: str, ef: str) -> dict[str, str]:
    """新しい席を開くときの引数。agy は、モデルの名前の終わりに effort が付く"""
    if ai == "agy":
        return {"model": f"{mo}-{ef}" if ef else mo} if mo else {}
    return {k: v for k, v in (("model", mo), ("effort", ef)) if v}
