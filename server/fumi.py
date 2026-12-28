"""Word・PowerPoint の文書を、段落ごとに読む。直した字を、書式を残したまま中のファイルに戻す。

Fumi(場所, 中身)        開いた文書。段落の番号は「中のファイル:何番目」
docx_html・pptx_html    段落ごとに番号の付いた、字だけの版
awaseru(PDF, 文書)      段落が、紙面のどこにあるか
fumi_naosu(文書, 直し)  直した中のファイル {名前: 中身} と、直せなかった所
"""
from __future__ import annotations

import html
import io
import re
import unicodedata
import zipfile
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import accumulate
from pathlib import Path, PurePosixPath
from typing import Any

import naosu_ji as NJ
from naosu_ji import HOKA, KATAI, MC, A, Dame, Ji, M, P, R, W, bun, kaeru, kaku_xml, yomu_xml

WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
Basho = list[tuple[int, int]]                    # 紙面の字の、初めと終わり。はさまる物があると、いくつかに分かれる


# ---------- 段落の字 ----------
def w_ji(p: Any, f: list[int] | None = None, tome: bool = False) -> list[Ji]:
    """Word の段落の字。ふりがなの付いた字・数式・図・自動で入る字は、直せない印を付ける。
    f = 開いているフィールド (目次など、自動で入る所) の並び。1=命令の中、2=結果の中。目次のように段落をまたぐので、前の段落から引き継ぐ"""
    o: list[Ji] = []
    f = [] if f is None else f

    def aruku(e: Any, tome: bool) -> None:
        for c in e:
            t = c.tag
            if not isinstance(t, str) or t in (W + "pPr", W + "rPr", W + "del", W + "moveFrom", W + "instrText", W + "rt", W + "rubyPr"):
                continue
            k = tome or bool(f)
            if t == W + "fldChar":
                s = c.get(W + "fldCharType")
                if s == "begin":
                    f.append(1)
                elif f and s == "separate":
                    f[-1] = 2
                elif f and s == "end":
                    f.pop()
            elif 1 in f:                         # 命令の中の字は、紙面に出ない
                aruku(c, True)
            elif t == W + "t":
                o.extend([x, None if k else c, n] for n, x in enumerate(c.text or ""))
            elif t in (W + "tab", W + "br", W + "cr"):
                o.append(["\t" if t == W + "tab" else "\n", None if k or c.get(W + "type") in ("page", "column") else c, -1])
            elif t in (W + "noBreakHyphen", W + "sym", W + "footnoteReference", W + "endnoteReference", M + "oMath", M + "oMathPara", W + "object"):
                o.append([KATAI, None, -1])
            elif t in (W + "drawing", W + "pict", MC + "AlternateContent"):
                if next(c.iter(WP + "inline"), None) is not None:
                    o.append([KATAI, None, -1])
            else:
                aruku(c, tome or t in (W + "ruby", W + "fldSimple") or t == W + "sdt" and c.find(f"{W}sdtPr/{W}dataBinding") is not None)
    aruku(p, tome)
    return o


def a_ji(p: Any) -> list[Ji]:
    """PowerPoint の段落の字"""
    o: list[Ji] = []
    for c in p:
        t = c.tag
        if t == A + "r":
            x = c.find(A + "t")
            o.extend([y, x, n] for n, y in enumerate((x.text or "") if x is not None else ""))
        elif t == A + "br":
            o.append(["\n", c, -1])
        elif t == A + "fld":
            o.extend([y, None, -1] for y in c.findtext(A + "t") or "")
        elif t not in (A + "pPr", A + "endParaRPr") and isinstance(t, str):
            o.append([KATAI, None, -1])
    return o


# ---------- 段落の一覧 ----------
def buhin(z: zipfile.ZipFile, s: str) -> list[str]:
    """中のファイルを、出てくる順に"""
    n = set(z.namelist())
    if s == ".docx":
        return ["word/document.xml", *sorted(x for x in n if re.fullmatch(r"word/(?:footnotes|endnotes|header\d*|footer\d*)\.xml", x))]
    r = {x.get("Id"): x.get("Target") for x in yomu_xml(z.read("ppt/_rels/presentation.xml.rels"))}
    l = [r[x.get(R + "id")] for x in yomu_xml(z.read("ppt/presentation.xml")).iter(P + "sldId")]
    return [str(PurePosixPath("ppt") / x) if not x.startswith("/") else x[1:] for x in l]


