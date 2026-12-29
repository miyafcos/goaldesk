"""検査用の偽の Claude Code。画面・会話の記録・様子のファイルを、本物と同じ形で出す。AI にはつながない。Windows と Mac で動く。

  claude [--model M] [--effort E] [--resume 会話の番号] [-- 文]      名前を claude にした小さい実行ファイル (nise_claude.rs) が、これを呼ぶ

受け取った文の行で、する事を決める。どれも無ければ「受け取った: 文の 1 行目」と返す。
  RUN <番号>: <引数>    環境変数 GOALDESK_CLI のスクリプトを、その引数で動かし、終了コードと出力を、環境変数 NISE_DE のフォルダの <番号>.json に書く
  SLEEP: <秒>    その秒だけ作業する
  ASK            質問を開く。ASKK なら、答えの欄に書きかけがある
  OSOI: <秒>     このあと「/exit」で終わるときに、その秒だけかかる (PC が混んでいるときの本物と同じに、様子のファイルを先に片付ける)
  KAKI: <文>     番が終わったあと、その文を入力欄に書きかけにする
  GAZOU          画像のファイルを開いた記録を書く
  ASSHUKU: <秒>  その秒だけ、圧縮中の表示を出す。記録は増えない
「/exit」と、Mac では親のプロセスが SIGTERM で終わったときに、片付けて終わる。
"""
from __future__ import annotations

import base64
import codecs
import datetime as dt
import json
import os
import queue
import re
import select
import shlex
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
import zlib
from collections import deque
from pathlib import Path
from typing import Any

WIN = sys.platform == "win32"
IE, PID = Path.home() / ".claude", int(os.environ["NISE_PID"])
SEN = "─" * 60


def png(yoko: int = 40, tate: int = 30) -> bytes:
    """検査用の画像 1 枚"""
    def kata(na: bytes, b: bytes) -> bytes:
        return struct.pack(">I", len(b)) + na + b + struct.pack(">I", zlib.crc32(na + b))
    return b"\x89PNG\r\n\x1a\n" + kata(b"IHDR", struct.pack(">IIBBBBB", yoko, tate, 8, 2, 0, 0, 0)) + kata(b"IDAT", zlib.compress(b"".join(b"\0" + os.urandom(yoko * 3) for _ in range(tate)))) + kata(b"IEND", b"")


def haba(w: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in w)


def oru(w: str, hiro: int) -> list[str]:
    """1 行を、画面の幅 hiro で折り返す"""
    r, n = [""], 0
    for c in w:
        k = haba(c)
        if n + k > hiro:
            r.append("")
            n = 0
        r[-1] += c
        n += k
    return r


def konsooru(byou: float | None) -> str | None:
    """Windows のコンソールに届いている打鍵の字を、まとめて受け取る。矢印などの、字の無いキーは捨てる。byou 秒のうちに何も届かなければ None"""
    import ctypes as C
    from ctypes import wintypes as W

    class Kiroku(C.Structure):                   # INPUT_RECORD。打鍵 (ru が 1) のとき
        _fields_ = [("ru", W.WORD), ("osu", W.BOOL), ("kai", W.WORD), ("vk", W.WORD), ("sc", W.WORD), ("ji", W.WCHAR), ("st", W.DWORD)]
    k = C.WinDLL("kernel32")
    k.GetStdHandle.restype = W.HANDLE
    h = W.HANDLE(k.GetStdHandle(-10))
    if k.WaitForSingleObject(h, 0xFFFFFFFF if byou is None else round(byou * 1000)):
        return None
    l, n = (Kiroku * 1024)(), W.DWORD()
    k.ReadConsoleInputW(h, l, 1024, C.byref(n))
    return "".join(x.ji for x in l[:n.value] if x.ru == 1 and x.osu and x.ji != "\0")


class Kagi:
    """打たれた字を 1 つずつ渡す。長い文の区切りに入る Delete (「\\x1b[3~」) のようなキーの合図は、本物と同じに、字として扱わない"""

    def __init__(self) -> None:
        self.l, self.d = deque[str](), codecs.getincrementaldecoder("utf-8")()

    def uketoru(self, byou: float | None) -> bool:
        """届いている分を、まとめて受け取る (本物と同じ)。byou 秒のうちに何も届かなければ False"""
        if WIN:
            w = konsooru(byou)
        else:
            w = self.d.decode(os.read(0, 65536)) if byou is None or select.select([0], [], [], byou)[0] else None
        self.l.extend(w or "")
        return w is not None

    def tsugi(self, byou: float | None = None) -> str:
        """次の 1 字。byou 秒のうちに来なければ空"""
        while not self.l:
            if not self.uketoru(byou):
                return ""
        return self.l.popleft()

    def aru(self) -> bool:
        """もう届いていて、まだ渡していない字があるか"""
        return bool(self.l) or self.uketoru(0) and bool(self.l)

    def __call__(self) -> str:
        c = self.tsugi()
        if c != "\x1b" or (c := self.tsugi(.05)) != "[":
            return c
        while (c := self.tsugi(.05)) and not "@" <= c <= "~":
            pass
        return ""


