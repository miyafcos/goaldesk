"""席の入力欄・質問・切り替えの画面を操作する。AI ごとに画面とキーが違う所を、ここにまとめる。

okuru   欄が空のときだけ文を入れ、入ったのを見てから Enter を 1 回押す
kotaeru 席が開いている質問に答える
tomeru  作業を止める
kaeru   モデルと effort を、その席だけ替える
meirei  席のコマンドを 1 つ打つ
どれも、画面が思ったとおりでなければ何も確定せずに Kotowari を投げる。文を送り直すことはしない。
"""
from __future__ import annotations

import contextlib
import hashlib
import re
import time
from collections.abc import Callable
from typing import Any, NoReturn

import mycmux_yomu as MY
from kinou import ai_shurui as AS
from mycmux_yomu import FUMEI, KAKUMAE, SEN, TOJIRU, fumei, gamen_yomu, haba, ichiji, kireta, matsu, nando, tanonde_nai, tokei  # noqa: F401  ほかのファイルは OK.○○ で使う
from okuri_arau import ANNAI, KIETA_T, NOKORI, NOKORI_K, NOKORI_U, Arau
from okuri_erabu import JIBUN_JI, OKURE, SUMI, Erabu, hiraite, tsuita
from okuri_ji import KIERU, KIGOU, MUKOU, YOBU, Gyou, gyou_au, hame, kakomi, kiri, kugiru, mieru_gyou, nakami, narabi, sakaime, takasa, totonoeru, tsumeru  # noqa: F401
from okuri_kotoba import FURUI, FUTASHIKA, HAIRANAI, HIKUI, HIRAITA, HIRAITERU, HOKA, KAKENAI, KAKI, KAKIGA, KAKIKAKE, KAWARI, KAWATTA, KIETA, KIETA2, MATTERU, NOKOTTA, NOKOTTERU, SEMAI, SEMAI_HABA, SUUJI, TOI_KAWATTA, UMARE, UTARETA, WAKARANAI, Kotowari  # noqa: F401

MORE = re.compile(r"^\s*[↑↓] \d+ more lines?\s*$", re.M)      # 欄が長いとき、隠れている行の数を示す行
HARI = re.compile(r"\[(?:PastedContent\d+chars|Pastedtext#\d+(?:\+\d+lines?|chars)?)\]")      # 長い文は、欄にはこの印で出る。欄の端で折れるので、空白を詰めてから探す
USUI = 8                                         # 薄い字の印
HAJIMARI = 200                                   # 開いたばかりのターミナルで、会話を読み込み終わって入力欄が出るのを待つ秒 (開いてから数える)。12/25〜28 の 51 回は、どれも 156 秒までに始まった
OSOI = 40                                        # PC が混んでいるとき、打った字が画面に出るまで待つ秒
KOTOWARI = 20                                    # 何も書かれずに断られたとき、セッションの様子が落ち着くのを待って、送り直す秒
HIKAE_BYOU = 75                                  # ほかの送り手の文が Enter を待っているので断られたとき、空くのを待つ秒。mycmux (0.91.5 から) が断るのは 70 秒まで
TOI_NO = {"pending_prompt", "question_open", "prompt_unavailable", "limit_menu", "account_choice"}      # 確認・質問・お知らせが開いているので断られたときの、mycmux の理由の名前
KUICHIGAI = ("attention_id", "session_epoch")    # mycmux の画面側が持っている番号か起動の版と、違うので断ったという理由の名前
OKURE_GAMEN = 3                                  # 確認・質問が片付いたことを、mycmux の画面側が受け取るまで待つ秒。過ぎても番号が違うと断られるなら、画面側だけが古いまま止まっている
FURUI_U: dict[str, Any] = {}                     # 席 → 画面側だけが古いと分かったときの、ターミナルの番号。次からは、続けて 2 回断られれば、OKURE_GAMEN 秒を待たない
HIRAITA_T: dict[str, float] = {}                 # 席 → いまのターミナルを開いた時刻 (秒)。その前に AI の作業中に届いて、まだ読まれていなかった文は、消えている
KIETA_BYOU = 600                                 # 欄に残した文が無くなったのを、本人が送ったか消したとみなす秒。自動のやり直し (todokeru.py の MATA。最長 480 秒) より長くする
KARA: dict[str, tuple[Any, int]] = {}            # 席 → 自分が欄を空にしたすぐあとの (ターミナルの番号, 入力の版)。版がこのままなら、だれも打っていないので、欄に書きかけは無い
JIKAN = re.compile(r"\(?\b\d+\s?(?:h|m|s|ms)\b(?:\s?\d+\s?(?:m|s)\b)*|[\d.,]+k?\s*tokens?|\b\d{1,2}:\d\d(?::\d\d)?\b|[✻✽✶✳✢⏺◐◓◑◒\u2800-\u28ff]")      # 見ている間に、ひとりでに変わる字
ERANDA = re.compile(r"[❯›>●○◉◯•]|(?<=[(\[])[ xX✓✔](?=[)\]])")      # 一覧の、選んでいる行と付けた印
EFNA = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high", "persistent": "Persistent", "max": "Max", "ultra": "Ultra"}


def shita(g: list[Gyou], n: int) -> list[Gyou]:
    """短い会話の下に余った空行だけを除き、末尾 n 行を返す。途中の空行は数える。"""
    z = len(g)
    while z and not g[z - 1].w.strip():
        z -= 1
    return g[max(0, z - n):z]


def annai_da(p: str, w: str) -> bool:
    """文だけの読み方で欄に見えた字 w が、前に色で見分けた案内と同じか"""
    return bool(ANNAI.get(p)) and tsumeru(w) == ANNAI[p]


