"""GoalDesk の検査の土台。偽のホームフォルダを一時フォルダに作り、そこでサーバーを動かす。Windows と Mac で動く。

本物のホームフォルダ・会話の記録・ログイン・動いている GoalDesk のポートは使わない。本物の CLI も起動しない。
検査に使う Python には、scripts/requirements.txt のパッケージが要る。
"""
from __future__ import annotations

import contextlib
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import psutil

R, HERE = Path(__file__).resolve().parents[1], Path(__file__).resolve().parent
WIN = sys.platform == "win32"
SERVER = R / "server"
PYTHON = R / ("dekita/win/python/python.exe" if WIN else "dekita/mac/python/bin/python3.12")      # アプリに入れる Python
GAZOU = R / "dekita/gamen"                       # 画面の画像の置き場


def aki(n: int = 1) -> int:
    """続けて n 個空いているポートの、最初の番号。動いている GoalDesk や、同時に流したほかの検査と重ならないように、毎回選ぶ"""
    while True:
        p, l = random.randrange(20000, 30000), [socket.socket() for _ in range(n)]
        try:
            for i, s in enumerate(l):
                s.bind(("127.0.0.1", p + i))
            return p
        except OSError:
            continue
        finally:
            for s in l:
                s.close()


PORT = aki(3)                                    # PORT + 1 は、サーバーが検査用と見なす番号
BOT = PORT + 2
ATAMA = "goaldesk-kensa-"                        # 一時フォルダの名前の始まり
KEKKA: list[tuple[str, bool, str]] = []
KOTOBA: list[str] = []


# ---------- 確かめる ----------
def miru(nani: str, ok: Any, sonota: Any = "") -> None:
    KEKKA.append((nani, bool(ok), "" if ok else str(sonota)[:1500]))


def matsu(f: Callable[[], Any], byou: float = 60) -> Any:
    t = time.monotonic()
    while time.monotonic() - t < byou:
        if r := f():
            return r
        time.sleep(.3)
    return None


def owari(t: float) -> int:
    """結果を出す。戻り値は終了コード"""
    for nani, ok, sonota in KEKKA:
        print("OK" if ok else "NG", nani, sonota)
    dame = sum(not k[1] for k in KEKKA)
    print(f"{len(KEKKA)} 件・失敗 {dame}・{time.monotonic() - t:.0f} 秒")
    return int(bool(dame))


ERAA = re.compile(r"Traceback|Error|失敗|できない|読めない|読み損ね")


# ---------- 偽の PC ----------
def ichiji(oya: Path | None = None) -> Path:
    """一時フォルダ。oya が無ければ、OS の一時フォルダの中。Mac のソケットのパスは 104 字までなので、短い場所に作る"""
    return Path(os.path.realpath(tempfile.mkdtemp(prefix=ATAMA, dir=oya if WIN else "/private/tmp")))


def kankyou(ne: Path) -> dict[str, str]:
    """taro の PC の環境変数。PATH は OS の物だけで、CLI は無い。ホームは ne の下の Users/taro"""
    ie = ne / "Users/taro"
    if not WIN:
        for d in (ie, ne / "tmp"):
            d.mkdir(parents=True, exist_ok=True)
        return {"HOME": str(ie), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "USER": "taro", "LOGNAME": "taro", "TMPDIR": str(ne / "tmp")}
    for d in ("AppData/Local/Temp", "AppData/Roaming", "Downloads", "Documents"):
        (ie / d).mkdir(parents=True, exist_ok=True)
    w = Path(os.environ["SystemRoot"])
    e = {k: os.environ[k] for k in ("SystemRoot", "SystemDrive", "ComSpec", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "OS") if k in os.environ}
    return {**e, "PATH": os.pathsep.join(map(str, (w / "System32", w, w / "System32/Wbem", w / "System32/WindowsPowerShell/v1.0"))), "USERPROFILE": str(ie), "HOMEDRIVE": ie.drive, "HOMEPATH": str(ie)[2:],
            "LOCALAPPDATA": str(ie / "AppData/Local"), "APPDATA": str(ie / "AppData/Roaming"), "TEMP": str(ie / "AppData/Local/Temp"), "TMP": str(ie / "AppData/Local/Temp"), "USERNAME": "taro"}


