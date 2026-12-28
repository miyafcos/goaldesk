"""bot を動かすサーバー。GoalDesk (../haishin.py) が、bot の画面の頼みをここへ取り次ぐ。

bot_sv.py [--port 8975] [--saki GoalDesk のポート] [--data data] [--jidou-nashi]
GoalDesk とは別のプロセスにしてある。GoalDesk を起動し直しても、動いている bot は止まらない。
この PC の中 (127.0.0.1) だけで待ち、GoalDesk の合い言葉が付いた頼みだけを受ける。端末の確かめは GoalDesk がする。
起動と停止は bot_kidou.py。
"""
from __future__ import annotations

import argparse
import http.client
import json
import logging
import re
import secrets
import socket
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
JSON = "application/json; charset=utf-8"
FUSAGARI = 13                                    # 同じポートのサーバーがもう動いているときの終了コード。haishin.py と同じ
Henji = tuple[int, bytes, str]


class Api(Protocol):
    def yomu(self, path: str, query: dict[str, str]) -> dict[str, Any]: ...
    def ukeru(self, o: dict[str, Any]) -> dict[str, Any]: ...
    def kao(self, na: str) -> tuple[bytes, str] | None: ...


class Sv(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port: int, saki: int, api: Api) -> None:
        self.saki, self.api = saki, api
        self.aikotoba: deque[str] = deque(maxlen=2)     # GoalDesk を起動し直すまで同じ。頼みのたびには読まない
        self.jou = threading.Lock()
        super().__init__(("127.0.0.1", port), Uke)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def atteru(self, ai: str) -> bool:
        """GoalDesk の今の合い言葉か。知らない物が来たら、GoalDesk の画面から読み直す"""
        def aru() -> bool:
            return any([secrets.compare_digest(ai, x) for x in list(self.aikotoba)])

        if not ai or not ai.isascii():
            return False
        if aru():
            return True
        from sv.bot_tsunagi import aikotoba

        with self.jou:
            if aru():
                return True
            c = http.client.HTTPConnection("127.0.0.1", self.saki, timeout=45)      # GoalDesk は 60 秒待つ。起動したすぐあとは、画面を組むのに時間がかかる
            try:
                c.request("GET", "/?pc")
                with c.getresponse() as r:
                    ima = aikotoba(r.read())
            finally:
                c.close()
            if ima not in self.aikotoba:
                self.aikotoba.append(ima)
        return aru()