def danraku(root: Any, tag: str) -> list[Any]:
    """段落。同じ中身を 2 通りで持つ所 (新しい書き方と古い書き方) は、新しい方だけ"""
    return [p for p in root.iter(tag + "p") if not any(x.tag == MC + "Fallback" for x in p.iterancestors())]


def futago(p: Any, tag: str) -> list[Any]:
    """古い書き方の側にある、同じ字の段落"""
    a = next((x for x in p.iterancestors() if x.tag == MC + "AlternateContent"), None)
    c, f = (a.find(MC + "Choice"), a.find(MC + "Fallback")) if a is not None else (None, None)
    if c is None or f is None:
        return []
    l, m = [x for x in c.iter(tag + "p")], [x for x in f.iter(tag + "p")]
    return [m[l.index(p)]] if len(l) == len(m) and p in l else []


class Fumi:
    """開いた文書 1 本。d = {番号: (段落の部品, 字の並び, 何番目の中のファイル (PowerPoint なら何枚目))}"""

    def __init__(self, p: Path, b: bytes | None = None) -> None:
        self.p, self.s = p, p.suffix.lower()
        self.b = NJ.yomu(p)[0] if b is None else b
        self.tag = W if self.s == ".docx" else A
        self.root: dict[str, Any] = {}
        self.d: dict[str, tuple[Any, list[Ji], int]] = {}
        self.hajime: dict[str, tuple[list[int], bool]] = {}      # 段落の頭での、フィールドの並びと、全部が直せない段落か
        self.fld: dict[Any, list[int] | None] = {}      # 字の流れ (本文・囲みの 1 つずつ) → いま開いているフィールド。None = 始まりと終わりの数が合わないので、段落ごとに数える
        with zipfile.ZipFile(io.BytesIO(self.b)) as z:
            for n, b1 in enumerate(buhin(z, self.s)):
                r = self.root[b1] = yomu_xml(z.read(b1))
                shibari = next(r.iter(W + "dataBinding"), None) is not None
                for i, x in enumerate(danraku(r, self.tag)):
                    k = f"{n}:{i}"
                    if self.tag == W:
                        o = self.nagare(x) if self.nagare(x) is not None else r
                        if o not in self.fld:
                            self.fld[o] = [] if self.sorou(o) else None
                        self.hajime[k] = (list(self.fld[o] or []), shibari and any(y.tag == W + "sdt" and y.find(f"{W}sdtPr/{W}dataBinding") is not None for y in x.iterancestors()))
                        self.d[k] = (x, w_ji(x, self.fld[o], self.hajime[k][1]), n)
                    else:
                        self.d[k] = (x, a_ji(x), n)
        self.ban = {id(x[0]): k for k, x in self.d.items()}

    def yomi(self, k: str) -> list[Ji]:
        """段落を読み直した、字の並び"""
        x = self.d[k][0]
        return w_ji(x, list(self.hajime[k][0]), self.hajime[k][1]) if self.tag == W else a_ji(x)

    @staticmethod
    def nagare(x: Any) -> Any:
        """段落が入っている囲み。本文なら None"""
        return next((y for y in x.iterancestors() if y.tag == W + "txbxContent"), None)

    def sorou(self, o: Any) -> bool:
        """この流れの中で、フィールドの始まりと終わりの数が合うか"""
        u = o if o.tag == W + "txbxContent" else None
        c = Counter(y.get(W + "fldCharType") for y in o.iter(W + "fldChar") if self.nagare(y) is u and not any(z.tag == MC + "Fallback" for z in y.iterancestors() if z is not o))
        return c["begin"] == c["end"]

    def dan(self) -> list[list[Any]]:
        return [[k, t] for k, (_, l, _) in self.d.items() if (t := bun(l)).strip()]


