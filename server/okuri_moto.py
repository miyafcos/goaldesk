"""席の入力欄・質問・切り替えの画面を操作する。AI ごとに画面とキーが違う所を、ここにまとめる。

okuru   欄が空のときだけ文を入れ、入ったのを見てから Enter を 1 回押す
kotaeru 席が開いている質問に答える
tomeru  作業を止める
kaeru   モデルと effort を、その席だけ替える
meirei  席のコマンドを 1 つ打つ
どれも、画面が思ったとおりでなければ何も確定せずに Kotowari を投げる。文を送り直すことはしない。
"""
from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

SEN = re.compile(r"^\s*(?:─{10,}|─+ (?:[↑↓] \d+ more(?: lines?)?|History \d+/\d+(?: · [↑↓] \d+ more(?: lines?)?)?) ─+)\s*$")      # 入力欄の上下の線。History は、↑ で前に送った言葉を呼び出しているとき
KAKIKAKE = "セッションの質問の欄に、書きかけが残っている。ターミナルで消すと、ここから答えられる"
KAKI = "セッションの入力欄に、前の書きかけ「{}」が残っている"      # {} には、残っている字が入る
KIERU = re.compile(r"[\s\u200b-\u200d\u20e3\ufe0e\ufe0f\U00010000-\U0010ffff]+")      # 席の画面に、そのとおりに出ない字 (空白・絵文字・一部の漢字)。比べるときは、どちらからも除く
MORE = re.compile(r"^\s*[↑↓] \d+ more lines?\s*$", re.M)      # 欄が長いとき、隠れている行の数を示す行
HARI = re.compile(r"\[(?:PastedContent\d+chars|Pastedtext#\d+(?:\+\d+lines?|chars)?)\]")      # 長い文は、欄にはこの印で出る。欄の端で折れるので、空白を詰めてから探す
KIGOU = {"!": "！", "?": "？"}                    # 文の頭にあると、席がシェルのコマンドやヘルプの合図として受け取る字
USUI = 8                                         # 薄い字の印
FUMEI = ("mycmux socket request failed", "mycmux closed the socket", "mycmux returned an invalid", "Frontend response timed out", "Frontend dropped the request")      # 頼んだあとの返事が来なかった。済んだかは分からない
KAKUMAE = re.compile(r"^(?:pane\.send_text|Frontend not ready|cannot read mycmux port|mycmux rejected the request)|WinError 10061")      # 書き込む前に断られたと分かる失敗。ほかの失敗は、書き込まれたかもしれない
HIRAITA = "セッションで確認か質問が開いたので、送らなかった"
HIRAITERU = "セッションで確認か質問が開いているので、送らなかった"
TOCHUU = "PC が混んでいてターミナルの画面を読めず、送る手前で止めた"
SEMAI_HABA = 10                                  # 端末の幅がこの桁に満たないと、入力欄の線も打った字も画面に出ない。mycmux で列の多いワークスペースを狭いウィンドウで開くと、2 桁まで縮む
SEMAI = "mycmux で、このセッションの列の幅が狭すぎて、入力欄が見えない"
ZURE = "mycmux の画面に、起動し直す前の状態が残っていて、送れなかった"
SHOUGOU = ("expectedAttentionId", "expectedSessionEpoch", "expectedSessionRevision", "expectedInputRevision")
MATTERU = "セッションで確認か質問が開いて、答えを待っている。答えるか、「ターミナルを見る」で Esc を押すと閉じる"
WAKARANAI = "セッションに書き込めたかが分からない"
KIETA = "セッションの入力欄に入れた文が、ターミナルで送られたか、消された"
KIETA2 = "前に入れた文が、セッションの入力欄に見えない。ターミナルで送ったか、消したか、画面に出るのが遅れている"
UTARETA = "セッションで同時に字かキーが打たれたので、途中でやめた"
HAIRANAI = "セッションの入力欄に文が入ったのを確かめられなかったので、送らなかった"
OSOI = 40                                        # PC が混んでいるとき、打った字が画面に出るまで待つ秒
OKURE = 2.5                                      # 席の画面は、混んでいると遅れて映る。質問が替わったりしたあとは、これだけ待ってから見直す (秒)
KIETA_T: dict[str, float] = {}                   # 席 → NOKORI に入れた時刻
KIETA_BYOU = 240                                 # 欄に残した文が無くなったのを、本人が送ったか消したとみなす秒。自動のやり直し (todokeru.py の MATA。最長 150 秒) より長くする
NOKORI: dict[str, tuple[str, set[int]]] = {}     # 席 → (欄に入れたのに送れなかった文, そのときの入力の版)。次に送るときに、版が同じなら (だれも席で打っていなければ) 消す
ANNAI: dict[str, str] = {}                      # 席 → 空の欄に出ていた案内の字 (空白を詰めた物)。色の付かない読み方 (gamen_yomu の moji) では、案内と打った字を見分けられないので、これと比べる
JIKAN = re.compile(r"\(?\b\d+\s?(?:h|m|s|ms)\b(?:\s?\d+\s?(?:m|s)\b)*|[\d.,]+k?\s*tokens?|\b\d{1,2}:\d\d(?::\d\d)?\b|[✻✽✶✳✢⏺◐◓◑◒\u2800-\u28ff]")      # 見ている間に、ひとりでに変わる字
ERANDA = re.compile(r"[❯›>●○◉◯•]|(?<=[(\[])[ xX✓✔](?=[)\]])")      # 一覧の、選んでいる行と付けた印
EFNA = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high", "persistent": "Persistent", "max": "Max", "ultra": "Ultra"}