def kakikaeru(saki: Path) -> None:
    """コピーしたサーバーの、ポートの番号と通知の名前を、検査用に書き換える。この PC で動いている mycmux と、Homebrew で入れた本物の CLI も見せない。アカウントの部品は、検査用ビルドだけが受け取る --home (偽のホーム) を付けて呼ばせる。ふつうのビルドなら、それで止まる"""
    for f, l in {"kishu.py": [("(8987, 8988) if MAC else (8997, 8998)", f"({PORT}, {PORT + 1})"), ('"/opt/homebrew/bin", "/usr/local/bin", ', "")], "haishin.py": [("else 8975 if", f"else {BOT} if")], "bot/bot_kidou.py": [("default=8975", f"default={BOT}")],
                 "bot/bot_sv.py": [("default=8975", f"default={BOT}"), ("x.port != 8975", f"x.port != {BOT}")], "tsuchi.py": [('AUMID = "GoalDesk.Tsuchi"', 'AUMID = "GoalDesk.Kensa"')],
                 "kinou/soto.py": [('    return any(_na(x[1]) == "mycmux" for x in _hitotoori().values())\n', '    return (HOME / "mycmux_ga_ugoiteiru").exists()\n')],
                 "kinou/akaunto_buhin.py": [('"--shared", str(kyuu)]', '"--shared", str(kyuu), "--home", str(Path.home())]')]}.items():
        p = saki / f
        w = p.read_text(encoding="utf-8")
        for a, b in l:
            assert w.count(a) == 1, (f, a, w.count(a))
            w = w.replace(a, b)
        p.write_text(w, encoding="utf-8", newline="\n")


def utsusu(saki: Path) -> None:
    shutil.copytree(SERVER, saki, ignore=shutil.ignore_patterns("__pycache__", "data"))
    kakikaeru(saki)


class Proc(NamedTuple):
    """見つけたときのプロセス。このあと終わっても、名前とコマンドは読める"""
    pid: int
    p: psutil.Process
    na: str = ""                                 # 小文字の名前
    exe: str = ""
    cmd: tuple[str, ...] = ()


def ugoku(ne: Path, shita: bool = False) -> list[Proc]:
    """フォルダ ne の中のプログラムか、そこを指すコマンドのプロセス。shita = その下で動いている物も (止めるために使う。名前は入れない)

    process_iter は前に見たプロセスを覚えていて、番号を別のプログラムが使い回すと、exe() は前の物の場所を返す。is_running で、同じプロセスかを見る。
    """
    r: dict[int, Proc] = {}
    for p in psutil.process_iter():
        with contextlib.suppress(psutil.Error, OSError):
            e, c = p.exe(), tuple(p.cmdline())
            if str(ne).lower() in " ".join([e, *c]).lower() and p.pid != os.getpid() and p.is_running():
                r[p.pid] = Proc(p.pid, p, p.name().lower(), e, c)
                for x in p.children(recursive=True) if shita else []:
                    r.setdefault(x.pid, Proc(x.pid, x))
    return list(r.values())


def katazuke(ne: Path) -> None:
    """一時フォルダから起動した物だけを止めて、フォルダを消す"""
    for p in ugoku(ne, shita=True):
        with contextlib.suppress(psutil.Error):
            p.p.kill()
    if WIN:
        subprocess.run(["reg", "delete", r"HKCU\Software\Classes\AppUserModelId\GoalDesk.Kensa", "/f"], capture_output=True, check=False)
    time.sleep(.7)
    shutil.rmtree(ne, ignore_errors=True)


def tomeru(saki: Path, py: Path | str, env: dict[str, str]) -> None:
    for a in ([saki / "kidou.py", "--tomeru", "--port", str(PORT)], [saki / "bot/bot_kidou.py", "--tomeru", "--sugu"]):
        with contextlib.suppress(subprocess.TimeoutExpired):
            subprocess.run([str(py), "-X", "utf8", *map(str, a)], env=env, cwd=saki, capture_output=True, timeout=180)