# ---------- 字だけの版 ----------
def docx_html(f: Fumi) -> str:
    o: list[str] = []

    def dan(p: Any, na: str = "") -> str:
        k = f.ban.get(id(p), "")
        t = html.escape(bun(f.d[k][1])).replace("\n", "<br>") if k else ""
        s = p.find(f"{W}pPr/{W}pStyle")
        s = s.get(W + "val") if s is not None else ""
        m = re.search(r"(?:Heading|見出し) ?(\d)|^(\d)$", s)
        h = na or (f"h{min(3, int(m[1] or m[2]))}" if m and t else "h1" if s == "Title" and t else "p")
        naka = "".join(dan(x) for b in p.iter(W + "txbxContent") if not any(y.tag == MC + "Fallback" for y in b.iterancestors()) and next(y for y in b.iterancestors() if y.tag == W + "p") is p for x in b.iter(W + "p"))
        return f'<{h}{f" data-d={chr(34)}{k}{chr(34)}" if t else ""}>{t}</{h}>{naka}'

    def hyou(t: Any) -> str:
        r = ""
        for tr in t.iterchildren(W + "tr"):
            r += "<tr>"
            for tc in tr.iter(W + "tc"):
                if next(x for x in tc.iterancestors() if x.tag == W + "tr") is not tr:
                    continue
                m, g = tc.find(f"{W}tcPr/{W}vMerge"), tc.find(f"{W}tcPr/{W}gridSpan")
                if m is not None and m.get(W + "val") != "restart":
                    r += "<td></td>"
                    continue
                r += f'<td{f" colspan={chr(34)}{int(g.get(W + chr(118) + chr(97) + chr(108)))}{chr(34)}" if g is not None else ""}>' + "".join(dan(x, "div") if x.tag == W + "p" else hyou(x) if x.tag == W + "tbl" else "" for x in tc) + "</td>"
            r += "</tr>"
        return f"<table>{r}</table>"

    def aruku(e: Any) -> None:
        for x in e:
            if x.tag == W + "p":
                o.append(dan(x))
            elif x.tag == W + "tbl":
                o.append(hyou(x))
            elif x.tag in (W + "sdt", W + "sdtContent", W + "ins"):
                aruku(x)
    aruku(f.root["word/document.xml"].find(W + "body"))
    return re.sub(r"(?:<p></p>){2,}", "<p></p>", "".join(o))


def pptx_html(f: Fumi) -> str:
    o: dict[int, str] = {n: "" for n in range(len(f.root))}
    for k, (_, l, n) in f.d.items():
        if (t := bun(l)).strip():
            o[n] += f'<p data-d="{k}">{html.escape(t).replace(chr(10), "<br>")}</p>'
    return "".join(f"<h2>{n + 1} 枚目</h2>{t}" for n, t in o.items())


# ---------- 紙面の中の場所 ----------
def nar(s: str) -> str:
    return re.sub(r"\s", "", unicodedata.normalize("NFKC", s)).replace(KATAI, "")


