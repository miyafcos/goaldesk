"""話す所 (bot とのトークとグループ) の一覧・続き読み・検索と、グループの設定の受け付け。ロックの中で呼ぶ。"""
from __future__ import annotations

import re
import unicodedata
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING

from . import bot_heya as hy
from .bot_dai import Dai, Obj, bango, jidai, sagasu
from .bot_kotae import moji
from .bot_suru import mada

if TYPE_CHECKING:
    from .bot_ugokasu import Ugokasu

KAZU = 60
MITSUKARU = 40


def _hen(rows: list[Obj], log: list[Obj]) -> list[Obj]:
    """スレッドの元の行に、返信の件数を付ける。画面には新しい分しか渡さないので、サーバーで数える。"""
    kazu: dict[str, int] = {}
    for x in log:
        if x.get("oya"):
            kazu[x["oya"]] = kazu.get(x["oya"], 0) + 1
    return [{**x, "hen": kazu[x["id"]]} if x["id"] in kazu else x for x in rows]


def mado(log: list[Obj], mae: str = "", kara: str = "") -> tuple[list[Obj], str]:
    """新しい方から 60 行と、それより前があれば、その先頭の番号。返信だけが入ったときは、元の行も足す。"""
    l = [x for x in log if hy.aru(x)]
    owari = next((i for i, x in enumerate(l) if x["id"] == mae), 0) if mae else len(l)
    hajime = max(0, owari - KAZU)
    if kara:
        hajime = min(hajime, max(0, next((i for i, x in enumerate(l) if x["id"] == kara), hajime) - 10))
    rows = l[hajime:owari]
    aru, iru = {x["id"] for x in rows}, {x["oya"] for x in rows if x.get("oya")}
    moto = [x for x in l[:hajime] if x["id"] in iru - aru]
    return _hen([*moto, *rows], l), rows[0]["id"] if hajime else ""


def hitotsu(log: list[Obj], oya: str) -> list[Obj]:
    return _hen([x for x in hy.wa(log, oya) if hy.aru(x)], log)


def _narasu(w: str) -> str:
    return unicodedata.normalize("NFKC", w).lower()


def _hira(w: str) -> str:
    """書式の記号を外して 1 行にする。一覧に記号のまま出さない。"""
    l = [re.sub(r"[*`]+|^\s*(?:#+|>|[-・]|\d+\.)\s+", "", x).replace("|", " ") for x in w.splitlines() if not re.fullmatch(r"[\s|:-]+", x)]
    return re.sub(r"\s+", " ", " ".join(l)).strip()


def _itchi(bun: str, kotoba: list[str]) -> int:
    """全部の言葉があれば、初めの言葉の場所 (元の文での字数) を返す。無ければ -1。"""
    doko: list[int] = []
    n = ""
    for i, c in enumerate(bun):
        x = _narasu(c)
        n += x
        doko += [i] * len(x)
    return doko[n.find(kotoba[0])] if all(k in n for k in kotoba) else -1


def _bun(x: Obj) -> str:
    toi = {} if mada(x) else x.get("toi") or {}     # 送る方が片付くまで、質問は画面にも出していない
    return "\n".join(w for w in (x.get("w"), x.get("body"), *x.get("li", []), toi.get("w"), x.get("kotae"),
                                 *(m["na"] for m in x.get("mono", []))) if type(w) is str and w)


def sagasu_bun(dai: Dai, w: str) -> list[Obj]:
    """会話の中を探す。空白で区切った言葉が、全部入っている行だけを、新しい順に返す。"""
    kotoba = _narasu(w).split()
    if not kotoba:
        return []
    l = []
    for h, log in dai.log.items():
        for ban, x in enumerate(log):
            if "kiri" in x:
                continue
            naka = _bun(x)
            if not all(k in _narasu(naka) for k in kotoba):     # 速く外せる分を先に外す
                continue
            bun = _hira(naka)
            if (i := _itchi(bun, kotoba)) < 0:
                bun, i = naka.replace("\n", " "), max(0, _itchi(naka, kotoba))   # 記号をまたぐ言葉
            if bun:
                i = max(0, i - 24)
                l.append((x["t"], ban, {"h": h, "n": x["id"], "oya": x.get("oya", ""), "b": x.get("b") or x.get("bot", ""), "t": x["t"],
                                        "jibun": bool(x.get("jibun")), "w": ("…" if i else "") + bun[i:i + 120]}))
    return [x for *_, x in sorted(l, key=lambda x: x[:2], reverse=True)[:MITSUKARU]]     # 同じ秒の行は、あとに書いた方が先


