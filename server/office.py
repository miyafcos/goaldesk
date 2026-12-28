"""Word・Excel・PowerPoint のファイルを、そのソフトに組ませて PDF にする。画面はその PDF を紙面として出す。

kami(番号)      できていれば PDF の場所。まだなら背景で作り始めて None (saki=True は「先に作っておく」分で、後回し)
matsu(番号,秒)  できるまで待つ
keisan(中身, 名前, 範囲)  計算式のある Excel を計算し直させ、結果だけを返す {シート名: (初めの行, 初めの列, 値)}
作業は 1 本のスレッドで順に行う。元のファイルは手元にコピーしてから開くので、開いている物とぶつからない。
使うソフトは専用に立て、自分が開いた物だけを閉じる。人の書類が開いていたら、終わらせずに手を離し、変えた設定を元に戻す。
"""
from __future__ import annotations

import contextlib
import json
import os
import queue
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import kishu as KS
import kotoba as KO

HERE = Path(__file__).resolve().parent
KAMI, PIDF = HERE / "data" / "kami", HERE / "data" / f"office_pid_{os.getpid()}.json"      # 立てたソフトの番号。サーバーが急に止まったとき、次の起動で片付ける
TMP = Path(tempfile.gettempdir()) / "makaseta_kami"
APP = {"word": ("Word.Application", "WINWORD.EXE"), "excel": ("Excel.Application", "EXCEL.EXE"), "ppt": ("PowerPoint.Application", "POWERPNT.EXE")}
KATA = {".docx": "word", ".doc": "word", ".docm": "word", ".rtf": "word", ".xlsx": "excel", ".xls": "excel", ".xlsm": "excel", ".pptx": "ppt", ".ppt": "ppt", ".pptm": "ppt"}
HIMA, NAGAI = 20, 90                             # 頼みが途切れてから閉じるまで / 1 件にかけてよい秒


class Tsukau(Exception):
    """ほかの席が PowerPoint を自動操作している。同時に使うと、どちらかが止まる"""


def prs(exe: str) -> dict[int, float]:
    """動いているソフトの {プロセス番号: 起動した時刻}"""
    import psutil
    o = {}
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").upper() == exe:
            with contextlib.suppress(psutil.Error):
                o[p.pid] = p.create_time()
    return o


def mieru(pid: int) -> bool:
    """そのプロセスに、見えているウィンドウがあるか (人が使っている印)"""
    import win32gui
    import win32process
    l: list[int] = []

    def mi(h: int, _: Any) -> bool:
        if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid and win32gui.GetWindowText(h):
            l.append(h)
        return True
    win32gui.EnumWindows(mi, None)
    return bool(l)


def bangou(k: str, a: Any, ato: dict[int, float]) -> int:
    """立てたソフトのプロセスの番号。ほかの席が同じときに立てると、増えた物だけでは決まらないので、窓から見る。分からなければ 0"""
    import win32gui
    import win32process
    l: list[int] = []
    with contextlib.suppress(Exception):
        if k == "excel":
            l.append(a.Hwnd)
        elif k == "word":                                # 番号も窓も聞けないので、題に印を付けて探す
            a.Caption = s = "mk" + secrets.token_hex(8)
            win32gui.EnumWindows(lambda h, _: win32gui.GetWindowText(h) != s or l.append(h) is None, None)
            a.Caption = ""
    i = win32process.GetWindowThreadProcessId(l[0])[1] if l else next(iter(ato)) if len(ato) == 1 else 0
    return i if i in ato else 0


def jidou(pid: int) -> bool:
    """人が開いたのでなく、自動操作のために立てたソフトか"""
    import psutil
    with contextlib.suppress(psutil.Error, OSError):
        return any(x.lower() == "-embedding" for x in psutil.Process(pid).cmdline())
    return False


def owaru(pid: int, t: float) -> None:
    """自分が立てたソフトだけを終わらせる。番号の使い回しは起動時刻で見分け、人が使い始めていたら残す"""
    import psutil
    with contextlib.suppress(psutil.Error, OSError):
        p = psutil.Process(pid)
        if abs(p.create_time() - t) < 1 and p.name().upper() in {x[1] for x in APP.values()} and not mieru(pid):
            p.kill()
            p.wait(5)


