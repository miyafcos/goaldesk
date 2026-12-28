"""整理の案を作る。画面で書いた指示と、選んだ物を AI に渡して、ゴールをまとめる・分ける・閉じる・名前を直す案にする。

  tanomu(o, zai, era)   画面からの頼み。指示 (空なら全体の見直し) を bokan.json の iu に残し、裏で 1 つずつ順に聞く

案は bokan.json の gan に入れるだけで、ゴールは変えない。反映するのは、画面で選んだ本人 (seiri.py)。
セッションの案は task_ai.py が作る。指示がセッションの事なら、続けてそちらに渡す。
過去の会話から作った案 (seirian.py の seirian.json) も、指示があればここで直す。
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import ai_yobu as AY
import yaku_bun as YB
import kiku as K
import seiri as SR
import seirian as SE
import task as TK
import task_ai as TI

MIERU = 40                                         # AI に見せる、1 つのゴールの会話の数 (新しい順)。これより多いゴールを分けるときは、会話を全部読ませて、もう一度聞く
IU_N, AN_N = 30, 80                                # 残しておく指示の数、1 回に受け取る案の数
YOMENAI = "AI の答えを読めなかった。もう一度送ると、聞き直す"

GOSEI = f"""持ち主 1 人が、いくつもの仕事を AI に任せている。仕事は「ゴール」(達成したい状態) ごとに分けてあり、ゴールの中に AI との会話が入っている。このゴールの一覧を整理する案を作る。
案を出すだけで、何も変わらない。持ち主が画面で選んだ案だけが反映される。
案の種類 k は 6 つ:
- matome: ゴール 2 つ以上を 1 つにする。moto = 無くなるゴールの番号、to = 残すゴールの番号、n = まとめたあとの名前
- namae: ゴールの名前を直す。g = 番号、n = 新しい名前
- toji: ゴールを閉じる (消えない。あとで開ける)。g = 番号
- wake: 1 つのゴールから、一部の会話を新しいゴールに分ける。g = 元のゴールの番号、n = 新しいゴールの名前、kaiwa = 移す会話の番号
- utsusu: 会話を、いまある別のゴールに移す。kaiwa = 会話の番号、to = 移す先のゴールの番号
- atarashii: まだ無いゴールを新しく作る。n = 名前、kaiwa = 入れる会話の番号 (無ければ空)
守る事:
- 番号は、下の一覧にある物だけを、そのまま書く。文の中では、番号でなくゴールの名前を書く
- matome・namae・toji では、1 つのゴールを 2 つ以上の案に入れない。1 つのゴールから 2 つ以上に分けるときは、分かれる数だけ wake を書き、同じ会話を 2 つに入れない
- wake で、「ほか N 件」と書いてあって会話が全部は見えないときは、kaiwa を空にする。あとで全部を読んで選ぶ
- r は、そう言える根拠を 30 字以内で書く。一覧に書いてある事だけを使い、推測を書かない。toji の r には、会話の名前から分かる、済んだ仕事を書く。最後に動いた日と残りの数は画面に出るので書かない
- {TI.JI}
"""
KIMARI = """- 「これからは」「いつも」「ゴールの付け方は」のように、先まで続く決まり (名前の付け方・分ける大きさ・まとめ方) は、kimari.tasu に 1 つずつ、40 字以内の文で入れる。1 回で済む事は入れない。前の決まりと食い違うとき・やめるときは、前の決まりの番号を kimari.hazusu に入れる
- 決まりが変わったら、新しい決まりに合わない名前を直す案も出す。30 件まで"""
SHIJI = f"""持ち主の指示が、いちばん優先。
- 指示に書かれた事だけを案にする。頼まれていない案を足さない
- 「ここら辺」「これ」「この 3 つ」は、画面で選んでいる物を指す。選んでいる物が無ければ、指示の言葉に合う物を一覧から探す
- 前の案を直すときは、直したあとの案を新しく書き、直す前の案の番号を kesu に入れる。指示で要らなくなった前の案も kesu に入れる。指示に関係の無い前の案は、そのまま残るので、何も書かない
{KIMARI}
- どれの事か決められないとき・当たる物が無いときは、an を空にして、kotae で 1 つだけ聞き返す
- 開いているセッションどうしをまとめる・分ける・直す順番を決める・閉じる、タスクを始める、という指示なら、seki を true にする。それはあとで別に案を作るので、kotae に書かない。その指示だけなら、an も kotae も空にする
kotae は、持ち主への返事。「2 組をまとめる案にした」のように、何をどうしたかを数を入れて 60 字以内で書く。案の中身は画面に並ぶので、並べ直さない。まだ反映はしていないので「まとめた」「直した」と書かない"""
ZENTAI = """指示は無い。一覧を全部見て、見通しがよくなる案を作り直す。
- matome: 終わりの形がほぼ同じか、片方がもう片方に入る物。確かな物だけ。6 組まで
- toji: 最後に動いてから 5 日以上たち、残りの仕事が書かれていない物。12 個まで
- namae: 名前が会話の中身と違うか、ほかのゴールと区別できないか、付け方の決まりに合わない物。10 個まで
- wake: 相手も作る物も違う仕事が混ざっている物。3 個まで
- utsusu と atarashii は出さない。kimari と kesu は空、seki は false にする
kotae は、見つけた事を、数を入れて 60 字以内で書く。toji は「閉じてよさそうなゴール」と書き、「済んだ」と言い切らない。案が無ければ「直す所は見つからなかった」と書く"""
KATACHI = """答えは JSON だけ。案の要らない欄は書かない:
{"kotae":"","seki":false,"kimari":{"tasu":[],"hazusu":[]},"kesu":[],"an":[{"k":"","g":"","moto":[],"to":"","n":"","kaiwa":[],"r":""}]}"""
KAKO = f"""持ち主 1 人が、いくつもの仕事を AI に任せている。過去の会話を仕事ごとに束ねて、「ゴール」(達成したい状態) に入れる案が並んでいる。持ち主の指示に合わせて、この案を直す。案を直すだけで、何も反映しない。
- 指示に書かれた事だけを直す。指示に関係の無い案は、そのまま残るので、何も書かない
- 「ここら辺」「これ」は、画面で選んでいる案を指す
- 直したあとの案を an に書く。k は、atarashii (新しいゴールを作る。n = 名前) か ireru (いまあるゴールに入れる。g = ゴールの番号)
- kara に、元にした案の番号を書く。元の案の会話は全部、直したあとの案に移り、元の案は消える。案をまとめるときは番号を 2 つ以上、名前だけを直すときは 1 つ書く。k が matome か namae の案は、名前だけを直せる
- 元の案から会話の一部だけを移すときは、kara を空にして、kaiwa に会話の番号を書く。残りの会話は、元の案に残る
- 要らない案は、kesu に番号を入れる。消えるのは案だけで、会話はそのまま残る
{KIMARI}
- どれの事か決められないとき・当たる物が無いときは、an を空にして、kotae で 1 つだけ聞き返す
- r は、そう言える根拠を 30 字以内で書く。{TI.JI}
kotae は、持ち主への返事。何をどうしたかを数を入れて 60 字以内で書く。まだ反映はしていないので「まとめた」「直した」と書かず、「1 つの案にした」のように書く
答えは JSON だけ: {{"kotae":"","kimari":{{"tasu":[],"hazusu":[]}},"kesu":[],"an":[{{"k":"","kara":[],"g":"","n":"","kaiwa":[],"r":""}}]}}"""


# ---------- AI に渡す文 ----------
def _hi(h: dict[str, Any], m: float) -> str:
    return time.strftime("%m/%d", time.localtime(h["base"] + m * 60))


def _mijikaku(w: Any, n: int) -> str:
    return re.sub(r"\s+", " ", str(w or "")).replace("|", "／").strip()[:n]


def _gyou(l: list[str]) -> str:
    return "\n".join(l) or "なし"


def hiraita(h: dict[str, Any]) -> dict[str, str]:
    """開いているゴール → 名前"""
    return {g["id"]: g["name"] for g in h["ki"]["goals"] if not g.get("toji")}


def an_bun(x: dict[str, Any], gn: dict[str, str]) -> str:
    """案 1 件を、AI に見せる 1 行にする"""
    na = lambda g: f"{g}「{gn.get(g or '', '')}」"
    k, n, g, ka = x["k"], x.get("n") or "", na(x.get("g")), len(x.get("kaiwa") or [])
    if k == "matome":
        return "と".join(na(y) for y in x["moto"]) + f"を{g}にまとめる。名前は「{n}」"
    return {"namae": f"{g}の名前を「{n}」にする", "toji": f"{g}を閉じる", "wake": f"{g}から会話 {ka} 件を「{n}」に分ける", "ireru": f"会話 {ka} 件を{g}に移す", "atarashii": f"「{n}」を作り、会話 {ka} 件を入れる"}[k]


def kimari_bun(b: dict[str, Any]) -> str:
    """決まりを、外すときに使う番号と一緒に見せる"""
    return "\n# いまの、ゴールの付け方の決まり (持ち主が決めた。必ず守る)\n" + _gyou([f"- {y['i']} {y['w']}" for y in TK.kimari(b) if not y.get("yame")]) + "\n- (いつも) 会話に出てくる相手・教科・学年・年度の言葉を使い、似た別の仕事と区別できる名前にする"


def mae_bun(b: dict[str, Any], x: dict[str, Any]) -> str:
    """これまでのやりとり。「さっきの」「もう少し」が通じるように渡す"""
    return "\n# これまでのやりとり\n" + _gyou([f"- 持ち主: {y['w'][:300]}\n  返事: {y['kotae']}" for y in b.get("iu") or [] if y["st"] == "dekita" and y["w"] and y["i"] != x["i"]][-4:])


def _ichiran(h: dict[str, Any], b: dict[str, Any], bu: dict[str, Any], ka: dict[str, list[dict[str, Any]]]) -> str:
    """開いているゴールの一覧。分野ごとに並べ、残りの仕事と、入っている会話の題を付ける"""
    bun = {x["g"]: y["n"] for y in b.get("bunya") or [] for x in y["l"]} | {g: n for g, n in (b.get("bute") or {}).items() if n}
    mono: dict[str, list[str]] = {}
    for x in h["ki"]["items"].values():
        if x.get("st") not in ("done", "yame"):
            mono.setdefault(x.get("g") or "", []).append(x["name"])
    kumi: dict[str, list[str]] = {}
    for g in h["ki"]["goals"]:
        i = g["id"]
        if i not in ka:
            continue
        l, ts = ka[i], (bu.get(i) or {}).get("tasks") or []
        nokori = [t["n"] for t in ts if t["st"] != "done" and not any(y["oya"] == t["id"] for y in ts)] if ts else mono.get(i, [])
        w = f"{i} | {g['name']} | 期日 {g.get('due') or 'なし'} | 会話 {len(l)} | " + (f"最後に動いた日 {_hi(h, l[0]['b'])}" if l else "動いた会話なし") + f" | 残り {len(nokori)}"
        w += ": " + "、".join(_mijikaku(n, 20) for n in nokori[:5]) if nokori else ""
        w += "\n  会話: " + " / ".join(f"{s['id']} {_mijikaku(s['t'], 28)}" for s in l[:MIERU]) + (f" / ほか {len(l) - MIERU} 件" if len(l) > MIERU else "") if l else ""
        kumi.setdefault(bun.get(i) or "分野なし", []).append(w)
    return "\n".join(f"### {n}\n" + "\n".join(l) for n, l in kumi.items())


def _eranda(h: dict[str, Any], x: dict[str, Any], mae: list[dict[str, Any]], ka: dict[str, list[dict[str, Any]]], gn: dict[str, str], dai: dict[str, dict[str, Any]]) -> str:
    """画面で選んでいる物。ゴールは、入っている会話を最初の指示まで見せる"""
    s, l = x["sel"], []
    for g in [g for g in s["g"] if g in ka]:
        l.append(f"- ゴール {g}「{gn[g]}」。入っている会話 {len(ka[g])} 件 (番号 | 最後に動いた日 | 題 | 最初の指示):")
        l += [f"    {y['id']} | {_hi(h, y['b'])} | {_mijikaku(y['t'], 40)} | {_mijikaku(next(iter(y['say']), ''), 70)}" for y in ka[g][:MIERU * 2]]
    l += [f"- セッション {i}「{_mijikaku(dai[i]['t'], 40)}」(いまのゴール: {gn.get(dai[i]['g'], '未定')})" for i in s["s"] if i in dai]
    l += [f"- 前の案 {y['i']}" for y in mae if y["i"] in s["an"]]
    return _gyou(l)


def goru_bun(h: dict[str, Any], seki: list[dict[str, Any]], x: dict[str, Any], b: dict[str, Any], bu: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """聞く文と、答えを確かめるための材料"""
    zen, gn = sorted(SE.atsumeru(h), key=lambda s: -s["b"]), hiraita(h)
    ka: dict[str, list[dict[str, Any]]] = {g: [] for g in gn}
    for s in zen:
        for g in dict.fromkeys(s["gs"]):
            if g in ka:
                ka[g].append(s)
    dai = {s["id"]: s for s in zen} | {z["id"]: {"t": z["t"], "g": z.get("g") or ""} for z in seki}
    now = (h["now"] - h["base"]) / 60
    q = [GOSEI, SHIJI if x["w"] else ZENTAI, KATACHI, f"\nいま: {TI.hm_(h)(now)}", kimari_bun(b), f"\n# 開いているゴール {len(gn)} 個 (番号 | 名前 | 期日 | 会話の数 | 最後に動いた日 | 残りの仕事)\n{_ichiran(h, b, bu, ka)}"]
    if x["w"]:
        sumi, kt = set(b.get("gsumi") or []), SR.kettei()["kaiwa"]
        ari = [y for y in TK.gan(b) if y["i"] not in sumi and {g for g in (y.get("g"), *(y.get("moto") or [])) if g} <= gn.keys()]
        mitei = [s for s in zen if s["g"] not in gn and s["id"] not in kt and s["b"] > now - 4320][:40]
        q += ["\n# いま開いているセッション\n" + _gyou([f"- {z['id']} {_mijikaku(z['t'], 36)} (ゴール: {gn.get(z.get('g') or '', '未定')})" for z in seki]),
              "\n# ゴールの決まっていない会話 (この 3 日)\n" + _gyou([f"- {s['id']} {_mijikaku(s['t'], 36)}" for s in mitei]),
              "\n# 前の案 (まだ反映していない)\n" + _gyou([f"- {y['i']}: {an_bun(y, gn)}" for y in ari]), mae_bun(b, x), f"\n# 画面で選んでいる物\n{_eranda(h, x, ari, ka, gn, dai)}", f"\n# 持ち主の指示\n{x['w']}"]
    elif sute := (b.get("gsute") or [])[-60:]:
        q.append("\n# 持ち主が見送った案 (種類とゴールの番号。同じ案をもう出さない)\n" + _gyou([f"- {y}" for y in sute]))
    return "\n".join(q), {"gn": gn, "ka": ka, "aru": dai, "zen": zen}


# ---------- 答えを確かめる ----------
def kawaru(x: dict[str, Any]) -> set[str]:
    """この案が、まとめるか、閉じるか、名前を変えるゴール。同じゴールを変える案は、一緒には出せない"""
    return {x["g"], *(x.get("moto") or [])} if x["k"] in ("matome", "toji", "namae") else set()


def ids(v: Any) -> list[str]:
    return list(dict.fromkeys(str(y) for y in v)) if isinstance(v, list) else []


def moji(v: Any, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def katachi(x: Any, m: dict[str, Any]) -> dict[str, Any] | None:
    """AI の答え 1 件を、画面と seiri.py が使う形にする。一覧に無い番号・中身の足りない物は None"""
    if not isinstance(x, dict):
        return None
    gn, k, n, r, g, to = m["gn"], x.get("k"), moji(x.get("n"), 60), moji(x.get("r"), 80), str(x.get("g") or ""), str(x.get("to") or "")
    kaiwa = [i for i in ids(x.get("kaiwa")) if i in m["aru"]]
    if k == "matome":
        zen = [y for y in ids(x.get("moto")) if y in gn]
        to = to if to in gn else zen[-1] if zen else ""
        moto = [y for y in zen if y != to]
        return {"k": k, "moto": moto, "g": to, "n": n or gn[to], "r": r} if moto else None
    if k in ("namae", "toji", "wake") and g not in gn:
        return None
    if k == "namae":
        return {"k": k, "g": g, "n": n, "r": r} if n and "".join(n.split()) != "".join(gn[g].split()) else None      # 空白だけの違いは、案にしない
    if k == "toji":
        return {"k": k, "g": g, "r": r}
    if k == "wake":
        naka = {s["id"] for s in m["ka"][g]}
        kaiwa = [i for i in kaiwa if i in naka]
        return {"k": k, "g": g, "n": n, "kaiwa": kaiwa, "mono": [], "r": r} if n and (not kaiwa or len(kaiwa) < len(naka)) else None
    if k == "utsusu":
        return {"k": "ireru", "g": to, "kaiwa": kaiwa, "r": r} if to in gn and kaiwa else None
    return {"k": k, "n": n, "kaiwa": kaiwa, "r": r} if k == "atarashii" and n else None


def kimari_kotae(r: dict[str, Any]) -> dict[str, list[str]]:
    """答えのうち、付け方の決まりの分。{tasu 足す文, hazusu 外す番号}"""
    km = r.get("kimari") if isinstance(r.get("kimari"), dict) else {}
    return {k: [w for y in ids(km.get(k)) if (w := moji(y, 80))][:6] for k in ("tasu", "hazusu")}


def _kiku(ban, tsukuru, era: K.Era) -> dict[str, Any]:
    r = AY.kiku(ban, era, tsukuru, 1200, lambda a: isinstance(a, dict) and isinstance(a.get("an"), list))
    if not isinstance(r, dict) or not isinstance(r.get("an"), list):
        raise RuntimeError(YOMENAI)
    return r


def goru(h: dict[str, Any], seki: list[dict[str, Any]], x: dict[str, Any], era: K.Era) -> dict[str, Any]:
    """ゴールの案を聞く。{kotae, seki, kimari, kesu, an}"""
    q, m = goru_bun(h, seki, x, SR.yomu_kakunin(TK.bokan_p()), SR.yomu_kakunin(TK.task_p()))
    mae, _, ato = q.partition(KATACHI)
    r = _kiku(8, lambda e: YB.bun("gosei.GOSEI", e) + mae[len(GOSEI):] + YB.bun("gosei.KATACHI", e) + ato, era)
    an: list[dict[str, Any]] = []
    go: set[str] = set()                            # もう案に入れたゴールと会話
    ka: set[str] = set()
    for y in r["an"][:AN_N]:
        z = katachi(y, m)
        if not z or kawaru(z) & go:
            continue
        if k := z.get("kaiwa"):
            z["kaiwa"] = [i for i in k if i not in ka]
            if not z["kaiwa"]:
                continue
            ka |= set(z["kaiwa"])
        go |= kawaru(z)
        an.append(z)
    out: list[dict[str, Any]] = []
    kiita: set[str] = set()
    for z in an:                                    # 分ける会話が決まっていない物は、そのゴールの会話を全部読ませて選ぶ
        if z["k"] != "wake" or z["kaiwa"]:
            out.append(z)
        elif z["g"] not in kiita:
            kiita.add(z["g"])
            na = "、".join(y["n"] for y in an if y["k"] == "wake" and y["g"] == z["g"])
            out += [{"k": "wake", "g": z["g"], **y} for y in SE.wakeru(h, z["g"], m["zen"], era.bun_kae(AY.era("kako")), f"{x['w']} (分けたあとの名前の案: {na})") or []]
    return {"kotae": moji(r.get("kotae"), 200), "seki": r.get("seki") is True, "kimari": kimari_kotae(r if x["w"] else {}), "kesu": ids(r.get("kesu")), "an": out}


# ---------- 残す ----------
def kimari_ireru(b: dict[str, Any], km: dict[str, list[str]]) -> dict[str, list[str]]:
    """決まりを足す・外す。返すのは、この指示で足した決まりと、外した決まりの番号"""
    l = TK.kimari(b)
    tasu, yame = [], [y["i"] for y in l if y["i"] in km["hazusu"] and not y.get("yame")]
    for y in l:
        if y["i"] in yame:
            y["yame"] = 1
    for w in km["tasu"]:
        if (y := next((y for y in l if y["w"] == w), None)) is None:
            l.append(y := {"i": f"k{max(int(z['i'][1:]) for z in l) + 1}", "w": w, "t": round(time.time())})
        y.pop("yame", None)
        tasu.append(y["i"])
    if tasu or yame:
        b["kimari"] = l
    return {"kimari": tasu, "yame": yame}


def ireru(b: dict[str, Any], r: dict[str, Any], x: dict[str, Any]) -> dict[str, Any]:
    """答えを bokan.json の中身 b に入れる。指示があるときは、前の案に重ねる。無いときは、前の案を全部入れ替える。返すのは、この指示に残す分"""
    mae, sumi = TK.gan(b), set(b.get("gsumi") or [])
    n = max([int(b.get("ganb") or 0), *(int(y["i"][1:]) for y in mae)])
    sute = set() if x["w"] else set(b.get("gsute") or [])
    an = [{**y, "i": f"s{n + i}", "iu": x["i"]} for i, y in enumerate((y for y in r["an"] if TK.kagi(y) not in sute), 1)]
    shin, ka = set().union(*map(kawaru, an)), {TK.kagi(y) for y in an if y["k"] != "atarashii"}
    kesu = [y["i"] for y in mae if y["i"] not in sumi and (not x["w"] or y["i"] in r["kesu"] or kawaru(y) & shin or TK.kagi(y) in ka)]
    b.update(gan=[*an, *(y for y in mae if x["w"] and y["i"] not in kesu)], ganb=n + len(an))
    b["gsumi"] = [i for i in b.get("gsumi") or [] if any(y["i"] == i for y in b["gan"])]
    return {"an": [y["i"] for y in an], "kesu": len(kesu) if x["w"] else 0, **kimari_ireru(b, r["kimari"])}


def _iu(i: str, **k: Any) -> None:
    TK.bokan(lambda b: [y.update(k) for y in b.get("iu") or [] if y["i"] == i])


# ---------- 過去の会話から作った案を直す ----------
def kako(h: dict[str, Any], x: dict[str, Any], era: K.Era) -> dict[str, Any]:
    """seirian.json の案を、指示に合わせて直す。使った案の会話は、直したあとの案に移す"""
    b, gn, dai = SR.yomu_kakunin(TK.bokan_p()), hiraita(h), {s["id"]: s["t"] for s in SE.atsumeru(h)}
    nokori = lambda a: {y["i"]: y for y in a.get("l") or [] if y["i"] not in (a.get("sumi") or [])}
    l = nokori(SE.ima())
    if not l:
        raise RuntimeError("直す案が残っていない。先に「整理案を作る」を押す")
    kai = lambda y: f" / 会話: {'、'.join(i + ' ' + _mijikaku(dai.get(i), 24) for i in y['kaiwa'][:12])}" + (f"、ほか {len(y['kaiwa']) - 12} 件" if len(y["kaiwa"]) > 12 else "") if y.get("kaiwa") else ""
    r = _kiku(9, lambda e: "\n".join([YB.bun("gosei.KAKO", e), kimari_bun(b), "\n# いまあるゴール\n" + _gyou([f"- {g} {n}" for g, n in gn.items()]), "\n# 並んでいる案\n" + _gyou([f"- {i}: [{y['k']}] {an_bun(y, gn)}{kai(y)}" for i, y in l.items()]),
                         mae_bun(b, x), "\n# 画面で選んでいる案\n" + ("、".join(i for i in x["sel"]["kako"] if i in l) or "なし"), f"\n# 持ち主の指示\n{x['w']}"]), era)
    shin: list[str] = []
    kesu: set[str] = set()

    def f(a: dict[str, Any]) -> None:               # 聞いている間に画面で反映・見送りした案には触らない
        l, zen = nokori(a), [y for y in a.get("l") or []]
        n, tsukau, an = max(int(y["i"][1:]) for y in zen), set(), []
        kesu.update(i for i in ids(r.get("kesu")) if i in l)
        for y in r["an"][:AN_N]:
            if not isinstance(y, dict):
                continue
            k, g, na, kara = y.get("k"), str(y.get("g") or ""), moji(y.get("n"), 60), [l[i] for i in ids(y.get("kara")) if i in l and i not in kesu]
            if k in ("matome", "namae"):            # 名前だけを直す
                z = {**kara[0], "n": na} if kara and kara[0]["k"] == k and na else None
            else:
                ka = [i for i in dict.fromkeys([*(i for w in kara for i in w.get("kaiwa") or []), *(i for i in ids(y.get("kaiwa")) if i in dai)]) if i not in tsukau]
                z = {"k": k, **({"n": na, "toji": int(bool(kara) and all(w.get("toji") for w in kara))} if k == "atarashii" else {"g": g}), "kaiwa": ka} if ka and (na if k == "atarashii" else k == "ireru" and g in gn) else None
                tsukau |= set(ka) if z else set()
            if z:
                n += 1
                kesu.update(w["i"] for w in kara)
                shin.append(f"a{n}")
                an.append({**z, "i": f"a{n}", "r": moji(y.get("r"), 60), "iu": x["i"]})
        nokoru = [{**y, "kaiwa": [i for i in y["kaiwa"] if i not in tsukau]} if y["i"] in l and y["k"] in ("ireru", "atarashii") else y for y in zen if y["i"] not in kesu]
        kesu.update(y["i"] for y in nokoru if y["k"] in ("ireru", "atarashii") and not y["kaiwa"])
        a["l"] = [*an, *(y for y in nokoru if y["i"] not in kesu)]
    SE.naosu(f)
    return {"kotae": moji(r.get("kotae"), 200), "kimari": kimari_kotae(r), "an": shin, "kesu": len(kesu)}


# ---------- 順に片付ける ----------
def _hiro(f: Future[Any] | None) -> Any:
    """並べて聞いた物のうち 1 つがだめでも、ほかは使う"""
    try:
        return f and f.result()
    except Exception as e:  # noqa: BLE001
        print("整理の案の 1 つを作れなかった", repr(e)[:300], flush=True)
        return e


def hitotsu(z: TI.Zai, x: dict[str, Any]) -> dict[str, Any]:
    """指示 1 つに答える。ゴールの案は、セッションの案を待たずに画面に出す"""
    era = AY.era(x.get("yaku") or ("kako" if x.get("doko") == "kako" else "seiri"), x["era"])
    k: dict[str, Any] = {}
    if x["doko"] == "kako":
        r = kako(z[0], x, era)
        TK.bokan(lambda b: k.update(kimari_ireru(b, r["kimari"])))
        return {**k, "st": "dekita", "an": r["an"], "kesu": r["kesu"], "kotae": r["kotae"] or "直す案は見つからなかった。"}
    s1 = x["sel"]
    san = bool(x["w"] and s1["san"] and not s1["g"] and not s1["an"])        # セッションの案を選んで直すときは、ゴールの事は聞かない
    with ThreadPoolExecutor(2) as ex:
        go = None if san else ex.submit(goru, z[0], z[1], x, era)
        se = ex.submit(TI.sesshon, z, era, x) if san or not x["w"] or s1["s"] else None      # セッションの事だと分かっていれば、待たずに一緒に聞く
        r = _hiro(go)
        if isinstance(r, dict):
            TK.bokan(lambda b: k.update(ireru(b, r, x)))
            if r["seki"] and not se:
                se = ex.submit(TI.sesshon, z, era, x)
            if se:
                _iu(x["i"], **k, dan="seki")
        s = _hiro(se)
    if not x["w"]:
        TI.ichinichi(z, era)
    dame = [y for y in (r, s) if isinstance(y, Exception)]
    if dame and len(dame) == sum(y is not None for y in (r, s)):
        raise RuntimeError(str(dame[0]) if isinstance(dame[0], RuntimeError) else YOMENAI)
    w = ["ゴールの案は作れなかった" if isinstance(r, Exception) else r["kotae"] if r else "", "セッションの案は作れなかった" if isinstance(s, Exception) else s or ""]
    return {**k, "st": "dekita", "kotae": "\n".join(y if y.endswith(("。", "？", "?")) else y + "。" for y in w if y) or "当たる物が見つからなかった。ゴールかセッションの名前を書いて送ると、作り直す。"}


def mawasu(zai: Callable[[], TI.Zai]) -> None:
    """届いた指示を、古い順に 1 つずつ片付ける。聞いている間に届いた物も、続けて聞く"""
    try:
        while True:
            with TK.JOU:
                x = next((y for y in SR.yomu_kakunin(TK.bokan_p()).get("iu") or [] if y["st"] == "machi"), None)
                if x is None:
                    return _owari()                 # 同じ JOU の中で終わりにする。間を空けると、いま届いた指示を誰も拾わない
                _iu(x["i"], st="yomi", hajime=round(time.time()))
            try:
                k = hitotsu(zai(), x)
            except Exception as e:  # noqa: BLE001  裏で動くので、理由を画面に渡して次へ進む
                print("整理の案を作れなかった", repr(e)[:300], flush=True)
                k = {"st": "dame", "kotae": str(e)[:120] if isinstance(e, RuntimeError) else "途中で止まった。もう一度送ると、作り直す"}
            _iu(x["i"], **k, ato=round(time.time()))
    except (OSError, ValueError) as e:              # 記録のファイルを読み書きできない
        print("整理の指示を続けられない", repr(e)[:300], flush=True)
        _owari()


def _owari() -> None:
    with TK.JOU:
        TK.YOMI.pop("", None)
        TK.V["v"] += 1


def tanomu(o: dict[str, Any], zai: Callable[[], TI.Zai], era: K.Era) -> dict[str, Any]:
    """画面からの頼み。iu = 指示の文 (空なら、全体を見て作り直す)、sel = 選んでいる {g ゴール, s セッション, an ゴールの案, san セッションの案, kako 過去の会話から作った案}、
    doko = "kako" なら、過去の会話から作った案を直す"""
    w, s = str(o.get("iu") or "").strip()[:2000], o.get("sel") if isinstance(o.get("sel"), dict) else {}
    sel = {k: [y[:400] for y in ids(s.get(k))][:200] for k in ("g", "s", "an", "san", "kako")}
    x = {"i": re.sub(r"\W", "", str(o.get("i") or ""))[:12] or secrets.token_hex(4), "w": w, "sel": sel, "doko": "kako" if o.get("doko") == "kako" else "", "yaku": "kako" if o.get("doko") == "kako" else "seiri", "era": list(era), "t": round(time.time()), "st": "machi", "kotae": ""}

    def f(b: dict[str, Any]) -> None:
        l = b.get("iu") or []
        if not any(y["i"] == x["i"] for y in l):    # 返事が切れると、同じ頼みがもう一度届く
            b["iu"] = [*l, x][-IU_N:]
    with TK.JOU:
        hajimete = "" not in TK.YOMI
        if not w and (x["doko"] or not hajimete):
            return {"ok": False, "w": "指示が書かれていない" if x["doko"] else "いま、案を作っている途中"}
        TK.YOMI.setdefault("", time.time())
        try:
            r = TK.bokan(f)
        except (OSError, ValueError) as e:
            print("整理の指示を残せない", repr(e), flush=True)
            if hajimete:
                TK.YOMI.pop("", None)
            return {"ok": False, "w": "指示を残せなかった。もう一度送る"}
        if hajimete:
            threading.Thread(target=mawasu, args=(zai,), daemon=True).start()
    return {**r, "w": "AI が案を作り始めた"}
