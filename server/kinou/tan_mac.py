"""Mac の、ウィンドウの無いターミナル。jimae.py が CLI 1 つにつき 1 つ起動する。GoalDesk のサーバーを止めても残り、CLI が終わると自分も終わる。

python tan_mac.py <ソケット> <列> <行> <フォルダ> <コマンド> [引数…]      始まると、CLI のプロセスの番号を 1 行で出す
ソケットには、1 回の接続で JSON を 1 行書き、JSON を 1 行受け取る
  {"k": "yomu"}                       → {"l": [行…], "retsu": 列, "kasoru": [行, 列], "nokori": まだ渡していない字の数}
  {"k": "utsu", "w": 字, "key": キー}  → {}
  {"k": "owari"}                      → {}      CLI を終わらせる
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import pty
import select
import signal
import socket
import struct
import sys
import termios
import time
from typing import Any

from tan_gamen import Gamen

KEY = {"enter": "\r", "esc": "\x1b", "tab": "\t", "space": " ", "backspace": "\x7f"}
YA = {"up": "A", "down": "B", "right": "C", "left": "D", "end": "F", "home": "H"}


def hajimeru(retsu: int, gyou: int, cwd: str, c: list[str]) -> tuple[int, int]:
    pid, fd = pty.fork()
    if pid:
        return pid, fd
    try:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", gyou, retsu, 0, 0))
        for s in (signal.SIGPIPE, signal.SIGHUP, signal.SIGINT):      # Python が変えた分を戻す。CLI に引き継がれる
            signal.signal(s, signal.SIG_DFL)
        os.chdir(cwd)
        os.execvpe(c[0], c, os.environ)
    finally:
        os._exit(127)


def kotae(o: dict[str, Any], g: Gamen, pid: int, okuru: bytearray) -> dict[str, Any]:
    if o["k"] == "utsu":
        k = str(o.get("key") or "")
        okuru += (str(o.get("w") or "") + (("\x1bO" if g.app else "\x1b[") + YA[k] if k in YA else KEY[k] if k else "")).encode()
    elif o["k"] == "owari":
        with contextlib.suppress(OSError):
            os.killpg(pid, signal.SIGHUP)
    else:
        return {"l": g.l(), "retsu": g.retsu, "kasoru": [g.y, g.x], "nokori": len(okuru)}
    return {}


def main() -> None:
    basho, retsu, gyou, cwd, *c = sys.argv[1:]
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    pid, fd = hajimeru(int(retsu), int(gyou), cwd, c)
    os.set_blocking(fd, False)
    g, okuru = Gamen(int(retsu), int(gyou)), bytearray()
    s = socket.socket(socket.AF_UNIX)
    os.umask(0o177)                                  # ソケットは、本人だけが使える
    s.bind(basho)
    s.listen(8)
    print(pid, flush=True)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    try:
        while True:
            r, w, _ = select.select([fd, s], [fd] if okuru else [], [], 1)
            if fd in r:
                try:
                    b = os.read(fd, 65536)
                except BlockingIOError:
                    b = None
                except OSError:                      # CLI が終わって、だれもこのターミナルを開いていない
                    break
                if b == b"":
                    break
                okuru += g.kuwaeru(b or b"")
            if fd in w:
                with contextlib.suppress(BlockingIOError):
                    del okuru[:os.write(fd, okuru[:1024])]
            if s in r:
                h = s.accept()[0]
                with h, contextlib.suppress(OSError, ValueError, KeyError):      # 書きかけでつながりが切れた頼みは捨てる
                    h.settimeout(3)
                    with h.makefile("rb") as f:
                        o = json.loads(f.readline())
                    h.sendall(json.dumps(kotae(o, g, pid, okuru), ensure_ascii=False).encode() + b"\n")
            if not r and os.waitpid(pid, os.WNOHANG)[0]:      # CLI は終わったが、裏に残した物がターミナルをつかんでいる
                return
        t = time.time()
        while not os.waitpid(pid, os.WNOHANG)[0]:
            if time.time() - t > 5:
                os.kill(pid, signal.SIGKILL)
            time.sleep(.1)
    finally:
        os.unlink(basho)


if __name__ == "__main__":
    main()
