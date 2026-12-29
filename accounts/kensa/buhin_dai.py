"""部品の通しの検査 (tooshi.py・nakusanai.py) が使う土台。部品を動かして頼む所と、偽のログインを作る所。"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nise_saba import jwt

NE = Path(__file__).resolve().parent.parent
EXE = NE / "target" / "kensa" / "debug" / ("goaldesk-accounts.exe" if os.name == "nt" else "goaldesk-accounts")
ISSUER = "https://auth.x.ai"
UGOITEIRU = "mycmux_ga_ugoiteiru"                # 偽のホームにこのファイルがあると、部品は「mycmux が動いている」と見る (src/gate.rs)
KEKKA: list[tuple[str, str, bool, str]] = []


def miru(ban: str, nani: str, ok: Any, sonota: Any = "") -> None:
    KEKKA.append((ban, nani, bool(ok), "" if ok else str(sonota)[:400]))


class Buhin:
    """部品のプロセス 1 つ"""

    def __init__(self, ie: Path, own: Path, shared: Path | None = None) -> None:
        a = [str(EXE), "--home", str(ie), "--own", str(own)] + (["--shared", str(shared)] if shared else [])
        self.p = subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
        self.jou = threading.Condition()
        self.henji: dict[int, dict[str, Any]] = {}
        self.shirase: list[dict[str, Any]] = []
        self.owari = False
        self.ban = 0
        threading.Thread(target=self._yomu, daemon=True).start()

    def _yomu(self) -> None:
        assert self.p.stdout
        for w in self.p.stdout:
            o = json.loads(w)
            with self.jou:
                if "event" in o:
                    self.shirase.append(o)
                else:
                    self.henji[o["id"]] = o
                self.jou.notify_all()
        with self.jou:
            self.owari = True
            self.jou.notify_all()

    def okuru(self, cmd: str, **args: Any) -> int:
        """頼むだけ。答えは uketoru で受け取る"""
        assert self.p.stdin
        self.ban += 1
        self.p.stdin.write(json.dumps({"id": self.ban, "cmd": cmd, "args": args}) + "\n")
        self.p.stdin.flush()
        return self.ban

    def uketoru(self, ban: int) -> Any:
        """答え。失敗は {"dame": 名前}"""
        with self.jou:
            if not self.jou.wait_for(lambda: ban in self.henji or self.owari, 60) or ban not in self.henji:
                return {"dame": "答えが来ない"}
            o = self.henji.pop(ban)
        return o["result"] if o["ok"] else {"dame": o["error"]}

    def tanomu(self, cmd: str, **args: Any) -> Any:
        return self.uketoru(self.okuru(cmd, **args))

    def matsu(self, na: str, byou: float = 15) -> dict[str, Any]:
        """知らせ na が来るまで待つ"""
        def aru() -> dict[str, Any] | None:
            return next((x for x in self.shirase if x["event"].endswith(na)), None)
        with self.jou:
            self.jou.wait_for(lambda: aru() is not None or self.owari, byou)
            x = aru()
            if x:
                self.shirase.remove(x)
            return x["payload"] if x else {}

    def shimeru(self, byou: float = 40) -> int | None:
        assert self.p.stdin
        with contextlib.suppress(OSError):       # もう自分で終わっている
            self.p.stdin.close()
        try:
            return self.p.wait(byou)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return None


def ms(byou: float) -> int:
    return int((time.time() + byou) * 1000)


def kaku(p: Path, o: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o), encoding="utf-8")


def yomu(p: Path) -> dict[str, Any]:
    return dict(json.loads(p.read_text(encoding="utf-8"))) if p.is_file() else {}


def login(ai: str, doko: Path, na: str, ban: int = 1, nokori: float = 28800, owari: float = 2592000) -> None:
    """CLI がログインを終えたとき (トークンを更新したとき) と同じファイルを doko に作る。トークンは偽の字。nokori = アクセス用、owari = ログインそのものの残りの秒"""
    kireru = int(time.time() + nokori)
    if ai == "claude":
        p = doko / ".credentials.json"
        kaku(p, {**yomu(p), "claudeAiOauth": {"accessToken": f"a-{na}-{ban}", "refreshToken": f"r-{na}-{ban}", "expiresAt": ms(nokori),
                                              "refreshTokenExpiresAt": ms(owari), "subscriptionType": "max", "scopes": ["user:inference"]}})
        moto = doko / ".claude.json" if doko.name != ".claude" else doko.parent / ".claude.json"
        kaku(moto, {**yomu(moto), "oauthAccount": {"accountUuid": na, "emailAddress": f"{na}@example.test", "organizationName": "Kensa"}})
    elif ai == "codex":
        kaku(doko / "auth.json", {"auth_mode": "chatgpt", "tokens": {"access_token": jwt(na, ban, kireru), "id_token": jwt(na, ban, kireru),
                                                                  "refresh_token": f"r-{na}-{ban}", "account_id": na}, "last_refresh": "2026-12-01T00:00:00Z"})
    else:
        t = time.gmtime(time.time() + nokori)
        kaku(doko / "auth.json", {f"{ISSUER}::cli": {"user_id": na, "email": f"{na}@example.test", "auth_mode": "oidc", "oidc_issuer": ISSUER, "oidc_client_id": "cli",
                                                    "key": jwt(na, ban, kireru), "refresh_token": f"r-{na}-{ban}", "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", t)}})


def tsuika(b: Buhin, ai: str, na: str, nokori: float = 28800, ban: int = 1, owari: float = 2592000, **args: Any) -> dict[str, Any]:
    """画面の「アカウントを追加」と同じ流れ。登録された中身を返す"""
    o = b.tanomu("account.login_begin", provider=ai, **args)
    if "dame" in o:
        return dict(o)
    login(ai, Path(next(iter(o["env"].values()))), na, ban, nokori, owari)
    return b.matsu("cli-login-completed")


def gyou(o: dict[str, Any], na: str) -> dict[str, Any]:
    """枠の答えから、アカウント na の行"""
    return next((r for r in o.get("accounts", []) if (r["email"] or "").startswith(na + "@")), {})


def ie(ba: Path) -> Path:
    """Claude Code を入れただけで、まだログインしていない PC"""
    h = ba / "home"
    kaku(h / ".claude.json", {"theme": "dark", "numStartups": 3})
    return h


def koushin_token(p: Path) -> str:
    """ログインのファイルか控えに入っている、更新用トークン"""
    o = yomu(p)
    for k in ("credentials_text", "auth_text"):
        if k in o:
            o = json.loads(o[k])
    return str((o.get("claudeAiOauth") or {}).get("refreshToken") or (o.get("tokens") or {}).get("refresh_token") or "")


@contextlib.contextmanager
def tsukamu(p: Path) -> Iterator[None]:
    """ほかのプログラムが p をつかんでいて、読めるが、入れ替えられない"""
    if os.name == "nt":
        with p.open("rb"):                       # 削除の共有を許さずに開く
            yield
        return
    mae = p.parent.stat().st_mode
    p.parent.chmod(0o500)
    try:
        yield
    finally:
        p.parent.chmod(mae)
