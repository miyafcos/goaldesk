"""ゴールの整理。まとめる・分ける・閉じる・名前を変える・新しく作る・会話を結び付ける。

元のゴールのデータ (本物のサーバーの goru.txt など) は書き換えない。本人が決めた分だけを data/kettei.json に持ち、画面に渡す前に重ねる。
どの操作も、書き換えた欄の前の値を rireki に残すので、1 つずつ戻せる。

  kaiwa   会話 → {k, g, gs, t}     結び付けたゴール。gs = 2 つ以上に結び付けたとき
  goals   番号 → ゴール             この画面で作ったゴール
  na      ゴール → 名前             変えた名前
  matome  ゴール → まとめた先
  tojita  ゴール → 閉じた時刻 (秒)
  mono    成果物 → {g 移した先のゴール, n 移した順}
"""
from __future__ import annotations

import copy
import json
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

NE = Path(__file__).resolve().parent.parent
KETTEI_P, TEIAN_P, SEIRI_P = NE / "data" / "kettei.json", NE / "data" / "teian.json", NE / "data" / "seirian.json"
KAKO_P = NE / "data" / "kako.json"                # 12/8 より前の会話 (kako.py が作る)
RAN = ("kaiwa", "goals", "na", "matome", "tojita", "mono")
KAIWA_NO, MONO_NO = re.compile(r"[0-9a-f]{8}"), re.compile(r"[A-Za-z]\w{0,24}")
ATARASHII = "新しく作ったゴール"
JOU = threading.RLock()
KAKO_M: dict[str, Any] = {"t": 0.0, "l": []}
NOKO = threading.Lock()
TEIAN_M: dict[str, Any] = {"m": 0.0, "l": {}}
KETTEI_M: dict[str, Any] = {"a": {"goals": {}, "kaiwa": {}, "mono": {}, "matome": {}, "tojita": {}, "na": {}, "rireki": []}}      # 最後に読めた決定
MOTO: dict[str, Any] = {"goals": [], "items": {}, "kaiwa": {}}      # 本物のサーバーから最後に読んだ、重ねる前の並び


class Dame(ValueError):
    """受け付けられない頼み。理由をそのまま画面に出す"""


class Furui(Dame):
    """画面の一覧が古い。いまの一覧も返して、画面を直す"""


def yomu(p: Path) -> dict[str, Any]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def yomu_kakunin(p: Path) -> dict[str, Any]:
    """書き戻す前に読む。無ければ空、読めなければ例外 (空とみなして書き戻すと、前の中身が消える)"""
    for n in range(10):
        try:
            a = json.loads(p.read_text(encoding="utf-8"))
            break
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            if n == 9:
                raise
            time.sleep(.05)
    if not isinstance(a, dict):
        raise ValueError(f"{p.name} が壊れている")
    return a


def kako() -> list[list[Any]]:
    """12/8 より前の会話。1 件の並びは kako.py の頭に書いてある。大きいので、ファイルが変わったときだけ読み直す"""
    t = KAKO_P.stat().st_mtime if KAKO_P.is_file() else 0.0
    if KAKO_M["t"] != t:
        KAKO_M.update(t=t, l=yomu(KAKO_P) or [])
    return KAKO_M["l"]


def nokosu(p: Path, o: dict[str, Any]) -> None:
    p.parent.mkdir(exist_ok=True)
    w = json.dumps(o, ensure_ascii=False, indent=1)
    with NOKO:                                                 # 同じ一時ファイルを、2 つの処理が同時に使わない
        t = p.with_suffix(".tmp")
        t.write_text(w, encoding="utf-8")
        for n in range(20):
            try:
                t.replace(p)
                return
            except PermissionError:                            # ほかの処理が読んでいる一瞬は、置き換えられない
                if n == 19:
                    raise
                time.sleep(.05)