def mita(dai: Dai, h: str, n: str) -> None:
    """その行までを見た。同じ話の、前の返事もまとめて既読にする。グループでは、元の行も 1 つの話。"""
    x, heya = sagasu(dai.log[h], n), dai.is_heya(h)

    def wa(y: Obj) -> str:
        return y.get("oya") or (y["id"] if heya else "")

    for y in dai.log[h]:
        if wa(y) == wa(x) and not y.get("jibun") and "kiri" not in y and not y.get("yonda"):
            dai.kiroku(h, {"kae": y["id"], "yonda": 1})
            b, n = y.get("moto") or ("", "")
            if n in dai.by_id.get(b, {}):       # グループで読んだ仕事の結果は、元の bot でも読んだ事にする
                dai.kiroku(b, {"kae": n, "yonda": 1})
        if y is x:
            return


def kiri_last(log: list[Obj]) -> Obj | None:
    """外した区切りとスレッドを飛ばし、会話の末尾で止まる。直近 60 行が返信だけでも判別できる。"""
    return next((x for x in reversed(log) if not x.get("oya") and hy.aru(x)), None)


def kiri(dai: Dai, u: Ugokasu, h: str, n: str = "") -> str:
    """ここから新しい話。最後の行がもう区切りなら、外す。"""
    if dai.is_heya(h):
        raise ValueError("グループでは、新しく書いた文がいつも新しい話になる")
    dai.bot(h)
    if (h, "") in u.hanashi.wa or h in u.chuu:      # 前の話の返事や仕事の結果が、新しい話の側に入ってしまう
        raise ValueError("いま動いている分が終わってから、新しい話を始めてほしい")
    last = kiri_last(dai.log[h])
    if last is None:
        raise ValueError("まだ何も話していない")
    # 旧画面だけは n を送らない。別の端末や連打で末尾が変わっていたら、区切りの追加と解除を取り違えない。
    if n and n != last["id"]:
        raise ValueError("会話が変わったので、区切りを変えていない。会話を読み直してほしい")
    if "kiri" in last:
        dai.kiroku(h, {"kae": last["id"], "kiri": 0})
        return "区切りを外した"
    dai.kiroku(h, {"id": bango(), "bot": h, "t": jidai(), "jibun": True, "w": "", "kiri": 1})
    return "ここから新しい話"


def fu(dai: Dai, o: Obj) -> None:
    """固定・通知を止める・仕事の結果を出すグループ。bot の設定とは別に置く。"""
    b, kae = o["b"], [k for k in ("tome", "mute", "dasu") if k in o]
    dai.tokoro(b)
    if len(kae) != 1:
        raise ValueError("変える項目を 1 つ選んでほしい")
    k, x = kae[0], deepcopy(dai.fu)
    d = x.setdefault(b, {})
    if k == "dasu":
        s, g = sagasu(dai.bot(b)["shigoto"], o.get("s", ""))["id"], o["dasu"]
        if g and b not in dai.heya_(g)["men"]:
            raise ValueError("この bot が入っているグループを選んでほしい")
        saki = d.setdefault("dasu", {})
        saki.pop(s, None)
        if g:
            saki[s] = g
    elif type(o[k]) is not bool:
        raise ValueError("入れるか外すかを選んでほしい")
    elif o[k]:
        d[k] = 1
    else:
        d.pop(k, None)
    dai.hozon_h(dai.heya, x)


def web_dame(dai: Dai, bot: Obj) -> None:
    """グループの会話が、検索の言葉に混ざらないようにする。もうウェブを見る bot は、グループで答えないので断らない。"""
    if any(b["id"] == bot["id"] and hy.web(b) for b in dai.bots):
        return
    if hy.web(bot) and (x := next((x for x in dai.heya if bot["id"] in x["men"] and not x.get("archive")), None)):
        raise ValueError(f"グループ「{x['na']}」に入っている間は、ウェブを見る仕事を足せない")


def ukeru(dai: Dai, u: Ugokasu, o: Obj, ne: Path) -> Obj:
    """グループの設定を変える。bot 1 体の設定と違い、動いている間でも変えられる (次の返事から使う)。"""
    from .bot_ugokasu import oboeru

    k, h, n = o["k"], o["b"], o.get("n", "")
    if o.get("s"):
        raise ValueError("グループと仕事を一緒に指定できない")
    old = dai.heya_(h, k == "modosu")
    x = deepcopy(old)
    if k == "kaeru":
        x, w = hy.naosu(dai, old, o.get("to"), ne), "変更した"
    elif k == "oboe":
        if ("n" in o) == ("w" in o):
            raise ValueError("覚える文か、忘れる番号を指定してほしい")
        if n:
            x["oboe"].remove(sagasu(x["oboe"], n))
            w = "忘れた"
        else:
            oboeru(x, moji(o.get("w"), 500, "覚える事"))
            w = "覚えた"
    elif k == "shimau":
        u.tomare(h)
        x["archive"], w = jidai(), "アーカイブした"
    elif k == "modosu" and x.get("archive"):
        x["archive"], w = None, "アーカイブから戻した"
    else:
        raise ValueError("この操作はできない")
    dai.kaeru_h(x)
    if k in ("shimau", "modosu") or n:
        return {"ok": True, "w": w, "undo": dai.hikaeru(h, old)}
    return {"ok": True, "w": w}
