"""成果物の実物を、画面で見られる形にする。元のファイルは読むだけ。

chiisai(番号)   縮小の絵 (480×300 の JPEG)。無ければ背景で作り、できたら dekita に入る
kuwashiku(番号) 中身の情報。Excel・Word・CSV は HTML に、文は字のまま返す
peeji(番号,n)   PDF の n ページ目の絵
作った絵は data/e/ に、ファイルの更新時刻を名前に入れて残す。
"""
from __future__ import annotations

import csv
import html
import io
import queue
import re
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import kishu as KS
import kotoba as KO
import naosu as NA
import naosu_ji as NJ
import naosu_xl as NX
import office as OC

E = Path(__file__).resolve().parent / "data" / "e"
GAZOU = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
DOUGA = {".mp4", ".mov", ".webm"}
OTO = {".mp3", ".m4a", ".wav"}
HYOU = {".xlsx", ".csv", ".tsv"}
JI = {".md", ".txt", ".json", ".py", ".js", ".ts", ".tsx", ".css", ".rs", ".swift", ".yaml", ".yml"}
GYOU, RETSU = 400, 40                            # Excel を出す行と列の上限
BIN = KS.URA
CSS = """body{margin:0;padding:22px 26px;font:400 14px/1.75 "Noto Sans JP","Yu Gothic UI",sans-serif;color:#15202c;background:#fff}
table{border-collapse:collapse;margin:0 0 18px}td,th{border:1px solid #bfc9d4;padding:4px 9px;text-align:left;vertical-align:top;font-weight:400}
h1,h2,h3{line-height:1.45;margin:18px 0 8px}h1{font-size:22px}h2{font-size:18px}h3{font-size:16px}p{margin:0 0 8px;white-space:pre-wrap}pre{white-space:pre-wrap;word-break:break-all;font:13px/1.6 Consolas,"Noto Sans JP",monospace;margin:0}"""


def shurui(p: Path) -> str:
    s = p.suffix.lower()
    return "e" if s in GAZOU else "svg" if s == ".svg" else "pdf" if s == ".pdf" else "html" if s in (".html", ".htm") else "v" if s in DOUGA else "a" if s in OTO else "hyou" if s in HYOU else "docx" if s == ".docx" else "pptx" if s == ".pptx" else "kami" if s in OC.KATA else "ji" if s in JI else ""


# ---------- 中身を HTML に ----------
def iro(c: Any) -> str:
    v = getattr(c, "rgb", None)
    return f"#{v[-6:]}" if isinstance(v, str) and re.fullmatch(r"[0-9A-Fa-f]{6,8}", v) and v[-6:].upper() != "000000" else ""


def _herasu(naka: bytes) -> bytes:
    """画面に出さない行 (GYOU より下) を抜いたコピー。6 万行ある記録のシートを読むだけで、30 秒かかるため。いちばん下の行だけは、行数が分かるように空で残す"""
    if len(naka) < 300_000:
        return naka
    o = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(naka)) as z, zipfile.ZipFile(o, "w") as w:
        for i in z.infolist():
            b = z.read(i)
            if re.fullmatch(r"xl/worksheets/[^/]+\.xml", i.filename):
                a = next((m.start() for m in re.finditer(rb'<row\b[^>]*?\sr="(\d+)"', b) if int(m[1]) > GYOU), -1)
                e, s = b.rfind(b"</sheetData>"), re.match(rb'<row\b[^>]*?\sr="(\d+)"', b[max(0, b.rfind(b"<row ")):])
                if 0 <= a < e and s:
                    b = b[:a] + b'<row r="%b"><c r="A%b"/></row>' % (s[1], s[1]) + b[e:]
            w.writestr(i.filename, b)
    return o.getvalue()


