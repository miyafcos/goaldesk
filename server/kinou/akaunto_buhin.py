"""アカウントの部品 (goaldesk-accounts) を起動して頼む。mycmux が動いていない間、アカウントの一覧・切り替え・リセット券・ログインの追加を受け持つ。

標準入出力で、1 行 1 件の JSON をやり取りする。
  頼み   {"id": 1, "cmd": "account.usage", "args": {…}}
  返事   {"id": 1, "ok": true, "result": {…}} か {"id": 1, "ok": false, "error": "…"}
  知らせ {"event": "ready", "payload": {…}}
標準入力を閉じると、部品は途中の仕事を済ませてから自分で終わる。プロセスを終了させない (トークンを更新している途中で切ると、ログインし直しになる)。
"""
from __future__ import annotations

import contextlib
import itertools
import json
import os
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kishu

NA = "goaldesk-accounts" if kishu.MAC else "goaldesk-accounts.exe"
MYCMUX_IRU = "goaldesk.error.mycmux_running"
KIDOU, HENJI, YASUMI = 15, 60, 300               # 起動を待つ秒・返事を待つ秒・起動できないときに、次に試すまでの秒の上限
KOUSHIN = 3 * 3600                               # 使っていないアカウントのログインは、枠を読んだときに更新される。画面を開かない日も切れないように、この間隔で読む


class Okurenai(ConnectionError):
    """部品に渡す前に止まった。頼みは動いていない"""


def doko() -> Path | None:
    """部品の置き場。GoalDesk のアプリが起動したサーバーには、アプリが環境変数で渡す"""
    l = [os.environ.get("GOALDESK_AKAUNTO", "")]
    if kishu.MAC:
        l += [str(d / "GoalDesk.app/Contents/MacOS" / NA) for d in (Path("/Applications"), Path.home() / "Applications")]
    elif d := os.environ.get("LOCALAPPDATA"):
        l.append(str(Path(d, "Programs", "GoalDesk", NA)))
    return next((Path(x) for x in l if x and Path(x).is_file()), None)


def hikisuu() -> list[str]:
    """本物の起動の引数。--own は GoalDesk の置き場、--shared は mycmux の置き場 (登録済みのアカウントを引き継ぐ)"""
    p = doko()
    if not p:
        return []
    if kishu.MAC:
        d = Path.home() / "Library/Application Support"
        own, shared = d / "GoalDesk", d / "com.miyazaki.mycmux"
    else:
        own, shared = Path(os.environ["LOCALAPPDATA"], "GoalDesk"), Path(os.environ["APPDATA"], "com.miyazaki.mycmux")
    return [str(p), "--own", str(own), "--shared", str(shared)]


