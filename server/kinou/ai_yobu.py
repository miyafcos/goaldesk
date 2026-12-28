"""役目、選んだモデル、直した欄を一緒に渡す。AI を呼ぶ所はここに集める。"""
import json
import re
import threading
import time
from collections import deque
import subprocess
from pathlib import Path

import kiku as K
import yaku_bun as Y

O = Path(__file__).resolve().parents[1] / "data"
OKURANAI = False
KITEI = {y: ("Claude", "sonnet", "medium") if y in Y.JIDOU else K.KITEI for y in Y.YAKU}
KITEI["hitokoto"] = ("Claude", "haiku", "")


class YakuEra(tuple):
    def __new__(cls, moto, yaku, nao=None, tasu=None):
        a = super().__new__(cls, moto)
        a.yaku, a.nao, a.tasu = yaku, nao or {}, tasu or {}
        # 同じ役目を分けて並行実行するときだけ、途中で止まった理由を共有する。
        a.teishi = {}
        return a

    def hajime(self):
        return YakuEra(self, self.yaku)

    def kaeru(self, ef):
        a = YakuEra((*self[:2], ef), self.yaku, self.nao, self.tasu)
        a.teishi = self.teishi
        return a

    def bun_kae(self, other):
        a = YakuEra(self, self.yaku, other.nao, other.tasu)
        a.teishi = self.teishi
        return a


def era(y, moto=None):
    import settei
    return settei.fukugen(y, moto) if moto is not None else settei.era(y)


# CLI が返す失敗の文だけを見る。会話の中の同じ言葉では判定しない。
WAKU = re.compile(r"usage limit|rate[ _-]?limit|hit your (?:[\w-]+ )?limit|limit reached|insufficient_quota|"
                  r"credit balance is too low|out of extra usage|(?:error|http)[: ]+429|利用上限|枠を使い切", re.I)
LOGIN = re.compile(r"not logged in|run /login|please (?:log|sign) in|authentication[ _]error|refresh_token_reused|"
                   r"invalid (?:api key|bearer)|token (?:has )?expired|(?:error|http)[: ]+401|ログインし直", re.I)
KOTAE = {"ok": "成功", "ok_hajime": "直したプロンプトでは答えを読めなかったので、初めの文で動かした",
         "hajime": "Codex の枠の残りを確かめられないので、始めていない",
         "jougen": "Codex の枠を {pct}% 使っているので、始めていない",
         "yomenai": "答えを読めなかった", "jikan": "時間切れで答えが返らなかった", "waku": "{ai} の枠を使い切っている",
         "login": "{ai} のログインが切れている", "nai": "{ai} の CLI が見つからない", "hoka": "{ai} から答えが返らなかった"}
ver = 0
_lock = threading.Lock()
_cache = {}
_hi = None
codex_dame = None


def _yomu():
    global _hi
    p = O / "ai_kiroku.jsonl"
    hi = time.strftime("%Y%m%d")
    if _hi == (p, hi):
        return p
    _cache.clear()
    nokosu = []
    if p.exists():
        with p.open(encoding="utf-8", errors="replace") as f:
            old = time.time() - 30*86400
            for w in f:
                try:
                    x = json.loads(w)
                    if x["t"] >= old and x["y"] in Y.YAKU and x["k"] in KOTAE and x["ai"] in ("Claude", "Codex"):
                        nokosu.append(w.rstrip() + "\n")
                        _cache.setdefault(x["y"], deque(maxlen=3)).append(x)
                except (TypeError, ValueError, KeyError):
                    continue
        import settei
        settei._umeru(p, "".join(nokosu))
    _hi = p, hi
    return p


def _nokosu(b, e, start, k, pct=None):
    global ver
    t = time.time()
    x = dict(t=t, y=e.yaku, b=b, ai=e[0], mo=e[1], ef=e[2], byou=round(time.monotonic()-start, 2), k=k)
    with _lock:
        if k in ("hajime", "jougen"):
            e.teishi.update(k=k)
            if pct is not None:
                x["pct"] = pct
        elif e.teishi:
            # 先に始めていた分が後で完了しても、止まった理由を成功で上書きしない。
            return
        p = _yomu()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(x) + "\n")
        _cache.setdefault(e.yaku, deque(maxlen=3)).append(x)
        ver += 1