class Kotowari(Exception):
    """送らなかった・答えなかった理由。w は画面に出す文、wakaranai は届いたかが分からないとき。ka は、欄に残っている書きかけの [字, 印]"""

    def __init__(self, w: str, aya: str = "", wakaranai: bool = False, ka: list[str] | None = None) -> None:
        super().__init__(w)
        self.w, self.aya, self.wakaranai, self.ka = w, aya, wakaranai, ka


@dataclass
class Gyou:
    w: str                                       # 1 行の字
    koi: str                                     # 薄い字を除いた字


def shita(g: list[Gyou], n: int) -> list[Gyou]:
    """短い会話の下に余った空行だけを除き、末尾 n 行を返す。途中の空行は数える。"""
    z = len(g)
    while z and not g[z - 1].w.strip():
        z -= 1
    return g[max(0, z - n):z]


def tsumeru(s: str) -> str:
    return KIERU.sub("", s)


def nando(f: Callable[[], Any]) -> Any:
    """読んでいる間に席の画面が変わると、mycmux は読み取りを断る。少し待って読み直す。PC が混んで、画面の読み取りが時間切れになったときも同じ (読むだけなので、何回でも頼める)"""
    kire = 0
    for _ in range(8):
        try:
            return f()
        except RuntimeError as e:
            osoi = "Terminal IPC timed out" in str(e)      # 1 回に 4 秒かかる
            kire += osoi
            if not osoi and "generation changed" not in str(e) or kire > 2:
                raise
            time.sleep(.1)
    return f()


def fumei(e: Exception) -> bool:
    """mycmux の返事だけが来なかった失敗。つながらなかったときは、何も頼めていない"""
    return str(e).startswith(FUMEI) and "WinError 10061" not in str(e)


def kireta(e: Exception) -> bool:
    """mycmux とのつながりの失敗か (返事が来ない・受け付ける用意ができていない)"""
    return fumei(e) or bool(re.search(r"^(?:Frontend not ready|cannot read mycmux port)|WinError 10061", str(e)))


def hiraite(st: dict[str, Any]) -> str:
    """席で開いている確認か質問の番号。無ければ ""。「終わった」「失敗」「枠の上限」の印は、答えを待っている物ではない"""
    a = st["view"].get("attention") or {}
    return str(a.get("attention_id") or "?") if a.get("kind") in ("input", "approval") else ""


def hame(bun: str, w: str, owari: bool) -> bool:
    """欄に見えている字 w (空白を詰めた物) が、文 bun の途中から終わりまで (owari でなければ、どこまでか) と同じか。
    PC が混んでいると、Codex は 1 回の貼り付けを「[Pasted Content 1239 chars]」とふつうの字に分けて出す。印の字数だけ文を進めて、前後の字を照らす"""
    x, bun, mita = re.split(r"\[PastedContent(\d+)chars\]", w), f" {bun} ", list[str]()      # 送り方によって、頭か終わりに空白が付く
    for k in range(1, len(x), 2):                # 字数が同じ印の 2 つ目からは、あとに番号が付く
        mita.append(x[k])
        x[k + 1] = x[k + 1].removeprefix(f"#{mita.count(x[k])}") if mita.count(x[k]) > 1 else x[k + 1]
    t, b = tsumeru(bun), [i for i, c in enumerate(bun) if not KIERU.match(c)] + [len(bun)]

    def tsugi(i: int, k: int) -> bool:
        """t の i 字目から、k 番目の見えている字が始まるとみて、終わりまで合うか"""
        if not t.startswith(x[k], i):
            return False
        i += len(x[k])
        if k == len(x) - 1:
            return i == len(t) or not owari
        n, mae = int(x[k + 1]), b[i - 1] + 1 if i else 0
        return any(tsugi(bisect_left(b, e + n), k + 2) for e in range(mae, (b[i] if x[k] or k else len(bun) - n) + 1) if e + n <= len(bun))
    return any(tsugi(m.start(), 0) for m in re.finditer(f"(?={re.escape(x[0])})", t)) if x[0] else tsugi(0, 0)


def gyou_au(bun: str, w: str) -> bool:
    """欄の「[Pasted text #1 +1200 lines]」の行の数が、文 bun と合うか。w = 欄の字 (空白を詰めた物)。
    PC が混んでいると、貼り付けの途中までしか入らないことがある。印の外に見えている字は、bun の中で改行を数える。行の数の出ない印があれば、照らせないので合うとみなす"""
    x = re.split(r"\[Pastedtext#\d+(?:\+(\d+)lines?|\d*chars)?\]", w)
    if None in x:
        return True
    t, b, i, n = tsumeru(bun), [i for i, c in enumerate(bun) if not KIERU.match(c)] + [len(bun)], 0, sum(map(int, x[1::2]))
    for y in x[::2]:
        if y:
            i = t.find(y, i)
            if i < 0:                            # 見えている字は、呼んだ側が照らす
                return True
            n += bun.count("\n", b[i], b[i + len(y)])
            i += len(y)
    return abs(n - bun.count("\n")) < len(x)    # 印と字の境目の改行は、どちらに数えたかが分からない


def totonoeru(bun: str) -> str:
    """席に渡せる形にした文。頭の「!」と「?」だけの文は、席の操作の合図になるので、全角にする。タブも席では操作になる。表を貼った物は「 | 」で区切り、字下げは空白にする"""
    bun = bun.replace("\t", " | " if re.search(r"[^\t\n]\t", bun) else "    ")
    bun = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", bun.replace("\r\n", "\n")).strip()
    return KIGOU[bun[0]] + bun[1:] if bun[:1] == "!" or bun == "?" else bun


