"""提案と実行を分ける。送る根拠はサーバーに保存した相手と、その時点でも有効な許可だけ。"""
from __future__ import annotations

import threading
import time
from copy import deepcopy
from typing import Any

from .bot_dai import Dai, Obj, TE, bango, bangou_ka
from .bot_tsunagi import Tsunagi, tomeru_ka
from .bot_zai import TSUZUKI, tashikameru

SHINAI = "任せていないので、していない"
FURUI = "作ってから 24 時間たったので、していない"
NIJUU = "同じ相手に 10 分以内に同じ文を送ろうとしたので、送っていない"
KAZU = 2  # 同じセッションに、聞かずに続きを頼むのは続けてこの回数まで。人が指示を出せば数え直す
KIND = {"session_okuru", "session_tojiru", "session_hajimeru"}


def hani(bot: Obj, k: str) -> str:
    ids = next((x for x in TE if x["id"] == k), None)
    if not ids or type(bot.get("hani")) is not list:
        return "shinai"
    rows = [h for h in bot["hani"] if isinstance(h, dict) and h.get("id") == k]
    if len(rows) == 1 and rows[0].get("v") in ids["v"]:
        return rows[0]["v"]
    return "shinai"


def _dame(t: Obj, bot: Obj) -> str:
    # 聞いてから送る分は、任せる範囲が「聞いてからする」に替わっていても、答えのとおりに送れる。
    k, v, ima = t["id"], "kiku" if t.get("kiku") else t["v"], hani(bot, t["id"])
    if k not in KIND or t["v"] == "shinai" or ima != v and (v, ima) != ("kiku", "jibun"):
        return SHINAI
    if v == "jibun" and (k != "session_okuru" or t["w"] != TSUZUKI):
        return SHINAI
    if k == "session_hajimeru":
        return "" if not t["s"] and 0 < len(t["w"]) <= 2000 else SHINAI
    a = t.get("aite")
    if not a or not bangou_ka(t["s"]) or a.get("s") != t["s"] or not a.get("ato"):
        return "今回調べたセッションにないので、していない"
    if a.get("dame") or a.get("st") in ("tome", "toi", "kaku", "ugo"):
        return a.get("dame") or "今はこのセッションには頼めない"
    if a.get("tojita") and k == "session_tojiru":
        return "すでに閉じてある"
    if k == "session_okuru" and not 0 < len(t["w"]) <= 600:
        return "送る文が空か、600 字を超えている"
    return ""


def shiwake(te: list[Obj], bot: Obj, aite: dict[str, Obj]) -> list[Obj]:
    l = []
    for i, x in enumerate(te):
        a = aite.get(x["s"], {})
        v = hani(bot, x["id"])
        t = dict(x, i=i, n=bango(), v=v, st="mada", erabu=a.get("erabu", True), tsukutta=time.time(),
                 na=a.get("na", "新しいセッション"), ai=a.get("ai", "Claude"), aite=a)
        for key in ("shiji", "t", "riyuu", "atarashii", "tojita", "ato"):
            if key in a:
                t[key] = a[key]
        if v == "jibun":
            t["w"] = TSUZUKI
        # 閉じた物は自動で開かず、一覧で本人が選んだ時に限る。
        t["kiku"] = v == "kiku" or bool(a.get("tojita"))
        if not t["kiku"] and (kai := a.get("tsuzuki", 0)) >= KAZU:
            t.update(kiku=True, naze=f"続きを {kai} 回頼んでも、また止まった。" + (t.get("naze") or ""))
        if dame := _dame(t, bot):
            t.update(st="shinai", kekka=dame, erabu=False)
        l.append(t)
    return l


def mada(row: Obj) -> bool:
    return any(t["st"] in ("mada", "chuu") for t in row.get("te", []))


def eranda(row: Obj, l: Any) -> set[int]:
    if type(l) is not list or not 1 <= len(l) <= 40:
        raise ValueError("する事を 1 件以上選んでほしい")
    nokori = {i: t for i, t in enumerate(row.get("te", [])) if t["st"] == "mada" and t["kiku"]}
    result = set()
    for x in l:
        i = x if type(x) is int else next((j for j, t in nokori.items() if x == t["n"]), -1)
        if i not in nokori or i in result:
            raise ValueError("選んだ仕事がないか、もう済んでいる")
        result.add(i)
    return result


def shinai(dai: Dai, b: str, row: Obj, erabu: set[int], w: str = "選ばなかった") -> None:
    te = deepcopy(row.get("te", []))
    for i, x in enumerate(te):
        if x["st"] == "mada" and x["kiku"] and i not in erabu:
            x.update(st="shinai", erabu=False, kekka=w)
    dai.kiroku(b, {"kae": row["id"], "te": te})


