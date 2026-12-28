"""bot の 1 回の動き。受付はロックの内、資料の読取り・AI・配達は外で行う。会話の進め方は bot_hanashi.py。"""
from __future__ import annotations

import logging
import re
import threading
import time
import unicodedata
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from . import bot_kotae as ko
from . import bot_suru as su
from .bot_ai import SONNET, Ai, Era
from .bot_dai import Dai, Obj, bango, bun, jidai, sagasu
from .bot_hanashi import Hanashi, ikenai
from .bot_heya import kako, sure
from .bot_settei import ai_ok, tsukuru
from .bot_tsunagi import Tsunagi
from .bot_zai import atsumeru

TOMETA = "自分で止めた"
NG = "途中で止まった。記録を確かめてほしい"
TAME = ("tame", "an")
# 「今後の予定を一覧にして」のような、ただの頼みを含めない。
OBOE = re.compile(r"次(?:回)?から|今度から|以後(?!の)|次(?:回)?以降|(?:今後|これから|毎回)は|今後、|これから、|毎回、|覚え(?:て|と)")


def shirase(row: Obj, s: Obj) -> bool:
    return (row["owari"] in ("ng", "kiku") or any(t["st"] == "mada" and t["kiku"] for t in row.get("te", []))
            or s.get("shiraseru") == "mai" or s.get("shiraseru") == "deki" and row["owari"] == "deki")


def kurabe(w: str) -> str:
    """「2 行」と「2行」のような、空白・句点・全角の違いだけの文を、同じ物とみなす。"""
    return re.sub(r"[\s。]", "", unicodedata.normalize("NFKC", w)).lower()


def oboeru(bot: Obj, w: str, moto: str = "本人") -> Obj:
    x = {"id": bango(), "w": w, "t": jidai(), "moto": moto}
    if len(bot["oboe"]) >= 100:
        raise ValueError("覚えた事が 100 件ある。要らない物を外してほしい")
    bot["oboe"].append(x)
    return x


def yobu_nashi(row: Obj) -> Obj:
    """失敗した回と止めた回からは、ほかの bot に頼まない。頼んだようにも見せない。"""
    return {"yobu": []} if row.get("yobu") else {}


@dataclass
class Kai:
    k: str
    ban: str
    b: str = ""
    s: str = ""
    id: str = field(default_factory=bango)
    t0: float = field(default_factory=time.time)
    tome: threading.Event = field(default_factory=threading.Event)
    bot: Obj = field(default_factory=dict)
    shi: Obj = field(default_factory=dict)
    w: str = ""
    moto: str = ""
    erabu: set[int] = field(default_factory=set)
    jidou: bool = False
    thread: threading.Thread | None = None
    h: str = ""             # グループ。bot とのトークなら空
    oya: str = ""           # スレッドの元の行
    kara: str = ""          # 頼んだ bot。本人の文なら空
    nama: str = ""          # 本人が書いた文そのもの
    matsu: bool = False     # 同時に動かす数の空きを待っている
    nokori: int = 0         # ほかの bot に頼める回数の設定。0 なら頼めない
    heya: Obj | None = None
    men: list[Obj] = field(default_factory=list)
    issho: list[str] = field(default_factory=list)      # 同じ文に、このあとか同時に答える bot の名前
    rows: list[Obj] | None = None
    tazu: list[str] = field(default_factory=list)       # どの文への答えか。返事からスレッドを始めたときに、一緒に読む

    @property
    def tokoro(self) -> str:
        return self.h or self.b

    def betsu(self) -> bool:
        """グループかスレッド。bot とのトークの仕事とは別に、同時に動く。"""
        return bool(self.h or self.oya)

    def kagi(self) -> str:
        return self.b if self.b and not self.betsu() else self.id

    def jou(self) -> Obj:
        return {"id": self.id, "b": self.b, "s": self.s, "shigoto": self.s, "k": self.k,
                "na": self.shi.get("na", "会話"), "t0": self.t0,
                **{k: v for k in ("h", "oya", "kara", "tazu") if (v := getattr(self, k))}}

    def era(self) -> Era:
        if self.k == "an":
            return SONNET
        d = self.shi or self.bot
        return d["ai"], d["mo"], d["ef"]

    def tomeru_ka(self) -> None:
        if self.tome.is_set():
            raise InterruptedError


