"""Windows と Mac で違う処理を集めたファイル。ほかのファイルは OS を見分けず、ここの関数と値を使う。"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import IO, Any

MAC = sys.platform == "darwin"
URA: int = 0 if MAC else subprocess.CREATE_NO_WINDOW                    # type: ignore[attr-defined]  コンソールを出さない
HANARERU: dict[str, Any] = {"start_new_session": True} if MAC else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}      # type: ignore[attr-defined]
HONBAN, KENSA = (8987, 8988) if MAC else (8997, 8998)                   # Mac mini の 8997 と 8998 は、別のプログラムが使っている
NE = r"[A-Za-z]:[\\/]" + (r"|/(?:Users|Volumes|private|tmp|opt)/" if MAC else "")      # 絶対パスの頭
BURAUZA = "chrome" if MAC else "msedge"                                 # 縮小の画像を撮るブラウザ
if MAC:                                                                 # Finder から開くと、Homebrew と、CLI の公式のインストール先が PATH に入らない
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*os.environ.get("PATH", "").split(os.pathsep), str(Path.home() / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/sbin"]))


# ---------- Tailscale ----------
TORENAI = (OSError, ValueError, KeyError, subprocess.SubprocessError)   # Tailscale が動いていない・返事が遅い


@lru_cache(maxsize=1)
def tailscale() -> tuple[str, str, frozenset[str]]:
    """この PC の Tailscale の (名前, 持ち主のログイン, IP アドレス)。取れなければ TORENAI のどれかを出し、次に聞かれたときに取り直す"""
    e = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    d = json.loads(subprocess.run([e, "status", "--json"], capture_output=True, encoding="utf-8", timeout=20, creationflags=URA, check=True).stdout)
    return str(d["Self"]["DNSName"]).rstrip(".").lower(), str(d["User"][str(d["Self"]["UserID"])]["LoginName"]).lower(), frozenset(d["Self"]["TailscaleIPs"])


# ---------- ファイル ----------
def hiraku(p: Path) -> None:
    """そのファイルを、いつものソフトで開く"""
    if MAC:
        subprocess.run(["open", str(p)], check=True, timeout=20)
    else:
        os.startfile(p)                                                 # type: ignore[attr-defined]


def kyouyuu(p: Path) -> bool:
    """人と共有している場所か。C: の中から張ったリンクの先も見る"""
    r = os.path.realpath(p)
    if MAC:
        return bool(re.search(r"^/Volumes/|/Library/(?:CloudStorage|Mobile Documents)/|/(?:Dropbox|Google Drive)[^/]*/", r))
    return os.path.splitdrive(r)[0].upper() not in {"C:", "D:"}


def tsukamu(l: Iterable[Path]) -> dict[str, list[tuple[int, str, str]]]:
    """Mac で、そのファイルを開いているプロセス {場所: [(番号, 名前, r・w・u)]}"""
    r: dict[str, list[tuple[int, str, str]]] = {}
    if not (f := [str(x) for x in l]):
        return r
    pid, na, a = 0, "", ""
    for x in subprocess.run(["/usr/sbin/lsof", "-w", "-F", "pcan", "--", *f], capture_output=True, encoding="utf-8", errors="replace", timeout=20).stdout.splitlines():
        if x[:1] == "p":
            pid = int(x[1:])
        elif x[:1] == "c":
            na = x[1:]
        elif x[:1] == "a":
            a = x[1:].strip()
        elif x[:1] == "n":
            r.setdefault(x[1:], []).append((pid, na, a))
    return r


def hiraite_iru(p: Path) -> bool:
    """Mac で、ほかのソフトがこのファイルを開いて編集しているか。PowerPoint などは開いたあとファイルを離すので、「~$」で始まるファイルも見る"""
    if any("w" in a or "u" in a or na.startswith("Microsoft") for x in tsukamu([p]).values() for i, na, a in x if i != os.getpid()):
        return True
    return any(p.with_name(n).exists() for n in {"~$" + p.name, "~$" + p.name[2:]})


def _renamex(a: Path, b: Path, f: int) -> None:
    c = ctypes.CDLL(None, use_errno=True)
    if c.renamex_np(os.fsencode(a), os.fsencode(b), ctypes.c_uint(f)):
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), str(a), None, str(b))


def na_kaeru(a: Path, b: Path) -> None:
    """a の名前を b に替える。b がもうあれば、替えずに失敗する。Mac の os.rename は b を上書きしてしまう"""
    if MAC:
        _renamex(a, b, 4)                                               # RENAME_EXCL
    else:
        os.rename(a, b)


def irekae(t: Path, p: Path, moto: bytes) -> bool:
    """Mac で、t と p を一度に入れ替える。p の名前が空く瞬間は無い。入れ替えたあと、出てきた物が moto のままかを見て、
    違えば (間にほかの保存が入っていれば) 元に戻して False を返す。戻すまでの一瞬 (1 ミリ秒より短い) だけ、t の中身が p に見える。戻すときに、さらに別の保存が入っていれば、いちばん新しい保存を残す"""
    c, w = ctypes.CDLL(None, use_errno=True), t.stat().st_ino
    c.copyfile(os.fsencode(p), os.fsencode(t), None, ctypes.c_uint32(1 | 4))      # アクセス権とタグを引き継ぐ (COPYFILE_ACL | COPYFILE_XATTR)
    os.chmod(t, stat.S_IMODE(p.stat().st_mode))
    _renamex(t, p, 2)                                                   # RENAME_SWAP
    if t.read_bytes() == moto:
        return True
    while True:
        _renamex(t, p, 2)
        if t.stat().st_ino == w:                                        # 自分が入れた物が戻ってきた
            return False
        w = p.stat().st_ino                                             # 戻す間に、別の保存が入っていた。もう一度入れ替えて、そちらを残す


# ---------- 通信とプロセス ----------
def hitori_port(s: Any) -> None:
    """同じポートを、ほかのプログラムと二重に使わない。Mac は、同じアドレスなら初めから二重に使えない"""
    if not MAC:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)      # type: ignore[attr-defined]


def bridge() -> Path:
    """mycmux-bridge のスクリプト。この画面と一緒に置いた物があれば、それを使う (Mac の skill は古いことがある)。
    どちらも無い PC では、kinou/bridge に入れてある控えを使う (Claude の質問に答える手順だけが要る)"""
    l = [Path(__file__).resolve().parent.parent / "bridge", Path.home() / ".claude" / "skills" / "mycmux-bridge" / "scripts", Path(__file__).resolve().parent / "kinou" / "bridge"]
    return next((p for x in l if (p := x / "mycmux_bridge.py").is_file()), l[-1] / "mycmux_bridge.py")


def mycmux_cli(m: Any) -> Any:
    """mycmux に話しかけるモジュール。m = mycmux_bridge。Mac は、mycmux が自分で置いた物を使う。
    mycmux のソースが無い PC では、kinou/mycmux_kuchi に入れてある控えを使う"""
    p = Path.home() / ".mycmux" / "bin" / "mycmux_agent_cli.py"
    if not (MAC and p.is_file()):
        try:
            return m.load_agent_cli(m.resolve_repo())
        except m.BridgeError:
            p = Path(__file__).resolve().parent / "kinou" / "mycmux_kuchi" / "mycmux_agent_cli.py"
    sp = importlib.util.spec_from_file_location("mycmux_agent_cli_bridge", p)
    assert sp and sp.loader
    c = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(c)
    return c


def karuku() -> None:
    """ほかの作業のじゃまをしないように、優先度を下げる"""
    if MAC:
        os.nice(10)
    else:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)


def hitorijime(f: IO[str]) -> None:
    """ファイルをロックする。ほかがロックしていれば OSError"""
    if MAC:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)


def matte_iru(port: int) -> list[int]:
    """そのポートで待っているプロセスの番号"""
    if MAC:                                                             # Mac の psutil は、管理者でないと全体の接続を見られない
        o = subprocess.run(["/usr/sbin/lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, encoding="utf-8", timeout=20).stdout
        return [int(x) for x in o.split()]
    import psutil
    return [c.pid for c in psutil.net_connections("tcp") if c.status == psutil.CONN_LISTEN and c.laddr.port == port and c.pid]


