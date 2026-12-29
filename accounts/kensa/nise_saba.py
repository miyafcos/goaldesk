"""アカウントの部品の検査に使う、偽の Anthropic・OpenAI・xAI。127.0.0.1:18990 でだけ動く。

トークンの字は「種類-アカウント-番号」(例 a-hana-3)。更新すると番号が 1 つ増え、前の更新用トークンは使えなくなる (本物と同じ)。
"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

PORT = 18990
SAKI = "2099-01-01T00:00:00Z"


class Nise:
    """アカウントごとの様子と、来た要求の記録"""

    def __init__(self) -> None:
        self.jou = threading.RLock()
        self.ban: dict[str, int] = defaultdict(lambda: 1)     # いま使える更新用トークンの番号
        self.pct: dict[str, float] = {}
        self.ken: dict[str, int] = defaultdict(int)
        self.kotowaru: set[str] = set()                       # 更新を断るアカウント
        self.osoi: dict[str, float] = {}                      # 更新の返事を遅らせる秒
        self.osoi_get: dict[str, float] = {}                  # 読み取りの返事を遅らせる秒
        self.mukou: set[str] = set()                          # 期限の切れたトークン (401 を返す)
        self.kita: list[tuple[str, str, str]] = []            # (どこへ, だれのトークンで, 結果)
        self.todoita: list[str] = []                          # 返事を待たせている頼みの名前

    def shirusu(self, doko: str, dare: str, kekka: str) -> None:
        with self.jou:
            self.kita.append((doko, dare, kekka))

    def matasu(self, na: str, byou: float) -> None:
        with self.jou:
            self.todoita.append(na)
        time.sleep(byou)

    def matsu(self, *na: str) -> None:
        """na のどれかの、返事を待たせている頼みが届くまで待つ。場面は並べて流すので、ほかの場面の分は残す"""
        t = time.monotonic()
        while time.monotonic() - t < 20 and not set(na) & set(self.todoita):
            time.sleep(.02)
        with self.jou:
            self.todoita = [x for x in self.todoita if x not in na]

    def dasu(self, doko: str) -> list[tuple[str, str, str]]:
        with self.jou:
            return [x for x in self.kita if x[0] == doko]


N = Nise()


def dare(token: str) -> str:
    """a-hana-3 → hana。Codex は JWT なので、中の番号から取る"""
    if token.count(".") == 2:
        import base64
        naka = token.split(".")[1]
        o = json.loads(base64.urlsafe_b64decode(naka + "=" * (-len(naka) % 4)))
        return o["https://api.openai.com/auth"]["chatgpt_account_id"]
    return token.split("-")[1] if token.count("-") == 2 else ""


def jwt(na: str, ban: int, kireru: int, kaisha: str = "") -> str:
    import base64

    def b(o: Any) -> str:
        return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    return ".".join([b({"alg": "none"}), b({"email": f"{na}@example.test", "exp": kireru, "ban": ban,
                                            "https://api.openai.com/auth": {"chatgpt_account_id": kaisha or na, "chatgpt_plan_type": "pro"}}), "x"])


class Uke(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: Any) -> None:
        pass

    def kaesu(self, code: int, o: Any) -> None:
        b = json.dumps(o).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def nakami(self) -> dict[str, Any]:
        b = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if b.startswith("{"):
            return json.loads(b)
        from urllib.parse import parse_qsl
        return dict(parse_qsl(b))

    def token(self) -> str:
        return (self.headers.get("Authorization") or "").removeprefix("Bearer ")

    def do_GET(self) -> None:
        p, t = self.path.split("?")[0].strip("/"), self.token()
        d = dare(t)
        if d in N.osoi_get:
            N.matasu(d, N.osoi_get[d])
        if t in N.mukou:
            N.shirusu("401", t, p)
            return self.kaesu(401, {"error": {"type": "authentication_error", "message": "expired"}})
        if p == "api.anthropic.com/api/oauth/profile":
            N.shirusu("profile", t, "ok")
            return self.kaesu(200, {"account": {"uuid": d, "email": f"{d}@example.test"}, "organization": {"uuid": f"org-{d}"}})
        if p == "api.anthropic.com/api/oauth/usage":
            N.shirusu("usage", t, "ok")
            n = N.ken[d]
            ken = {"eligible": True, "at_limit": False, "next_grant_id": "grant-1", "grants": [
                {"id": "grant-1", "resets_left": n, "usable_now": n > 0, "use_requires_limit": False, "ends_at": SAKI, "clears": ["five_hour", "seven_day"]}]} if n else {"eligible": False, "grants": []}
            return self.kaesu(200, {"five_hour": {"utilization": N.pct.get(d, 10), "resets_at": SAKI}, "seven_day": {"utilization": 20, "resets_at": SAKI}, "cedar_ember": ken})
        if p == "chatgpt.com/backend-api/wham/usage":
            N.shirusu("codex_usage", d, "ok")
            return self.kaesu(200, {"plan_type": "pro", "rate_limit": {"primary_window": {"used_percent": 30, "limit_window_seconds": 18000, "reset_at": 4070908800},
                                    "secondary_window": {"used_percent": 40, "limit_window_seconds": 604800, "reset_at": 4070908800}}, "rate_limit_reset_credits": {"available_count": N.ken[d]}})
        if p == "chatgpt.com/backend-api/wham/rate-limit-reset-credits":
            return self.kaesu(200, {"credits": [{"id": "c1", "status": "available", "title": "x", "expires_at": SAKI, "granted_at": "2026-01-01T00:00:00Z"}] * min(N.ken[d], 1)})
        if p == "cli-chat-proxy.grok.com/v1/billing":
            N.shirusu("grok_usage", t, "ok")
            return self.kaesu(200, {"config": {"creditUsagePercent": 55.0, "currentPeriod": {"end": SAKI}}})
        N.shirusu("404", self.path, "")
        self.kaesu(404, {"error": "not_found"})

    def do_POST(self) -> None:
        p, o = self.path.split("?")[0].strip("/"), self.nakami()
        if p in ("platform.claude.com/v1/oauth/token", "auth.openai.com/oauth/token", "auth.x.ai/oauth2/token"):
            r = str(o.get("refresh_token") or "")
            _, na, ban = (r.split("-") + ["", "", ""])[:3]
            if na in N.osoi:
                N.matasu(na, N.osoi[na])
            with N.jou:
                if na in N.kotowaru or ban != str(N.ban[na]):
                    N.shirusu("refresh", r, "invalid_grant")
                    return self.kaesu(400, {"error": "invalid_grant"})
                N.ban[na] += 1
                n = N.ban[na]
            N.shirusu("refresh", r, "ok")
            saki = int(time.time()) + 28800
            return self.kaesu(200, {"access_token": f"a-{na}-{n}" if "claude" in p else jwt(na, n, saki), "refresh_token": f"r-{na}-{n}", "expires_in": 28800,
                                    "refresh_token_expires_in": 2592000, **({"id_token": jwt(na, n, saki)} if "openai" in p else {})})
        if p.startswith("api.anthropic.com/api/organizations/") and p.endswith("/reset_rate_limits") or p == "chatgpt.com/backend-api/wham/rate-limit-reset-credits/consume":
            d = dare(self.token())
            with N.jou:
                aru = N.ken[d] > 0
                N.ken[d] -= aru
            N.shirusu("ken", d, "reset" if aru else "nai")
            if "chatgpt" in p:
                return self.kaesu(200, {"code": "reset" if aru else "no_credit"})
            return self.kaesu(200, {"result": "reset" if aru else "ineligible", "resets_left": N.ken[d], "weekly_resets_at": SAKI})
        N.shirusu("404", self.path, "")
        self.kaesu(404, {"error": "not_found"})


class Saba(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        """同じポートを、もう 1 つの検査と分け合わない。Windows は、断らないと 2 つ目もつながり、要求が混ざる"""
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, *_: Any) -> None:
        """部品が終わると、つないだままの通信が切れる。それは失敗ではないので出さない"""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(*_)


def hajimeru(byou: float = 180) -> ThreadingHTTPServer:
    """ほかの検査がポートを使っていれば、終わるのを待つ"""
    t = time.monotonic()
    while True:
        try:
            s = Saba(("127.0.0.1", PORT), Uke)
            break
        except OSError:
            if time.monotonic() - t > byou:
                raise
            time.sleep(1)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s
