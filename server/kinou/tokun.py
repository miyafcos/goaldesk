"""この 7 日のトークン数と、使った skill を、会話の記録からゴールごとに数える。gowiki.py が、裏の別のプロセスで 15 分おきに動かす。

  tokun.py <サーバーのポート> [読む秒数]     会話とゴールの対応はサーバーに聞く。結果は data/task/kazu.json

記録は読むだけ。読んだ位置を data/tokun/ichi.json に控え、次は続きから読む。初回は 33GB あるので、何回かに分けて読む。
数え方: Claude は返事 1 つ (message.id) ごとの usage。サブエージェントの分も親の会話に足す。claude-codex も同じ書き方。Codex は token_count の増えた分。
  s = 新しく読んだ分と書いた分 (入力 + キャッシュへの書き込み + 出力)、c = キャッシュから読み直した分 (画面には出さない)"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import ai_shurui as AS

NE, HOME = Path(__file__).resolve().parents[1] / "data", Path.home()
ICHI, KAZU = NE / "tokun" / "ichi.json", NE / "task" / "kazu.json"
KARA = time.time() - 7 * 86400
YURUSU = 0.03                                      # 読み残しがこの割合までなら、数え終わったとみなす。それより多いゴールには、数を出さない
HI = re.compile(rb'"timestamp":"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)')
# 1 行を JSON として全部読むと、報告やコードの長い行で CPU を使い、PC が混んでいる間に進まない。要る所だけを拾う。文の中の " は \" になっているので、取り違えない
NO, SKILL = re.compile(rb'"id":"([^"]+)"'), re.compile(rb'"type":"tool_use"(?:,"id":"[^"]*")?,"name":"Skill","input":\{"skill":"([^"]+)"')
KAZU_RAN = [re.compile(rb'"%s":(\d+)' % k) for k in (b"input_tokens", b"cache_creation_input_tokens", b"output_tokens", b"cache_read_input_tokens")]


def hi(b: bytes) -> str:
    m = HI.search(b[-400:]) or HI.search(b)
    return (dt.datetime.fromisoformat(m[1].decode()) + dt.timedelta(hours=9)).strftime("%m-%d") if m else ""


def kara_off(f: Path, size: int) -> int:
    """KARA より後の行が始まる位置。記録は時刻の順に足されるので、二分して探す"""
    a, z, k = 0, size, dt.datetime.fromtimestamp(KARA - 9 * 3600).isoformat()[:19].encode()
    if size < 20_000_000:
        return 0
    with open(f, "rb") as r:
        while z - a > 4_000_000:
            m = (a + z) // 2
            r.seek(m)
            r.readline()
            t = b""
            for _ in range(40):
                b = r.readline()
                if not b or (g := HI.search(b[-400:]) or HI.search(b[:4000])):
                    t = g[1] if b else b"9"
                    break
            if t and t < k:
                a = m
            else:
                z = m
        r.seek(a)
        if a:
            r.readline()
        return r.tell()


def tasu(d: dict[str, Any], day: str, s: int, c: int) -> None:
    x = d["hi"].setdefault(day, [0, 0])
    x[0] += s
    x[1] += c


def claude(f: Path, d: dict[str, Any], owari: float) -> None:
    ids: dict[str, list[Any]] = {}
    if e := d.pop("saigo", None):                  # 前の回の最後の返事。続きの行がまだ来るかもしれないので、いったん引いて数え直す
        ids[e[0]] = e[1:]
        tasu(d, e[1], -e[2], -e[3])
    saigo = e[0] if e else ""
    with open(f, "rb") as r:
        r.seek(d["off"])
        for b in iter(r.readline, b""):
            if not b.endswith(b"\n"):
                break
            d["off"] += len(b)
            if (u := b.rfind(b'"usage":{')) > 0 and b'"assistant"' in b[:3000] and (m := b.find(b'"message":{')) >= 0:
                n = [int(g[1]) if (g := k.search(b, u)) else 0 for k in KAZU_RAN]
                saigo = g[1].decode() if (g := NO.search(b, m)) else ""
                ids[saigo] = [hi(b), sum(n[:3]), n[3]]
                if b'"name":"Skill"' in b:
                    for x in SKILL.findall(b):
                        d["sk"][x.decode()] = d["sk"].get(x.decode(), 0) + 1
            if time.time() > owari:
                break
    for x in ids.values():
        tasu(d, *x)
    if saigo:
        d["saigo"] = [saigo, *ids[saigo]]


def codex(f: Path, d: dict[str, Any], owari: float) -> None:
    with open(f, "rb") as r:
        r.seek(d["off"])
        for b in iter(r.readline, b""):
            if not b.endswith(b"\n"):
                break
            d["off"] += len(b)
            if b'"token_count"' in b:
                try:
                    u = json.loads(b)["payload"]["info"]["total_token_usage"]
                except (ValueError, KeyError, TypeError):
                    continue
                c = int(u.get("cached_input_tokens") or 0)
                s, m = int(u.get("total_tokens") or 0) - c, d.get("mae") or [0, 0]
                if s < m[0]:
                    m = [0, 0]
                tasu(d, hi(b), s - m[0], max(0, c - m[1]))
                d["mae"] = [s, c]
            if time.time() > owari:
                break


def taiou(port: int) -> dict[str, str]:
    """会話 → ゴール"""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hajime", timeout=120) as r:
        h = json.load(r)
    kt = h.get("kettei") or {}
    return {k["id"]: g for k in h["kaiwa"] if (g := (kt.get(k["id"]) or {}).get("g") or k["g"])}


def kiroku(kg: dict[str, str]) -> list[tuple[str, str, Path, int]]:
    """この 7 日に動いた記録 (AI, 会話, 場所, 大きさ)"""
    l: list[tuple[str, str, Path]] = []
    for a, ne in AS.NE.items():
        for d in (ne / "projects").glob("*"):    # その CLI を入れていない PC では、このフォルダが無い
            for p in d.glob("*.jsonl"):
                if p.stem[:8] in kg:
                    l += [(a, p.stem[:8], q) for q in [p, *(d / p.stem / "subagents").rglob("*.jsonl")]]
    for p in (HOME / ".codex" / "sessions").glob("*/*/*/*.jsonl"):
        if i := next((i for i in (p.stem[-36:][:8], p.stem[-8:]) if i in kg), ""):
            l.append(("Codex", i, p))
    r = []
    for a, i, p in l:
        try:
            s = p.stat()
        except OSError:                            # 並べている間に片付けられた
            continue
        if s.st_mtime >= KARA:
            r.append((a, i, p, s.st_size))
    return r


def matome(z: dict[str, Any], kg: dict[str, str], ookisa: dict[str, int]) -> dict[str, Any]:
    hibi = {(dt.date.today() - dt.timedelta(days=n)).strftime("%m-%d") for n in range(7)}      # 今日を入れて 7 日
    tok: dict[str, Counter[str]] = defaultdict(Counter)
    sk: dict[str, Counter[str]] = defaultdict(Counter)
    nokori: Counter[str] = Counter()
    oki: Counter[str] = Counter()
    for p, n in ookisa.items():
        d = z[p]
        g = kg[d["i"]]
        oki[g] += n
        nokori[g] += max(0, n - max(0, d["off"]))
        tok[g][d["a"]] += sum(x[0] for h, x in d["hi"].items() if h in hibi)
        sk[g].update({k.split(":")[-1]: n for k, n in d["sk"].items()})
    return {g: {"tok": {a: n for a, n in tok[g].items() if n > 0}, "skill": sk[g].most_common(8)} for g in tok if nokori[g] <= oki[g] * YURUSU}


def kaku(p: Path, o: dict[str, Any]) -> None:
    w = json.dumps(o, ensure_ascii=False, sort_keys=True)
    if p.exists() and p.read_text(encoding="utf-8") == w:
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(f".{os.getpid()}.tmp")
    t.write_text(w, encoding="utf-8")
    for n in range(20):
        try:
            t.replace(p)
            return
        except PermissionError:                    # サーバーが読んでいる一瞬は、置き換えられない
            if n == 19:
                raise
            time.sleep(.05)


def main() -> None:
    # 優先度は下げない。セッションが 50 本を超えて CPU が埋まっていると、「通常以下」でも順番が回らず、並べるだけで 1 分かかる (12/29)。代わりに、読む時間を短く切る
    kg = taiou(int(sys.argv[1]))
    z: dict[str, Any] = json.loads(ICHI.read_text(encoding="utf-8")) if ICHI.exists() else {}
    l = kiroku(kg)
    yonda, nokori, owari = 0, 0, time.time() + float(sys.argv[2] if sys.argv[2:] else 40)
    for a, i, p, size in sorted(l, key=lambda x: x[3]):
        d = z.setdefault(str(p), {"a": a, "i": i, "off": -1, "hi": {}, "sk": {}})
        if d["off"] < size and time.time() < owari:
            try:
                if d["off"] < 0:
                    d["off"] = 0 if a == "Codex" else kara_off(p, size)
                m = d["off"]
                (claude if AS.claude_gata(a) else codex)(p, d, owari)
                yonda += d["off"] - m
            except OSError as e:
                print("読めない記録", p.name, repr(e)[:120], file=sys.stderr)
        nokori += max(0, size - max(0, d["off"]))
    ookisa = {str(p): n for _, _, p, n in l}
    kaku(ICHI, {p: d for p, d in z.items() if p in ookisa})      # 7 日動いていない記録は、控えから外す
    kaku(KAZU, matome(z, kg, ookisa))
    print(f"{len(l)} 本・読んだ {yonda / 1e9:.2f} GB・残り {nokori / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
