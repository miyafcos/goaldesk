"""ゴールのタスクと、整理の案を持つ。AI が作った物 (task_ai.py・gosei.py) と、本人が画面で直した物を data/task/ に書く。

  task.json   ゴール → {t 分けた時刻 (秒), owari 済む条件, tasks, kesu 消したタスク, basho 作った物の番号 → 場所, b 書き換えた回数}
              タスク = {id, oya, n 名前, st 状態, ka 担当の会話, mono 報告に出た成果物, kaita 会話が書いたファイル, w いまの様子, owari 終わりの条件, who 待っている相手,
                        te 本人が直した欄, tet 状態を直した時刻 (秒), kat 担当に付けた (1)・外した (0) 会話}
  bokan.json  {iu 整理の指示と返事 (新しい物が後ろ), gan ゴールの案, ganb 案に付けた最後の番号, gsumi 反映したか見送った案, gr 反映した整理の番号 → その案, gsute 見送った案の中身, kimari ゴールの付け方の決まり,
               t セッションを見直した時刻, seiri セッションの案, sawatta 今日 2 本以上が書いたファイル, sawattat それを数えた時刻, sute 見送ったセッションの案, bot 案から始めたセッション,
               kuri 何度も頼んでいる事, kurit, bunya 分野, bunyat, bute 自分で決めた分野}

どちらも、画面には V (版の番号) だけを 1 秒ごとに渡し、変わったときだけ中身を取りに来させる。
"""
from __future__ import annotations

import copy
import re
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kotoba as KO
import seiri as SR

NE = SR.NE / "data" / "task"
OKU = {"d": NE}                                    # 置き場。検査用のサーバーは、写した物を使う (kensa)
V = {"v": int(time.time())}
JOU = threading.RLock()
RIREKI: list[dict[str, Any]] = []                  # 元に戻すための、書き換える前のゴール。ponytail: メモリだけに 60 件。サーバーを入れ直すと戻せなくなる
YOMI: dict[str, float] = {}                        # AI が読んでいる途中のゴール → 始めた時刻。"" = 整理の案を作っている
DAME: dict[str, str] = {}                          # 読めなかった理由
OWATTA: dict[str, str] = {}                        # 分け終わったゴール → 元に戻すための番号
ST = ("done", "ugo", "you", "tomari", "aite", "mada")
NAGASA = {"n": 60, "owari": 120, "w": 120, "who": 30}
KAIWA = re.compile(r"[0-9a-f]{8}")
KIMARI0 = [{"i": "k1", "w": "できあがりの形で書く (例: 報告書が先方に届いている)"}, {"i": "k2", "w": "22 字以内"}]      # 本人が変える前の、ゴールの付け方


class Dame(ValueError):
    """受け付けられない頼み。理由をそのまま画面に出す"""


def kensa(d: Path) -> None:
    """検査用のサーバー。いまの中身を写して、写した方だけを書き換える"""
    if NE.is_dir():
        shutil.copytree(NE, d, dirs_exist_ok=True)
    OKU["d"] = d


def task_p() -> Path:
    return OKU["d"] / "task.json"


def bokan_p() -> Path:
    return OKU["d"] / "bokan.json"


