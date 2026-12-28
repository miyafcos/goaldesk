"""Word・Excel・PowerPoint のファイルの字を、書式を残したまま直す。

naosu(場所, 版, 直し)   段落か、セルを直して保存する。直す字だけを差し替え、ほかの中身は触らない
modosu(場所, 記録)      最後に直した 1 か所を戻す
naoshita(場所, 中身)    ここで直した所の一覧
kieta(場所, 中身)       ここで直したのに、いまの中身には無い所

元のファイルを書くのは、できた中身を全部そろえて確かめたあとの、1 回の置き換えだけ。中身が読んだときのままでなければ、置き換えない。
直す前の中身は data/naosu/ に取る。会社の Dropbox と共有ドライブの物は、手元にコピーを作って直す。
"""
from __future__ import annotations

import contextlib
import ctypes
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import threading
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from ctypes import wintypes as WT
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import kishu as KS
import naosu_ji as NJ
import naosu_xl as NX
from fumi import Fumi, awaseru, docx_html, fumi_naosu, nar, pptx_html
from naosu_ji import Dame, bun

HERE = Path(__file__).resolve().parent
HIKAE = HERE / "data" / "naosu"
TEMOTO = Path.home() / "_work" / "手直し"
KAWATTA = "このファイルは、開いたあとに、ほかで書き換わっている。読み直したので、もう一度直してほしい"
AIDA = "保存している間に、このファイルがほかで書き換わった。ここの直しは入れていない。読み直したので、もう一度直してほしい"
TSUKAICHUU = "Word・Excel・PowerPoint で開いているので、ここでは直せない。閉じてから、もう一度直してほしい"
MIENAI = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")      # Office のファイルに入れられない字
FURUI = 14 * 86400                               # これより前の直しは、消えていても知らせない
KAGI: dict[str, threading.RLock] = {}
KAGI_JOU = threading.Lock()
SUTERU_JOU = threading.Lock()


@dataclass
class Kekka:
    p: Path                                      # 直したファイル (共有の物なら、手元のコピー)
    t: float                                     # 直したあとの、ファイルの時刻
    dame: list[tuple[int, str]] = field(default_factory=list)      # 直せなかった所 (何番目, 理由)
    fuki: list[tuple[str, str]] = field(default_factory=list)      # 知らせること (どのセルか・文)
    nt: float = 0                                # いちばん後の直しの記録の時刻。直しが無ければ 0


def kagi(p: Path) -> threading.RLock:
    """1 つのファイルを直すのは、1 つずつ"""
    with KAGI_JOU:
        return KAGI.setdefault(str(p).lower(), threading.RLock())


# ---------- 置き換え ----------
K32: Any = None if KS.MAC else ctypes.WinDLL("kernel32", use_last_error=True)      # Mac の置き換えは kishu.irekae
if not KS.MAC:
    K32.CreateFileW.restype, K32.CreateFileW.argtypes = WT.HANDLE, [WT.LPCWSTR, WT.DWORD, WT.DWORD, WT.LPVOID, WT.DWORD, WT.DWORD, WT.HANDLE]
    K32.SetFileInformationByHandle.argtypes = [WT.HANDLE, ctypes.c_int, WT.LPVOID, WT.DWORD]
    K32.ReadFile.argtypes = [WT.HANDLE, WT.LPVOID, WT.DWORD, ctypes.POINTER(WT.DWORD), WT.LPVOID]
    K32.CloseHandle.argtypes = [WT.HANDLE]
    K32.ReOpenFile.restype, K32.ReOpenFile.argtypes = WT.HANDLE, [WT.HANDLE, WT.DWORD, WT.DWORD, WT.DWORD]
    K32.GetFinalPathNameByHandleW.argtypes = [WT.HANDLE, WT.LPWSTR, WT.DWORD, WT.DWORD]


@contextlib.contextmanager
def hiraku(p: Path | int, ken: int, kyou: int) -> Iterator[int]:
    """Windows の開き方で開く。ken = 自分がすること、kyou = その間ほかに許すこと。p が開いている番号なら、その物をもう 1 つ開く"""
    h = K32.ReOpenFile(p, ken, kyou, 0) if isinstance(p, int) else K32.CreateFileW(str(p), ken, kyou, None, 3, 0, None)
    if h == WT.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield h
    finally:
        K32.CloseHandle(h)