def kettei() -> dict[str, Any]:
    """決めた物。無いときだけ空から始める。読めないときは止める (空とみなして上書きすると、決めた物が全部消える)"""
    for n in range(10):
        try:
            a = json.loads(KETTEI_P.read_text(encoding="utf-8"))
            break
        except FileNotFoundError:
            a = {}
            break
        except (OSError, ValueError):
            if n == 9:
                raise Dame("いま、ゴールの決定を読めない。少し待って、もう一度押してほしい") from None
            time.sleep(.05)
    if not isinstance(a, dict):
        raise Dame("ゴールの決定のファイルが壊れている")
    if isinstance(a.get("goals"), list):                       # 前の形 (列) で書いた物
        a["goals"] = {g["id"]: g for g in a["goals"]}
    for x in RAN:
        a.setdefault(x, {})
    a.setdefault("rireki", [])
    return a


# ---------- 重ねる ----------
def saki(a: dict[str, Any], g: str) -> str:
    """まとめた先をたどる。輪になっていたら、そこで止める"""
    mita = {g}
    while (n := a["matome"].get(g)) and n not in mita:
        mita.add(n)
        g = n
    return g


def iku(x: dict[str, Any], g: str, goals: Any) -> str:
    """会話の行き先。x = 決めた物、g = 決める前の所属。単発にした会話は、ゴールから外す (調べ物などの分類は残す)"""
    return ("" if g in goals else g) if x.get("k") == "tanpatsu" else x.get("g") or g


def monog(v: Any) -> str:
    """成果物の移し先。{g, n} は、12/27 の朝だけ使った前の形"""
    return str(v["g"] if isinstance(v, dict) else v)


def nuku(l: list[Any], kimeta: dict[str, str], nuita: dict[str, Any]) -> list[Any]:
    """ゴールの木から、行き先を決めた物を下ごと抜いて nuita に入れる。下の物も決めてあれば、そこで別に抜く"""
    r = []
    for x in l:
        i, kids = (x[0], nuku(x[1], kimeta, nuita)) if isinstance(x, list) else (x, [])
        y = [i, kids] if kids else i
        if i in kimeta:
            nuita.setdefault(i, y)
        else:
            r.append(y)
    return r


def hira(l: list[Any]) -> list[str]:
    return [y for x in l for y in ([x[0], *hira(x[1])] if isinstance(x, list) else [x])]