# ---------- サーバーと話す ----------
def ko(p: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{p}", timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError:
        return 0, b""


def tanomu(p: str, **o: Any) -> dict[str, Any]:
    """画面と同じ頼み方で頼む"""
    q = urllib.request.Request(f"http://127.0.0.1:{PORT}{p}", json.dumps({**o, "ban": uuid.uuid4().hex}).encode(), {"Content-Type": "application/json", "X-Aikotoba": KOTOBA[0]})
    with urllib.request.urlopen(q, timeout=150) as r:
        return dict(json.loads(r.read()))


def zenbu() -> dict[str, Any]:
    """画面が受け取る物"""
    return dict(json.loads(ko("/api/ima?v=0")[1] or b"{}"))


def ima() -> dict[str, dict[str, Any]]:
    """会話の番号 → セッション"""
    return {z["id"]: z for z in zenbu().get("seki") or []}


def rep(i: str) -> list[str]:
    """動いているセッションの返事"""
    return [x[1] for x in ((zenbu().get("rep") or {}).get(i) or [0, []])[1]]


def ryou(i: str) -> dict[str, Any]:
    """会話 i の CTX (bu) と総額 (gaku)。サーバーが数え終わるまで待つ"""
    def kiku() -> dict[str, Any] | None:
        s, b = ko(f"/api/ryou?s={i}")
        o = json.loads(b) if s == 200 else {"mada": s != 404}
        return None if o.get("mada") else o
    return matsu(kiku, 10) or {}


# ---------- 偽の Claude で通しで動かす ----------
def nise(na: str) -> Path:
    """kensa/<na>.rs をビルドした実行ファイル"""
    m, s = HERE / f"{na}.rs", R / "target/kensa" / (na + (".exe" if WIN else ""))
    if not s.is_file() or s.stat().st_mtime < m.stat().st_mtime:
        s.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rustc", "--edition", "2021", "-O", str(m), "-o", str(s)], check=True)
    return s


@dataclass
class Dai:
    ne: Path                                     # 一時フォルダ
    ie: Path                                     # 偽のホーム
    saki: Path                                   # サーバーのコード
    kotae: Path                                  # 偽の Claude が、コマンドの答えを書くフォルダ
    env: dict[str, str]

    def kidou(self, *h: str) -> int:
        return subprocess.run([sys.executable, "-X", "utf8", str(self.saki / "kidou.py"), "--port", str(PORT), *h], env=self.env, cwd=self.saki, capture_output=True, timeout=150).returncode

    def hajimeru(self) -> None:
        if self.kidou():
            raise SystemExit("サーバーが起動しない\n" + self.log()[-3000:])
        KOTOBA[:] = re.findall(r'name="aikotoba" content="([^"]+)"', ko("/")[1].decode("utf-8"))

    def log(self) -> str:
        return (self.saki / f"data/log_{PORT}.txt").read_text(encoding="utf-8", errors="replace")


@contextlib.contextmanager
def dai(honmono: Path | None = None, junbi: Callable[[Dai], object] = str) -> Iterator[Dai]:
    """偽の Claude (honmono を渡せば、その実行ファイルのコピー) を入れた PC で、サーバーを動かす。junbi = 起動の前にすること。--nokosu を付けると、一時フォルダを残す"""
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    claude, ne = honmono or nise("nise_claude"), ichiji()
    d = Dai(ne, ne / "Users/taro", ne / "GoalDesk/server", ne / "kotae", kankyou(ne))
    try:
        for f in (d.ie / ".local/bin", d.ie / ".claude/projects", d.ie / "shigoto", d.kotae):
            f.mkdir(parents=True)
        shutil.copy2(claude, d.ie / ".local/bin" / ("claude.exe" if WIN else "claude"))
        d.env |= {"NISE_PY": sys.executable, "NISE_CLAUDE": str(HERE / "nise_claude.py"), "NISE_DE": str(d.kotae)}
        utsusu(d.saki)
        junbi(d)
        d.hajimeru()
        yield d
        w = d.log()
        miru("サーバーの記録に、エラーが無い", not re.search(r"Traceback|Error|読み損ね", w), w[-3000:])
    finally:
        tomeru(d.saki, sys.executable, d.env)
        if "--nokosu" in sys.argv:
            print("残した", ne)
        else:
            katazuke(ne)


def nokori() -> None:
    """途中で止めた検査の残りを片付ける"""
    for d in [d for o in (os.path.realpath(tempfile.gettempdir()) if WIN else "/private/tmp", R / "dekita") for d in Path(o).glob(ATAMA + "*")]:
        katazuke(d)
        print("片付けた" if not d.exists() else "残った", d)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    nokori()
