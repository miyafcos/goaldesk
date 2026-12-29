"""入力欄に打つ字の列を作る・欄に見えている字と文を比べる。画面も mycmux も触らない、字だけの計算"""
from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass
from typing import Any

from mycmux_yomu import SEN, haba

KIERU = re.compile(r"[\s\u200b-\u200d\u20e3\ufe0e\ufe0f\U00010000-\U0010ffff]+")      # 席の画面に、そのとおりに出ない字 (空白・絵文字・一部の漢字)。比べるときは、どちらからも除く
KIGOU = {"!": "！", "?": "？"}                    # 文の頭にあると、席がシェルのコマンドやヘルプの合図として受け取る字
MUKOU = "\x1b[3~"                                # Delete。カーソルが欄の終わりにあれば、何も起こらない
YOBU = re.compile(r"[/$][a-z][\w:-]* (?=\S)")    # skill とコマンドの呼び出しの頭


@dataclass
class Gyou:
    w: str                                       # 1 行の字
    koi: str                                     # 薄い字を除いた字


def tsumeru(s: str) -> str:
    return KIERU.sub("", s)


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


def kiri(w: str, n: int, ji: int = 300, gyou: int = 6) -> int:
    """文を区切るときの、n から始まる 1 回分の終わり。ji 字と gyou 行、mycmux が 1 度に書く 1,024 バイトに収める。空白・改行・組み合わせて 1 字になる字の所では切らない"""
    i, b, g = n, 0, 0
    while i < len(w) and i - n < ji and g < gyou and (b := b + len(w[i].encode("utf-8", "replace"))) <= 1000:
        g += w[i] == "\n"
        i += 1
    return i if i == len(w) else next((m for m in range(i, max(n, i - 80), -1) if not KIERU.match(w[m - 1]) and not KIERU.match(w[m])), i)


def kugiru(w: str) -> str:
    """文を、Claude に打つ字の列にする。800 字を超える字が続けて届くと、Claude は貼り付けた物とみなし、会話に「貼り付けた物」の印を付けて渡す。本人の言葉として扱われなくなる。
    続けて届くかは PC の混み具合で変わるので、長い文には、効き目の無いキーを途中に挟む。何字でも、1 回で書いても、打った字として入る。
    挟む所は、mycmux が 1 度に書く 1,024 バイトの境目を避ける。キーが境目で割れると、席には Esc が届く"""
    if len(w) <= 700:
        return w
    l, n, b = list[str](), 0, 0                  # b = ここまでのバイト数
    while n < len(w):
        m = kiri(w, n)
        while m < len(w) and (b + baito(w[n:m])) % 1024 + len(MUKOU) > 1024:
            m -= 1
        l.append(w[n:m])
        b, n = b + baito(w[n:m]) + len(MUKOU), m
    return MUKOU.join(l)


def baito(w: str) -> int:
    return len(w.encode("utf-8", "replace"))


def sakaime(d: str) -> str:
    """貼り付けの印を含む字の列 d の、印が 1,024 バイトの境目で割れないようにする。境目にかかる印の前に、空白を足す"""
    r, b = "", 0
    for x in re.split(r"((?:\x1b\[20[01]~|\x1b\r)+)", d):
        k = 1024 - b % 1024 if x[:1] == "\x1b" and b % 1024 + baito(x) > 1024 else 0
        r, b = r + " " * k + x, b + k + baito(x)
    return r


def takasa(w: str, cols: int) -> int:
    """文を欄に入れたときの、画面の行数。欄の左右の余白は 4 桁とみる"""
    return sum(max(1, -(-(h[-1][0] + h[-1][1] * len(h[-1][2]) if (h := haba(x)) else 0) // max(1, cols - 4))) for x in w.split("\n"))


def mieru_gyou(rows: int) -> int:
    """Claude Code の入力欄に、いちばん多くて見える行数 (ペインが 14 行なら 3・24 行なら 7・63 行なら 26)。文がこれより高いと、頭の行が隠れる"""
    return max(3, rows // 2 - 5)


def narabi(x: dict[str, Any], l: list[str]) -> bool:
    """席に出ている選択肢 l が、画面で見た質問 x と同じ並びか (名前の頭を照らす)"""
    return len(l) > len(x["options"]) - 1 and all(tsumeru(w).startswith(tsumeru(y["label"])[:6]) for w, y in zip(l, x["options"]))


def kakomi(g: list[Gyou], shirushi: str) -> tuple[int, int] | None:
    """横線 2 本で挟まれた入力欄の、上と下の行。長い文で上が隠れた欄は、上の線に「↑ 2 more」と出て、頭の印が見えない。
    2 本の線は、同じ桁から始まる。文の中に打った「────」だけの行は、欄の中なので字下げが付く"""
    n = [i for i, x in enumerate(g) if SEN.match(x.w)]
    n = [i for i in n if len(g[i].w) - len(g[i].w.lstrip()) == len(g[n[-1]].w) - len(g[n[-1]].w.lstrip())]
    if len(n) < 2 or n[-1] - n[-2] < 2:
        return None
    return (n[-2], n[-1]) if "↑" in g[n[-2]].w or g[n[-2] + 1].w.lstrip().startswith(shirushi) else None


def nakami(g: list[Gyou], n: tuple[int, int], shirushi: str) -> str:
    """入力欄の中の字。頭の印は除く"""
    w = "\n".join(x.koi for x in g[n[0] + 1:n[1]]).strip()
    return w.removeprefix(shirushi).strip() if "↑" not in g[n[0]].w else w