class Claude:
    def __init__(self, sid: str, mo: str, ef: str) -> None:
        self.sid, self.mo, self.ef, self.cwd = sid, mo or "claude-opus-5-6", ef or "high", os.getcwd()
        self.f = IE / "projects" / re.sub(r"[^A-Za-z0-9]", "-", self.cwd) / f"{sid}.jsonl"
        self.f.parent.mkdir(parents=True, exist_ok=True)
        (IE / "sessions").mkdir(parents=True, exist_ok=True)
        self.ran, self.l, self.toi, self.jou, self.osoi = "", ["✻ 偽の Claude"], "", threading.RLock(), 0.0
        self.machi: queue.Queue[str] = queue.Queue()

    def yousu(self, st: str) -> None:
        o = {"pid": PID, "sessionId": self.sid, "cwd": self.cwd, "kind": "interactive", "entrypoint": "cli", "status": st, "statusUpdatedAt": int(time.time() * 1000)}
        p = IE / "sessions" / f"{PID}.json"
        p.with_suffix(".tmp").write_text(json.dumps(o), encoding="utf-8")
        for _ in range(50):
            try:
                return os.replace(p.with_suffix(".tmp"), p)
            except PermissionError:              # サーバーが、ちょうど読んでいる
                time.sleep(.02)

    def kaku(self, ty: str, naka: Any, owari: str = "end_turn") -> None:
        t = dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        o: dict[str, Any] = {"type": ty, "cwd": self.cwd, "timestamp": t, "uuid": str(uuid.uuid4()), "sessionId": self.sid}
        if ty == "user":
            o |= {"origin": {"kind": "human"}, "message": {"role": "user", "content": naka}}
        else:
            ryou = {"input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 40000, "output_tokens": 100}      # 上限 40 万の 10%。claude-opus-5-6 なら、返事 1 つが 0.01 ドル
            o |= {"effort": self.ef, "message": {"id": "msg_" + uuid.uuid4().hex, "role": "assistant", "model": self.mo, "stop_reason": owari, "content": naka, "usage": ryou}}
        with open(self.f, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n")

    def hako(self) -> list[str]:
        """入力欄。本物と同じに、見せるのは画面の行数の半分 − 5 行 (少なくて 3) までで、隠れた行の数を上の線に出す"""
        retsu, gyou = os.get_terminal_size()
        l = [y for x in self.ran.split("\n") for y in oru(x, retsu - 3)]
        k = max(0, len(l) - max(3, gyou // 2 - 5))
        return [f"─── ↑ {k} more " + SEN if k else SEN, *(("  " if n or k else "❯ ") + x for n, x in enumerate(l[k:])), SEN, "  ? for shortcuts"]

    def egaku(self) -> None:
        with self.jou:
            hako = [SEN, "  Ask · 選ぶ", "", "  どちらにする？", f"  {'❯ ' if self.toi == 'ASK' else '  '}1. 甲", "       はじめの物", "    2. 乙", "       次の物", "    3. Type something else" if self.toi == "ASK" else "  ❯ 3. 甲を元にして、", "",
                    f"  ↑/↓ to navigate · enter to {'select' if self.toi == 'ASK' else 'submit · ctrl+g to edit in Notepad'} · esc to cancel"] if self.toi else self.hako()
            kasoru = "" if self.toi else f"\x1b[2A\x1b[{haba(hako[-3]) + 1}G"      # 本物と同じに、カーソルを入力欄の中に置く
            sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(["✻ 偽の Claude", "", *self.l[-1].split("\n")[:12], "", *hako]) + kasoru)
            sys.stdout.flush()

    def ban(self, w: str) -> None:
        """1 回ぶんの番"""
        self.yousu("busy")
        self.kaku("user", w)
        if m := re.match(r"Read '(.+?)' and follow the instructions in it\.$", w):
            w = Path(m[1]).read_text(encoding="utf-8")
        r = [f"受け取った: {next((x for x in w.split(chr(10)) if x.strip()), '')}"]
        for x in w.split("\n"):
            if m := re.match(r"SLEEP: ([\d.]+)", x):
                time.sleep(float(m[1]))
            elif m := re.match(r"RUN (\w+): (.+)", x):
                p = subprocess.run([os.environ["GOALDESK_PYTHON"], "-X", "utf8", os.environ["GOALDESK_CLI"], *shlex.split(m[2])], capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL)
                f = Path(os.environ["NISE_DE"]) / f"{m[1]}.json"
                f.with_suffix(".tmp").write_text(json.dumps([p.returncode, p.stdout, p.stderr]), encoding="utf-8")
                f.with_suffix(".tmp").replace(f)
                r = [f"終了コード {p.returncode}"]
            elif x == "GAZOU":
                i = "toolu_" + uuid.uuid4().hex
                self.kaku("assistant", [{"type": "tool_use", "id": i, "name": "Read", "input": {"file_path": f"{self.cwd}/e.png"}}], "tool_use")
                self.kaku("user", [{"type": "tool_result", "tool_use_id": i, "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(png()).decode()}}]}])
            elif m := re.match(r"ASSHUKU: ([\d.]+)", x):
                self.l.append(f"✻ Compacting conversation… ({m[1]}s)")
                self.egaku()
                time.sleep(float(m[1]))
            elif m := re.match(r"OSOI: ([\d.]+)", x):
                self.osoi = float(m[1])
            elif x in ("ASK", "ASKK"):
                time.sleep(3)                    # 本物は、文が届いてから数秒考えて開く。すぐ開くと、送った側が入力欄を確かめる前に欄が消える
                self.kaku("assistant", [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex, "name": "AskUserQuestion", "input": {"questions": [{"question": "どちらにする？", "header": "選ぶ", "multiSelect": False, "options": [
                    {"label": "甲", "description": "はじめの物"}, {"label": "乙", "description": "次の物"}]}]}}], "tool_use")
                self.toi = x
                self.yousu("waiting")
                return self.egaku()
        self.kaku("assistant", [{"type": "text", "text": "\n".join(r)}])
        self.l.append("⏺ " + r[0])
        if m := re.search(r"^KAKI: (.+)", w, re.M):
            self.ran = m[1]
        self.yousu("idle")
        self.egaku()

    def mawasu(self) -> None:
        while True:
            w = self.machi.get()
            try:
                self.ban(w)
            except Exception as e:  # noqa: BLE001  検査の側に、すぐ伝える
                self.kaku("assistant", [{"type": "text", "text": f"偽の Claude が落ちた: {e!r}"}])
                self.yousu("idle")

    def owaru(self) -> None:
        (IE / "sessions" / f"{PID}.json").unlink(missing_ok=True)
        time.sleep(self.osoi)
        os._exit(0)

    def oya(self) -> None:
        while os.getppid() == PID:
            time.sleep(.3)
        self.owaru()

    def main(self, w: str) -> None:
        self.yousu("idle")
        self.egaku()
        threading.Thread(target=self.mawasu, daemon=True).start()
        if not WIN:
            threading.Thread(target=self.oya, daemon=True).start()
        if w:
            self.machi.put(w)
        kagi, kaita = Kagi(), 0.0
        while True:
            c = kagi()
            with self.jou:
                if self.toi:
                    continue
                if c == "\r":
                    if self.ran.strip() == "/exit":
                        self.owaru()
                    if self.ran.strip():
                        self.machi.put(self.ran)
                    self.ran = ""
                elif c in ("\x7f", "\x08"):
                    self.ran = self.ran[:-1]
                elif c == "\n" or c >= " ":
                    self.ran += c
            if not kagi.aru() or time.monotonic() - kaita > .1:      # 本物と同じに、続けて届く字は 0.1 秒ごとにまとめて描く。1 字ごとに描くと、混んだ Windows で 40 行の文に 100 秒かかる。終わりにだけ描くと、画面が動かず、送る側がやめる
                self.egaku()
                kaita = time.monotonic()


def main() -> None:
    a, o, w = sys.argv[1:], {"--model": "", "--effort": "", "--resume": ""}, ""
    while a:
        x = a.pop(0)
        if x == "--":
            w = " ".join(a)
            break
        if x in o and a:
            o[x] = a.pop(0)
        elif not x.startswith("-"):
            w = x
    if WIN:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetConsoleMode(k.GetStdHandle(-11), 7)      # 色とカーソルの合図を使う
        k.SetConsoleMode(k.GetStdHandle(-10), 0x80)      # 1 字ずつ、そのまま受け取る
    else:
        import tty
        tty.setraw(0)
    Claude(o["--resume"] or str(uuid.uuid4()), o["--model"], o["--effort"]).main(w)


if __name__ == "__main__":
    main()