class Ugokasu:
    def __init__(self, dai: Dai, ts: Tsunagi, ai: Ai, lock: threading.RLock):
        self.dai, self.ts, self.ai, self.lock = dai, ts, ai, lock
        self.suru = su.Suru(dai, ts, lock)
        self.chuu: dict[str, Kai] = {}
        self.ugo: dict[str, Obj] = {}       # bot とのトークで動いている分
        self.kai: dict[str, Obj] = {}       # グループとスレッドで動いている分
        self.hanashi = Hanashi(self, Kai)
        self.kekka = dai.tomatta
        self.owari = False
        self.ijou: dict[str, Obj] = {}

    def aki(self) -> bool:
        return sum(u.k != "yaru" and not u.matsu for u in self.chuu.values()) < 4

    def waku(self, u: Kai) -> None:
        """会話は断らずに、空くまで待つ。"""
        while u.matsu:
            with self.lock:
                if self.aki():
                    u.matsu = False
                    return
                if self._mieru(u) != "ほかの返事が終わるのを待っている":
                    self.shimesu(u, "ほかの返事が終わるのを待っている")
            if u.tome.wait(0.3):
                raise InterruptedError

    def _mieru(self, u: Kai) -> str:
        return (self.kai.get(u.id) if u.betsu() else self.ugo.get(u.b, {}) or {}).get("w", "")

    def tashikameru(self, bot: Obj, era: Era) -> None:
        ai_ok(*era, self.ai.era)
        if any(m["v"] in ("mai", "yobu") and m["id"] == "web" for task in bot.get("shigoto", [])
               for m in task["miru"]) and not self.ai.era[era[0]].get("web"):
            raise ValueError("この AI でウェブだけを使えるか確かめられない")

    def shimesu(self, u: Kai, w: str) -> None:
        with self.lock:
            r = {"ban": u.ban, "t0": u.t0, "w": w, "s": u.s, "na": u.shi.get("na", "会話")}
            if u.betsu():
                self.kai = {**self.kai, u.id: {"h": u.tokoro, "oya": u.oya, "b": u.b, "id": u.id, "k": u.k, "t0": u.t0, "w": w}}
            elif u.b:
                self.ugo = {**self.ugo, u.b: r}
            if u.k in TAME:
                self.kekka[u.k][u.id] = {**r, "ima": 1}
            self.dai.v += 1

    def tomeru(self, o: Obj) -> Obj:
        keys = [k for k in ("b", *TAME) if k in o]
        if len(keys) == 1:
            key = keys[0]
            if key == "b":
                h, oya = o["b"], o.get("oya") or (None if self.dai.is_heya(o["b"]) else "")
                hit = self.hanashi.tomeru(h, oya)
                for u in self.chuu.values():
                    if u.tokoro == h and oya in (None, u.oya):
                        u.tome.set()
                        self.shimesu(u, "止めている")
                        hit = True
                if hit:
                    return {"ok": True, "w": "止めている"}
                raise ValueError("この頼みはもう動いていない")
            # 今ある仕事を試す回は bot の番号で入っているので、試す回の番号でも引く。
            u = self.chuu.get(o[key]) or next((x for x in self.chuu.values() if x.id == o[key]), None)
            if u and key == u.k and u.id == o[key]:
                u.tome.set()
                self.shimesu(u, "止めている")
                return {"ok": True, "w": "止めている"}
        raise ValueError("この頼みはもう動いていない")

    def tomare(self, i: str, s: str = "") -> None:
        """アーカイブした所か bot の、動いている物を全部止める。s があれば、外したその仕事の分だけを止める。「する」を押したあとの送信も、グループで答えている分も含む。

        グループの話では、その bot の分だけを止める。ほかの bot は答え続ける。
        """
        if not s:
            self.hanashi.tomeru(i, None)
            self.hanashi.nuku(i)
        for u in self.chuu.values():
            if u.b == i and u.s == s if s else i in (u.h, u.b):
                u.tome.set()
                self.shimesu(u, "止めている")

    def hajimeru(self, o: Obj, jidou: bool = False) -> Obj:
        if self.owari:
            raise ValueError("終了しているところなので、始めていない")
        k, b, h = o["k"], o.get("b", ""), ""
        row: Obj = {}
        if k == "tanomu":
            return self.hanashi.uketoru(o)
        if k in ("kotae", "yaru"):
            row = sagasu(self.dai.log.get(b, []), o["n"])
            if k == "kotae" and (not row.get("toi") or row.get("sumi") or su.mada(row)):
                raise ValueError("今はこの質問に答えられない")
            if k == "kotae" and not row.get("shigoto"):
                return self.hanashi.kotaeru(o, row)
            if self.dai.is_heya(b):
                h, b = self.dai.heya_(b)["id"], row.get("b") or ""
                if not b or not self.dai.iru(h, b):
                    raise ValueError("この bot は、いまこのグループにいない")
        u = Kai(k, o["ban"], b, o.get("s", ""), jidou=jidou, h=h, oya=sure(self.dai.log[h or b] if k == "kotae" else [], row, bool(h)) if row else "")
        if k == "yaru":
            u.id = row["id"]
        if u.kagi() in self.chuu:
            raise ValueError("この bot は動いている。終わってから頼んでほしい")
        if k != "yaru" and not self.aki():
            raise ValueError("すでに 4 件動いている。どれかが終わってから頼んでほしい")
        if k == "an":
            u.w = ko.moji(o.get("w"), 8000, "任せたい事")
            u.moto = o.get("moto", "")
        elif k == "tame" and "d" in o:
            if "b" in o or "s" in o:
                raise ValueError("試す案は 1 件だけ選んでほしい")
            u.bot = tsukuru(o["d"], None, "", self.ai.era, self.dai.ne / "kao")
            u.shi = u.bot["shigoto"][0]
        else:
            u.bot = deepcopy(self.dai.bot(b))
            if row:
                u.s = row.get("shigoto", "")
                if k == "kotae":
                    u.w = ko.moji(o.get("v"), 4000, "答え")
                else:
                    u.erabu = su.eranda(row, o.get("l"))
            if k == "ugokasu":
                self._saki(u)
            if u.s or k in ("ugokasu", "tame"):
                u.shi = sagasu(u.bot["shigoto"], u.s)
        if k != "yaru":
            self.tashikameru(u.bot, u.era())
        ji: Obj = {}
        if k == "kotae":
            ji = {"id": bango(), "bot": b, "t": jidai(), "jibun": True, "w": u.w, **({"oya": u.oya} if u.oya else {})}
            u.tazu = [row["id"], ji["id"]]
            u.w = f"質問「{row['toi']['w']}」への答えは「{u.w}」。この続きを進めてほしい"
        if k == "yaru":
            su.shinai(self.dai, u.tokoro, row, u.erabu)
        self.dai.ugokasu(u.ban, {**u.jou(), **({"bun": ji} if ji else {})})
        if ji:      # 質問の済みは最後に付ける。途中で切れたら、もう一度答えられる
            self.dai.kiroku(b, ji)
            self.dai.kiroku(b, {"kae": row["id"], "sumi": True, "kotae": ji["w"]})
        self.chuu[u.kagi()] = u
        self.shimesu(u, "送っている" if k == "yaru" else "案を作っている" if k == "an" else "調べている")
        u.thread = threading.Thread(target=self._hashiru, args=(u,), name="bot-" + u.id, daemon=True)
        try:
            u.thread.start()
        except RuntimeError:
            self._shippai(u, NG)
            self._owaru(u)
            raise ValueError(NG) from None
        return {"ok": True, "w": "受け付けた", **({k: u.id} if k in TAME else {})}

    def _dasu_heya(self, u: Kai) -> Obj | None:
        """結果を出すグループ。メンバーから外れたか、アーカイブした所には出さない。"""
        g = self.dai.fu.get(u.b, {}).get("dasu", {}).get(u.s, "")
        return next((x for x in self.dai.heya if x["id"] == g and not x.get("archive") and u.b in x["men"]), None)

    def _dasu(self, u: Kai) -> None:
        """仕事が全部終わってから、終わり方の決まった結果をグループに出す。動いている間に出し先を替えたら、出さない。"""
        row, heya = self.dai.by_id[u.b].get(u.id), self._dasu_heya(u)
        if not row or not u.heya or not heya or heya["id"] != u.heya["id"] or not shirase(row, u.shi):
            return
        try:
            self.hanashi.dasu(u.b, row, heya["id"])
        except (OSError, ValueError, KeyError) as e:        # 仕事の結果は、もう保存してある
            logging.error("結果をグループに出せなかった (%s)", type(e).__name__)

    def dasu_togire(self, b: str, s: str, n: str) -> None:
        """起動し直す前に途中で終わった仕事も、結果を出すグループに出す。ここからは、ほかの bot に頼まない。"""
        row, u = self.dai.by_id[b].get(n), Kai("ugokasu", "", b, s, id=n)
        shi = next((x for x in self.dai.bot(b, True)["shigoto"] if x["id"] == s), None)
        heya = self._dasu_heya(u)
        if row and shi and heya and shirase(row, shi) and all(x.get("moto") != [b, n] for x in self.dai.log[heya["id"]]):
            try:
                self.hanashi.dasu(b, {**row, "yobu": []}, heya["id"])
            except (OSError, ValueError, KeyError) as e:        # 出せなくても、起動は止めない
                logging.error("途中で終わった結果をグループに出せなかった (%s)", type(e).__name__)

    def _saki(self, u: Kai) -> None:
        if heya := self._dasu_heya(u):
            u.heya, u.nokori = deepcopy(heya), heya["kai"]
            u.men = deepcopy([m for m in self.hanashi.men(heya) if m["id"] != u.b])

    def _kiku(self, u: Kai, w: str, aite: dict[str, Obj], kigen: float) -> Obj:
        for n in range(2):
            u.tomeru_ka()
            byou = kigen - time.monotonic()
            if byou <= 0:
                raise TimeoutError
            try:
                answer = self.ai.kiku(w, u.era(), byou, u.tome)
                u.tomeru_ka()
                if time.monotonic() >= kigen:
                    raise TimeoutError
                x = ko.yomitoru(answer)
                if u.k == "an":
                    return {**ko.an(x, self.ai.era, u.w), "moto": u.moto}
                return ko.kotae(x, aite, u.k == "tanomu" and not u.kara and bool(OBOE.search(u.nama)), nagai=u.k == "tanomu",
                                men={m["id"]: m["na"] for m in u.men} if u.nokori else None)
            except ValueError as e:
                if n:
                    # 詳しい文は AI に向けた物なので、画面には出さない。
                    logging.warning("聞き直しても答えの形が違った (%s) %s", u.era()[0], e)
                    raise ValueError("聞き直しても、AI の答えを読み取れなかった") from None
                self.shimesu(u, "答えの形を直すように聞き直している")
                w += f"\n前の答えは使えなかった。{e}。内容を直して JSON 1 個だけをもう一度返す。"
        raise ValueError(NG)

    def _kangaeru(self, u: Kai) -> Obj:
        if u.k == "an":
            return self._kiku(u, ko.an_tayori(u.w, self.ai.era), {}, time.monotonic() + 1800)
        with self.lock:
            # 送った頼みは、どの bot がどこで送った分でも、二重にしない。
            te = sorted((x for l in self.dai.log.values() for x in l if x.get("te")), key=lambda x: x["t"])
            log = deepcopy(kako(self.dai.log.get(u.b, []), "" if u.h else u.oya, bot=True, shigoto=u.s))
        kaiwa = not u.shi
        miru = ([m for job in u.bot["shigoto"] for m in job["miru"]] if kaiwa else u.shi["miru"])
        if any(m["id"] in ("tomatta", "session") and m["v"] in ("mai", "yobu") for m in miru):
            self.shimesu(u, "セッションを読んでいる")
        naka, aite = atsumeru(self.ts, miru, te, kaiwa)
        u.tomeru_ka()
        self.shimesu(u, "考えている")
        kigen = time.monotonic() + 60 * u.shi.get("nagai_fun", 30)
        if u.jidou and u.shi.get("saki"):
            w = ko.CHUUI + '\n条件に当てはまるか {"ugokasu":true} か {"ugokasu":false} だけで答える。\n'
            x = ko.yomitoru(self.ai.kiku(w + bun({"条件": u.shi["saki"], "読む物": naka}),
                                        u.era(), kigen - time.monotonic(), u.tome))
            if x.keys() != {"ugokasu"} or type(x["ugokasu"]) is not bool:
                raise ValueError("自動で動かす条件を確かめられなかった")
            if not x["ugokasu"]:
                return {"owari": "tobashi", "w": "条件に当てはまらないので、始めなかった", "te": [], "mono": [], "oboe": []}
        w = (self.hanashi.tayori(u, naka) if u.k == "tanomu" else
             ko.tayori(u.bot, u.shi, u.w, log, naka, u.jidou, u.men if u.nokori else None))
        r = self._kiku(u, w, aite, kigen)
        if u.shi.get("yame", {}).get("k") != "jouken":
            r.pop("yame", None)
        r["te"] = su.shiwake(r["te"], u.bot, aite)
        naze = []
        if r["mono"] and su.hani(u.bot, "mono") != "jibun":
            r["mono"], naze = [], [su.SHINAI]
        naze = [t["kekka"] for t in r["te"] if t["st"] == "shinai"][:1] or naze
        if naze:        # 会話では、返事の全文を消さずに書き足す
            r["body"] = "\n\n".join([r["body"], *naze] if r.get("hon") and r["body"] else naze)
        if any(t["st"] == "mada" and t["kiku"] for t in r["te"]):
            r["owari"] = "kiku"
        if u.k == "tame":
            r.update(ok=r["owari"] != "ng", shirasu=shirase(r, u.shi))
        return r

    def _nokosu(self, u: Kai, r: Obj) -> None:
        r["mono"] = [self.dai.mono(u.tokoro, m) for m in r.get("mono", [])]
        if r.get("oboe"):       # グループで覚えた事は、グループの全員が読む。bot とのトークには持ち込まない
            x = deepcopy(self.dai.tokoro(u.tokoro))
            aru = {kurabe(a["w"]) for a in x["oboe"]}       # 同じ文に 2 体が答えると、同じ事を 2 回返してくる
            atarashii: dict[str, str] = {}
            for w in r["oboe"]:
                atarashii.setdefault(kurabe(w), w)
            r["oboe"] = [oboeru(x, w, "会話") for k, w in atarashii.items() if k not in aru]
            (self.dai.kaeru_h if u.h else self.dai.kaeru)(x)
        row = {**u.jou(), **r, "bot": u.b, "t": jidai(), "byou": round(time.time() - u.t0, 2)}
        self.dai.kiroku(u.tokoro, row)

    def sankai(self, b: str, s: str) -> None:
        """自動の仕事が 3 回続けて失敗したら止める。"""
        l = [x for x in self.dai.log[b] if x.get("shigoto") == s and not x.get("jibun")][-3:]
        if len(l) != 3 or any(x["owari"] != "ng" for x in l):
            return
        bot = deepcopy(self.dai.bot(b, True))
        job = next((x for x in bot["shigoto"] if x["id"] == s), None)
        if not job or not job.get("on") or job["itsu"]["k"] == "yobu":
            return
        job["on"] = False
        self.dai.kaeru(bot)
        self.dai.kiroku(b, {"kae": l[-1]["id"], "body": "3 回続けて失敗したので、自動で動かすのを止めた"})

    def _shippai(self, u: Kai, w: str, tometa: bool = False) -> None:
        r = {"owari": "tome" if tometa else "ng", "w": w}
        if u.k in TAME:
            self.kekka[u.k][u.id] = {**r, "ok": False}
        elif u.id in self.dai.by_id[u.tokoro]:
            row = self.dai.by_id[u.tokoro][u.id]
            te = deepcopy(row.get("te", []))
            for t in te:
                if t["st"] == "mada":
                    t.update(st="shinai", kekka="止めたので、していない" if tometa else "途中で止まった")
                elif t["st"] == "chuu":
                    t.update(st="wakaranai", ok=False, wakaranai=1, kekka="届いたか分からない")
            self.dai.kiroku(u.tokoro, {"kae": u.id, **r, "te": te, **yobu_nashi(row)})
        else:
            self._nokosu(u, r)

    def ijou_ni(self, u: Kai) -> None:
        self.ijou[u.tokoro] = {**u.jou(), "ok": False, "owari": "ng", "t": jidai(), "w": "途中で止まり、記録を保存できなかった"}

    def _hashiru(self, u: Kai, tsugi: bool = True) -> None:
        try:
            try:
                self._ikkai(u)
            except Exception as e:
                tome = isinstance(e, InterruptedError) or u.tome.is_set()
                if tome:
                    w = TOMETA
                elif isinstance(e, TimeoutError):
                    w = "時間の上限を過ぎたので、途中で止めた"
                elif isinstance(e, (RuntimeError, ValueError)) and not isinstance(e, UnicodeError):
                    w = str(e)[:300] or NG
                else:
                    logging.error("仕事が途中で止まった (%s)", type(e).__name__)
                    w = NG
                with self.lock:
                    self._shippai(u, w, tome)
            with self.lock:
                if u.s and u.k not in TAME:
                    self.sankai(u.b, u.s)
                if u.k == "ugokasu":
                    self._dasu(u)
                self.dai.owatta(u.ban)
        except Exception as e:
            # 保存できなくても、画面で「動いている」「問題なし」にはしない。未完の受領は起動時に復旧する。
            logging.error("記録の保存に失敗 (%s)", type(e).__name__)
            with self.lock:
                self.ijou_ni(u)
                if u.k in TAME:
                    self.kekka[u.k][u.id] = self.ijou.pop(u.tokoro)
        finally:
            with self.lock:
                self._owaru(u, tsugi)

    def _ikkai(self, u: Kai) -> None:
        u.tomeru_ka()
        self.waku(u)
        if u.k == "tanomu":
            with self.lock:     # 空きを待っている間に、グループから外れたり、設定が変わったりする
                men = [x["id"] for x in self.hanashi.men(self.dai.heya_(u.h, True))] if u.h else [u.b]
                if w := ikenai(u.b, u.kara if u.h else "", men):
                    self._nokosu(u, {"owari": "tobashi", "w": w})
                    return
                u.bot = deepcopy(self.dai.bot(u.b))
            self.tashikameru(u.bot, u.era())
        if u.k != "yaru":
            r = self._kangaeru(u)
            with self.lock:
                u.tomeru_ka()
                if u.k in TAME:
                    self.kekka[u.k][u.id] = r
                    return
                self._nokosu(u, r)
                u.erabu = {i for i, t in enumerate(r["te"]) if t["st"] == "mada" and not t["kiku"]}
        if u.erabu:
            self.shimesu(u, "送っている")
            h = u.tokoro
            row = self.dai.by_id[h][u.id]
            self.suru.ugokasu(u.b, row, u.erabu, u.tome, u.k == "yaru", h)
            with self.lock:
                u.tomeru_ka()
                if any(t["st"] in ("dame", "wakaranai") for t in row["te"]):
                    self.dai.kiroku(h, {"kae": row["id"], "owari": "ng", "w": "終わらなかった仕事がある。結果を確かめてほしい", **yobu_nashi(row)})
                elif not su.mada(row) and not row.get("toi") and any(t["st"] == "furui" for t in row["te"]):
                    # 相手が先に進んだので見送った分は、失敗に数えない。質問が残っている回は、答えるまで済みにしない。
                    self.dai.kiroku(h, {"kae": row["id"], "owari": "deki", "w": "見送った仕事がある", "sumi": True})
                elif not su.mada(row) and not row.get("toi") and row["owari"] == "kiku":
                    self.dai.kiroku(h, {"kae": row["id"], "sumi": True})

    def _owaru(self, u: Kai, tsugi: bool = True) -> None:
        """2 回呼んでもよい。あとから同じ番号で始まった分は消さない。"""
        if self.chuu.get(u.kagi()) is not u:
            return
        del self.chuu[u.kagi()]
        if u.betsu():
            self.kai = {i: x for i, x in self.kai.items() if i != u.id}
        else:
            self.ugo = {b: x for b, x in self.ugo.items() if b != u.b}
        self.dai.v += 1
        if tsugi and u.b:
            self.hanashi.tsugi(u.b)

    def owaru(self) -> None:
        with self.lock:
            self.owari = True
            active = list(self.chuu.values())
            for u in active:
                u.tome.set()
            threads = {u.thread for u in active if u.thread} | set(self.hanashi.owaru())
        for t in threads:
            t.join()
