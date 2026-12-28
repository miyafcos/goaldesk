"""いまのログ (12/8 から) より前の会話を取り出す。元の記録は読むだけ。

  kako.py              ~/.claude/history.jsonl と ~/.codex/history.jsonl から、本人が打った会話を data/kako.json に入れる
                       会話の記録がまだこの PC にある物は、AI の返事を data/kako_rep/<番号>.json に入れる

data/kako.json の 1 件 = [番号, 題, 案件, AI, 初め, 終わり, 作業フォルダ, 記録の場所 (無ければ空), [[時刻, 指示], …]]。時刻は 12/8 0:00 からの分 (前なので負の数)
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
import ai_shurui as AS
from typing import Any

V4B = Path(__file__).resolve().parent.parent
DATA = V4B / "data"
KAKO_P, REP_D = DATA / "kako.json", DATA / "kako_rep"
HOME = Path.home()
sys.path.insert(0, str(V4B))
import bunrui as BU  # noqa: E402
import kotoba as KO  # noqa: E402
import kura as KU  # noqa: E402
import yomu_hoka as YH  # noqa: E402


def rireki(p: Path, sid: str, toki: str, bun: str, haba: float) -> dict[str, list[tuple[float, str, str]]]:
    """入力の履歴 → 会話 → [(時刻, 打った文, 作業フォルダ)]"""
    r: dict[str, list[tuple[float, str, str]]] = defaultdict(list)
    if not p.is_file():
        return r
    with open(p, "rb") as f:
        for ln in f:
            try:
                o = json.loads(ln)
            except ValueError:
                continue
            w = o.get(bun) or ""
            if o.get(sid) and KO.dare(w) == "you":
                r[o[sid]].append((float(o[toki]) / haba, w, (o.get("project") or "").replace("\\", "/")))
    return r


JA, MICHI = re.compile(r"[ぁ-んァ-ヶ一-龠]"), re.compile(r'^["\'(&\s]*(?:cd\s|[A-Za-z]:[\\/])')


def ai_ga_utta(o: list[list[Any]]) -> set[str]:
    """ほかの AI が打った会話の番号。日本語が 1 字も無い物 (Codex は初めの指示だけを見る) と、同じ長い書き出しが 3 会話以上ある物 (同じ依頼書を何本もの AI に配った物。貼ったファイルの場所で始まる物は除く)"""
    kaki: dict[str, list[str]] = defaultdict(list)
    for x in o:
        w = re.sub(r"\s+", "", x[8][0][1])
        if len(w) >= 40 and not MICHI.match(x[8][0][1]):
            kaki[w[:40]].append(x[0])
    return {x[0] for x in o if not any(JA.search(y[1]) for y in (x[8][:1] if x[3] == "Codex" else x[8]))} | {i for l in kaki.values() if len(l) > 2 for i in l}


def matomeru(a: tuple[str, str, list[tuple[float, str, str]]]) -> list[Any] | None:
    """会話 1 本。試しの会話と、ほかの AI が打った依頼書だけの会話は None"""
    ai, sid, l = a
    l.sort()
    say = [[round(KU.mi(t), 1), s[0][:600]] for t, w, _ in l if len((s := KO.hanasu(w))[0]) > 1]
    if not say or not YH.hito(say) or BU.tameshi("", [x[1] for x in say[:6]]):
        return None
    ko, cwd = [x[1] for x in say[:6]], l[0][2]
    return [YH.mijika(sid), KO.fuseru(BU.namae("", ko)), BU.anken("", ko, cwd), ai, round(say[0][0]), round(say[-1][0]), cwd, "", say]


def henji(a: tuple[str, str, str]) -> tuple[str, str, list[Any]]:
    """記録がこの PC に残っている会話の、AI の題と返事"""
    i, sid, p = a
    z = KU.atarashii(sid, Path(p))
    k = YH.hiraku(AS.kiroku_ai(Path(p)), z["id"], Path(p))
    k.off = 0
    while k.tsuzuki():
        KU.ireru(z, k)
    KU.ireru(z, k)
    return i, k.dai or "", [[t, w[:6000], *x] for t, w, *x in z["rep"]]


def main() -> int:
    t0 = time.time()
    ima = {x["sid"] for x in json.loads((V4B / "data" / "kura.json").read_text(encoding="utf-8")).values()}
    moto = [(ai, rireki(d / "history.jsonl", "sessionId", "timestamp", "display", 1000)) for ai, d in AS.NE.items()] + [("Codex", rireki(HOME / ".codex" / "history.jsonl", "session_id", "ts", "text", 1))]
    l = [(ai, sid, x) for ai, r in moto for sid, x in r.items() if sid not in ima and min(y[0] for y in x) < KU.BASE]
    aru = YH.Y.sagasu()
    r = [matomeru(x) for x in l]
    kai = {x[0]: x for x in r if x}
    nozoku = ai_ga_utta(list(kai.values()))
    kai = {i: x for i, x in kai.items() if i not in nozoku}
    j = [(x[0], a[1], str(aru[a[1]])) for a, x in zip(l, r) if x and x[0] in kai and AS.claude_gata(a[0]) and a[1] in aru]
    print(f"{len(l)} 会話を読んだ ({time.time() - t0:.0f} 秒)。返事の残る {len(j)} 本を読む", flush=True)
    REP_D.mkdir(parents=True, exist_ok=True)
    for a in j:
        i, dai, rep = henji(a)
        if rep:
            kai[i][7], kai[i][1] = a[2].replace("\\", "/"), KO.fuseru(dai) or kai[i][1]
            (REP_D / f"{i}.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    o = sorted(kai.values(), key=lambda x: x[5])
    if KAKO_P.is_file():
        KAKO_P.replace(DATA / "kako_mae.json")             # 作り直せる物なので、控えは 1 つ前だけ
    KAKO_P.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    c = {ai: sum(x[3] == ai for x in o) for ai, _ in moto}
    print(f"{len(l)} 会話を読み、AI が打った {len(nozoku)} を除いて {len(o)} 会話を入れた ({c})。返事のある物 {sum(bool(x[7]) for x in o)}。{KAKO_P.stat().st_size / 1e6:.1f} MB。{time.time() - t0:.0f} 秒")
    return 0


if __name__ == "__main__":
    sys.exit(main())
