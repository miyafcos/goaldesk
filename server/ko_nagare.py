"""Workflow 1 本を、「対象 × 段」の表か、段ごとの一覧に直す。どの記録も読むだけ。

<会話>/subagents/workflows/<番号>/journal.jsonl   始まった子 (名札・段) と、返した物
<会話>/workflows/scripts/*<番号>.js                題と、段の並び
"""
from __future__ import annotations

import collections
import json
import re
import time
from pathlib import Path
from typing import Any

import agento as AG
from kinou import ai_shurui as AS
import ko_hitokoto as HI
import kotoba as KO
import moderu as MO
import yomu as Y

MOJI = r"""(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|`((?:[^`\\]|\\.)*)`)"""
OMO = ("summary", "matome", "conclusion", "kekka", "result", "verdict", "answer", "behavior", "reason", "message", "purpose", "notes")      # 返した物の中で、結論が入る項目
KOMAKAI = {"tests", "file", "files", "path", "commit", "last_log", "id", "pair", "from", "to", "group", "size"}                              # 結論の代わりに出さない項目
NAOSU = {"fix", "problem", "weight", "severity", "level", "harm", "mondai", "omosa", "sashikae", "kind"}                                     # findings が「直す所」の並びなら、どれかの項目がある。調べた答えや決めた事の並びには無い
KAKKO = re.compile(r"\s*[（(][^（）()]*[)）]")
WA = re.compile(r"[ぁ-んァ-ヶ一-龠]")
YOI, WARUI = {"pass", "ok", "passed", "合格"}, {"fix", "fail", "failed", "ng", "不合格"}
_Y: dict[str, tuple[int, dict[str, Any]]] = {}
_F: dict[str, tuple[int, list[str]]] = {}
_T: dict[str, tuple[int, float, float, str]] = {}
_G: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}                    # 終わった Workflow の (yomu の答え, 画面に渡す形)


def fuda(d: Path) -> list[str]:
    """会話 d が動かした Workflow の番号"""
    w = d / "subagents" / "workflows"
    try:
        t = w.stat().st_mtime_ns
        if (x := _F.get(str(w))) and x[0] == t:
            return x[1]
        l = [p.name for p in w.iterdir() if p.name.startswith("wf_")]      # journal.jsonl は少し遅れてできる。その前に見て外すと、フォルダの時刻が変わらないので、外れたままになる
    except OSError:
        return []
    _F[str(w)] = (t, l)
    return l


def _moji(m: re.Match[str] | None) -> str:
    return re.sub(r"\\(.)", r"\1", next((x for x in m.groups() if x), "")) if m else ""


def dai(d: Path, f: str) -> tuple[str, str, list[str]]:
    """(題, 短い名前, 段の並び)。題は説明の文から、かっこの中を抜いた物"""
    p = next((d / "workflows" / "scripts").glob(f"*{f}.js"), None)
    try:
        w = p.read_text(encoding="utf-8")[:8000] if p else str(json.loads((d / "workflows" / f"{f}.json").read_text(encoding="utf-8")).get("script") or "")[:8000]
    except (OSError, ValueError):
        w = ""
    i = w.find("meta")
    w = w[max(0, i):]
    na, setsu = _moji(re.search(r"\bname:\s*" + MOJI, w)), _moji(re.search(r"\bdescription:\s*" + MOJI, w))
    dan = re.search(r"\bphases:\s*\[([\s\S]*?)\]", w)
    l = [_moji(m) for m in re.finditer(r"\btitle:\s*" + MOJI, dan[1])] if dan else []
    t = KAKKO.sub("", setsu).strip()
    return KO.fuseru(t) or na or "Workflow", na, l


def kagi(la: str) -> list[tuple[str, str]]:
    """名札を (段の言葉, 対象) に分ける 3 通り。「直す:send」「点検 読む人」「リ2+3 作る」"""
    r = []
    for rx, a, b in ((r"\s*([^:：]{1,16})[:：]\s*(.+)$", 1, 2), (r"\s*(\S+)[\s　]+(.+)$", 1, 2), (r"\s*(.+?)[\s　]+(\S+)$", 2, 1)):
        m = re.match(rx, la)
        r.append((m[a].strip(), m[b].strip()) if m else ("", la.strip()))
    return r


