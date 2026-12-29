"""HTTP 層と切り離した /api/bot。画面と検査は同じ入口を通る。"""
from __future__ import annotations

import logging
import re
import threading
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from . import bot_heya, bot_kao, bot_kouho, bot_settei, bot_storage, bot_suru, bot_toki, bot_tokoro
from .bot_ai import Ai
from .bot_dai import Dai, JST, Obj, TE, bango, bangou_ka, bun, jidai, sagasu
from .bot_kotae import moji
from .bot_mawasu import Mawasu
from .bot_tsunagi import Tsunagi, TsunagiDame
from .bot_ugokasu import Ugokasu, oboeru
from .bot_zai import saigo_wa_bot

RAN = {
    "storage": "b action",
    "an": "w moto", "tsukuru": "d ireru moto", "kaeru": "b s to", "on": "b s on",
    "ugokasu": "b s", "tanomu": "b w oya", "kotae": "b n v", "yaru": "b n l", "yaranai": "b n",
    "tame": "b s d", "tomeru": "b tame an oya", "oboe": "b w n", "hazusu": "b s",
    "shimau": "b", "modosu": "b", "ushi": "moto", "undo": "n",
    "mita": "b n", "tsuzukeru": "b s n", "kaoire": "e",
    "heya": "d", "kiri": "b n", "mou": "b n", "fu": "b s tome mute dasu",
}
JIDOU_DAME = "自動で動かすのは、いま全部止めてある"
MATSU = 3600  # 自動の仕事を、ほかの仕事が終わるか GoalDesk が開くまで待たせる秒数


def _kata(o: Obj) -> None:
    k = o.get("k")
    if type(k) is not str or k not in RAN or o.keys() - {"k", "ban", *RAN[k].split()}:
        raise ValueError("頼みの種類か項目が違う")
    for key in ("b", "s", "n", "moto", "ireru", "tame", "an", "oya", "dasu"):
        if key not in o:
            continue
        if key in ("moto", "ireru", "oya", "dasu") and o[key] == "" or k == "kaeru" and key == "s" and o[key] == "":
            continue
        if not bangou_ka(o[key]):
            raise ValueError("番号が正しくない")
    if k in ("kotae", "yaru", "yaranai", "undo", "mita", "mou") and "n" not in o:
        raise ValueError("記録の番号を指定してほしい")
    if k not in ("an", "tsukuru", "tame", "tomeru", "ushi", "undo", "kaoire", "heya") and "b" not in o:
        raise ValueError("bot かグループを指定してほしい")


def _dasu(row: Obj) -> Obj:
    """届け先の照合情報と本番からの返事の原文はサーバー内だけに残す。"""
    x = dict(row)
    # 記録は 1 体 60 件。文章や時刻はそのまま使い、書き換え得る配列だけを写す。
    if "li" in x:
        x["li"] = list(row["li"])
    if "oboe" in x:
        x["oboe"] = [dict(a) for a in row["oboe"]]
    if "mono" in x:
        x["mono"] = [m["id"] if "id" in m else dict(m) for m in row["mono"]]
    if row.get("toi"):
        if bot_suru.mada(row):
            x.pop("toi", None)
        else:
            x["toi"] = {**row["toi"], "kotae": list(row["toi"]["kotae"])}
    if "te" in row:
        x["te"] = []
        for item in row["te"]:
            t = {k: v for k, v in item.items() if k not in ("aite", "ato", "henji", "okutta_t", "tsukutta")}
            if "atarashii" in t:
                t["atarashii"] = list(item["atarashii"])
            if item.get("kiku") and t["v"] == "jibun":
                t["v"] = "kiku"
            if "kekka" in t:
                t["kekka"] = re.sub(r"mycmux\s*", "アプリ", t["kekka"]).replace("席", "セッション")
            x["te"].append(t)
    return x


