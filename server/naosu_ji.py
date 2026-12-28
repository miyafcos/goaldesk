"""Word・Excel・PowerPoint の、字の部品の差し替え。変わった所だけを、その場の書式で入れ替える。

字の並びは [字, 元の部品 (直せない所は None), 部品の中の何字目 (改行・タブは -1)] の一覧で持つ。
"""
from __future__ import annotations

import difflib
import os
import re
import time
from pathlib import Path
from typing import Any

from lxml import etree as ET

W, A, M, MC, R, P, S = (f"{{http://schemas.{x}}}" for x in ("openxmlformats.org/wordprocessingml/2006/main", "openxmlformats.org/drawingml/2006/main", "openxmlformats.org/officeDocument/2006/math", "openxmlformats.org/markup-compatibility/2006", "openxmlformats.org/officeDocument/2006/relationships", "openxmlformats.org/presentationml/2006/main", "openxmlformats.org/spreadsheetml/2006/main"))
KATAI = "▢"                                      # 数式・図・記号など、ここでは直せない物の印
NAMA = {"\n": "\ufdd0", "\t": "\ufdd1"}          # 部品の字の中に、そのまま入っていた改行とタブ。直さない所の物は、部品に替えずに元のまま残す
HOKA = "ここは、ほかで書き換わっている。読み直したので、もう一度直してほしい"
Ji = list[Any]


class Dame(Exception):
    """直せない理由。そのまま画面に出す"""


def yomu(p: Path) -> tuple[bytes, os.stat_result]:
    """中身を一度に読んで、すぐ閉じる (開いたままだと、ほかのソフトが保存できない)。読んでいる間に書き換わったら、読み直す"""
    for n in range(20):
        try:
            a, b, z = p.stat(), p.read_bytes(), p.stat()
            if (a.st_mtime_ns, a.st_size) == (z.st_mtime_ns, z.st_size) and len(b) == z.st_size:
                return b, z
        except PermissionError:                  # だれかが保存している途中
            if n == 19:
                raise
        time.sleep(.15)
    raise OSError("書き換えが続いていて、読めない")


def yomu_xml(b: bytes) -> Any:
    return ET.fromstring(b, ET.XMLParser(resolve_entities=False, huge_tree=True))


def kaku_xml(r: Any) -> bytes:
    return ET.tostring(r, xml_declaration=True, encoding="UTF-8", standalone=True)


def utsushi(e: Any) -> Any:
    return ET.fromstring(ET.tostring(e, with_tail=False))


def bun(l: list[Ji]) -> str:
    return "".join(x[0] for x in l)


def chigai(a: str, b: str) -> list[tuple[str, int, int, int, int]]:
    """変わった所の一覧。前後の同じ所を先に外すので、長い文でも待たない"""
    i = len(os.path.commonprefix([a, b]))
    j = len(os.path.commonprefix([a[i:][::-1], b[i:][::-1]]))
    x, y = a[i:len(a) - j], b[i:len(b) - j]
    naka = [("replace", 0, len(x), 0, len(y))] if len(x) * len(y) > 4_000_000 else difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
    return [("equal", 0, i, 0, i), *((t, p + i, q + i, r + i, u + i) for t, p, q, r, u in naka), ("equal", len(a) - j, len(a), len(b) - j, len(b))]


def soeru(e: Any, ato: bool) -> Any:
    """改行・タブの部品 e の、すぐ後ろか前に、空の字の部品を足す"""
    if e.tag == A + "br":
        n = ET.Element(A + "r")
        if (s := e.find(A + "rPr")) is not None:
            n.append(utsushi(s))
        t = ET.SubElement(n, A + "t")
    else:
        n = t = ET.Element(W + "t")
    (e.addnext if ato else e.addprevious)(n)
    return t


def kaeru(l: list[Ji], atarashi: str) -> None:
    """元の字と新しい字を比べ、変わった所だけを差し替える。変わらない字は、その部品 (書式) に残る"""
    bu = {id(x[1]): x[1] for x in l if x[1] is not None and x[2] >= 0}      # 字の部品
    if not bu:
        raise Dame("ここの字は、ここでは直せない。ソフトで開いて直す")
    naka: dict[int, list[str]] = {i: [] for i in bu}
    kesu: list[Any] = []
    mae: Ji | None = None                        # すぐ前の字
    op = chigai(bun(l), atarashi)
    for na, i1, i2, j1, j2 in op:                # 先に全部を見る。途中で断ると、半分だけ直った物が残る
        if na == "equal":
            continue
        if any(x[1] is None for x in l[i1:i2]):
            raise Dame("ふりがなの付いた字・数式・図・自動で入る番号は、ここでは直せない。ソフトで開いて直す")
        if j2 > j1 and not any(x[1] is not None for x in [*[y for y in l[i1:i2] if y[2] >= 0], *l[max(0, i1 - 1):i1], *l[i2:i2 + 1]]):
            raise Dame("ふりがなや図にはさまれた所には、ここでは字を足せない。ソフトで開いて直す")
    for na, i1, i2, j1, j2 in op:
        if na == "equal":
            for x in l[i1:i2]:
                if x[1] is not None and x[2] >= 0:
                    naka[id(x[1])].append(NAMA.get(x[0], x[0]))
                mae = x
            continue
        kesu += [x[1] for x in l[i1:i2] if x[2] < 0]
        if j2 == j1:
            continue
        tsugi = l[i2] if i2 < len(l) else None
        e = next((x[1] for x in l[i1:i2] if x[2] >= 0), None)
        for x, ato in ((mae, True), (tsugi, False)):      # 足すだけの所は、前の字の部品か、後ろの字の部品へ
            if e is None and x is not None and x[1] is not None and x[2] >= 0:
                e = x[1]
        for x, ato in ((mae, True), (tsugi, False)):      # 改行だけにはさまれた所は、部品を足す
            if e is None and x is not None and x[1] is not None:
                e = soeru(x[1], ato)
                bu[id(e)], naka[id(e)] = e, []
        naka[id(e)].append(atarashi[j1:j2])
        mae = [atarashi[j2 - 1], e, 0]
    for i, e in bu.items():
        if "\n" in (t := "".join(naka[i])) or "\t" in t or modosu_nama(t) != (e.text or ""):
            ireru(e, t)
    for e in kesu:
        e.getparent().remove(e)


def modosu_nama(t: str) -> str:
    return t.replace(NAMA["\n"], "\n").replace(NAMA["\t"], "\t")


def ireru(e: Any, t: str) -> None:
    """字の部品に入れる。打った改行とタブは、それぞれの部品にする"""
    if e.tag == A + "t":
        r, l = e.getparent(), [modosu_nama(x) for x in t.split("\n")]
        e.text = l[0]
        for x in l[1:]:
            b, n = ET.Element(A + "br"), utsushi(r)
            if (s := r.find(A + "rPr")) is not None:
                b.append(utsushi(s))
            n.find(A + "t").text = x
            r.addnext(b)
            b.addnext(n)
            r = n
        return
    l = [x if x in ("\n", "\t") else modosu_nama(x) for x in re.split(r"([\n\t])", t)] if e.tag == W + "t" else [modosu_nama(t)]
    ma = "{http://www.w3.org/XML/1998/namespace}space"
    e.text = l[0]
    if l[0] != l[0].strip() or "  " in l[0]:
        e.set(ma, "preserve")
    for x in l[1:]:
        if not x:
            continue
        n = ET.Element(W + {"\n": "br", "\t": "tab"}.get(x, "t"))
        if x not in ("\n", "\t"):
            n.text = x
            n.set(ma, "preserve")
        e.addnext(n)
        e = n
