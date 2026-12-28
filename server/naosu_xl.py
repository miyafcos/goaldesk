"""Excel のセルを直す。書式・図・グラフ・条件付き書式は触らず、セルの値だけを入れ替える。

naosu(中身, [(「シート名!B3」, 元の字, 新しい字)…], 名前)   入れ替える中のファイル {名前: 中身}・直せなかった所・知らせること (どのセルか・文)
nokotte(本, 「シート名!B3」, 元の字, 新しい字)           直した字が、いまの本に残っているか
shiki(中身)                                              計算式の欄 {シート名: Shiki}
miru(値, 表示形式)・nyuuryoku(値, 表示形式)              画面に出す字・入力欄に出す字
"""
from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from lxml import etree as ET
from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format, is_timedelta_format
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel

import office as OC
from naosu_ji import HOKA, R, S, Dame, Ji, bun, kaeru, kaku_xml, utsushi, yomu_xml

# 日本語版の Excel が番号だけで持つ、日付と時刻の表示形式。openpyxl は知らないので足す (足さないと、日付が 46160 のような数で出る)
_GEN, _GGG, _NEN, _TSUKI, _HI = '[$-411]ge.m.d', '[$-411]ggge"年"m"月"d"日"', 'yyyy"年"m"月"', 'm"月"d"日"', 'yyyy"年"m"月"d"日"'
BUILTIN_FORMATS.update({27: _GEN, 28: _GGG, 29: _GGG, 30: "m/d/yy", 31: _HI, 32: 'h"時"mm"分"', 33: 'h"時"mm"分"ss"秒"', 34: _NEN, 35: _TSUKI, 36: _GEN, 50: _GEN, 51: _GGG, 52: _NEN, 53: _TSUKI, 54: _GGG, 55: _NEN, 56: _TSUKI, 57: _GEN, 58: _GGG})
F = re.compile(rb"<(?:\w+:)?f[ >/]")              # 計算式のあるシートか

AYAMARI = {-2146826281: "#DIV/0!", -2146826246: "#N/A", -2146826259: "#NAME?", -2146826288: "#NULL!", -2146826252: "#NUM!", -2146826265: "#REF!", -2146826273: "#VALUE!"}


def wakeru(ad: str) -> tuple[int, int]:
    """番地 → (行, 列)"""
    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", ad)
    if not m:
        raise Dame("セルの番地が違う")
    n = 0
    for c in m[1]:
        n = n * 26 + ord(c) - 64
    return int(m[2]), n


def miru(v: Any, f: str) -> str:
    """セルの値を、Excel の見え方に近い字にする"""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        if "%" in f:
            return f"{v * 100:.{len(f.split('.')[1].split('%')[0]) if '.' in f else 0}f}%"
        n = len(re.search(r"\.(0+)", f)[1]) if re.search(r"\.(0+)", f) else None
        s = f"{v:,.{n}f}" if "," in f and n is not None else f"{v:,.0f}" if "," in f else f"{v:.{n}f}" if n is not None else str(int(v)) if isinstance(v, float) and v.is_integer() else f"{v:g}" if isinstance(v, float) else str(v)
        return ("¥" if re.search(r"[¥￥\\]", f) and v >= 0 else "") + s
    if hasattr(v, "strftime"):
        jikoku = getattr(v, "hour", 0) or getattr(v, "minute", 0)
        return f"{v.year}/{v.month}/{v.day}" + (f" {v.hour}:{v.minute:02d}" if jikoku else "") if hasattr(v, "year") else f"{v.hour}:{v.minute:02d}"
    return str(v)


