"""ゴールの木 (data/ki/*.json・担当がまとめた物) を読み、画面の形に直す。

版 1 つの絵は、実物のファイルの番号 ['f',番号,名前]・取ってある画像 ['g',鍵]・そのときの報告の文 ['b',文]・済みの印 ['ok'] のどれか。
版には、その版が出た会話の番号も付ける (返事を、その会話に届けるため)。
"""
from __future__ import annotations

import base64
import json
import re
import threading
from pathlib import Path
from typing import Any

import kotoba as KO

HERE = Path(__file__).resolve().parent
KI = HERE / "data" / "ki"
SOZAI = HERE.parent.parent / "素材"
KUMI: dict[str, str] = {}                            # 木のファイル → 左の一覧の見出し
FAIRU_KAWARI: dict[str, str] = {}                    # 木の中だけで通じる絵の名前 → ファイル
GAZOU: dict[str, bytes] = {}


def gazou() -> dict[str, bytes]:
    p = HERE.parent / "v2" / "sozai" / "gazou.json"      # 木を手で書いたときの絵。無い PC では、絵を出さない
    if not GAZOU and p.is_file():
        for k, v in json.loads(p.read_text(encoding="utf-8")).items():
            GAZOU[k] = base64.b64decode(v.split(",", 1)[1])
    return GAZOU


def fun(s: str) -> float:
    """「12/25 9:41」→ 12/8 0:00 からの分"""
    m = re.match(r"(\d+)/(\d+)(?:\s+(\d+):(\d+))?", s or "")
    if not m:
        return 0
    d = int(m[2]) + (31 if int(m[1]) < 6 else 0)
    return (d - 8) * 1440 + int(m[3] or 0) * 60 + int(m[4] or 0)


class Ki:
    def __init__(self, genba: Any) -> None:
        self.gb, self.kagi = genba, threading.Lock()
        self.moto: tuple[Any, ...] = ()
        self.d: dict[str, Any] = {"goals": [], "items": {}, "t": 0.0}

    def chikai(self, t: float, c: str, g: str, kimari: bool = False) -> tuple[str, str]:
        """その時刻の報告の (会話, 頭の文)。会話が分かればその会話から、無ければ同じゴールの会話から、いちばん近い物。
        kimari = 木に会話が書いてある。4 分以内に無ければ、その会話の 40 分以内からも探す"""
        z = self.gb.z
        sono = [z[c]] if c in z else []
        for kai, haba in ((sono, 4), ([] if kimari else [x for x in z.values() if x["g"] == g], 4), (sono, 40)):
            r = [(abs(a[0] - t), x["id"], a[1]) for x in kai for a in x["rep"] if abs(a[0] - t) <= haba and len(a[1]) > 40]
            if r:
                _, i, b = min(r)
                return i, re.sub(r"⟦[0-9a-f]{10}\|([^⟧]*)⟧", r"\1", b)[:420]
        return c if c in z else "", ""

    def kao(self, m: Any, bun: str, na: str) -> list[Any]:
        """版の絵"""
        if isinstance(m, list):
            if m[0] == "g" and m[1] in gazou():
                return m
            if m[0] == "ok":
                return ["ok"]
            if m[0] == "kari":
                return ["b", "\n".join(m[1])]
            if m[0] == "img" and len(m) > 2:
                l = sorted(SOZAI.glob(f"{m[1]}_*.jpg"))
                m = str(l[min(m[2], len(l) - 1)]) if l else ""
            else:
                m = str(SOZAI / FAIRU_KAWARI[m[0]]) if m[0] in FAIRU_KAWARI else ""
        i = KO.fid(m) if m else ""
        return ["f", i, KO.na(m)] if i else ["b", bun or na]

    def yomu(self) -> dict[str, Any]:
        l = sorted(KI.glob("*.json"))
        moto = tuple((p.name, p.stat().st_mtime) for p in l)
        with self.kagi:
            if moto == self.moto:
                return self.d
            goals, items, toki = [], {}, 0.0
            for p in l:
                o = json.loads(p.read_text(encoding="utf-8"))
                toki = max(toki, o.get("toki") or p.stat().st_mtime)       # この時刻までの会話を読んで作った。あとの言葉は、画面が足す
                for g in o["goals"]:
                    if not any(x["id"] == g["id"] for x in goals):
                        goals.append({"id": g["id"], "name": g["name"], "mi": g.get("mi") or "", "due": g.get("due") or "", "ki": g.get("ki") or [], "kumi": KUMI.get(p.stem, "")})
                for k, x in o["items"].items():
                    if k in items:
                        continue
                    ks, c = [], ""
                    for e in x.get("kusari") or []:
                        t = fun(e[1])
                        if e[0] == "y":
                            c = e[3] or c
                            ks.append(["y", t, KO.fuseru(e[2]), e[3], e[4], e[6] if len(e) > 6 and not e[2] else 0, e[5]])
                        else:
                            s, b = self.chikai(t, e[4] if len(e) > 4 else c, x["g"], len(e) > 4)
                            ks.append(["v", t, e[2], self.kao(e[3] if len(e) > 3 else "", b, x["name"]), s])
                    items[k] = {"g": x["g"], "name": x["name"], "kind": x.get("kind") or "", "st": x["st"], "who": x.get("who") or "", "when": x.get("when") or "", "matsu": x.get("matsu") or "", "steps": x.get("steps") or [], "kusari": ks}
            self.moto, self.d = moto, {"goals": goals, "items": items, "t": toki}
            return self.d
