"""Codex の有料クレジット。金額や記録の文は保存しない。"""
from __future__ import annotations

import datetime as dt
import json
import math
import threading
import time
from pathlib import Path

from ai_shurui import codex_waku
import seiri as SR

HI = 86400


def yomu(p: Path) -> dict:
    try:
        x = json.loads(p.read_text(encoding="utf-8"))
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError):
        return {}


def toki(x) -> int:
    if isinstance(x, (int, float)) and math.isfinite(x):
        return int(x)
    try:
        return int(dt.datetime.fromisoformat(str(x)).timestamp())
    except (ValueError, OverflowError, OSError):
        return 0


def shubetsu(c) -> str:
    if not isinstance(c, dict):
        return ""
    has = c.get("hasCredits", c.get("has_credits"))
    if has is True or c.get("unlimited") is True:
        return "aru"
    try:
        b = float(c["balance"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return ""
    if not math.isfinite(b) or isinstance(c["balance"], bool):
        return ""
    if b > 0:
        return "aru"
    return "nai" if has is False and b == 0 else ""


def yomikomu(okiba: Path) -> dict:
    a = yomu(okiba / "credit_hajime.json")
    return {na: [k, toki(a.get("toki"))] for k in ("nai", "aru") for na in a.get(k, [])
            if isinstance(na, str) and "@" not in na}


def kiroku_kara(p: Path, hyou) -> None:
    """記録の読み取りは token_count の枠だけ。週が替わっても過去 35 日の戻る時刻で照合する。"""
    if p.suffix != ".jsonl":
        return
    now = time.time()
    with p.open("rb") as f:
        for line in f:
            if b'"rate_limits"' not in line or b'"credits"' not in line:
                continue
            try:
                o = json.loads(line)
                t = toki(o.get("timestamp"))
                r = o["payload"]["rate_limits"]
                if not (0 <= now - t <= 30 * HI) or not isinstance(r, dict):
                    continue
                plan = r["plan_type"]
                w = next((w for w in (r.get("primary"), r.get("secondary")) if w and
                          w.get("window_minutes") == 10080 and float(w["used_percent"]) >= 1), None)
                if not w or not plan or not (modoru := toki(w["resets_at"])):
                    continue
                ids = hyou.credit.ateru(plan, modoru, now)
                if len(ids) == 1:
                    hyou.credit.oboeru(ids.pop(), r.get("credits"), t, "kiroku")
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                continue


def wari(g: dict | None) -> int | float | None:
    if not g or not g.get("wk"):
        return None
    return max(g["wk"][0], (g.get("h5") or [0])[0])


class Credit:
    def __init__(self, okiba: Path, hyou):
        self.o, self.hyou = okiba, hyou
        self.jou = threading.RLock()
        # 保存の順番だけを守る。ディスクを待つ間も画面にはメモリの値を返す。
        self.hozon = threading.Lock()
        self.hajime = yomikomu(okiba)
        self._shoki = {}
        self.l = yomu(okiba / "credit.json").get("l", {})
        self.modoru = yomu(okiba / "waku_modoru.json")

    def shuu(self, gyou: list[dict], moto: dict) -> None:
        now = int(time.time())
        with self.hozon:
            with self.jou:
                for g in gyou:
                    # 表示名は改名や同名の区別で変わる。照合後に持つのは行の印と初期値だけ。
                    i = g["i"]
                    mail = moto[i][2]
                    key = mail.partition("@")[0].casefold() if isinstance(mail, str) else ""
                    if h := self.hajime.get(key) or self.hajime.get(g["na"]):
                        self._shoki[i] = h
                    w = g.get("wk")
                    if not w or w[0] < 1 or not w[1] or not g["plan"]:
                        continue
                    l = self.modoru.setdefault(g["i"], [])
                    if l and l[-1][1:] == [w[1], g["plan"]]:
                        l.pop()
                    l.append([now, w[1], g["plan"]])
                self.modoru = {i: [x for x in l if x[0] >= now - 35 * HI] for i, l in self.modoru.items()}
            SR.nokosu(self.o / "waku_modoru.json", self.modoru)

    def ateru(self, plan, modoru, now):
        with self.jou:
            return {i for i, l in self.modoru.items() for t, m, p in l
                    if 0 <= now - t <= 35 * HI and p == plan and abs(modoru - m) <= 120}

    def oboeru(self, i: str, credits, t: int, moto: str) -> None:
        if not (k := shubetsu(credits)):
            return
        with self.hozon:
            with self.jou:
                mae = self.l.get(i)
                if i in self._shoki and t < self._shoki[i][1]:
                    return
                if mae and (mae[1] > t or (mae[2] == "kuchi" and moto == "kiroku" and time.time() - mae[1] <= HI)):
                    return
                self.l[i] = [k, t, moto]
            SR.nokosu(self.o / "credit.json", {"hajime": self.hajime, "l": self.l})

    def joutai(self, gyou: dict) -> list:
        if gyou["ai"] != "Codex":
            return ["fumei", 0]
        with self.jou:
            i = gyou["i"]
            h = self._shoki.get(i) or self.hajime.get(gyou["na"])
            if not h and gyou.get("kc") in self.hajime.values():
                h = gyou["kc"]  # 再起動して最初の読み直しまで。設定に残っている初期値だけ。
            x = self.l.get(i)
            if h and (not x or x[1] < h[1]):
                x = h
            if x and (x[0] == "aru" or (x[0] == "nai" and time.time() - x[1] <= 30 * HI)):
                return x[:2]
            return ["fumei", 0]

    def dame_hajime(self) -> str:
        n = wari(self.hyou.tashikameru("Codex", 35, kigen=180))
        if n is None:
            return "Codex の枠の残りを確かめられないので"
        return f"Codex の枠を {n}% 使っているので" if n >= 90 else ""

    def dame_okuru(self, ai: str, mo: str) -> str:
        if not codex_waku(ai, mo):
            return ""
        g = self.hyou.shiyou("Codex")
        if g and g["kc"][0] == "nai":
            return ""
        if not g or time.time() - g["toki"] > 600 or wari(g) is None:
            g = self.hyou.tashikameru("Codex", 8, itsu=600)
        n = wari(g)
        if g and (g["kc"][0] == "nai" or n is not None and n < 97):
            return ""
        w = f"{n}%" if n is not None else "を確かめられない"
        return f"有料クレジットで動く恐れがあるので、送っていない (Codex の枠 {w})。書いた文は残っている"

    def taishou(self, rows=None):
        """表示も、押した時の再判定も、使用中の枠と作業中の席だけを見る。"""
        if rows is None:
            g = self.hyou.shiyou("Codex")
        else:
            l = [x for x in rows if x["ai"] == "Codex" and x["ima"]]
            g = l[0] if len(l) == 1 else None
        n = wari(g)
        if n is None or n < 97 or g["kc"][0] == "nai":
            return None, []
        seki = [s for s in self.hyou.seki() if s.get("st") == "ugo" and not s.get("ne")
                and codex_waku(s["ai"], s.get("mid") or "")]
        return n, seki

    def keikoku(self, rows=None) -> dict | None:
        n, seki = self.taishou(rows)
        if not seki:
            return None
        return dict(pct=n, n=len(seki), w="Codex の枠が 97% を超えた。このまま動かすと有料クレジットが減る恐れがある。",
                    button=f"動いている {len(seki)} 本を止める")
