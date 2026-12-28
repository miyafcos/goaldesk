"""ゴール未定のセッションに、AI の提案を 1〜3 個付ける (結び付ける・新しいゴールを作る・単発のまま)。

  teian.py            最初の報告が届いていて、まだ提案の無い会話を、8 件ずつまとめて聞く
  mawaru()            本番のサーバーの中で、画面を開いている間だけ 60 秒ごとに見る。1 会話につき 1 回だけ聞く

提案は data/teian.json に入れるだけで、ゴールの決定はしない。決めるのは画面のボタンを押した本人。
"""
from __future__ import annotations
import json
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

if __name__ == "__main__":  # 単独起動でも、指示文とタスクが使う kotoba を読めるようにする
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ai_yobu as AY
import yaku_bun as YB
import seiri as SR
import task as TK

MOTO, KUMI = "http://127.0.0.1:8997/moto", 8      # MOTO は kinou_tsunagu.py が入れ直す
TAMESHI = re.compile(r"ツールは(?:使わない|一切)|ask_?user_?question|とだけ(?:返|答)|だけ(?:を)?(?:返|答え)|返事は「[^」]*」だけ|^(?:はい|テスト|PING)$", re.I)  # goru.js の tameshi と同じ
YAKU = """あなたは、AI に任せた仕事を整理する係。会話 1 つごとに、どのゴールに入れるかを、よいと思う順に 1〜3 個提案する。
はっきり 1 つに決まるなら 1 個でよい。迷うとき・2 つのゴールにまたがるときだけ、2 個か 3 個にする。同じ意味の物を並べない。
選べるのは次の 3 つ。
- musubu: いまあるゴールのどれかに入れる。会話の中身が、そのゴールの仕事そのものであるときだけ。名前の言葉が似ているだけでは選ばない
- atarashii: 新しいゴールを作る。いまあるゴールに合う物が無く、これからも続く仕事 (作る物がある・何回もやりとりしている) のとき。名前は、下の「ゴールの付け方の決まり」に合わせる
- tanpatsu: 単発。調べ物・確認・設定など、1 回で終わる仕事
理由は 30 字以内の日本語で、会話の中身に触れて書く。
答えは JSON の配列だけ。1 件は {"id":"会話の番号","l":[{"k":"musubu か atarashii か tanpatsu","g":"musubu のときのゴールの番号","n":"atarashii のときの名前","r":"理由"}]}"""


def yomu() -> dict[str, Any]:
    with urllib.request.urlopen(f"{MOTO}/api/hajime", timeout=60) as r:
        o = json.load(r)
    SR.kasaneru(o, True)
    return o


def kouho(o: dict[str, Any], rep: dict[str, Any]) -> list[dict[str, Any]]:
    """提案が要る会話。開いている物と、この 3 日に動いた物のうち、報告が 1 つ以上ある物"""
    g, ari, now = {x["id"] for x in o["ki"]["goals"]}, o["teian"], (o["now"] - o["base"]) / 60
    r = []
    for s in o["kaiwa"]:
        say = [x for x in s["say"] if x[1]]
        if s["g"] in g or "l" in (ari.get(s["id"]) or {}) or s["id"] in o["kettei"] or s["b"] < now - 4320 or not say or not rep.get(s["id"]):
            continue
        if s["t"].startswith("試し") or TAMESHI.search(say[0][1][:160]):
            continue
        r.append(zairyou(s, rep))
    return r


def zairyou(s, rep):
    say = [x for x in s["say"] if x[1]]
    return {"id": s["id"], "dai": s["t"], "kotoba": [x[1][:220] for x in (say[:2] + say[2:][-2:])], "houkoku": re.sub(r"⟦[0-9a-f]{10}\|([^⟧]*)⟧", r"\1", rep[s["id"]][-1][1])[:500]}


def goals_bun(o):
    g = {x["id"]: x["name"] for x in o["ki"]["goals"]}
    rei = {i: [s["t"][:22] for s in o["kaiwa"] if s["g"] == i][-4:] for i in g}
    goals = "\n".join(f"{i}: {n}" + (f" (入っている会話: {'、'.join(rei[i])})" if rei[i] else "") for i, n in g.items())
    return g, goals


def kiku(l: list[dict[str, Any]], goals: str, era=None) -> dict[str, Any]:
    t = f"\n\n{TK.tsukekata()}\n\nいまあるゴール:\n{goals}\n\n会話:\n{json.dumps(l, ensure_ascii=False, indent=1)}\n\n会話 {len(l)} 件ぶんの JSON の配列だけを答える。前置きも表も書かない。"
    x = AY.kiku(1, era or AY.era("goruan"), lambda e: YB.bun("teian.YAKU", e) + t,
                240, lambda a: isinstance(a, list), "You answer with a JSON array only.") or []
    return {y["id"]: y for y in x if isinstance(y, dict) and isinstance(y.get("id"), str) and y.get("id") in {z["id"] for z in l}}


def ichido() -> int:
    o = yomu()
    with urllib.request.urlopen(f"{MOTO}/api/rep", timeout=120) as r:
        l = kouho(o, json.load(r))
    if not l:
        return 0
    g, goals = goals_bun(o)
    with ThreadPoolExecutor(4) as ex:
        k = [y for x in ex.map(lambda i: kiku(l[i:i + KUMI], goals), range(0, len(l), KUMI)) for y in x.items()]
    a = SR.yomu_kakunin(SR.TEIAN_P)
    for i, y in k:
        l, mita = [], set()
        for x in y.get("l") if isinstance(y.get("l"), list) else []:
            if not isinstance(x, dict) or x.get("k") == "musubu" and x.get("g") not in g or x.get("k") == "atarashii" and not x.get("n") or x.get("k") not in ("musubu", "atarashii", "tanpatsu"):
                continue
            if (j := (x["k"], x.get("g") if x["k"] == "musubu" else " ".join(str(x.get("n") or "").split()) if x["k"] == "atarashii" else "")) in mita:
                continue
            mita.add(j)
            l.append({"k": x["k"], "g": x.get("g") or "" if x["k"] == "musubu" else "", "n": str(x.get("n") or "")[:40], "r": str(x.get("r") or "")[:60]})
        if l:
            a[i] = {"l": l[:3], "t": round(time.time())}
    SR.nokosu(SR.TEIAN_P, a)
    print(time.strftime("%H:%M:%S"), "聞いた", len(l), "答え", len(k), flush=True)
    return len(l)


def mawaru(miteru: Callable[[], bool]) -> None:
    while True:
        try:
            if miteru() and not AY.yasumi("goruan"):
                ichido()
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
            print(time.strftime("%H:%M:%S"), type(e).__name__, str(e)[:120], flush=True)
        time.sleep(60)


if __name__ == "__main__":
    ichido()