def nokosu(p: Path, o: dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    SR.nokosu(p, o)
    V["v"] += 1


def oboeru() -> None:
    """起動したとき。前に見せたファイルの番号を、サーバーに思い出させる"""
    a = SR.yomu(task_p())
    for d in a.values() if isinstance(a, dict) else []:
        for p in (d.get("basho") or {}).values():
            KO.fid(p)


def dasu_g(d: dict[str, Any]) -> dict[str, Any]:
    """画面に渡す分。ファイルの場所は渡さない"""
    return {k: v for k, v in d.items() if k not in ("basho", "kesu")}


def ima() -> dict[str, Any]:
    with JOU:
        return {"v": V["v"], "g": {g: dasu_g(d) for g, d in SR.yomu_kakunin(task_p()).items()}, "b": dasu_b(SR.yomu_kakunin(bokan_p())), "yomi": dict(YOMI), "dame": dict(DAME), "owatta": dict(OWATTA)}


# ---------- 整理の案と、付け方の決まり ----------
def dasu_b(b: dict[str, Any]) -> dict[str, Any]:
    """画面に渡す分。b は読んだばかりの物で、書き戻さない"""
    b["kimari"], b["gan"], b["han"] = kimari(b), gan(b), SR.han()
    if "" not in YOMI:                             # サーバーを入れ直すと、作っている途中の物は止まる
        for x in b.get("iu") or []:
            if x["st"] in ("machi", "yomi"):
                x.update(st="dame", kotae="途中で止まった。もう一度送ると、作り直す")
    return b


def kimari(b: dict[str, Any]) -> list[dict[str, Any]]:
    """ゴールの付け方の決まり。{i 番号, w 文, t 決めた時刻, yame やめた}"""
    return b["kimari"] if isinstance(b.get("kimari"), list) else copy.deepcopy(KIMARI0)


def tsukekata() -> str:
    """ゴールの名前を付ける AI に渡す文。名前を付ける所 (gosei.py・seirian.py・teian.py) は、どれもこれを使う"""
    try:
        l = kimari(SR.yomu_kakunin(bokan_p()))
    except (OSError, ValueError):
        l = KIMARI0
    return "ゴールの付け方の決まり (持ち主が決めた。必ず守る。食い違うときは、下に書いた物を採る):\n" + "".join(f"  - {x['w']}\n" for x in l if not x.get("yame")) + "  - 会話に出てくる相手・教科・学年・年度の言葉を使い、似た別の仕事と区別できる名前にする"


def gan(b: dict[str, Any]) -> list[dict[str, Any]]:
    """ゴールの案。前の版が作った「似たゴール」と「済んでいそうなゴール」しか無ければ、それを案の形にする"""
    if isinstance(b.get("gan"), list):
        return b["gan"]
    sute = set(b.get("sute") or [])
    l = [{"k": "matome", "moto": x["l"][:-1], "g": x["l"][-1], "n": x["n"], "r": x["r"]} for x in b.get("nita") or [] if f"gmatome.{'.'.join(sorted(x['l']))}." not in sute]
    l += [{"k": "toji", "g": x["g"], "r": x["r"]} for x in b.get("owari") or []]
    return [{**x, "i": f"s{n}"} for n, x in enumerate(l, 1)]


def kagi(x: dict[str, Any]) -> str:
    """案の中身。見送った案を、次の見直しでまた出さないために使う。名前の違いは見ない"""
    return ".".join([x["k"], *sorted({x.get("g") or "", *(x.get("moto") or [])} - {""}), *(sorted(x["kaiwa"]) if x["k"] == "ireru" else [])])


def gsumi(b: dict[str, Any], l: list[str], on: bool, miokuri: bool, r: str = "") -> None:
    """反映した案・見送った案を隠す (on) か、一覧に戻す。中身は残すので、元に戻せる。r = 反映した整理の番号 (seiri.py の rireki)"""
    if on and r:
        b["gr"] = dict([*(b.get("gr") or {}).items(), (r, l)][-60:])
    g = gan(b)
    k = [kagi(x) for x in g if x["i"] in l]
    b.update(gan=g, ganb=max([int(b.get("ganb") or 0), *(int(x["i"][1:]) for x in g)]), gsumi=[x for x in b.get("gsumi") or [] if x not in l] + (l if on else []))
    if miokuri:
        b["gsute"] = ([x for x in b.get("gsute") or [] if x not in k] + (k if on else []))[-300:]


def kimari_kaeru(b: dict[str, Any], i: str, on: bool) -> None:
    """付け方の決まりを 1 つ外す・戻す"""
    l = kimari(b)
    x = next((x for x in l if x["i"] == i), None)
    if x is None:
        raise Dame("この決まりは、もう無い")
    x.pop("yame", None)
    if not on:
        x["yame"] = 1
    b["kimari"] = l


def moji(o: Any, k: str) -> str:
    return re.sub(r"\s+", " ", str(o or "")).strip()[:NAGASA[k]]


# ---------- 書き換える ----------
def goru(g: str, f: Callable[[dict[str, Any]], str]) -> dict[str, Any]:
    """1 つのゴールを書き換え、前の中身を残す。f は、画面に出す文を返す"""
    with JOU:
        a = SR.yomu_kakunin(task_p())
        mae = copy.deepcopy(a.get(g))
        d = a.setdefault(g, {"t": 0, "owari": "", "tasks": []})
        w = f(d)
        d["b"] = time.time_ns()
        nokosu(task_p(), a)
        RIREKI.append({"r": d["b"], "g": g, "mae": mae})
        del RIREKI[:-60]
        return {"ok": True, "w": w, "r": str(d["b"]), "v": V["v"], "g": {g: dasu_g(d)}}


def hikaeru(g: str, d: dict[str, Any]) -> None:
    """分け直す前の中身を、ゴールごとに 3 回分だけファイルに残す (RIREKI は、サーバーを入れ直すと消える)"""
    if d.get("tasks"):
        p = OKU["d"] / "mae" / f"{re.sub(r'[^0-9A-Za-z_-]', '_', g)}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        l = SR.yomu(p)
        SR.nokosu(p, {"l": [{"toki": round(time.time()), "naka": copy.deepcopy(d)}, *(l.get("l") or [] if isinstance(l, dict) else [])][:3]})


def modosu(r: str) -> dict[str, Any]:
    """1 つ前に戻す。そのあとに別の書き換えがあれば、それを消さないように断る"""
    with JOU:
        x = next((x for x in RIREKI if str(x["r"]) == r), None)
        a = SR.yomu_kakunin(task_p())
        if not x or a.get(x["g"], {}).get("b") != x["r"]:
            raise Dame("そのあとに別の変更があったので、戻せない")
        if x["mae"] is None:
            a.pop(x["g"])
        else:
            a[x["g"]] = x["mae"]
        nokosu(task_p(), a)
        RIREKI.remove(x)
        return {"ok": True, "w": "元に戻した", "v": V["v"], "g": {x["g"]: dasu_g(a[x["g"]]) if x["g"] in a else None}}


def sagasu(d: dict[str, Any], i: str) -> dict[str, Any]:
    t = next((t for t in d["tasks"] if t["id"] == i), None)
    if t is None:
        raise Dame("このタスクは、もう無い。画面を新しくしてから、もう一度押す")
    return t


def atarashii_id(d: dict[str, Any]) -> str:
    l = [t["id"] for t in d["tasks"]] + [x["id"] for x in d.get("kesu") or []]
    return f"t{max([int(m[1]) for i in l if (m := re.fullmatch(r't(\d+)', i))], default=0) + 1}"


def te(t: dict[str, Any], k: str) -> None:
    t["te"] = sorted({*(t.get("te") or []), k})


def naosu(d: dict[str, Any], i: str, o: dict[str, Any]) -> str:
    """名前・終わりの条件・状態・相手を直す"""
    t = sagasu(d, i)
    for k in ("n", "owari", "who"):
        if k in o and (w := moji(o[k], k)) != t.get(k, ""):
            if k == "n" and not w:
                raise Dame("タスクの名前が空")
            t[k] = w
            te(t, k)
    if "oya" in o and (y := str(o["oya"] or "")) != t["oya"]:
        if any(x["oya"] == i for x in d["tasks"]):
            raise Dame("下にタスクのあるまとまりは、移せない")
        if y == i or (y and sagasu(d, y).get("oya")):
            raise Dame("タスクは 2 段まで")
        t["oya"] = y
        te(t, "oya")
        if set(o) == {"oya"}:
            return f"「{t['n']}」を" + (f"「{sagasu(d, y)['n']}」に移した" if y else "まとまりから出した")
    if "st" in o and o["st"] != t["st"]:
        if o["st"] not in ST:
            raise Dame("状態の値が違う")
        t["st"], t["tet"] = o["st"], round(time.time())
        te(t, "st")
        if o["st"] != "aite":
            t["who"] = ""
    return f"「{t['n']}」を直した"


def tantou(d: dict[str, Any], i: str, s: str, on: bool) -> str:
    if not KAIWA.fullmatch(s):
        raise Dame("会話の番号が違う")
    t = sagasu(d, i)
    t["ka"] = [k for k in t["ka"] if k != s] + ([s] if on else [])
    t.setdefault("kat", {})[s] = int(on)
    if on and t["st"] == "mada" and "st" not in (t.get("te") or []):      # 会話が付いたら、もう「これから」ではない
        t["st"] = "ugo"
    return f"「{t['n']}」の担当に付けた" if on else f"「{t['n']}」の担当から外した"


def tasu(d: dict[str, Any], oya: str, n: str, s: str = "") -> str:
    """s = 受け持つ会話。会話から新しいタスクを作るときに付ける"""
    if s and not KAIWA.fullmatch(s):
        raise Dame("会話の番号が違う")
    n = moji(n, "n")
    if not n:
        raise Dame("タスクの名前が空")
    if oya and sagasu(d, oya).get("oya"):
        raise Dame("タスクは 2 段まで")
    d["tasks"].append({"id": atarashii_id(d), "oya": oya, "n": n, "st": "ugo" if s else "mada", "ka": [s] if s else [], "mono": [], "w": "", "owari": "", "who": "", "te": ["n"], **({"kat": {s: 1}} if s else {})})
    return f"「{n}」を足した"


def toriire(d: dict[str, Any], a: dict[str, Any], moto: list[str]) -> str:
    """まとめたゴールのタスクを、番号を付け替えて取り込む。moto を残すので、まとめを元に分けると、画面はその分を隠す"""
    for g in moto:
        if g in (d.get("sui") or []) or not (a.get(g) or {}).get("tasks"):
            continue
        kae = {t["id"]: f"t{int(atarashii_id(d)[1:]) + n}" for n, t in enumerate(a[g]["tasks"])}
        d["tasks"] += [{**copy.deepcopy(t), "id": kae[t["id"]], "oya": kae.get(t["oya"], ""), "moto": g} for t in a[g]["tasks"]]
        d.setdefault("basho", {}).update(a[g].get("basho") or {})
        d["sui"] = [*(d.get("sui") or []), g]
    return "まとめたゴールのタスクを取り込んだ"


def kesu(d: dict[str, Any], i: str) -> str:
    """下のタスクごと消す。分け直したときに AI がまた作らないように、名前を残す"""
    t = sagasu(d, i)
    l = [x for x in d["tasks"] if x["id"] == i or x["oya"] == i]
    d["tasks"] = [x for x in d["tasks"] if x not in l]
    d["kesu"] = ([*(d.get("kesu") or []), *({"id": x["id"], "n": x["n"]} for x in l)])[-60:]
    return f"「{t['n']}」を消した" + (f" (下のタスク {len(l) - 1} 個も)" if len(l) > 1 else "")


def bokan(f: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    with JOU:
        b = SR.yomu_kakunin(bokan_p())
        f(b)
        nokosu(bokan_p(), b)
        return {"ok": True, "v": V["v"], "b": dasu_b(b)}


def bot_tasu(b: dict[str, Any], x: dict[str, Any]) -> None:
    """動かした bot を残す。同じ指示で、もう一度動かせるように。200 件を超えたら古い物から消すが、残すと決めた bot は消さない"""
    if not isinstance(x, dict):
        raise Dame("bot の中身が足りない")
    ran = {"id": 12, "n": 40, "kata": 20, "g": 40, "seki": 8, "an": 400, "mo": 60, "ef": 12, "yaku": 200, "owari": 200, "shiji": 20000}
    y: dict[str, Any] = {k: str(x.get(k) or "")[:n] for k, n in ran.items()}
    if not y["id"] or not y["n"] or not y["shiji"].strip():
        raise Dame("bot の中身が足りない")
    l = [{**y, "t": round(time.time()), "jumyo": "joochuu" if x.get("jumyo") == "joochuu" else "tsukaisute", **({"mane": 1} if x.get("mane") else {})}, *(z for z in b.get("bot") or [] if z["id"] != y["id"])]
    b["bot"] = l[:200] + [z for z in l[200:] if z["jumyo"] == "joochuu"]


def suru(o: dict[str, Any], aru: set[str]) -> dict[str, Any]:
    """画面からの頼み。aru = いまあるゴール"""
    k, g, i = (str(o.get(x) or "") for x in ("k", "g", "i"))
    try:
        if not isinstance(o.get("t") or {}, dict):
            raise Dame("頼みの形が違う")
        if k in ("naosu", "tantou", "tasu", "kesu"):
            if g not in aru:
                raise Dame("このゴールは、もう無い")
            return goru(g, {"naosu": lambda d: naosu(d, i, o.get("t") or {}), "tantou": lambda d: tantou(d, i, str(o.get("s")), bool(o.get("on"))), "tasu": lambda d: tasu(d, str(o.get("oya") or ""), str(o.get("n") or ""), str(o.get("s") or "")), "kesu": lambda d: kesu(d, i)}[k])
        if k == "modosu":
            return modosu(str(o.get("r")))
        if k == "sute":
            return bokan(lambda b: b.update(sute=[*(x for x in b.get("sute") or [] if x != i), *([i[:400]] if o.get("on") else [])][-400:]))
        if k in ("gsumi", "miokuru"):
            return bokan(lambda b: gsumi(b, [str(x)[:12] for x in o.get("l") or []], bool(o.get("on")), k == "miokuru", str(o.get("r") or "")[:20]))
        if k == "kimari":
            return bokan(lambda b: kimari_kaeru(b, i, bool(o.get("on"))))
        if k == "bot":
            return bokan(lambda b: bot_tasu(b, o.get("b") or {}))
        if k == "botkesu":
            return bokan(lambda b: b.update(bot=[x for x in b.get("bot") or [] if x["id"] != i]))
        if k == "jumyo":
            return bokan(lambda b: b.update(bot=[{**x, "jumyo": "joochuu" if o.get("on") else "tsukaisute"} if x["id"] == i else x for x in b.get("bot") or []]))
        if k == "bunya":
            if g not in aru:
                raise Dame("このゴールは、もう無い")
            return bokan(lambda b: b.update(bute={**(b.get("bute") or {}), g: str(o.get("n") or "")[:20]}))
    except Dame as e:
        return {"ok": False, "w": str(e)}
    except (OSError, ValueError) as e:
        print("タスクを書き換えられない", repr(e), flush=True)
        return {"ok": False, "w": "タスクのファイルを読み書きできなかった。もう一度押す"}
    return {"ok": False, "w": "知らない頼み"}


# ---------- 分け直した答えを、前の分け方に重ねる ----------
def _hitotsu(x: dict[str, Any], aru: set[str]) -> dict[str, Any]:
    ka = [str(k) for k in x.get("ka") or [] if k in aru]
    return {"id": "", "oya": "", "n": moji(x.get("n"), "n"), "st": x.get("st") if x.get("st") in ST else "mada", "ka": list(dict.fromkeys(ka)), "mono": [str(k) for k in x.get("mono") or [] if re.fullmatch(r"[0-9a-f]{10}", str(k))][:3], "w": moji(x.get("w"), "w"), "owari": moji(x.get("owari"), "owari"), "who": moji(x.get("who"), "who")}


def _te_modosu(t: dict[str, Any], y: dict[str, Any], ugoita: dict[str, float]) -> None:
    """本人が直した欄を、AI の答え y に戻す。状態だけは、直したあとに担当の会話が動いていれば、AI の見立てを採る"""
    l = [k for k in t.get("te") or [] if k != "st" or max([ugoita.get(s, 0) for s in t["ka"]], default=0) <= t.get("tet", 0)]
    for k in l:
        y[k] = t.get(k, "")
    for s, on in (t.get("kat") or {}).items():
        y["ka"] = [k for k in y["ka"] if k != s] + ([s] if on else [])
    y.update({k: v for k, v in (("te", l), ("tet", t.get("tet")), ("kat", t.get("kat"))) if v})


def awaseru(mae: dict[str, Any] | None, r: dict[str, Any], aru: set[str], ugoita: dict[str, float], ima_t: int, kiita: set[str] | None = None) -> dict[str, Any]:
    """AI の答え r から新しい中身を作る。前と同じタスクは番号を引き継ぎ、本人が直した所・足した物・消した物はそのまま守る。
    aru = このゴールの会話、ugoita = 会話が最後に動いた時刻 (秒)、kiita = AI に見せた前のタスクの番号。
    AI が付けた番号が、見せていないタスク (聞いている間に足した物・前に消した物) とたまたま同じでも、別の物として扱う"""
    m = mae or {"tasks": []}
    mt, kesu_i, kesu_n = {t["id"]: t for t in m["tasks"]}, {x["id"] for x in m.get("kesu") or []}, {x["n"] for x in m.get("kesu") or []}
    if kiita is not None:
        mt, kesu_i = {i: t for i, t in mt.items() if i in kiita}, kesu_i & kiita
    d: dict[str, Any] = {"t": ima_t, "owari": moji(r.get("owari"), "owari"), "tasks": [], **({"kesu": m["kesu"]} if m.get("kesu") else {}), "basho": dict(m.get("basho") or {}), "sui": list(m.get("sui") or [])}
    kae: dict[str, str] = {}
    oya: dict[str, str] = {}
    moto_oya: dict[str, str] = {}
    n = int(atarashii_id(m)[1:])
    for x in r.get("tasks") or []:
        if not isinstance(x, dict) or not str(x.get("n") or "").strip() or str(x.get("id")) in kesu_i or (str(x.get("id") or "") not in mt and moji(x["n"], "n") in kesu_n):
            continue
        i, y = str(x.get("id") or ""), _hitotsu(x, aru)
        if i in mt and i not in kae:
            y["id"], t = i, mt[i]
            _te_modosu(t, y, ugoita)
            if "oya" in (t.get("te") or []):                   # 本人が移したまとまりを守る
                moto_oya[i] = t["oya"]
            y["mono"] = y["mono"] or t.get("mono") or []
            y.update({k: t[k] for k in ("kaita", "moto") if t.get(k)})
        else:
            y["id"], n = f"t{n}", n + 1
        if i:                                                  # 番号の無い答えを入れると、上のタスクが無い物が全部その下に入る
            kae.setdefault(i, y["id"])
        oya[y["id"]] = str(x.get("oya") or "")
        d["tasks"].append(y)
    ari = {y["id"] for y in d["tasks"]}
    for t in m["tasks"]:                                       # 直した物・足した物を AI が落としていたら、元の場所に戻す
        if (t.get("te") or t.get("kat")) and t["id"] not in ari:
            d["tasks"].append(copy.deepcopy(t))
            moto_oya[t["id"]] = t["oya"]
    ari = {y["id"] for y in d["tasks"]}
    for y in d["tasks"]:
        o = moto_oya[y["id"]] if y["id"] in moto_oya else kae.get(oya[y["id"]], "")
        y["oya"] = o if o in ari and o != y["id"] else ""
    ue = {y["id"]: y["oya"] for y in d["tasks"]}
    for y in d["tasks"]:                                       # 2 段まで。親にも親がいれば、いちばん上に付ける
        for _ in d["tasks"]:
            if not y["oya"] or not ue[y["oya"]] or ue[y["oya"]] == y["id"]:
                break
            y["oya"] = ue[y["oya"]]
        if y["oya"] and ue[y["oya"]]:                          # 輪になっている
            y["oya"] = ""
        ue[y["id"]] = y["oya"]
    return d
