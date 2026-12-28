"""席 (Claude Code) の入力欄を、席の画面から読む。打ってある文と、入力モードを見分け、文を入れられるモードに戻す"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import okuri as OK
from kinou import ai_shurui as AS

SEN = re.compile(r"^\s*─{3,}")
USUI = 8                                         # 薄い字の印。Claude Code が空の欄に自分で出す案内
SETTEI = Path.home() / ".claude" / "settings.json"


@dataclass
class Ran:
    w: str                                       # 打ってある文。案内の薄い字は入れない
    ins: bool                                    # 「-- INSERT --」が出ている
    utta: int = 0                                # この欄を読むまでに、ireru が自分で打った数
    normal: bool = False                         # 設定を開かず、画面のモードを見分ける


def vim() -> bool:
    try:
        return json.loads(SETTEI.read_text(encoding="utf-8")).get("editorMode") == "vim"
    except (OSError, ValueError):
        return False


def yomu(b: Any, cli: Any, p: str) -> Ran | None:
    """入力欄。確認や一覧が開いていて、欄が画面に無いときは None"""
    t = OK.nando(lambda: b.read(p))["lines"]
    n = [i for i, x in enumerate(t) if SEN.match(x)]
    if len(n) < 2 or n[-1] - n[-2] < 2 or not ("↑" in t[n[-2]] or t[n[-2] + 1].lstrip()[:1] in ("❯", "!")):      # 長い文は、上の線に「↑ 2 more」と出て頭が隠れる。「!」はシェルのコマンドの入力中
        return None
    w = "\n".join(t[n[-2] + 1:n[-1]]).strip()
    w = w if "↑" in t[n[-2]] else w.removeprefix("❯").strip()
    if w and _annai(cli, p, w):
        w = ""
    ato = t[n[-1] + 1:]
    return Ran(w, any(x.lstrip().startswith("-- INSERT --") for x in ato),
               normal=any(x.lstrip().startswith("-- NORMAL --") for x in ato))


def _annai(cli: Any, p: str, w: str) -> bool:
    """欄の字が、Claude Code の案内 (全部が薄い字) か。確かめられないときは、打った文とみなす"""
    s = OK.gamen_yomu(cli, p)
    if s.get("moji"):
        return OK.annai_da(p, w)
    g = s["lines"]
    t = ["".join(r[2] for r in x) for x in g]
    n = [i for i, x in enumerate(t) if SEN.match(x)]
    r = [y for x in g[n[-2] + 1:n[-1]] for y in x if y[2].strip()] if len(n) > 1 else []
    return len(r) > 1 and "".join("".join(y[2] for y in r).split())[1:] == "".join(w.split()) and all(len(y) > 5 and y[5] & USUI for y in r[1:])


def matsu(f: Callable[[], Any], byou: float) -> Any:
    """f が真になるまで待つ。ならなければ最後の値"""
    t = time.time()
    while not (r := f()) and time.time() - t < byou:
        time.sleep(.15)
    return r


def _utsu(b: Any, p: str, w: str, key: str) -> None:
    """返事だけが来なければ、打てたかが分からない。初めからやり直すと 2 重に入るので、分からないと伝える"""
    a = b._send_args(p, text=w, **({"key": key} if key else {}), state=b._status_entry(p))
    try:
        b.request("pane.send_text", a)
    except RuntimeError as e:
        if OK.fumei(e):
            raise OK.Kotowari(OK.WAKARANAI, str(e), True) from e
        raise


def ireru(b: Any, cli: Any, p: str, uchi: Callable[..., Any] | None = None, *, ai: str = AS.CLAUDE) -> Ran | None:
    """文を入れられるモードにして、欄の様子を返す。書きかけの文がある欄には触らない。uchi = 字とキーを打つ関数。渡したときは、書きかけがあっても触る"""
    r, kaki = yomu(b, cli, p), bool(uchi)
    uchi = uchi or (lambda w="", key="": _utsu(b, p, w, key))
    if not r or r.w and not kaki or r.ins or not (r.normal if ai == AS.CC else vim()):
        return r
    uchi("i")
    matsu(lambda: (x := yomu(b, cli, p)) and (x.ins or x.w != r.w), 2)
    mae, r = r.w, yomu(b, cli, p)
    if r and len(r.w) == len(mae) + 1:           # もう入れられるモードだった (貼り付けのすぐあとは、-- INSERT -- が出ない)。打った 1 字を消す
        uchi(key="backspace")
        r = matsu(lambda: (x := yomu(b, cli, p)) and x.w == mae and x, 2) or r
        r.utta = 1
    if r:
        r.utta += 1
    return r


def esc(b: Any, p: str) -> bool:
    r = b.request("pane.send_text", b._send_args(p, text="", key="esc", state=b._status_entry(p)))
    return not (isinstance(r, dict) and r.get("sent") is False)
