"""GoalDesk がまとめた候補と、今日動かした bot。元のファイルは読むだけ。"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BOKAN = Path(__file__).resolve().parents[2] / "data" / "task" / "bokan.json"
JST = timezone(timedelta(hours=9))
BASE = 1796655600  # kuri.rei[].t は 2026/12/8 0:00 からの分。bot[].t は Unix 秒。
Gyou = dict[str, Any]

# 同じ名前を何度挙げても一つ。英字の単語の一部（online、Dropbox など）には当てない。
NAI = (
    ("Gmail", r"(?<![a-z0-9])(?:g[\s-]*)?(?:e-?)?mail(?![a-z0-9])|ジーメール|メール"),
    ("Slack", r"(?<![a-z0-9])slack(?![a-z0-9])|スラック"),
    ("LINE", r"(?<![a-z0-9])line(?![a-z0-9])"),
    ("Google カレンダー", r"(?<![a-z0-9])(?:google[\s_-]*)?calendar(?![a-z0-9])|カレンダー"),
    ("案件ポータル", r"(?<![a-z0-9])(?:案件[\s_-]*)?portal(?![a-z0-9])|案件\s*ポータル"),
    ("どこでもキャビネット", r"どこでも\s*キャビネット"),
    ("Box", r"(?<![a-z0-9])box(?![a-z0-9])"),
    ("Dropbox", r"(?<![a-z0-9])dropbox(?![a-z0-9])(?:\s*の)?\s*(?:中身|ファイル|フォルダ|共有|更新)"),
)


def _soroeru(w: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", w).casefold().split())


def tarinai(w: str) -> list[str]:
    """候補が使おうとしている未接続のサービス。実行時の権限は別途、一覧で確かめる。"""
    bun = _soroeru(w)
    return [na for na, pat in NAI if re.search(pat, bun)]


def _bun(w: Any) -> str:
    if not isinstance(w, str):
        raise ValueError("候補の文を読めなかった")
    w.encode("utf-8")
    return " ".join(w.split())


def _namae(x: Gyou, k: str) -> tuple[str, str]:
    na = _bun(x.get("na") or x.get("n"))
    if not na:
        raise ValueError("候補の名前が無い")
    i = x.get("id")
    if i is None or i == "":
        # 並びや回数が替わっても「もう勧めない」や、同じ候補から作った仕事を見分けられる。
        i = k + hashlib.blake2s(_soroeru(na).encode(), digest_size=10).hexdigest()
    if not isinstance(i, str) or not re.fullmatch(r"[a-zA-Z0-9]{1,128}", i):
        raise ValueError("候補の番号が違う")
    return i, na


def _miseru(w: str) -> str:
    w = re.sub(r"mycmux", "画面", w, flags=re.I)
    return w.replace("順番", "手順").replace("Dropbox の接続", "X: ドライブの接続").replace("dbxlight の動き", "X: ドライブの接続")


def _moto(x: Gyou, k: str) -> Gyou:
    i, na = _namae(x, k)
    yaku = _bun(x.get("yaku") or x.get("w") or na)
    yomu = x.get("yomu", [])
    if not isinstance(yomu, list):
        raise ValueError("候補の見る所を読めなかった")
    miru = "、".join(_bun(s) for s in yomu)
    dasu = _bun(x.get("dasu", ""))
    # 前の指示の全文は画面にも案にも渡さない。読む先に未接続の物が無いかだけを見る。
    hitsuyou = "\n".join([na, yaku, miru, dasu, _bun(x.get("kikkake", "")), _bun(x.get("shiji", ""))])
    bun = [yaku, *([f"見る所は{miru}"] if miru else []), *([f"作る物は{dasu}"] if dasu else [])]
    return {"id": i, "na": _miseru(na), "n": _miseru(_bun(x.get("n") or na)), "w": _miseru("。".join(bun)),
            "tarinai": tarinai(hitsuyou)}


def _t(t: Any) -> float:
    if type(t) not in (int, float) or not math.isfinite(t):
        raise ValueError("候補の時刻を読めなかった")
    return t


def _kazu(n: Any) -> int:
    if type(n) is not int or n < 0:
        raise ValueError("候補の回数を読めなかった")
    return n


def _kuri(x: Gyou) -> Gyou:
    mae = x.get("rei", [])
    if not isinstance(mae, list) or any(not isinstance(r, dict) for r in mae):
        raise ValueError("前に頼んだ文を読めなかった")
    rei: list[list[Any]] = []
    mita: set[str] = set()
    for r in sorted(mae, key=lambda r: _t(r.get("t")), reverse=True):
        w = _bun(r.get("w"))
        if 8 <= len(w) <= 40 and w not in mita:
            mita.add(w)
            rei.append([BASE + 60 * r["t"], w])
            if len(rei) == 3:
                break
    seki = x.get("seki", len({_bun(r["s"]) for r in mae if r.get("s")}))
    return {**_moto(x, "k"), "kai": _kazu(x.get("kai", len(mae))), "seki": _kazu(seki), "rei": rei}


def _gyou(d: Gyou, k: str) -> list[Gyou]:
    l = d.get(k, [])
    if not isinstance(l, list) or any(not isinstance(x, dict) for x in l):
        raise ValueError("候補の一覧を読めなかった")
    return l


def yomu(p: Path = BOKAN) -> tuple[list[Gyou], list[Gyou]]:
    """回数の多い候補から、今日動かした物は新しい物から返す。失敗と空の一覧を区別する。"""
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        if not isinstance(d, dict):
            raise ValueError("候補の一覧の形が違う")
        kouho = [_kuri(x) for x in _gyou(d, "kuri")]
        hi = datetime.now(JST).date()
        kyou = []
        for x in _gyou(d, "bot"):
            if x.get("mane"):
                continue
            t = _t(x.get("t"))
            if datetime.fromtimestamp(t, JST).date() != hi:
                continue
            s = _bun(x.get("seki", ""))
            if s and not re.fullmatch(r"[a-zA-Z0-9]{1,128}", s):
                raise ValueError("セッションの番号が違う")
            kyou.append({**_moto(x, "b"), "t": t, "seki": s})
        if len({x["id"] for x in kouho + kyou}) != len(kouho) + len(kyou):
            raise ValueError("候補の番号が重なっている")
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("GoalDesk の bot の候補を読めなかった") from exc
    return sorted(kouho, key=lambda x: -x["kai"]), sorted(kyou, key=lambda x: -x["t"])