class Buhin:
    def __init__(self, hiki: Callable[[], list[str]] = hikisuu) -> None:
        self.hiki = hiki
        self.jou, self.kaku = threading.Lock(), threading.Lock()      # 起動と終わり・標準入力
        self.p: subprocess.Popen[str] | None = None
        self.machi: dict[int, list[Any]] = {}     # 頼みの番号 → [Event, 返事]
        self.ban = itertools.count(1)
        self.tsugi, self.dame = 0.0, 0            # 次に起動してよい時刻・続けて起動できなかった数
        self.kyouyuu = False                      # mycmux の登録をそのまま使っているか
        self.login: dict[str, tuple[str, dict[str, Any]]] = {}      # ログインの番号 → 終わりの知らせ
        self.touroku: Callable[[], None] = lambda: None      # ターミナルでのログインが、自動で登録された

    def iru(self) -> bool:
        """頼めるか。動いていなければ起動し、使えるようになるまで待つ"""
        with self.jou:
            if self.p and self.p.poll() is None:
                return True
            if time.monotonic() < self.tsugi or not (c := self.hiki()):
                return False
            ok = self._kidou(c)
            self.dame = 0 if ok else self.dame + 1
            self.tsugi = time.monotonic() + (5 if ok else min(2 ** self.dame, YASUMI))      # 前の部品が、仕事を済ませて終わるまで最大 60 秒ある
            return ok

    def _kidou(self, c: list[str]) -> bool:
        d: dict[str, Any] = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL, "encoding": "utf-8", "cwd": str(Path.home())}
        try:
            try:
                p = subprocess.Popen(c, creationflags=kishu.URA | (0 if kishu.MAC else 0x01000000), **d)      # CREATE_BREAKAWAY_FROM_JOB。サーバーごと切られて、更新の途中で止まるのを防ぐ
            except PermissionError:               # 抜けられないジョブの中
                p = subprocess.Popen(c, creationflags=kishu.URA, **d)
        except OSError as e:
            print("アカウントの部品を起動できない", type(e).__name__, flush=True)
            return False
        machi: dict[int, list[Any]] = {}
        tsuita: list[bool] = []
        e2 = threading.Event()
        threading.Thread(target=self._yomu, args=(p, machi, tsuita, e2), daemon=True).start()
        if e2.wait(KIDOU) and tsuita == [True]:
            self.p, self.machi = p, machi
            return True
        with contextlib.suppress(OSError):
            p.stdin.close()                       # type: ignore[union-attr]
        return False

    def _yomu(self, p: subprocess.Popen[str], machi: dict[int, list[Any]], tsuita: list[bool], e2: threading.Event) -> None:
        with contextlib.suppress(OSError, ValueError):
            for w in p.stdout or ():
                try:
                    o = json.loads(w)
                except ValueError:
                    continue
                if "event" in o:
                    self._shirase(str(o["event"]), o.get("payload") or {}, tsuita, e2)
                elif m := machi.pop(o.get("id"), None):
                    m[1] = o
                    m[0].set()
        p.wait()
        e2.set()
        while machi:                              # 答える前に終わった
            machi.popitem()[1][0].set()

    def _shirase(self, na: str, x: dict[str, Any], tsuita: list[bool], e2: threading.Event) -> None:
        if na in ("ready", "failed"):
            self.kyouyuu = bool(x.get("shared"))
            if na == "failed" and x.get("error") != MYCMUX_IRU:
                print("アカウントの部品が始まらない", str(x.get("error"))[:100], flush=True)
            tsuita.append(na == "ready")
            e2.set()
        elif na == "registered":
            self.touroku()
        elif x.get("login_id"):
            self.login[str(x["login_id"])] = (na.rpartition("cli-login-")[2], x)
            while len(self.login) > 32:
                self.login.pop(next(iter(self.login)))

    def tanomu(self, cmd: str, args: dict[str, Any], byou: float = HENJI) -> dict[str, Any]:
        """答え。断られたら RuntimeError(名前)、間に合わなければ TimeoutError、途中で止まれば ConnectionError"""
        if not self.iru():
            raise Okurenai
        n, m = next(self.ban), [threading.Event(), None]
        with self.kaku:
            p, machi = self.p, self.machi
            if not p or not p.stdin:
                raise Okurenai
            machi[n] = m
            try:
                p.stdin.write(json.dumps({"id": n, "cmd": cmd, "args": args}, ensure_ascii=False) + "\n")
                p.stdin.flush()
            except (OSError, ValueError):
                machi.pop(n, None)
                raise ConnectionError from None
        if p.poll() is not None:                  # 渡すのと同時に終わった
            machi.pop(n, None)
            m[0].set()
        if not m[0].wait(byou):
            machi.pop(n, None)
            raise TimeoutError
        o: Any = m[1]
        if o is None:
            raise ConnectionError
        if not o.get("ok"):
            raise RuntimeError(str(o.get("error") or ""))
        return dict(o.get("result") or {})

    def tomeru(self) -> None:
        """標準入力を閉じる。部品は、途中の仕事を済ませてから自分で終わる"""
        with self.jou, self.kaku:
            p, self.p = self.p, None
            if p and p.stdin:
                with contextlib.suppress(OSError):
                    p.stdin.close()

    def mawaru(self, mycmux: Callable[[], bool]) -> None:
        """画面を開いていない間も動かし続ける。ターミナルでのログインの登録と、使っていないログインの更新のため"""
        yonda, inai = 0.0, 0
        while True:
            time.sleep(60)
            with contextlib.suppress(Exception):
                if mycmux():
                    inai = 0
                    self.tomeru()
                    continue
                inai += 1                         # mycmux の起動し直しの間に始めないように、2 回続けて居ないときだけ
                if inai >= 2 and self.iru() and (not yonda or time.monotonic() - yonda > KOUSHIN):
                    yonda = time.monotonic()
                    self.tanomu("account.usage", {}, 120)
