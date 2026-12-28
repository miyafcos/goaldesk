"""検査用の偽の Claude Code。画面・会話の記録・様子のファイルを、本物と同じ形で出す。AI にはつながない。Windows と Mac で動く。

  claude [--model M] [--effort E] [--resume 会話の番号] [-- 文]      名前を claude にした小さい実行ファイル (nise_claude.rs) が、これを呼ぶ

受け取った文の行で、する事を決める。どれも無ければ「受け取った: 文の 1 行目」と返す。
  RUN <番号>: <引数>    環境変数 GOALDESK_CLI のスクリプトを、その引数で動かし、終了コードと出力を、環境変数 NISE_DE のフォルダの <番号>.json に書く
  SLEEP: <秒>    その秒だけ作業する
  ASK            質問を開く
  KAKI: <文>     番が終わったあと、その文を入力欄に書きかけにする
「/exit」と、Mac では親のプロセスが SIGTERM で終わったときに、片付けて終わる。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

WIN = sys.platform == "win32"
IE, PID = Path.home() / ".claude", int(os.environ["NISE_PID"])
SEN = "─" * 60


def kagi() -> str:
    """打たれた字を 1 つ"""
    if WIN:
        import msvcrt
        c = msvcrt.getwch()
        return "" if c in "\x00\xe0" and msvcrt.getwch() else c
    return sys.stdin.read(1)


class Claude:
    def __init__(self, sid: str, mo: str, ef: str) -> None:
        self.sid, self.mo, self.ef, self.cwd = sid, mo or "claude-opus-5-6", ef or "high", os.getcwd()
        self.f = IE / "projects" / re.sub(r"[^A-Za-z0-9]", "-", self.cwd) / f"{sid}.jsonl"
        self.f.parent.mkdir(parents=True, exist_ok=True)
        (IE / "sessions").mkdir(parents=True, exist_ok=True)
        self.ran, self.l, self.toi, self.jou = "", ["✻ 偽の Claude"], False, threading.RLock()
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
            o |= {"effort": self.ef, "message": {"role": "assistant", "model": self.mo, "stop_reason": owari, "content": naka}}
        with open(self.f, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n")

    def egaku(self) -> None:
        with self.jou:
            w = "\n".join(self.l[-1].split("\n")[:12])
            hako = ["どちらにする？", "❯ 1. 甲", "  2. 乙", "Enter to select · Esc to cancel"] if self.toi else [SEN, "❯ " + self.ran.replace("\n", "\n  "), SEN, "  ? for shortcuts"]
            sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(["✻ 偽の Claude", "", *w.split("\n"), "", *"\n".join(hako).split("\n")]))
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
            elif x == "ASK":
                time.sleep(3)                    # 本物は、文が届いてから数秒考えて開く。すぐ開くと、送った側が入力欄を確かめる前に欄が消える
                self.kaku("assistant", [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex, "name": "AskUserQuestion", "input": {"questions": [{"question": "どちらにする？", "header": "選ぶ", "multiSelect": False, "options": [
                    {"label": "甲", "description": "はじめの物"}, {"label": "乙", "description": "次の物"}]}]}}], "tool_use")
                self.toi = True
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
                self.egaku()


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