def _ato(y):
    with _lock:
        _yomu()
        return list(_cache.get(y, []))


def saigo(y):
    l = _ato(y)
    if not l:
        return {"t": 0, "k": "", "w": "まだ動いていない"}
    x = l[-1]
    return dict(t=x["t"], k=x["k"], w=KOTAE[x["k"]].format(ai=x["ai"], pct=x.get("pct", 90)))


def yasumi(y, toki=None):
    if y not in Y.JIDOU:
        return 0
    l = _ato(y)
    if len(l) < 3 or any(x["k"].startswith("ok") for x in l):
        return 0
    if toki is None:
        import settei
        toki = settei.yomu()["yaku"][y]["toki"]
    t = l[-1]["t"]
    return t + 3600 if l[0]["t"] > toki and t + 3600 > time.time() else 0


def _ichido(e, t, byou, yoi, system):
    try:
        rc, o, err = K.hashiraseru(e, t, byou, system)
    except FileNotFoundError:
        return None, "nai"
    except subprocess.TimeoutExpired:
        return None, "jikan"
    except OSError:
        return None, "hoka"
    try:
        x = json.loads(o)
    except ValueError:
        x = {}
    if not isinstance(x, dict):
        x = {}
    if rc or x.get("is_error"):
        # codex exec は入力を標準エラーへ写す。改行の違いと抜粋の両方を除く。
        def failure(v):
            w = str(v).replace("\r\n", "\n")
            for sent in (t, system):
                if sent:
                    w = w.replace(sent.replace("\r\n", "\n"), "").replace(json.dumps(sent, ensure_ascii=False)[1:-1], "")
            lines = {a.strip() for text in (t, system or "") for a in text.splitlines()}
            return "\n".join(a for a in w.splitlines() if a.strip() not in lines)

        w = failure(err) + "\n" + failure(x.get("result", o))
        if WAKU.search(w):
            return None, "waku"
        if LOGIN.search(w):
            return None, "login"
        return None, "hoka"
    try:
        a = K._json(x["result"])
        if yoi(a):
            return a, "ok"
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return None, "yomenai"


def kiku(ban, era, tsukuru, byou, yoi, system="You answer with JSON only."):
    if OKURANAI:
        return None
    if not isinstance(era, YakuEra):
        # 古い呼び口には役目の属性が無い。初めの文を使う。
        Y._ichido("era", "役目が付いていないので、初めの文を使う")
        era = YakuEra(era, next(y for n, y, _, _ in Y.WAKE.values() if n == ban))
    y = era.yaku
    tameshi = getattr(era, "tameshi", None)
    if y in Y.JIDOU and era[0] != "Claude":
        return None
    if tameshi is None and yasumi(y):
        return None
    start = time.monotonic()
    t = tsukuru(era)
    # 再試行分も同じ時点の材料で作る。応答待ちにゴールの付け方が変わっても混ぜない。
    moto = tsukuru(era.hajime()) if tameshi is None and (era.nao or era.tasu) else t
    for kai in range(2):
        if era[0] == "Codex":
            reason = codex_dame() if codex_dame else "不明"
            if reason:
                m = re.search(r"(\d+(?:\.\d+)?)%", reason)
                k = "jougen" if m else "hajime"
                if tameshi is None:
                    _nokosu(ban, era, start, k, float(m[1]) if m and "." in m[1] else int(m[1]) if m else None)
                else:
                    tameshi["k"] = k
                return None
        a, k = _ichido(era, t, byou, yoi, system)
        if tameshi is not None:
            tameshi["k"] = k
            return a
        if kai == 0 and k == "yomenai" and moto != t:
            t = moto
            continue
        _nokosu(ban, era, start, "ok_hajime" if kai and k == "ok" else k)
        return a