def namae(h: int) -> str:
    """開いている物の、いまの場所と名前"""
    b = ctypes.create_unicode_buffer(2048)
    return b.value if K32.GetFinalPathNameByHandleW(h, b, 2048, 0) else ""


def namae_kaeru(h: int, p: Path) -> None:
    """開いている物の名前を p に替える。その名前の物がもうあれば、替えずに失敗する"""
    na = str(p)

    class I(ctypes.Structure):
        _fields_ = [("Flags", WT.DWORD), ("Root", WT.HANDLE), ("Nagasa", WT.DWORD), ("Na", WT.WCHAR * (len(na) + 1))]
    i = I(0x2, None, len(na.encode("utf-16-le")), na)
    if not K32.SetFileInformationByHandle(h, 22, ctypes.byref(i), ctypes.sizeof(i)):      # FileRenameInfoEx
        raise ctypes.WinError(ctypes.get_last_error())


def onaji(h: int, moto: bytes) -> bool:
    b, n = ctypes.create_string_buffer(len(moto) + 1), WT.DWORD()
    if not K32.ReadFile(h, b, len(moto) + 1, ctypes.byref(n), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return b.raw[:n.value] == moto


def suteru(*l: Path) -> None:
    """要らなくなった物を消す。ほかのソフトが開いていて消せない物は、名前を残しておき、次に呼ばれたときに消す"""
    def nokoru(f: str) -> bool:
        try:
            os.unlink(f)
        except FileNotFoundError:
            pass
        except OSError:
            return True
        return False
    s = HIKAE / "suteru.txt"
    with SUTERU_JOU:
        mae = s.read_text(encoding="utf-8").splitlines() if s.exists() else []
        if ato := [f for f in dict.fromkeys([*mae, *map(str, l)]) if nokoru(f)]:
            s.parent.mkdir(parents=True, exist_ok=True)
            s.write_text("\n".join(ato), encoding="utf-8")
        elif mae:
            s.unlink(missing_ok=True)


def okikae(p: Path, moto: bytes, b: bytes, mae: Any = None, byou: float = 8) -> float:
    """p の中身が moto のままなら、b に置き換える。返すのは新しい時刻。mae(新しい時刻, よける名前) = 置き換えの直前にすること (直しの記録を書く)

    新しい物を p に上から重ねると、見直しのすぐあとに入ったほかの保存を、黙って消してしまう。そこで、見直した物そのものを別の名前によけ、
    空いた名前に新しい物を入れる。間にほかの保存が入っていれば、どちらかの一手が必ず失敗するので、ほかの保存は消えない"""
    if KS.MAC:                                   # リンクそのものでなく、指している先のファイルを入れ替える
        p = Path(os.path.realpath(p))
    t = p.with_name(f"~naosu{os.getpid()}_{threading.get_ident()}.tmp")
    y = t.with_suffix(f".{time.time_ns()}.moto")
    dekita = False
    try:
        with open(t, "wb") as f:
            f.write(b)
            f.flush()
            os.fsync(f.fileno())
        z, m = time.time() + byou, t.stat().st_mtime
        while True:
            try:
                if KS.MAC:
                    if KS.hiraite_iru(p):
                        raise PermissionError(str(p))
                    if p.read_bytes() != moto:
                        raise Dame(AIDA)
                    if mae:
                        mae(m, y)
                        mae = None
                    if not KS.irekae(t, p, moto):
                        raise Dame(AIDA)
                    dekita = True
                    return m
                with hiraku(p, 0x80000000, 1 | 4) as h:      # 読む。ほかに許すのは、読むことと、名前の入れ替えだけ
                    na = namae(h)
                    if not onaji(h, moto):
                        raise Dame(AIDA)
                    if mae:
                        mae(m, y)
                        mae = None
                    with hiraku(t, 0x00110000, 7) as a, hiraku(h, 0x00110000, 7) as k:      # DELETE | SYNCHRONIZE
                        if namae(k) != na:       # ほかが、この物を別の名前によけて保存している
                            raise Dame(AIDA)
                        namae_kaeru(k, y)
                        try:
                            namae_kaeru(a, p)
                            dekita = True
                        except OSError:
                            try:
                                namae_kaeru(k, p)
                            except OSError:      # 空いた間に、ほかが保存した
                                raise Dame(AIDA) from None
                            raise
                return m
            except FileNotFoundError:
                raise Dame("ファイルが、もう無い") from None
            except OSError:                      # ほかのソフトが開いている。読んでいるだけなら、すぐ終わる
                if time.time() > z:
                    raise Dame(TSUKAICHUU) from None
                time.sleep(.15)
    finally:
        if not dekita:                           # 名前が空いたままなら、元の物を戻す。ほかが先に保存していれば、そちらを残す
            with contextlib.suppress(FileNotFoundError, FileExistsError):
                KS.na_kaeru(y, p)
        suteru(t, *([y] if dekita or p.exists() else []))      # 消せなくても、置き換えの失敗にはしない


def modose(p: Path) -> bool:
    """置き換えの途中で PC かサーバーが落ちて、名前が空いたままのとき、よけてあった元のファイルを戻す"""
    with contextlib.suppress(OSError, ValueError):
        y = Path((okiba(p) / "yoke.txt").read_text(encoding="utf-8"))
        KS.na_kaeru(y, p)
        suteru(y.with_suffix("").with_suffix(".tmp"))      # 入れるはずだった、新しい方
        return True
    return False


def kumi(moto: bytes, kae: dict[str, bytes]) -> bytes:
    """中のファイルの一部だけを入れ替えた、新しい中身。読み直して、確かめてから返す"""
    o = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(moto)) as a, zipfile.ZipFile(o, "w") as b:
        if kae.keys() - set(a.namelist()):
            raise Dame("このファイルは、ここでは直せない。ソフトで開いて直す")
        for i in a.infolist():
            b.writestr(i, kae[i.filename] if i.filename in kae else a.read(i), compress_type=i.compress_type)
    with zipfile.ZipFile(io.BytesIO(o.getvalue())) as c:
        if c.testzip() or any(c.read(n) != x for n, x in kae.items()):
            raise Dame("書き出しに失敗した。元のファイルは変えていない")
    return o.getvalue()