def _kikuka(row: Obj) -> bool:
    """画面の kikuka と同じ条件。古い記録で kiku がないときだけ設定値 v を使う。"""
    if row.get("jibun"):
        return False
    if not row.get("sumi") and (row.get("toi") or {}).get("w"):
        return True
    return any(t["st"] == "mada" and (t.get("kiku") if t.get("kiku") is not None else t.get("v") == "kiku")
               for t in row.get("te", []))


def _byou(t: str | None) -> float:
    return datetime.fromisoformat(t).timestamp() if t else 0.0


def _yameru(bot: Obj, s: Obj, log: list[Obj], ima: float) -> bool:
    """続けるかを聞く時か。やめる条件に当てはまったか、決めた日数だけ使っていないとき。"""
    k, hajime = s["yame"]["k"], _byou(s.get("tsuzuku") or bot.get("tsukutta"))
    rows = [x for x in log if x.get("shigoto") == s["id"] and not x.get("jibun")]
    if k == "jouken":
        return any(x.get("yame") and _byou(x["t"]) >= hajime for x in rows)
    if k == "tsukawanai":
        # 呼んで動かす仕事は動かした時、自動で動く仕事は結果を開いた時を、使った時とみなす。
        tsukatta = [_byou(x["t"]) for x in rows if x.get("yonda") or s["itsu"]["k"] == "yobu"]
        return ima - max([hajime, *tsukatta]) >= s["yame"]["nichi"] * 86400
    return False


