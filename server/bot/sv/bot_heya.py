"""グループの設定と、話ごとに bot が読む会話。AI も HTTP も呼ばない。"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from .bot_dai import Dai, Obj, bango, jidai
from .bot_kao import kao_ok

RAN = {"na", "kao", "me", "men", "kotaeru", "kai"}
KOTAERU = ("erabu", "zen", "yobu")
KAI = (0, 3, 6, 10)
MEN = 8
ZENIN = re.compile(r"[@＠](?:全員|みんな)")
MEERU = re.compile(r"[0-9A-Za-z._%+-]+@[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)+")
OKU = 12000     # 1 回に AI へ渡す「作った物」の字数の上限


def _bun(x: Any, na: str, n: int, kara: bool = False) -> str:
    if type(x) is not str or len(x) > n or not kara and not x.strip():
        raise ValueError(f"{na}は {n} 字以内で書いてほしい")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffd]", x):
        raise ValueError(f"{na}に使えない文字がある")
    return x.strip()


def web(bot: Obj) -> bool:
    return any(m["id"] == "web" and m["v"] in ("mai", "yobu") for s in bot["shigoto"] for m in s["miru"])


def _men(men: Any, dai: Dai, mae: list[str]) -> list[str]:
    if type(men) is not list or not 1 <= len(men) <= MEN or len(set(map(str, men))) != len(men):
        raise ValueError(f"メンバーは 1〜{MEN} 体で選んでほしい")
    for b in men:       # 前からいる bot は見ない。アーカイブした bot が残っていても、ほかのメンバーを替えられる
        if b not in mae and web(dai.bot(b)):
            raise ValueError("ウェブを見る bot は、グループに入れられない。手元の中身が検索の言葉に混ざる")
    return list(men)


def mijikai(na: str) -> str:
    return re.sub(r"\s*bot$", "", na, flags=re.I)


def jidou_na(nas: list[str]) -> str:
    """書かなければ、メンバーの名前。入らない分は、言葉の途中で切らずに数で出す (画面の bot_gurupu.js と同じ)。"""
    l = [mijikai(x) for x in nas]
    for n in range(len(l), 0, -1):
        w = "・".join(l[:n]) + (f" ほか {len(l) - n} 体" if n < len(l) else "")
        if len(w) <= 16:
            return w
    return l[0][:24]


def naosu(dai: Dai, mae: Obj, to: Any, ne: Path | None = None) -> Obj:
    """変える欄だけを確かめて重ねる。"""
    if type(to) is not dict or not to or not to.keys() <= RAN:
        raise ValueError("グループに、ここでは変えられない項目がある")
    out = deepcopy(mae)
    if "men" in to:
        out["men"] = _men(to["men"], dai, mae["men"])
    if "na" in to:
        out["na"] = _bun(to["na"], "グループの名前", 24, kara=True)
        if len(out["na"].splitlines()) > 1:
            raise ValueError("名前は 1 行で書いてほしい")
    if not out["na"]:
        out["na"] = jidou_na([dai.bot(b, True)["na"] for b in out["men"]])
    if "kao" in to:
        out["kao"] = kao_ok(to["kao"], ne)
    if "me" in to:
        out["me"] = _bun(to["me"], "グループの決まり", 1000, kara=True)
    if "kai" in to:
        if type(to["kai"]) is not int or to["kai"] not in KAI:
            raise ValueError("bot どうしのやりとりの回数を選び直してほしい")
        out["kai"] = to["kai"]
    if "kotaeru" in to:
        if to["kotaeru"] not in KOTAERU and to["kotaeru"] not in out["men"]:
            raise ValueError("だれが答えるかを選び直してほしい")
        out["kotaeru"] = to["kotaeru"]
    if out["kotaeru"] not in KOTAERU and out["kotaeru"] not in out["men"]:
        out["kotaeru"] = "erabu"    # 答える bot をメンバーから外した
    return out


def tsukuru(dai: Dai, d: Any, ne: Path | None = None) -> Obj:
    if type(d) is not dict or "men" not in d:
        raise ValueError("メンバーを選んでほしい")
    x = naosu(dai, {"na": "", "kao": "", "me": "", "men": [], "kotaeru": "erabu", "kai": 6}, d, ne)
    return {"id": bango()[:12], **x, "oboe": [], "archive": None, "tsukutta": jidai()}


def yobareta(w: str, men: list[Obj], hoka: list[Obj] | None = None) -> tuple[list[str], bool]:
    """文で呼ばれた bot を、書いてある順に返す。全員なら 2 つ目が True。hoka は、いまここで答えられない bot。

    @ で呼んだ相手が決まらないときは、本文にある名前で補わない。違う bot が動く。
    """
    def sagasu(mae: str, l: list[Obj]) -> tuple[list[str], str]:
        # 長い名前から見て、当たった所は消す。「空き bot」と「空き容量 bot」を取り違えない。
        nokori, hit = w, []
        for na in sorted({b["na"].lower(): b["na"] for b in l}.values(), key=lambda x: (-len(x), x)):
            pat = re.compile(mae + re.escape(na), re.I)
            if not (doko := [m.start() for m in pat.finditer(nokori)]):
                continue
            nokori = pat.sub(lambda m: "\0" * len(m[0]), nokori)
            aru = [b["id"] for b in men if b["na"].lower() == na.lower()]
            if len(aru) == 1:
                hit += [(i, aru[0]) for i in doko]
            elif mae:
                raise ValueError(f"「{na}」という名前の bot が {len(aru)} 体いる。どちらかの名前を変えてほしい" if aru else
                                 f"「{na}」は、いまこのグループで答えられない")
        return list(dict.fromkeys(b for _, b in sorted(hit))), nokori

    l, nokori = sagasu("[@＠]", [*men, *(hoka or [])])
    nokori = MEERU.sub("\0", nokori)      # メールアドレスの @ は数えない。前後の字がつながらないように 1 字残す。「記録 bot@だれか」の @ は数える
    if ZENIN.search(nokori):
        return [], True
    if l or re.search(r"[@＠][^\s@＠]", nokori):
        return l, False
    return sagasu("", [*men, *(hoka or [])])[0], False


def wa(log: list[Obj], oya: str) -> list[Obj]:
    return [x for x in log if x["id"] == oya or x.get("oya") == oya]


def aru(x: Obj) -> bool:
    """外した区切りは、記録には残るが、どこにも出さない。"""
    return x.get("kiri") != 0


def _kiri(log: list[Obj]) -> int:
    return next((i + 1 for i in range(len(log) - 1, -1, -1) if log[i].get("kiri")), 0)


def sure(log: list[Obj], row: Obj, heya: bool = False) -> str:
    """その行への答えを入れる話。最後の区切りより前の行なら、いまの話に混ぜず、その行のスレッドにする。"""
    return row.get("oya") or (row["id"] if heya or any(x["id"] == row["id"] for x in log[:_kiri(log)]) else "")


def kako(log: list[Obj], oya: str, *, bot: bool, shigoto: str | None = None) -> list[Obj]:
    """bot に読ませる行。bot とのトークは最後の区切りより後、スレッドとグループの話はその中だけ。

    shigoto は、仕事を動かす回。その仕事の前の 3 回の結果と、区切りより後の会話を読む。
    """
    if oya:
        l = wa(log, oya)
        atama = l[:1]
        if bot and l and not l[0].get("jibun"):     # bot の返事から始めたスレッドは、頼んだ文が無いと通じない
            atama = [*(x for x in log if x["id"] in l[0].get("tazu", [])), *atama]
        return [*atama, *(l[1:] if len(l) <= 25 else l[-23:])]
    i = _kiri(log)
    l = [x for x in log[i:] if not x.get("oya") and "kiri" not in x]
    if shigoto is None:
        return l[-20:]
    mae = [x for x in log if x.get("k") in ("ugokasu", "kotae") and x.get("shigoto") == shigoto and x.get("owari") != "tobashi"][-3:]
    l = l[-(12 - len(mae)):]
    return [*(x for x in mae if x not in l), *l]


def bunki_mae(log: list[Obj], oya: str, na: str) -> list[Obj]:
    """個別トークで、元の発言を書いた時点で既に答えのあった往復だけを引用する。"""
    pos = next((i for i in range(len(log) - 1, -1, -1) if log[i]["id"] == oya), -1)
    if pos < 1:
        return []
    moto = log[pos]
    if moto.get("oya") or "kiri" in moto or moto.get("shigoto") or not moto.get("jibun") and moto.get("k") != "tanomu":
        return []

    # 親の発言と、それへの頼みは「この話」で渡す。ほかの話や、後から付いた返事・既読・承認は読まない。
    nuku = set(moto.get("tazu", []))
    mae: dict[str, Obj] = {}
    for i in range(pos - 1, -1, -1):
        x = log[i]
        if x.get("kiri"):
            break
        if "kiri" not in x and not x.get("oya") and not x.get("shigoto") and x["id"] not in nuku:
            mae[x["id"]] = x

    # tazu は一度に答えた依頼の番号。未回答の文は間に挟まっていても入れない。
    # 先に質問し、その答えを受けて完了した場合だけ、元の質問までさかのぼる。
    yomu: set[str] = set()
    for n, x in mae.items():
        if x.get("k") != "tanomu" or x.get("owari") != "deki" or n in yomu:
            continue
        ids = {n}
        todo = list(x.get("tazu", []))
        while todo and len(ids) <= 20:
            j = todo.pop()
            if j in ids or not (r := mae.get(j)):
                continue
            if r.get("jibun") and not r.get("yomazu"):
                ids.add(j)
            elif r.get("k") == "tanomu" and r.get("toi"):
                ids.add(j)
                todo.extend(r.get("tazu", []))
        if not any(mae[j].get("jibun") for j in ids):
            continue
        if len(yomu | ids) > 20:
            break  # 依頼と返事の片方だけを渡さない
        yomu.update(ids)
        if len(yomu) == 20:
            break

    out = []
    for n, x in mae.items():
        if n not in yomu:
            continue
        w = x.get("body") or x.get("w", "")
        if x.get("toi"):
            w += "\n" + x["toi"]["w"]
        out.append({"だれ": "本人" if x.get("jibun") else na, "時刻": x["t"][5:16].replace("T", " "),
                    "文": w[:4000 if len(out) < 4 else 500]})
    return out[::-1]


def yomimono(rows: list[Obj], na: Callable[[str], str], mono: Callable[[Obj], str]) -> list[Obj]:
    """AI に渡す書き方。新しい 4 件は全文、前の分は初めだけ。作った物は、新しい 3 件の中身まで渡す。"""
    out: list[Obj] = []
    nokori, kazu = OKU, 0
    for i, x in enumerate(reversed(rows)):
        n = 4000 if i < 4 else 500
        d: Obj = {"だれ": "本人" if x.get("jibun") else na(x.get("b") or x.get("bot") or ""), "時刻": x["t"][5:16].replace("T", " "),
                  "文": (x.get("body") if x.get("hon") and x.get("body") else x.get("w", ""))[:n]}
        if not x.get("hon") and x.get("body"):
            d["補足"] = x["body"][:n]
        for k, w in (("li", "箇条書き"), ("toi", "質問"), ("kotae", "答え")):
            if x.get(k):
                d[w] = x[k]["w"] if k == "toi" else x[k]
        if x.get("owari") in ("ng", "tome"):
            d["終わり方"] = "失敗" if x["owari"] == "ng" else "本人が止めた"
        if x.get("yomazu"):
            d["終わり方"] = "本人が止めた。今回答える文に入っていなければ、答えない"
        if x.get("yobu"):
            d["頼んだ事"] = [{"相手": na(y["b"]), "文": y["w"]} for y in x["yobu"]]
        if x.get("te"):
            d["する事"] = [{"相手": t.get("na", ""), "文": t.get("w", ""), "結果": {"mada": "まだ決めていない", "sumi": "した"}.get(t["st"], t.get("kekka") or "していない")}
                       for t in x["te"][:12]]
        for m in x.get("mono", []):
            naka = mono(m)[:nokori] if kazu < 3 and nokori > 0 else ""
            kazu += 1
            nokori -= len(naka)
            d.setdefault("作った物", []).append({"名前": m["na"], **({"中身": naka} if naka else {})})
        out.append(d)
    return out[::-1]


def hoka(log: list[Obj], oya: str) -> list[Obj]:
    """新しい話だけが、別の話の最初の問答を参照する。返信以降のやり取りは話の中に留める。"""
    d: dict[str, Obj] = {}
    henshin: set[str] = set()
    for x in log:
        o = x.get("oya") or x["id"]
        if x.get("oya") and x.get("jibun"):
            if o == oya:
                return []  # 回答者を選ぶときも、答えるときも、このスレッドだけにする
            henshin.add(o)
        if o == oya or o in henshin or "kiri" in x:
            continue
        if not x.get("oya"):
            d[o] = {"時刻": x["t"][5:16].replace("T", " "), "文": x.get("w", "")[:80]}
        elif o in d and not x.get("jibun"):
            d[o]["結果"] = x.get("w", "")[:80]
            # 続きを新しい話として書くことも多い。いまの話のすぐ前の返事だけは、中身も渡す。
            chikai = time.time() - datetime.fromisoformat(x["t"]).timestamp() <= 1800
            d[o]["返事"] = (x.get("body") or "")[:1500] if chikai else ""
            d[o] = d.pop(o)     # 動きのあった順に並べる
    l = list(d.values())[-6:]
    for i, x in enumerate(l):
        if not x.get("返事") or i < len(l) - 1:
            x.pop("返事", None)
    return l