# ---------- 直しの記録 ----------
def in_(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:20]


def okiba(p: Path) -> Path:
    return HIKAE / hashlib.sha256(str(p).lower().encode()).hexdigest()[:16]


def rireki(p: Path, b: bytes) -> list[dict[str, Any]]:
    """ここで直した記録。今の中身 b と合う物だけ (ほかで作り直されていたら、前の直しは数えない)。途中で止まったときや、記録が欠けたときは、1 つ前の記録を見る"""
    h = in_(b)
    for n in ("rireki.json", "rireki_mae.json"):
        with contextlib.suppress(OSError, ValueError, LookupError, TypeError):
            r = json.loads((okiba(p) / n).read_text(encoding="utf-8"))
            if r and r[-1]["ato"] == h:
                return list(r)
    return []


def kiroku(f: Path) -> list[Any]:
    with contextlib.suppress(OSError, ValueError):
        return list(json.loads(f.read_text(encoding="utf-8")))
    return []


def nokosu(p: Path, r: list[dict[str, Any]]) -> None:
    """記録を書く。1 つ前として残すのは、今の中身と合う記録だけ (置き換えられなかった直しの記録で、押し出さない)"""
    d = okiba(p)
    t, f = d / f"rireki{threading.get_ident()}.tmp", d / "rireki.json"
    t.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    if (m := kiroku(f)) and m[-1]["ato"] == in_(p.read_bytes()):
        os.replace(f, d / "rireki_mae.json")
    os.replace(t, f)


def torikesu(p: Path, ato: str) -> None:
    """置き換えられなかった直しの記録を消す"""
    d = okiba(p)
    if (m := kiroku(d / "rireki.json")) and m[-1]["ato"] == ato:
        (d / "rireki.json").unlink()
        with contextlib.suppress(FileNotFoundError):
            os.replace(d / "rireki_mae.json", d / "rireki.json")


