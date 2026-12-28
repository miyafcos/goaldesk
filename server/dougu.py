"""道具箱。書く欄から使える skill とコマンドの一覧と、使える枠の残り。どれも、この PC にある物を読むだけ。

ichiran(会話のまとめ)  → 待たせずに返す。古ければ、手持ちの一覧を返しながら裏で作り直す {"hi": [引き出し…], "s": [[元の名前, 引き出し, 画面の名前, 説明, 使った回数, 使える AI], …], "c": {AI: [[コマンド, 説明], …]}}
tsukau(AI, 名前, 文, 新しい席か)  → 席に渡す文。AI ごとに skill の呼び方が違う
waku(mycmux への通信)  → [[AI, 口座の番号, 5 時間の枠の %, 週の枠の %, 週の枠が戻る時刻 (秒), いま使っている口座=1], …]
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from collections import Counter
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any

import kotoba as KO

HOME = Path.home()
DATA = Path(__file__).resolve().parent / "data"
SKILL = {"Claude": HOME / ".claude" / "skills", "Codex": HOME / ".codex" / "skills"}      # Grok は Claude の skill をそのまま読む。agy は読まないので、手順のファイルを読ませる
HOKA = "そのほか"
WABUN = re.compile(r"[ぁ-んァ-ヶ一-鿿]")
YAMETA = re.compile(r"今は停止中|使用停止|互換入口")      # 使うのをやめた skill は出さない
NANOTTE = re.compile(r"[a-z][\w:-]*")
# 席の画面で開く物。画面に出た一覧は、「席の画面」から選ぶ
# AI → [元の名前, 画面の名前, 説明, 組]。「会話」の組は会話そのものが変わる物、「見る・設定」の組は席の画面に出る物
MIRU = "見る・設定"
COMMAND: dict[str, list[list[str]]] = {
    "Claude": [
        ["btw", "/btw", "いまの作業を止めずに 1 つ聞く。会話には残らない", "会話"],
        ["compact", "/compact", "会話を要約して縮め、そのまま続ける", "会話"],
        ["clear", "/clear", "会話を空にして始め直す。前の会話はログに残る", "会話"],
        ["context", "/context", "context を何がどれだけ使っているか", MIRU],
        ["usage", "/usage", "5 時間と週の上限のうち、使った分", MIRU],
        ["status", "/status", "バージョン・アカウント・フォルダ", MIRU],
        ["mcp", "/mcp", "つながっている MCP サーバーと、切れている物", MIRU],
        ["agents", "/agents", "このセッションで使えるサブエージェントの一覧", MIRU],
        ["config", "/config", "表示や通知などの設定", MIRU],
        ["login", "/login", "期限が切れたときや、アカウントを替えるとき", MIRU],
        ["logout", "/logout", "この PC の Claude のセッションが、全部止まる", MIRU],
    ],
    "Codex": [
        ["compact", "/compact", "会話を要約して縮め、そのまま続ける", "会話"],
        ["new", "/new", "会話を空にして始め直す。前の会話はログに残る", "会話"],
        ["status", "/status", "モデル・context の長さ・週の上限の使った分", MIRU],
    ],
    "Grok": [
        ["compact", "/compact", "会話を要約して縮め、そのまま続ける", "会話"],
        ["new", "/new", "会話を空にして始め直す。前の会話はログに残る", "会話"],
        ["usage", "/usage", "この会話で使った量と、かかった額", MIRU],
        ["memory", "/memory", "この AI の memory の一覧", MIRU],
    ],
    "agy": [
        ["btw", "/btw", "いまの作業を止めずに 1 つ聞く。会話には残らない", "会話"],
        ["new", "/new", "会話を空にして始め直す。前の会話はログに残る", "会話"],
        ["usage", "/usage", "上限のうち、使った分", MIRU],
        ["agents", "/agents", "動いているサブエージェントの一覧", MIRU],
        ["artifact", "/artifact", "この会話で作った artifact の一覧", MIRU],
    ],
}


# 席の「/」の一覧に出る、この PC の skill のほかの名前 (12/26 に試し席で拾った。Claude Code 2.1.358・codex-cli 0.180.0・grok 1.0.116)。
# ponytail: 版が上がって増えた名前は載っていない。そのときは、コマンドとしては動かず、文として渡る
MOTO = {k: frozenset(v.split()) for k, v in {
    "Codex": "agents app approve archive cd clear compact config copy daemon daybreak delete diff exit experimental export feedback fork goal hooks ide import init keymap logout mcp memories mention model new permissions persistent pets plan plugins presets ps pwd raw rc recap rename resume review side skills status statusline stop subagents theme title tui usage vim warnings worktree",
    "Claude": "access add-dir advisor android-widget-builder auto-mode-setup autocompact autofix-pr background batch big-bets branch btw buddy bug built-in-browser cd changelog chrome chrome-browser claude-api claude-approvals clear code-review color compact computer-use config context copy dataviz debug deep-research design-sync desktop diff docs doctor docx effort eval-builder exit export fast feedback fewer-permission-prompts focus fork goal google-workspace help hooks ide import import-memory init insights install-github-app install-slack-app iphone-widget-builder keybindings letter list-agents login logout loop mcp memory mobile model morning output-style passes pdf permissions plan plugin plugin-authoring powerup privacy-settings radio rate-limit-options recap reload-plugins reload-skills remote-control remote-env rename resume rewind run run-skill-generator schedule scroll-speed security-review send-to-project ship simplify skill-creator skill-doctor skills snow status statusline steward stickers subtask tasks team-onboarding teleport terminal-setup theme tui ultrareview update-config upgrade usage usage-credits verify voice web-setup workflow-authoring workflows xlsx",
    "Grok": "agmsg always-approve android-widget-builder anything-frontend-art-direction anything-frontend-product-design artifact-emulator auto-review board bookmark brainstorming briefing-ultra briefing-ultra-pack browser-use btw buddy-codex-bridge buddy-settings build-with-ai built-in-browser cc-migrate chrome-browser cm-all code-review compact compact-mode computer-use config-agents context context-window copy create-skill create-workflow crew crew-draft dashboard deep-research delete density design design-qa-evaluation difficulty-extract doc-to-skill docs doctor document-tools dream edit-prompt effort email-assistant estimate-invoice excuse execute-plan export feedback find find-skills flush fork game-assets gemini-cli goal google-workspace help history home hooks imagine imagine-video implement import-claude import-memory inbox-pipeline interaction-ux-flow iphone-widget-builder jump layout-extract learn learn-traces login logout long-running-background-tasks loop marketplace math-scope math-scope-01 math-scope-02 mcps meeting-prep memo memory minimal mistake-tracker model models morning multiline new new-business-planning now office-workflow pdf2png personas plan plugins powerpoint pptx-check pr-babysit privacy product-information-architecture queue quit recap redesign-existing-projects release-notes remember rename resume resume-claude resume-codex resume-cursor review rewind secretary senior-architect senior-prompt-engineer session-archive session-info settings setup-writing-style shutsudai-no-ito skill-creator skill-design-principles skill-scout skills source-command-agmsg staff-workflow statusline style-extract subagent-driven-development supabase-postgres-best-practices tasks theme threejs-frame-conventions timeline timestamps transcript tutorial ui-engineering-design-system ui-ux-pro-max usage vercel-react-best-practices view-plan vim-mode voice web-design-guidelines whisper work-report workflow workflows x-mentor-skill"}.items()}


# うしろに書いた文を、AI に渡さずに捨てるコマンド (12/27 に、Claude は「/名前」のあとに出る案内で、Grok と agy は試し席で見た)。
# 「/effort high」のような英数字の指定は受け取る物があるので、断るのは、日本語の文が付いているときだけ。Codex は、どれも文として渡る
SUTERU = {k: frozenset(v.split()) for k, v in {
    "Claude": "advisor agents autocompact changelog chrome clear color config context copy cost desktop diff doctor effort exit fast focus help hooks ide import install-github-app install-slack-app keybindings list-agents login logout mcp memory mobile model new passes permissions powerup privacy-settings quit radio rate-limit-options recap release-notes reload-plugins reload-skills remote-env reset rewind scroll-speed settings skills stats status stickers tasks teleport terminal-setup theme tui upgrade usage usage-credits voice web-setup workflows",
    "Grok": "always-approve auto-review clear compact-mode config-agents context context-window copy dashboard density docs doctor exit help history home hooks import-claude jump login logout marketplace mcps memory minimal model models multiline new plugins privacy queue quit release-notes rewind session-info settings skills statusline tasks theme timeline timestamps transcript usage",
    "agy": "agents artifact changelog clear config context copy credits detach diff effort exit help hooks keybindings logout mcp new permissions plugin projects quit quota remote-control rewind settings skills statusline tasks theme thinking title undo upgrade usage voice",
}.items()}


# ログイン先は Claude Code のコマンドから変更しない。
COMMAND[AS.CC] = [x for x in COMMAND[AS.CLAUDE] if x[0] not in ("login", "logout")]
MOTO[AS.CC] = MOTO[AS.CLAUDE]
SUTERU[AS.CC] = SUTERU[AS.CLAUDE]


def suteru(ai: str, bun: str) -> str:
    """頭のコマンドが、うしろに書いた文を AI に渡さずに捨てる物なら、その名前"""
    m = re.match(r"/([\w:-]+)\s+", bun)
    return m[1] if m and m[1] in SUTERU.get(ai, ()) and re.search(r"[^\x00-\x7f]", bun[m.end():]) else ""


def kimari() -> dict[str, tuple[str, str, str]]:
    """手で決めた、skill → (分類, 画面の名前, 説明)"""
    r, p = {}, DATA / "dougu.txt"
    for ln in p.read_text(encoding="utf-8").splitlines() if p.is_file() else ():
        if ln.strip() and not ln.startswith("#"):
            k, h, n, w = (x.strip() for x in ln.split("|", 3))
            r[k] = (h, n, w)
    return r


def setsumei(p: Path) -> str:
    """SKILL.md の説明の、初めの文"""
    s = p.read_text(encoding="utf-8", errors="replace")[:5000]
    h = m[1] if (m := re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", s, re.S)) else ""
    m = re.search(r"^description:\s*(?:[>|][-+]?\s*\n((?:[ \t]+.*\n?)+)|(.*))", h, re.M)
    w = re.sub(r"\\n|\s+", " ", (m[1] or m[2] or "").strip().strip("\"'")).strip() if m else ""
    return KO.fuseru(re.split(r"(?<=。)", w)[0][:120]) if WABUN.search(w) else ""


def skill() -> dict[str, tuple[str, list[str]]]:
    """この PC にある skill → (説明, 使える AI)"""
    r: dict[str, tuple[str, list[str]]] = {}
    yameta: set[str] = set()
    for ai, d in (*SKILL.items(), ("Codex", HOME / ".agents" / "skills")):
        for p in d.glob("*/SKILL.md") if d.is_dir() else ():
            n = p.parent.name
            if n.startswith((".", "_")) or not NANOTTE.fullmatch(n):
                continue
            w, l = r.get(n, ("", []))
            r[n] = (w or setsumei(p), list(dict.fromkeys([*l, *(["Claude", "claude-codex", "Grok"] if ai == "Claude" else [ai])])))
            if YAMETA.search(p.read_text(encoding="utf-8", errors="replace")[:1500]):
                yameta.add(n)
    for p in [*(HOME / ".claude" / "commands").glob("*.md"), *(HOME / ".claude" / "commands").glob("*/SKILL.md")]:
        n = p.stem if p.name != "SKILL.md" else p.parent.name
        r.setdefault(n, (setsumei(p), ["Claude", "claude-codex", "Grok"]))
    return {k: v for k, v in r.items() if k not in yameta}


def kazu(z: dict[str, dict[str, Any]]) -> Counter[str]:
    """使った回数。会話の中で使われた物と、自分で打った物"""
    c: Counter[str] = Counter()
    for s in list(z.values()):
        c.update(s.get("wa") or {})
    for d in AS.NE.values():
        try:
            c.update(re.findall(r'"display":"\s*/([a-z][\w:-]*)', (d / "history.jsonl").read_bytes().decode("utf-8", "replace")))
        except OSError:
            pass
    return c


_JOU = threading.Lock()
FURUI = 300                                      # 一覧がこの秒数より古ければ、裏で作り直す
HIKAE_P = DATA / "dougu_ichiran.json"            # 作った一覧の控え。サーバーを起動し直したすぐあとも、これを出す
_MOTSU: dict[str, Any] = {}                      # いま持っている一覧。{"t": 作った時刻, "hi": …, "s": …}
_TSUKURU = threading.Lock()                      # 作り直しは、同時に 1 本だけ


def okiba(d: Path | None) -> None:
    """一覧の控えだけを起動時の置き場に分ける。分類の元は引き続き DATA から読む。"""
    global HIKAE_P
    p = (d or DATA) / "dougu_ichiran.json"
    if HIKAE_P != p:
        _MOTSU.clear()
        HIKAE_P = p


def _tsukuru(z: dict[str, dict[str, Any]]) -> None:
    """一覧を作り直して控える。PC が混むと 50 秒かかることがある。_TSUKURU を取ってから呼ぶ"""
    try:
        n, k = kimari(), kazu(z)
        l = [[i, *(n.get(i) or (HOKA, i, w)), k[i], a] for i, (w, a) in skill().items()]
        hi = list(dict.fromkeys(h for h, *_ in n.values()))
        l.sort(key=lambda x: (-x[4], hi.index(x[1]) if x[1] in hi else 99, x[2]))
        _MOTSU.update({"t": time.time(), "hi": [h for h in [*hi, HOKA] if any(x[1] == h for x in l)], "s": l})
        HIKAE_P.parent.mkdir(parents=True, exist_ok=True)
        t = HIKAE_P.with_name(f"{HIKAE_P.name}.{os.getpid()}.tmp")
        t.write_text(json.dumps(_MOTSU, ensure_ascii=False), encoding="utf-8")
        t.replace(HIKAE_P)
    except Exception as e:                       # noqa: BLE001  前の一覧を出したまま、FURUI 秒あとにもう一度試す
        print("skill の一覧を作り直せない", type(e).__name__, e, flush=True)
        _MOTSU["t"] = time.time()
    finally:
        _TSUKURU.release()


def ichiran(z: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """待たせずに返す。tochuu = 裏で作り直している途中 (画面は、少しあとにもう一度聞く)"""
    if not _MOTSU:
        try:
            o = json.loads(HIKAE_P.read_text(encoding="utf-8"))
            _MOTSU.update({"t": float(o["t"]), "hi": list(o["hi"]), "s": list(o["s"])})
        except (OSError, ValueError, KeyError, TypeError):      # まだ無いか、壊れている。作り終わるまで、画面は「読み込んでいる」と出す
            pass
    if abs(time.time() - _MOTSU.get("t", 0)) > FURUI and _TSUKURU.acquire(blocking=False):
        threading.Thread(target=_tsukuru, args=(z,), daemon=True).start()
    return {"hi": _MOTSU.get("hi", []), "s": _MOTSU.get("s", []), "c": COMMAND, **({"tochuu": 1} if _TSUKURU.locked() else {})}


def tejun(na: str) -> Path | None:
    """skill の手順のファイル"""
    if not NANOTTE.fullmatch(na):
        return None
    c = HOME / ".claude" / "commands"
    return next((p for p in (*(d / na / "SKILL.md" for d in SKILL.values()), c / f"{na}.md", c / na / "SKILL.md") if p.is_file()), None)


def wakaru(ai: str, bun: str, cwd: str = "") -> bool:
    """「/」で始まる文の頭が、その AI のコマンドか skill の名前か。知らない名前だと、Claude と Grok は文ごと捨て、Codex は送らずに欄に残す。agy は文として読む"""
    n = re.match(r"/(\S*)", bun)[1]              # type: ignore[index]
    if ai not in MOTO or n in MOTO[ai]:
        return True
    if ai == "Codex":                            # skill は「$名前」で呼ぶ
        return False
    if ":" in n or tejun(n) or ai == "Grok" and "/" in n:      # 置き場の名前 (/c/Users/…) は、Grok も文として読む
        return True
    c = Path(cwd or HOME) / ".claude"            # 席のフォルダにだけある物
    return bool(NANOTTE.fullmatch(n)) and ((c / "skills" / n / "SKILL.md").is_file() or (c / "commands" / f"{n}.md").is_file())


def tsukau(ai: str, na: str, bun: str, atarashii: bool) -> str:
    """skill を使わせる文。いま動いている席には、その AI の呼び方で渡す"""
    p = tejun(na)
    if not p:
        raise ValueError("この skill は無い")
    if atarashii or ai == "agy":                 # 新しい席は、頼む文をファイルで渡すので、呼び出しの印は使えない
        return f"「{na}」の skill を使って進めてほしい (手順は {p.as_posix()})。" + (f"\n\n{bun}" if bun else "")
    return f"{'$' if ai == 'Codex' else '/'}{na} {bun}".strip()


# ---------- 使える枠の残り ----------
GYOU = re.compile(r"^(\w+) #(\d+) (.*)$")
_WAKU: list[Any] = [0.0, []]


def waku(c: Any) -> list[list[Any]]:
    with _JOU:
        if time.time() - _WAKU[0] < 60:
            return _WAKU[1]
    r: list[list[Any]] = []
    for ai, k in (("Claude", "claude"), ("Codex", "codex"), ("Grok", "grok"), ("agy", "gemini")):
        try:
            l = c.send_request("account.usage", {"provider": k, "brief": True}).get("lines") or []
        except Exception:                        # noqa: BLE001  枠を聞けない AI は、出さない
            continue
        for x in l:
            m = GYOU.match(x)
            if not m:
                continue
            t = dict(re.findall(r"([\w-]+)=(\S+)", m[3]))
            d = t.get("7d") or t.get("gemini-7d") or "?"
            h = t.get("5h") or t.get("gemini-5h") or "?"
            r.append([ai, int(m[2]), _wari(h), _wari(d), _itsu(d), int(m[3].rstrip().endswith("active") or len(l) == 1)])
    with _JOU:
        _WAKU[:] = [time.time(), r]
    return r


def _wari(s: str) -> int | None:
    m = re.match(r"(\d+)%", s)
    return int(m[1]) if m else None


def _itsu(s: str) -> int | None:
    try:
        return round(dt.datetime.fromisoformat(s.partition("/")[2].replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


if __name__ == "__main__":
    import sys

    import ugoku_seki as US
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    _TSUKURU.acquire()
    _tsukuru(json.loads((DATA / "kura.json").read_text(encoding="utf-8")))
    o = ichiran({})
    for y in o["s"]:
        print(y)
    print(o["hi"], len(o["s"]))
    print(waku(US.tsunagu()[1]))