def kiri(w: str, n: int) -> int:
    """文を区切って入れるときの、n から始まる 1 回分の終わり。mycmux が 1 度に書く 1,024 バイトと、欄に見える行の数に収める。空白・改行・組み合わせて 1 字になる字の所では切らない。
    初めの 1 回は、欄に全部が見える短さにする。送る直前に席で書き始めた字があれば、一緒に見えるので気付ける"""
    i, b, g = n, 0, 0
    ji, gyou = (300, 6) if n else (100, 2)
    while i < len(w) and i - n < ji and g < gyou and (b := b + len(w[i].encode("utf-8", "replace"))) <= 1000:
        g += w[i] == "\n"
        i += 1
    return i if i == len(w) else next((m for m in range(i, max(n, i - 80), -1) if not KIERU.match(w[m - 1]) and not KIERU.match(w[m])), i)


def haba(w: str) -> list[list[Any]]:
    """文を、1 字の幅が同じかたまりに分ける。pane.screen の行と同じ並び"""
    r: list[list[Any]] = []
    n = 0
    for c in w:
        k = 2 if unicodedata.east_asian_width(c) in "WF" else 1
        if r and r[-1][1] == k:
            r[-1][2] += c
        else:
            r.append([n, k, c, None, None, 0])
        n += k
    return r


def gamen_yomu(c: Any, p: str) -> dict[str, Any]:
    """席の画面の、いちばん下。次の 2 つのときは、文だけの読み方 (pane.read) に替える。色とカーソルの位置は無くなり、moji が付く。
    - 見えていないタブの画面は、mycmux が最近の出力だけから作る。長く読まずにいると、点滅する印のほかが空で返る
    - 本人が mycmux で上へスクロールして読んでいる席は、その古い所が返り、カーソルの位置が無い (null)"""
    g = nando(lambda: c.send_request("pane.screen", {"sessionId": p, "scrollback": 0}))
    ue = not g.get("atBottom", True)
    if ue or sum(bool(x) for x in g["lines"]) < 4:
        l = nando(lambda: c.send_request("pane.read", {"sessionId": p, "lines": g["rows"]}))["lines"]
        if ue or sum(bool(x.strip()) for x in l) > sum(bool(x) for x in g["lines"]):
            g.update(lines=[haba(x) for x in l], cursor=None, moji=True)
    g["cursor"] = g.get("cursor") or {"row": -1, "col": -1, "visible": False}
    return g


def annai_da(p: str, w: str) -> bool:
    """文だけの読み方で欄に見えた字 w が、前に色で見分けた案内と同じか"""
    return bool(ANNAI.get(p)) and tsumeru(w) == ANNAI[p]


def narabi(x: dict[str, Any], l: list[str]) -> bool:
    """席に出ている選択肢 l が、画面で見た質問 x と同じ並びか (名前の頭を照らす)"""
    return len(l) > len(x["options"]) - 1 and all(tsumeru(w).startswith(tsumeru(y["label"])[:6]) for w, y in zip(l, x["options"]))


def matsu(f: Callable[[], Any], byou: float, aida: float = .15) -> Any:
    """f が真になるまで待つ。ならなければ最後の値"""
    t = time.time()
    while not (r := f()) and time.time() - t < byou:
        time.sleep(aida)
    return r