def jitsu(p: Path) -> Path:
    """リンクをたどった、本当の場所。置き換えの途中では、よけた物の名前が返ることがあるので、そのときは取り直す"""
    for _ in range(50):
        r = os.path.realpath(p)
        if not os.path.basename(r).startswith("~naosu"):
            break
        time.sleep(.01)
    return Path(r)


def tsunagari(r: list[dict[str, Any]], t: float, ima: float) -> bool:
    """画面に出ていた版 t から今の版まで、ここでの直しだけでつながっているか。ほかで書き換わった分がはさまっていれば False"""
    for x in reversed(r):
        if t == ima or x.get("go") != ima:
            break
        ima = x.get("mae")
    return t == ima


# ---------- 共有の物は、手元のコピーで ----------
def soto(p: Path) -> bool:
    """人と共有している場所か。C: の中から張ったリンクの先も見る"""
    return KS.kyouyuu(p) and not p.is_relative_to(TEMOTO)


def shirushi(p: Path) -> str:
    return f"{os.path.realpath(p)}\n{p.stat().st_mtime:.3f}\n"


def tsuzuki(p: Path, mae: bool = False) -> Path | None:
    """共有の物の今の版から作った、手元のコピー。何本もあれば、最後に直した物。mae = 前の版から作って、ここで直してある物"""
    w, l = shirushi(p), []
    for k in TEMOTO.glob("*/*.moto.txt"):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            q, m = k.with_name(k.name.removesuffix(".moto.txt")), k.read_text(encoding="utf-8")
            if q.is_file() and (m != w and m.split("\n")[0] == w.split("\n")[0] and time.time() - q.stat().st_mtime < FURUI and kiroku(okiba(q) / "rireki.json") if mae else m == w):
                l.append(q)
    return max(l, key=lambda q: q.stat().st_mtime, default=None)


def moto_kawatta(q: Path) -> bool:
    """手元のコピー q の元のファイルが、コピーを作ったあとに書き換わったか"""
    with contextlib.suppress(OSError, UnicodeDecodeError):
        w = q.with_name(q.name + ".moto.txt").read_text(encoding="utf-8")
        p = Path(w.split("\n")[0])
        return p.is_file() and shirushi(p) != w
    return False


def temoto(p: Path) -> Path:
    """直すファイル。共有の場所の物は、手元のコピー (あれば、その続き)"""
    if not soto(p):
        return jitsu(p)
    with KAGI_JOU:
        if q := tsuzuki(p):
            return q
        o = TEMOTO / f"{dt.date.today():%y%m%d}" / p.name
        w = shirushi(p)
        for q in (o, *(o.with_name(f"{p.stem} ({n}){p.suffix}") for n in range(2, 100))):
            if not q.exists():
                q.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, q)
                if shirushi(p) != w:             # 写している間に、元が書き換わった
                    raise Dame(KAWATTA)
                q.with_name(q.name + ".moto.txt").write_text(w, encoding="utf-8", newline="")
                return q
    raise Dame("手元のコピーが多すぎて、作れなかった")


def tsukaeru(p: Path) -> None:
    """ほかのソフトで開いていないか、書き込めるか"""
    if not p.is_file():
        raise Dame("ファイルが、もう無い")
    if not os.access(p, os.W_OK):
        raise Dame("読み取り専用のファイルなので、ここでは直せない")
    t = time.time()
    for ken, kyou, byou in (0x80000000, 1 | 4, 1.2), (0x00010000, 7, 4):      # 書き込みで開かれていないか・入れ替えられるか。読んでいるだけなら、少し待てば終わる
        while True:
            try:
                with hiraku(p, ken, kyou):
                    break
            except OSError:
                if time.time() - t > byou:
                    raise Dame(TSUKAICHUU) from None
                time.sleep(.15)


