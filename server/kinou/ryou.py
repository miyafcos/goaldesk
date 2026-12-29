"""会話 1 本の CTX (上限に対する割合) と総額を、会話の記録から数える。画面が、開いている会話の分だけを /api/ryou に聞く。

記録は読むだけ。1 回に読むのは TOKI 秒までで、残りがあれば mada を付けて返し、画面が続けて聞く (2GB を超える記録がある)。
読んだ位置を data/ryou.json に控え、次は増えた分だけを読む。開いている会話は、サーバーが裏で先に数えておく (mawaru)。
数え方: Claude は返事 1 つ (message.id) ごとの usage に、API の単価を掛ける。サブエージェントの記録も足す。
  端末の下に出る額と突き合わせた (12/29・25 本): 開き直していない会話は、端末の 0.74〜1.00 倍 (多くは 0.94〜0.98 倍)。題を付けるときなどの小さい呼び出しが、記録に残らないため。
  開き直した会話は、端末が 0 から数え直すので、こちらの方が多い。
claude-codex は Claude と同じ書き方。GPT には単価が無いので、トークン数も数える。
Codex は単価を持たないので、新しく読んだ分と書いた分のトークン数だけを返す。Grok と agy の記録には、使った量が無い"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_shurui as AS  # noqa: E402
import kura as KU  # noqa: E402
import yomu as Y  # noqa: E402

P = KU.DATA / "ryou.json"
TOKI = 1.0
NOKOSU_N = 6000                                    # 控える記録の数。古い物から落とす。開いている会話の記録より少ないと、毎回数え直すことになる (12/29 は 45 会話で 1,643 本。1 会話で 1,355 本の物もある)
NOKOSU_T = 600                                     # 控えをファイルに書く間隔 (秒)。その間に止まったら、増えた分だけを読み直す
YASUMI = 2.0                                       # 裏で数えるときに、TOKI 秒ごとに休む秒数
SAIGO_N = 20                                       # 1 つの返事は何行かに分かれて書かれ、間にほかの行が入る。同じ返事を 2 回足さないように控える数
JOU = threading.Lock()
_H: dict[str, dict[str, Any]] | None = None
_T = 0.0                                           # 控えを書いた時刻
_MI = 0                                            # そのあとに読んで、まだ控えに書いていない量 (バイト)
# 100 万トークンあたりのドル (入力, 5 分のキャッシュに書く, 1 時間のキャッシュに書く, キャッシュから読む, 出力)。https://platform.claude.com/docs/en/about-claude/pricing を 2026-12-29 に見た
TANKA = {
    "claude-fable-5-2": (8, 10, 16, .2, 40), "claude-fable-5-1": (10, 12.5, 20, .25, 50), "claude-fable-5": (10, 12.5, 20, 1, 50),
    "claude-opus-5-6": (4, 5, 8, .2, 20), "claude-opus-5-5": (4, 5, 8, .2, 20), "claude-opus-5": (5, 6.25, 10, .5, 25),
    "claude-sonnet-5-6": (2, 2.5, 4, .1, 10), "claude-sonnet-5-5": (2, 2.5, 4, .1, 10), "claude-sonnet-5": (2, 2.5, 4, .2, 10),
    "claude-haiku-5-5": (.1, .125, .2, .01, .5), "claude-haiku-4-5": (1, 1.25, 2, .1, 5),
    **dict.fromkeys(("claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-opus-4-5"), (5, 6.25, 10, .5, 25)), "claude-sonnet-4-6": (3, 3.75, 6, .3, 15),
}


def _hajime() -> dict[str, Any]:
    """まだ読んでいない記録"""
    return {"off": 0, "gaku": 0.0, "tok": 0, "mado": None, "saigo": {}, "mae": 0, "nai": ""}


def _hiraku() -> dict[str, dict[str, Any]]:
    """控えを読む。無い・壊れた物と、あとから単価を足したモデルの物は捨てる。数え直せば戻る"""
    try:
        o = json.loads(P.read_text(encoding="utf-8"))
        return {k: v for k, v in o.items() if isinstance(v, dict) and v.keys() >= _hajime().keys() and kingaku(str(v["nai"]), {}) is None}
    except (OSError, ValueError, AttributeError):
        return {}


def kingaku(mo: str, u: dict[str, Any]) -> float | None:
    """返事 1 つの額 (ドル)。単価の分からないモデルは None"""
    t = TANKA.get(re.sub(r"-\d{8}$", "", mo))
    if not t:
        return None
    w1 = int((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
    n = [int(u.get("input_tokens") or 0), int(u.get("cache_creation_input_tokens") or 0) - w1, w1, int(u.get("cache_read_input_tokens") or 0), int(u.get("output_tokens") or 0)]
    bai = (5 if mo.startswith("claude-haiku-5-5") and sum(n[:4]) > 100_000 else 1) * (2 if u.get("speed") == "fast" else 1)      # Haiku 5.5 は、入力が 10 万トークンを超えると 5 倍
    return sum(a * b for a, b in zip(n, t)) * bai / 1e6 + int((u.get("server_tool_use") or {}).get("web_search_requests") or 0) * .01


def _claude(d: dict[str, Any], b: bytes) -> tuple[str, dict[str, Any]] | None:
    """返すのは、数えた返事の番号と usage"""
    if b'"subtype":"compact_boundary"' in b[:600]:      # 圧縮した。次の返事までは、圧縮したあとの量を出す
        n = Y.asshuku(b)
        if n and d["mado"]:
            d["mado"][0] = n
        return None
    if b'"usage"' not in b or b'"type":"assistant"' not in b:
        return None
    o = json.loads(b)
    m = o.get("message") or {}
    u, mo = m.get("usage"), str(m.get("model") or "")
    if not u or mo == "<synthetic>":
        return None
    g, i = kingaku(mo, u), str(m.get("id") or "")
    d["gaku"] += (g or 0) - d["saigo"].pop(i, 0)
    d["saigo"][i] = g or 0
    while len(d["saigo"]) > SAIGO_N:
        d["saigo"].pop(next(iter(d["saigo"])))
    if g is None:
        d["nai"] = mo or "?"
    if not o.get("isSidechain"):
        j = Y.jougen(mo)
        d["mado"] = [Y.ryou(u), j] if j else None      # 上限の分からないモデルに替えたら、前のモデルの割合を残さない
    return i, u


def _cc(d: dict[str, Any], b: bytes) -> None:
    if x := _claude(d, b):
        n, s = sum(int(x[1].get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens")), d.setdefault("saigo_tok", {})
        d["tok"] += n - s.pop(x[0], 0)
        s[x[0]] = n
        while len(s) > SAIGO_N:
            s.pop(next(iter(s)))


def _codex(d: dict[str, Any], b: bytes) -> None:
    if b'"token_count"' not in b:
        return
    i = (json.loads(b).get("payload") or {}).get("info") or {}
    if u := i.get("total_token_usage"):
        n = int(u.get("total_tokens") or 0) - int(u.get("cached_input_tokens") or 0)
        d["tok"] += n - (d["mae"] if n >= d["mae"] else 0)      # 開き直すと、0 から数え直す
        d["mae"] = n
    a, j = (i.get("last_token_usage") or {}).get("total_tokens"), i.get("model_context_window")
    if a and j:
        d["mado"] = [int(a), int(j)]


def _tsuzuki(p: Path, ai: str, owari: list[float]) -> tuple[dict[str, Any], bool]:
    """記録 1 つの続きを読む。返すのは、数えた物と、まだ残りがあるか。
    owari は、今回読むのをやめる時刻。初めて読む物があったときに決まる (読み終えた物を確かめる時間は数えない。数えると、記録の本数が多い会話で先に進めなくなる)"""
    global _MI
    assert _H is not None
    sz, k = p.stat().st_size, str(p)
    d = _H.get(k)
    if not d or d["off"] > sz:                     # 初めてか、作り直された記録
        d = _hajime()
    _H.pop(k, None)
    _H[k] = d                                      # 新しく聞かれた物を、うしろに
    if d["off"] < sz:
        if not owari:
            owari.append(time.time() + TOKI)
        elif time.time() > owari[0]:
            return d, True
        gyou = {"Codex": _codex, AS.CC: _cc}.get(ai, _claude)
        with open(p, "rb") as f:
            f.seek(d["off"])
            for n, b in enumerate(iter(f.readline, b"")):
                if not b.endswith(b"\n"):          # 書きかけの行。次に読む
                    return d, False
                try:
                    gyou(d, b)
                except (ValueError, TypeError, AttributeError) as e:
                    print("使った量を読めない行", p.name, d["off"], repr(e)[:120], flush=True)
                d["off"] += len(b)
                _MI += len(b)
                if n % 50 == 0 and time.time() > owari[0]:
                    return d, d["off"] < sz
    return d, False


def ima(ai: str, p: str) -> dict[str, Any] | None:
    """会話の記録 p の {bu: CTX の %, gaku: ドル, tok: トークン数, mada: まだ数えている}。無い項目は、分からない物"""
    global _H, _T, _MI
    q = Path(p)
    if ai != "Codex" and not AS.claude_gata(ai) or not q.is_file():
        return None
    if not JOU.acquire(timeout=TOKI):              # ほかの会話を数えている
        return {"mada": 1}
    try:
        if _H is None:
            _H = _hiraku()
        owari: list[float] = []
        d, mada = _tsuzuki(q, ai, owari)
        gaku, nai, tok, mado = d["gaku"], d["nai"], d["tok"], None if mada else d["mado"]      # 途中で止めたら、CTX は古い返事の物なので出さない
        for c in sorted((q.with_suffix("") / "subagents").rglob("*.jsonl")) if AS.claude_gata(ai) else []:
            if mada:
                break
            x, mada = _tsuzuki(c, ai, owari)
            gaku, nai, tok = gaku + x["gaku"], nai or x["nai"], tok + x["tok"]
        while len(_H) > NOKOSU_N:
            _H.pop(next(iter(_H)))
        if _MI and time.time() - _T > (60 if _MI > 100e6 else NOKOSU_T):      # 初めて数えている間は、途中で止まっても続きから読めるように 1 分おき
            KU.nokosu(_H, P)
            _T, _MI = time.time(), 0
        r: dict[str, Any] = {"mada": int(mada)}
        if mado:
            r["bu"] = Y.wariai(mado)
        if not mada and AS.claude_gata(ai) and gaku and not nai:      # 単価の分からないモデルが混ざると、足りない額になる。出さない
            r["gaku"] = round(gaku, 2)
        if not mada and tok:
            r["tok"] = tok
        return r
    finally:
        JOU.release()


def mawaru(ichiran: Callable[[], list[tuple[str, str]]], tomare: threading.Event, byou: float = 60) -> None:
    """開いている会話 (ichiran = (AI, 記録) の一覧) を、裏で先に数えておく"""
    while not tomare.wait(byou):
        for ai, p in ichiran():
            try:
                while (r := ima(ai, p)) and r["mada"]:
                    if tomare.wait(YASUMI):
                        return
            except OSError as e:                   # 数えている間に消えた記録。次の回に任せる
                print("使った量を数えられない", Path(p).name, type(e).__name__, e, flush=True)