def yomitoru(body: bytes) -> dict[str, Any]:
    """同じ欄が複数ある頼みや、JSON で扱えない数・文字は渡さない。"""
    def hitotsu(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError
        return obj

    o = json.loads(body.decode("utf-8"), object_pairs_hook=hitotsu)
    if not isinstance(o, dict):
        raise ValueError
    json.dumps(o, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return o


def henji(o: dict[str, Any], st: int = 200) -> Henji:
    return st, json.dumps(o, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"), JSON


def dame(st: int, w: str, wakaranai: bool = False) -> Henji:
    return henji({"ok": False, "w": w, **({"wakaranai": 1} if wakaranai else {})}, st)


class Uke(BaseHTTPRequestHandler):
    server: Sv
    protocol_version = "HTTP/1.1"
    server_version = "GoalDesk"
    timeout = 30
    disable_nagle_algorithm = True

    def log_message(self, *args: object) -> None:
        pass

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def kotae(self, path: str, query: str, body: bytes) -> Henji:
        """合い言葉を確かめたあとの頼み。"""
        post, api = self.command == "POST", self.server.api
        try:
            if post:
                if path != "/api/bot":
                    return dame(404, "頼み先が見つからない")
                obj = yomitoru(body)
            elif path.startswith("/bot_kao/"):
                na = path.removeprefix("/bot_kao/")
                x = ((HERE / "ga" / "emoji.json").read_bytes(), JSON) if na == "emoji.json" else api.kao(na)
                return (200, *x) if x else dame(404, "アイコンが見つからない")
            else:
                q = {k: v[0] for k, v in parse_qs(query, max_num_fields=32).items()}
        except (ValueError, RecursionError):
            return dame(400, "頼みの形が違う")
        try:
            return henji(api.ukeru(obj) if post else api.yomu(path, q))
        except KeyError as exc:
            if not post:
                return dame(404, "見つからない")
            logging.exception("bot の処理が止まった (%s)", type(exc).__name__)
        except Exception as exc:                 # noqa: BLE001  1 つの頼みの失敗で、サーバーを止めない
            logging.exception("bot の処理が止まった (%s)", type(exc).__name__)
        return dame(500, "処理が途中で止まった。記録を確かめてほしい", post)

    def naka(self) -> Henji:
        u, n = urlsplit(self.path), self.headers.get("Content-Length", "0")
        path = unquote(u.path)
        if "Transfer-Encoding" in self.headers or not re.fullmatch(r"[0-9]{1,8}", n) or int(n) > 3_000_000 or (self.command != "POST" and int(n)):
            self.close_connection = True
            return dame(413, "頼みの長さが違う")
        body = self.rfile.read(int(n)) if int(n) else b""
        if len(body) != int(n):
            self.close_connection = True
            return dame(400, "頼みが途中で途切れた")
        if not path.startswith(("/api/bot", "/bot_kao/")):
            return dame(404, "見つからない")
        from sv.bot_tsunagi import TsunagiDame

        try:
            if not self.server.atteru(self.headers.get("X-Aikotoba", "")):
                return dame(403, "画面を開き直してほしい")
        except (OSError, http.client.HTTPException, TsunagiDame):      # まだ頼みを受け付けていない
            return dame(502, "GoalDesk につながらない")
        return self.kotae(path, u.query, body)

    def uketsuke(self) -> None:
        try:
            st, data, ty = self.naka()
            self.send_response(st)
            if self.close_connection:
                self.send_header("Connection", "close")
            for k, v in (("Content-Type", ty), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except OSError:
            self.close_connection = True

    do_GET = do_HEAD = do_POST = uketsuke


def mihari(sv: Sv, f: Path, ugo: Any) -> None:
    """bot_kidou.py が f を置いたら止まる。bot が動いている間は、止まらずに、断った印 (.dame) を置く (中身が sugu なら止まる)"""
    while True:
        time.sleep(.3)
        try:
            sugu = f.read_text(encoding="utf-8") == "sugu"
            f.unlink()
        except OSError:                          # まだ無いか、書いている途中
            continue
        if sugu or not ugo():
            sv.shutdown()
            return
        f.with_suffix(".dame").touch()


def main() -> None:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    sys.path.append(str(HERE.parent))
    import kishu as KS
    from sv import bot_api

    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=8975)
    a.add_argument("--saki", type=int)
    a.add_argument("--data", type=Path)
    a.add_argument("--jidou-nashi", action="store_true")         # 検査用。時刻ときっかけでは始めない
    x = a.parse_args()
    if x.port != 8975 and not (x.saki and x.data):      # 検査用が、本番のデータと席を使わないように
        a.error("8975 以外では、--saki と --data を書く")
    x.saki, x.data = x.saki or KS.HONBAN, x.data or HERE / "data"
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
    t = time.time()
    while True:
        try:
            sv = Sv(x.port, x.saki, bot_api)
            break
        except OSError as e:                     # 前のサーバーが終わったすぐあとは、少しの間つかめない
            if time.time() - t > 30:
                print("ポートを使えない (もう動いているか、別のプログラムが使っている)", x.port, e, flush=True)
                sys.exit(FUSAGARI)
            time.sleep(.5)
    with sv:
        try:
            bot_api.junbi(x.data.resolve(), x.saki)
        except (OSError, ValueError, KeyError) as e:
            print(f"始められなかった。{e}", flush=True)
            sys.exit(1)
        (f := x.data.resolve() / f"tomaru_{x.port}").unlink(missing_ok=True)
        threading.Thread(target=mihari, args=(sv, f, bot_api.ugoki), daemon=True).start()
        print(time.strftime("%m/%d %H:%M:%S"), f"http://127.0.0.1:{x.port}/ → {x.saki}", flush=True)
        if not x.jidou_nashi:
            bot_api.jidou()
        try:
            sv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            bot_api.owaru()


if __name__ == "__main__":
    main()