class Suru:
    def __init__(self, dai: Dai, tsunagi: Tsunagi, lock: threading.RLock):
        self.dai, self.ts, self.lock = dai, tsunagi, lock
        # 再起動をまたいで、返事の途中で切れた分も二重に送らない。
        self.saigo: dict[tuple[str, str], float] = {}
        for log in [*dai.log.values(), dai.okutta()]:
            for row in log:
                for x in row.get("te", []):
                    if "okutta_t" in x and x["okutta_t"] + 600 >= time.time():
                        key = (x["s"], x["w"])
                        self.saigo[key] = max(x["okutta_t"], self.saigo.get(key, 0))

    def _kae(self, h: str, row: Obj, i: int, **to: Any) -> None:
        te = list(row["te"])
        te[i] = {**te[i], **to}
        self.dai.kiroku(h, {"kae": row["id"], "te": te})

    def _okuru(self, t: Obj) -> Obj:
        a = t["aite"]
        if t["id"] == "session_okuru":
            if a["tojita"]:
                return self.ts.tsuzuki(t["s"], t["w"])
            return self.ts.okuru(t["s"], t["w"], a.get("tsu", ""))
        if t["id"] == "session_tojiru":
            return self.ts.tojiru(t["s"], a.get("tsu", ""))
        if t["id"] == "session_hajimeru":
            return self.ts.hajimeru(t["w"])
        raise ValueError(SHINAI)

    def ugokasu(self, b: str, row: Obj, erabu: set[int], tome: threading.Event, kiku: bool, h: str = "") -> None:
        """選んだ分だけ、直前に状態を読み、1 件ずつ送る。通信中もほかの画面を待たせない。h は記録のある所。"""
        h = h or b
        for i in sorted(erabu):
            with self.lock:
                t = row["te"][i]
                if t["st"] != "mada" or t["kiku"] != kiku:
                    continue
                dame = "" if not tome.is_set() else "止めたので、していない"
                dame = dame or _dame(t, self.dai.bot(b, True))
                if dame:
                    self._kae(h, row, i, st="shinai", kekka=dame)
                    continue
                if time.time() - t["tsukutta"] >= 86400:
                    self._kae(h, row, i, st="furui", kekka=FURUI)
                    continue
            if t["s"] and (w := tashikameru(self.ts, t["aite"])):
                with self.lock:
                    self._kae(h, row, i, st="furui", kekka=w)
                continue
            with self.lock:
                bot = self.dai.bot(b, True)
                if tome.is_set() or not self.dai.iru(h, b) or _dame(t, bot):
                    self._kae(h, row, i, st="shinai", kekka="止めたので、していない" if tome.is_set() else SHINAI)
                    continue
                key = (t["s"], t["w"])
                now = time.time()
                if now - t["tsukutta"] >= 86400:
                    self._kae(h, row, i, st="furui", kekka=FURUI)
                    continue
                if now - self.saigo.get(key, 0) <= 600:
                    self._kae(h, row, i, st="shinai", kekka=NIJUU)
                    continue
                if t["id"] == "session_okuru" and any(
                        x.get("id") == "session_okuru" and x.get("s") == t["s"] and x.get("ato") == t["ato"]
                        and x["st"] in ("sumi", "wakaranai", "chuu") for l in self.dai.log.values() for y in l for x in y.get("te", [])):
                    self._kae(h, row, i, st="furui", kekka="前に続きを頼んだあと、新しい指示も報告もない")
                    continue
                self._kae(h, row, i, st="chuu", okutta_t=now)
                self.saigo[key] = now
            try:
                if tome.is_set():
                    with self.lock:
                        self._kae(h, row, i, st="shinai", kekka="止めたので、していない")
                    continue
                with tomeru_ka(tome):
                    r = self._okuru(t)
                if type(r.get("ok")) is not bool or type(r.get("w")) is not str:
                    raise ValueError("返事の形が違う")
            except Exception:
                r = {"ok": False, "wakaranai": 1, "w": "届いたか分からない"}
            st = "wakaranai" if r.get("wakaranai") else "sumi" if r["ok"] else "dame"
            if r.get("tometa"):
                st = "shinai"
            with self.lock:
                self._kae(h, row, i, st=st, kekka=r["w"], ok=r["ok"], wakaranai=r.get("wakaranai", 0),
                          henji={k: r[k] for k in ("ok", "w", "wakaranai") if k in r})
