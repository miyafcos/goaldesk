"""画面から送った文の控え。送っている途中の文・届いてまだ読まれていない文・届かなかった文を、どの端末の画面にも、その会話の中に出す。

st  iku     送っている途中 (wa = 待っている理由)
    todoita セッションに届いた。会話の記録に「本人の言葉」として出るまで持っておく
    dame    届かなかった (wa = 理由、waka = 届いたかが分からない)。送り直すか「消す」を押すか、会話の記録に出るまで残る
何も渡っていないと言える一時的な失敗 (返事の mata = やり直してよい秒) は、ここで自動でやり直す。届いたかが分からない物は、送り直さない。
届いたかは、画面に出している「本人の言葉」と同じ物 (kura.py の say) に、その文があるかで決める。どの AI でも同じに使える。
data/mitodoke.json に残すので、送っている途中でサーバーが止まっても、文と結果が消えない
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import traceback
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import kotoba as KO
import kura as KU
import mycmux_yomu as MY
import okuri_moto as OM
import yomu as Y

YAMETA = "止めたので、送らなかった"
MAE = "前に送った文が届くのを待っている"
MOU = "この文は、もう送り直したか、消してある"
TODOITA = "セッションに届いた"
TOJITA = "読まれたのを確かめる前に、セッションが閉じた"
HIRAKI = "読まれる前に、セッションが開き直された"
DENAI = "10 分たっても、会話の記録に出てこない"
TOMETA = "読まれる前に、セッションを止めた"
HAJIMARANAI = "セッションは開いたが、10 分たっても会話が始まらない"
AIDA = (.4, 3.0)                                 # やり直すまでの間 (秒)。1 回ごとに 1.5 倍に延ばす
HIMA = 20                                        # 会話の記録に出ない物 (/compact などのコマンド) を、AI が止まってから、この秒で控えから外す
NAI = 30                                         # セッションが続けてこの秒だけ一覧に無ければ、閉じたとみなす。開いていても、一覧から 1 回だけ抜けることがある
OSOI = 600                                       # AI が止まってこの秒がたっても記録に出ない文は、届いたかが分からない物として出す (送信の前後に動く hook は、長いと 1 分近くかかる)
TOMARI = 30                                      # 止めたあとは、この秒だけ待つ
TASHIKA = 4                                      # 届いたかが分からないとき、返事をする前に、会話の記録に出るのを待つ秒
KAZU = 200                                       # 届かなかった文と、済んだ番号を残す件数

# 控え 1 通。s = 会話 (新しく始める頼みは空)。p・o = 送り方と中身。w = 画面に出す文。n = 新しい会話の名前。t = 送った時刻。t2 = いまの st になった時刻。kazu = 見比べ終えた、本人の言葉の数。mae = 送る前の 30 分にあった、同じ文の時刻。
# in = 文の全部の印 (w は 600 字までで切ってあり、終わりの違いが分からない)。mi = 本人の言葉として出る文か (0 = /compact などの操作、1 = 出る、2 = 画面の言葉には出ないので、kura.py の HOKA と見比べる物)。nai = 一覧から抜けた時刻。mita = 前に見比べたときの、言葉の数。tome = 止めた時刻。pty = 新しく開いたセッションの番号
KARA: dict[str, Any] = {"ban": "", "s": "", "p": "", "o": {}, "w": "", "n": "", "t": 0.0, "st": "iku", "wa": "", "waka": 0, "kazu": 0, "mae": [], "in": "", "mi": 1, "t2": 0.0, "nai": 0.0, "mita": -1, "tome": 0.0, "pty": "", "retsu": 0}

Kekka = dict[str, Any]


class Kaiwa(NamedTuple):
    """会話のいまの様子"""
    say: list[list[Any]]                         # 本人の言葉 [KU.BASE からの分, 文 (600 字まで), 画像の数, 貼り付けた行の数]。長い物には、終わりに全文が付く
    ugoku: bool | None                           # AI が動いているか。セッションが開いていなければ None
    tsunagi: bool = True                         # mycmux の一覧を読めているか。読めなければ、開いているかは分からない
    tometa: bool = False                         # 人が途中で止めた
    saigo: float = 0.0                           # 記録の、いちばん新しい時刻
    rep: float = -1e18                           # AI が最後に返事を終えた時刻 (KU.BASE からの分)
    hoka: Sequence[list[Any]] = ()               # 画面に本人の言葉として出さない頼み (kura.py の HOKA)。並びは say と同じ
    retsu: Callable[[str], int] = lambda w: 0    # AI が作業中に受けて、まだ読んでいない、文 w と同じ文の数
    hiraita: float = 0.0                         # いまのターミナルを開いた時刻 (秒)。分からなければ 0


def tsumeru(w: str) -> str:
    """見比べる字。空白と、頭の記号の全角・半角の違い (okuri_moto.totonoeru と todokeru.okuru が替える) を無くす"""
    return "".join(w.split()).translate({0xff01: "!", 0xff1f: "?", 0xff0f: "/"})


SKILL = re.compile(r"^\s*([/／][a-z][\w:-]*)[ \u3000]+")      # skill の名前。会話の記録では、名前と文が別の行になる


def onaji(w: str, y: str, gyou: bool = True) -> bool:
    """本人の言葉 y に、送った文 w があるか。AI は、続けて送った文を 1 つの言葉にまとめることがある。短い文 (「続き」など) は、ほかの文の一部と取り違えるので、行ごと同じときだけ数える (gyou が偽なら、それも数えない)"""
    t, u = tsumeru(w), tsumeru(y)
    if not t or t == u or len(t) >= 20 and t in u:
        return bool(t)
    a, b = ([x for x in map(tsumeru, SKILL.sub(r"\1\n", s).splitlines()) if x] for s in (w, y))
    if gyou and any(b[n:n + len(a)] == a for n in range(len(b) - len(a) + 1)):
        return True
    n = u.find(t[:20]) if len(y) > 550 and len(t) >= 20 else -1      # 長い言葉は 600 字までで切ってある (kotoba.py の hanasu)
    return n >= 0 and t.startswith(u[n:])


def mieru(w: str) -> int:
    """本人の言葉として、会話の記録に出る文か。0 = /compact などの操作。1 = 出る。2 = 画面の言葉には出ない頼み (名前だけの skill・自動の文と同じ書き出しの文・画像だけ)"""
    m = re.match(r"\s*/([a-z][\w:-]*)\s*(\S?)", w)
    if m:
        return 0 if m[1] in Y.SOUSA else 1 if m[2] else 2
    return 1 if KO.dare(w) == "you" and KO.hanasu(w)[0] else 2


def fukumu(w: str, y: str) -> bool:
    """文 y が、前に送った文 w をまるごと含むか (書き足して送り直した)。言い回しが似ているだけの文は、別の用件かもしれないので含めない。短い文 (「続けて」「2」など) は、ほかの文の一部と取り違えるので、同じ文のときだけ"""
    a, b = tsumeru(w), tsumeru(y)
    return a == b or len(a) >= 10 and a in b


def kotoba(z: Kaiwa, mi: int) -> list[list[Any]]:
    """文を見比べる、記録の言葉。mi = 2 の頼みは、画面に出さない物も見る"""
    return z.say if mi != 2 else sorted([*z.say, *z.hoka], key=lambda y: float(y[0]))


def zenbun(o: dict[str, Any]) -> str:
    """頼み o で送る文の全部"""
    return " ".join(x for x in (f"/{o['waza']}" if o.get("waza") else "", OM.totonoeru(str(o.get("w") or ""))) if x)


def shirushi(w: str) -> str:
    return hashlib.sha256(tsumeru(w).encode("utf-8", "replace")).hexdigest()[:12]


def nozoku(l: list[float], mou: list[float]) -> list[float]:
    """l から、mou にある物を 1 つずつ取り除く"""
    r = list(l)
    for t in mou:
        if t in r:
            r.remove(t)
    return r


class Hikae:
    def __init__(self, p: Path | None, kaiwa: Callable[[str], Kaiwa], hajimatta: Callable[[str, float], bool] = lambda pty, t: True) -> None:
        """p = 控えのファイル。None なら残さない (検査用)。hajimatta = 時刻 t に頼んで開いたセッション pty で、会話が始まったか"""
        self.p, self.kaiwa, self.hajimatta = p, kaiwa, hajimatta
        self.kawari = threading.Condition()          # l を読み書きする間と、前の文が終わるのを待つ間
        self.kaku = threading.Lock()                 # ファイルに書くのは 1 つずつ
        self.yame: dict[str, threading.Event] = {}   # 送っている途中の番号 → 「止める」が押された印
        self.l: dict[str, dict[str, Any]] = {}       # 送った順。番号 → todokeru で作る x
        self.sumi: dict[str, str] = {}               # 届いたと分かった番号 → 文の印。サーバーが起動し直したあとに、画面が結果を聞き直す
        self.ato: dict[str, str] = {}                # 送り直した番号 → 送り直した先の番号。消した番号 → 空
        self.deta: list[list[Any]] = []              # 控えの文と結び付けた、本人の言葉 [会話, 文の印, 分]。同じ文を 2 通送ったとき、1 つの言葉を 2 通に数えない
        if p and p.is_file():
            try:
                d = json.loads(self._yomu(p))
                self.l, self.sumi, self.ato, self.deta = {b: {**KARA, **y, "ban": b, "nai": 0.0, "mita": -1} for b, y in d["l"].items()}, dict(d["sumi"]), dict(d["ato"]), list(d["deta"])
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                print("送った文の控えを読めない", type(e).__name__, e, flush=True)
                self.l, self.sumi, self.ato, self.deta = {}, {}, {}, []
                try:
                    p.replace(p.with_name(f"{p.stem}_yomenai_{time.time_ns()}.json"))      # 上書きして消さない
                except OSError as e2:                # 名前も変えられない。サーバーの起動は止めない
                    print("読めない控えの名前を変えられない", type(e2).__name__, e2, flush=True)
        for x in list(self.l.values()):              # 前のサーバーが、送っている途中で止まった
            x["in"] = x["in"] or shirushi(zenbun(x["o"]))
            if x["st"] == "iku":
                self._dame(x, "送っている途中でサーバーが止まった", 1)

    @staticmethod
    def _yomu(p: Path) -> str:
        """ほかのプログラムが開いていて一瞬だけ読めないことがあるので、少し待って読み直す"""
        for _ in range(20):
            try:
                return p.read_text(encoding="utf-8")
            except OSError:
                time.sleep(.25)
        return p.read_text(encoding="utf-8")

    # ---------- 送る ----------
    def todokeru(self, p: str, o: dict[str, Any], f: Callable[[], Kekka | None], tomaru: threading.Event, mata: str = "") -> Kekka | None:
        """f = 1 回送る。同じ会話へ続けて送った物は、送った順に渡す。tomaru = サーバーが止まる前。mata = 「もう一度送る」を押された文の番号"""
        ban, i = str(o.get("ban") or uuid.uuid4())[:64], str(o.get("s") or o.get("tsuzuki") or "")
        bun = zenbun(o)
        x = {**KARA, "ban": ban, "s": i, "p": p, "o": o, "w": KO.hanasu(bun)[0], "in": shirushi(bun), "n": KO.fuseru(str(o.get("n") or ""))[:60], "t": time.time()}
        mae = [str(b) for b in o.pop("kawari", None) or []]      # 届かなかった文を、送った端末の欄から送り直した
        if mae:
            self.ima()                               # そのあとで届いていたと分かった物は、ここで済む
        x["mi"], z = mieru(bun), self._ima(i)
        x["kazu"], x["mae"] = len(z.say), [y[0] for y in kotoba(z, x["mi"]) if y[0] >= KU.mi(x["t"]) - 30 and self._ataru(x, y, [x])]
        retsu = z.retsu(bun) if z.ugoku else 0
        with self.kawari:
            if mata and not self.toru(mata, ban):
                return {"ok": False, "w": MOU, "yame": 1}
            if self._todoita(x, mae):
                self._sumi(x)
                return {"ok": True, "w": TODOITA}
            self._kaeru(x, mae)
            x["retsu"] = max(0, retsu - sum((y["s"], y["in"], y["st"]) == (i, x["in"], "todoita") for y in self.l.values()))      # 本人がターミナルで打った分
            self.l[ban], self.yame[ban] = x, threading.Event()
        r: Kekka | None = {"ok": False, "wakaranai": 1, "w": "サーバーの処理が途中で止まった"}
        try:
            self.nokosu()
            r = self._tsuzukeru(x, mae, f, tomaru)
            x["retsu"] += int((r or {}).get("retsu") or 0)
        except Exception:                            # noqa: BLE001  文を渡したあとで止まったのかもしれない。会話の記録で確かめてから答える
            traceback.print_exc()
        finally:
            t = time.time()
            while r and r.get("wakaranai") and i and not tomaru.is_set() and time.time() - t < TASHIKA:
                if self._deta(x):
                    r = {"ok": True, "w": TODOITA}
                    break
                time.sleep(.3)
            self._owari(x, r)                        # ここを通らないと、同じ会話への次の文が、いつまでも待つ
        return r

    def _todoita(self, x: dict[str, Any], mae: list[str]) -> bool:
        """前に送った文 (番号 mae。ほかの端末で送り直していれば、その先) が、x と同じ文で、もう届いているか"""
        return any(self.sumi.get(self._saki(b)) == x["in"] for b in mae)

    def _kaeru(self, x: dict[str, Any], mae: list[str]) -> dict[str, Any] | None:
        """前に送って届かなかった文の控えを、x に替える。x に前の文が全部入っていなければ、控えは残す。替えた物のうち、届いたかが分からない物を返す"""
        r = None
        for b in map(self._saki, mae):
            if (y := self.l.get(b, {})).get("st") == "dame" and fukumu(zenbun(y["o"]), zenbun(x["o"])):
                self.l.pop(b)
                self.ato[b] = x["ban"]
                r = y if y["waka"] else r
        return r

    def _tsuzukeru(self, x: dict[str, Any], mae: list[str], f: Callable[[], Kekka | None], tomaru: threading.Event) -> Kekka | None:
        yame, t, aida, made = self.yame[x["ban"]], time.time(), AIDA[0], 0.0
        while self._mae(x, mae) and not yame.is_set() and not tomaru.is_set():
            x["wa"] = MAE
            with self.kawari:
                self.kawari.wait(.5)
        with self.kawari:                            # 待っている間に、ほかの端末の「もう一度送る」が終わった
            if self._todoita(x, mae):
                return {"ok": True, "w": TODOITA, "mae": 1}
            if (y := self._kaeru(x, mae)) and y["in"] == x["in"]:
                return {"ok": False, "wakaranai": 1, "w": y["wa"]}
        while True:
            if yame.is_set():
                return {"ok": False, "w": YAMETA, "yame": 1}
            MY.TOMARI.yame, MY.TOMARI.dasu, MY.TOMARI.wa = yame, lambda w: x.update(wa=w), ""      # 送る手順の中の頼み直しも、「止める」でやめ、待っている理由を画面に出す
            try:
                r = f()
            finally:
                MY.TOMARI.yame = MY.TOMARI.dasu = None
            if yame.is_set() and r and not r.get("ok") and not r.get("wakaranai"):
                return {"ok": False, "w": YAMETA, "yame": 1}
            mata = float(r.get("mata") or 0) if r else 0.0
            made = max(made, mata)               # mycmux が開き直されたあとは、入力欄が出るまで、ほかの理由でも断られる。いちばん長い方まで待つ
            if not r or r.get("ok") or r.get("wakaranai") or not mata or time.time() - t > made or tomaru.is_set():
                return r
            x["wa"] = str(r.get("matsu") or "")
            yame.wait(aida)
            aida = min(AIDA[1], aida * 1.5)
            if self._deta(x):                        # 欄に残っていた文を、本人がターミナルで送った
                return {"ok": True, "w": TODOITA}

    def _mae(self, x: dict[str, Any], mae: list[str]) -> bool:
        """同じ会話へ先に送った文か、ほかの端末で送り直した同じ文 (番号 mae の先) が、まだ送っている途中か。x より先に登録した物だけを待つので、2 つの文が互いを待つことは無い"""
        with self.kawari:
            saki = {self._saki(b) for b in mae}
            for y in self.l.values():
                if y is x:
                    break
                if y["st"] == "iku" and (y["ban"] in saki or x["s"] and y["s"] == x["s"]):
                    return True
        return False

    def _owari(self, x: dict[str, Any], r: Kekka | None) -> None:
        with self.kawari:
            self.yame.pop(x["ban"], None)
            if r and r.get("ok"):
                for y in [y for y in self.l.values() if y["st"] == "dame" and (y["s"], y["in"]) == (x["s"], x["in"])]:      # 同じ文を、書き直して送った
                    self.l.pop(y["ban"], None)
                    self.ato[y["ban"]] = x["ban"]
                self._sumi(x)
                x["st"], x["wa"], x["t2"] = "todoita", "", time.time()
                x["pty"] = str(r.get("pty") or "")
                if r.get("mane") or r.get("mae") or not x["s"] and not x["pty"]:
                    self.l.pop(x["ban"], None)
            elif not r or r.get("yame"):             # 送った人が止めた。文は、送った端末の欄に戻る
                x["st"] = "yame"
                self.l.pop(x["ban"], None)
            else:
                self._dame(x, str(r.get("w") or ""), int(bool(r.get("wakaranai"))))
            self.kawari.notify_all()
        self.nokosu()

    def _sumi(self, x: dict[str, Any]) -> None:
        self.sumi[x["ban"]] = x["in"]
        for d in (self.sumi, self.ato):
            while len(d) > KAZU:
                d.pop(next(iter(d)))

    def _dame(self, x: dict[str, Any], wa: str, waka: int) -> None:
        x["st"], x["wa"], x["waka"], x["t2"] = "dame", wa, waka, time.time()
        self.sumi.pop(x["ban"], None)
        d = [y for y in self.l.values() if y["st"] == "dame"]
        for y in d[:-KAZU]:
            self.l.pop(y["ban"], None)

    # ---------- 押された物 ----------
    def yameru(self, i: str) -> bool:
        """会話 i へ送っている途中の文を、これ以上やり直さない。1 通も届かず、AI も止まっていれば True (セッションの操作は要らない)"""
        with self.kawari:
            l = [y for y in self.l.values() if y["s"] == i and y["st"] == "iku"]
            for y in l:
                if e := self.yame.get(y["ban"]):
                    e.set()
            self.kawari.notify_all()
            t = time.time()
            while any(y["st"] == "iku" for y in l) and time.time() - t < 200:      # いま書いている 1 回が終わるのを待つ
                self.kawari.wait(.5)
            r = bool(l) and all(y["st"] in ("yame", "dame") and not y["waka"] for y in l)
        return r and self.kaiwa(i).ugoku is not True

    def tometa(self, i: str, ban: str, modoshi: str) -> None:
        """会話 i の AI を止めた。ban = 送った端末が、自分の欄に戻す文の番号。modoshi = セッションから取り出して、画面の欄に戻す字。残りは、このあとも読まれなければ、届いたかが分からない物として出す"""
        with self.kawari:
            for x in [x for x in self.l.values() if x["s"] == i and x["st"] == "todoita"]:
                x["tome"] = time.time()
                if x["ban"] == ban or x["w"] and tsumeru(x["w"]) in tsumeru(modoshi):
                    self.l.pop(x["ban"])
        self.nokosu()

    def miru(self, ban: str) -> tuple[str, dict[str, Any]] | None:
        """「もう一度送る」を押された文の、送り方と中身。控えには残したまま"""
        with self.kawari:
            x = self.l.get(ban)
            return (str(x["p"]), dict(x["o"])) if x and x["st"] == "dame" else None

    def toru(self, ban: str, saki: str) -> bool:
        """「もう一度送る」。控えから取り出すので、2 つの端末で押しても 1 回だけになる。saki = 送り直す番号。取り出してから登録するまでの間に、ほかの端末の送信が入らないように、todokeru が同じロックの中で呼ぶ"""
        with self.kawari:
            if self.l.get(ban, {}).get("st") != "dame":
                return False
            self.l.pop(ban)
            self.ato[ban] = saki
        return True

    def kesu(self, ban: str) -> Kekka:
        with self.kawari:
            if self.l.get(ban, {}).get("st") == "dame":
                self.l.pop(ban)
                self.ato[ban] = ""
        self.nokosu()
        return {"ok": True, "w": "消した"}

    # ---------- 会話の記録と照らす ----------
    def _ima(self, i: str) -> Kaiwa:
        try:
            return self.kaiwa(i) if i else Kaiwa([], None)
        except Exception:                            # noqa: BLE001  確かめられないだけで、送るのは止めない
            traceback.print_exc()
            return Kaiwa([], None)

    def _deta(self, x: dict[str, Any]) -> bool:
        with self.kawari:
            return self._ate(x, self._ima(x["s"])) is not None

    def _ataru(self, x: dict[str, Any], y: list[Any], l: list[dict[str, Any]]) -> bool:
        """本人の言葉 y が、送った文 x か。l = 画面に出す所 (頭の 600 字) が同じ控え"""
        hari = len(y) > 3 and bool(y[3])
        t = tsumeru(zenbun(x["o"])) if len(y) > 4 or hari else ""
        if len(y) > 4 and len(t) >= 20:              # 長い言葉は、全文で見比べる
            if t in tsumeru(y[4]):
                return True
            if any(z["in"] != x["in"] for z in l):
                return False
        a = tsumeru(y[1])
        return onaji(x["w"], y[1], x["st"] != "dame" or bool(x["waka"])) or hari and len(t) > 5000 and len(a) >= 20 and t.startswith(a)      # とても長い文は貼り付けとして渡すので (okuri.py)、言葉には頭だけが残る。全文は、サーバーが起動し直すと無くなる

    def _ate(self, x: dict[str, Any], z: Kaiwa) -> float | None:
        """文 x が、会話 z の記録に出た分。無ければ None。同じ文を何通か送っていれば、送った順に 1 つずつ割り当てる (届かなかったと分かっている物は、いちばん後)"""
        if not x["mi"]:
            return None
        k = self._kumi(x)
        l = [y for y in self.l.values() if y["s"] == x["s"] and y["mi"] == x["mi"] and (y is x or self._kumi(y) == k)]
        l.sort(key=lambda y: y["st"] == "dame" and not y["waka"])
        kara = min((KU.mi(y["t"]) for y in l), default=1e18) - .1      # say の時刻は 0.1 分ごと
        mou = [t for s, j, t in self.deta if s == x["s"] and j == k]
        say, sumi = [s for s in kotoba(z, x["mi"]) if s[0] >= kara], list(mou)
        for y in l:
            aru = [t for t in nozoku([s[0] for s in say if self._ataru(y, s, l)], [*sumi, *nozoku(y["mae"], mou)]) if t >= KU.mi(y["t"]) - .1]      # mae = 送る前からあった、同じ文
            n = 0 if y["st"] == "todoita" else y["retsu"]      # 送る前から列にあった同じ文が、先に読まれる
            if y is x:
                return float(aru[n]) if len(aru) > n else None
            sumi += aru[n:n + 1]
        return None

    @staticmethod
    def _kumi(x: dict[str, Any]) -> str:
        """同じ文かを見分ける印。画面に出す所 (頭の 600 字) で作る。画像だけの文には、画面に出す字が無いので、全文で作る"""
        return str(x["in"]) if x["mi"] == 2 else shirushi(x["w"])

    def _miru(self, x: dict[str, Any], z: Kaiwa) -> bool:
        """会話の記録と照らして、控えを進める。変わったら True"""
        now, n = time.time(), len(z.say)
        if x["st"] == "iku" or x["st"] == "dame" and x["mita"] == n and x["mi"] != 2:
            return False
        x["mita"] = n
        if (t := self._ate(x, z)) is not None:
            self.deta = [*self.deta, [x["s"], self._kumi(x), t]][-300:]
            self._sumi(x)
            return bool(self.l.pop(x["ban"], None))
        if x["st"] == "dame":
            return False
        x["kazu"] = max(x["kazu"], n)                # ここまでの言葉には無い (画面は、このあとに増えた言葉とだけ見比べる)
        x["nai"] = (x["nai"] or now) if z.ugoku is None and z.tsunagi else 0.0
        hima = 0.0 if z.ugoku else now - max(z.saigo, x["t2"], x["tome"])
        if not x["mi"]:
            return hima > HIMA and bool(self.l.pop(x["ban"], None))
        if x["mi"] == 2 and z.rep > KU.mi(x["t2"]) + .05:      # サーバーの起動し直しなどで、読まれた行を拾えなかった。返事を 1 つ終えたので、そこまでに読まれている。返事の時刻は 0.1 分ごと
            return bool(self.l.pop(x["ban"], None))
        if x["nai"] and now - x["nai"] > NAI:
            wa = TOJITA
        elif z.ugoku is False and (x["tome"] or z.tometa and z.saigo > x["t2"]) and hima > TOMARI:
            wa = TOMETA
        elif z.ugoku is False and x["t2"] < z.hiraita and hima > TOMARI:      # 作業中に受けた文は、AI のプロセスの中にしか無いので、開き直されると消える
            wa = HIRAKI
        elif z.ugoku is False and hima > OSOI:
            wa = DENAI
        else:
            return False
        if wa == DENAI and len(x["w"]) == 1 and not z.say or wa != TOMETA and x["mae"] and z.saigo > x["t2"]:      # 会話の初めの 1 字は、言葉に数えない (kura.py)。止めてすぐ送り直した同じ文は、言葉として数えられない (yomu.py の iu)。AI が動いたあとなら、読まれている
            return bool(self.l.pop(x["ban"], None))
        self._dame(x, wa, 1)
        return True

    # ---------- 画面へ ----------
    def ima(self) -> list[dict[str, Any]]:
        """画面に渡す物。会話の記録に出た文は、ここで外す"""
        if not self.l:
            return []
        kawatta = False
        with self.kawari:
            for i in dict.fromkeys(x["s"] for x in self.l.values() if x["s"] and x["st"] != "iku"):
                try:
                    z = self.kaiwa(i)
                    for x in [x for x in self.l.values() if x["s"] == i]:
                        kawatta |= self._miru(x, z)
                except Exception:                    # noqa: BLE001  1 つの会話を読み損ねても、画面全体は止めない
                    traceback.print_exc()
            for x in [x for x in self.l.values() if not x["s"] and x["pty"]]:      # 新しく開いたセッション
                if self.hajimatta(x["pty"], x["t"]):
                    self._sumi(x)
                    kawatta |= bool(self.l.pop(x["ban"], None))
                elif x["st"] == "todoita" and time.time() - x["t2"] > OSOI:
                    self._dame(x, HAJIMARANAI, 1)
                    kawatta = True
            r = [{k: x[k] for k in ("ban", "s", "st", "t", "w", "wa", "waka", "n", "kazu", "t2")} for x in self.l.values()]
        if kawatta:
            self.nokosu()                            # ファイルに書くロックは、控えのロックを放してから取る (逆の順に取る所があり、固まる)
        return r

    def _saki(self, ban: str) -> str:
        """送り直した先へたどった番号"""
        for _ in range(50):
            if ban in self.sumi or not self.ato.get(ban):
                break
            ban = self.ato[ban]
        return ban

    def kekka(self, ban: str) -> Kekka | None:
        """送った結果。返事の前にサーバーが起動し直したときと、ほかの端末で送り直したあとに、画面が聞く。知らない番号か、まだ決まっていなければ None"""
        self.ima()
        with self.kawari:
            ban = self._saki(ban)
            if ban in self.sumi:
                return {"ok": True, "w": TODOITA}
            if ban in self.ato:
                return {"ok": False, "w": "消した", "yame": 1, "keshita": 1}
            x = self.l.get(ban)
            return {"ok": False, "wakaranai": x["waka"], "w": x["wa"]} if x and x["st"] == "dame" else None

    def tochuu(self, ban: str) -> bool:
        """送っている途中か (送り直した先も見る)"""
        with self.kawari:
            return bool(self.l.get(self._saki(ban), {}).get("st") == "iku")

    def nokosu(self) -> None:
        """ファイルに残す。残せなくても、送るのは止めない"""
        if not self.p:
            return
        with self.kaku:
            with self.kawari:
                d = json.loads(json.dumps({"l": self.l, "sumi": self.sumi, "ato": self.ato, "deta": self.deta}, ensure_ascii=False))
            try:
                KU.nokosu(d, self.p)                 # 書けなければ、KU.nokosu が記録に出す
            except ValueError as e:                  # 字にできない字
                print("送った文の控えを残せない", type(e).__name__, str(e)[:200], flush=True)