class Seki(Erabu, Arau):
    """席 1 つ。b = mycmux-bridge、c = mycmux への通信、p = 席の番号"""
    ai = "Claude"
    TOMERU = "esc"
    OKURU = ("", "enter")                        # 欄の文を送る (字, キー)
    UGOKU, SHITA = "esc to interrupt", 16        # 作業中のときだけ出る字と、それを探す行の数 (下から)
    USU = USUI                                   # 席が出している案内や次の候補の字の印。人が打った字とは数えない
    TENMETSU = re.compile(r"^\s*●")             # 作業の行の頭の印。確認が開いている間も、0.6 秒ごとに点いたり消えたりするので、画面が変わったとは数えない

    def __init__(self, b: Any, c: Any, p: str) -> None:
        self.b, self.c, self.p = b, c, p
        self.kasoru = (0, 0)
        self.nama: dict[str, Any] = {}           # いちばん新しい画面の、元のデータ
        self.kakutei = ""                        # 文が入り終わったのを確かめたときの、欄の字
        self.ireta = ""                          # いま欄に入れてある分。長い文は、先に頭だけを入れて確かめる
        self.utta = False                        # 欄に字を打った。打つ前に断られたときは、欄の字 (本人の書きかけ) を消さない
        self.fureta = False                      # 字かキーを 1 回でも書いた (書けたかが分からないときも)。このあとは、初めからやり直さない
        self.mieta = False                       # 打った字が、欄に見えた
        self.st: dict[str, Any] = {}             # いちばん新しい、mycmux から見た席の様子
        self.att: str | None = ""                # 開いていてよい確認・質問の番号。ほかの番号が開いていたら、何も押さない。None なら見ない
        self.han: set[int] | None = None         # 自分が最後に書いたあとの、席の入力の版。違えば、そのあとに人が席で打っている。書けたかが分からないときは、書く前とあとの 2 つ
        self.matte = False                       # 自分が開いた一覧を操作している間。人が席で触っても、画面に出るのを待って見直せば続けられる
        self.itsu = self.okure = 0.0             # 字を打った時刻と、それが画面に出るまでの秒
        self.toi: Callable[[], Any] = lambda: False      # 会話の記録で、質問が開いているか (文を送るとき)
        self.mada: Callable[[], Any] = lambda: True      # 会話の記録で、答える質問がまだ開いているか (答えるとき)
        self.sunda: Callable[[float], Any] = lambda a: False      # 会話の記録で、時刻 a (秒) に開いた確認が、もう片付いているか
        self.onaji_k: Callable[[float], Any] = lambda a: False    # 会話の記録で、時刻 a (秒) に開いた確認が、まだ開いたままか
        self.kaeta: Callable[[str], Any] = lambda na: False       # 会話の記録で、モデルが na に替わっているか
        self.toi_t = 0.0                         # 答える質問が、会話の記録に書かれた時刻
        self.mou = ""                            # 片付いていると確かめた、確認・質問の番号
        self.deteru: Callable[[], Any] | None = None      # 自分が開いた一覧か確認が、いま画面に出ているか。開いていない間は None
        self.made = 0.0                          # 読めない画面を、いつまで頼み直すか (時刻)。0 なら、裏の見回りなので、すぐにやめる
        self.naoshi: dict[str, int] = {}         # 頼み直した記録 (失敗の文 → 回数)
        self.umare: Any = None                   # 初めて書いたときの、ターミナルの番号 (session_epoch)。mycmux かセッションが開き直されると替わり、欄に入れた字は無くなる
        self.kimeta = False                      # 送るキーを押した (押せたかが分からないときも)。まだなら、文は届いていないと言い切れる
        self.nuki_ok = self.nuki = False         # 画面側だけが古い席に、期待値を付けずに送ってよいか・いま、そうしているか
        self.kaita = 0                           # 書けたと分かっている回数
        self.hikae = False                       # 最後に書いたのが、自分の文か。mycmux は、その控えと照らしてから Enter を通す
        self.ban: str | None = None              # いま欄にある字を書いたときの、席の状態の番号 (attention_id)。書いていなければ None
        self.ima: tuple[Any, int] = (None, -1)   # いちばん新しく見た、席の (ターミナルの番号, 入力の版)
        self.mienakatta, self.itta = False, lambda: True      # 送るキーを押せたと言い切れない (返事が来なかった・狭いペインで、欄に残った「…」が案内かを見分けられなかった)・会話の記録に、いまの文が残ったか
        self.mamori = not hasattr(c, "_status_entry")      # mycmux が、入力の版の違う 2 つ目の書き込みを断るか。外のターミナル (kinou/soto.py) は断らない

    # ---------- 画面とキー ----------
    def yomi(self, f: Callable[[], Any]) -> Any:
        """読むだけの頼み。送っている途中なら、読めるまで長く頼み直す"""
        return nando(f, max(self.made, time.time() + MY.NEBARU) if self.made else 0, self.naoshi)

    def gamen(self) -> list[Gyou]:
        g = self.nama = gamen_yomu(self.c, self.p, self.yomi)
        self.kasoru = (g["cursor"]["row"], g["cursor"]["col"])
        self.annai(g["lines"])
        r = []
        for x in g["lines"]:
            a, b, n = "", "", 0
            for y in x:
                k = " " * max(0, y[0] - n)
                a, b = a + k + y[2], b + k + ("" if len(y) > 5 and y[5] & self.USU else y[2])
                n = y[0] + y[1] * len(y[2])
            r.append(Gyou(a.rstrip(), b.rstrip()))
        if g.get("ue"):
            r.insert(0, Gyou(g["ue"], g["ue"]))
            self.kasoru = (self.kasoru[0] + 1, self.kasoru[1])
        return r

    def yomeru(self, byou: float = 1, aida: float = .15) -> str | None:
        """欄の字。描き直している途中の画面では欄が見えないので、byou 秒までは読み直す。それでも見えなければ None"""
        l: list[str | None] = [None]

        def f() -> bool:
            l[0] = self.ran()
            return l[0] is not None
        matsu(f, byou, aida)
        return l[0]

    def annai(self, l: list[list[Any]]) -> None:
        """薄い字の印が付かない案内があれば、印を付ける"""

    def uchi(self, w: str = "", key: str = "", yoi: Callable[[], Any] | None = None) -> None:
        """字かキーを 1 回送る。何も書かれずに断られたら、初めから見直して送り直す。
        見る順: 開いている確認・質問の番号 → 自分のあとに人が席で打っていないか → 画面 (yoi)。どれも席の様子を取ったあとに見るので、そのあとで変われば mycmux が断る。
        人が打った字は、混んでいると何秒もあとに画面に出るので、画面でなく入力の版で気付く。文や答えを打っている途中なら、そこでやめる。
        一度断られた Enter は、mycmux の守りが弱くなり、開いた確認にも入る。だから、打ち直すときも番号から見直す。
        返事が来なかったときは、入力の版が 1 つ進んだかで、書けたかを見る。進んでいなければ、同じ版を付けてもう一度頼む。あとから 1 回目が動いても、版が違う方を mycmux が断るので、書かれるのは 1 回だけ。
        mycmux の画面側だけが、このセッションの古い番号を持ったままのことがある (0.91.4 で、休止から戻したか、起動し直した席)。期待値を付けた送信は全部断られるので、文を送るとき (nuki_ok) だけ、期待値を付けずに打つ。
        そのときも mycmux は、文を書く前に質問が開いていないかを、Enter の前にそのすぐ前の文と入力の版を、自分で確かめる"""
        t, aya, kai = tokei(), "", 0             # kai = 書き込む前に断られて、頼み直した回数
        han: int | None = None                   # 返事の来なかった頼みに付けた、入力の版
        mae: tuple[str, str, float] | None = None      # 番号で断られたときの (開いている確認の番号, 渡した番号, 時刻)
        while True:
            try:
                st = self.st = self.yousu()
            except Kotowari as e:
                if han is None:
                    raise
                raise Kotowari(WAKARANAI, e.aya, True) from e
            try:
                a = self.b._send_args(self.p, text=w, **({"key": key} if key else {}), state=st)
            except RuntimeError as e:            # 始まったすぐあとなど、席の番号がまだそろっていない
                if tokei() - t > KOTOWARI:
                    raise Kotowari(KAKENAI, str(e), han is not None) from e
                time.sleep(.25)
                continue
            v, n, tabun = st["input_revision"], hiraite(st), han is not None      # tabun = もう書けているかもしれない
            u = st["view"].get("session_epoch")
            if self.umare not in (None, u):      # 書いた先のターミナルが、もう無い。入力の版も、初めから数え直しになっている
                raise Kotowari(UMARE, aya, tabun or self.kimeta or (w, key) == self.OKURU)      # 送るキーを押す前でも、開き直される前に、本人が Enter を押したかもしれない
            self.umare = u
            if tabun and v != han:               # 書けていた。2 つ以上進んでいれば、人も打っている
                self.han = {v} if v == han + 1 else {han, han + 1}      # type: ignore[operator]
                if v == han + 1:                 # type: ignore[operator]
                    if w and (w, key) != self.OKURU and self.nama.get("mienai"):      # 入ったのが、自分の字か、その間に本人が 1 回打った字かを、見分けられない
                        raise Kotowari(FUTASHIKA, aya)
                    self.mienakatta = True       # その間に、本人が 1 回だけキーを押したのかもしれない
                    return self._kaketa(w, key)
                raise Kotowari(WAKARANAI, aya, True)
            if self.att == "" and mae and mae[0] and n == mae[0]:      # 同じ番号が開いたまま。何回送っても断られる
                raise Kotowari(HIRAITERU, aya, tabun)
            if self.att is not None and (n != self.att and (self.att or not self.furui(st)) or not self.att and self.toi() and not self.ichiran_no(st)):
                raise Kotowari(TOI_KAWATTA if self.att else HIRAITA, aya, tabun)
            if not self.mada():
                raise Kotowari("この質問は、もう閉じている", aya, tabun)
            if self.han is not None and v not in self.han:
                if not self.matte:
                    raise Kotowari(UTARETA, aya)
                self.han = {v}
                matsu(lambda: self.gamen() and None, max(OKURE, 3 * self.okure), .3)
                continue
            if yoi and not matsu(yoi, 1):        # 描き直している途中の画面が読めることがあるので、すぐには決めない
                if tabun and self.yousu()["input_revision"] != han:      # 見ている間に、さっきの頼みが動いた
                    continue
                raise Kotowari(KAWATTA, aya, tabun)
            if self.nuki:                        # 文と、そのすぐあとの Enter と、文を消すキーだけを送る
                if not (w or self.hikae):
                    raise Kotowari(FURUI, aya)
                a = {k: x for k, x in a.items() if not k.startswith("expected")}
            ban = str((st["view"].get("attention") or {}).get("attention_id") or "")
            hikae, self.hikae, t1 = self.hikae, False, time.time()
            try:
                r = self.c.send_request("pane.send_text", a)
            except RuntimeError as e:
                aya = str(e)
                MY.TOMARI.byou += time.time() - t1
                if KAKUMAE.search(aya):          # 書き込む前に断られた。つながらないだけなら、つながるまで待つ
                    kai += 1
                    if MY.mada_matsu(self.made) if ichiji(e) else kai < 2:
                        self.hikae = hikae
                        self._hitoiki(aya)
                        continue
                    raise Kotowari(self.riyuu(e, KAKENAI), aya, tabun) from e
                r = {"outcome": "unknown"}
            aya = str(r.get("reason") or aya)
            if r.get("sent") is False and not (r.get("enterWritten") or w and r.get("textWritten")):      # pending_prompt の textWritten は、前に打った字のこと
                if self.nuki and not w:          # 控えは 1 回で消える。控えの無い Enter は、開いた確認にも入る
                    raise Kotowari(HIRAITA if aya == "pending_prompt" else KAWARI if aya in ("attention_id", "target_changed") else KAWATTA, aya)
                if aya == "pending_prompt" and self.att == "" and mae and not tabun:
                    raise Kotowari(HIRAITERU, aya)
                if aya == "pending_prompt" and not w and n and n == self.mou and self.ban not in (None, ban):      # 文を書いてから Enter までの間に、もう片付いた番号が付いた。mycmux (0.91.4) は、開いている確認とみなして断る。いまの番号で書き直せば通る
                    raise Kotowari(KAWARI, aya)
                if aya in (*KUICHIGAI, "pending_prompt") and (not mae or mae[1] != ban):
                    mae = (n, ban, tokei())
                elif not w and self.ban is not None and (aya == "target_changed" or aya == "attention_id" and self.ban != ban):      # 文を書いてから Enter までの間に、前の返事が終わるなどで番号が替わったか、開き直したばかりで AI のプロセスの記録が替わった。mycmux (0.91.5 から) は、書いたときと違う Enter を断り続けるので、書き直す
                    raise Kotowari(KAWARI, aya)
                elif aya in KUICHIGAI and mae and tokei() - mae[2] > (0 if self.nuki_ok and u and FURUI_U.get(self.p) == u else OKURE_GAMEN):      # 番号は替わっていないのに、画面側が、ずっと違う番号だと断る
                    if not self.nuki_ok:
                        raise Kotowari(FURUI, aya, tabun)
                    self.nuki, han, FURUI_U[self.p] = True, None, u      # 断る返事が来ているので、先に返事の来なかった頼みは、もう済んでいる (書かれていれば、版が進んでいる)
                if aya == "send_in_progress" and not self.utta and self.att is not None and w.strip("\b\x7f") and JIBUN_JI.pop(self.p, None) == (u, v):      # Enter を待っているのは、自分が一覧や確認で押した字。この文は、まだ 1 字も入れていない。欄が空なのを見て (yoi) 消すキーを打つ
                    fureta = self.fureta
                    self.uchi("\x7f", yoi=yoi)
                    self.utta, self.fureta = False, fureta
                    continue
                if aya == "terminal_draft" and AS.claude_gata(self.ai) and self.att is not None and w and "\x1b" not in w:      # mycmux (0.91.5 から) は、欄を色なしで読み、薄い字の案内も書きかけとみなす。欄が空なのは、色を見て確かめてある (yoi)。字だけの文でなければ、断られない
                    w = MUKOU + w
                    continue
                if owari := self._kotowarareta(aya, w, tokei() - t):
                    raise Kotowari(owari, aya, tabun)
                time.sleep(.25)
                continue
            self.utta |= bool(w)
            self.fureta = True
            self.kimeta |= key == "enter" or (w, key) == self.OKURU
            self.itsu = tokei() if w else self.itsu
            if r.get("sent") is False or r.get("outcome") == "unknown" and r.get("enterWritten") is not True:
                self.han = {v, v + 1}
                if self.mamori and not self.nuki and MY.mada_matsu(self.made):
                    han = v
                    self._hitoiki(aya)
                    continue
                raise Kotowari(WAKARANAI, aya, True)
            self.han, self.hikae, self.ima = {v + 1}, bool(w.strip("\b\x7f")), (u, v + 1)
            self.ban = ban if self.hikae else None
            JIBUN_JI[self.p] = self.ima if self.hikae else None
            return self._kaketa(w, key)

    def _kaketa(self, w: str, key: str) -> None:
        """字かキーを書けた。送るキーなら、欄は空になる"""
        self.kaita += 1
        if key == "enter" or (w, key) == self.OKURU:
            KARA[self.p] = self.ima

    def _kotowarareta(self, aya: str, w: str, byou: float) -> str:
        """mycmux が、何も書かずに断り続けているときに、あきらめる理由。まだ待つなら ""。aya = 断った理由の名前、w = 書こうとした字、byou = 断られ始めてからの秒"""
        if self.att is None and w and aya in ("pending_prompt", "terminal_draft", "send_in_progress"):      # キーのパッドの、数字と y・n
            return SUUJI if byou > 3 else ""
        if aya == "send_in_progress":
            return HOKA if byou > HIKAE_BYOU or not MY.mada_matsu(9e15) else ""
        return "" if byou <= KOTOWARI else MATTERU if aya in TOI_NO else KAKIGA if aya == "terminal_draft" else KAKENAI

    def _hitoiki(self, aya: str) -> None:
        """返事の来なかった頼みを、頼み直す前に置く間"""
        MY.matteru(aya or "?")
        self.naoshi[aya[:60]] = self.naoshi.get(aya[:60], 0) + 1
        time.sleep(.5)
        MY.TOMARI.byou += .5

    def riyuu(self, e: Exception, hoka: str = "セッションの画面を読み取れなかった") -> str:
        """頼み直してもだめだったときの理由と、すること"""
        return (MY.naze(str(e)) if self.mamori else "ターミナルが応答しない" if ichiji(e) else "") or hoka

    def yousu(self) -> dict[str, Any]:
        """mycmux から見た、いまの席の様子"""
        t = tokei()
        while True:
            try:
                st = self.yomi(lambda: self.b._status_entry(self.p))
                self.ima = (st["view"].get("session_epoch"), st["input_revision"])
                HIRAITA_T[self.p] = (self.ima[0] or 0) / 1000
                return st                        # type: ignore[no-any-return]
            except RuntimeError as e:            # ほかの席を開け閉めしている間は、断られることがある
                if ichiji(e) or tokei() - t > 2:
                    raise Kotowari(self.riyuu(e, "セッションの様子を読み取れなかった"), str(e)) from e
                time.sleep(.25)

    def hen(self) -> bool:
        """自分が最後に書いたあとに、人が席で打ったか"""
        return self.han is not None and self.yousu()["input_revision"] not in self.han

    def umarekawatta(self) -> bool:
        """書いたあとで、mycmux かセッションが開き直されて、ターミナルが新しくなったか"""
        return self.umare not in (None, self.yousu()["view"].get("session_epoch"))

    def _onaji_umare(self) -> None:
        """決めるキーを押して、字が画面から消えたのを見たあとに呼ぶ。ターミナルが新しくなっていれば、消えたのは、送れたからとは限らない。
        返事の来なかったキー (han が 2 つ) は、入力の版が押す前のままなら、書かれていない。だれも答えないうちに、質問が閉じている"""
        try:
            st = self.yousu()
        except Kotowari as e:
            raise Kotowari(WAKARANAI, e.aya, True) from e
        if self.umare not in (None, st["view"].get("session_epoch")):
            raise Kotowari(UMARE, "", True)
        if len(self.han or ()) > 1 and st["input_revision"] == min(self.han):      # type: ignore[type-var]
            raise Kotowari(WAKARANAI, "", True)

    def furui(self, st: dict[str, Any]) -> bool:
        """mycmux に残っている確認・質問の番号が、もう片付いた物か。Claude は、確認に答えても番が終わるまで番号が残る。ほかでも、PC が混んでいると、AI からの「片付いた」の
        知らせが時間切れになって残る。会話の記録で片付いているか、番号が付いてから長くたっていて、いまの画面に入力欄が出ていれば、片付いている。
        一度確かめた番号は、そのあとで自分が一覧を開いて入力欄が隠れても、片付いた物のまま"""
        n, a = hiraite(st), tsuita(st) or 9e12
        if not n or n in (self.mou, SUMI.get(self.p)) or self.ichiran_no(st):
            return bool(n)
        tatta = time.time() - a
        if not self.jibun_sumi(n, st) and (not (tatta > OSOI or tatta > OKURE and self.sunda(a)) or self.yomeru() is None):
            return False
        self.mou = n if n != "?" else ""
        return True

    def aiteru(self) -> bool:
        """答えを待っている確認か質問が、席で開いているか"""
        st = self.yousu()
        return bool(hiraite(st) and not self.furui(st) or self.toi())

    # ---------- 入力欄 ----------
    def ran(self) -> str | None:
        """入力欄に打ってある字。案内の薄い字は入れない。欄が画面に無い (質問や一覧が開いている) ときは None"""
        g = self.gamen()
        r, moji = self._hako(g), self.nama.get("moji")
        if r and (self.annaika(r) or moji and not self.nama["mienai"] and annai_da(self.p, r)):      # 狭いペインでは、案内も書きかけも「…」になる
            r = ""
        if r == "" and not moji:
            ANNAI[self.p] = tsumeru(self._hako([Gyou(x.w, x.w) for x in g]) or "")
        return r

    def _hako(self, g: list[Gyou]) -> str | None:
        """画面 g の入力欄の中の、薄くない字"""
        raise NotImplementedError

    def annaika(self, r: str) -> bool:
        """欄の字 r が、薄い字の印の付かない案内か"""
        return False

    def aru(self) -> bool:
        """欄に何か打ってあるか"""
        return bool(self.ran())

    def shirushi(self) -> tuple[str, str, str]:
        """いま見えている画面の印 (選んでいる行まで含めた物, 含めない物) と、欄の書きかけ。印は、欄が開いているときは欄の字だけ、確認や一覧のときは画面の字で作る"""
        r = self.ran()
        s, w = self.mitame(r)
        a, b = (hashlib.sha256(tsumeru(x).encode()).hexdigest()[:16] for x in (("欄" + r,) * 2 if r is not None else (s + "\n" + w, ERANDA.sub("", w))))
        return a, b, r or ""

    def hani(self, l: list[str]) -> tuple[int, int]:
        """画面の字の行 l のうち、画面の印に使う所の、初めと終わり"""
        return 0, len(l)

    def mitame(self, r: str | None) -> tuple[str, str]:
        """さっき読んだ画面の (選んでいる行, 全部の字)。r = 欄の字。Grok は、選んでいる行を地の色だけで示すので、行ごとの地の色も入れる"""
        a, b = self.hani(["".join(y[2] for y in x) for x in self.nama["lines"]])
        g = self.nama["lines"][a:b]
        l = [self.TENMETSU.sub("", "".join(y[2] for y in x)) for x in g]
        iro = [[(y[4], y[5] & 16) for y in x if len(y) > 5 and y[2].strip()] for x in g]
        return r if r is not None else "\n".join([*(x for x in l if ERANDA.search(x)), *(str(max(set(x), key=x.count)) if x else "" for x in iro)]), JIKAN.sub("", "\n".join(l))

    def _ichibu(self) -> int:
        """欄に見えている字がこれより多ければ、長い文の一部が見えているとみてよい"""
        return 3 if self.nama["cols"] < MY.SEMAI or self.nama.get("ue") is True else 40      # ue = 頭の行が隠れていると、欄の線に出ている。低いペインでは、3 行しか見えない

    def onaji(self, bun: str, r: str | None = None, zenbu: bool = False) -> bool:
        """欄にあるのが、文 bun の全部だけか。r = もう読んである欄の字。字が「…」に縮められるペインでは、見えている頭だけを比べる。zenbu なら、頭の行が隠れているときは False"""
        r = (self.ran() if r is None else r) or ""
        if self.nama["mienai"]:
            return bool(r) and tsumeru(bun).startswith(tsumeru(r).removesuffix("…"))
        if self._kakure(r) and (zenbu or self.hitome(bun)):      # 欄に、ほかの字もある。終わりが空の行ばかりの書きかけは、見えている所が空に見える
            return False
        w = tsumeru(MORE.sub("", r))
        a, t = HARI.sub("", w), tsumeru(bun)
        if not t:                                # 絵文字だけの文
            return not a and bool(r)
        if "[PastedContent" in w:
            return hame(bun, w, True)
        if a != w:                               # 畳まれた所のほかが、文の頭と同じ。欄が長くて、頭が隠れることもある
            return (t.startswith(a) or not zenbu and len(a) > 40 and a in t) and (self._kakure(r) or gyou_au(bun, w))
        return bool(a) and (a == t or (not zenbu and len(a) > self._ichibu() and t.endswith(a)))

    def _kakure(self, r: str) -> bool:
        """欄が長くて、頭の行が隠れているか。隠れた行の数は、Claude では欄の上の線に、Codex では欄の中 (字 r) に出る"""
        return self.nama.get("ue") is True or bool(MORE.search(r))

    def hitome(self, w: str) -> bool:
        """文 w だけなら、欄に全部見えるか"""
        return len(w) <= 100 and w.count("\n") < 3 and self.mieru(w)

    def mieru(self, w: str) -> bool:
        """文 w を欄に入れても、頭の行まで見えるか。折り返しで空く桁の分だけ行が増えるので、見える行数の半分までとする"""
        return takasa(w, self.nama["cols"]) <= mieru_gyou(self.nama.get("rows", 24)) // 2

    def atama(self, w: str) -> str:
        """文 w の頭のうち、欄に入れても全部見える長さの分"""
        n = kiri(w, 0, 100, 2)
        while n > 1 and not self.nama["mienai"] and not self.mieru(w[:n]):
            n = kiri(w, 0, n - 1, 2)
        return w[:n]

    def hari(self, bun: str) -> str:
        """文を「貼り付け」として渡す字の列。そのまま打つと、長い文は入るのに何分もかかり、改行で送られてしまう AI もある"""
        return f"\x1b[200~{bun}\x1b[201~"

    def _ran_matsu(self, u: float) -> str | bool | None:
        """欄が出るのを待って、その字を返す。出なければ None か False。u = ターミナルの番号 (開いた時刻のミリ秒)。開いたばかりなら、会話を読み込み終わるまで待つ"""
        if self.ran() is None and (nokori := HAJIMARI - (time.time() - u / 1000)) > 8:
            if MY.TOMARI.dasu:
                MY.TOMARI.dasu("会話の読み込みを待っている")
            matsu(lambda: self.ran() is not None or not MY.mada_matsu(9e15), nokori, 1)
            if MY.TOMARI.dasu:
                MY.TOMARI.dasu("")
        return self.yomeru(8, .4)                # 混んでいると、画面の描き直しに何秒もかかる

    def nai(self) -> str:                        # 入力欄が画面に無い理由
        return SEMAI if self.nama.get("cols", SEMAI_HABA) < SEMAI_HABA else "セッションに入力欄が出ていない"

    def _aki(self, bun: str = "") -> None:
        """欄が開いていて、空であること。版は欄を読む前に控えるので、このあと人が席で打てば、書く前に気付く。bun = これから入れる文"""
        st = self.yousu()
        han, u = st["input_revision"], st["view"].get("session_epoch") or 0
        if (n := NOKORI.get(self.p, ("",))[0]) and NOKORI_U.get(self.p, (n, u)) not in ((n, u), (n, None)):
            NOKORI.pop(self.p, None)
        w = self._ran_matsu(u)
        if w == "":
            self.derumade()
            w = self.ran()
        if w is None or w is False:
            n = self.nai()
            raise Kotowari(n + ("ので、送らなかった。mycmux でこのセッションを開き、列の幅を広げると送れる" if n == SEMAI else "ので、送らなかった。確認か一覧が開いたままか、AI が終わっている"))
        self.han = {han}
        n, mae = NOKORI.get(self.p, ("", set[int]()))
        if (w or self.aru()) and not (n and han in mae | NOKORI_K.get(self.p, set()) and self._jibun(n) and self.kesu(n)):      # 版が同じなら、あるのは自分が入れた字だけなので、途中までしか入っていなくても消せる。本人が席で打っていれば、残した文のままに見えても消さない。直した所が隠れた行にあるか、まだ画面に出ていないことがある
            raise Kotowari(KAKI, ka=self.kaki())
        if not w and n and han in mae:           # 打った字が、まだ画面に出ていないだけかもしれない。消すキーを続けて打っておけば、あとから出ても、これから入れる文だけになる
            for _ in range(len(n) // 9000 + 1):
                self._uchi1("\x7f" * min(9000, len(n) + 5))
        NOKORI.pop(self.p, None)
        if not w and bun and n and tsumeru(n) == tsumeru(bun) and han not in mae and time.time() - KIETA_T.get(self.p, 0) < KIETA_BYOU:      # 自動でやり直すまでの間に、欄に残っていた同じ文を、本人がターミナルで送ったか、消した。もう一度入れると、2 回渡ることがある
            raise Kotowari(KIETA2, "", True)

    def derumade(self) -> None:
        """欄の字が読めないペイン (4 桁まで) で、自分が欄を空にしたあとに、だれかが打っていれば、その字が画面に出るのを待つ。出る前に文を入れると、混ざっても気付けない"""
        if self.nama.get("mienai") and self.ima[1] and KARA.get(self.p) != self.ima:
            matsu(self.ran, 3, .3)

    def _desorou(self, bun: str, owari: bool = True, zenbu: bool = False) -> bool:
        """文が欄に出そろうまで待つ。owari でなければ、まだ続きがある文。zenbu なら、頭の行まで見えていること。PC が混んでいると、字が出るまで 10 秒を超えることがある。
        途中までしか出ていない間は長く待ち、ほかの字が混ざったまま変わらなくなったら、あきらめる。人が席で打ったら、そこでやめる"""
        t = k = m = tokei()
        mae: str | None = ""
        while tokei() - k < (OSOI if mae == "" or mae and self._jibun(bun, mae) else 8) and tokei() - t < 120:
            w = self.ran()
            if self._haitta(bun) if owari else self.onaji(bun, w or "", zenbu):
                self.mieta = True
                self.okure = max(self.okure, tokei() - self.itsu) if self.itsu else 0
                return True
            self.mieta |= bool(w)
            if w != mae:
                mae, k = w, tokei()
            if tokei() - m > 1:
                m = tokei()
                if self.hen():
                    raise Kotowari(UTARETA)
            time.sleep(.15)
        return False

    def _kieta(self) -> bool:
        """入れた文が、Enter を押していないのに欄から無くなった。同じ時に、人が席で Enter を押したか、消した"""
        return self.utta and self.ran() == "" and (self.mieta or self.hen())

    def _nuketa(self, bun: str) -> bool:
        """Enter のあと、文が欄から無くなったか。欄が見えない間は、同じ時に開いた確認に Enter が入ったのかもしれないので、まだとみなす。文の付かないコマンドだけは、一覧を開く物がある。
        画面は 1 回だけ読む。2 回読むと、その間に開いた確認を、欄が空になったと取り違える"""
        r = self.ran()
        if r is None:
            return bun[:1] == "/" and " " not in bun.strip()
        w, t = tsumeru(r), tsumeru(bun)
        return not r or not self.onaji(bun, r) and not (t and t[-40:] in w)      # 本人が同時に字を打つと、mycmux が Enter を断り、文のうしろにその字が付いて残る

    def okuru(self, bun: str) -> None:
        """bun は totonoeru を通した文"""
        self.utta = self.mieta = self.kimeta = False
        kai, naoshi = 0, False                   # naoshi = 残っている文を使わずに、消して入れ直す
        while True:
            try:
                n, mae = NOKORI.get(self.p, ("", set[int]()))
                enter = bool(not naoshi and not self.nuki and tsumeru(bun) and tsumeru(n) == tsumeru(bun) == tsumeru(r := self.ran() or "") and not self._kakure(r) and self.yousu()["input_revision"] in mae)      # 前に送りそこねた同じ文だけが、欄に残っている。入れずに、送るキーだけを押す
                if enter:
                    self.han, self.ban = mae, "?"      # 書いたときの番号は、もう分からない
                else:
                    self._ireru(bun)
                if not self._desorou(bun):
                    raise Kotowari(HIKUI if self.nama.get("hikui") else HAIRANAI, f"文 {len(bun)} 字・欄 {len(self.ran() or '')} 字")
            except (Kotowari, RuntimeError) as e:
                if isinstance(e, Kotowari) and e.w == UTARETA and not self.utta and kai < 3:      # まだ 1 字も入れていないうちに、席でほかの字が打たれた。ほかの席の文が、先に送られたときもこうなる。欄を見直して、空なら送る
                    kai += 1
                    continue
                self._yameru(e, bun)
            self._nokosu(bun)
            try:
                self._osu(bun)
            except Kotowari as e:
                if e.w == UMARE:
                    NOKORI.pop(self.p, None)
                elif not self.kimeta:
                    self._nokosu(bun, e.w)
                if (e.w == KAWARI or enter and (self.nuki or e.w.startswith((KAKENAI, KAKIGA)))) and not self.kimeta and kai < 3 and self._modosu(bun):      # 書いてからセッションの状態が変わった。残っていた同じ文の Enter だけを押せないのは、画面側だけが古い席と、枠の上限で止まった席 (0.91.5 から)。どれも、入れ直せば送れる
                    naoshi, kai = True, kai + 1
                    continue
                if e.w == KAWARI:
                    e.w += NOKOTTERU
                raise
            except RuntimeError as e:            # 送るキーを押す前か、押したあとに、画面を読めなくなった
                raise Kotowari(WAKARANAI if self.kimeta else self.riyuu(e) + NOKOTTERU, str(e), self.kimeta) from e
            NOKORI.pop(self.p, None)
            return

    def _osu(self, bun: str) -> None:
        """欄に入れた文 bun を送るキーを 1 回押し、欄から無くなるのを見る"""
        self.mienakatta = False
        try:
            self.uchi(*self.OKURU, yoi=self._miru(self._mama))      # そのあと席で書き足された字を、一緒に送らない
        except Kotowari as e:
            if e.w in (UMARE, KAWARI):
                raise
            if not e.wakaranai and matsu(lambda: self.ran() is None or self._kieta(), max(OKURE, 3 * self.okure), .3) and self._kieta():      # 書き足した人が、続けて Enter を押すことがある
                raise Kotowari(KIETA, e.aya, True) from e
            if not e.wakaranai:
                e.w = (HIRAITA if self.yomeru() is None else "セッションの入力欄に字が書き足されたので、送らなかった" if e.w == KAWATTA else e.w) + NOKOTTERU
                raise
            if not matsu(lambda: self._nuketa(bun), 20):      # 返事だけが来なかった。欄から消えていれば、たぶん送れている
                raise
            self.mienakatta = True
        else:
            if self.nama["mienai"] and not self.nuki and not self.mienakatta and not matsu(lambda: self._nuketa(bun) and (not self.nama.get("aimai") or self.itta()), 5):      # 文が入り終わる前に押した Enter は、捨てられている。送れていれば、空の欄での Enter は何も起こさない。照合を外しているときは、確認の答えになりうるので押さない
                with contextlib.suppress(Kotowari):
                    self.uchi(*self.OKURU, yoi=self._miru(lambda: self._mama() or self.nama.get("aimai")))
            if not matsu(lambda: self._nuketa(bun), 20):
                raise Kotowari("セッションで確認か質問が開いて、文が届いたかを確かめられない" if self.yomeru() is None else NOKOTTA, "", True)
        self._onaji_umare()
        self.mienakatta |= bool(self.nama.get("aimai"))
        if self.OKURU[0]:                        # 送るキーを字で書く agy
            self.hikae_kesu(lambda: self.ran() == "")

    def _modosu(self, bun: str) -> bool:
        """入れた文を消して、欄を空に戻す。消す前に欄から無くなっていたら、本人が送ったか、消したので、入れ直さない"""
        try:
            if not self.kesu(bun):
                return False
            if self.hen():
                raise Kotowari(KIETA, "", True)
        except RuntimeError:
            return False
        NOKORI.pop(self.p, None)
        self.utta = self.mieta = False
        return True

    def _miru(self, f: Callable[[], Any]) -> Callable[[], Any]:
        """書く直前に、画面が f のとおりかを見る。描き直している途中の画面が読めることがあるので、2 秒までは見直す。その間に席で打たれた字は、入力の版で気付く"""
        return lambda: matsu(f, 2)

    def _mama(self) -> bool:
        """欄の字が、文を入れ終わったときのままか。欄が画面より高いと、欄の下の行が増えただけで、見えている頭の位置がずれる。見えない所に書き足されれば、入力の版で気付く"""
        a, b = tsumeru(self.ran() or ""), self.kakutei
        return a == b or bool(self.nama.get("ue")) and min(len(a), len(b)) > 40 and (a.endswith(b) or b.endswith(a))

    def _yameru(self, x: Exception, w: str) -> NoReturn:
        """w を欄に入れきれなかったときの片付け。入れた分だけを消して、理由を投げる。送るキーはまだ押していないので、本人がターミナルで送っていなければ、文は届いていない"""
        e = x if isinstance(x, Kotowari) else Kotowari(self.riyuu(x), str(x))
        if e.w in (KIETA2, FUTASHIKA):           # 今回は、まだ何も入れていない。前に入れた文が渡ったかは分からない・欄にあるのが自分の字か分からないので、消さない
            raise e
        w, e.wakaranai, kieta, keshita = self.ireta or w, False, False, not self.utta
        try:
            if self.utta and (e.w == UMARE or self.umarekawatta()):      # 入れた字は、前のターミナルと一緒に無くなった
                e.w, keshita, e.wakaranai = UMARE, True, True      # その前に、本人が Enter を押したかもしれない
                NOKORI.pop(self.p, None)
            elif self.utta:
                if e.w == UTARETA:               # 打たれた字が画面に出る前は、欄が空に見える
                    matsu(self.ran, max(OKURE, 3 * self.okure), .3)
                kieta = self._kieta()
                keshita = kieta or self.kesu(w) and self.mieta and self.ai != "agy"      # agy は、欄の字と案内を見分けられないことがある
                kieta |= keshita and e.w == UTARETA      # 消していないのに空になった
        except (Kotowari, RuntimeError):         # 欄を読めない。書けたかが分からなかった字は、あとから欄に出ることもある
            pass
        if kieta:
            raise Kotowari(KIETA, e.aya, True) from x
        if not keshita:
            self._nokosu(w, e.w)
            e.wakaranai = e.w == UTARETA         # 打った人が続けて Enter を押せば、文も一緒に渡る。画面に出るまでは分からない
            e.w += "。文がセッションの入力欄に残っていたら、次に送るときに消せる"
        raise e from (None if e is x else x)

    def _haitta(self, bun: str) -> bool:
        """文が欄に入り終わって、もう動いていない"""
        w = self.ran()
        if not self.onaji(bun, w or "") or time.sleep(.3) or not matsu(lambda: self.ran() == w, 1):
            return False
        if self.nama["mienai"]:                  # 入り終わったかは見えない。Claude は、300 字を超える文の終わりと一緒に届いた Enter を捨てるので、間を長く置く
            time.sleep(min(5, .3 + 2 * (tokei() - self.itsu) + len(bun) / 3000))
        self.kakutei = tsumeru(w or "")
        return True

    def _ireru(self, bun: str) -> None:
        """欄が空のときだけ、文を入れる"""
        self._aki(bun)
        if re.search(r"(?:^|\s)[@$/]\S*$|\\$", bun):      # 名前の候補が開いたままだと Enter が候補を選ぶだけになり、「\」のあとの Enter は改行になる
            bun += " "
        self.utsu(bun)

    def utsu(self, w: str) -> None:
        """空の欄に文を入れる。呼び出しの名前は打ち、ほかは貼る。長い文は畳まれて出るので、名前まで貼ると、呼び出しにならない"""
        n = m.end() if (m := YOBU.match(w)) else 0
        self.ichido(w, lambda x: x[:n] + (self.hari(x[n:]) if x[n:] else ""), self.hitome(w) or self.nama["mienai"] and len(w) <= 100 and w.count("\n") < 3)

    def ichido(self, w: str, ji: Callable[[str], str], mieru: bool) -> None:
        """空の欄に、文 w を 1 回で書く。ji = 文を、打つ字の列にする。mycmux は 0.91.5 から、書いた文が Enter を待っている間、次の文を断るので、分けて書けない。
        mieru でなければ、欄に全部は見えない長さ。同じ時に席で打たれた字が、見えない頭に混ざっても気付けない。先に、欄に全部見える短い頭だけを入れ、欄がそれだけになったのを見てから、消して書く"""
        kara = self._miru(lambda: self.ran() == "")
        if not mieru:
            a = self.ireta = self.atama(w)
            dake = self._miru(lambda: self.onaji(a, zenbu=True))
            self._uchi1(ji(a), kara)
            if not self._desorou(a, False, True):
                raise Kotowari(HAIRANAI)
            if self.nuki:                        # 期待値を付けられない席では、消すキーは守られない。消さずに、続きを足す (分けて書けないのは 0.91.5 からで、期待値を付けられない席があるのは 0.91.4 まで)
                self.ireta = w
                return self._uchi1(sakaime((ji if AS.claude_gata(self.ai) else self.hari)(w[len(a):])), dake)
            self._uchi1("\x7f" * (len(a) + 5), dake)
            if not matsu(lambda: self.ran() == "" and not self.aru(), OSOI):
                raise Kotowari(HAIRANAI)
            self.utta = self.mieta = self.fureta = False      # 欄は、何も入れていないときに戻った
        self.ireta = w
        self._uchi1(sakaime(ji(w)), kara)

    def kizamu(self, w: str) -> None:
        """文を短く区切って貼り、欄に出たのを見てから次を貼る。呼び出しの名前は打つ。
        書いた文が Enter を待っていると、mycmux が次の字を断る (0.91.5 から)。終わりに空白を 1 つ付けて書き、それを消すキーで消すと、待っていないことになる"""
        n, na = 0, YOBU.match(w)
        while n < len(w):
            m = na.end() if na and not n else kiri(w, n) if n else len(self.atama(w))
            self.ireta = w[:m]
            self._uchi1((w[:m] if na and not n else self.hari(w[n:m])) + " ", self._miru(lambda: self.onaji(w[:n]) if n else self.ran() == ""))      # noqa: B023  この行の中で呼ばれる
            if not self._desorou(w[:m], False, not n):
                raise Kotowari(HAIRANAI)
            self._uchi1("\x7f")
            n = m

    def _uchi1(self, w: str = "", yoi: Callable[[], Any] | None = None, key: str = "") -> None:
        """返事だけが来なかったときは、入ったものとして進む。本当に入ったかは、そのあとの画面で確かめる"""
        try:
            self.uchi(w, key, yoi)
        except Kotowari as e:
            if not e.wakaranai or e.w == UMARE:
                raise

    def _kimeru(self, kore: Callable[[], Any], yoi: Callable[[], Any], w: str = "", key: str = "") -> None:
        """質問 kore の答えを決めるキーを 1 回押し、質問が閉じるのを見る"""
        self._uchi1(w, yoi, key)
        if not matsu(lambda: not kore(), 20):
            raise Kotowari("答えが届いたかを確かめられなかった", "", True)
        self._onaji_umare()

    def _jibun(self, bun: str, r: str | None = None) -> bool:
        """欄にあるのが、bun の全部か途中までだけ。席で書き足された字があれば False。r = もう読んである欄の字"""
        r = (self.ran() if r is None else r) or ""
        if self.nama["mienai"] or self._kakure(r) and self.hitome(bun):      # うしろは、本人の書きかけに混ざっているとき。onaji が False を返す
            return self.onaji(bun, r)
        w = tsumeru(MORE.sub("", r))
        a, t = HARI.sub("", w), tsumeru(bun)
        if not t:
            return not a and bool(r)
        return hame(bun, w, False) if "[PastedContent" in w else bool(w) and (a in t if a != w or len(a) > self._ichibu() else t.startswith(a))

    # ---------- 質問に答える ----------
    def _deru(self, kore: Callable[[], Any], hoka: Callable[[], Any]) -> bool:
        """質問が席の画面に出るまで待つ。会話の記録のほうが先に書かれ、混んでいると、画面に出るのは 10 秒を超えて遅れる。hoka = ほかの質問が出ている (待っても変わらない)"""
        t = k = tokei()
        while tokei() - t < OSOI:
            if kore():
                return self._ochitsuku(kore)
            if not hoka():
                k = tokei()
            elif tokei() - k > 4:
                break
            time.sleep(.15)
        return False

    def _ochitsuku(self, kore: Callable[[], Any]) -> bool:
        """見えている質問が、いま開いている物か。席の画面が遅れて映っていると、前の質問が見えたまま、次の質問が開いている。
        開いてから間もないときは、しばらく見続けて、質問が替わらないのを確かめる。そのときの番号を控え、そのあとで替わったら uchi が断る"""
        t, mi = tokei(), time.time()
        mae: str | None = None
        while tokei() - t < 15:
            st = self.yousu()
            n, a = hiraite(st), (st["view"].get("attention") or {}).get("state_since")
            if n != mae:
                mae, mi = n, time.time()
            if not kore() or not self.mada():
                return False
            kara = a / 1000 if n and a else mi       # この番号が付いた時刻。mycmux が質問を知らない AI では、見始めた時刻
            if time.time() - kara > (OKURE if kara == mi or abs(kara - self.toi_t) < 8 else 6):      # 質問よりずっとあとに付いた番号は、次の質問の物かもしれない
                self.att, self.han = n, self.han or {st["input_revision"]}
                return True
            time.sleep(.2)
        return False

    def _kotoba(self, v: str, yoi: Callable[[], Any], ji: Callable[[], str], ran: Callable[[], Any] | None = None) -> Callable[[], bool]:
        """質問の欄に言葉を打ち、欄がその言葉だけかを見る関数を返す。ji = 欄に見えている字 (長い文は、一部の行だけが見える)。ほかの字と混ざったら、打った分だけ消して断る"""
        if not tsumeru(v):
            raise Kotowari("絵文字だけの答えは、セッションに入ったかを確かめられない。言葉を足すと送れる")

        def dake(m: int = len(v)) -> bool:
            """欄に見えているのが、v の m 字目までの一部だけか。続きがあるうちは、頭から見えていること"""
            w, t = tsumeru(ji()), tsumeru(v[:m])
            return len(w) >= min(12, len(t)) and (w in t if m == len(v) else t.startswith(w))
        n = 0
        for m in ([30] if len(v) > 40 and tsumeru(v[:30]) else []) + [len(v)]:      # 長い言葉は、短い頭だけを先に入れて、欄がそれだけになったのを見る
            ato = " " if self.ai == "agy" and m < len(v) else ""      # agy の質問には番号が付かないので、mycmux は、答えの頭も「Enter を待っている文」とみなす。終わりの空白を消すと、続きを打てる
            self._uchi1(v[n:m] + ato, ran if n and ran else yoi)
            if not matsu(lambda: dake(m), OSOI):      # noqa: B023  この行の中で呼ばれる
                if not self.hen():               # 人が席で打っていなければ、入れた分だけを消す
                    self._uchi1("\x7f" * (m + len(ato)), ran or yoi)
                raise Kotowari(KAKIKAKE)
            self.okure, n = max(self.okure, tokei() - self.itsu), m
            if ato:
                self._uchi1("\x7f", ran or yoi)
        return dake

    def kotaeru(self, q: list[dict[str, Any]], k: dict[int, list[int] | str], owatta: bool) -> None:
        raise NotImplementedError

    def ugoiteru(self) -> bool:
        """作業中のときだけ出る字が、画面の下の方にあるか"""
        return any(self.UGOKU in x.w for x in shita(self.gamen(), self.SHITA))

    def tomeru(self) -> str:
        """作業を止める。途中で送って、まだ渡っていなかった言葉が欄に戻ったときは、それを消して返す"""
        self.att, self.matte = None, True
        w = self.yomeru()
        if w is None and (hiraite(self.yousu()) or self.toi()):
            raise Kotowari(MATTERU)
        if w:
            raise Kotowari(KAKI, ka=self.kaki())
        for _ in range(4):                       # 送ってあった言葉があると、止めたあとにそれで始まるので、もう 1 回止める
            if not matsu(self.ugoiteru, 1.6):
                w = self.ran()
                if w and not self.kesu(w):
                    w = ""
                return w or ""
            self._uchi1(key=self.TOMERU)
            matsu(lambda: not self.ugoiteru(), 12)
        raise Kotowari("セッションが止まらなかった")

    def kaeru(self, mo: str, na: str, ef: str) -> str:
        """モデル (元の名前 mo・画面の名前 na) と effort を、この席だけ替える。席の画面に出た結果の文を返す"""
        raise NotImplementedError

    def _meirei(self, w: str, kai: int = 0) -> None:
        """スラッシュコマンドを 1 つ打って、開く。w = 「/名前」か「/名前 文」、kai = 入れ直した回数"""
        nokoru = (lambda: self.onaji(w)) if " " in w else lambda: tsumeru(r := self.ran() or "") == tsumeru(w) and not self._kakure(r)
        self.utta = self.mieta = False
        try:
            if " " in w:                         # うしろの文は長いことがあるので、ふつうの文と同じに入れる
                self._ireru(w)
                haitta = self._desorou(w)
            else:
                self._aki()
                self.uchi(w, yoi=lambda: self.ran() == "")
                self.mieta = haitta = bool(matsu(nokoru, OSOI))
                self.okure = max(self.okure, tokei() - self.itsu)
            if not haitta:
                raise Kotowari("セッションの入力欄にコマンドが入らなかった")
        except (Kotowari, RuntimeError) as e:
            self._yameru(e, w)
        self._nokosu(w)
        time.sleep(.3)
        try:
            self._uchi1("", nokoru, "enter")
        except Kotowari as e:
            if e.w == KAWARI and kai < 3 and self._modosu(w):
                return self._meirei(w, kai + 1)
            self._nokosu(w, e.w)
            e.w += "" if e.w == UMARE else "。コマンドは、セッションの入力欄に残っている"
            raise
        if not matsu(lambda: not nokoru(), 20):
            raise Kotowari("コマンドがセッションの入力欄に残ったままになっている", "", True)
        self._onaji_umare()
        NOKORI.pop(self.p, None)
        self.matte = True                        # このあとは、開いた一覧の操作

    def meirei(self, w: str) -> None:
        self._meirei(w)
