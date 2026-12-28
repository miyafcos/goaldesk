"""GoalDesk から、この回で読む物と、この回の相手だけを集める。"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .bot_folder import folder, folder_ok
from .bot_tsunagi import Tsunagi, codex_dame

JST = timezone(timedelta(hours=9))
BANGOU = re.compile(r"[a-zA-Z0-9]{1,64}")
TOI = re.compile(r"(?:[?？]|よいですか|よろしいですか|いいですか|ますか|ですか|でしょうか|ましょうか|いかがか|どちらにする)[。．!！)\]＞）】」』〉\s*_]*$")
DAME = {
    "tome": "自分で止めた", "ugo": "動いている", "mat": "作業が終わるのを待っている",
    "toi": "質問が開いている", "kaku": "確認が開いている", "mon": "答えを待っている",
}
JOUTAI = DAME | {"hima": "止まっている", "hou": "報告が来て止まっている", "kire": "枠切れなどで止まっている", "tojita": "閉じてある"}
FUMEI = "セッションの様子を確かめられない"
KAWATTA = "セッションの様子が変わった"
TOMARI = 600  # 左の一覧が「動きなし」と出すまでの秒。本番の hon.js の TOMARI と同じ
UGOKANAI = "作業の途中のまま動きがない。画面を開いて確かめる"
AI = ("Claude", "Codex", "agy", "Grok")
Obj = dict[str, Any]
# bot が聞かずに送る文は、これだけ。
TSUZUKI = "途中で止まっていたら、続きを進めてほしい。答えを待っているところなら、進めずに、もう一度聞いてほしい。"


def _suji(x: Any) -> bool:
    return type(x) in (int, float) and math.isfinite(x)


def _jikan(t: float) -> str:
    """画面と同じ書き方。AI がそのまま文に写しても読める。"""
    d = datetime.fromtimestamp(t, JST)
    return f"{d.month}/{d.day} {d.hour}:{d.minute:02}" if t else ""


def _ato(say: list, rep: list) -> str:
    # 同じ本文がもう一度届いたときも、件数と時刻で区別する。省略する前の全文で比べる。
    s = json.dumps([len(say), say[-1:], len(rep), rep[-1:]], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()


def _tsuzuki(say: Any) -> int:
    """最後の指示からさかのぼって、bot が聞かずに送った続きが何回並んでいるか。"""
    n = 0
    for x in reversed(say if isinstance(say, list) else []):
        if not (isinstance(x, list) and len(x) > 1 and isinstance(x[1], str) and TSUZUKI.partition("。")[0] in x[1]):
            break
        n += 1
    return n


def _kaiwa(hajime: Obj, ima: Obj) -> dict[str, Obj]:
    return {x["id"]: x for x in [*hajime["kaiwa"], *(ima.get("kaiwa") or [])]}


def saigo_wa_bot(tsunagi: Tsunagi, s: str, kota: int) -> bool:
    """最後の指示が bot の続きで、そのあと人が質問に答えてもいない。kota は、続きを送った時の答えの数。"""
    k = _kaiwa(tsunagi.hajime(), tsunagi.ima()).get(s) or {}
    return _tsuzuki(k.get("say")) > 0 and len(k.get("kota") or []) <= kota


def _mae(log: list[Obj], s: str, ato: str, shiji: str, houkoku_nashi: bool) -> bool:
    for row in reversed(log):
        for te in row.get("te") or []:
            if te.get("s") != s or te.get("id") != "session_okuru" or te.get("st") not in ("sumi", "chuu", "wakaranai"):
                continue
            # 送った頼み自体が最後の指示に加わっただけなら、新たな再開の対象にしない。
            mae = te.get("ato") or (te.get("aite") or {}).get("ato")
            return mae == ato or (houkoku_nashi and bool(shiji) and te.get("w") == shiji)
    return False


def _waku(ai: str, waku: list) -> str:
    active = [x for x in waku if isinstance(x, list) and len(x) >= 6 and x[0] == ai and x[5] == 1]
    x = active[0] if len(active) == 1 else None
    if not x or not _suji(x[3]) or x[2] is not None and not _suji(x[2]):
        return f"{ai} の枠が戻ったか確かめられない"
    if not all(0 <= n <= 100 for n in (x[2] or 0, x[3])):
        return f"{ai} の枠が戻ったか確かめられない"
    if max(x[2] or 0, x[3]) >= 100:
        return f"{ai} の枠が戻っていない"
    if ai == "Codex" and (w := codex_dame([x])):
        return w + "、頼めない"
    return ""


def _saigo(opened: Obj) -> tuple[str, str]:
    """AI の最後の文と、最後に書いたファイル。読み込みの記録は除く。"""
    iu = opened.get("iu") or []
    bun = iu[1] if len(iu) > 1 else ""
    file = ""
    for row in reversed(opened.get("te") or []):
        if len(row) > 2 and row[1] == "iu" and not bun:
            bun = row[2]
        if not file and len(row) > 3 and row[1] == "w" and row[3]:
            file = row[3]
    if not file:
        file = next((row[1] for row in opened.get("sa") or [] if len(row) > 3 and row[3]), "")
    return bun or opened.get("w") or "", file


def _yomeru(s: str, seki: Obj, jun: list, ima: Obj, rep: Any, say: Any, saigo: str) -> str:
    st = seki.get("st")
    if st in DAME:
        return DAME[st]
    if seki.get("hai") or seki.get("kan"):
        return "動いている"
    if st not in ("hima", "hou", "kire", "tojita") or seki.get("yomenai"):
        return FUMEI
    if seki.get("yomu"):
        return "読むことだけができるセッション"
    if jun.count(s) > 1:
        return "同じセッションが 2 つ開いている"
    if seki.get("toi") or seki.get("kaku") or s in (ima.get("shou") or {}):
        return "質問か確認が開いている"
    if not isinstance(rep, list) or not isinstance(say, list):
        return FUMEI
    if any(not isinstance(x, list) or len(x) < 2 or not _suji(x[0]) or not isinstance(x[1], str)
           for x in [*say[-2:], *rep[-1:]]):
        return FUMEI
    if any(TOI.search(bun) for bun in [saigo, seki.get("w") or "", seki.get("q") or "", rep[-1][1] if rep else ""]):
        return "答えを待っている"
    return ""


def _hiraita(ima: Obj) -> dict[str, Obj]:
    if ima.get("aya") or not isinstance(ima.get("seki"), list):
        raise ValueError("開いているセッションを確かめられなかった")
    seki = {x["id"]: x for x in ima["seki"]}
    if set(ima.get("jun", seki)) != set(seki) or len(seki) != len(ima["seki"]):
        raise ValueError("セッションの一覧がそろわなかった。少し待ってからもう一度試してほしい")
    return seki


def _ichiran(tsunagi: Tsunagi, hajime: Obj, ima: Obj, miru: set[str],
             log: list[Obj], hitotsu: str = "") -> tuple[list[Obj], dict[str, Obj]]:
    """ボタンを押した時も同じ読み方で、1 件だけ照合する。"""
    now, base = time.time(), hajime.get("base", 0)
    if not _suji(base) or not isinstance(hajime.get("kaiwa"), list):
        raise ValueError("セッションの記録を読めなかった")

    def byou(t: float) -> float:
        return t * 60 + base if base and t < 10**9 else t

    seki = _hiraita(ima)
    jun = ima.get("jun", list(seki))
    kaiwa = _kaiwa(hajime, ima)
    goals = {g["id"]: g["name"] for g in (hajime.get("ki") or {}).get("goals") or []}
    ids = list(seki)
    if "tomatta" in miru:
        # ponytail: 閉じた時刻は API に無い。直近 24 時間の動きを確かめられた会話に限る。
        ids += [s for s, k in kaiwa.items() if s not in seki and k.get("say") and
                _suji(k.get("b")) and now - 86400 <= byou(k["b"]) <= now + 30]
    ids = [s for s in ids if BANGOU.fullmatch(s) and (not hitotsu or s == hitotsu)]
    rep: Obj = {}
    for i in range(0, len(ids), 30):
        rep.update(tsunagi.rep(",".join(ids[i:i + 30])))
    waku = None
    rows: list[Obj] = []
    aite: dict[str, Obj] = {}
    for s in ids:
        k, tojita = kaiwa.get(s, {}), s not in seki
        opened = seki.get(s, {"st": "tojita"})
        st = opened.get("st")
        ai = opened.get("ai") or k.get("ai") or ""
        na = opened.get("t") or k.get("t") or "名前の無いセッション"
        g = opened.get("g") or k.get("g") or ""
        say, reps = k.get("say"), rep.get(s)
        saigo, file = _saigo(opened)
        dame = _yomeru(s, opened, jun, ima, reps, say, saigo)
        if tojita and (k.get("st") in DAME or k.get("toi") or k.get("kaku")):
            continue
        if st == "tojita" and not tojita:
            dame = FUMEI
        if ai not in AI or (opened.get("soto") and not opened.get("tsu")) or s in (ima.get("jou") or {}):
            dame = FUMEI
        if dame == FUMEI or say is None or reps is None:
            say, reps = [], []
        shiji = say[-1][1] if say else opened.get("tano") or ""
        ato = _ato(say or [[0, shiji]], reps)
        hou = reps[-1][1] if reps else ""
        shi_t = byou(say[-1][0]) if say else 0
        rep_t = byou(reps[-1][0]) if reps else 0
        t = max(byou(k["b"]) if tojita else opened.get("s") or 0, shi_t, rep_t)
        if not dame and not t:
            dame = FUMEI
        # 左の一覧と同じ見分け方。割り込みになるので送らないが、あることは知らせる。
        ugokanai = ("tomatta" in miru and st == "ugo" and dame in (DAME["ugo"], "動いている") and opened.get("kan")
                    and not opened.get("hai") and _suji(opened.get("s")) and now - opened["s"] > TOMARI)
        if ugokanai:
            dame = UGOKANAI
        nashi = not reps or rep_t < shi_t
        if not dame and _mae(log, s, ato, shiji, nashi):
            dame = "すでに続きを頼んでいる"
        tomatta = ("tomatta" in miru and not dame and bool(shiji) and t > 0 and
                   (nashi or st == "kire") and (tojita or now - t >= 300))
        if not tomatta and not ugokanai and (tojita or "session" not in miru):
            continue
        if not dame and (st == "kire" or ai == "Codex"):
            if waku is None:
                try:
                    waku = tsunagi.waku()
                except (OSError, RuntimeError, ValueError):
                    waku = []
            dame = _waku(ai, waku)
        atarashii = [x.get("t") or x["id"] for x in seki.values() if g and x.get("g") == g
                      and x.get("st") == "ugo" and x["id"] != s and (x.get("h") or 0) > t]
        riyuu = ""
        if tomatta:
            riyuu = "閉じてある" if tojita else "最後の指示のあとに報告がない"
            if st == "kire":
                riyuu = opened.get("q") or "枠切れ"
        aite[s] = {"s": s, "na": na, "ai": ai, "st": st, "tojita": tojita, "dame": dame,
                   "ato": ato, "tsu": opened.get("tsu") or "", "erabu": not dame and not tojita,
                   "shiji": shiji[:100], "t": t, "riyuu": riyuu, "atarashii": atarashii,
                   "kota": len(k.get("kota") or []), "tsuzuki": _tsuzuki(k.get("say"))}
        row = {"s": s, "名前": na, "AI": ai, "状態": JOUTAI.get(st, FUMEI), "ゴール": goals.get(g, g),
               "最後の指示": shiji, "止まった時刻" if tomatta or ugokanai else "最後の動き": _jikan(t),
               "頼めない理由": dame}
        if not tojita and "session" in miru:
            row.update(前の指示=say[-2][1] if len(say) >= 2 else "", 最後の報告=hou,
                       質問=opened.get("toi") or opened.get("q") or "")
        if tomatta:
            row.update(止まった理由=riyuu, 最後の出力=(saigo or hou)[-500:],
                       最後に書いたファイル=file, 同じゴールで動いているセッション=atarashii)
        rows.append(row)
    return rows, aite


def tashikameru(tsunagi: Tsunagi, aite: Obj) -> str:
    """一覧で許した相手でも、最新の指示・報告・状態を読めなければ実行しない。"""
    s = aite.get("s")
    if not isinstance(s, str) or not BANGOU.fullmatch(s) or aite.get("dame"):
        return aite.get("dame") or FUMEI
    try:
        _, saishin = _ichiran(tsunagi, tsunagi.hajime(), tsunagi.ima(),
                               {"tomatta"} if aite.get("tojita") else {"session"}, [], s)
        if s not in saishin:
            return KAWATTA
        x = saishin[s]
        if x["dame"]:
            return x["dame"]
        if any(x[key] != aite.get(key) for key in ("s", "ai", "ato", "st", "tojita", "tsu", "t")):
            return KAWATTA
        return ""
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        return FUMEI


def _goals(hajime: Obj, task: Obj) -> list[Obj]:
    g = task.get("g")
    goals = (hajime.get("ki") or {}).get("goals")
    if not isinstance(g, dict) or not isinstance(goals, list):
        raise ValueError("ゴールとタスクを読めなかった")
    return [{"名前": x["name"], "期日": x.get("due") or "",
             "残っているタスク": [y["n"] for y in g.get(x["id"], {}).get("tasks", []) if y["st"] != "done"]}
            for x in goals if not x.get("toji")]


def _kaita(ima: Obj) -> Obj:
    # ponytail: 1 日分の全履歴は API に無い。参照だけの回数が混ざる sa の合計を使わない。
    now = datetime.now(JST)
    asa = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    files: Obj = {}
    for s, x in _hiraita(ima).items():
        for row in x.get("te") or []:
            if len(row) >= 4 and row[1] == "w" and row[3] and row[0] >= asa:
                z = files.setdefault(row[3], {}).setdefault(s, {"名前": x.get("t"), "回数": 0, "最後": 0})
                z["回数"] += 1
                z["最後"] = max(z["最後"], row[0])
    for z in (y for x in files.values() for y in x.values()):
        z["最後"] = _jikan(z["最後"])
    return {"範囲": "開いているセッションで、今日の書き込みのうち直近の記録で確かめられた分", "ファイル": files}


def _pc() -> Obj:
    r: Obj = {}
    for drive in ("C:/", "D:/") if os.name == "nt" else ("/",):
        try:
            u = shutil.disk_usage(drive)
            r[drive] = f"空き {u.free / 1024 ** 3:.1f} GB、全体 {u.total / 1024 ** 3:.0f} GB (空きは {100 * u.free / u.total:.1f}%)"
        except OSError:
            r[drive] = "空きを確かめられなかった"
    for drive in ("X:/", "G:/") if os.name == "nt" else ():
        try:
            r[drive] = "開ける" if Path(drive).is_dir() else "開けない"
        except OSError:
            r[drive] = "開けない"
    return r


def atsumeru(tsunagi: Tsunagi, miru: list[Obj], log: list[Obj], kaiwa: bool = False) -> tuple[str, dict[str, Obj]]:
    """毎回見る所と、会話で頼んだ時に見る所。選ばれていない API やファイルを読まない。"""
    yomu = [x for x in miru if x["v"] == "mai" or (kaiwa and x["v"] == "yobu")]
    ids = {x["id"] for x in yomu}
    if ids - {"session", "tomatta", "goal", "kaita", "pc", "folder", "web"}:
        raise ValueError("まだつないでいない所は読めない")
    if "web" in ids and len(ids) != 1:
        raise ValueError("ウェブとほかの所は一緒に見られない")
    data: Obj = {}
    aite: dict[str, Obj] = {}
    hajime = tsunagi.hajime() if ids & {"session", "tomatta", "goal"} else {}
    ima = tsunagi.ima() if ids & {"session", "tomatta", "kaita"} else {}
    if ids & {"session", "tomatta"}:
        data["セッション"], aite = _ichiran(tsunagi, hajime, ima, ids, log)
    if "goal" in ids:
        data["ゴール"] = _goals(hajime, tsunagi.task())
    if "kaita" in ids:
        data["今日書いたファイル"] = _kaita(ima)
    if "pc" in ids:
        data["PC"] = _pc()
    if "folder" in ids:
        data["フォルダ"] = [folder(x["saki"]) for x in yomu if x["id"] == "folder"]
    if "web" in ids:
        data["ウェブ"] = "検索だけができる"
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")), aite