class Kami:
    """紙面の字の並び。z = 字、q = その字の (ページ, 行, 大きさ, 囲み)、kiri = ページの始まり"""

    def __init__(self, pdf: Path, rubi: set[float] | None = None) -> None:
        """rubi = ふりがなの字の大きさ。その大きさの字を除くと、ふりがなの間の字がつながる"""
        import fitz
        s: list[str] = []
        self.q: list[tuple[int, int, float, tuple[float, ...]]] = []
        self.haba: list[tuple[float, float]] = []
        self.kiri: list[int] = []
        with fitz.open(pdf) as d:
            for n, p in enumerate(d):
                self.haba.append((p.rect.width, p.rect.height))
                self.kiri.append(len(s))
                g = 0
                for b in p.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                    for l in b.get("lines", ()):
                        g += 1
                        for x in l["spans"]:
                            for c in () if rubi and any(abs(x["size"] - y) < .3 for y in rubi) else x["chars"]:
                                for y in nar(c["c"]):
                                    s.append(y)
                                    self.q.append((n, g, x["size"], c["bbox"]))
        self.z = "".join(s)
        self.kiri.append(len(self.z))
        self.uma = bytearray(len(self.z))        # もう場所を決めた字

    def tsuzuku(self, i: int) -> bool:
        """i 字目が、前の字と同じ行に、すき間なく続いているか"""
        if not 0 < i < len(self.q):
            return False
        (n, g, z, a), (m, h, _, b) = self.q[i - 1:i + 1]
        yoko, tate = abs(b[0] - a[2]) < z * .5 and abs(b[3] - a[3]) < z, abs(b[1] - a[3]) < z * .5 and abs(b[0] - a[0]) < z * .5
        return n == m and g == h and (yoko or tate)

    def aru(self, t: str, a: int, b: int, owaru: bool = False) -> list[int]:
        """a〜b の間で、まだ使っていない所に t が出てくる場所。owaru = すぐ後ろに字が続く所は、長い文の途中なので数えない"""
        o, i = [], self.z.find(t, a, b)
        while i >= 0:
            if 1 in self.uma[i:i + len(t)] or owaru and self.tsuzuku(i + len(t)):
                i = self.z.find(t, i + 1, b)
            else:
                o.append(i)
                i = self.z.find(t, i + len(t), b)
        return o

    def waku(self, l: Basho) -> tuple[float, list[list[float]]]:
        """l = [(初め, 終わり)…] の字の囲み。段やページをまたぐときは分ける"""
        r: list[list[float]] = []
        for n, g, _, (x0, y0, x1, y1) in (q for a, b in l for q in self.q[a:b]):
            w = r[-1] if r else None
            if not w or w[0] != n or (w[5] != g and (x0 > w[3] + 40 or x1 < w[1] - 40 or y1 < w[2] - 40)):
                r.append([n, x0, y0, x1, y1, g])
            else:
                w[1:] = [min(w[1], x0), min(w[2], y0), max(w[3], x1), max(w[4], y1), g]
        return self.q[l[0][0]][2], [[int(w[0]), *(round(v / self.haba[int(w[0])][i % 2], 4) for i, v in enumerate(w[1:5]))] for w in r]


