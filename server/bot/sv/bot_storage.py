"""One installed local capacity manager; never accepts paths or commands from the UI."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import threading
import time
import uuid


def _plain(path: Path, directory: bool = False, *, system_binary: bool = False) -> bool:
    try:
        info = path.lstat()
        return (not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
                     and (system_binary or info.st_nlink == 1)) and path.resolve() == path)
    except (RuntimeError, OSError):
        return False


class Storage:
    """Keep scheduled work independent of the page and of AI jobs."""
    def __init__(self, data: Path):
        self.root = Path.home() / "storage-bot"
        self.pause = self.root / "state" / "PAUSE"
        self.shell = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.python = Path(sys.executable).with_name("python.exe")
        self.task = self.root / "goaldesk_task.ps1"
        self.info = self.root / "goaldesk_info.py"
        self.available = (os.name == "nt" and data.resolve() == Path(__file__).resolve().parents[1] / "data"
                          and self._installed())
        self._lock = threading.RLock()
        self._view: dict = {}
        self._busy = ""
        self._notice = ""
        self._at = -1000.0
        self._task_at = -1000.0
        self._task: dict = {}

    def _installed(self) -> bool:
        return (_plain(self.root, True) and _plain(self.pause.parent, True)
                and all(_plain(p) for p in (self.task, self.info, self.python))
                # Windows also links its own PowerShell binary from the component store.
                and _plain(self.shell, system_binary=True))

    def _read(self, args: list[str]) -> dict:
        if not self._installed():
            raise ValueError
        p = subprocess.run(args, cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=45, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        obj = json.loads(p.stdout.decode("utf-8-sig"))
        if not isinstance(obj, dict):
            raise ValueError
        return obj

    def _scheduler(self, run=False) -> dict:
        value = self._read([str(self.shell), "-NoLogo", "-NonInteractive",
                            "-File", str(self.task), "-Action", "run" if run else "status"])
        if not all(type(value[k]) is bool for k in ("enabled", "running", "logon", "started")):
            raise ValueError
        return {k: value[k] for k in ("enabled", "running", "logon", "started", "last", "next",
                                      "interval", "last_result")}

    def _refresh(self, action: str) -> None:
        try:
            start = action in ("run", "resume")
            if start or time.monotonic() - self._task_at >= 24 or not self._task:
                task = self._scheduler(start)
                with self._lock:
                    self._task, self._task_at = task, time.monotonic()
            info = self._read([str(self.python), "-B", "-I", "-X", "utf8", str(self.info)])
            with self._lock:
                self._view = {k: info[k] for k in ("updated", "space", "rules", "files", "bytes",
                                                   "parts", "pending", "active", "recent", "issues")}
                self._view["task"] = dict(self._task)
                self._view["paused"] = self.pause.exists()
                self._view["stale"] = False
                if start:
                    self._notice = "起動を依頼しました" if self._task["started"] else "すでに処理中です"
        except Exception:
            with self._lock:
                self._view["stale"] = True
                self._task_at = -1000.0
                self._notice = ("起動を確認できません。タスクの状態を確認してください" if action != "status"
                                else "状態を取得できません。しばらくしてから再度確認してください")
        finally:
            with self._lock:
                self._busy = ""
                self._at = time.monotonic()

    def _queue(self, action: str) -> None:
        self._busy = action
        self._notice = ""
        threading.Thread(target=self._refresh, args=(action,), name="bot-storage", daemon=True).start()

    def _reply(self) -> dict:
        return {**deepcopy(self._view), "busy": self._busy, "notice": self._notice,
                "paused": self.pause.exists()}

    def view(self) -> dict:
        if not self.available:
            raise KeyError("storage")
        with self._lock:
            if not self._busy and time.monotonic() - self._at > 10:
                self._queue("status")
            return self._reply()

    def control(self, action: str) -> dict:
        if not self.available or action not in ("pause", "resume", "run"):
            raise ValueError("この操作は使えません")
        with self._lock:
            if self._busy in ("run", "resume"):
                raise ValueError("起動を確認しています")
            if not self._installed():
                raise ValueError("容量整理の設定を確認できません")
            try:
                marker = self.pause
                if action == "pause":
                    if not os.path.lexists(marker):
                        with marker.open("xb"):
                            pass
                    if not _plain(marker):
                        raise ValueError("停止の指定を確認できません")
                    self._notice = "停止を受け付けました。処理中の分は次の確認時に止まります"
                    self._task_at = -1000.0
                else:
                    if self._busy:
                        raise ValueError("状態を確認しています。確認後にもう一度押してください")
                    if self._view.get("stale") or not self._task.get("enabled"):
                        raise ValueError("タスクが有効か確認してください")
                    if action == "resume":
                        if not _plain(marker) or marker.stat().st_size != 0:
                            raise ValueError("一時停止の指定が変わっています。状態を更新してください")
                        marker.rename(marker.with_name("PAUSE.off-" + uuid.uuid4().hex))
                    elif os.path.lexists(marker) or self._task.get("running"):
                        raise ValueError("一時停止中または処理中です。状態を更新してください")
                    self._queue(action)
            except OSError:
                raise ValueError("一時停止の状態を変更できませんでした") from None
            return {"paused": self.pause.exists(), "busy": self._busy, "notice": self._notice}
