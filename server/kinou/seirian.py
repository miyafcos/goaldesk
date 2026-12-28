"""過去の会話から、ゴールの整理案を作る。本人が画面のボタンを押したときだけ動く。

1. ゴールの決まっていない会話を 90 件ずつ読ませ、仕事ごとに束ねる
2. 束どうしを合わせて、「いまのゴールに入れる」「新しいゴール」「もう済んだ仕事」にする。いまのゴールの、まとめる・閉じる・名前の案も出す
3. 会話が 30 件以上あるゴールは、分け方も聞く

案は data/seirian.json に入れるだけ。反映するのは、画面で選んで決めた本人 (seiri.py)。本人がすでに決めた会話には触らない。
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

if __name__ == "__main__":  # 単独起動でも、指示文とタスクが使う kotoba を読めるようにする
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ai_yobu as AY
import yaku_bun as YB
import seiri as SR
import task as TK
from kiku import KITEI, Era

HABA = {"30": 30, "90": 90, "0": 0}                 # さかのぼる日数。0 = 残っている全部
JI = {"Claude|claude-opus-5-6|high": 13.1}          # 聞く 1 回あたりの秒。画面の「約 N 分」に使う。作るたびに、整理案のファイルの ji に実際の値が入る
KUMI, HEIRETSU, OOI = 90, 3, 30                     # 1 回に読ませる会話、同時に聞く数、分け方も聞くゴールの会話の数
TAMESHI = re.compile(r"ツールは(?:使わない|一切)|ask_?user_?question|とだけ(?:返|答)|だけ(?:を)?(?:返|答え)|返事は「[^」]*」だけ|^(?:はい|テスト|PING)$", re.I)
JOU = threading.RLock()                             # 整理案のファイルを読んで書くのは、1 つずつ
NAMAE = "〔ゴールの付け方〕"                          # 聞くときに、本人が決めた付け方 (task.py の tsukekata) を入れる
TABA = f"""あなたは、AI に任せた仕事を整理する係。会話の一覧を読み、同じ仕事の会話を 1 つの束にする。
- 1 つの束は、同じ成果物か同じ案件に向かう会話。題の言葉が似ているだけでは束ねない。迷う会話は入れない
- いまのゴールの仕事そのものなら、g にそのゴールの番号を入れる。合う物が無ければ g は空
- 1 回で終わった調べ物・確認・設定の会話は、どの束にも入れない (答えに書かない)
- {NAMAE}
答えは JSON の配列だけ。1 件は {{"g":"","n":"束の名前","ids":["会話の番号"]}}"""
AWASE = f"""あなたは、AI に任せた仕事を整理する係。「束」は、同じ仕事の会話を集めた物で、期間ごとに分けて作ったので、同じ仕事の束がいくつもある。合わせて、ゴールの整理案にする。
- ireru: 束を、いまあるゴールに入れる
- atarashii: 束 (いくつかを合わせてよい) から、新しいゴールを作る。会話が 2 件以上ある物だけ。owari は、最後の会話が 30 日より前か、もう納品・完了している仕事なら true
- matome: いまあるゴールのうち、同じ仕事の 2 つ以上を 1 つにする。確かな物だけ
- toji: いまあるゴールのうち、もう終わっている物を閉じる。残っている成果物が 0 で、最後の会話が 14 日より前の物だけ
- namae: いまあるゴールの名前が、中身と違うか、ほかと区別できないときだけ直す
同じ束を 2 回使わない。使わない束は書かない。
{NAMAE}
理由 r は 30 字以内で、何を見てそう決めたかを会話の中身で書く。
答えは JSON だけ: {{"ireru":[{{"g":"","kara":["束の番号"],"r":""}}],"atarashii":[{{"n":"","kara":["束の番号"],"owari":false,"r":""}}],"matome":[{{"moto":["ゴールの番号"],"to":"残すゴールの番号","n":"","r":""}}],"toji":[{{"g":"","r":""}}],"namae":[{{"g":"","n":"","r":""}}]}}"""
WAKE = f"""あなたは、AI に任せた仕事を整理する係。1 つのゴールに、別々の仕事が混ざっていないかを見る。
- 先方・成果物・終わりの時期が違い、別々に進む仕事が混ざっているときだけ、分ける案を出す。多くても 3 つ。1 つの仕事なら空の配列を答える
- 分ける案には、新しいゴールに移す会話と成果物の番号を全部書く。元のゴールに残す物は書かない
- {NAMAE}
答えは JSON の配列だけ。1 件は {{"n":"新しいゴールの名前","kaiwa":["会話の番号"],"mono":["成果物の番号"],"r":"30 字以内の理由"}}"""


def _bun(w: str, iu: str) -> str:
    """AI に渡す文の頭。ゴールの付け方と、画面で書いた指示を入れる"""
    return w.replace(NAMAE, TK.tsukekata()) + (f"\n\n持ち主の指示。上に書いた事より優先する: {iu}" if iu.strip() else "")


def _hi(o: dict[str, Any], m: float) -> str:
    return dt.datetime.fromtimestamp(o["base"] + m * 60).strftime("%Y-%m-%d")


def atsumeru(o: dict[str, Any]) -> list[dict[str, Any]]:
    """いまのログと、12/8 より前の会話を、同じ形にそろえる。試しの会話は外す"""
    r = [{"id": s["id"], "t": s["t"], "b": s["b"], "say": [x[1] for x in s["say"] if x[1]], "g": s["g"]} for s in o["kaiwa"]]
    k = SR.kumu(SR.MOTO, SR.kettei())
    r += [{"id": x[0], "t": x[1], "b": x[5], "say": [y[1] for y in x[8]], "g": k["kaiwa"].get(x[0], x[2])} for x in SR.kako()]
    for x in r:                                     # 2 つ以上のゴールに入っている会話は、どのゴールでも数える
        x["gs"] = k["gs"].get(x["id"]) or [x["g"]]
    return [x for x in r if x["say"] and not x["t"].startswith("試し") and not TAMESHI.search(x["say"][0][:160])]


def _gyou(o: dict[str, Any], s: dict[str, Any], n: int = 150) -> str:
    w = [re.sub(r"\s+", " ", x) for x in s["say"]]
    ato = f" … {w[-1][:80]}" if len(w) > 1 else ""
    return f"{s['id']} | {_hi(o, s['b'])} | 指示 {len(w)} | {s['t'][:40]} | {w[0][:n]}{ato}"


def _goals(o: dict[str, Any], l: list[dict[str, Any]]) -> str:
    """いまのゴールの一覧。残っている成果物と、最後の会話の日を付ける"""
    st = {k: x for k, x in o["ki"]["items"].items()}
    r = []
    for g in o["ki"]["goals"]:
        if g.get("toji"):
            continue
        ka = [s for s in l if g["id"] in s["gs"]]
        mo = [x for x in st.values() if x.get("g") == g["id"]]
        nokori = [x["name"] for x in mo if x.get("st") not in ("done", "yame")]
        r.append(f"{g['id']} | {g['name']} | 会話 {len(ka)} | 最後 {_hi(o, max((s['b'] for s in ka), default=0))} | 残っている成果物 {len(nokori)}: {'、'.join(nokori[:5])} | 例: {'、'.join(s['t'][:22] for s in ka[-3:])}")
    return "\n".join(r)


def wakeru(o: dict[str, Any], g: str, l: list[dict[str, Any]] | None = None, era: Era = KITEI, iu: str = "") -> list[dict[str, Any]] | None:
    """1 つのゴールの分け方。聞けなければ None"""
    ka = [s for s in (l or atsumeru(o)) if g in s["gs"]]
    mo = {k: x for k, x in o["ki"]["items"].items() if x.get("g") == g}
    na = next((x["name"] for x in o["ki"]["goals"] if x["id"] == g), "")
    r = AY.kiku(10, era, lambda e: f"{_bun(YB.bun('seirian.WAKE', e), iu)}\n\nゴール: {na}\n\n成果物:\n" + "\n".join(f"{k} | {x['name']} | {x.get('st')}" for k, x in mo.items()) + "\n\n会話:\n" + "\n".join(_gyou(o, s, 110) for s in ka),
                900, lambda a: isinstance(a, list))
    if not isinstance(r, list):
        return None
    ki, out = {s["id"] for s in ka}, []
    for x in r[:3]:
        y = {"n": str(x.get("n") or "")[:60], "kaiwa": [i for i in x.get("kaiwa") or [] if i in ki], "mono": [i for i in x.get("mono") or [] if i in mo], "r": str(x.get("r") or "")[:60]}
        if y["n"] and y["kaiwa"] + y["mono"] and len(y["kaiwa"]) < len(ka):
            out.append(y)
            ki -= set(y["kaiwa"])
            for i in y["mono"]:
                mo.pop(i, None)
    return out


def _taba(o: dict[str, Any], l: list[dict[str, Any]], goals: str, sumi: Any, era: Era, iu: str) -> list[dict[str, Any]]:
    aru, gi, mita, out = {s["id"]: s for s in l}, {g["id"] for g in o["ki"]["goals"]}, set(), []
    r = AY.kiku(11, era, lambda e: f"{_bun(YB.bun('seirian.TABA', e), iu)}\n\nいまのゴール:\n{goals}\n\n会話 (番号 | 最後の日 | 指示の数 | 題 | 最初の指示 … 最後の指示):\n" + "\n".join(_gyou(o, s) for s in l),
                900, lambda a: isinstance(a, list))
    for x in r if isinstance(r, list) else []:
        i = [y for y in dict.fromkeys(x.get("ids") or []) if y in aru and y not in mita] if isinstance(x, dict) else []
        if i:
            mita.update(i)
            out.append({"g": x.get("g") if x.get("g") in gi else "", "n": str(x.get("n") or "")[:60], "ids": i, "a": min(aru[y]["b"] for y in i), "b": max(aru[y]["b"] for y in i), "rei": [aru[y]["t"][:24] for y in i[-3:]]})
    sumi(r is not None)
    return out


def _awase(o: dict[str, Any], tb: list[dict[str, Any]], goals: str, era: Era, iu: str) -> dict[str, Any]:
    w = "\n".join(f"k{n} | {x['g'] or '-'} | {x['n']} | 会話 {len(x['ids'])} | {_hi(o, x['a'])} 〜 {_hi(o, x['b'])} | 例: {'、'.join(x['rei'])}" for n, x in enumerate(tb))
    r = AY.kiku(12, era, lambda e: f"{_bun(YB.bun('seirian.AWASE', e), iu)}\n\n今日: {_hi(o, (o['now'] - o['base']) / 60)}\n\nいまのゴール:\n{goals}\n\n束 (番号 | 合いそうなゴール | 名前 | 会話の数 | 期間 | 会話の題の例):\n{w}",
                1200, lambda a: isinstance(a, dict))
    return r if isinstance(r, dict) else {}


def tsukuru(o: dict[str, Any], haba: str, shirase: Any, era: Era = KITEI, iu: str = "") -> list[dict[str, Any]]:
    """整理案の一覧。shirase(済んだ数, 全部の数) で進みを知らせる。iu = 画面で書いた指示"""
    zen, kt = atsumeru(o), SR.kettei()["kaiwa"]
    gi = {g["id"]: g for g in o["ki"]["goals"]}
    d = HABA[haba]
    kara = (o["now"] - o["base"]) / 60 - d * 1440 if d else -1e9
    l = sorted((s for s in zen if s["g"] not in gi and s["id"] not in kt and s["b"] >= kara), key=lambda s: s["b"])
    goals = _goals(o, zen)
    kazu = defaultdict(int)
    for s in zen:
        for g in s["gs"]:
            kazu[g] += 1
    ooi = [g for g in gi if kazu[g] >= OOI and not gi[g].get("toji")]
    kumi = [l[i:i + KUMI] for i in range(0, len(l), KUMI)]
    n, m, dame = [0], len(kumi) + len(ooi) + 1, [0]

    def sumi(ok: bool = True) -> None:
        with JOU:
            n[0] += 1
            dame[0] += not ok
            shirase(n[0], m)
    shirase(0, m)

    def wake(g: str) -> tuple[str, list[dict[str, Any]]]:
        r = wakeru(o, g, zen, era, iu)
        sumi(r is not None)
        return g, r or []
    with ThreadPoolExecutor(HEIRETSU) as ex:
        w = [ex.submit(wake, g) for g in ooi]
        tb = [x for y in ex.map(lambda k: _taba(o, k, goals, sumi, era, iu), kumi) for x in y]
        wk = [x.result() for x in w]
    if kumi and dame[0] > len(kumi) // 2:
        raise RuntimeError("AI が答えを返さなかった")
    tb.sort(key=lambda x: x["b"])
    # ponytail: 束が 260 を超えたら、時期で区切って合わせる。区切りをまたぐ同じ仕事は 2 つのゴールになるので、多ければ、ここで名前の近い物を合わせる
    ka = [tb[i:i + 260] for i in range(0, len(tb), 260)]
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(3) as ex:
        for t, r in zip(ka, ex.map(lambda t: _awase(o, t, goals, era, iu), ka)):
            out += _katachi(r, t, gi, len(out))
    out += [{"k": "wake", "g": g, **x} for g, y in wk for x in y]
    mita: set[str] = set()                          # 同じ会話を 2 つの案に入れない
    for x in out:
        if x["k"] in ("ireru", "atarashii"):
            x["kaiwa"] = [i for i in x["kaiwa"] if i not in mita and not mita.add(i)]  # type: ignore[func-returns-value]
    out = [x for x in out if x["k"] not in ("ireru", "atarashii") or x["kaiwa"]]
    for i, x in enumerate(out):
        x["i"] = f"a{i}"
    sumi()
    return out


def _katachi(r: dict[str, Any], tb: list[dict[str, Any]], gi: dict[str, Any], hajime: int) -> list[dict[str, Any]]:
    """AI の答えを、画面と seiri.py が使う形にする。一覧に無い番号・同じ束の 2 回目は捨てる"""
    tsukatta: set[int] = set()

    def kara(x: dict[str, Any]) -> list[str]:
        k = []
        for y in x.get("kara") or []:
            j = int(str(y)[1:]) if re.fullmatch(r"k\d+", str(y)) else -1
            if 0 <= j < len(tb) and j not in tsukatta:
                tsukatta.add(j)
                k += tb[j]["ids"]
        return k
    ikiru = {g for g, x in gi.items() if not x.get("toji")}
    out = []
    na = lambda x: " ".join(str(x.get("n") or "").split())[:60]
    ru = lambda x: str(x.get("r") or "")[:60]
    for x in r.get("ireru") or []:
        if x.get("g") in ikiru and (k := kara(x)):
            out.append({"k": "ireru", "g": x["g"], "kaiwa": k, "r": ru(x)})
    for x in r.get("atarashii") or []:
        if na(x) and len(k := kara(x)) > 1:
            out.append({"k": "atarashii", "n": na(x), "kaiwa": k, "toji": int(bool(x.get("owari"))), "r": ru(x)})
    if hajime:                                      # いまのゴールへの案は、いちばん古い区切りの 1 回だけ採る
        return out
    for x in r.get("matome") or []:
        mo = [g for g in x.get("moto") or [] if g in ikiru and g != x.get("to")]
        if mo and x.get("to") in ikiru:
            out.append({"k": "matome", "moto": mo, "g": x["to"], "n": na(x) or gi[x["to"]]["name"], "n0": gi[x["to"]]["name"], "r": ru(x)})      # n0 = 作ったときの、まとめる先の名前。n と同じなら、名前は変えない
    out += [{"k": "toji", "g": x["g"], "r": ru(x)} for x in r.get("toji") or [] if x.get("g") in ikiru]
    out += [{"k": "namae", "g": x["g"], "n": na(x), "r": ru(x)} for x in r.get("namae") or [] if x.get("g") in ikiru and na(x) and na(x) != gi[x["g"]]["name"]]
    return out


# ---------- 画面からの頼み ----------
def ima() -> dict[str, Any]:
    a = SR.yomu(SR.SEIRI_P)
    a["ji"] = {**JI, **(a.get("ji") or {})}
    if a.get("st") == "yomi" and not HASHIRI.locked():        # 作っている途中で、サーバーが閉じた
        a.update(st="dame", w="途中で止まった。もう一度押すと、最初から作る")
    return a


HASHIRI = threading.Lock()


def naosu(f: Callable[[dict[str, Any]], object], shoki: bool = False) -> dict[str, Any]:
    """整理案のファイルを読み、f で書き換えて残す。進み具合・見送り・でき上がりが重なっても、どれも失わない。
    読めないときは書かない (空とみなして書くと、案と見送りが全部消える)。shoki = ファイルが無ければ、空から始めてよい"""
    with JOU:
        if not shoki and not SR.SEIRI_P.exists():
            raise FileNotFoundError(SR.SEIRI_P)
        a = SR.yomu_kakunin(SR.SEIRI_P)
        f(a)
        SR.nokosu(SR.SEIRI_P, a)
        return a


def hajimeru(o: dict[str, Any], haba: str, era: Era = KITEI, iu: str = "") -> dict[str, Any]:
    if haba not in HABA:
        return {"ok": False, "w": "期間の形が違う"}
    if not HASHIRI.acquire(blocking=False):
        return {"ok": False, "w": "いま、AI が読んでいる途中"}

    def owari(**k: Any) -> None:
        try:
            naosu(lambda a: a.update(k))
        finally:
            HASHIRI.release()

    def susumi(n: int, m: int) -> None:
        with contextlib.suppress(OSError, ValueError):      # 進み具合を残せなくても、案は作り続ける
            naosu(lambda a: a.update(n=n, m=m))

    def yaru() -> None:
        k: dict[str, Any] = {"st": "dame", "w": "整理案を作れなかった"}
        try:
            t0 = time.time()
            l = tsukuru(o, haba, susumi, era, iu)
            k = {"st": "dekita", "l": l, "sumi": [], "ato": round(time.time())}
            a = SR.yomu(SR.SEIRI_P)
            if a.get("m"):
                k["ji"] = {**(a.get("ji") or {}), "|".join(era): round((time.time() - t0) / a["m"], 1)}
        except Exception as e:  # noqa: BLE001  裏で動くので、理由を画面に渡して終える
            print("整理案を作れなかった", repr(e), flush=True)
            if isinstance(e, RuntimeError):
                k["w"] = str(e)[:200]
        finally:
            owari(**k)
    try:
        a = naosu(lambda a: (a.setdefault("l", []), a.setdefault("sumi", []), a.pop("w", None), a.update(st="yomi", haba=haba, iu=iu, t=round(time.time()), n=0, m=0)), shoki=True)
        threading.Thread(target=yaru, daemon=True).start()
    except (OSError, RuntimeError, ValueError):
        HASHIRI.release()
        return {"ok": False, "w": "始められなかった。もう一度押してほしい"}
    return {"ok": True, "w": "", "a": {**a, "ji": {**JI, **(a.get("ji") or {})}}}


def _sumi(l: list[Any], t: Any, f: Callable[[list[str], list[str]], list[str]]) -> dict[str, Any]:
    """t = 画面が見ていた案のでき上がった時刻。作り直したあとなら、同じ番号でも別の案なので、変えない"""
    def yaru(a: dict[str, Any]) -> None:
        if t is None or t == a.get("ato"):
            a["sumi"] = f(a.get("sumi") or [], [str(x) for x in l])
    return {"ok": True, "w": "", "a": naosu(yaru)}


def kesu(l: list[Any], t: Any = None) -> dict[str, Any]:
    """反映した案・見送った案を、一覧から外す。元に戻せるように、番号だけを足す"""
    return _sumi(l, t, lambda s, l: list(dict.fromkeys([*s, *l])))


def modosu(l: list[Any], t: Any = None) -> dict[str, Any]:
    return _sumi(l, t, lambda s, l: [x for x in s if x not in l])


if __name__ == "__main__":                          # 画面を使わずに試す: seirian.py 30 Claude claude-opus-5-6 high
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:8997/moto/api/hajime", timeout=60) as r0:
        o0 = json.load(r0)
    SR.kasaneru(o0, True)
    t0 = time.time()
    r1 = tsukuru(o0, sys.argv[1] if len(sys.argv) > 1 else "30", lambda n, m: print(n, m, round(time.time() - t0), flush=True), tuple(sys.argv[2:5]) if len(sys.argv) > 4 else KITEI)      # type: ignore[arg-type]
    Path("seirian_tameshi.json").write_text(json.dumps(r1, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(r1), "案", round(time.time() - t0), "秒")