class Api:
    def __init__(self, data: Path, tsunagi: Tsunagi, ai: Ai | None = None,
                 *, bokan: Path = bot_kouho.BOKAN):
        self.lock = threading.RLock()
        self.ts = tsunagi
        self.storage = bot_storage.Storage(data)
        self.ai = ai or Ai(data, tsunagi)
        self.dai = Dai(data)
        if ai is None:
            self.ai.katazukeru()
        self.u = Ugokasu(self.dai, tsunagi, self.ai, self.lock)
        for b, s, n in self.dai.togire:
            if n:
                self.u.dasu_togire(b, s, n)
            self.u.sankai(b, s)
        self.toki = bot_toki.Toki()
        self.kao = self.dai.ne / "kao"
        self.matsu: dict[tuple[str, str], tuple[str, datetime, Obj]] = {}
        self.mawasu = Mawasu(self.dai.ne, tsunagi.ima, self.kikkake, self.jikan, self.bot_no_bun)
        self.bokan = bokan
        self.kouho: list[Obj] = []
        self.kyou: list[Obj] = []
        self._mita: tuple = ()
        self._koushin()
        self._matsu = threading.Event()
        self._yomikomi = threading.Thread(target=self._miru, name="bot-kouho", daemon=True)
        self._yomikomi.start()

    def _koushin(self) -> None:
        try:
            st = self.bokan.stat()
            toki = (st.st_mtime_ns, st.st_size, datetime.now(JST).date())
            if self._mita == toki:
                return
            kouho, kyou = bot_kouho.yomu(self.bokan)
        except (OSError, ValueError):
            if self._mita != ("ng",):
                logging.warning("仕事の候補を更新できなかった")
                self._mita = ("ng",)
            return
        with self.lock:
            self._mita = toki
            self.kouho, self.kyou = kouho, kyou
            self.dai.v += 1

    def _miru(self) -> None:
        # 表示時のファイルアクセスはしない。候補の更新だけで AI や仕事を動かさない。
        while not self._matsu.wait(15):
            self._koushin()

    def _moto(self, i: str) -> Obj:
        if self._mita == ("ng",):
            raise ValueError("候補を更新できなかったので、作っていない")
        if i in self.dai.ushi or any(s.get("moto") == i for b in self.dai.bots for s in b["shigoto"]):
            raise ValueError("この候補の仕事はもうあるか、一覧から外してある")
        return sagasu(self.kouho + self.kyou, i)

    def _v(self) -> Obj:
        return {"v": self.dai.v, "now": time.time(), "ugo": self.u.ugo, "kai": list(self.u.kai.values())}

    def _tokoro(self, h: str) -> Obj:
        log = self.dai.log[h]
        rows, saki = bot_tokoro.mado(log)
        ijou = [dict(self.u.ijou[h])] if h in self.u.ijou else []
        view = {"log": [*(self._miseru(x) for x in rows), *ijou], "saki": saki, "mono": []}
        # 作った物を集める一巡で、60 行より前の未回答も拾う。返信の親として届く行は重ねない。
        shown = {x["id"] for x in rows} if saki else set()
        machi = []
        for x in reversed(log):
            if x.get("mono"):
                view["mono"].extend(m.copy() for m in x["mono"])
            if shown and ("toi" in x or x.get("te")) and x["id"] not in shown and bot_heya.aru(x) and _kikuka(x):
                # 実行中の質問は _dasu で伏せる。画面に渡せる状態の行だけで判定する。
                row = self._miseru(x)
                if _kikuka(row):
                    machi.append(row)
        if machi:
            view["machi"] = machi[::-1]
        return view

    def _bot(self, bot: Obj) -> Obj:
        log = self.dai.log[bot["id"]]
        ima = time.time()
        shigoto = [{**deepcopy(s), "yameru": _yameru(bot, s, log, ima)} for s in bot["shigoto"]]
        last = bot_tokoro.kiri_last(log)
        kiri_last = {"id": last["id"], "kiri": int("kiri" in last)} if last else None
        return {**deepcopy(bot), "shigoto": shigoto, "kiriLast": kiri_last, **self._tokoro(bot["id"])}

    def _miseru(self, row: Obj) -> Obj:
        """グループに出した仕事の「確認あり」は、元の行が片付いたら外す。"""
        x = _dasu(row)
        if x.get("kakunin"):
            b, n = row["moto"]
            moto = self.dai.by_id.get(b, {}).get(n, {})
            if not (moto.get("toi") and not moto.get("sumi") or bot_suru.mada(moto)):
                x["kakunin"] = 0
        return x

    def _hitotsu(self, path: str, q: Obj) -> Obj | None:
        """1 つの所の続き・1 つの話・検索。"""
        if path == "/api/bot/sagasu":
            return {"l": bot_tokoro.sagasu_bun(self.dai, str(q.get("w", "")))}
        if not (m := re.fullmatch(r"/api/bot/(heya|wa)/([A-Za-z0-9]{1,64})(?:/([A-Za-z0-9]{1,64}))?", path)):
            return None
        kind, h, oya = m.groups()
        if h not in self.dai.log or (kind == "wa") != bool(oya):
            raise KeyError(path)
        log = self.dai.log[h]
        if any(k in q and q[k] not in self.dai.by_id[h] for k in ("mae", "kara")) or oya and oya not in self.dai.by_id[h]:
            raise KeyError(path)
        if oya:     # 返信の番号で来たら、その話の元の行から返す
            return {"log": [self._miseru(x) for x in bot_tokoro.hitotsu(log, self.dai.by_id[h][oya].get("oya") or oya)]}
        rows, saki = bot_tokoro.mado(log, q.get("mae", ""), q.get("kara", ""))
        return {"log": [self._miseru(x) for x in rows], "saki": saki}

    def yomu(self, path: str, query: Obj | None = None) -> Obj:
        if path == "/api/bot/storage":
            return self.storage.view()
        if path == "/api/bot/v":
            # 進捗は辞書ごと交換する。設定の書き込みや送信の完了を待たない。
            return deepcopy(self._v())
        if m := re.fullmatch(r"/api/bot/mono/([A-Za-z0-9]+)/([A-Za-z0-9]+)", path):
            with self.lock:
                try:
                    return self.dai.yomu_mono(m[1], m[2])
                except (ValueError, OSError):
                    raise KeyError(m[2]) from None
        if path != "/api/bot":
            with self.lock:
                r = self._hitotsu(path, query or {})
            if r is None:
                raise KeyError(path)
            return deepcopy(r)
        with self.lock:
            aru = set(self.dai.ushi) | {s.get("moto") for b in self.dai.bots for s in b["shigoto"]}
            result = {**deepcopy(self._v()), "jidou": bot_toki.JIDOU,
                      "storage": self.storage.available,
                      "bots": [self._bot(b) for b in self.dai.bots if not b.get("archive")],
                      "shimau": [self._bot(b) for b in self.dai.bots if b.get("archive")],
                      "heya": [{**deepcopy(x), **self._tokoro(x["id"])} for x in self.dai.heya if not x.get("archive")],
                      "shimauh": [{**deepcopy(x), **self._tokoro(x["id"])} for x in self.dai.heya if x.get("archive")],
                      "fu": deepcopy(self.dai.fu),
                      "kouho": [deepcopy(x) for x in self.kouho if x["id"] not in aru],
                      "kyou": [deepcopy(x) for x in self.kyou if x["id"] not in aru],
                      "zai": bot_settei.zai(self.ai.era), "te": deepcopy(TE), "era": deepcopy(self.ai.era),
                      "an": deepcopy(self.u.kekka["an"]),
                      "tame": {i: _dasu(x) for i, x in self.u.kekka["tame"].items()}}
        return result

    def ukeru(self, o: Obj) -> Obj:
        return self._ichido(o, False)

    def _ichido(self, o: Obj, jidou: bool) -> Obj:
        if type(o) is not dict or not bangou_ka(o.get("ban")):
            return {"ok": False, "v": self.dai.v, "w": "頼みの番号が正しくない"}
        ban = o["ban"]
        with self.lock:
            if ban in self.dai.kotae:
                return deepcopy(self.dai.kotae[ban])
            try:
                self.dai.uketa(ban)
            except OSError:
                return {"ok": False, "v": self.dai.v, "w": "頼みを記録できなかったので、始めていない"}
            try:
                _kata(o)
                r = self._ukeru(o, jidou)
            except ValueError as e:
                r = {"ok": False, "w": str(e)}
            except Exception as e:
                logging.error("頼みの処理が途中で止まった (%s)", type(e).__name__)
                r = {"ok": False, "w": "途中で止まった。記録を確かめてほしい", "wakaranai": 1}
            r["v"] = self.dai.v
            try:
                self.dai.kaesu(ban, r)
            except OSError:
                r.update(ok=False, wakaranai=1, w="返事を保存できなかった。結果を確かめてほしい")
            return deepcopy(r)

    def _ukeru(self, o: Obj, jidou: bool) -> Obj:
        k, b, n = o["k"], o.get("b", ""), o.get("n", "")
        d, u = self.dai, self.u
        if u.owari:
            raise ValueError("終了しているところなので、始めていない")
        if k == "storage":
            action = o.get("action")
            if jidou or b != "storage" or action not in ("pause", "resume", "run"):
                raise ValueError("容量整理の操作を選び直してほしい")
            return {"ok": True, "storage": self.storage.control(action)}
        if k == "tomeru":
            return u.tomeru(o)
        if k == "on" and not bot_toki.JIDOU:
            raise ValueError(JIDOU_DAME)
        if k == "kaoire":
            return {"ok": True, "w": "画像を入れた", "kao": bot_kao.ireru(self.kao, o.get("e"))}
        if k == "undo":
            r = d.rireki.get(n, {})
            if r.get("key") in u.chuu:
                raise ValueError("この bot が止まってから元に戻してほしい")
            if (mae := r.get("mae")) and "shigoto" in mae:
                hoka = {s["moto"] for x in d.bots if x["id"] != mae["id"] for s in x["shigoto"] if s.get("moto")}
                if any(s.get("moto") in hoka for s in mae["shigoto"]):
                    raise ValueError("同じ候補から別の仕事を作ったので、戻せない")
                if not mae.get("archive"):
                    bot_tokoro.web_dame(d, mae)
            d.modosu(n)
            if mae and mae.get("archive"):
                self._tomare(mae["id"])
            return {"ok": True, "w": "元に戻した"}
        if k in ("an", "tsukuru", "ushi"):
            moto = o.get("moto", "")
            if k == "ushi":
                self._moto(moto)
                d.hozon(d.bots, [*d.ushi, moto])
                return {"ok": True, "w": "候補から外した", "undo": d.hikaeru("ushi/" + moto, None)}
            if moto:
                x = self._moto(moto)
                if x.get("tarinai"):
                    raise ValueError("・".join(x["tarinai"]) + " はまだつないでいない")
                if k == "an":
                    if "w" in o:
                        raise ValueError("候補か頼む文の片方を選んでほしい")
                    o = {**o, "w": bun(x)}
            if k == "an":
                return u.hajimeru(o)
            ireru = o.get("ireru", "")
            if ireru in u.chuu:
                raise ValueError("この bot が止まってから仕事を足してほしい")
            bot = bot_settei.tsukuru(o.get("d"), d.bot(ireru) if ireru else None, moto, self.ai.era, self.kao)
            bot_tokoro.web_dame(d, bot)
            # 作る画面で時刻かきっかけを選んで押しているので、そのまま動き始める。
            bot["shigoto"][-1]["on"] = bot_toki.JIDOU and bot["shigoto"][-1]["itsu"]["k"] != "yobu"
            if not ireru:
                bot["narabi"] = len(d.bots)
            d.kaeru(bot, atarashii=not ireru)
            return {"ok": True, "w": "仕事を足した" if ireru else "bot を作った", "b": bot["id"],
                    "s": bot["shigoto"][-1]["id"]}
        if k in ("tame", "ugokasu", "tanomu", "kotae", "yaru"):
            r = u.hajimeru(o, jidou)
            if k == "ugokasu":
                self.matsu.pop((b, o["s"]), None)  # 待っていた分は、今始めた分で済む
            return r
        if k == "heya":
            x = bot_heya.tsukuru(d, o.get("d"), self.kao)
            d.kaeru_h(x, atarashii=True)
            return {"ok": True, "w": "グループを作った", "b": x["id"]}
        if k == "tsuzukeru" and "n" in o:
            return u.hanashi.tsuzukeru(o)
        if k == "mou":
            return u.hanashi.mou(o)
        if k == "fu":
            bot_tokoro.fu(d, o)
            return {"ok": True, "w": "変更した"}
        if k == "kiri":
            return {"ok": True, "w": bot_tokoro.kiri(d, u, b, n)}
        if k == "mita":
            d.tokoro(b)
            bot_tokoro.mita(d, b, n)
            return {"ok": True, "w": "見た"}
        if k == "yaranai" and (d.is_heya(b) or sagasu(d.log.get(b, []), n).get("oya")):
            d.tokoro(b)
            if n in u.chuu:
                raise ValueError("この bot が止まってから変えてほしい")
            return self._yaranai(b, n)
        if d.is_heya(b):
            return bot_tokoro.ukeru(d, u, o, self.kao)
        old = d.bot(b, k == "modosu")
        if b in u.chuu and k not in ("shimau", "hazusu"):
            raise ValueError("この bot が止まってから変えてほしい")
        bot = deepcopy(old)
        s = o.get("s", "")
        if k == "yaranai":
            return self._yaranai(b, n)
        if k == "kaeru":
            bot = bot_settei.kaeru(old, s, o.get("to"), self.ai.era, self.kao)
            if s and sagasu(bot["shigoto"], s)["yame"] != sagasu(old["shigoto"], s)["yame"]:
                # 前の条件に当てはまった記録を、新しい条件の分として数えない。
                sagasu(bot["shigoto"], s)["tsuzuku"] = jidai()
            if s and sagasu(bot["shigoto"], s)["itsu"] != sagasu(old["shigoto"], s)["itsu"]:
                self.matsu.pop((b, s), None)    # 前の時刻の分は、時刻を元に戻しても始めない
            w = "変更した"
        elif k == "oboe":
            if ("n" in o) == ("w" in o):
                raise ValueError("覚える文か、忘れる番号を指定してほしい")
            if n:
                bot["oboe"].remove(sagasu(bot["oboe"], n))
                w = "忘れた"
            else:
                oboeru(bot, moji(o.get("w"), 500, "覚える事"))
                w = "覚えた"
        elif k == "on":
            job = sagasu(bot["shigoto"], s)
            if type(o.get("on")) is not bool or job["itsu"]["k"] == "yobu":
                raise ValueError("自動で動かす仕事を選んでほしい")
            job["on"] = o["on"]
            self.matsu.pop((b, s), None)
            w = "自動で動かす設定を変えた"
        elif k == "tsuzukeru":
            sagasu(bot["shigoto"], s)["tsuzuku"] = jidai()
            w = "続ける"
        elif k == "hazusu":
            bot["shigoto"].remove(sagasu(bot["shigoto"], s))
            w = "仕事を外した"
        elif k == "shimau":
            bot["archive"] = jidai()
            for task in bot["shigoto"]:
                task["on"] = False
            w = "アーカイブした"
        elif k == "modosu" and bot.get("archive"):
            bot["archive"] = None
            w = "アーカイブから戻した"
        else:
            raise ValueError("この操作はできない")
        if k in ("kaeru",):
            bot_tokoro.web_dame(d, bot)
        if k == "shimau":
            self._tomare(b)     # スレッドと、グループで答えている分も止める
        elif b in u.chuu:
            u.tomeru({"b": b})
        if k == "hazusu":
            u.tomare(b, s)      # スレッドで動いている分も止める
        d.kaeru(bot)
        if k in ("hazusu", "shimau", "modosu") or k == "oboe" and n:
            return {"ok": True, "w": w, "undo": d.hikaeru(b, old)}
        return {"ok": True, "w": w}

    def _tomare(self, b: str) -> None:
        """時刻が来て待っている仕事も外す。すぐ元に戻しても、待っていた分は始めない。"""
        self.u.tomare(b)
        self.matsu = {k: v for k, v in self.matsu.items() if k[0] != b}

    def _yaranai(self, h: str, n: str) -> Obj:
        row = sagasu(self.dai.log[h], n)
        if not any(t["st"] == "mada" and t["kiku"] for t in row.get("te", [])):
            raise ValueError("まだ決めていない仕事はない")
        bot_suru.shinai(self.dai, h, row, set(), "しないと決めた")
        if not row.get("toi"):
            self.dai.kiroku(h, {"kae": n, "sumi": True})
        return {"ok": True, "w": "しないと決めた"}

    def _job(self, b: str, s: str) -> Obj | None:
        bot = next((x for x in self.dai.bots if x["id"] == b and not x.get("archive")), None)
        return next((x for x in bot["shigoto"] if x["id"] == s), None) if bot else None

    def _hajimenai(self, b: str, job: Obj, owari: str, w: str) -> None:
        self.dai.kiroku(b, {"id": bango(), "bot": b, "s": job["id"], "shigoto": job["id"], "k": "ugokasu", "na": job["na"],
                            "t": jidai(), "owari": owari, "w": w, "te": [], "mono": [], "oboe": []})

    def jikan(self, ima: datetime, kidou: str = "", owari: tuple[str, ...] = ()) -> list[Obj]:
        """自動の入口。ブラウザーからは呼べない。始められない間は待たせ、1 時間過ぎたら記録だけを残す。"""
        r: list[Obj] = []

        def hajimeru(b: str, s: str, ban: str) -> Obj:
            # 同じ仕事がもう待っていれば、1 回にまとめる。
            self.matsu.setdefault((b, s), (ban, ima, self._job(b, s)["itsu"]))
            return {}

        with self.lock:
            self.toki.ugokasu(self.dai.bots, ima, hajimeru, kidou, owari)
            machi = [x for x, (_, t, _) in self.matsu.items() if x[0] not in self.u.chuu or (ima - t).total_seconds() >= MATSU]
        if not machi:
            return r
        try:
            self.ts.ima()
            tsunagaru = True
        except TsunagiDame:
            tsunagaru = False
        with self.lock:
            for b, s in machi:
                if (b, s) not in self.matsu:  # GoalDesk に聞いている間に、手で動かした
                    continue
                ban, t, itsu = self.matsu[b, s]
                job, aki = self._job(b, s), b not in self.u.chuu and self.u.aki()
                if not job or not job["on"] or job["itsu"] != itsu or not bot_toki.JIDOU:
                    del self.matsu[b, s]
                elif (ima - t).total_seconds() >= MATSU:
                    del self.matsu[b, s]
                    self._hajimenai(b, job, "tobashi", "GoalDesk が開いていなかったので、始めなかった" if not tsunagaru else
                                    "1 時間より長く遅れたので、始めなかった" if aki else "ほかの仕事が続いていたので、始めなかった")
                elif tsunagaru and aki:
                    del self.matsu[b, s]
                    mita, n = ban in self.dai.kotae, len(self.dai.log[b])
                    x = self._ichido({"k": "ugokasu", "ban": ban, "b": b, "s": s}, True)
                    if not x["ok"] and not mita and len(self.dai.log[b]) == n:
                        self._hajimenai(b, job, "ng", x["w"])
                        self.u.sankai(b, s)
                    r.append(x)
        return r

    def bot_no_bun(self, sid: str) -> bool:
        """終わったのは、bot が聞かずに続きを頼んだ分か。それで始めると、送る・終わる・始まるを繰り返す。"""
        with self.lock:
            te = max((x for log in self.dai.log.values() for row in log for x in row.get("te", [])
                      if x.get("s") == sid and "okutta_t" in x), key=lambda x: x["okutta_t"], default=None)
        if not te or te.get("kiku"):
            return False
        try:
            return saigo_wa_bot(self.ts, sid, (te.get("aite") or {}).get("kota", 0))
        except (TsunagiDame, KeyError, TypeError, AttributeError):
            return True  # 読めないか形が違う。始めなければ、送る・終わるを繰り返す心配は無い

    def kikkake(self) -> set[str]:
        """自動で動く仕事が使っているきっかけ。無ければ、セッションの一覧を読みに行かない。"""
        with self.lock:
            return {s["itsu"]["id"] for b in self.dai.bots if not b.get("archive") for s in b["shigoto"]
                    if s["on"] and s["itsu"]["k"] == "kikkake"}

    def owaru(self) -> None:
        self.mawasu.owaru()
        self._matsu.set()
        self._yomikomi.join()
        self.u.owaru()
        self.dai.owaru()


_API: Api | None = None


def junbi(data: Path, saki: int) -> None:
    global _API
    if _API is not None:
        raise RuntimeError("すでに起動している")
    _API = Api(Path(data), Tsunagi(saki))


def jidou() -> None:
    """時刻ときっかけで仕事を始める。サーバーが待ち受けを始めてから 1 回だけ呼ぶ。"""
    if _API is None:
        raise RuntimeError("まだ起動していない")
    _API.mawasu.hajimeru()


def kao(na: str) -> tuple[bytes, str] | None:
    return None if _API is None else bot_kao.yomu(_API.kao, na)


def yomu(path: str, query: Obj) -> Obj:
    if _API is None:
        raise RuntimeError("まだ起動していない")
    return _API.yomu(path, query)


def ukeru(o: Obj) -> Obj:
    if _API is None:
        raise RuntimeError("まだ起動していない")
    return _API.ukeru(o)


def ugoki() -> bool:
    """いま動いている仕事があるか。サーバーを止める前に確かめる。"""
    return _API is not None and bool(_API.u.chuu or _API.u.hanashi.wa)


def owaru() -> None:
    global _API
    if _API is not None:
        _API.owaru()
        _API = None
