"""会話。1 つの話は 1 本の流れで進み、呼ばれた bot が順に答える。別の話は同時に進む。"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import bot_heya as hy
from . import bot_kotae as ko
from . import bot_suru as su
from .bot_dai import Obj, bango, jidai, sagasu
from .bot_settei import ai_ok

if TYPE_CHECKING:
    from .bot_ugokasu import Kai, Ugokasu

ERABU = ("Claude", "claude-haiku-5-5", "low")   # だれが答えるかを選ぶだけの、軽い呼び出し
ERABU_BYOU = 90.0
Kagi = tuple[str, str]


def ikenai(b: str, kara: str, men: Iterable[str]) -> str:
    """答え始める直前に見る。b は答える bot、kara は頼んだ bot、men はいま答えられるメンバー。"""
    if b not in men:
        return "いまこのグループで答えられないので、始めなかった"
    return "頼んだ bot がいまこのグループにいないので、始めなかった" if kara and kara not in men else ""


@dataclass
class Banme:
    """次に答える bot と、その文。kara が空なら本人の文、入っていれば、頼んだ bot。"""
    b: str
    w: str
    kara: str = ""


@dataclass
class Machi:
    """まだ答えていない文 1 件。id は、最初の返事の行の番号になる。"""
    ban: str
    w: str = ""
    nama: str = ""      # 本人が書いた文そのもの。「覚える」は、これだけで判断する
    aite: list[str] = field(default_factory=list)       # 受け付けた時に決めた、答える bot。あとで名前が変わっても替えない
    zenin: bool = False
    jun: list[Banme] = field(default_factory=list)      # bot が頼んだ続き
    gyou: str = ""      # 会話に出した、本人の文の行
    tazu: list[str] = field(default_factory=list)       # 一緒に読む行。質問への答えなら、その質問
    tomari: str = ""    # 「続ける」を押した行
    nuki: set[str] = field(default_factory=set)         # 待っている間にアーカイブした bot。元に戻しても、この文には答えさせない
    id: str = field(default_factory=bango)

    def saki(self) -> tuple:
        """続けて書いた文は、宛先が同じ物だけを 1 回にまとめる。"""
        return tuple(self.aite), self.zenin, frozenset(self.nuki), self.id if self.jun else ""

    def ate(self) -> Obj:
        """受け付けた時に決めた宛先。読まれないまま終わったら文の行に残し、もう一度頼むときに使う。"""
        return {"aite": self.aite, "zenin": self.zenin}

    def moto(self) -> list[str]:
        """この文の行と、一緒に読む行。返事に残し、スレッドと「もう一度頼む」で使う。"""
        return [i for i in (*self.tazu, self.gyou) if i]


@dataclass
class Wa:
    h: str
    oya: str
    machi: list[Machi] = field(default_factory=list)
    tome: threading.Event = field(default_factory=threading.Event)
    l: list[Machi] = field(default_factory=list)        # いま答えている文
    ima: list[Kai] = field(default_factory=list)
    thread: threading.Thread | None = None


class Hanashi:
    def __init__(self, u: Ugokasu, kai: Callable[..., Kai]):
        self.u, self.dai, self.lock, self.kai = u, u.dai, u.lock, kai
        self.wa: dict[Kagi, Wa] = {}

    # ---- 受け付け (ロックの中で呼ぶ)

    def men(self, heya: Obj) -> list[Obj]:
        """いま答えられるメンバー。アーカイブした bot と、あとからウェブを足した bot は外す。"""
        l = [b for b in self.dai.bots if b["id"] in heya["men"] and not b.get("archive") and not hy.web(b)]
        return sorted(l, key=lambda b: heya["men"].index(b["id"]))

    def _kotaerareru(self, wa: Wa, heya: Obj) -> list[Obj]:
        return deepcopy([b for b in self.men(heya) if all(b["id"] not in m.nuki for m in wa.l)])

    def uketoru(self, o: Obj) -> Obj:
        """本人の文。動いている間でも受け取り、いまの返事のあとで続けて読む。"""
        h, oya = o.get("b", ""), o.get("oya", "")
        w = ko.moji(o.get("w"), 8000, "頼む事")
        x, aite, zenin = self.dai.tokoro(h), [], False
        if self.dai.is_heya(h):
            men = self.men(x)
            if not men:
                raise ValueError("答えられるメンバーがいない。グループの設定でメンバーを選んでほしい")
            aite, zenin = hy.yobareta(w, men, [b for b in self.dai.bots if b not in men])
        else:
            self.u.tashikameru(x, (x["ai"], x["mo"], x["ef"]))
        if oya and (moto := sagasu(self.dai.log[h], oya)) and (moto.get("oya") or "kiri" in moto):
            raise ValueError("返信する文を選び直してほしい")
        return self._jibun(h, oya, w, Machi(o["ban"], w, w, aite, zenin))

    def kotaeru(self, o: Obj, row: Obj) -> Obj:
        """会話で bot が聞いた事への答え。聞いた bot が続きを答える。"""
        h, v = o["b"], ko.moji(o.get("v"), 4000, "答え")
        x, heya = self.dai.tokoro(h), self.dai.is_heya(h)
        b = row.get("b") or h
        self.dai.bot(b)
        if heya and all(m["id"] != b for m in self.men(x)):
            raise ValueError("質問した bot は、いまこのグループで答えられない。メンバーに戻してから答えてほしい")
        w = self._kotae_bun(row, v)
        r = self._jibun(h, hy.sure(self.dai.log[h], row, heya), v, Machi(o["ban"], w, "", [b] if heya else [], tazu=[row["id"]]))
        self.dai.kiroku(h, {"kae": row["id"], "sumi": True, "kotae": v})    # 受け付けられなかったら、もう一度答えられる
        return r

    @staticmethod
    def _kotae_bun(row: Obj, v: str) -> str:
        return f"質問「{row['toi']['w']}」への答えは「{v}」。この続きを進めてほしい"

    def mou(self, o: Obj) -> Obj:
        """失敗か停止で終わった返事と、止めて読まれなかった文を、もう一度頼む。会話に同じ文は増やさない。"""
        h = o["b"]
        x, heya, log = self.dai.tokoro(h), self.dai.is_heya(h), self.dai.log[h]
        row = sagasu(log, o["n"])
        yomazu = row.get("jibun") and row.get("yomazu")
        ids = [*row.get("tazu", []), *([row["id"]] if yomazu else [])]
        l = sorted((y for y in log if y["id"] in ids), key=lambda y: ids.index(y["id"]))
        bun = [y for y in l if y.get("jibun")]
        if not bun or row.get("mou") or not yomazu and row.get("owari") not in ("ng", "tome"):
            raise ValueError("もう一度頼める文が無い")
        # 初めに渡した文と同じ物を組む。答えになるのは、質問のすぐ後ろの文だけ。
        toi, tsugi, kaku, nama, aite, zenin = None, None, [], [], [], False
        for y in l:
            if y.get("toi"):
                toi = tsugi = y
            elif y.get("jibun"):
                kaku.append(self._kotae_bun(tsugi, y["w"]) if tsugi else y["w"])
                nama += [] if tsugi else [y["w"]]
                tsugi = None
        w = "\n\n".join(kaku)
        if heya:
            men = self.men(x)
            if (yomazu or not row.get("b")) and "aite" in row:        # 受け付けた時に決めた宛先のまま。あとで名前が変わっても替えない
                aite, zenin = row["aite"], row["zenin"]
                if any(all(m["id"] != b for m in men) for b in aite):
                    raise ValueError("呼んだ bot が、いまこのグループで答えられない。メンバーに戻してから頼んでほしい")
            elif b := (toi or row).get("b", ""):
                aite = [b]
                if all(m["id"] != b for m in men):
                    raise ValueError("この bot は、いまこのグループで答えられない。メンバーに戻してから頼んでほしい")
            else:
                aite, zenin = hy.yobareta(w, men, [b for b in self.dai.bots if b not in men])
            if not men:
                raise ValueError("答えられるメンバーがいない。グループの設定でメンバーを選んでほしい")
        else:
            self.u.tashikameru(x, (x["ai"], x["mo"], x["ef"]))
        n = bun[-1]["id"]
        oya = hy.sure(log, row, heya)
        self._oku(h, oya, Machi(o["ban"], w, "\n\n".join(nama), aite, zenin, gyou=n, tazu=[i for i in ids if i != n]))
        self.dai.kiroku(h, {"kae": row["id"], **({"yomazu": 0} if yomazu else {"mou": 1})})
        return {"ok": True, "w": "もう一度頼んだ", "oya": oya}

    def tsuzukeru(self, o: Obj) -> Obj:
        """回数の上限で止めた、bot どうしのやりとりの続き。"""
        h = self.dai.heya_(o["b"])["id"]
        row = sagasu(self.dai.log[h], o["n"])
        if not row.get("tomari") or row.get("sumi"):
            raise ValueError("この続きはもう始めたか、残っていない")
        self._oku(h, row["oya"], Machi(o["ban"], jun=[Banme(y["b"], y["w"], y["kara"]) for y in row["tomari"]], tomari=row["id"]))
        self.dai.kiroku(h, {"kae": row["id"], "sumi": True})
        return {"ok": True, "w": "続ける"}

    def dasu(self, b: str, row: Obj, g: str) -> None:
        """仕事の結果を、グループに新しい話として出す。確認と質問は、bot とのトークに残す。"""
        n = bango()
        mono = [self.dai.mono(g, self.dai.yomu_mono(b, m["id"])) for m in row.get("mono", [])]
        # 失敗した回と止めた回からは、ほかの bot に頼まない。
        yobu = [] if row["owari"] in ("ng", "tome") else row.get("yobu", [])
        out = {**{k: row[k] for k in ("k", "na", "t0", "byou", "owari", "w", "body", "li") if k in row}, **({"yobu": yobu} if yobu else {})}
        self.dai.kiroku(g, {**out, "id": n, "h": g, "b": b, "bot": b, "t": jidai(), "mono": mono, "te": [], "oboe": [],
                            "moto": [b, row["id"]], **({"kakunin": 1} if row.get("toi") or any(t["st"] == "mada" and t["kiku"] for t in row.get("te", [])) else {})})
        self.dai.kiroku(b, {"kae": row["id"], "dashita": g})      # 知らせの数は、グループの側だけで数える
        if yobu:
            self._oku(g, n, Machi(bango(), jun=[Banme(y["b"], y["w"], b) for y in yobu]))

    def _jibun(self, h: str, oya: str, w: str, m: Machi) -> Obj:
        n, heya = bango(), self.dai.is_heya(h)
        m.gyou = n
        bun = {"id": n, "bot": h, "t": jidai(), "jibun": True, "w": w, **({"h": h} if heya else {}), **({"oya": oya} if oya else {})}
        oya = oya or (n if heya else "")
        self._oku(h, oya, m, bun)
        return {"ok": True, "w": "受け付けた", "n": n, "oya": oya}

    def _oku(self, h: str, oya: str, m: Machi, bun: Obj | None = None) -> None:
        u = self._kai(h, oya, m)
        # 文も受領と一緒に書く。このあとで切れても、次の起動で文と「途中で止まった」がそろう。
        self.dai.ugokasu(m.ban, {**u.jou(), "machi": m.ate(), **({"bun": bun} if bun else {}), **({"tomari": m.tomari} if m.tomari else {})})
        if bun:
            self.dai.kiroku(h, bun)
        wa = self.wa.setdefault((h, oya), Wa(h, oya))
        wa.machi.append(m)
        if not wa.thread:
            self._hajimeru(wa)

    def _kai(self, h: str, oya: str, m: Machi) -> Kai:
        heya = self.dai.is_heya(h)
        return self.kai("tanomu", m.ban, "" if heya else h, id=m.id, h=h if heya else "", oya=oya, matsu=True,
                        tazu=m.moto())

    def tsugi(self, b: str) -> None:
        """仕事が終わった。待っていた会話があれば始める。"""
        wa = self.wa.get((b, ""))
        if wa and not wa.thread and not self.u.owari:
            self._hajimeru(wa)

    def _hajimeru(self, wa: Wa) -> None:
        if self.u.owari or not wa.oya and wa.h in self.u.chuu:
            return      # この bot の仕事が終わったら、tsugi が始める
        wa.thread = threading.Thread(target=self._hashiru, args=(wa,), name=f"hanashi-{wa.h}-{wa.oya}", daemon=True)
        self._toru(wa)
        try:
            wa.thread.start()
        except RuntimeError:
            for u in wa.ima:
                self.u._shippai(u, "始められなかった。もう一度送ってほしい")
                self.u._owaru(u)
            for m in [*wa.l, *wa.machi]:
                self.dai.owatta(m.ban)
            self.wa.pop((wa.h, wa.oya), None)

    def _toru(self, wa: Wa) -> list[Machi]:
        """たまった文を、宛先が同じ分だけまとめて受け取り、すぐ画面に「考えている」を出す。"""
        n = next((i for i, m in enumerate(wa.machi) if m.saki() != wa.machi[0].saki()), len(wa.machi))
        wa.l, wa.machi = wa.machi[:n], wa.machi[n:]
        wa.tome = threading.Event()
        u = self._kai(wa.h, wa.oya, wa.l[-1])
        u.thread = wa.thread
        wa.ima = [u]
        self.u.chuu[u.kagi()] = u
        self.u.shimesu(u, "考えている" if u.b else "だれが答えるか決めている")
        return wa.l

    def tomeru(self, h: str, oya: str | None) -> bool:
        """oya が None なら、その所の話を全部止める。まだ始めていない文も外す。"""
        l = [wa for (a, b), wa in self.wa.items() if a == h and (oya is None or b == oya)]
        for wa in l:
            wa.tome.set()
            for u in wa.ima:
                u.tome.set()
                if u.kagi() in self.u.chuu:
                    self.u.shimesu(u, "止めている")
        for wa in l:
            machi, wa.machi = wa.machi, []
            if not wa.thread:
                del self.wa[wa.h, wa.oya]
            for m in machi:
                if m.gyou:          # 読まれないまま終わる文。もう一度頼めるように残す
                    mae, ate = self.dai.by_id[wa.h][m.gyou], m.ate()
                    if mae.get("yomazu") and m.aite:        # 失敗した 2 体を続けて頼み直した。1 つの文に、両方の宛先を残す
                        ate["aite"] = list(dict.fromkeys([*mae.get("aite", []), *m.aite]))
                    self.dai.kiroku(wa.h, {"kae": m.gyou, "yomazu": 1, "tazu": m.tazu, **ate})
                elif m.tomari:      # まだ始めていない「続ける」は、押す前に戻す
                    self.dai.kiroku(wa.h, {"kae": m.tomari, "sumi": False})
                self.dai.owatta(m.ban)
        return bool(l)

    def nuku(self, b: str) -> None:
        """アーカイブした bot を、いまある話から外す。あとから書いた文には、元に戻せば答える。"""
        for wa in self.wa.values():
            for m in [*wa.l, *wa.machi]:
                m.nuki.add(b)

    # ---- 流れ (話ごとに 1 本のスレッド)

    def _hashiru(self, wa: Wa) -> None:
        while True:
            try:
                self._mawasu(wa)
            except Exception as e:
                w = str(e) if isinstance(e, ValueError) and not isinstance(e, UnicodeError) else ""
                if not w:
                    logging.error("会話が途中で止まった (%s)", type(e).__name__)
                self._akirameru(wa, w or "途中で止まった。もう一度書いてほしい")
            with self.lock:
                for u in wa.ima:
                    self.u._owaru(u, tsugi=False)
                if self.u.owari:        # 残した文は、次に起動したときに「途中で止まった」と出る
                    self.wa.pop((wa.h, wa.oya), None)
                    return
                if not wa.machi:
                    self.wa.pop((wa.h, wa.oya), None)
                    return
                if not wa.oya and wa.h in self.u.chuu:
                    wa.thread = None
                    return
                self._toru(wa)

    def _akirameru(self, wa: Wa, w: str) -> None:
        with self.lock:
            for u in wa.ima:
                if u.kagi() not in self.u.chuu:
                    continue
                try:
                    self._shippai(wa, u, w, u.tome.is_set())
                    self.dai.owatta(u.ban)
                except Exception as e:
                    logging.error("記録の保存に失敗 (%s)", type(e).__name__)
                    self.u.ijou_ni(u)

    def _shippai(self, wa: Wa, u: Kai, w: str, tometa: bool = False) -> None:
        self.u._shippai(u, w, tometa)
        if not u.b:         # 答える bot が決まる前に終わった。頼み直しが文を読み直さないように、宛先を残す
            self.dai.kiroku(u.tokoro, {"kae": u.id, **wa.l[0].ate()})

    def _mawasu(self, wa: Wa) -> None:
        l, u = wa.l, wa.ima[0]
        u.tazu = tazu = [i for m in l for i in m.moto()]
        with self.lock:
            if len(l) > 1:
                self.dai.ugokasu(u.ban, {**u.jou(), "machi": l[-1].ate()})
            for m in l[:-1]:
                self.dai.owatta(m.ban)      # まとめて読むので、最後の 1 件の番号で続ける
        w = "\n\n".join(m.w for m in l if m.w)
        u.nama = "\n\n".join(m.nama for m in l if m.nama)
        if not u.h:
            u.w = w
            self._hitori(wa, u)
            return
        jun, douji, mita = [x for m in l for x in m.jun], False, set()
        if w:
            dare, douji = self._dare(wa, u, l[0], w)
            jun = [Banme(b, w) for b in dare]
        else:                   # 前の回で頼んだ分の続き。もう済んだ頼みは、繰り返さない
            with self.lock:
                mita = {(y["b"], y["w"]) for x in hy.wa(self.dai.log[wa.h], wa.oya) for y in x.get("yobu", [])}
        kai, tsukatta, hajime = 0, False, bool(jun)
        while jun and not wa.tome.is_set():
            # メンバーと設定は、答えている間に変わる。次の bot を始める直前に、毎回読み直す。
            # 続きの文が来ていないかも、始めるのと同じロックの中で見る。
            with self.lock:
                if wa.tome.is_set():
                    break
                if any(m.w for m in wa.machi):      # 本人が続きを書いた。bot どうしの頼みはやめて、先に読む
                    jun = [x for x in jun if not x.kara]
                    if not jun:
                        break
                heya = deepcopy(self.dai.heya_(wa.h))
                men = {m["id"]: m for m in self._kotaerareru(wa, heya)}
                n = len(jun) if douji else 1
                ima, jun, douji = jun[:n], jun[n:], False
                for x in ima:
                    if w1 := ikenai(x.b, x.kara, men):
                        self._inai(wa, x, w1)
                if not (ima := [x for x in ima if not ikenai(x.b, x.kara, men)]):
                    continue
                if ima[0].kara:
                    if kai >= heya["kai"]:
                        self._tomari(wa, kai, [*ima, *jun])
                        break
                    kai += 1
                us = []
                for x in ima:
                    if tsukatta:
                        u = self._kai(wa.h, wa.oya, Machi(bango()))
                        u.nama, u.thread = wa.ima[0].nama, wa.thread
                    tsukatta = True
                    u.b, u.w, u.kara, u.tazu = x.b, x.w, x.kara, [] if x.kara else tazu
                    # 上限に来ても頼む事は書かせ、始める前に止めて「続ける」に残す。
                    u.heya, u.men, u.nokori = heya, [m for i, m in men.items() if i != x.b], heya["kai"]
                    u.issho = [] if x.kara else [self._na(y.b) for y in [*ima, *jun] if y is not x and not y.kara]
                    us.append(u)
                wa.ima = us
                rows = self.yomimono(us[0]) if len(us) > 1 else None
                for x in us:
                    x.rows = rows
                    ato = [y.b for y in jun if not y.kara] if x is us[-1] and not x.kara else []
                    self.dai.ugokasu(x.ban, {**x.jou(), **({"ato": ato} if ato else {})})        # 途中で切れたら、答え始めた bot と、後に続く bot のそれぞれに「途中で止まった」を出す
                    self.u.chuu[x.kagi()] = x
                    self.u.shimesu(x, "考えている")
            for y in self._narande(wa, us):
                if any(x.b == y.b and not x.kara for x in jun):
                    continue    # このあと同じ文に答える
                if (y.b, y.w) not in mita:
                    mita.add((y.b, y.w))
                    jun.append(y)
        if tsukatta and wa.tome.is_set():
            with self.lock:
                for x in jun:
                    if not x.kara:
                        self._inai(wa, x, "自分で止めた", "tome", tazu)
        if not tsukatta:
            with self.lock:
                if wa.tome.is_set():
                    self._shippai(wa, u, "自分で止めた", True)
                elif w and not hajime and not self._kotaerareru(wa, self.dai.heya_(wa.h, True)):
                    self._shippai(wa, u, "答えられるメンバーがいない")
                self.dai.owatta(u.ban)

    def _hitori(self, wa: Wa, u: Kai) -> list[Banme]:
        """1 体が答える。記録・後始末・止めたときの行は、仕事を動かすときと同じ。"""
        try:
            with self.lock:
                u.bot = deepcopy(self.dai.bot(u.b))
            self.u.tashikameru(u.bot, u.era())
        except ValueError as e:
            with self.lock:
                self.u._shippai(u, str(e))
                self.dai.owatta(u.ban)
                self.u._owaru(u, tsugi=False)
            return []
        self.u._hashiru(u, tsugi=False)
        with self.lock:
            row = self.dai.by_id[u.tokoro].get(u.id, {})
        return [Banme(y["b"], y["w"], u.b) for y in row.get("yobu", [])]

    def _narande(self, wa: Wa, us: list[Kai]) -> list[Banme]:
        if len(us) == 1:
            return self._hitori(wa, us[0])
        kekka: list[list[Banme]] = [[] for _ in us]

        def hitori(i: int) -> None:
            kekka[i] = self._hitori(wa, us[i])

        # 終わりを待つのは、話のスレッドだけ。始まる前の子を、終了の側から待たせない。
        ts = [threading.Thread(target=hitori, args=(i,), name="bot-" + u.id, daemon=True) for i, u in enumerate(us)]
        for i, t in enumerate(ts):
            try:
                t.start()
            except RuntimeError:
                hitori(i)
        for t in ts:
            if t.ident:
                t.join()
        return [y for l in kekka for y in l]

    def _inai(self, wa: Wa, x: Banme, w: str, owari: str = "tobashi", tazu: Iterable[str] = ()) -> None:
        """待っている間にグループから外れたか、始める前に止めた。ほかの bot に回さず、答えていない事を残す。"""
        self.dai.kiroku(wa.h, {"id": bango(), "h": wa.h, "oya": wa.oya, "b": x.b, "k": "tanomu", "na": "会話", "t": jidai(),
                               "owari": owari, "w": w, **({"kara": x.kara} if x.kara else {}), **({"tazu": [*tazu]} if tazu else {})})

    def _tomari(self, wa: Wa, kai: int, jun: list[Banme]) -> None:
        with self.lock:
            self.dai.kiroku(wa.h, {
                "id": bango(), "h": wa.h, "oya": wa.oya, "b": "", "k": "tanomu", "na": "会話", "t": jidai(), "owari": "tobashi",
                "w": f"{kai} 回続いたので、ここで止めた" if kai else "bot どうしのやりとりは、しない設定にしてある",
                "tomari": [{"b": x.b, "w": x.w, "kara": x.kara} for x in jun if x.kara]})

    # ---- だれが答えるか

    def _dare(self, wa: Wa, u: Kai, m: Machi, w: str) -> tuple[list[str], bool]:
        with self.lock:
            heya = deepcopy(self.dai.heya_(wa.h))
            men = self._kotaerareru(wa, heya)
            ids = [x["id"] for x in men]
            # 新しく答えた順
            kotaeta = list(dict.fromkeys(x["b"] for x in reversed(hy.wa(self.dai.log[wa.h], wa.oya)) if not x.get("jibun") and x.get("b") in ids))
        if m.aite or m.zenin:
            return (ids if m.zenin else m.aite), m.zenin
        if len(kotaeta) == 1:
            return kotaeta, False
        k = heya["kotaeru"]
        if k == "yobu":
            return [], False
        if k in ids:
            return [k], False
        if k == "zen":
            return ids, True
        if len(ids) < 2:
            return ids, False
        return self._erabu(wa, u, men, w) or kotaeta[:1] or ids[:1], False

    def _erabu(self, wa: Wa, u: Kai, men: list[Obj], w: str) -> list[str]:
        """選べなければ空。会話を止めず、前に答えた bot か、並びの 1 体目に任せる。"""
        try:
            ai_ok(*ERABU, self.u.ai.era)
            self.u.waku(u)
            with self.lock:
                self.u.shimesu(u, "だれが答えるか決めている")
                # 作った物の中身や、まだ送っていない文は、選ぶのに要らない。
                rows = [*hy.hoka(self.dai.log[wa.h], wa.oya), *({k: x[k] for k in ("だれ", "時刻", "文")} for x in self.yomimono(u))]
            x = self.u.ai.kiku(ko.erabu(w, men, rows[-12:]), ERABU, ERABU_BYOU, u.tome)
            return ko.eranda(ko.yomitoru(x), men)
        except InterruptedError:
            return []
        except (ValueError, RuntimeError, TimeoutError, OSError) as e:
            logging.warning("だれが答えるかを選べなかった (%s)", type(e).__name__)
            return []

    # ---- AI に渡す会話

    def yomimono(self, u: Kai) -> list[Obj]:
        """ロックの中で呼ぶ。"""
        def na(b: str) -> str:
            return self._na(b) or "記録"

        def mono(m: Obj) -> str:
            try:
                return self.dai.yomu_mono(u.tokoro, m["id"])["w"]
            except (KeyError, OSError, ValueError):
                return ""

        # まだ読む番が来ていない文は、いまの答えに混ぜない。
        wa = self.wa.get((u.tokoro, u.oya))
        mada = {m.gyou for m in wa.machi} if wa else set()
        return hy.yomimono(hy.kako([x for x in self.dai.log[u.tokoro] if x["id"] not in mada], u.oya, bot=not u.h), na, mono)

    def _na(self, b: str) -> str:
        """AI に渡す bot の名前。本人と同じ名前を付けても、本人の文と取り違えさせない。"""
        na = next((x["na"] for x in self.dai.bots if x["id"] == b), "")
        return na + " (bot)" if na.strip() in ("本人", "本人", "自分") else na

    def tayori(self, u: Kai, naka: str) -> str:
        with self.lock:
            rows = self.yomimono(u) if u.rows is None else u.rows
            hoka = hy.hoka(self.dai.log[u.h], u.oya) if u.h else []
            mae = hy.bunki_mae(self.dai.log[u.b], u.oya, self._na(u.b)) if u.oya and not u.h else []
            kara = (self._na(u.kara) or "ほかの bot") if u.kara else ""
        return ko.hanasu(u.bot, u.shi, u.w, kara, rows, naka, u.heya, u.men, hoka, u.nokori, u.issho, mae=mae)

    def owaru(self) -> list[threading.Thread]:
        l = [wa.thread for wa in self.wa.values() if wa.thread]
        for wa in self.wa.values():
            wa.tome.set()
        return l