# ---------- 直す・戻す ----------
def naosu(p: Path, t: float, l: list[list[Any]]) -> Kekka:
    """l = [[番号か「シート名!セル」, 元の字, 新しい字, 見出し (何ページなど), その欄を開いたときに出ていた版]…]。版は、無ければ t"""
    if p.suffix.lower() not in (".docx", ".pptx", ".xlsx"):
        raise Dame("この形のファイルは、ここでは直せない。ソフトで開いて直す")
    if soto(p) and p.stat().st_mtime not in {x[4] if len(x) > 4 else t for x in l}:      # コピーを作る前に、元の版を見る
        raise Dame(KAWATTA)
    o = temoto(p)
    with kagi(o):
        tsukaeru(o)
        b, z = NJ.yomu(o)
        r = rireki(o, b)
        dame, yoi = [], []
        for i, x in enumerate(l):
            if MIENAI.search(x[2]):
                dame.append((i, "目に見えない制御用の字が混ざっているので、入れられない。消してから、もう一度直してほしい"))
            elif tsunagari(r, float(x[4]) if len(x) > 4 else t, z.st_mtime):
                yoi.append(i)
            else:
                dame.append((i, KAWATTA))
        kae, fuki = {}, []
        if yoi:
            kae, d, fuki = naka(o, b, [tuple(l[i][:3]) for i in yoi])
            dame += [(yoi[n], w) for n, w in d]
            yoi = [i for n, i in enumerate(yoi) if n not in {x for x, _ in d}]
        if not yoi:
            raise Dame(dame[0][1] if dame else "直す所が無い")
        a = kumi(b, kae)
        d1 = okiba(o)
        d1.mkdir(parents=True, exist_ok=True)
        na = f"{dt.datetime.now():%y%m%d_%H%M%S_%f}"
        if not r:                                # この並びで初めて直す。元を丸ごと取っておく
            (d1 / f"{na}_moto{o.suffix}").write_bytes(b)
            if k0 := kieta(o, b):                # 前の並びの直しのうち、消えた物は、まだ知らせる
                (d1 / "kieta.json").write_text(json.dumps(k0, ensure_ascii=False), encoding="utf-8")
        hikaeru(d1 / f"{na}.zip", b, kae)
        k = {"t": time.time(), "hikae": f"{na}.zip", "l": [[str(l[i][3]) if len(l[i]) > 3 else "", l[i][1], l[i][2], l[i][0]] for i in yoi], "ato": in_(a), "mae": z.st_mtime}
        m = kiroku_okikae(o, b, a, lambda m: [*r, {**k, "go": m}])
        return Kekka(o, m, sorted(dame), fuki, k["t"])


def naka(p: Path, b: bytes, l: list[tuple[str, str, str]]) -> tuple[dict[str, bytes], list[tuple[int, str]], list[tuple[str, str]]]:
    """中身 b を直した、中のファイル・直せなかった所・知らせること"""
    return NX.naosu(b, l, p.name) if p.suffix.lower() == ".xlsx" else (*fumi_naosu(Fumi(p, b), l), [])


def hikaeru(f: Path, b: bytes, na: Iterable[str]) -> None:
    """これから替わる中のファイルの、いまの中身を取っておく"""
    with zipfile.ZipFile(io.BytesIO(b)) as s, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as h:
        for n in na:
            h.writestr(n, s.read(n))


def kiroku_okikae(p: Path, b: bytes, a: bytes, r: Callable[[float], list[dict[str, Any]]]) -> float:
    """b を a に置き換え、直しの記録 r(新しい時刻) も書く。置き換えられなければ、記録も元に戻す"""
    def mae(m: float, y: Path) -> None:
        (okiba(p) / "yoke.txt").write_text(str(y), encoding="utf-8")
        nokosu(p, r(m))
    try:
        t = okikae(p, b, a, mae)
    except BaseException:
        torikesu(p, in_(a))
        raise
    for n in "yoke.txt", "rireki_mae.json":      # どちらも、置き換えの途中で落ちたときのための物。残すと、あとで古い中身や古い記録が戻る
        (okiba(p) / n).unlink(missing_ok=True)
    return t