class Seki:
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
        self.utta = False                        # 欄に字を打った。打つ前に断られたときは、欄の字 (本人の書きかけ) を消さない
        self.fureta = False                      # 字かキーを 1 回でも書いた (書けたかが分からないときも)。このあとは、初めからやり直さない
        self.mieta = False                       # 打った字が、欄に見えた
        self.oshita = False                      # 文を送る Enter を押した (押せたかが分からないときも)
        self.st: dict[str, Any] = {}             # いちばん新しい、mycmux から見た席の様子
        self.zureta = False                      # mycmux の画面側だけが、起動し直す前の状態を持っている
        self.att: str | None = ""                # 開いていてよい確認・質問の番号。ほかの番号が開いていたら、何も押さない。None なら見ない
        self.han: set[int] | None = None         # 自分が最後に書いたあとの、席の入力の版。違えば、そのあとに人が席で打っている。書けたかが分からないときは、書く前とあとの 2 つ
        self.matte = False                       # 自分が開いた一覧を操作している間。人が席で触っても、画面に出るのを待って見直せば続けられる
        self.itsu = self.okure = 0.0             # 字を打った時刻と、それが画面に出るまでの秒
        self.toi: Callable[[], Any] = lambda: False      # 会話の記録で、質問が開いているか (文を送るとき)
        self.mada: Callable[[], Any] = lambda: True      # 会話の記録で、答える質問がまだ開いているか (答えるとき)
        self.sunda: Callable[[float], Any] = lambda a: False      # 会話の記録で、時刻 a (秒) に開いた確認が、もう片付いているか
        self.onaji_k: Callable[[float], Any] = lambda a: False    # 会話の記録で、時刻 a (秒) に開いた確認が、まだ開いたままか
        self.toi_t = 0.0                         # 答える質問が、会話の記録に書かれた時刻
        self.mou = ""                            # 片付いていると確かめた、確認・質問の番号

    # ---------- 画面とキー ----------
    def gamen(self) -> list[Gyou]:
        g = self.nama = gamen_yomu(self.c, self.p)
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
        while r and not r[-1].w:                 # 会話が短いと、下が空いている。下から何行と見る所が、字のある行から数えられるようにする
            r.pop()
        return r

    def annai(self, l: list[list[Any]]) -> None:
        """薄い字の印が付かない案内があれば、印を付ける"""

    def uchi(self, w: str = "", key: str = "", yoi: Callable[[], Any] | None = None) -> None:
        """字かキーを 1 回送る。何も書かれずに断られたときだけ、初めから見直して送り直す。
        見る順: 開いている確認・質問の番号 → 自分のあとに人が席で打っていないか → 画面 (yoi)。どれも席の様子を取ったあとに見るので、そのあとで変われば mycmux が断る。
        人が打った字は、混んでいると何秒もあとに画面に出るので、画面でなく入力の版で気付く。文や答えを打っている途中なら、そこでやめる。
        一度断られた Enter は、mycmux の守りが弱くなり、開いた確認にも入る。だから、打ち直すときも番号から見直す。
        確認・質問の番号で断られたときは、番号が消えたか替わったときだけ、1 回送り直す。同じ番号が開いたままなら、何回送っても断られるので、すぐにやめる。
        何も開いていないのに続けて断られたら、画面側だけが前の状態を持っている (_zureta)。そのときは、照合の条件を付けずに渡す"""
        aya, kotowarareta, kai = "", None, 0     # kotowarareta = 番号で断られたときに渡した番号。kai = つながらずに断られた回数
        zure: list[tuple[str, Any]] = []         # 番号か起動の版で断られたときの (理由, 起動の版)
        for _ in range(8):
            try:
                st = self.st = self.b._status_entry(self.p)
                a = self.b._send_args(self.p, text=w, **({"key": key} if key else {}), state=st)
            except RuntimeError as e:
                aya = str(e)
                time.sleep(.25)
                continue
            if self.att == "" and kotowarareta is not None and hiraite(st) == kotowarareta != "":
                raise Kotowari(HIRAITERU, aya)
            if self.att is not None and (hiraite(st) != self.att and (self.att or not self.furui(st)) or not self.att and self.toi()):
                raise Kotowari("セッションの質問が替わったので、答えなかった" if self.att else HIRAITA, aya)
            if not self.mada():
                raise Kotowari("この質問は、もう閉じている", aya)
            if self.han is not None and st["input_revision"] not in self.han:
                if not self.matte:
                    raise Kotowari(UTARETA, aya)
                self.han = {st["input_revision"]}
                matsu(lambda: self.gamen() and None, max(OKURE, 3 * self.okure), .3)
                continue
            if yoi and not yoi():
                raise Kotowari("ターミナルの画面が変わったので、送らなかった", aya)
            if self.zureta and (w or key == "enter" and self.utta):
                a = {k: v for k, v in a.items() if k not in SHOUGOU}
            try:
                r = self.c.send_request("pane.send_text", a)
            except RuntimeError as e:
                aya = str(e)
                if KAKUMAE.search(aya) and kai < 1:      # 席の様子が変わっていて、受け付けなかった
                    kai += 1
                    time.sleep(.25)
                    continue
                if KAKUMAE.search(aya):
                    break
                self.fureta = True
                self.utta, self.han = self.utta or bool(w), {st["input_revision"], st["input_revision"] + 1}
                raise Kotowari(WAKARANAI, aya, True) from e
            aya, kaita = str(r.get("reason") or ""), r.get("enterWritten") or w and r.get("textWritten")      # pending_prompt の textWritten は、前に打った字のこと
            if r.get("sent") is False and not kaita:
                if self.zureta and not w:        # 照合の無い Enter は 1 回だけ。断られたあとは mycmux の下書きが無くなり、守りの無い Enter になる
                    break
                zure = [*zure, (aya, st["view"].get("session_epoch"))] if aya in ("attention_id", "session_epoch") else []
                if not self.zureta and self._zureta(st, zure, w):
                    self.zureta = True
                    continue
                if aya in ("attention_id", "pending_prompt") and self.att == "":
                    if kotowarareta is not None:
                        raise Kotowari(ZURE if aya == "attention_id" and not hiraite(st) else HIRAITERU, aya)
                    kotowarareta = hiraite(st)
                time.sleep(.25)
                continue
            self.utta |= bool(w)
            self.fureta = True
            if r.get("sent") is False or r.get("outcome") == "unknown" and r.get("enterWritten") is not True:
                self.han = {st["input_revision"], st["input_revision"] + 1}
                raise Kotowari(WAKARANAI, aya, True)
            self.han, self.itsu = {st["input_revision"] + 1}, time.time() if w else self.itsu
            return
        raise Kotowari(ZURE if self.att == "" and aya in ("attention_id", "session_epoch") and not hiraite(self.st) else MATTERU if aya in ("attention_id", "pending_prompt") else "セッションに書き込めなかった", aya)

    def _zureta(self, st: dict[str, Any], zure: list[tuple[str, Any]], w: str) -> bool:
        """mycmux の画面側だけが、起動し直す前の状態を持っているか。
        mycmux は、文を渡す前に、画面側が持つ番号と起動の版も比べる。起動し直したタブの版番号が前より小さいと、画面側は新しい状態を捨てる (0.91.4 まで) ので、正しい値を渡しても断られ続ける。
        確認も質問も開いていないのに、同じ起動の版で 2 回続けて断られたときに限る。条件を付けなくても、mycmux は本文を書く前と Enter の前に、質問待ち・起動の版・入力の版・相手の AI を、本体の値で確かめる。
        ponytail: agy は、mycmux が下書きを作らず、Enter に守りが付かないので、断られたままにする。mycmux の側が直れば、ここは要らない"""
        return bool(w) and self.ai != "agy" and self.att == "" and not hiraite(st) and len(zure) > 1 and zure[-1][1] == zure[-2][1]

    def yousu(self) -> dict[str, Any]:
        """mycmux から見た、いまの席の様子"""
        for _ in range(8):
            try:
                return self.b._status_entry(self.p)
            except RuntimeError:                 # ほかの席を開け閉めしている間は、断られることがある
                time.sleep(.25)
        raise Kotowari("セッションの様子を読み取れなかった")

    def hen(self) -> bool:
        """自分が最後に書いたあとに、人が席で打ったか"""
        return self.han is not None and self.yousu()["input_revision"] not in self.han

    def furui(self, st: dict[str, Any]) -> bool:
        """mycmux に残っている確認・質問の番号が、もう片付いた物か。Claude は、確認に答えても番が終わるまで番号が残る。ほかでも、PC が混んでいると、AI からの「片付いた」の
        知らせが時間切れになって残る。会話の記録で片付いているか、番号が付いてから長くたっていて、いまの画面に入力欄が出ていれば、片付いている。
        一度確かめた番号は、そのあとで自分が一覧を開いて入力欄が隠れても、片付いた物のまま"""
        n, a = hiraite(st), (st["view"].get("attention") or {}).get("state_since") or 9e15
        if not n or n == self.mou:
            return bool(n)
        tatta = time.time() - a / 1000
        if not (tatta > OSOI or tatta > OKURE and self.sunda(a / 1000)) or self.ran() is None:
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
        if r and (self.annaika(r) or moji and annai_da(self.p, r)):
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

    def mitame(self, r: str | None) -> tuple[str, str]:
        """さっき読んだ画面の (選んでいる行, 全部の字)。r = 欄の字。Grok は、選んでいる行を地の色だけで示すので、行ごとの地の色も入れる"""
        l = [self.TENMETSU.sub("", "".join(y[2] for y in x)) for x in self.nama["lines"]]
        iro = [[(y[4], y[5] & 16) for y in x if len(y) > 5 and y[2].strip()] for x in self.nama["lines"]]
        return r if r is not None else "\n".join([*(x for x in l if ERANDA.search(x)), *(str(max(set(x), key=x.count)) if x else "" for x in iro)]), JIKAN.sub("", "\n".join(l))

    def onaji(self, bun: str, r: str | None = None) -> bool:
        """欄にあるのが、文 bun の全部だけか。r = もう読んである欄の字"""
        r = (self.ran() if r is None else r) or ""
        w = tsumeru(MORE.sub("", r))
        a, t = HARI.sub("", w), tsumeru(bun)
        if not t:                                # 絵文字だけの文
            return not a and bool(r)
        if "[PastedContent" in w:
            return hame(bun, w, True)
        if a != w:                               # 畳まれた所のほかが、文の頭と同じ。欄が長くて、頭が隠れることもある
            return (t.startswith(a) or len(a) > 40 and a in t) and (bool(MORE.search(r)) or gyou_au(bun, w))
        return bool(a) and (a == t or (len(a) > 40 and t.endswith(a)))

    def hari(self, bun: str) -> str:
        """文を「貼り付け」として渡す字の列。そのまま打つと、長い文は入るのに何分もかかり、改行で送られてしまう AI もある"""
        return f"\x1b[200~{bun}\x1b[201~"

    def _nai(self) -> str:
        """入力欄が画面に無い理由"""
        return SEMAI if self.nama.get("cols", SEMAI_HABA) < SEMAI_HABA else "セッションに入力欄が出ていない"

    def _aki(self, bun: str = "") -> None:
        """欄が開いていて、空であること。版は欄を読む前に控えるので、このあと人が席で打てば、書く前に気付く。bun = これから入れる文"""
        han = self.yousu()["input_revision"]
        w = matsu(lambda: self.ran() is not None, 3) and self.ran()
        if w is None or w is False:
            n = self._nai()
            raise Kotowari(n + ("ので、送らなかった。mycmux でこのセッションを開き、列の幅を広げると送れる" if n == SEMAI else "ので、送らなかった。確認か一覧が開いたままか、AI が終わっている"))
        self.han = {han}
        if w or self.aru():
            n, mae = NOKORI.get(self.p, ("", set[int]()))
            if not (n and han in mae and self._jibun(n) and self.kesu(n)):      # 版が同じなら、あるのは自分が入れた字だけなので、途中までしか入っていなくても消せる
                raise Kotowari(KAKI, ka=self.kaki())
        n, mae = NOKORI.get(self.p, ("", set[int]()))
        if not w and n and han in mae:           # 打った字が、まだ画面に出ていないだけかもしれない。消すキーを続けて打っておけば、あとから出ても、これから入れる文だけになる
            for _ in range(len(n) // 9000 + 1):
                self._uchi1("\x7f" * min(9000, len(n) + 5))
        NOKORI.pop(self.p, None)
        if not w and bun and n and tsumeru(n) == tsumeru(bun) and han not in mae and time.time() - KIETA_T.get(self.p, 0) < KIETA_BYOU:      # 自動でやり直すまでの間に、欄に残っていた同じ文を、本人がターミナルで送ったか、消した。もう一度入れると、2 回渡ることがある
            raise Kotowari(KIETA2, "", True)

    def _desorou(self, bun: str, owari: bool = True) -> bool:
        """文が欄に出そろうまで待つ。owari でなければ、まだ続きがある文。PC が混んでいると、字が出るまで 10 秒を超えることがある。
        途中までしか出ていない間は長く待ち、ほかの字が混ざったまま変わらなくなったら、あきらめる。人が席で打ったら、そこでやめる"""
        t = k = m = time.time()
        mae: str | None = ""
        while time.time() - k < (OSOI if mae == "" or mae and self._jibun(bun, mae) else 8) and time.time() - t < 120:
            w = self.ran()
            if self._haitta(bun) if owari else self.onaji(bun, w or ""):
                self.mieta = True
                self.okure = max(self.okure, time.time() - self.itsu) if self.itsu else 0
                return True
            self.mieta |= bool(w)
            if w != mae:
                mae, k = w, time.time()
            if time.time() - m > 1:
                m = time.time()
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
        return bun[:1] == "/" and " " not in bun.strip() if r is None else not r or not self.onaji(bun, r)

    def okuru(self, bun: str) -> None:
        """bun は totonoeru を通した文。文を打ったあとで画面を読めなくなったら、Enter の前か後かで分ける。
        前なら、文は渡っていない。欄に残した文を控えておき、次に送るときに、Enter だけを押すか、消して入れ直す。控えが無いと、自分が打った文を本人の書きかけと取り違えて、そのあとも送れない (12/28)"""
        self.utta = self.mieta = self.oshita = False
        try:
            self._okuru(bun)
        except RuntimeError as e:
            if self.oshita:
                raise Kotowari("PC が混んでいてターミナルの画面を読めず、文が届いたかを確かめられない", str(e), True) from e
            if not self.utta:
                raise
            NOKORI[self.p], KIETA_T[self.p] = (bun, self.han or set()), time.time()
            raise Kotowari(TOCHUU + "。文は、セッションの入力欄に残っている", str(e)) from e

    def _okuru(self, bun: str) -> None:
        try:
            n, mae = NOKORI.get(self.p, ("", set[int]()))
            if tsumeru(bun) and tsumeru(n) == tsumeru(bun) == tsumeru(self.ran() or "") and self.yousu()["input_revision"] in mae:      # 前に送りそこねた同じ文だけが、欄に残っている。入れずに、送るキーだけを押す
                self.han = mae
            else:
                self._ireru(bun)
            if not self._desorou(bun):
                raise Kotowari(HAIRANAI, f"文 {len(bun)} 字・欄 {len(self.ran() or '')} 字")
        except Kotowari as e:
            self._yameru(e, bun)
            raise
        NOKORI[self.p] = (bun, self.han or set())
        try:
            self.uchi(*self.OKURU, yoi=lambda: matsu(lambda: tsumeru(self.ran() or "") == self.kakutei, 2))      # そのあと席で書き足された字を、一緒に送らない
        except Kotowari as e:
            self.oshita = e.wakaranai
            if not e.wakaranai and matsu(lambda: self.ran() is None or self._kieta(), max(OKURE, 3 * self.okure), .3) and self._kieta():      # 書き足した人が、続けて Enter を押すことがある
                raise Kotowari(KIETA, e.aya, True) from e
            if not e.wakaranai:
                KIETA_T[self.p] = time.time()
                e.w = (HIRAITA if self.ran() is None else "セッションの入力欄に字が書き足されたので、送らなかった" if e.w.startswith("ターミナルの画面が") else e.w) + "。文は、セッションの入力欄に残っている"
                raise
            if not matsu(lambda: self._nuketa(bun), 20):      # 返事だけが来なかった。欄から消えていれば、送れている
                raise
        else:
            self.oshita = True
            if not matsu(lambda: self._nuketa(bun), 20):
                raise Kotowari("セッションで確認か質問が開いて、文が届いたかを確かめられない" if self.ran() is None else "文がセッションの入力欄に残ったままになっている", "", True)
        NOKORI.pop(self.p, None)

    def _yameru(self, e: Kotowari, w: str) -> None:
        """w を欄に入れきれなかったときの片付け。入れた分だけを消す"""
        if self.utta and e.w == UTARETA:         # 打たれた字が画面に出る前は、欄が空に見える
            matsu(self.ran, max(OKURE, 3 * self.okure), .3)
        if self._kieta():
            raise Kotowari(KIETA, e.aya, True) from e
        if self.utta and not (self.kesu(w) and self.mieta and self.ai != "agy"):      # agy は、欄の字と案内を見分けられないことがある
            NOKORI[self.p], KIETA_T[self.p] = (w, self.han or set()), time.time()
            e.wakaranai |= e.w == UTARETA        # 打った人が続けて Enter を押せば、文も一緒に渡る。画面に出るまでは分からない
            e.w += "。文がセッションの入力欄に残っていたら、次に送るときに消せる"
        elif self.utta and e.w == UTARETA:       # 消していないのに空になった
            raise Kotowari(KIETA, e.aya, True) from e

    def _haitta(self, bun: str) -> bool:
        """文が欄に入り終わって、もう動いていない"""
        w = self.ran()
        if not self.onaji(bun) or time.sleep(.3) or self.ran() != w:
            return False
        self.kakutei = tsumeru(w or "")
        return True

    def _ireru(self, bun: str) -> None:
        """欄が空のときだけ、文を入れる"""
        self._aki(bun)
        if re.search(r"(?:^|\s)[@$/]\S*$|\\$", bun):      # 名前の候補が開いたままだと Enter が候補を選ぶだけになり、「\」のあとの Enter は改行になる
            bun += " "
        if m := re.match(r"[/$][a-z][\w:-]* (?=\S)", bun):      # skill の呼び出し。長い文は畳まれて出るので、名前だけを先に打つ
            self.uchi(m[0], yoi=lambda: self.ran() == "")
            if not matsu(lambda: tsumeru(self.ran() or "") == m[0].strip(), OSOI):
                raise Kotowari(f"セッションの入力欄に「{m[0].strip()}」が入ったのを確かめられなかったので、送らなかった")
            self.utsu(bun[m.end():], m[0])
        else:
            self.utsu(bun)

    def utsu(self, w: str, mae: str = "", f: Callable[[str], str] | None = None) -> None:
        """欄に文を入れる。mae = もう入っている字。長い文は、欄には終わりの数行しか見えない。短い頭だけを先に入れて (f = そのときの字の列の作り方)、欄がそれだけになったのを見てから、残りを入れる"""
        m = 0 if mae or len(w) <= 100 and w.count("\n") < 3 else kiri(w, 0)
        if m:
            self._uchi1((f or self.hari)(w[:m]), lambda: self.ran() == "")
            if not self._desorou(w[:m], False):
                raise Kotowari(HAIRANAI)
        self._uchi1(self.hari(w[m:]), lambda: (r := self.ran()) is not None and tsumeru(r) == tsumeru(mae + w[:m]))

    def kizamu(self, w: str, mae: str, f: Callable[[str], str]) -> None:
        """文を短く区切り、欄に出たのを見てから次を入れる。f = 1 回分の文を、打つ字の列にする"""
        n = 0
        while n < len(w):
            if n and not self._desorou(mae + w[:n], False):
                raise Kotowari(HAIRANAI)
            m = kiri(w, n)
            self._uchi1(f(w[n:m]), lambda: self.onaji(mae + w[:n]) if mae + w[:n] else self.ran() == "")      # noqa: B023  この行の中で呼ばれる
            n = m

    def _uchi1(self, w: str = "", yoi: Callable[[], Any] | None = None, key: str = "") -> None:
        """返事だけが来なかったときは、入ったものとして進む。本当に入ったかは、そのあとの画面で確かめる"""
        try:
            self.uchi(w, key, yoi)
        except Kotowari as e:
            if not e.wakaranai:
                raise

    def _kimeru(self, kore: Callable[[], Any], yoi: Callable[[], Any], w: str = "", key: str = "") -> None:
        """質問 kore の答えを決めるキーを 1 回押し、質問が閉じるのを見る"""
        self._uchi1(w, yoi, key)
        if not matsu(lambda: not kore(), 20):
            raise Kotowari("答えが届いたかを確かめられなかった", "", True)

    def _jibun(self, bun: str, r: str | None = None) -> bool:
        """欄にあるのが、bun の全部か途中までだけ。席で書き足された字があれば False。r = もう読んである欄の字"""
        r = (self.ran() if r is None else r) or ""
        w = tsumeru(MORE.sub("", r))
        a, t = HARI.sub("", w), tsumeru(bun)
        if not t:
            return not a and bool(r)
        return hame(bun, w, False) if "[PastedContent" in w else bool(w) and (a in t if a != w or len(a) > 40 else t.startswith(a))

    def kesu(self, bun: str) -> bool:
        """入れた文を、1 字ずつ消すキーで消す。欄にあるのが、その文だけのときに限る。ctrl-c は、作業まで止まる AI があるので使わない"""
        for _ in range(4):
            if not self._jibun(bun):
                break
            try:
                self._uchi1("\x7f" * min(9000, len(bun) + 5), lambda: self._jibun(bun))
            except Kotowari:                     # 人が席で書き足した・確認が開いた
                break
            matsu(lambda: not self.aru(), 8)
        return self.ran() == "" and not self.aru()

    def kaki(self) -> list[str]:
        """欄に残っている書きかけの [字, 印]。印は、消すときに、本人が見た物のままかを確かめるのに使う"""
        n = self.yousu()["input_revision"]
        a, _, w = self.shirushi()
        return [w, f"{a}.{n}"]

    def _mieru(self) -> tuple[str | None, str]:
        """欄に見えている字と、隠れている行の数の表示。欄が空なら ("", "")"""
        r = self.ran()
        n = next((w for x in reversed(self.nama["lines"]) if "more" in (w := "".join(y[2] for y in x)) and SEN.match(w)), "")
        return ("", "") if r == "" and not self.aru() else (r, n or "字")

    def _shizumaru(self) -> None:
        """欄が空になるか、欄の字が変わり終わるまで待つ"""
        t = k = time.time()
        mae: tuple[str | None, str] = ("", "")
        while (x := self._mieru()) != ("", "") and time.time() - k < .8 and time.time() - t < 40:
            if x != mae:
                mae, k = x, time.time()
            time.sleep(.15)

    def arau(self, mi: str, mode: Callable[[], Any]) -> None:
        """欄の書きかけを全部消す。mi = 本人が見て「消す」を押した書きかけの印。そのあとに席で何か打たれていれば、消さない。mode = 字を消せる入力モードにする (書くのは uchi だけ)"""
        a, _, n = mi.partition(".")
        v, r = self.yousu()["input_revision"], self.ran()
        if r is None:
            raise Kotowari(self._nai())
        if r and (self.shirushi()[0] != a or str(v) != n):
            raise Kotowari("セッションの入力欄が、見ていたときから変わっている。いまは「{}」", ka=self.kaki())
        self.han = {v}
        mode()
        yoi: Callable[[], Any] | None = lambda: self.shirushi()[0] == a      # noqa: E731
        for _ in range(60):
            r = self._mieru()
            if r == ("", ""):
                break
            k = min(400, len(r[0] or "") + 5)       # 多く送ると、席がさばき終わるまで、次に打つ字が出ない
            try:                                 # 行の終わりへ動いてから、前と後ろを消す
                self._uchi1("\x05" + "\x7f" * k + "\x1b[3~" * k, yoi)
            except Kotowari as e:
                if e.w == HIRAITA:
                    raise Kotowari("セッションで確認か質問が開いた", e.aya) from e
                break
            if not matsu(lambda: self._mieru() != r, 12):      # noqa: B023  この行の中で呼ばれる
                if self.nama.get("moji") and r[0]:       # 色を読めない間に見えていた字が、消すキーで変わらない。打った字ではなく、案内
                    ANNAI[self.p] = tsumeru(r[0])
                break
            self._shizumaru()
            yoi = None                           # 2 回目からは、欄の字は自分が消した分だけ変わる。人が席で打つと版が変わるので、uchi が断る
        if self._mieru() != ("", ""):
            raise Kotowari(self._nai()) if self.ran() is None else Kotowari("消しきれていない。セッションの入力欄は、いまは「{}」", ka=self.kaki())
        NOKORI.pop(self.p, None)

    # ---------- 一覧から選ぶ ----------
    def ugokasu(self, ima: Callable[[], int], saki: int, ue: str = "up", shita: str = "down", kai: int = 40) -> None:
        """選んでいる行を saki まで動かす。1 つ動くたびに画面で確かめる"""
        for _ in range(kai):
            n = matsu(lambda: ima() >= 0, 2) and ima()
            if n is False or n < 0:
                raise Kotowari("ターミナルの一覧を読み取れなかった")
            if n == saki:
                return
            if not self.susumu(shita if saki > n else ue, ima):
                break
        raise Kotowari("ターミナルの一覧で、選びたい行まで動けなかった")

    def susumu(self, key: str, ima: Callable[[], Any], byou: float = 12) -> bool:
        """キーを 1 回押して、選んでいる所 (ima) が変わるまで待つ。変わらないうちにもう一度押すと、混んでいるときは、あとから 2 つ動いてしまう"""
        mae = ima()
        self._uchi1(key=key)
        return bool(matsu(lambda: (x := ima()) != mae and x not in (-1, "", None), byou))

    def _deru(self, kore: Callable[[], Any], hoka: Callable[[], Any]) -> bool:
        """質問が席の画面に出るまで待つ。会話の記録のほうが先に書かれ、混んでいると、画面に出るのは 10 秒を超えて遅れる。hoka = ほかの質問が出ている (待っても変わらない)"""
        t = k = time.time()
        while time.time() - t < OSOI:
            if kore():
                return self._ochitsuku(kore)
            if not hoka():
                k = time.time()
            elif time.time() - k > 4:
                break
            time.sleep(.15)
        return False

    def _ochitsuku(self, kore: Callable[[], Any]) -> bool:
        """見えている質問が、いま開いている物か。席の画面が遅れて映っていると、前の質問が見えたまま、次の質問が開いている。
        開いてから間もないときは、しばらく見続けて、質問が替わらないのを確かめる。そのときの番号を控え、そのあとで替わったら uchi が断る"""
        t = mi = time.time()
        mae: str | None = None
        while time.time() - t < 15:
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
            self._uchi1(v[n:m], ran if n and ran else yoi)
            if not matsu(lambda: dake(m), OSOI):      # noqa: B023  この行の中で呼ばれる
                if not self.hen():               # 人が席で打っていなければ、入れた分だけを消す
                    self._uchi1("\x7f" * m, ran or yoi)
                raise Kotowari(KAKIKAKE)
            self.okure, n = max(self.okure, time.time() - self.itsu), m
        return dake

    def tojiru(self, deteru: Callable[[], Any]) -> None:
        """自分が開いた一覧 (deteru) を、何も変えずに閉じる。席の確認や質問が出ているときは、押さない"""
        for _ in range(3):
            if not deteru():
                return
            self._uchi1("", deteru, "esc")
            time.sleep(.5)

    def kotaeru(self, q: list[dict[str, Any]], k: dict[int, list[int] | str], owatta: bool) -> None:
        raise NotImplementedError

    def ugoiteru(self) -> bool:
        """作業中のときだけ出る字が、画面の下の方にあるか"""
        return any(self.UGOKU in x.w for x in shita(self.gamen(), self.SHITA))

    def tomeru(self) -> str:
        """作業を止める。途中で送って、まだ渡っていなかった言葉が欄に戻ったときは、それを消して返す"""
        self.att, self.matte = None, True
        w = self.ran()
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

    def _meirei(self, w: str) -> None:
        """スラッシュコマンドを 1 つ打って、開く。w = 「/名前」か「/名前 文」"""
        nokoru = (lambda: self.onaji(w)) if " " in w else lambda: tsumeru(self.ran() or "") == tsumeru(w)
        self.utta = self.mieta = False
        try:
            if " " in w:                         # うしろの文は長いことがあるので、ふつうの文と同じに入れる
                self._ireru(w)
                haitta = self._desorou(w)
            else:
                self._aki()
                self.uchi(w, yoi=lambda: self.ran() == "")
                self.mieta = haitta = bool(matsu(nokoru, OSOI))
                self.okure = max(self.okure, time.time() - self.itsu)
            if not haitta:
                raise Kotowari("セッションの入力欄にコマンドが入らなかった")
        except Kotowari as e:
            self._yameru(e, w)
            raise
        NOKORI[self.p] = (w, self.han or set())
        time.sleep(.3)
        try:
            self._uchi1("", nokoru, "enter")
        except Kotowari as e:
            e.w += "。コマンドは、セッションの入力欄に残っている"
            raise
        if not matsu(lambda: not nokoru(), 20):
            raise Kotowari("コマンドがセッションの入力欄に残ったままになっている", "", True)
        NOKORI.pop(self.p, None)
        self.matte = True                        # このあとは、開いた一覧の操作

    def meirei(self, w: str) -> None:
        self._meirei(w)


def kakomi(g: list[Gyou], shirushi: str) -> tuple[int, int] | None:
    """横線 2 本で挟まれた入力欄の、上と下の行。長い文で上が隠れた欄は、上の線に「↑ 2 more」と出て、頭の印が見えない"""
    n = [i for i, x in enumerate(g) if SEN.match(x.w)]
    if len(n) < 2 or n[-1] - n[-2] < 2:
        return None
    return (n[-2], n[-1]) if "↑" in g[n[-2]].w or g[n[-2] + 1].w.lstrip().startswith(shirushi) else None


def nakami(g: list[Gyou], n: tuple[int, int], shirushi: str) -> str:
    """入力欄の中の字。頭の印は除く"""
    w = "\n".join(x.koi for x in g[n[0] + 1:n[1]]).strip()
    return w.removeprefix(shirushi).strip() if "↑" not in g[n[0]].w else w
