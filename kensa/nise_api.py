"""検査用の偽の Claude API。127.0.0.1 だけで待ち、外へは何もつながない。本物の Claude Code に、決まった返事をする。

本人の最後の言葉に次の行があれば、それに合わせて返す。どれも無ければ「受け取った: 」に続けて、その文を返す。
  RUN: <コマンド>   Bash で動かし、出力を「結果: <出力>」と返す
  ASK              質問を 1 つ開き、選ばれた物を「結果: <答え>」と返す
  ASK2             いくつでも選べる質問を 1 つ開く
  ASK3             上の 2 つを、1 度に開く
  NAGAI: <秒>      その秒だけ、少しずつ返事を書く
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

TOI = {"question": "どちらにする？", "header": "選ぶ", "multiSelect": False,
       "options": [{"label": "甲", "description": "はじめの物"}, {"label": "乙", "description": "次の物"}]}
TOI2 = {"question": "どれを直す？", "header": "直す所", "multiSelect": True, "options": [{"label": x, "description": f"{x}の説明"} for x in ("表", "図", "式")]}
KITA: list[tuple[str, str, str]] = []            # 届いた頼み (モデル, effort, 最後の言葉の 1 行目)
KEKKA: list[str] = []                            # 届いた、ツールの結果
MATSU = 0.5                                      # 返し始めるまでの秒。すぐに返すと、Claude Code が本人の言葉を会話の記録に書くより先に、返事の行が書かれることがある (本物の API では起きない)


def ji(c: Any) -> str:
    return c if isinstance(c, str) else "\n".join(str(x.get("text", "")) for x in c or [] if isinstance(x, dict))


def saigo(o: dict[str, Any]) -> tuple[str, str | None]:
    """最後の返事よりあとの、本人の言葉と、ツールの結果 (無ければ None)"""
    w: list[str] = []
    kekka = None
    for m in reversed(o.get("messages") or []):
        if m.get("role") == "assistant":
            break
        for x in reversed([{"type": "text", "text": m["content"]}] if isinstance(m.get("content"), str) else m.get("content") or []):
            if x.get("type") == "tool_result" and not w:
                kekka = ji(x.get("content"))
            elif x.get("type") == "text" and not x["text"].lstrip().startswith(("<", "[Request interrupted")):      # Claude Code が足した文 (<system-reminder>・<local-command-caveat> など) は、本人の言葉ではない
                w.insert(0, x["text"])
    b = "\n".join(w)
    if m := re.search(r"^Read '(.+?)' and follow the instructions in it\.\s*$", b, re.M):      # GoalDesk は、はじめの文をファイルで渡す
        b = Path(m[1]).read_text(encoding="utf-8")
    return b, kekka


def kaesu(o: dict[str, Any]) -> Iterator[tuple[float, dict[str, Any]]]:
    """(待つ秒, 出来事) の列"""
    w, kekka = saigo(o)
    if kekka is not None:
        KEKKA.append(kekka)
    t = time.time_ns()
    yield 0, {"type": "message_start", "message": {"id": f"msg_{t}", "type": "message", "role": "assistant", "model": o.get("model") or "x", "content": [], "stop_reason": None, "stop_sequence": None,
                                                   "usage": {"input_tokens": 100, "output_tokens": 1}}}
    q: tuple[str, dict[str, Any]] | None = None
    if kekka is None and (m := re.search(r"^ASK([23]?)$", w, re.M)):
        q = "AskUserQuestion", {"questions": {"": [TOI], "2": [TOI2], "3": [TOI, TOI2]}[m[1]]}
    elif kekka is None and (m := re.search(r"^RUN: (.+)$", w, re.M)):
        q = "Bash", {"command": m[1], "description": "検査"}
    if q:
        yield 0, {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "id": f"toolu_{t}", "name": q[0], "input": {}}}
        yield 0, {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": json.dumps(q[1], ensure_ascii=False)}}
    else:
        n = int(m[1]) if (m := re.search(r"^NAGAI: (\d+)$", w, re.M)) else 0
        e = f"結果: {kekka}" if kekka is not None else f"受け取った: {w.strip()}"
        yield 0, {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}
        for i in range(n):
            yield 1, {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": f"{i + 1} 番目を見直した。\n\n"}}
        yield 0, {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": e}}
    yield 0, {"type": "content_block_stop", "index": 0}
    yield 0, {"type": "message_delta", "delta": {"stop_reason": "tool_use" if q else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 20}}
    yield 0, {"type": "message_stop"}


class Uke(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: Any) -> None:
        pass

    def _json(self, k: int, o: dict[str, Any]) -> None:
        b = json.dumps(o).encode()
        self.send_response(k)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self) -> None:
        self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": "x"}})

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("content-length", "0")
        self.end_headers()

    def do_POST(self) -> None:
        b = self.rfile.read(int(self.headers.get("content-length") or 0))
        p = self.path.split("?")[0]
        if p.endswith("/count_tokens"):
            return self._json(200, {"input_tokens": 100})
        if not p.endswith("/v1/messages"):
            return self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": "x"}})
        o = json.loads(b)
        if not o.get("stream"):
            return self._json(200, {"id": f"msg_{time.time_ns()}", "type": "message", "role": "assistant", "model": o.get("model"), "content": [{"type": "text", "text": "検査"}], "stop_reason": "end_turn",
                                    "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        KITA.append((str(o.get("model")), str((o.get("output_config") or {}).get("effort") or ""), saigo(o)[0].strip().split("\n")[0][:80]))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("transfer-encoding", "chunked")
        self.end_headers()
        try:
            time.sleep(MATSU)
            for matsu, e in kaesu(o):
                time.sleep(matsu)
                d = f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n".encode()
                self.wfile.write(f"{len(d):x}\r\n".encode() + d + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except OSError:                          # 途中で止められた
            self.close_connection = True


class Server(ThreadingHTTPServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        """Claude Code が終わるときに接続が切れる。記録は出さない"""


def hajimeru() -> int:
    """裏で待ち始めて、ポートの番号を返す"""
    s = Server(("127.0.0.1", 0), Uke)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return int(s.server_address[1])