def hyou(l: list[dict[str, Any]], dan: list[str], owa: bool) -> list[str] | None:
    """表にできるなら、列の並びを返し、子に対象 (ta) と列 (d) を付ける。
    できるのは、2 つ以上の対象が 2〜6 の段を通り、半分以上の対象が複数の段に出てきて、同じ欄に 2 体が重ならないとき"""
    yoi: tuple[float, list[str], list[tuple[str, str]]] | None = None
    for n in range(3):
        k = [kagi(x["la"])[n] for x in l]
        for ph in (1, 0):
            c = [(t, x["ph"] if ph else a) for (a, t), x in zip(k, l)]
            ta, re_ = {t for t, _ in c}, list(dict.fromkeys(b for _, b in c))
            if ph and dan:
                re_ = [y for y in dan if not owa or y in re_] + [y for y in re_ if y not in dan]
            if len(ta) < 2 or not 2 <= len(re_) <= 6 or len(set(c)) < len(c) or not all(re_):
                continue
            g = collections.Counter(t for t, _ in c)
            kasa = sum(v > 1 for v in g.values()) / len(g)
            hajime = ph and not owa and len({b for _, b in c}) == 1 and len({a for a, _ in k}) == 1 and bool(k[0][0])      # 1 段目だけが動いている間も、表で始める
            if (kasa >= .5 or hajime) and (not yoi or kasa > yoi[0]):
                yoi = (kasa, re_, c)
    if not yoi:
        return None
    for x, (t, b) in zip(l, yoi[2]):
        x["ta"], x["d"] = t, b
    return yoi[1]


def kekka(v: Any) -> tuple[str, int, int]:
    """返した物を (1 行, 判定 1 合格・-1 直す所あり・0 判定なし, 指摘の数) にする。指摘の重さは付け方がまちまちなので、数だけを出す"""
    if not isinstance(v, dict):
        return f"{len(v)} 件を返した" if isinstance(v, list) and v else hitotsu(v if isinstance(v, str) else ""), 0, 0
    ver = str(v.get("verdict") or "").strip()
    h = next((v[k] for k in ("passed", "pass", "ok") if isinstance(v.get(k), bool)), True if ver.lower() in YOI else False if ver.lower() in WARUI else None)
    f = next((len(v[k]) for k in ("findings", "issues", "problems") if isinstance(v.get(k), list) and (k != "findings" or h is not None or all(isinstance(y, dict) and NAOSU & set(y) for y in v[k]))), None)
    if h is not None:
        return ("合格" + (f"・指摘 {f} 件" if f else "")) if h else f"指摘 {f} 件" if f else "不合格", 1 if h else -1, f or 0
    if f is not None:
        w = f"指摘 {f} 件" + (f"・{ver}" if WA.search(ver) and len(ver) < 24 else "")
        return w, -1 if f else 1, f
    w = next((x for k in OMO if isinstance(x := v.get(k), str) and WA.search(x)), "") or next((x for k, x in v.items() if k not in KOMAKAI and isinstance(x, str) and WA.search(x)), "")
    n = max((len(x) for x in v.values() if isinstance(x, list)), default=0)
    return hitotsu(w) if w else f"{n} 件を返した" if n else "終わった", 0, 0


def hitotsu(w: str) -> str:
    return HI.atama(w) or "終わった"


def zenbun(v: Any) -> str:
    """返した物を、読める文に直す。項目の名前は英字のことが多いので出さず、中の文だけを並べる"""
    if isinstance(v, str):
        return v
    if not isinstance(v, dict):
        return ""
    r = [kekka(v)[0]]
    for x in v.values():
        if isinstance(x, str) and len(x.strip()) > 1 and x.strip().lower() not in YOI | WARUI:
            r.append(x.strip())
        elif isinstance(x, list):
            l = [y if isinstance(y, str) else "　".join(str(z) for z in y.values() if isinstance(z, (str, int, float)) and not isinstance(z, bool) and str(z).strip()) if isinstance(y, dict) else "" for y in x]
            r += ["- " + re.sub(r"\s*\n\s*", " ", y) for y in l if y.strip()]
    return "\n\n".join(r[:1]) + "\n\n" + "\n".join(y if y.startswith("- ") else f"\n{y}\n" for y in r[1:])


def toki(p: Path) -> tuple[float, float]:
    """子の記録の、はじめと終わりの時刻"""
    try:
        n = p.stat().st_size
        if (x := _T.get(str(p))) and x[0] == n:
            return x[1], x[2]
        with open(p, "rb") as f:
            head = f.read(60_000)
            a = Y.TS.search(head)
            f.seek(max(0, n - 60_000))
            tail = f.read()
            z = Y.TS.findall(tail)
    except OSError:
        return 0.0, 0.0
    r = Y.epoch(a[1].decode() + "Z") if a else AG.umare(p), max((Y.epoch(y.decode() + "Z") for y in z[-6:]), default=p.stat().st_mtime)
    mo = ""
    if AS.kiroku_ai(p) == AS.CC:
        # 時刻のために読んだ分を使う。子ごとに違うモデルを先頭の子で代用しない。
        for ln in reversed((head + b"\n" + tail).splitlines()):
            if b'"model"' not in ln:
                continue
            try:
                m = (json.loads(ln).get("message") or {}).get("model")
            except (ValueError, AttributeError):
                continue
            if isinstance(m, str) and m and m != "<synthetic>":
                mo = m
                break
    _T[str(p)] = (n, *r, mo)
    return r


