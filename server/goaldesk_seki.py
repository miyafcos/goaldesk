"""GoalDesk のセッションの中から、別のセッションを始める・様子を見る・文を送る・終わるのを待つ・閉じる。AI が打つコマンド。

bash        "$GOALDESK_PYTHON" -X utf8 "$GOALDESK_CLI" <コマンド>
PowerShell  & $env:GOALDESK_PYTHON -X utf8 $env:GOALDESK_CLI <コマンド>

start --prompt-file spec.md [--cwd フォルダ] [--name 名前] [--ai claude|codex|agy|grok|claude-codex] [--model …] [--effort …]
                        新しいセッションに頼む。--text "…" でもよい。--cwd を書かなければ、このセッションと同じフォルダ
list                    開いているセッション。relation は、child = このセッションが始めた物、parent = このセッションを始めた物
read <番号> [--last 3]   様子と、新しい方からの返事
send <番号> --text "…"   文を送る (--file でもよい)。番号の代わりに parent と書ける。本人の答えを待っているセッションには送れない (自分が始めた物の、文で出した問いには送れる)
wait <番号> …            どれか 1 つが、報告・質問・停止のどれかで止まるまで待つ (--seconds で上限。既定は 3000 秒)
close <番号> [--force]   このセッションが始めた物を閉じる

答えは JSON 1 つ。終了コードは 0 = できた / 1 = 断られた / 2 = 打ち方の誤りか、GoalDesk の外 / 3 = 待つ時間が過ぎた / 4 = 届いたか分からない (list と read で確かめる)
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

SEKI, PORT = os.environ.get("GOALDESK_SEKI") or "", os.environ.get("GOALDESK_PORT") or ""
MATSU = 90                                       # サーバーが起動し直している間、つながるのを待つ秒


class Fumei(Exception):
    """渡したあとで切れた"""


def tanomu(o: dict[str, Any] | None = None, **q: Any) -> dict[str, Any]:
    """o があれば頼む。無ければ読む"""
    t = time.monotonic()
    while True:
        c = http.client.HTTPConnection("127.0.0.1", int(PORT), timeout=900 if o else 30)
        try:
            c.connect()
        except OSError:                          # まだ何も渡していない
            c.close()
            if time.monotonic() - t > MATSU:
                return {"ok": False, "w": "GoalDesk のサーバーが動いていない"}
            time.sleep(1)
            continue
        try:
            if o:
                c.request("POST", "/api/ai", json.dumps({**o, "ban": uuid.uuid4().hex}).encode(), {"Content-Type": "application/json", "X-Seki": SEKI})
            else:
                c.request("GET", "/api/ai?" + urlencode({"oya": SEKI, **q}))
            return dict(json.loads(c.getresponse().read()))
        except (OSError, http.client.HTTPException, ValueError) as e:
            if o:
                raise Fumei(repr(e)) from None
            if time.monotonic() - t > MATSU:
                return {"ok": False, "w": f"GoalDesk のサーバーの返事を読めない ({e!r})"}
            time.sleep(1)
        finally:
            c.close()


def matsu(l: list[str], byou: float) -> tuple[dict[str, Any], int]:
    t, nai, mae = time.monotonic(), dict.fromkeys(l, 0), set[str]()
    while True:
        r = tanomu()
        if not r.get("ok"):
            return r, 1
        ima = {x["id"]: x for x in r["sessions"]}
        nai = {i: 0 if i in ima else n + 1 for i, n in nai.items()}      # 開き直している間の一瞬は、一覧に出ないことがある
        owari = {i for i in l if (ima[i]["finished"] if i in ima else nai[i] > 3)}
        sunda = [tanomu(s=i, n=1) if i in ima else {"id": i, "state": "closed"} for i in l if i in owari & mae]      # 作業中に送った文の番は、前の番が終わってから始まる。続けて 2 回見て決める
        mae = owari
        if sunda or time.monotonic() - t > byou:
            nokori = [i for i in l if i not in {x.get("id") for x in sunda}]
            return {"ok": bool(sunda), "finished": sunda, "working": nokori}, 0 if sunda else 3
        time.sleep(1 if owari else 3)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    b = a.add_subparsers(dest="k", required=True)
    s = b.add_parser("start")
    m = s.add_mutually_exclusive_group(required=True)
    m.add_argument("--prompt-file", type=Path)
    m.add_argument("--text")
    for n in ("cwd", "name", "model", "effort"):
        s.add_argument("--" + n, default="")
    s.add_argument("--ai", default="claude")
    b.add_parser("list")
    s = b.add_parser("read")
    s.add_argument("id")
    s.add_argument("--last", type=int, default=1)
    s = b.add_parser("send")
    s.add_argument("id")
    m = s.add_mutually_exclusive_group(required=True)
    m.add_argument("--file", type=Path)
    m.add_argument("--text")
    s = b.add_parser("wait")
    s.add_argument("id", nargs="+")
    s.add_argument("--seconds", type=float, default=3000)
    s = b.add_parser("close")
    s.add_argument("id")
    s.add_argument("--force", action="store_true")
    x = a.parse_args()
    if not SEKI or not PORT:
        print("GoalDesk が起動したセッションの中で使う (環境変数 GOALDESK_SEKI が無い)", file=sys.stderr)
        return 2
    c = 0
    try:
        if x.k == "start":
            f = x.prompt_file.resolve() if x.prompt_file else None
            w = f"(頼みの文のファイル: {f})\n\n{f.read_text(encoding='utf-8-sig')}" if f else x.text
            r = tanomu({"k": "start", "w": w, "cwd": str(Path(x.cwd).resolve()) if x.cwd else "", "na": x.name or (f.parent.name if f and f.stem.lower() == "spec" else f.stem if f else ""), "ai": x.ai, "mo": x.model, "ef": x.effort})
        elif x.k == "list":
            r = tanomu()
        elif x.k == "read":
            r = tanomu(s=x.id, n=x.last)
        elif x.k == "wait":
            r, c = matsu(x.id, x.seconds)
        else:
            r = tanomu({"k": x.k, "s": x.id, **({"force": x.force} if x.k == "close" else {"w": x.file.read_text(encoding="utf-8-sig") if x.file else x.text})})
    except OSError as e:
        print(f"ファイルを読めない: {e}", file=sys.stderr)
        return 2
    except Fumei as e:
        r, c = {"ok": False, "w": f"返事の途中で切れた。届いたかは分からない ({e})"}, 4
    if not r.get("ok") and not c:
        c = 4 if r.get("wakaranai") else 1
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return c


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    sys.exit(main())