def nyuuryoku(v: Any, f: str) -> str:
    """直すときに入力欄に出す字。数は、見た目で丸めずに全部出す"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v * 100:.15g}%" if "%" in f else f"{v:.15g}"
    return miru(v, f)


def hani(ref: str) -> tuple[int, int, int, int]:
    """「B2:D5」→ (上の行, 左の列, 下の行, 右の列)"""
    a, _, b = ref.partition(":")
    (y1, x1), (y2, x2) = wakeru(a), wakeru(b or a)
    return y1, x1, y2, x2


@dataclass
class Shiki:
    """計算式の欄。hiroi = 1 つの式の結果が広がる範囲 (その先のセルは、式を持たないが、値は式が決める)"""
    seru: set[str] = field(default_factory=set)
    hiroi: list[tuple[int, int, int, int]] = field(default_factory=list)

    def aru(self, ad: str) -> bool:
        if ad in self.seru:
            return True
        y, x = wakeru(ad) if self.hiroi else (0, 0)
        return any(a <= y <= c and b <= x <= d for a, b, c, d in self.hiroi)

    def soto(self) -> tuple[int, int, int, int]:
        """計算式の欄が全部入る範囲"""
        l = [*self.hiroi, *((y, x, y, x) for y, x in map(wakeru, self.seru))]
        return min(z[0] for z in l), min(z[1] for z in l), max(z[2] for z in l), max(z[3] for z in l)


class Hon:
    def __init__(self, b: bytes) -> None:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            self.b = {n: z.read(n) for n in z.namelist() if n.endswith((".xml", ".rels"))}
        w = self.wb = yomu_xml(self.b["xl/workbook.xml"])
        r = self.rel("xl/workbook.xml")
        self.sheet = {x.get("name"): r[x.get(R + "id")][0] for x in w.iter(S + "sheet")}
        self.ss = next((v[0] for v in r.values() if v[1].endswith("/sharedStrings")), "")
        st = next((v[0] for v in r.values() if v[1].endswith("/styles")), "")
        self.st = yomu_xml(self.b[st]) if st in self.b else None
        self.root: dict[str, Any] = {}

    def rel(self, n: str) -> dict[str, tuple[str, str]]:
        """中のファイルどうしのつながり {番号: (場所, 種類)}"""
        p = PurePosixPath(n)
        b = self.b.get(f"{p.parent}/_rels/{p.name}.rels")
        o = {}
        for x in yomu_xml(b) if b else ():
            t = x.get("Target") or ""
            q = [] if t.startswith("/") else list(p.parent.parts)
            for y in t.strip("/").split("/"):
                q = q[:-1] if y == ".." else [*q, y]
            o[x.get("Id")] = ("/".join(q), x.get("Type") or "")
        return o

    def aku(self, n: str) -> Any:
        if n not in self.root:
            self.root[n] = yomu_xml(self.b[n])
        return self.root[n]

    def shiki(self, s: str) -> Shiki:
        """シート s の計算式の欄"""
        n, o = self.sheet[s], Shiki()
        for c in self.aku(n).iter(S + "c") if n in self.b and F.search(self.b[n]) else ():
            f = c.find(S + "f")
            if f is not None:
                o.seru.add(c.get("r"))
                if f.get("t") in ("array", "dataTable") and ":" in (f.get("ref") or ""):
                    o.hiroi.append(hani(f.get("ref")))
        return o

    def katachi(self, s: str | None) -> str:
        """セルの表示形式"""
        r = self.st
        l = r.find(S + "cellXfs") if r is not None else None
        if l is None or not s or int(s) >= len(l):
            return "General"
        i = int(l[int(s)].get("numFmtId") or 0)
        return next((x.get("formatCode") for x in r.iter(S + "numFmt") if int(x.get("numFmtId")) == i), BUILTIN_FORMATS.get(i, "General"))

    def ima(self, c: Any) -> Any:
        """セルにいま入っている値"""
        v, i, k = c.find(S + "v"), c.find(S + "is"), c.get("t")
        if k == "inlineStr":
            return bun(s_ji(i)) if i is not None else None
        if v is None or not v.text:
            return None
        if k == "s":
            return bun(s_ji(self.aku(self.ss)[int(v.text)]))
        if k == "b":
            return v.text in ("1", "true")
        if k in ("str", "e", "d"):
            return v.text
        n, f = float(v.text), self.katachi(c.get("s"))
        if is_date_format(f):
            w = self.wb.find(S + "workbookPr")
            try:
                return from_excel(n, CALENDAR_MAC_1904 if w is not None and w.get("date1904") in ("1", "true") else CALENDAR_WINDOWS_1900, is_timedelta_format(f))
            except (ValueError, OverflowError):
                return n
        return n

    def seru(self, n: str, ad: str) -> Any:
        """セルの部品。無ければ、順番どおりの所に作る"""
        y, x = wakeru(ad)
        d = self.aku(n).find(S + "sheetData")
        if any(r.get("r") is None for r in d):
            raise Dame("この表は、ここでは直せない。Excel で開いて直す")
        g = next((r for r in d if int(r.get("r")) == y), None)
        if g is None:
            g = ET.Element(S + "row", r=str(y))
            i = next((i for i, r in enumerate(d) if int(r.get("r")) > y), len(d))
            d.insert(i, g)
        c = next((c for c in g if c.get("r") == ad), None)
        if c is None:
            c = ET.Element(S + "c", r=ad)
            if s := g.get("s") if g.get("customFormat") in ("1", "true") else next((k.get("style") for k in self.aku(n).iter(S + "col") if int(k.get("min")) <= x <= int(k.get("max"))), None):
                c.set("s", s)
            g.insert(next((i for i, k in enumerate(g) if wakeru(k.get("r"))[1] > x), len(g)), c)
        return c

    def midashi(self, n: str, ad: str) -> bool:
        """テーブルの見出しか集計の行か。ここの字は別の所にも書いてあり、片方だけ直すと Excel が壊れたと言う"""
        y, x = wakeru(ad)
        for t, k in self.rel(n).values():
            if k.endswith("/table") and t in self.b:
                r = yomu_xml(self.b[t])
                a, b = (wakeru(v) for v in r.get("ref").split(":"))
                if a[1] <= x <= b[1] and (r.get("headerRowCount", "1") != "0" and y == a[0] or r.get("totalsRowCount", "0") != "0" and y == b[0]):
                    return True
        return False


def s_ji(si: Any) -> list[Ji]:
    return [[x, t, n] for t in si.iter(S + "t") if t.getparent().tag != S + "rPh" for n, x in enumerate(t.text or "")]


def suuji(t: str, f: str) -> float | None:
    """字を、その欄の数か日付として読む。読めなければ None"""
    t = t.strip().translate(str.maketrans("０１２３４５６７８９．，－／％", "0123456789.,-/%"))
    if is_date_format(f) or re.fullmatch(r"\d{4}[/-]\d{1,2}[/-]\d{1,2}", t) and f != "General":
        m = re.fullmatch(r"(?:(\d{4})[/年-])?(\d{1,2})[/月-](\d{1,2})日?(?: (\d{1,2}):(\d{2}))?", t)
        h = re.fullmatch(r"(\d{1,3}):(\d{2})(?::(\d{2}))?", t)
        if h:
            return (int(h[1]) * 3600 + int(h[2]) * 60 + int(h[3] or 0)) / 86400
        if not m:
            return None
        try:
            d = dt.datetime(int(m[1] or dt.date.today().year), int(m[2]), int(m[3]), int(m[4] or 0), int(m[5] or 0))
        except ValueError:
            return None
        return (d - dt.datetime(1899, 12, 30)).total_seconds() / 86400
    m = re.fullmatch(r"([+-]?)[¥￥\\$]?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(%?)", t.removesuffix("円") if "円" in f else t)
    if not m or (len(m[2]) > 1 and m[2][0] == "0" and m[2][1] != ".") or len(re.sub(r"\D", "", m[2])) > 15:
        return None                              # 001 や長い番号は、数にすると変わってしまう
    v = float(m[1] + m[2].replace(",", ""))
    return v / 100 if m[3] or "%" in f else v


def onaji(h: Hon, c: Any, moto: str) -> bool:
    """画面の入力欄に出ていた字が、いまの値と同じか。打ったばかりの「1,234」「12/27」「true」のような書き方は、値にして比べる"""
    v, f, e = h.ima(c), h.katachi(c.get("s")), c.find(S + "v")
    a, b = (re.sub(r"\s", "", x) for x in (nyuuryoku(v, f), moto))
    if a == b or isinstance(v, bool) and a == b.upper():
        return True
    n = suuji(moto, f) if c.get("t") in (None, "n") and e is not None and e.text else None
    return n is not None and f"{n:.12g}" == f"{float(e.text):.12g}"


def atai(h: Hon, c: Any, t: str) -> bool:
    """セルに字か数を入れる。数の欄だったのに、数として読めず字で入れたときは True"""
    if c.get("vm") or c.get("cm"):
        raise Dame("ここは画像などの特別な値の欄なので、Excel で開いて直す")
    k = c.get("t")
    v, i = c.find(S + "v"), c.find(S + "is")
    if t == "":
        for x in (v, i):
            if x is not None:
                c.remove(x)
        c.attrib.pop("t", None)
        return False
    n = None                                     # いま入っている字の部品
    if k == "s" and v is not None:
        n = utsushi(h.aku(h.ss)[int(v.text)])
    elif k == "inlineStr" and i is not None:
        n = i
    f, l = h.katachi(c.get("s")), s_ji(n) if n is not None else []
    moji = f == "@" or bool(l) and suuji(bun(l), f) is not None      # 字として数を入れてある欄は、字のまま
    ri = not moji and t.strip().upper() in ("TRUE", "FALSE")
    d = None if moji or ri else suuji(t, f)
    if t[:1] == "=" and not bun(l).startswith("="):
        raise Dame("計算式は、ここでは入れられない。Excel で開いて入れる")
    if d is not None and is_date_format(f) and ":" not in t and h.wb.find(S + "workbookPr") is not None and h.wb.find(S + "workbookPr").get("date1904") in ("1", "true"):
        raise Dame("この表の日付は、ここでは直せない。Excel で開いて直す")
    if n is not None and d is None and not ri:
        for x in [y for y in n if y.tag in (S + "rPh", S + "phoneticPr")]:       # ふりがなは、字が変わると合わなくなる
            n.remove(x)
        if l:
            kaeru(l, t)
            for x in [y for y in n if y.tag == S + "r" and not y.findtext(S + "t")]:      # 字の無くなった部品
                n.remove(x)
        else:
            for x in list(n):
                n.remove(x)
            ET.SubElement(n, S + "t").text = t
        if k == "s":
            r = h.aku(h.ss)
            r.append(n)
            r.set("uniqueCount", str(len(r)))
            v.text = str(len(r) - 1)
        return False
    kazu = k in (None, "n", "d") and v is not None      # 数か日付が入っていた
    for x in (v, i):
        if x is not None:
            c.remove(x)
    if ri:
        c.set("t", "b")
        ET.SubElement(c, S + "v").text = str(int(t.strip().upper() == "TRUE"))
    elif d is not None:
        c.attrib.pop("t", None)
        ET.SubElement(c, S + "v").text = repr(int(d)) if d.is_integer() else repr(d)
    else:
        c.set("t", "inlineStr")
        e = ET.SubElement(ET.SubElement(c, S + "is"), S + "t")
        e.text = t
        e.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return kazu and d is None and not ri


def naosu(b: bytes, l: list[tuple[str, str, str]], na: str) -> tuple[dict[str, bytes], list[tuple[int, str]], list[tuple[str, str]]]:
    """計算式のある本は、値を入れたあとに Excel に計算させ、式の結果も入れ直す。na = ファイルの名前"""
    h, dame, fuki = Hon(b), [], []
    sk: dict[str, Shiki] = {}
    for i, (a, moto, t) in enumerate(l):
        s, _, ad = a.rpartition("!")
        try:
            n = h.sheet.get(s)
            if not n or n not in h.b:
                raise Dame("このシートが見つからない")
            if len(t) > 32767:
                raise Dame("1 つのセルに入る長さを超えている")
            wakeru(ad)
            if s not in sk:
                sk[s] = h.shiki(s)
            if sk[s].aru(ad):
                raise Dame("ここは計算式の欄。元の数を直すと、計算し直す")
            if h.midashi(n, ad):
                raise Dame("ここは表の見出しか集計の行で、ほかの所からも使っている。Excel で開いて直す")
            if not onaji(h, c := h.seru(n, ad), moto):
                raise Dame(HOKA)
            if atai(h, c, t.replace("\r\n", "\n")):
                fuki.append((a, f"{ad} は、数として読めないので、字として入れた。計算には入らない"))
        except Dame as e:
            dame.append((i, str(e)))
    if len(dame) == len(l):
        return {}, dame, []
    if any(F.search(h.b[n]) for n in h.sheet.values() if n in h.b):
        o = io.BytesIO()
        kae = {n: kaku_xml(r) for n, r in h.root.items()}
        with zipfile.ZipFile(io.BytesIO(b)) as x, zipfile.ZipFile(o, "w", zipfile.ZIP_DEFLATED) as y:
            for i in x.infolist():
                y.writestr(i.filename, kae.get(i.filename) or x.read(i))
        ha = {s: x.soto() for s in h.sheet if (x := h.shiki(s)).seru}
        r = OC.keisan(o.getvalue(), na, ha)
        if zero := ireru(h, r or {}):            # 元は空なのに、Excel だと 0 になる式。スプレッドシートから書き出した本にある (「IF(条件, 値, )」など)
            m = OC.keisan(b, na, ha)
            if m is None:                        # 直す前が 0 だったかが分からない。空のままにし、次に Excel で開いたときに計算し直させる
                r = None
                keisan_shirushi(h)
            for s, c, y, x in zero if m is not None else ():
                if toru(m, s, y, x) != 0:        # 直す前から 0 なら、ここの直しとは関係ないので、空のままにする
                    kekka(c, 0.0)
        if r is None:
            fuki.append(("", "合計などの計算は、まだ古い。Excel で開くと計算し直す"))
    return {n: kaku_xml(r) for n, r in h.root.items()}, dame, fuki


def nokotte(h: Hon, a: str, moto: str, t: str) -> bool:
    """セル a に入れた字 t が残っているか。元の字に戻っていれば False。行が足されて動いた物は、同じ列に同じ値があれば、残っているとみる"""
    s, _, ad = a.rpartition("!")
    n = h.sheet.get(s)
    if not n or n not in h.b:
        return False
    c = {x.get("r"): x for x in h.aku(n).iter(S + "c") if x.get("r")}
    ima = c.get(ad)
    if t == "" if ima is None else onaji(h, ima, t):
        return True
    if moto == "" if ima is None else onaji(h, ima, moto):
        return False
    retsu = re.sub(r"\d", "", ad)
    return any(re.sub(r"\d", "", k) == retsu and onaji(h, x, t) for k, x in c.items())


def shiki(b: bytes) -> dict[str, Shiki]:
    h = Hon(b)
    return {s: h.shiki(s) for s, n in h.sheet.items() if n in h.b}


def keisan_shirushi(h: Hon) -> None:
    """次に Excel で開いたときに、全部を計算し直す印"""
    w = h.aku("xl/workbook.xml")
    c = w.find(S + "calcPr")
    if c is None:
        c = ET.Element(S + "calcPr")
        next(x for x in reversed(w) if x.tag in (S + "definedNames", S + "externalReferences", S + "functionGroups", S + "sheets")).addnext(c)
    c.set("fullCalcOnLoad", "1")


def toru(r: dict[str, Any], s: str, y: int, x: int) -> Any:
    """計算の結果 r の中の、シート s の y 行 x 列の値"""
    y0, x0, v = r.get(s) or (1, 1, ())
    return v[y - y0][x - x0] if 0 <= y - y0 < len(v) and 0 <= x - x0 < len(v[y - y0]) else None


def ireru(h: Hon, r: dict[str, Any]) -> list[tuple[str, Any, int, int]]:
    """計算式の結果 r = {シート名: (初めの行, 初めの列, 値)} を入れ直す。無いシートの分は、次に Excel で開いたときに計算し直す。空だったのに 0 になる欄は、入れずに返す"""
    mada, zero = False, []
    for s, n in h.sheet.items():
        sk = h.shiki(s)
        if not sk.seru:
            continue
        if s not in r:
            mada = True
            continue
        mada |= bool(sk.hiroi)                   # 広がる式は、結果の数が変わると広がる先も変わる。開いたときに Excel が決め直す
        for c in h.aku(n).iter(S + "c"):
            f = c.find(S + "f")
            if f is None and not (sk.hiroi and sk.aru(c.get("r"))):
                continue
            y, x = wakeru(c.get("r"))
            a, e = toru(r, s, y, x), c.find(S + "v")
            if isinstance(a, float) and a == 0 and (e is None or not e.text) and c.find(S + "is") is None:
                zero.append((s, c, y, x))
            else:
                kekka(c, a)
    if mada:
        keisan_shirushi(h)
    return zero


def kekka(c: Any, a: Any) -> None:
    """計算の結果 1 つを、セルに入れる"""
    e, k = c.find(S + "v"), c.get("t")
    if a is None:
        if e is not None and k != "str":
            c.remove(e)
        elif e is not None:                      # 結果が空の字の式
            e.text = ""
        if k != "str":
            c.attrib.pop("t", None)
        return
    for x in c.findall(S + "is"):
        c.remove(x)
    if e is None:
        e = ET.SubElement(c, S + "v")
    if isinstance(a, bool):
        c.set("t", "b")
        e.text = str(int(a))
    elif isinstance(a, int):
        c.set("t", "e")
        e.text = AYAMARI.get(a, "#VALUE!")
    elif isinstance(a, str):
        c.set("t", "str")
        e.text = a
    else:
        c.attrib.pop("t", None)
        if not e.text or k not in (None, "n") or float(e.text) != a:      # 同じ数なら、書き方 (49.0 と 49) も変えない
            e.text = repr(int(a)) if float(a).is_integer() and abs(a) < 1e15 else repr(a)


__all__ = ["Hon", "Shiki", "miru", "naosu", "nokotte", "nyuuryoku", "shiki"]
