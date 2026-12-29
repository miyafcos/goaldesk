"""要確認の返信文の提案と、ピン止め。画面 (henji.js) が、開いている間だけ頼む。

GET  /api/henji_ari   これまでに作った返信文と、ピン止めしたセッション
POST /api/henji       届いた報告 1 通に、分け方の判定・用件・返信文を作る。同じ報告には 1 回だけ。hoka=1 (ほかの文) のときだけ毎回作る
POST /api/henji_era   どの方向の文が選ばれたかを残す
POST /api/pin         ピン止めを付ける・外す

AI は Claude Sonnet・effort low。プロンプトは henji_prompt.txt、返事の例は data/henji_rei.json (無ければ例を付けない)
"""
from __future__ import annotations

import difflib
import json
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kiku as K  # noqa: E402
import kura as KU  # noqa: E402

ERA: K.Era = ("Claude", "sonnet", "low")            # sonnet は、そのとき一番新しい Sonnet になる
BYOU = 60
PROMPT = Path(__file__).resolve().parent / "henji_prompt.txt"
HENJI_P, PIN_P, ERABI_P, REI_P = (KU.DATA / n for n in ("henji.json", "henji_pin.json", "henji_era.jsonl", "henji_rei.json"))
NOKOSU = 3 * 86400                                  # 返信文を残す秒数
MACHI = ("質問", "指示待ち", "操作", "報告")
HOUKOU = ("進める", "条件", "直す", "確かめる", "任せる", "続ける", "やめる")
KATAYORI = ""                                       # 使う人の、返事の書き方の偏り。1 文で書くと、返信文の提案が寄る
SEKI = threading.Semaphore(3)                       # 同時に動かす数。PC のメモリを使いすぎないようにする
JOU = threading.Lock()
TSUKURI: dict[tuple[str, int], threading.Event] = {}


def _yomu(p: Path) -> dict[str, Any]:
    try:
        o = json.loads(p.read_text(encoding="utf-8"))
        return o if isinstance(o, dict) else {}
    except (OSError, ValueError):
        return {}


def _rei() -> str:
    try:
        l = [r for r in json.loads(REI_P.read_text(encoding="utf-8")) if 6 < len(r["henji"]) < 220][:12]
    except (OSError, ValueError, KeyError, TypeError):
        return "(なし)"
    return "\n".join(f"報告の終わり: {r['houkoku_no_owari'][-160:]}\n返事: {r['henji'][:200]}\n" for r in l)


def kumu(o: dict[str, Any]) -> str:
    """AI に渡す文。長い報告は、頭と終わりだけを渡す"""
    h = str(o.get("rep") or "")
    h = h if len(h) <= 6000 else f"{h[:1500]}\n(中略)\n{h[-4500:]}"
    d = {"houkoku": h, "mae": str(o.get("mae") or "")[:600], "goal": str(o.get("goal") or "")[:200], "seikabutsu": "、".join(map(str, o.get("seika") or []))[:400],
         "ran": str(o.get("ran") or "")[:400], "dashita": "\n".join(map(str, o.get("dashita") or []))[:1500], "katayori": KATAYORI, "rei": _rei()}
    return re.sub(r"\{(%s)\}" % "|".join(d), lambda m: d[m[1]], PROMPT.read_text(encoding="utf-8"))


def _niteru(a: str, b: str) -> bool:
    a, b = (re.sub(r"[\s、。「」]", "", x) for x in (a, b))
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() > .82


def totonoeru(t: Any, dashita: list[str]) -> dict[str, Any]:
    """AI の答えを、画面に渡す形にする。前に出した文と、同じ意味の文は落とす"""
    t = t if isinstance(t, dict) else {}
    k: list[dict[str, Any]] = []
    for x in t.get("k") if isinstance(t.get("k"), list) else []:
        w = str(x.get("w") or "").strip() if isinstance(x, dict) else ""
        if not w or len(w) > 300 or any(_niteru(w, y) for y in [*(z["w"] for z in k), *dashita]):
            continue
        k.append({"h": x["h"] if x.get("h") in HOUKOU else "続ける", "w": w, "soto": bool(x.get("soto")), "kiita": bool(x.get("kiita"))})
    n = t.get("kazu")
    return {"machi": t["machi"] if t.get("machi") in MACHI else "", "youken": " ".join(str(t.get("youken") or "").split())[:60], "kazu": n if isinstance(n, int) and 0 <= n < 20 else 0, "k": k[:6]}


def _tsukuru(o: dict[str, Any]) -> dict[str, Any]:
    with SEKI:
        t0, a = time.time(), K.kiku(kumu(o), ERA, BYOU)
    if a is None:
        print(time.strftime("%m/%d %H:%M:%S"), f"返信文を作れなかった {str(o['s'])[:8]} ({time.time() - t0:.0f} 秒)", flush=True)
    return totonoeru(a, [str(x) for x in o.get("dashita") or []])


def tsukuru(o: dict[str, Any]) -> dict[str, Any]:
    """同じ報告を同時に頼まれたら (PC と Mac で開いているとき)、先の 1 回を待つ"""
    s, at = str(o["s"])[:64], int(o.get("at") or 0)
    if o.get("hoka"):
        return {"ok": True, **_tsukuru(o)}
    with JOU:
        x = _yomu(HENJI_P).get(s)
        if x and x["at"] == at:
            return {"ok": True, **x}
        e, saki = TSUKURI.get((s, at)), False
        if not e:
            e, saki = threading.Event(), True
            TSUKURI[(s, at)] = e
    if not saki:
        e.wait(3 * BYOU)
        x = _yomu(HENJI_P).get(s)
        return {"ok": True, **x} if x and x["at"] == at else {"ok": True, "k": []}
    try:
        y = {"at": at, **_tsukuru(o)}
        if y["k"] or y["machi"]:
            with JOU:
                KU.kaku({**{i: z for i, z in _yomu(HENJI_P).items() if time.time() - z["at"] < NOKOSU}, s: y}, HENJI_P)
        return {"ok": True, **y}
    finally:
        TSUKURI.pop((s, at)).set()


def ari() -> dict[str, Any]:
    return {"hn": {s: x for s, x in _yomu(HENJI_P).items() if time.time() - x["at"] < NOKOSU}, "pin": list(_yomu(PIN_P))}


def pin(s: str, on: bool) -> dict[str, Any]:
    with JOU:
        d = _yomu(PIN_P)
        d.pop(s, None)
        KU.kaku({**d, **({s: round(time.time())} if on else {})}, PIN_P)
    return {"ok": True}


def era(o: dict[str, Any]) -> dict[str, Any]:
    with JOU, ERABI_P.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": round(time.time()), **{k: o.get(k) for k in ("s", "at", "h", "w", "d")}}, ensure_ascii=False) + "\n")
    return {"ok": True}


def ukeru(p: str, o: dict[str, Any], okuranai: bool) -> dict[str, Any] | None:
    """この部品への頼みでなければ None"""
    if p not in ("/api/henji", "/api/henji_era", "/api/pin"):
        return None
    if okuranai:
        return {"ok": False, "w": "検査用なので、AI には聞かず、何も残していない"}
    if p == "/api/henji":
        return tsukuru(o)
    return pin(str(o["s"])[:64], bool(o.get("on"))) if p == "/api/pin" else era(o)