def kumu(moto: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """重ねたあとの {goals, items, kaiwa, gs}"""
    aru = {g["id"] for g in moto["goals"]}
    goals = copy.deepcopy([g for g in a["goals"].values() if g["id"] not in aru and not g.get("ato")]) + copy.deepcopy(moto["goals"])
    for g in a["goals"].values():                              # 分けて作った物は、元のゴールのすぐ下に置く
        if g.get("ato") and g["id"] not in aru:
            na = [x["id"] for x in goals]                      # 元をまとめた先の下。分けた先へ元をまとめたときは、元のあった所に残す
            q = next((q for q in (saki(a, g["ato"]), g["ato"]) if q != g["id"] and q in na), None)
            goals.insert(na.index(q) + 1 if q else 0, copy.deepcopy(g))
    by, items = {g["id"]: g for g in goals}, dict(moto["items"])
    # 行き先を決めた成果物は、そのゴールに置く。決めていない物は、上の成果物に付いていく。だから、移した順には左右されない
    kimeta, nuita = {k: g for k, v in a["mono"].items() if k in items and (g := monog(v)) in by}, dict[str, Any]()
    for x in goals:
        x["ki"] = nuku(x["ki"], kimeta, nuita)
    for k in [k for k in kimeta if k in nuita]:
        by[kimeta[k]]["ki"].append(nuita[k])
        items.update(dict.fromkeys(hira([nuita[k]]), kimeta[k]))
    items.update(kimeta)
    for g in goals:
        if (t := saki(a, g["id"])) != g["id"] and t in by:
            by[t]["ki"] += [x for x in g["ki"] if (x[0] if isinstance(x, list) else x) not in hira(by[t]["ki"])]
            by[t].setdefault("moto", []).append([g["id"], a["na"].get(g["id"]) or g["name"]])
    goals = [g for g in goals if saki(a, g["id"]) == g["id"] or saki(a, g["id"]) not in by]
    for g in goals:
        if n := a["na"].get(g["id"]):
            g["name"], g["mi"] = n, ""
        if t := a["tojita"].get(g["id"]):
            g["toji"] = t
    kaiwa, gs = {}, {}
    for i, g in {**moto["kaiwa"], **{i: moto["kaiwa"].get(i, "") for i in a["kaiwa"]}}.items():
        x = a["kaiwa"].get(i) or {}
        kaiwa[i] = saki(a, iku(x, g, aru | set(a["goals"])))
        if len(y := list(dict.fromkeys(saki(a, z) for z in x.get("gs") or []))) > 1:
            gs[i] = y
    return {"goals": goals, "items": {k: saki(a, g) for k, g in items.items()}, "kaiwa": kaiwa, "gs": gs}


def kasaneru(o: dict[str, Any], hajime: bool = False) -> None:
    """本物のサーバーの返事に、決めた分を重ねる。hajime = 最初の読み込み (ゴールの一覧がある)"""
    with JOU:
        try:
            a = KETTEI_M["a"] = kettei()
        except Dame:                                           # 読めない一瞬は、前に読めた物を重ねる
            a = KETTEI_M["a"]
        if hajime:
            MOTO.update(goals=copy.deepcopy(o["ki"]["goals"]), items={k: x["g"] for k, x in o["ki"]["items"].items()}, kaiwa={**{x[0]: x[2] for x in kako()}, **{s["id"]: s["g"] for s in o["kaiwa"]}})
            r = kumu(MOTO, a)
            o["ki"]["goals"] = r["goals"]
            for k, x in o["ki"]["items"].items():
                x["g"] = r["items"][k]
            for s in o["kaiwa"]:
                s["g"] = r["kaiwa"][s["id"]]
                if s["id"] in r["gs"]:
                    s["gs"] = r["gs"][s["id"]]
            o["kettei"], o["teian"], o["seirian"] = a["kaiwa"], yomu(TEIAN_P), yomu(SEIRI_P)
            return
        for s in [*(o.get("kaiwa") or []), *(o.get("seki") or [])]:
            MOTO["kaiwa"][s["id"]] = s.get("g") or ""              # 途中で始まった会話も、整理の対象にする
            x = a["kaiwa"].get(s["id"]) or {}
            s["g"] = saki(a, iku(x, s.get("g") or "", {g["id"] for g in MOTO["goals"]} | set(a["goals"])))
            if len(x.get("gs") or []) > 1:
                s["gs"] = [saki(a, y) for y in x["gs"]]


def teian_ato(t: int) -> dict[str, Any]:
    """画面が最後に受け取った時刻 t (秒) より新しい、結び付け先の提案。開いたままの画面にも出すため"""
    try:
        m = TEIAN_P.stat().st_mtime
    except OSError:
        return {}
    if TEIAN_M["m"] != m:
        try:
            TEIAN_M.update(l=json.loads(TEIAN_P.read_text(encoding="utf-8")), m=m)
        except (OSError, ValueError):                          # 書いている一瞬。前に読めた物を渡し、次にまた読む
            pass
    return {i: x for i, x in TEIAN_M["l"].items() if x.get("t", 0) > t}


# ---------- 操作 ----------
class Te:
    """操作 1 つ。書き換えた欄の前の値を覚えておく"""

    def __init__(self, a: dict[str, Any], matomete: bool = False) -> None:
        """matomete = いくつかの整理を 1 回で反映する。同じ名前のゴールは 1 つに合わせる (1 件ずつのときは、断って名前を直してもらう)"""
        self.a, self.mae, self.matomete = a, [], matomete
        self.mita: set[tuple[str, str]] = set()
        self.shin: dict[str, bool] = {}                        # この回に作ったゴール → 済んだ仕事として作ったか
        r = kumu(MOTO, a)
        self.goal = {g["id"]: g for g in r["goals"]}
        self.kaiwa, self.items = r["kaiwa"], r["items"]

    def oku(self, ran: str, k: str, v: Any) -> None:
        if (ran, k) not in self.mita:
            self.mita.add((ran, k))
            self.mae.append([ran, k, copy.deepcopy(self.a[ran].get(k))])
        if v is None:
            self.a[ran].pop(k, None)
        else:
            self.a[ran][k] = v

    def g(self, i: Any) -> str:
        if i not in self.goal:
            raise Dame("そのゴールは、もう無い。画面を読み込み直してほしい")
        return str(i)

    @staticmethod
    def na(n: Any) -> str:
        n = " ".join(str(n or "").split())[:60]
        if not n:
            raise Dame("ゴールの名前が空")
        return n

    def l(self, l: Any, ru: str) -> list[str]:
        aru = self.kaiwa if ru == "kaiwa" else self.items
        r = [str(x) for x in l or []]
        if any(not (KAIWA_NO if ru == "kaiwa" else MONO_NO).fullmatch(x) or x not in aru for x in r):
            raise Dame("一覧に無い会話か成果物が入っている")
        return list(dict.fromkeys(r))

    def tsukuru(self, n: Any, ato: str = "", kumi: str = "", toji: bool = False) -> str:
        n = self.na(n)
        if aru := next((i for i, g in self.goal.items() if g["name"] == n and not g.get("toji") and saki(self.a, i) == i), None):
            if self.matomete:
                if self.shin.get(aru, False) != toji:          # 前からある開いたゴールも、済んだ仕事と一緒にしない
                    raise Dame(f"「{n}」が、開いているゴールと済んだ仕事の両方にある。どちらかの名前を変えてほしい")
                return aru
            raise Dame(f"「{n}」というゴールは、もうある")
        ms = time.time_ns() // 1_000_000
        while (i := f"n{ms:x}") in self.a["goals"]:      # まとめて作ると、同じ時刻になる
            ms += 1
        g = {"id": i, "name": n, "mi": "", "due": "", "ki": [], "kumi": self.goal[ato]["kumi"] if ato else kumi or ATARASHII, **({"ato": ato} if ato else {})}
        self.oku("goals", i, g)
        self.goal[i], self.shin[i] = g, toji
        return i

    def ima(self, i: str) -> list[str]:
        """会話 i が、いま入っているゴール (この回に変えた分も入れる)"""
        x = self.a["kaiwa"].get(i)
        return list(dict.fromkeys(saki(self.a, z) for z in ((x.get("gs") or [x.get("g") or ""]) if x else [self.kaiwa.get(i, "")]) if z))

    def ireru(self, g: str, kaiwa: list[str], mono: list[str], moto: str = "") -> None:
        """会話と成果物を g に入れる。moto = 分ける元。2 つ以上のゴールに入っている会話は、元だけを g に替える"""
        for i in kaiwa:
            gs = self.ima(i)
            gs = list(dict.fromkeys(g if z == moto else z for z in gs)) if moto in gs and len(gs) > 1 else [g]
            self.oku("kaiwa", i, {"k": "musubu", "g": gs[0], **({"gs": gs} if len(gs) > 1 else {}), "t": round(time.time())})
        for i in mono:                                          # 決めた分を外しても g に入る物は、上の成果物の所に戻ってきた物。決めずにおき、これからも一緒に動かす
            self.oku("mono", i, None)
            if kumu(MOTO, self.a)["items"].get(i) != saki(self.a, g):
                self.oku("mono", i, g)

    def matomeru(self, moto: list[str], to: str, n: Any = None) -> None:
        to = saki(self.a, self.g(to))                           # まとめた先が、もうほかへまとめられていれば、その先に。輪にすると、両方が消える
        moto = [self.g(x) for x in moto if saki(self.a, x) != to]
        if not moto:
            raise Dame("まとめるゴールが選ばれていない")
        for x in moto:
            self.oku("matome", x, to)
            self.oku("tojita", x, None)
        if n and self.na(n) != self.goal[to]["name"]:
            self.oku("na", to, self.na(n))
            self.goal[to]["name"] = self.na(n)


def butsukaru(t: Te, l: list[dict[str, Any]]) -> None:
    """1 回で反映する整理どうしが、同じゴールを別々に変えようとしていたら、何も変えずに断る"""
    saki1: dict[str, str] = {}
    na = lambda g: t.goal[g]["name"] if g in t.goal else str(g)
    for o in l:
        for x in [x for x in o.get("moto") or [] if x != o.get("to")] if o.get("k") == "matomeru" else []:
            if x in saki1:
                raise Dame(f"「{na(x)}」をまとめる案が 2 つ選ばれている。どちらか 1 つにしてほしい")
            saki1[x] = str(o.get("to"))
    namae: dict[str, str] = {}
    for o in l:
        g, n = str(o.get("to" if o.get("k") == "matomeru" else "g")), " ".join(str(o.get("n") or "").split())
        if o.get("k") in ("matomeru", "namae") and n and namae.setdefault(g, n) != n:
            raise Dame(f"「{na(g)}」の新しい名前が、「{namae[g]}」と「{n}」の 2 つある。どちらか 1 つにしてほしい")
    for x in saki1:
        g, mita = x, {x}
        while (g := saki1.get(g, "")) and g not in mita:
            mita.add(g)
        if g == x:
            raise Dame(f"「{na(x)}」と「{na(saki1[x])}」を互いにまとめる案が選ばれている。どちらか 1 つにしてほしい")
    for o in l:
        if o.get("k") == "tojiru" and o.get("g") in saki1:
            raise Dame(f"「{na(o['g'])}」を、まとめる案と閉じる案の両方が選ばれている。どちらか 1 つにしてほしい")


def hitotsu(t: Te, o: dict[str, Any]) -> tuple[str, str]:
    """操作を 1 つ当てる。(知らせの文, 見る先のゴール)"""
    k = o.get("k")
    if k == "matomeru":
        saki0 = t.goal[t.g(o.get("to"))]["name"]
        t.matomeru(list(o.get("moto") or []), str(o.get("to")), o.get("n"))
        na = t.a["na"].get(o["to"]) or t.goal[o["to"]]["name"]
        moto = [t.goal[x]["name"] for x in o["moto"] if x != o["to"]] + ([saki0] if saki0 != na else [])      # まとめる先の名前も変わったときは、前の名前も書く
        return ("と".join(f"「{x}」" for x in moto) if len(moto) < 3 else f"{len(moto)} つのゴール") + f"を「{na}」にまとめた", o["to"]
    if k == "wakeru":
        ka, mo, g = t.l(o.get("kaiwa"), "kaiwa"), t.l(o.get("mono"), "mono"), o.get("to")
        moto = str(o.get("g") or "")
        if moto:                                                # 前に作った案や、古い画面。そのあとほかのゴールに決めた物は、取り戻さない
            kazu = len(ka) + len(mo)                            # 成果物は、反映を始めたときの所属で見る。同じ回の前の案で、上の成果物に付いて動いた物を落とさない
            ka, mo = [i for i in ka if moto in t.ima(i)], [i for i in mo if t.items.get(i) == moto and ("mono", i) not in t.mita]
            if not t.matomete and len(ka) + len(mo) < kazu:
                raise Furui(f"選んだ物のうち {kazu - len(ka) - len(mo)} 件は、ほかの画面で別のゴールに決めてある。一覧を新しくしたので、もう一度選ぶ")
        if not ka and not mo:
            raise Dame("分ける会話か成果物が選ばれていない")
        g = t.g(g) if g else t.tsukuru(o.get("n"), t.g(moto) if moto else "")
        t.ireru(g, ka, mo, moto)
        return f"{len(ka) + len(mo)} 件を「{t.goal[g]['name']}」に" + ("移した" if o.get("to") else "分けた"), g
    if k == "tsukuru":
        ka = t.l(o.get("kaiwa"), "kaiwa")
        mae = set(t.goal)
        g = t.tsukuru(o.get("n"), kumi=str(o.get("kumi") or "")[:20], toji=bool(o.get("toji")))
        t.ireru(g, ka, [])
        if o.get("toji") and g not in mae:                                       # もう済んだ仕事。ログで見られるように、閉じたゴールとして作る
            t.oku("tojita", g, round(time.time()))
        return f"ゴール「{t.goal[g]['name']}」を作った", g
    if k == "tojiru":
        g = t.g(o.get("g"))
        t.oku("tojita", g, round(time.time()))
        return f"「{t.goal[g]['name']}」を閉じた{NOKORU}", ""
    if k == "hiraku":
        g = t.g(o.get("g"))
        t.oku("tojita", g, None)
        return f"「{t.goal[g]['name']}」をもう一度開いた", g
    if k == "namae":
        g, n = t.g(o.get("g")), t.na(o.get("n"))
        mae = t.goal[g]["name"]
        t.oku("na", g, n)
        t.goal[g]["name"] = n
        return f"「{mae}」の名前を「{n}」に変えた", g
    if k == "modoshiwake":                                      # まとめたゴールを 1 つ、元に分ける
        g = str(o.get("g"))
        if g not in t.a["matome"]:
            raise Dame("そのゴールは、まとめられていない")
        t.oku("matome", g, None)
        return "まとめる前の 2 つに戻した", g
    if k == "musubu":                                           # 会話 1 つを決める。l = [{k: musubu|atarashii|tanpatsu, g, n}]
        i = t.l([o.get("s")], "kaiwa")[0]
        gs = []
        for x in o.get("l") or []:
            if x.get("k") == "atarashii":
                gs.append(t.tsukuru(x.get("n")))
            elif x.get("k") == "musubu":
                gs.append(t.g(x.get("g")))
        gs = list(dict.fromkeys(gs))
        if gs and any(x.get("k") == "tanpatsu" for x in o["l"]):
            raise Dame("単発の仕事と、ゴールは、同時に選べない")
        t.oku("kaiwa", i, {"k": "musubu" if gs else "tanpatsu", "g": gs[0] if gs else "", **({"gs": gs} if len(gs) > 1 else {}), "t": round(time.time())})
        return "と".join(f"「{t.goal[g]['name']}」" for g in gs) + "に結び付けた" if gs else "単発の仕事にした", gs[0] if gs else ""
    raise Dame("頼みの形が違う")


def mayoi(a: dict[str, Any]) -> set[str]:
    """会話・成果物・まとめた先に書いてあるのに、もう無いゴール"""
    aru = {g["id"] for g in MOTO["goals"]} | set(a["goals"])
    return {g for g in [*(z for y in a["kaiwa"].values() for z in [*(y.get("gs") or []), y.get("g")]), *(monog(v) for v in a["mono"].values()), *a["matome"].values(), *MOTO["kaiwa"].values(), *MOTO["items"].values()] if g and g not in aru}


NOKORU = "。会話はログに残る"


def ima(a: dict[str, Any]) -> dict[str, Any]:
    """画面に返す、いまの一覧"""
    k = kumu(MOTO, a)
    return {"goals": k["goals"], "items": k["items"], "kaiwa": k["kaiwa"], "gs": k["gs"], "kettei": a["kaiwa"]}


UCHI = (("matome", "まとめたゴール {}"), ("goals", "作ったゴール {}"), ("tojita", "閉じたゴール {}"), ("na", "変えた名前 {}"), ("kaiwa", "移した会話 {} 件"))


def uchiwake(x: dict[str, Any]) -> str:
    """いくつもの案を 1 回で反映した記録の中身。1 つだけの記録は空"""
    if not re.search(r"^\d+ 件の整理を反映した$|　ほか \d+ 件$", str(x["w"])):
        return ""
    n = Counter(k.split("/", 1)[0] for k, v in (x.get("ato") or {}).items() if v is not None)
    return "・".join(w.format(n[k]) for k, w in UCHI if n[k]) or "中身は不明"


def han() -> list[dict[str, Any]]:
    """反映した整理を、新しい物から 10 件。会話を 1 本ずつゴールに結び付けた分は出さない。u = 中身の数"""
    try:
        l = [x for x in kettei()["rireki"] if not str(x["w"]).endswith(("に結び付けた", "単発の仕事にした"))]
    except Dame:
        return []
    return [{"r": x["id"], "t": x["t"], "w": str(x["w"]).removesuffix(NOKORU), "u": uchiwake(x)} for x in reversed(l[-10:])]


def suru(o: dict[str, Any]) -> dict[str, Any]:
    """画面からの頼み。k = matome (いくつかをまとめて 1 回で) なら l の順に当て、1 つでもだめなら何も変えない"""
    with JOU:
        try:
            a = kettei()
            if o.get("k") == "modosu":
                x = next((x for x in a["rireki"] if x["id"] == o.get("r")), None)
                if not x:
                    raise Dame("戻す記録が見つからない")
                ato, mae = x.get("ato") or {}, mayoi(a)
                for ran, i, v in reversed(x["mae"]):
                    # あとの整理で、また変えた物 (同じ値に決め直した物も)。そちらを残し、それを戻したときの値だけを、この整理の前の物にする
                    if m := next((m for y in a["rireki"][a["rireki"].index(x) + 1:] for m in y["mae"] if m[:2] == [ran, i]), None):
                        m[2] = v
                        continue
                    if f"{ran}/{i}" in ato and a[ran].get(i) != ato[f"{ran}/{i}"]:
                        continue
                    if v is None:
                        a[ran].pop(i, None)
                    else:
                        a[ran][i] = v
                if mayoi(a) - mae:
                    raise Dame("このあとの整理で、そのゴールを使っている。先に、あとの整理を元に戻す")
                a["rireki"].remove(x)
                w, g, r = "元に戻した", x.get("g", ""), ""
            else:
                t = Te(a, o.get("k") == "matome")
                l = o.get("l") if o.get("k") == "matome" else [o]
                butsukaru(t, l or [])
                n = [hitotsu(t, x) for x in l or []]
                if not n:
                    raise Dame("反映する物が選ばれていない")
                w, g, r = (n[0][0] if len(n) == 1 else f"{len(n)} 件の整理を反映した"), n[0][1] if len(n) == 1 else "", time.time_ns()
                while any(x["id"] == f"{r:x}" for x in a["rireki"]):      # 続けて反映すると、同じ時刻になることがある
                    r += 1
                r = f"{r:x}"
                a["rireki"] = [*a["rireki"], {"id": r, "t": round(time.time()), "w": w if len(n) == 1 else f"{n[0][0].removesuffix(NOKORU)}　ほか {len(n) - 1} 件", "g": str(o.get("g") or ""), "mae": t.mae, "ato": {f"{ran}/{i}": copy.deepcopy(a[ran].get(i)) for ran, i, _ in t.mae}}][-60:]
            nokosu(KETTEI_P, a)
        except (Dame, KeyError, TypeError, AttributeError) as e:
            return {"ok": False, "w": str(e) if isinstance(e, Dame) else "頼みの形が違う", **(ima(kettei()) if isinstance(e, Furui) else {})}
        except OSError:
            return {"ok": False, "w": "ゴールの決定を保存できなかった。もう一度押してほしい"}
        KETTEI_M["a"] = a
        return {"ok": True, "w": w, "g": g, "r": r, **ima(a)}