def modosu(p: Path, nt: float | None = None) -> Kekka:
    """最後に直した 1 か所を戻す。替えた中のファイルだけを、前の中身に戻す。nt = 画面が見ている、最後の直しの記録の時刻"""
    p = jitsu(p)
    with kagi(p):
        tsukaeru(p)
        b, _ = NJ.yomu(p)
        r = rireki(p, b)
        if not r:
            ari = False
            with contextlib.suppress(OSError, ValueError):
                ari = json.loads((okiba(p) / "rireki.json").read_text(encoding="utf-8")) != []
            raise Dame("ここで直したあとに、ほかで書き換わっている。戻すと、その分が消えるので戻さなかった" if ari else "ここで直した所は、もう無い")
        if nt is not None and r[-1]["t"] != nt:
            raise Dame("ほかの画面で、あとから直している。一覧を読み直したので、見てから、もう一度押してほしい")
        ato, k, d1 = r[:-1], r[-1], okiba(p)
        with zipfile.ZipFile(d1 / k["hikae"]) as h:
            mae = {n: h.read(n) for n in h.namelist()}
        a, fuki = kumi(b, mae), []
        if len(k["l"]) > 1:                      # 続けて直した分は、1 回にまとめて保存してある。全部を戻してから、最後の 1 か所のほかを直し直す
            kae, dame, fuki = naka(p, a, [(x[3], x[1], x[2]) for x in k["l"][:-1]])
            if dame:
                fuki = [("", f"続けて直した {len(k['l'])} か所を、まとめて戻した")]
            else:
                na = f"{dt.datetime.now():%y%m%d_%H%M%S_%f}.zip"
                hikaeru(d1 / na, a, kae.keys() | mae.keys())
                ato, a = [*ato, {**k, "t": time.time(), "hikae": na, "l": k["l"][:-1]}], kumi(a, kae)
        m = kiroku_okikae(p, b, a, lambda m: [*ato[:-1], *({**x, "ato": in_(a), "go": m} for x in ato[-1:])])
        return Kekka(p, m, [], fuki, ato[-1]["t"] if ato else 0)


def naoshita(p: Path, b: bytes) -> list[list[Any]]:
    """ここで直した所 [時刻, 見出し, 元の字, 新しい字, 番号]"""
    return [[x["t"], *y] for x in rireki(jitsu(p), b) for y in x["l"]]


def kieta(p: Path, b: bytes) -> list[list[Any]]:
    """ここで直したのに、いまの中身 b には無い所 [時刻, 見出し, 元の字, 新しい字, 番号]。席が、直す前の中身から作り直したとき。
    直し直した所と、席が別の場所へ移した所は、数えない"""
    p = jitsu(p)
    d = okiba(p)
    if not d.is_dir():
        return []
    l: dict[str, list[Any]] = {}
    for x in [*kiroku(d / "kieta.json"), *([] if rireki(p, b) else [[x["t"], *y] for x in kiroku(d / "rireki.json") for y in x["l"]])]:
        l[x[4]] = [x[0], x[1], l[x[4]][2] if x[4] in l else x[2], x[3], x[4]]      # 同じ所を何度も直していれば、初めの字と、終わりの字
    o = [x for x in l.values() if x[2] != x[3] and time.time() - x[0] < FURUI]
    if not o:
        return []
    if p.suffix.lower() == ".xlsx":
        h = NX.Hon(b)
        return [x for x in o if not NX.nokotte(h, x[4], x[2], x[3])]
    f = Fumi(p, b)
    ima = {k: nar(bun(v[1])) for k, v in f.d.items()}
    aru, z = set(ima.values()), "\0".join(ima.values())

    def nokotte(x: list[Any]) -> bool:
        mae, ato = nar(x[2]), nar(x[3])
        if mae != ato and ima.get(x[4]) == mae or not ato:
            return ima.get(x[4]) != mae and mae not in aru
        p, q = kawari(mae, ato)                  # 同じ段落のほかの所を、席が直していることがある。変わった所とその前後だけで見る
        return ato in aru or len(q) > 7 and q in z and (p in q or p not in z)
    return [x for x in o if not nokotte(x)]


def kawari(a: str, b: str, n: int = 6) -> tuple[str, str]:
    """a と b の、違う所とその前後 n 字"""
    i = len(os.path.commonprefix([a, b]))
    j = len(os.path.commonprefix([a[i:][::-1], b[i:][::-1]]))
    return a[max(0, i - n):len(a) - max(0, j - n)], b[max(0, i - n):len(b) - max(0, j - n)]


__all__ = ["Dame", "Fumi", "Kekka", "suteru", "awaseru", "docx_html", "fumi_naosu", "kieta", "modose", "modosu", "moto_kawatta", "naosu", "naoshita", "pptx_html", "soto", "tsuzuki"]
