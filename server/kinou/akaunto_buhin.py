"""アカウントの部品 (goaldesk-accounts) を起動して頼む。アカウントの一覧・切り替え・リセット券・ログインの追加は、すべてここを通る。mycmux には頼まない。

mycmux が動いている間は、同じログインのトークンを両方が更新しないように、部品に頼まない (部品の側も断る)。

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
import math
import os
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kishu
import soto as SO

NA = "goaldesk-accounts" if kishu.MAC else "goaldesk-accounts.exe"
MYCMUX_IRU = "goaldesk.error.mycmux_running"
KIDOU, HENJI, YASUMI = 15, 60, 300               # 起動を待つ秒・返事を待つ秒・起動できないときに、次に試すまでの秒の上限
KOUSHIN = 3 * 3600                               # 使っていないアカウントのログインは、枠を読んだときに更新される。画面を開かない日も切れないように、この間隔で読む
MACHI = 60                                       # 部品が「mycmux が動いている」と断ったときに、次に確かめるまでの秒
KIETA = 55                                       # mycmux が居なくなってから、部品に頼むまでの秒。mycmux の起動し直しの間に頼むと、同じトークンを両方が更新し、片方が使えなくなる
UTSUSU = 300                                     # mycmux が動いている間に、登録とログインの控えを取り直す間隔 (秒)
KYOUGOU = "mycmux が動いている間は、使用中のアカウントの枠だけを出す。アカウントの一覧と切り替えは、mycmux を閉じて 1 分ほどで使えるようになる"
TOJITA = "mycmux が閉じたばかりなので、使用中のアカウントの枠だけを出している。1 分ほどで、アカウントの一覧と切り替えが使えるようになる"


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
    """--own は GoalDesk の置き場。--shared は mycmux の置き場で、登録済みのアカウントがある間だけ、部品がその登録をそのまま使う。
    外すと、登録済みのアカウントを 1 つずつログインし直すことになる。別々に持つと、mycmux と行き来したときに、片方で更新したトークンがもう片方で使えなくなる"""
    p = doko()
    if not p:
        return []
    if kishu.MAC:
        d = Path.home() / "Library/Application Support"
        own, kyuu = d / "GoalDesk", d / "com.miyazaki.mycmux"
    elif "LOCALAPPDATA" in os.environ and "APPDATA" in os.environ:
        own, kyuu = Path(os.environ["LOCALAPPDATA"], "GoalDesk"), Path(os.environ["APPDATA"], "com.miyazaki.mycmux")
    else:
        return []
    return [str(p), "--own", str(own), "--shared", str(kyuu)]


class Buhin:
    def __init__(self, hiki: Callable[[], list[str]] = hikisuu) -> None:
        self.hiki = hiki
        self.jou, self.kaku = threading.Lock(), threading.Lock()      # 起動と終わり・標準入力
        self.p: subprocess.Popen[str] | None = None
        self.machi: dict[int, list[Any]] = {}     # 頼みの番号 → [Event, 返事]
        self.ban = itertools.count(1)
        self.tsugi, self.dame = 0.0, 0            # 次に起動してよい時刻・続けて起動できなかった数
        self.owari = threading.Event()
        self.inai = -math.inf                     # mycmux が居なくなったと分かった時刻。動いている間は inf、1 度も見ていなければ -inf
        self.riyuu = ""                           # 起動できなかった理由。画面には部品の返事をそのまま出さない
        self.kyouyuu = False                      # mycmux の登録をそのまま使っているか
        self.login: dict[str, tuple[str, dict[str, Any]]] = {}      # ログインの番号 → 終わりの知らせ
        self.touroku: Callable[[], None] = lambda: None      # ターミナルでのログインが、自動で登録された

    def _mycmux(self) -> bool:
        """mycmux が動いているか、閉じてから KIETA 秒たっていないか"""
        if SO.mycmux_iru():
            self.inai = math.inf
        elif self.inai == math.inf:
            self.inai = time.monotonic()
        return time.monotonic() - self.inai < KIETA

    def iru(self) -> bool:
        """頼めるか。動いていなければ起動し、使えるようになるまで待つ"""
        with self.jou:
            if self.owari.is_set():
                return False
            if self._mycmux():
                self.riyuu = MYCMUX_IRU
                return False
            if self.p and self.p.poll() is None:
                if self.riyuu == MYCMUX_IRU:
                    if time.monotonic() < self.tsugi:
                        return False
                    # 途中で競合したときも、ログイン中の部品は閉じない。排他が解けたかを読み取りだけで確かめる。
                    self.tsugi = time.monotonic() + MACHI
                    try:
                        self._koukan("account.list", {}, 5)
                    except (OSError, RuntimeError, ValueError):
                        return False
                    self.riyuu, self.tsugi = "", 0.0
                return True
            if time.monotonic() < self.tsugi:
                return False
            if not (c := self.hiki()):
                self.riyuu = "missing"
                return False
            self.riyuu = "starting"
            ok = self._kidou(c)
            self.dame = 0 if ok else min(self.dame + 1, 9)
            yasumi = MACHI if self.riyuu == MYCMUX_IRU else min(2 ** self.dame, YASUMI)
            self.tsugi = time.monotonic() + (5 if ok else yasumi)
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
        assert p.stdout
        with p.stdout, contextlib.suppress(OSError, ValueError):
            for w in p.stdout:
                try:
                    o = json.loads(w)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                if "event" in o:
                    x = o.get("payload")
                    self._shirase(str(o["event"]), x if isinstance(x, dict) else {}, tsuita, e2)
                elif m := machi.pop(o.get("id"), None):
                    m[1] = o
                    m[0].set()
        p.wait()
        with self.kaku, contextlib.suppress(OSError, ValueError):
            if p.stdin:
                p.stdin.close()
        e2.set()
        for n in list(machi):                    # 答える前に終わった。期限切れで呼び出し側が先に取り除くこともある。
            if m := machi.pop(n, None):
                m[0].set()

    def _shirase(self, na: str, x: dict[str, Any], tsuita: list[bool], e2: threading.Event) -> None:
        if na in ("ready", "failed"):
            self.kyouyuu = x.get("shared") is True
            ok = na == "ready" and type(x.get("shared")) is bool      # 知らない返事をする部品には、頼まない
            self.riyuu = "" if ok else str(x.get("error") or "not_ready")
            tsuita.append(ok)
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
        try:
            return self._koukan(cmd, args, byou)
        except RuntimeError as e:
            if str(e) == MYCMUX_IRU:
                with self.jou:
                    self.riyuu = MYCMUX_IRU
                    self.tsugi = time.monotonic() + MACHI
            raise

    def _koukan(self, cmd: str, args: dict[str, Any], byou: float) -> dict[str, Any]:
        n, m = next(self.ban), [threading.Event(), None]
        with self.kaku:
            p, machi = self.p, self.machi
            if self.owari.is_set() or not p or not p.stdin:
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
        self.owari.set()
        with self.jou, self.kaku:
            p, self.p = self.p, None
            if p and p.stdin:
                with contextlib.suppress(OSError):
                    p.stdin.close()

    def naze(self) -> str:
        """一覧が出せないときは、部品からのエラーの詳細を出さずに伝える。"""
        if self.riyuu == MYCMUX_IRU:
            return TOJITA if 0 <= time.monotonic() - self.inai < KIETA else KYOUGOU
        if self.riyuu == "goaldesk.error.already_running":
            return "前の GoalDesk の処理が終わるまで、切り替えを保留中"
        if "the account list" in self.riyuu:
            return "アカウントの一覧を読み込めない。保存先の空きと権限を確かめる"
        if self.riyuu == "missing":
            return "アカウント管理機能が見つからない。GoalDesk のインストールを確かめる"
        if self.riyuu:
            return "アカウントの一覧を取得できない。しばらくしてから自動で再確認する"
        return ""

    def utsusu(self) -> None:
        """登録とログインを、GoalDesk の置き場にも控える。mycmux をデータごと消した後も、続きから使えるように。mycmux の置き場は読むだけなので、mycmux が動いていてもよい"""
        if c := self.hiki():
            n = subprocess.DEVNULL
            subprocess.run([*c, "--copy"], cwd=Path.home(), stdin=n, stdout=n, stderr=n, creationflags=kishu.URA, timeout=60, check=False)

    def mawaru(self) -> None:
        """画面を閉じていても、公式 CLI のログインを登録し、使っていないログインも更新する。mycmux が動いている間は、控えだけを取る"""
        yonda, utsushita = 0.0, -math.inf
        while not self.owari.wait(60):
            with contextlib.suppress(OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                if self.iru():
                    if not yonda or time.monotonic() - yonda > KOUSHIN:
                        yonda = time.monotonic()
                        self.tanomu("account.usage", {}, 120)
                elif self.inai == math.inf and time.monotonic() - utsushita > UTSUSU:
                    utsushita = time.monotonic()
                    self.utsusu()
