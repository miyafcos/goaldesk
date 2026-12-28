"""子が返した文を、名前の下に出す 1 行に縮める。

はじめは、返した文の中の最初の 1 文を出す。画面を開いている間だけ、軽いモデル (Haiku) に 1 回だけ聞いて書き直す。
聞くのは、この 24 時間に終わった子の分だけで、1 回に 10 件ずつまとめる。答えは data/ko_hitokoto.json に残し、同じ物は二度と聞かない。
Workflow の中の子は数が多い (1 日 1,000 体を超える日がある) ので聞かず、返した物の件数から組む (ko_nagare.py)。
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

import kotoba as KO
import kura as KU

DATA = Path(__file__).resolve().parent / "data"
KUMI, NAGASA, ATARASHII, NOKOSU = 10, 1500, 86400, 30 * 86400
WA = re.compile(r"[ぁ-んァ-ヶ一-龠]")
SHIRUSHI = re.compile(r"⟦[0-9a-f]{10}\|([^⟧]*)⟧")      # 別のタブの報告には、ファイルを開く印が付いている (kotoba.henji)。1 行では名前だけにする
SUUJI = re.compile(r"\d+(?:[.,:]\d+)*")
YAKU = """作業を任された担当が返した報告を、一覧で名前の下に出す 1 行に縮める。読む人は、その仕事を頼んだ人の上司。

- 45 字以内。1 文か 2 文
- 結論を先に書く。使えるか・終わったか・止まったか、そのあとに、残っている問題か件数
- 報告に書いてある事だけを書く。数は報告のとおりに写し、足し算をしない
- 番号だけの呼び方・ファイルの場所・英字の印は書かない。中身を普通の言葉で書く
- 「〜した」「〜がある」のように常体で書く。「報告した」「確認結果」のような前置きは書かない

答えは JSON の配列だけ。1 件は {"i":番号,"w":"1 行"}"""

_D: dict[str, list[Any]] | None = None             # 鍵 (子の番号:終わった時刻) → [1 行, 書いた時刻]
MACHI: dict[str, str] = {}                          # 聞く順番を待っている物。鍵 → 返した文
DAME: dict[str, int] = {}                           # 使えない答えが返った回数
KAKU, KIKU = False, False                           # data/ に書くか・Haiku に聞くか。hajimeru で決まる
_ATAMA: dict[int, str] = {}


def hajimeru(kaku: bool, kiku: bool) -> None:
    global KAKU, KIKU
    KAKU = kaku
    if kiku and not KIKU:
        KIKU = True
        threading.Thread(target=mawaru, daemon=True).start()


def tadasu(o: Any) -> Any:
    """半分に切れた絵文字を、字にできる字に置き換える。1 つでも残ると、ファイルにも画面にも書けない (haishin.py の ji と同じ)"""
    if isinstance(o, str):
        return o.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return {k: tadasu(v) for k, v in o.items()} if isinstance(o, dict) else [tadasu(x) for x in o] if isinstance(o, list) else o


def _moto() -> dict[str, list[Any]]:
    global _D
    if _D is None:
        try:
            _D = json.loads((DATA / "ko_hitokoto.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _D = {}
    return _D


def aru(kagi: str) -> str:
    return (_moto().get(kagi) or [""])[0]


def atama(w: str) -> str:
    """返した文の、最初の中身のある 1 文。見出し・表・罫線は飛ばす"""
    k = hash(w)
    if k not in _ATAMA:
        if len(_ATAMA) > 4000:
            _ATAMA.clear()
        r = mijikai = ""
        for x in KO.himitsu(SHIRUSHI.sub(r"\1", w)).split("\n"):         # 秘密鍵は何行にもまたがるので、行に分ける前に伏せる
            x = re.sub(r"^\s*(?:[-*・>]|\d+[.)])\s+", "", x).strip()
            if not x or x.startswith(("#", "|", "```", "---", "===", "<")):
                continue
            x = KO.hitokoto(KO.fuseru(x)).strip(" 　:：")
            if len(x) >= 10 and WA.search(x):
                r = x
                break
            mijikai = mijikai or x
        r = (r or mijikai).rstrip("。")
        _ATAMA[k] = r if len(r) <= 100 else r[:99] + "…"
    return _ATAMA[k]


def hitokoto(kagi: str, w: str, t: float) -> str:
    """画面に出す 1 行。まだ聞いていない物は、聞く順番に入れておく"""
    if x := aru(kagi):
        return x
    if KIKU and w and time.time() - t < ATARASHII and DAME.get(kagi, 0) < 2 and len(atama(w)) > 24:
        MACHI[kagi] = SHIRUSHI.sub(r"\1", tadasu(w))
    return atama(w)


def tsukaeru(x: Any, w: str) -> str:
    """答えの 1 行を確かめる。報告に無い数が入った物・長すぎる物・日本語でない物は使わない"""
    x = re.sub(r"\s+", " ", tadasu(str(x or ""))).strip()
    if not 4 <= len(x) <= 80 or not WA.search(x):
        return ""
    moto = set(SUUJI.findall(w.replace(",", "")))
    return x if all(n in moto for n in SUUJI.findall(x.replace(",", ""))) else ""


def kiku1(l: list[tuple[str, str]], era=None) -> dict[str, str]:
    """[(鍵, 返した文)] をまとめて聞く。鍵 → 1 行"""
    p = str(Path(__file__).resolve().parent / "kinou")
    if p not in sys.path:
        sys.path.append(p)
    import ai_yobu as AY
    import yaku_bun as YB
    t = f"\n\n報告:\n" + json.dumps([{"i": n, "houkoku": KO.himitsu(w)[:NAGASA]} for n, (_, w) in enumerate(l)], ensure_ascii=False, indent=1) + f"\n\n{len(l)} 件ぶんの JSON の配列だけを答える。"
    a = AY.kiku(13, era or AY.era("hitokoto"), lambda e: YB.bun("ko_hitokoto.YAKU", e) + t, 120, lambda a: isinstance(a, list))
    r = {}
    for x in a if isinstance(a, list) else []:
        if isinstance(x, dict) and isinstance(x.get("i"), int) and 0 <= x["i"] < len(l) and (y := tsukaeru(x.get("w"), l[x["i"]][1])):
            r[l[x["i"]][0]] = KO.fuseru(y)
    return r


def ichido() -> int:
    """順番を待っている物を 1 組だけ聞く"""
    l = [(k, MACHI[k]) for k in sorted(MACHI, key=lambda k: k.rsplit(":", 1)[-1], reverse=True)[:KUMI]]      # 新しい物から
    if not l:
        return 0
    import ai_yobu as AY
    if AY.OKURANAI or AY.yasumi("hitokoto"):
        return 0
    r, d, now = kiku1(l), _moto(), round(time.time())
    for k, _ in l:
        MACHI.pop(k, None)
        if k in r:
            d[k] = [r[k], now]
        else:
            DAME[k] = DAME.get(k, 0) + 1
    if r and KAKU:
        for k in [k for k, x in d.items() if now - x[1] > NOKOSU]:
            del d[k]
        KU.nokosu(d, DATA / "ko_hitokoto.json")
    return len(l)


def mawaru() -> None:
    while True:
        time.sleep(4)                               # 続けて終わった物を、まとめて聞く
        try:
            if ichido():
                time.sleep(6)
        except Exception as e:                      # noqa: BLE001  1 行が書けなくても、画面は最初の 1 文を出し続ける
            print("子の 1 行を書けなかった", type(e).__name__, str(e)[:120], flush=True)
            time.sleep(60)