class Office(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.q: queue.PriorityQueue[tuple[int, int, str, str]] = queue.PriorityQueue()     # (急ぐ順, 通し番号, 頼み, 番号か場所)
        self.n = 0
        self.machi: dict[str, int] = {}                  # 待っている物 → 急ぐ順
        self.dame: dict[str, tuple[float, str]] = {}     # 作れなかった物 → (ファイルの時刻, 理由)
        self.app: dict[str, Any] = {}
        self.pid: dict[str, tuple[int, float]] = {}      # 自分が立てた物だけ
        self.ima = 0.0
        self.aki = 0.0                                   # ファイルを開き始めた時刻
        self.jou = threading.Condition()
        self.tomare = False
        self.moto: dict[str, dict[str, Any]] = {}        # 変える前の、ソフトの設定
        self.keisan: dict[str, list[Any]] = {}           # 計算の頼み → [中身, 名前, 範囲, 結果]
        self.ugoki = ""                                  # いま使っているソフト
        self.toji = ""                                   # いま閉じているソフト
        self.dekita: Any = lambda k: None                # 紙面ができたときに呼ぶ

    # ---------- 頼む側 ----------
    def tanomu(self, na: str, x: str, isogu: int = 0) -> None:
        with self.jou:
            if self.machi.get(na + x, 9) <= isogu:
                return
            self.machi[na + x] = isogu
            self.n += 1
            self.q.put((isogu, self.n, na, x))

    def tojimasu(self, k: str = "", byou: float = 8) -> bool:
        """いま立てている専用のソフト (k だけ、無ければ全部) を閉じる。人が同じソフトを開く前に使う。閉じ切れたか"""
        if k and k not in self.app and k not in (self.ugoki, self.toji):
            return True
        self.tanomu("tojiru", "", -1)
        return self.machimasu("tojiru", byou)

    def machimasu(self, na: str, byou: float) -> bool:
        t = time.time() + byou
        with self.jou:
            while na in self.machi and time.time() < t:
                self.jou.wait(max(.05, t - time.time()))
            return na not in self.machi

    # ---------- 動かす側 ----------
    def nashi(self) -> None:
        """Mac では Word などを動かさない。頼まれた物はすぐ「作れない」と返し、画面は文字と表で出す"""
        while not self.tomare:
            _, _, na, x = self.q.get()
            p = Path(KO.FAIRU.get(x, x))
            if na == "kami":
                self.dame[x] = (p.stat().st_mtime if p.exists() else 0, "Mac")
            with self.jou:
                self.machi.pop(na + x, None)
                self.jou.notify_all()

    def run(self) -> None:
        if KS.MAC:
            return self.nashi()
        import pythoncom
        pythoncom.CoInitialize()
        self.katazuke()
        threading.Thread(target=self.miharu, daemon=True).start()
        while not self.tomare:
            try:
                g, _, na, x = self.q.get(timeout=HIMA if self.app else 3600)
            except queue.Empty:
                self.shimeru()
                continue
            if self.machi.get(na + x, -9) != g:          # 急ぎの頼みで、先に済んだ物
                continue
            self.ima, self.aki, mata = time.time(), 0.0, False
            try:
                if na == "tojiru":
                    self.shimeru()
                else:
                    try:
                        self.tsukuru(x) if na == "kami" else self.keisan1(x)
                    except (Tsukau, OSError):
                        raise
                    except Exception as e:               # noqa: BLE001  起動した直後や、閉じている途中は、開けないことがある。立て直して 1 回だけやり直す
                        if self.aki and time.time() - self.aki > 5:      # 長く読んだあとで断られた物は、ファイルの方が開けない
                            raise
                        print("やり直す", type(e).__name__, str(e)[:100], flush=True)
                        self.shimeru(True)
                        time.sleep(1.5)
                        self.tsukuru(x) if na == "kami" else self.keisan1(x)
            except Tsukau:
                mata = True
            except Exception as e:                       # noqa: BLE001  1 つ開けなくても、次を作る
                p = Path(KO.FAIRU.get(x, x))
                if na == "kami":
                    self.dame[x] = (p.stat().st_mtime if p.exists() else 0, type(e).__name__)
                print("紙面を作れない" if na == "kami" else "計算できない", p.name, type(e).__name__, str(e)[:160], flush=True)
                self.shimeru(True)
            self.ima, self.ugoki = 0, ""
            with self.jou:
                self.machi.pop(na + x, None)
                self.jou.notify_all()
            if mata:
                threading.Timer(12, self.tanomu, (na, x, g)).start()
        self.shimeru()

    def miharu(self) -> None:
        """応答の無いソフトを、いつまでも待たない"""
        while not self.tomare:
            time.sleep(3)
            if self.ima and time.time() - self.ima > NAGAI:
                for i, t in list(self.pid.values()):
                    owaru(i, t)

    def katazuke(self) -> None:
        """前に動いていたサーバーが残した、見えないソフトを終わらせる"""
        import psutil
        for f in PIDF.parent.glob("office_pid_*.json"):
            with contextlib.suppress(OSError, ValueError):
                if not psutil.pid_exists(int(f.stem.rsplit("_", 1)[1])):
                    for i, t in json.loads(f.read_text(encoding="utf-8")):
                        owaru(int(i), float(t))
                    f.unlink()
        for f in TMP.glob("k*_*"):                       # 手元のコピーの残り
            with contextlib.suppress(OSError, ValueError):
                if not psutil.pid_exists(int(f.name[1:].split("_")[0])):
                    for x in f.iterdir() if f.is_dir() else (f,):
                        x.unlink()
                    if f.is_dir():
                        f.rmdir()

    def oboeru(self) -> None:
        with contextlib.suppress(OSError):
            if self.pid:
                PIDF.write_text(json.dumps(list(self.pid.values())), encoding="utf-8")
            else:
                PIDF.unlink(missing_ok=True)

    def tate(self, k: str) -> Any:
        """専用のソフト。PowerPoint だけは 1 つしか動かないので、動いていればそれを借りる"""
        import win32com.client as W
        self.ugoki = k
        a = self.app.get(k)
        if a is not None:
            try:
                a.Name                                   # noqa: B018  落ちていないか
                return a
            except Exception:                            # noqa: BLE001
                self.app.pop(k)
                self.pid.pop(k, None)
        na, exe = APP[k]
        mae = prs(exe)
        if k == "ppt" and mae and not any(mieru(i) for i in mae):
            raise Tsukau
        a = self.app[k] = W.DispatchEx(na)
        ato = {i: t for i, t in prs(exe).items() if i not in mae and jidou(i)}      # 同じときに人が開いた物は、数えない
        if i := bangou(k, a, ato):
            self.pid[k] = (i, ato[i])
            self.oboeru()
        self.moto[k] = {}
        for n, v in {"ppt": {"DisplayAlerts": 1}, "word": {"DisplayAlerts": 0}, "excel": {"DisplayAlerts": False, "IgnoreRemoteRequests": True, "AskToUpdateLinks": False}}[k].items():      # 人が開くブックが、こちらに入らないように。ppAlertsNone は 1
            self.moto[k][n] = getattr(a, n)
            setattr(a, n, v)
        self.moto[k]["AutomationSecurity"] = a.AutomationSecurity
        a.AutomationSecurity = 3                         # マクロを動かさない
        if k != "ppt":
            a.Visible = False
        return a

    def modosu(self, k: str, a: Any, owaru: bool = False) -> None:
        """変えた設定を元に戻す。終わらせるときも、Excel が次の起動へ引き継ぐ設定があるので戻す"""
        for n, v in self.moto.pop(k, {}).items():
            if not (owaru and n == "DisplayAlerts"):     # 終わらせる途中で「保存しますか」を出さない
                with contextlib.suppress(Exception):
                    setattr(a, n, v)

    def shimeru(self, sugu: bool = False) -> None:
        """人の書類が入っていたら、終わらせずに手を離す"""
        for k in list(self.app):
            self.toji = k
            a, nokori = self.app.pop(k), -1              # -1 = 数を聞けなかった。手を離し切らないと、終わらせても残る
            with contextlib.suppress(Exception):
                nokori = {"word": lambda: a.Documents.Count, "excel": lambda: a.Workbooks.Count, "ppt": lambda: a.Presentations.Count}[k]()
            i = self.pid.pop(k, None)
            owari = bool(i) and not mieru(i[0]) and (nokori < 1 or sugu)      # 見えている物は、人が使っている
            self.modosu(k, a, owari)
            if owari:
                j = threading.Timer(6, owaru, i)         # 閉じる途中で 60 秒ほど固まることがあり、その間は、手を離す所 (del a) も戻ってこない
                j.start()
                with contextlib.suppress(Exception):
                    a.Quit()
            del a
            if owari:
                while j.is_alive() and i[0] in prs(APP[k][1]):
                    time.sleep(.2)
                j.cancel()
                j.join()
            self.toji = ""
        self.oboeru()

    def utsusu(self, p: Path) -> tuple[Path, int]:
        """手元のコピーと、写した版の時刻"""
        TMP.mkdir(parents=True, exist_ok=True)
        o = TMP / f"k{os.getpid()}_{self.n}{p.suffix.lower()}"
        for _ in range(20):
            t = toki(p)
            shutil.copyfile(p, o)
            if toki(p) == t:
                return o, t
            time.sleep(.2)                               # 写している間に、書き換わった
        raise OSError("書き換えが続いていて、写せない")

    def tsukuru(self, k: str) -> None:
        p = Path(KO.FAIRU[k])
        o = basho(k)
        if not o or o.exists():
            return
        KAMI.mkdir(parents=True, exist_ok=True)
        s, (t, v) = KATA[p.suffix.lower()], self.utsusu(p)
        w, o = t.with_suffix(".pdf"), KAMI / f"{k}_{v}.pdf"
        try:
            a = self.tate(s)
            self.aki = time.time()
            if s == "word":
                d = a.Documents.Open(str(t), ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False, PasswordDocument="?", Visible=False)
                try:
                    d.ExportAsFixedFormat(str(w), 17, OpenAfterExport=False, OptimizeFor=0, CreateBookmarks=0, DocStructureTags=False)
                finally:
                    d.Close(0)
            elif s == "excel":
                d = a.Workbooks.Open(str(t), UpdateLinks=0, ReadOnly=True, Password="?", IgnoreReadOnlyRecommended=True, AddToMru=False)
                try:
                    d.ExportAsFixedFormat(0, str(w), 0, True, False)
                finally:
                    d.Close(False)
            else:
                d = a.Presentations.Open(str(t), ReadOnly=True, Untitled=False, WithWindow=False)
                try:
                    d.SaveAs(str(w), 32)
                finally:
                    d.Close()
            if s == "ppt" and s not in self.pid:         # 借りた PowerPoint は、すぐ返す
                self.modosu(s, a)
                self.app.pop(s, None)
            for x in KAMI.glob(f"{k}_*"):                # 前の版の紙面は、もう使わない
                with contextlib.suppress(OSError):
                    x.unlink()
            shutil.move(w, o)
            self.dekita(k)
        finally:
            for x in (t, w):
                with contextlib.suppress(OSError):
                    x.unlink()

    def keisan1(self, x: str) -> None:
        j = self.keisan.get(x)
        if not j:                                        # 待ち切れずに、頼んだ側がもう居ない
            return
        b, na, hani, _ = j
        k = TMP / f"k{os.getpid()}_{self.n}_{x}"
        t = k / (na if len(na) < 100 else "keisan.xlsx")      # 名前を使う式があるので、同じ名前で置く
        try:
            k.mkdir(parents=True, exist_ok=True)
            t.write_bytes(b)
            a = self.tate("excel")
            self.aki = time.time()
            d = a.Workbooks.Open(str(t), UpdateLinks=0, ReadOnly=True, Password="?", IgnoreReadOnlyRecommended=True, AddToMru=False)
            try:
                d.Application.CalculateFull()
                r = {}
                for s, (y1, x1, y2, x2) in hani.items():
                    w = d.Worksheets(s)
                    v = w.Range(w.Cells(y1, x1), w.Cells(y2, x2)).Value2
                    r[s] = (y1, x1, v if isinstance(v, tuple) else ((v,),))
                j[3] = r
            finally:
                d.Close(False)
        finally:
            with contextlib.suppress(OSError):
                t.unlink()
                k.rmdir()


OF = Office()


def toki(p: Path) -> int:
    return p.stat().st_mtime_ns // 1_000_000


def basho(k: str) -> Path | None:
    """紙面の PDF の置き場所。ファイルの時刻を名前に入れ、書き換わったら作り直す"""
    p = Path(KO.FAIRU.get(k, ""))
    return KAMI / f"{k}_{toki(p)}.pdf" if p.suffix.lower() in KATA and p.is_file() else None


def kami(k: str, saki: bool = False) -> Path | None:
    o = basho(k)
    if not o or o.exists():
        return o
    if OF.dame.get(k, (0, ""))[0] == Path(KO.FAIRU[k]).stat().st_mtime:
        return None
    if not (saki and KATA[Path(KO.FAIRU[k]).suffix.lower()] != "word"):   # PowerPoint と Excel は、開いたときだけ
        OF.tanomu("kami", k, 5 if saki else 0)
    return None


def matsu(k: str, byou: float = 20) -> None:
    if not kami(k):
        OF.machimasu("kami" + k, byou)


def riyuu(k: str) -> str:
    """作れなかった理由。作っている途中なら空"""
    d = OF.dame.get(k)
    return d[1] if d and "kami" + k not in OF.machi and Path(KO.FAIRU[k]).exists() and d[0] == Path(KO.FAIRU[k]).stat().st_mtime else ""


def keisan(b: bytes, na: str, hani: dict[str, tuple[int, int, int, int]], byou: float = 40) -> dict[str, Any] | None:
    """中身 b の本を計算し直した結果。hani = シートごとの、読む範囲。間に合わなければ None"""
    x = secrets.token_hex(6)
    j = OF.keisan[x] = [b, na, hani, None]
    OF.tanomu("keisan", x, 0)
    OF.machimasu("keisan" + x, byou)
    OF.keisan.pop(x, None)
    return j[3]