def nobiru(l: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """(文書での順, 紙面での場所) のうち、どちらの順も前後しない、いちばん長い並び"""
    if not l:
        return []
    saki: list[int] = []                         # 長さごとの、いちばん小さい終わり
    ban: list[int] = []
    mae = [-1] * len(l)
    for i, (_, x) in enumerate(l):
        k = bisect_left(saki, x)
        mae[i] = ban[k - 1] if k else -1
        saki[k:k + 1], ban[k:k + 1] = [x], [i]
    o, i = [], ban[-1]
    while i >= 0:
        o.append(l[i])
        i = mae[i]
    return o[::-1]


def matagu(l: list[str]) -> set[str]:
    """隣り合う段落をつないだ字の中にも、境目をまたいで出てくる字。「備考」と「担当」の並びは、「備考 担当」という 1 つの段落と、紙面では見分けられない"""
    z, sakai = "".join(l), set(accumulate(map(len, l), initial=0))
    o = set()
    for t in set(l):
        i = z.find(t)
        while i >= 0:
            if any(j in sakai for j in range(i + 1, i + len(t))):
                o.add(t)
                break
            i = z.find(t, i + 1)
    return o


def okibasho(k: Kami, l: list[tuple[int, str, bool, int]], a: int, b: int, jun: bool = False) -> dict[int, Basho]:
    """段落 l = [(番号, 字, 字で終わるか, 流れ)…] (文書の順) が、紙面の a〜b のどこにあるか。1 つに決まらない段落は入れない。
    流れ 0=本文、1=紙面に浮かぶ囲みや表 (本文と前後して描かれる)、2=脚注・ヘッダー・フッター。

    同じ字の段落は、押した所と直る所が入れ替わっても気付けない。そこで、文書にも紙面にも 1 回だけ出る段落を目印にし、
    目印の間ごとに、同じ字の出てくる数が文書と紙面で合い、前後の段落も紙面で隣にあるときだけ、順番どおりに決める。
    jun = 紙面に描く順が、いつも文書の順 (PowerPoint)。Word は、段組みや縦書きのページで、表があとに描かれる"""
    o: dict[int, Basho] = {}
    ryu: dict[str, list[int]] = {}               # 同じ字の段落の、流れ
    for _, t, _, r in l:
        ryu.setdefault(t, []).append(r)
    ayashii = matagu([x[1] for x in l if not x[3]])

    def oku(i: int, x: int, n: int) -> None:
        o[i] = [(x, x + n)]
        k.uma[x:x + n] = b"\1" * n
    me = []
    for i, t, e, r in sorted(l, key=lambda x: -len(x[1])):      # 長い段落から。短い字は、長い段落の中にも出てくる
        if len(t) > 3 and len(ryu[t]) == 1 and r < 2 and t not in ayashii and len(x := k.aru(t, a, b, e)) == 1:
            oku(i, x[0], len(t))
            if not r:
                me.append((i, x[0]))
    me = nobiru(sorted(me))
    for t, w in ryu.items():                     # 浮かぶ物どうし。ページの順は文書の順と同じなので、1 ページに 1 つずつなら決まる
        if len(w) > 1 and set(w) == {1} and len(t) > 1:
            m = [(i, e) for i, u, e, _ in l if u == t]
            x = k.aru(t, a, b, all(e for _, e in m))
            if len(x) == len(m) and len({k.q[y][0] for y in x}) == len(x):
                for (i, _), y in zip(m, x):
                    oku(i, y, len(t))
    ji = {i: (t, e) for i, t, e, r in l if not r}
    ban, zen = list(ji), "\0".join(x[1] for x in l)

    def tonari(i: int, x: int) -> bool:
        """紙面の x にある段落 i の、すぐ前か後ろに、文書でも隣の段落があるか。間には、自動の番号が入ることがある"""
        n, t = bisect_left(ban, i), ji[i][0]
        mae, ato = ji[ban[n - 1]][0][-9:] if n else "", ji[ban[n + 1]][0][:9] if n + 1 < len(ban) else ""
        return bool(mae and k.z.find(mae, max(0, x - len(mae) - 6), x) >= 0 or ato and k.z.find(ato, x + len(t), x + len(t) + len(ato) + 6) >= 0)

    def kire(l1: list[tuple[int, str]], s: int, z: int) -> None:
        """ふりがなや数式、ページの替わり目がはさまる段落。短く切って、文書にも紙面にも 1 回だけ出る切れ端で決める"""
        for i, t in l1:
            if i in o or len(t) < 12 or len(ryu[t]) > 1:
                continue
            c = [(n, y[0], w) for n in range(0, len(t), 9) if len(w := t[n:n + 9]) > 4 and zen.count(w) == 1 and len(y := k.aru(w, s, z)) == 1]
            j = nobiru([(n, y) for n, y, _ in c])
            c = [y for y in c if (y[0], y[1]) in j]
            if c and sum(len(w) for *_, w in c) * 2 >= len(t) and c[-1][1] + len(c[-1][2]) - c[0][1] <= 3 * len(t) + 60:
                o[i] = [(y, y + len(w)) for _, y, w in c]      # 間には、ヘッダーや次のページの見出しがはさまる
                for _, y, w in c:
                    k.uma[y:y + len(w)] = b"\1" * len(w)
    for (i1, x1), (i2, x2) in zip([(-1, a), *me], [*me, (ban[-1] + 1 if ban else 0, b)]):
        s = x1 + len(ji[i1][0]) if i1 in ji else x1
        naka = [(i, *ji[i]) for i in ban[bisect_right(ban, i1):bisect_left(ban, i2)] if i not in o]
        kai = Counter(t for _, t, _ in naka)
        for t in sorted(kai, key=lambda t: -len(t)):
            w = [y for y in naka if y[1] == t]
            if set(ryu[t]) == {0} and t not in ayashii and len(x := k.aru(t, s, x2, all(y[2] for y in w))) == kai[t] and (jun or all(tonari(y[0], z) for y, z in zip(w, x))):
                for (i, *_), y in zip(w, x):
                    oku(i, y, len(t))
        kire([y[:2] for y in naka], s, x2)
    kire([x[:2] for x in l if x[3] == 1], a, b)
    return o


def uku(p: Any) -> bool:
    """段落が、紙面に浮かぶ囲みや、位置を決めた表・枠の中にあるか"""
    return p.find(f"{W}pPr/{W}framePr") is not None or any(y.tag == W + "txbxContent" or y.tag == W + "tbl" and y.find(f"{W}tblPr/{W}tblpPr") is not None for y in p.iterancestors())


def awaseru(pdf: Path, f: Fumi) -> list[list[Any]]:
    """[番号, 字, 字の大きさ, [[ページ, 左, 上, 右, 下]…]]。紙面の場所が 1 つに決まる段落だけ"""
    r = {int(y.get(W + "val")) / 2 for x in f.root.values() for y in x.iter(W + "hps")} if f.tag == W else set()
    o = awaseru1(Kami(pdf, r), f) if r else {}
    return [x for _, x in sorted({**awaseru1(Kami(pdf), f), **o}.items())]


def awaseru1(k: Kami, f: Fumi) -> dict[int, list[Any]]:
    ban = list(f.d)
    kakure = {e for r in f.root.values() for v in r.iter(W + "vanish") if v.get(W + "val") not in ("0", "false") for e in v.iterancestors(W + "r")}      # 見えない字の部品
    l = [(i, t, not w.rstrip().endswith(KATAI), 2 if f.d[b][2] and f.tag == W else int(f.tag == W and uku(f.d[b][0])), f.d[b][2]) for i, b in enumerate(ban)
         if (t := nar(w := bun([x for x in f.d[b][1] if not kakure or x[1] is None or x[1].getparent() not in kakure])))]
    if f.s == ".pptx" and len(k.haba) == len(f.root):      # 1 枚ごとに
        o: dict[int, Basho] = {}
        for n in range(len(f.root)):
            o.update(okibasho(k, [x[:4] for x in l if x[4] == n], k.kiri[n], k.kiri[n + 1], True))
    else:
        o = okibasho(k, [x[:4] for x in l], 0, len(k.z))
        kazu = Counter(x[1] for x in l)
        for i, t, _, r, _ in l:                  # 脚注・ヘッダー・フッター。何ページにも出る物は、初めの 1 つ
            if r == 2 and len(t) > 3 and kazu[t] == 1 and (x := k.aru(t, 0, len(k.z))):
                o[i] = [(x[0], x[0] + len(t))]
    return {i: [ban[i], bun(f.d[ban[i]][1]), *k.waku(x)] for i, x in o.items()}


# ---------- 直す ----------
def yomi1(p: Any, tag: str) -> list[Ji]:
    return w_ji(p) if tag == W else a_ji(p)


def fumi_naosu(f: Fumi, l: list[tuple[str, str, str]]) -> tuple[dict[str, bytes], list[tuple[int, str]]]:
    """l = [(段落の番号, 元の字, 新しい字)…]。直した中のファイルと、直せなかった所 [(何番目, 理由)…] を返す"""
    kawatta, dame = set(), []
    for i, (k, moto, ato) in enumerate(l):
        try:
            if k not in f.d or bun(f.d[k][1]) != moto:
                raise Dame(HOKA)
            x, ji, n = f.d[k]
            if ato.count(KATAI) != moto.count(KATAI):
                raise Dame(f"「{KATAI}」は数式か図の場所。消さずに、前後の字だけを直してほしい")
            futa = [y for y in futago(x, f.tag) if bun(yomi1(y, f.tag)) == moto]
            for y in futa:                       # 古い書き方の側だけが断ると、片方だけ直った物が残る。先に写しで見る
                kaeru(yomi1(NJ.utsushi(y), f.tag), ato)
            kaeru(ji, ato)                       # 直せない所に当たると、何も変えずに断る
            for y in futa:
                kaeru(yomi1(y, f.tag), ato)
            f.d[k] = (x, f.yomi(k), n)
            kawatta.add(list(f.root)[n])
        except Dame as e:
            dame.append((i, str(e)))
    return {b: kaku_xml(f.root[b]) for b in kawatta}, dame