def xlsx(naka: bytes) -> list[list[str]]:
    """シートごとの [名前, 表の HTML]"""
    import openpyxl
    from openpyxl.utils import get_column_letter
    naka = _herasu(naka)
    b, r = openpyxl.load_workbook(io.BytesIO(naka), data_only=True), []
    shiki = NX.shiki(naka)
    for ws in b.worksheets:
        if ws.sheet_state != "visible":
            continue
        shi = shiki.get(ws.title) or NX.Shiki()
        nr, nc = min(ws.max_row or 1, GYOU), min(ws.max_column or 1, RETSU)
        while nr > 1 and not any(ws.cell(nr, c).value is not None for c in range(1, nc + 1)):
            nr -= 1
        while nc > 1 and not any(ws.cell(x, nc).value is not None for x in range(1, nr + 1)):
            nc -= 1
        oya, ko = {}, set()
        for m in ws.merged_cells.ranges:
            oya[(m.min_row, m.min_col)] = (min(m.max_row, nr) - m.min_row + 1, min(m.max_col, nc) - m.min_col + 1)
            ko |= {(y, x) for y in range(m.min_row, min(m.max_row, nr) + 1) for x in range(m.min_col, min(m.max_col, nc) + 1)} - {(m.min_row, m.min_col)}
        cols = [c for c in range(1, nc + 1) if not ws.column_dimensions[get_column_letter(c)].hidden]
        h = "<table><colgroup>" + "".join(f'<col style="width:{min(420, round((ws.column_dimensions[get_column_letter(c)].width or 9) * 7.4 + 6))}px">' for c in cols) + "</colgroup>"
        for y in range(1, nr + 1):
            if ws.row_dimensions[y].hidden:
                continue
            h += "<tr>"
            for x in cols:
                if (y, x) in ko:
                    continue
                c, st = ws.cell(y, x), ""
                f = c.number_format or ""
                if c.fill and c.fill.fill_type == "solid" and iro(c.fill.fgColor):
                    st += f"background:{iro(c.fill.fgColor)};"
                if c.font and iro(c.font.color) and iro(c.font.color) != "#FFFFFF" or c.font and iro(c.font.color) and "background" in st:
                    st += f"color:{iro(c.font.color)};"
                if c.font and c.font.b:
                    st += "font-weight:700;"
                if isinstance(c.value, (int, float)) or c.alignment and c.alignment.horizontal == "right":
                    st += "text-align:right;"
                elif c.alignment and c.alignment.horizontal == "center":
                    st += "text-align:center;"
                a = oya.get((y, x))
                h += "<td" + (f' rowspan="{a[0]}"' if a and a[0] > 1 else "") + (f' colspan="{a[1]}"' if a and a[1] > 1 else "") + (f' style="{st}"' if st else "") + ("" if (t := html.escape(NX.miru(c.value, f)).replace(chr(10), "<br>")).strip() else f' data-ad="{c.coordinate}"') + f' data-c="{c.coordinate}"' + (" data-f" if shi.aru(c.coordinate) else f' data-v="{n}"' if isinstance(c.value, (int, float)) and not isinstance(c.value, bool) and t != (n := NX.nyuuryoku(c.value, f)) else "") + f">{t}</td>"
            h += "</tr>"
        h += "</table>" + (f"<p>{ws.max_row} 行のうち {GYOU} 行までを出している。</p>" if (ws.max_row or 0) > GYOU and nr == GYOU else "")
        r.append([ws.title, h])
    return r


def docx(p: Path) -> str:
    import docx as D
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d, o = D.Document(io.BytesIO(NJ.yomu(p)[0])), []

    def dan(x: Any) -> str:
        t = "".join((f"<b>{html.escape(r.text)}</b>" if r.bold else html.escape(r.text)) for r in x.runs) or html.escape(x.text)
        n = (x.style.name or "") if x.style else ""
        m = re.search(r"(?:Heading|見出し) ?(\d)", n)
        return f"<h{min(3, int(m[1]))}>{t}</h{min(3, int(m[1]))}>" if m and t else "<h1>" + t + "</h1>" if n == "Title" and t else f"<p>{'・' if 'List' in n and t else ''}{t}</p>"
    for x in d.iter_inner_content():
        if isinstance(x, Paragraph):
            o.append(dan(x))
        elif isinstance(x, Table):
            o.append("<table>" + "".join("<tr>" + "".join(f"<td>{html.escape(c.text).replace(chr(10), '<br>')}</td>" for c in dict.fromkeys(r.cells)) + "</tr>" for r in x.rows) + "</table>")
    return re.sub(r"(?:<p></p>){2,}", "<p></p>", "".join(o))