def _hirou(d: Path, f: str) -> tuple[list[dict[str, Any]], dict[str, Any], set[str]]:
    """journal の (始まった子, 返した物, 失敗して終わった子)"""
    shi: set[str] = set()
    l: dict[str, dict[str, Any]] = {}
    re_: dict[str, Any] = {}
    for ln in (d / "subagents" / "workflows" / f / "journal.jsonl").read_bytes().split(b"\n"):
        try:
            o = json.loads(ln) if ln.strip() else {}
        except ValueError:                       # 書きかけの行
            continue
        i = str(o.get("agentId") or "")
        if o.get("type") == "started" and i:
            shi.discard(i)                       # 失敗したあとで、始め直した
            l[i] = {"i": i, "la": KO.fuseru(str(o.get("label") or "")), "ph": KO.fuseru(str(o.get("phase") or ""))}
        elif o.get("type") == "result" and i:
            re_[i] = o.get("result")
        elif o.get("type") == "failed" and i:
            shi.add(i)
    return list(l.values()), re_, shi


def yomu(d: Path, f: str) -> dict[str, Any] | None:
    """{i, n 題, na 短い名前, dan 段, l 子}。journal が増えたときだけ読み直す"""
    j = d / "subagents" / "workflows" / f / "journal.jsonl"
    try:
        n = j.stat().st_size
    except OSError:
        return None
    k = str(j)
    if k in _Y and _Y[k][0] == n:
        return _Y[k][1]
    try:
        l, r, shi = _hirou(d, f)
    except OSError:                              # いまだけ読めない。前に読んだ物があれば、それを出す
        return _Y[k][1] if k in _Y else None
    t, na, dan = dai(d, f)
    for x in l:
        w, g, m = kekka(r[x["i"]]) if x["i"] in r else ("途中で止まった" if x["i"] in shi else "", 0, 0)
        x.update(k=w, g=g, m=m)
    o = {"i": f, "n": t, "na": na, "dan": [KO.fuseru(x) for x in dan], "l": l}
    _Y[k] = (n, o)
    return o


def ichiran(d: Path, made: float = float("inf")) -> tuple[list[dict[str, Any]], int]:
    """(Workflow の一覧, 時刻 made までに読めなかった数)"""
    r, mada = [], 0
    for f in fuda(d):
        if time.time() >= made and str(d / "subagents" / "workflows" / f / "journal.jsonl") not in _Y:
            mada += 1
        elif (x := yomu(d, f)) and x["l"]:
            r.append(x)
    return r, mada


def gamen(d: Path, o: dict[str, Any], ugo: bool, made: float = float("inf")) -> dict[str, Any]:
    """画面に渡す形。ugo = Workflow がまだ動いている。c があれば表の列、無ければ段ごとの一覧。
    子が 1,000 体を超えることがあるので、時刻 made を過ぎたら、ファイルの時刻で仮に埋めて、その数を mada に入れる"""
    j, l, now, mada = d / "subagents" / "workflows" / o["i"], [], time.time(), 0
    if not ugo and (x := _G.get(str(j))) and x[0] is o:      # 終わっていて、journal も増えていない
        return x[1]
    cc = AS.kiroku_ai(j) == AS.CC
    for x in o["l"]:
        p = j / f"agent-{x['i']}.jsonl"
        if str(p) in _T or time.time() < made:
            a, z = toki(p)
        else:
            mada += 1
            try:
                a, z = AG.umare(p), p.stat().st_mtime
            except OSError:
                a, z = 0.0, 0.0
        u = int(ugo and not x["k"])
        l.append({**x, "a": round(a), "z": 0 if u else round(z), "u": u, "k": x["k"] or ("" if u else "途中で止まった")})
        if cc and str(p) in _T:
            l[-1]["mo"] = _T[str(p)][3] or str(AG.memo(p).get("pickedEffortModel") or "")
    c = hyou(l, o["dan"], not ugo)
    m = "" if cc else MO.na(str(AG.memo(j / f"agent-{l[0]['i']}.jsonl").get("pickedEffortModel") or ""))
    dan = [y for y in o["dan"] if any(x["ph"] == y for x in l)] + [y for y in dict.fromkeys(x["ph"] for x in l) if y not in o["dan"]]
    r = {**({"ai": AS.CC} if cc else {}), **({"mada": mada} if mada else {}), "i": o["i"], "n": o["n"], "na": o["na"], "mo": m, "c": c, "dan": dan, "u": int(ugo), "a": min((x["a"] for x in l if x["a"]), default=round(now)), "z": 0 if ugo else max(x["z"] for x in l),
            "l": [{k: x[k] for k in ("i", "a", "z", "u", "k", "g", "m", "mo", *(("ta", "d") if c else ("la", "ph"))) if x.get(k) or k in ("i", "a")} for x in l]}
    if ugo or mada:
        _G.pop(str(j), None)
    else:
        _G[str(j)] = (o, r)
    return r


def kaeshita(d: Path, f: str, i: str) -> str:
    """子 1 つが返した物の全文"""
    try:
        r = _hirou(d, f)[1]
    except OSError:
        return ""
    return zenbun(r[i]) if i in r else ""