def pptx(p: Path) -> str:
    from pptx import Presentation
    o = []
    for n, s in enumerate(Presentation(io.BytesIO(NJ.yomu(p)[0])).slides, 1):
        t = [x.text_frame.text.strip() for x in s.shapes if x.has_text_frame and x.text_frame.text.strip()]
        o.append(f"<h2>{n} 枚目</h2>" + "".join(f"<p>{html.escape(y)}</p>" for y in t))
    return "".join(o)


def yomu_ji(p: Path, n: int = 400_000) -> str:
    b = p.read_bytes()[:n]
    for e in ("utf-8-sig", "cp932"):
        try:
            return b.decode(e)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def hyou(p: Path, b: bytes | None = None) -> list[list[str]]:
    if p.suffix.lower() == ".xlsx":
        return xlsx(NJ.yomu(p)[0] if b is None else b)
    l = list(csv.reader(io.StringIO(yomu_ji(p)), delimiter="\t" if p.suffix.lower() == ".tsv" else ","))[:GYOU]
    return [["", "<table>" + "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r[:RETSU]) + "</tr>" for r in l) + "</table>"]]


def kuwashiku(k: str, saki: bool = False, kami: bool = False) -> dict[str, Any]:
    """saki=先に読んでおくだけ (PowerPoint と Excel はまだ使わない)、kami=Excel も紙面にする"""
    p = Path(KO.FAIRU[k])
    if not p.exists():
        time.sleep(.05)                          # 保存の途中では、名前が一瞬空く
        if not p.exists() and not NA.modose(p):
            return {"k": k, "n": p.name, "s": "", "p": str(p).replace("\\", "/"), "nai": 1}
    s, st = shurui(p), p.stat()
    r: dict[str, Any] = {"k": k, "n": p.name, "s": s, "p": str(p).replace("\\", "/"), "t": st.st_mtime, "z": st.st_size}
    try:
        if s in ("hyou", "docx", "pptx") and NA.soto(p) and (q := NA.tsuzuki(p)):      # 共有の物を、前にここで直してある。その手元のコピーの番号
            r["u"] = KO.fid(str(q))
            return r
        if s in ("hyou", "docx", "pptx") and NA.soto(p) and (q := NA.tsuzuki(p, True)):      # 前の版を直した手元のコピーが、別にある
            r["mae"] = [KO.fid(str(q)), q.stat().st_mtime]
        if p.is_relative_to(NA.TEMOTO):
            r["ko"], r["moto"] = 1, int(NA.moto_kawatta(p))
        b = b""
        if s in ("hyou", "docx", "pptx") and st.st_size <= 30_000_000:      # 中身と時刻がずれないように、一度に読む
            b, st = NJ.yomu(p)
            r["t"], r["z"] = st.st_mtime, st.st_size
        if s == "pdf":
            import fitz
            with fitz.open(p) as d:
                r["pg"] = [[round(q.rect.width), round(q.rect.height)] for q in d]
        elif s in ("hyou", "docx", "pptx") and st.st_size > 30_000_000:
            r["omoi"] = 1
        elif s == "hyou":
            r["h"] = hyou(p, b)
            if p.suffix.lower() == ".xlsx":
                r["nao"], r["kie"] = NA.naoshita(p, b), NA.kieta(p, b)
                if kami or ((o := OC.basho(k)) and o.exists()):
                    shimen(k, r, None)
        elif s in ("docx", "pptx"):
            f = NA.Fumi(p, b)
            r["h"], r["nao"] = [["", NA.docx_html(f) if s == "docx" else NA.pptx_html(f)]], NA.naoshita(p, b)
            r["kie"] = NA.kieta(p, b)
            shimen(k, r, f, saki)
        elif s == "kami":
            shimen(k, r, None, saki)
        elif s == "ji":
            r["b"] = KO.himitsu(yomu_ji(p))
    except Exception as e:                      # noqa: BLE001  壊れたファイル・開けないファイル。理由を画面に出す
        r["aya"] = f"{type(e).__name__}"
    return r


def shimen(k: str, r: dict[str, Any], f: NA.Fumi | None, saki: bool = False) -> None:
    """Word・Excel・PowerPoint が組んだ紙面。まだ無ければ背景で作り、ts=作っている途中 か、だめだった理由を入れる"""
    import fitz
    o = OC.kami(k, saki)
    if not o or not o.exists() or abs(int(o.stem.rsplit("_", 1)[1]) / 1000 - r["t"]) > .002:      # まだ無いか、読んだあとに書き換わって、紙面だけが新しい
        r["ts" if not OC.riyuu(k) else "dame"] = 1
        return
    with fitz.open(o) as d:
        r["pg"] = [[round(q.rect.width), round(q.rect.height)] for q in d]
    if f:
        r["dan"] = NA.awaseru(o, f)


# ---------- 絵 ----------
def na_e(k: str, p: Path, saki: str = "") -> Path:
    return E / f"{k}_{int(p.stat().st_mtime)}{saki}.jpg"


def kiru(im: Any, bai: int = 1) -> Any:
    """横 480・縦 300 (の bai 倍) に収める。横長は中を、縦長は上を残す"""
    im = im.convert("RGBA")
    from PIL import Image
    W, H = 480 * bai, 300 * bai
    s = Image.new("RGB", im.size, "#ffffff")
    s.paste(im, mask=im.split()[3])
    w, h = s.size
    if w / h > W / H:
        s.thumbnail((W, H), Image.LANCZOS)
        o = Image.new("RGB", (W, H), "#ffffff")
        o.paste(s, ((W - s.width) // 2, (H - s.height) // 2))
        return o
    s = s.resize((W, max(H, round(h * W / w))), Image.LANCZOS)
    return s.crop((0, 0, W, H))


def peeji(k: str, n: int, haba: int = 1400) -> Path | None:
    """PDF の n ページ目 (0 から)"""
    import fitz
    p = Path(KO.FAIRU[k])
    if p.suffix.lower() in OC.KATA:
        p = OC.basho(k)
        if not p or not p.exists():
            return None
    o = na_e(k, p, f"_p{n}_{haba}") if p.suffix.lower() == ".pdf" and p.parent != OC.KAMI else E / f"{p.stem}_p{n}_{haba}.jpg"
    if not o.exists():
        with fitz.open(p) as d:
            if not 0 <= n < len(d):
                return None
            z = haba / max(1, d[n].rect.width)
            o.parent.mkdir(parents=True, exist_ok=True)
            d[n].get_pixmap(matrix=fitz.Matrix(z, z), alpha=False).pil_save(o, quality=86)
    return o


class Edge(threading.Thread):
    """HTML・表・文の縮小の絵を撮る。見えないブラウザを 1 つだけ使い、外のページは読ませない"""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.q: queue.Queue[tuple[str, Path] | None] = queue.Queue()
        self.machi: set[str] = set()
        self.dame: set[str] = set()
        self.dekita: list[tuple[int, str]] = []         # (通し番号, できた番号)
        self.n = 0

    def tanomu(self, k: str) -> None:
        if k not in self.machi and k not in self.dame:
            self.machi.add(k)
            self.q.put((k, Path(KO.FAIRU[k])))

    def run(self) -> None:
        pg = None
        with __import__("playwright.sync_api", fromlist=["sync_playwright"]).sync_playwright() as pw:
            br = None
            while (x := self.q.get()) is not None:
                k, p = x
                try:
                    if shurui(p) in ("html", "svg", "hyou", "docx", "ji", "pptx") and not (br and br.is_connected()):
                        br = pw.chromium.launch(channel=KS.BURAUZA, headless=True)
                        cx = br.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=.75)
                        cx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:", "blob:", "about:")) else r.abort())
                        pg = cx.new_page()
                        pg.on("dialog", lambda d: d.dismiss())
                    self.toru(k, p, pg)
                    self.n += 1
                    self.dekita.append((self.n, k))
                except Exception as e:          # noqa: BLE001  1 つ撮れなくても、次を撮る
                    self.dame.add(k)
                    print("絵を作れない", p.name, type(e).__name__, str(e)[:120], flush=True)
                self.machi.discard(k)

    def toru(self, k: str, p: Path, pg: Any) -> None:
        from PIL import Image
        s, o, l = shurui(p), na_e(k, p), na_e(k, p, "_L")
        if o.exists() and l.exists():
            return
        E.mkdir(parents=True, exist_ok=True)
        if s == "e":
            im = Image.open(p)
        elif s == "pdf":
            im = Image.open(peeji(k, 0, 960))
        elif s == "v":
            b = subprocess.run(["ffmpeg", "-v", "error", "-ss", "3", "-i", str(p), "-frames:v", "1", "-vf", "scale=960:-2", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, timeout=60, creationflags=BIN).stdout
            im = Image.open(io.BytesIO(b))
        elif s in ("docx", "pptx", "kami") and (q := OC.basho(k)) and q.exists():
            im = Image.open(peeji(k, 0, 960))
        elif s == "kami":
            raise ValueError("紙面ができるまで待つ")
        elif s == "pptx" and "docProps/thumbnail.jpeg" in (z := zipfile.ZipFile(p)).namelist():
            im = Image.open(io.BytesIO(z.read("docProps/thumbnail.jpeg")))
        else:
            if s in ("html", "svg"):
                pg.set_viewport_size({"width": 1280, "height": 800})
                pg.goto(p.as_uri(), wait_until="load", timeout=20000)
            else:
                h = "".join(x[1] for x in hyou(p)[:1]) if s == "hyou" else docx(p) if s == "docx" else pptx(p) if s == "pptx" else f"<pre>{html.escape(KO.himitsu(yomu_ji(p, 6000)))}</pre>"
                pg.set_viewport_size({"width": 800, "height": 500})
                pg.set_content(f"<style>{CSS}</style>{h[:200_000]}", timeout=20000)
            time.sleep(.25)
            im = Image.open(io.BytesIO(pg.screenshot(timeout=20000)))
        im.load()
        kiru(im).save(o, quality=84)
        kiru(im, 2).save(l, quality=82)


EDGE = Edge()


def kami_dekita(k: str) -> None:
    """紙面ができたら、小さい絵もその 1 ページ目に替える"""
    p = Path(KO.FAIRU[k])
    if shurui(p) in ("docx", "pptx", "kami"):
        for x in (na_e(k, p), na_e(k, p, "_L")):
            x.unlink(missing_ok=True)
        EDGE.dame.discard(k)
        EDGE.tanomu(k)
    else:
        EDGE.n += 1
        EDGE.dekita.append((EDGE.n, k))


OC.OF.dekita = kami_dekita


def chiisai(k: str) -> Path | None:
    """できていれば絵の場所。まだなら背景で作り始めて None"""
    p = Path(KO.FAIRU.get(k, ""))
    if k not in KO.FAIRU or not p.exists() or not shurui(p) or shurui(p) == "a":
        return None
    o = na_e(k, p)
    if o.exists():
        return o
    EDGE.tanomu(k)
    return None


def ookii(k: str) -> Path | None:
    """大きい方の絵 (960×600)。まだ無ければ背景で作り、その間は小さい方を出す"""
    o = chiisai(k)
    if not o:
        return None
    l = na_e(k, Path(KO.FAIRU[k]), "_L")
    if l.exists():
        return l
    EDGE.tanomu(k)
    return o


def seki_e(b: bytes, haba: int = 960) -> bytes:
    """席が開いた画像を、画面に出す大きさの JPEG にする"""
    from PIL import Image
    im = Image.open(io.BytesIO(b)).convert("RGBA")
    s = Image.new("RGB", im.size, "#ffffff")
    s.paste(im, mask=im.split()[3])
    if s.height > s.width * 1.6:                # 縦に長い紙面は、上を出す
        s = s.crop((0, 0, s.width, round(s.width * 1.6)))
    s.thumbnail((haba, haba), Image.LANCZOS)
    o = io.BytesIO()
    s.save(o, "JPEG", quality=82)
    return o.getvalue()
