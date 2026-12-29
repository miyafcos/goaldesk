"""設定、usage、起動の判定、編成が読む枠の表。外の返事を待つのは AI ごとの処理だけ。"""
from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path

import ai_shurui as AS
import kuchi_sou as KS
import kure_credit as KC
import seiri as SR

PROVIDER = {"Claude": "claude", "Codex": "codex", "agy": "gemini", "Grok": "grok"}
KIRI = {"requires_limit": "上限に達したときだけ使える", "cooldown": "前のリセットを処理している",
        "blocked_by_other_limit": "ほかの枠が戻るまで使えない", "paused": "いまは受け付けていない", "not_offered": "いまは受け付けていない"}
DAME = "取得できない"
MOTO = {KS.MYCMUX: "mycmux", KS.BUHIN: "buhin"}


def moji(v) -> str:
    """名前とプランなど表示する字だけを通す。エラー本文や照合のメールは渡さない。"""
    s = v.strip() if isinstance(v, str) else ""
    if re.search(r"(?i)(?:\bsk-[a-z0-9_-]{16,}|bearer\s+|api[_-]?key|x-aikotoba|ghp_|eyJ[A-Za-z0-9_-]{8})", s):
        return ""
    return s.partition("@")[0].strip()


def shirushi(p: str) -> str:
    return hashlib.sha256(p.encode()).hexdigest()[:10]


def _mado(v):
    if not isinstance(v, dict):
        return None
    n = v.get("pct", v.get("usedPercent"))
    if type(n) not in (int, float) or not math.isfinite(n) or n < 0:
        return None
    return [round(n, 2), KC.toki(v.get("resets_at", v.get("resetsAt"))) or None]


def _ken(t, mo):
    r = {"n": None, "made": None, "waku": "fumei", "dame": "券の数を確かめられない"}
    if not isinstance(t, dict) or type(t.get("available")) is not int or t["available"] < 0:
        return r
    clears = t.get("clears") or []
    w = "fumei"
    if "seven_day" in clears or "all" in clears:
        w = "zenbu"
    elif len(clears) == 1:
        key = moji(clears[0]).removeprefix("seven_day_").lower()
        w = next((m[0] for m in mo if m[0].lower().removeprefix("seven_day_") == key), w)
    d = ""
    if not t["available"]:
        d = "なし"
    elif w == "fumei":
        d = "どの枠が戻る券かを確かめられない"
    elif not t.get("usable_now"):
        d = KIRI.get(t.get("blocked_reason"), "いまは受け付けていない")
    return dict(n=t["available"], made=KC.toki(t.get("expires_at")) or None, waku=w, dame=d,
                ugoku=bool(t.get("moves_weekly_reset")))


def uketori(ai: str, accounts: list, now: int):
    """生の番号とメールは戻り値の 2 番目だけに残す。"""
    l, moto = [], {}
    for a in accounts:
        pid = a.get("profile_id")
        if not isinstance(pid, str) or not pid:
            continue
        i = shirushi(pid)
        mail = a.get("email") or a.get("token_owner_email") or ""
        name = moji(a.get("label")) or moji(mail) or "名前なし"
        if name == pid:
            name = moji(mail) if moji(mail) and moji(mail) != pid else "名前なし"
        if pid.startswith("live:") and not mail:
            name = "名前の無いログイン"          # API キーなど。元の名前は英語 (Codex live login)
        st = "ok"
        if a.get("needs_relogin") or a.get("state") == "needs_relogin":
            st = "login"
        elif a.get("state") in ("cooldown", "wait_for_cli"):
            st = "matsu"
        elif a.get("state") in ("unsupported", "error") or a.get("error_code"):
            st = "dame"
        mo = []
        for x in a.get("model_windows") or []:
            if (na := moji(x.get("key"))) and (m := _mado(x.get("window"))):
                mo.append([na, *m])
        for key, na in (("seven_day_opus", "Opus"), ("seven_day_sonnet", "Sonnet")):
            if (m := _mado(a.get(key))) and na not in {x[0] for x in mo}:
                mo.append([na, *m])
        g = dict(ai=ai, i=i, na=name, ima=int(bool(a.get("is_active"))),
                 h5=_mado(a.get("five_hour")), wk=_mado(a.get("seven_day")), mo=mo,
                 plan=moji(a.get("plan")), toki=KC.toki(a.get("fetched_at")) or now, st=st,
                 login=int(st != "login"), retry=KC.toki(a.get("retry_at")))
        if ai in ("Claude", "Codex"):
            g["ken"] = _ken(a.get("reset_tickets"), mo)
        moto[i] = (PROVIDER[ai], pid, mail)
        l.append(g)
    kazu = Counter(g["na"] for g in l)
    tsukatta = set()
    for g in l:
        na = g["na"]
        if kazu[na] > 1 and g["plan"]:
            na += " " + g["plan"]
        n = 1
        g["na"] = na
        while g["na"] in tsukatta:
            n += 1
            g["na"] = f"{na} ({n})"
        tsukatta.add(g["na"])
    return l, moto


def _jidou_waku(ai, accounts):
    """表示用の丸め・同名への連番・取得日の補完より前の値で判定する。"""
    na = [moji(a.get("label")) or moji(a.get("email") or a.get("token_owner_email")) for a in accounts]
    kazu = Counter(s.casefold() for s in na)
    ids = Counter(shirushi(a["profile_id"]) for a in accounts if isinstance(a.get("profile_id"), str))
    waku = {}
    for a, s in zip(accounts, na):
        pid = a.get("profile_id")
        owner = a.get("token_owner_email")
        if owner and a.get("email") and str(owner).casefold() != str(a["email"]).casefold():
            continue
        if (not isinstance(pid, str) or not pid or pid.startswith(("live:", "cli:", "nai:"))
                or not s or kazu[s.casefold()] != 1 or ids[shirushi(pid)] != 1
                or a.get("registered") is not True or type(a.get("is_active")) is not bool
                or a.get("provider", PROVIDER[ai]) != PROVIDER[ai] or a.get("state") != "ok"
                or a.get("error_code") or a.get("needs_relogin") or not KC.toki(a.get("fetched_at"))):
            continue
        ni = []
        for k in ("seven_day", "five_hour"):
            z = a.get(k)
            if z is None:
                continue
            if not _mado(z) or z.get("resets_at") and not KC.toki(z["resets_at"]):
                break
            ni.append(z.get("pct", z.get("usedPercent")))
        else:
            if ni:
                waku[shirushi(pid)] = ni
    return waku


def _koushiki(o: dict, now: int) -> dict:
    a = o.get("account") or {}
    r = o.get("rateLimits") or {}
    m = {x.get("windowDurationMins"): x for x in (r.get("primary"), r.get("secondary")) if x}
    z = r.get("rateLimitResetCredits") or o.get("rateLimitResetCredits") or {}
    n = z.get("availableCount", z.get("available_count", z.get("available")))
    made = min((KC.toki(c.get("expiresAt")) for c in z.get("credits") or []
                if c.get("status") == "available" and KC.toki(c.get("expiresAt"))), default=None)
    ticket = dict(available=n, expires_at=made or z.get("expiresAt") or z.get("expires_at"),
                  clears=["five_hour", "seven_day"], moves_weekly_reset=True, usable_now=bool(n))
    mail = a.get("email") or ""
    if not mail and "@" in (o.get("name") or ""):
        mail = o["name"]
    return dict(profile_id="codex:" + mail, label=moji(mail) or "名前は分からない", email=mail,
                is_active=True, plan=r.get("planType") or a.get("planType"),
                five_hour=m.get(300), seven_day=m.get(10080), fetched_at=now,
                reset_tickets=r.get("reset_tickets") or ticket)


def nichiji(t, hi=True):
    a = time.localtime(t)
    return (f"{a.tm_mon}/{a.tm_mday} " if hi else "") + f"{a.tm_hour}:{a.tm_min:02d}"


def _hyouji(g, now):
    x = deepcopy(g)
    t = x["toki"]
    age = now - t
    def sugi(m):
        return m and m[0] and m[1] and t < m[1] <= now
    stale = age > KC.HI or sugi(x["wk"]) or sugi(x["h5"])
    if stale or x["st"] in ("dame", "login"):
        x.update(h5=None, wk=None, mo=[])
        if stale and x["st"] not in ("dame", "login"):
            x["st"] = "furui"
    else:
        x["mo"] = [m for m in x["mo"] if not sugi(m[1:])]
        if x["st"] == "ok":
            # Gemini などがモデル別の使用率だけを返しても、週の値は作らない。
            model_only = x["mo"] and not x["h5"]
            x["st"] = "kara" if not (x["wk"] or model_only) else "mae" if age > 600 else "ok"
    hi = nichiji(t)
    ato = nichiji(x["retry"], False) if x.get("retry") else ""
    x["w"] = {"mae": nichiji(t, False) + " の値", "furui": hi + " から更新できていない",
              "kara": "週の枠が返ってきていない" if x["h5"] else "枠が返ってきていない", "matsu": nichiji(t, False) + " の値。" + (ato + " ごろに更新する" if ato else "一時停止中"),
              "login": "ログイン切れ。設定でログインし直す",
              "dame": "取得できない。更新してもう一度確かめる"}.get(x["st"], "")
    if k := x.get("ken"):
        if k["made"] and k["made"] <= now:
            k["dame"] = "期限を過ぎている"
        if k["waku"] not in ("zenbu", "fumei"):
            w = f" ({x['wk'][0]}%)" if x["wk"] else ""
            k["modoranai"] = f"全体の週の枠{w} は戻らない"
    return x


def furui_kata(rows, kiku=()):
    l = []
    for ai in PROVIDER:
        a = [g for g in rows if g["ai"] == ai]
        for n, g in enumerate(a, 1):
            h, w = g["h5"] or [None], g["wk"] or [None, None]
            l.append([ai, n, h[0], w[0], w[1], g["ima"]] + ([1] if ai in kiku else []))
        if not a and ai in kiku:
            l.append([ai, 1, None, None, None, 1, 1])
    return l


def jikangire(f, byou):
    """期限を過ぎた返事は採用しない。同じ操作を自動で送り直さない。"""
    e = threading.Event()
    kekka = []

    def yobu():
        try:
            kekka.append(f())
        except Exception as exc:
            kekka.append(exc)
        finally:
            e.set()

    threading.Thread(target=yobu, daemon=True).start()
    if not e.wait(byou):
        raise TimeoutError
    if isinstance(kekka[0], Exception):
        raise kekka[0]
    return kekka[0]


class Hyou:
    def __init__(self, kuchi, seki, okiba=None):
        self.kuchi, self.seki = kuchi, seki
        self.o = Path(okiba) if okiba else Path(__file__).parents[1] / "data"
        self.p = self.o / "waku_hyou.json"
        self.credit = KC.Credit(self.o, self)
        self.jou = threading.RLock()
        self.hozon = threading.Lock()
        self.ver = 0
        self.oshita = None
        self._shirabe = threading.Lock()
        self._hajime = {}
        self.sagyou = {}
        self.login = set()
        self._tokumei = ""
        self._moto = {}
        self.jidou_waku = {}       # 起動後に部品から直接取得できた枠だけ。控えからは復元しない
        o = KC.yomu(self.p)
        if type(kuchi) is KS.Honmono and o.get("moto") == MOTO[KS.MYCMUX]:
            o = {**o, "moto": "cli"}      # mycmux に頼んでいた版の控え。値は見せるが、操作は付けない
        self.kiita = o.get("kiita", {})
        self.dame = o.get("dame", {})
        self.rows = o.get("l", [])
        self.mycmux = next((k for k, v in MOTO.items() if v == o.get("moto")), 0)      # アカウントの一覧と切り替えを扱う相手 (KS.MYCMUX か KS.BUHIN)。0 なら、使用中の 1 件だけ
        self._renkei = dict.fromkeys(PROVIDER, self.mycmux)
        self.kiroku = lambda: ()
        self._yomi = {}

    def moto(self, i):
        with self.jou:
            return self._moto.get(i)

    def _ichiran(self):
        return dict(l=self.rows, kiita=self.kiita, dame=self.dame, moto=MOTO.get(self.mycmux, "cli"))

    def ima(self):
        now = time.time()
        with self.jou:
            x = deepcopy(self._ichiran())
            x.update(account_mode=self.mycmux, mycmux=self.mycmux, kiku=list(self.sagyou), shippai=dict(self.dame),
                     mae={}, kiji={}, okurinaoseru={}, keikoku=None, v=self.ver)
        x["l"] = [_hyouji(g, now) for g in x["l"]]
        for g in x["l"]:
            if not g["toki"]:
                g["w"] = "枠を更新している" if g["ai"] in x["kiku"] else DAME
            if not x["mycmux"]:
                # 連携が止まったとき、控えの券や他のアカウントに操作を残さない。
                if "ken" in g and not (g["ai"] == "Codex" and g["ima"] and g.get("cli")):
                    g["ken"] = _ken(None, [])
                if not g["ima"] and (g["wk"] or g["h5"] or g["mo"]):
                    g["w"] = nichiji(g["toki"]) + " の値"
            elif x["mycmux"] == KS.BUHIN and g["st"] == "login":
                g["w"] = "ログイン切れ"
            if g["ai"] == "Codex":
                g["kc"] = self.credit.joutai(g)
        x["l"].sort(key=lambda g: (list(PROVIDER).index(g["ai"]), -g["ima"], (g["wk"] or [101])[0]))
        return x

    def furui_kata(self):
        r = self.ima()
        return furui_kata(r["l"], r["kiku"])

    def kirikaeta(self, ai, i):
        """使用中が確定した返事だけをすぐに反映する。枠自体は続けて聞き直す。"""
        with self.jou:
            for g in self.rows:
                if g["ai"] == ai:
                    g["ima"] = int(g["i"] == i)
            self.ver += 1

    def shiyou(self, ai):
        l = [g for g in self.ima()["l"] if g["ai"] == ai and g["ima"]]
        return l[0] if len(l) == 1 else None

    def _tsunagari(self):
        try:
            iru = self.kuchi.iru()
            with self.jou:
                # Codex だけ先に聞き直していても、残りの AI の変化を見落とさない。
                for ai in PROVIDER:
                    if iru != self._renkei[ai]:
                        self.mycmux = iru
                        self._hajimeru(ai)
        finally:
            self._shirabe.release()

    def kiku(self, kikkake):
        if kikkake == "tsunagari":
            if self._shirabe.acquire(blocking=False):
                threading.Thread(target=self._tsunagari, daemon=True).start()
            return
        if kikkake not in ("hiraita", "modotta", "oshita", "jidou"):
            return
        now = time.time()
        with self.jou:
            if kikkake == "oshita":
                if self.oshita is not None and now - self.oshita < 10:
                    return
                self.oshita = now
            for ai in PROVIDER:
                t = self.kiita.get(ai, 0)
                # 3 分は前回の開始から数える。返事に数秒かかっても 1 回飛ばさない。
                shokai = self._renkei[ai] == KS.BUHIN and ai not in self._hajime
                if shokai or kikkake == "oshita" or (now - self._hajime.get(ai, t) >= 180 if kikkake == "jidou" else now - t > 60):
                    self._hajimeru(ai)

    def login_ato(self, ai, yame):
        with self.jou:
            self.login.discard(ai)
            self.ver += 1
            if yame:
                return
            # 読み直すまでは前のアカウントの残高や券を新しい人に見せない。
            if ai == "Codex":
                self._tokumei = str(time.time_ns())
            for g in self.rows:
                if g["ai"] == ai and g["ima"]:
                    self._moto.pop(g["i"], None)
                    g.update(i=shirushi(ai + str(time.time_ns())), na="名前は分からない",
                             wk=None, h5=None, mo=[], plan="", toki=0, st="matsu")
                    g.pop("cli", None)
                    g.pop("kc", None)
                    if "ken" in g:
                        g["ken"] = _ken(None, [])
            self.kiita.pop(ai, None)
            self._hajimeru(ai)

    def kawatta(self):
        """登録が変わった。版が変わると、開いている画面も読み直す"""
        for ai in PROVIDER:
            if ai != "agy":
                self.ato_de(ai)

    def nozoita(self, ai, i):
        """外したアカウントを、読み直す前に一覧から消す"""
        with self.jou:
            self.rows = [g for g in self.rows if g["i"] != i]
            self._moto.pop(i, None)
            self.ver += 1
        self.ato_de(ai)

    def _hajimeru(self, ai, jidou=""):
        with self.jou:
            if ai in self.login:
                return None
            if ai in self.sagyou:
                return None if jidou else self.sagyou[ai]
            e = threading.Event()
            self.sagyou[ai] = e
            self._hajime[ai] = int(time.time())
            self.ver += 1
            args = (ai, e, jidou) if jidou else (ai, e)
            threading.Thread(target=self._yaru, args=args, daemon=True).start()
            return e

    def ato_de(self, ai):
        threading.Thread(target=self.torinaoshi, args=(ai,), kwargs={"ato": True}, daemon=True).start()

    def torinaoshi(self, ai, byou=35, *, ato=False, jidou=""):
        """ato = 登録が変わったあと。いま進んでいる読み直しは変わる前の答えかもしれないので、終わってから読む"""
        if ato and (e := self.sagyou.get(ai)):
            e.wait(byou * self.kuchi.bairitsu)
        e = self._hajimeru(ai, jidou) if jidou else self._hajimeru(ai)
        return e is not None and e.wait(byou * self.kuchi.bairitsu) and ai not in self.dame

    def tashikameru(self, ai, byou, itsu=60, *, kigen=None):
        g = self.shiyou(ai)
        if (not g or time.time() - g["toki"] > itsu or KC.wari(g) is None
                or ai in self.dame or time.time() - self.kiita.get(ai, 0) > itsu):
            if not self.torinaoshi(ai, byou):
                return None
            # 使用量の応答は、再取得に成功しても同じ時刻を返すことがある。
            g = self.shiyou(ai)
            if kigen is not None:
                itsu = kigen
        return g if g and time.time() - g["toki"] <= itsu and KC.wari(g) is not None else None

    def _cli(self, ai):
        if ai == "Codex":
            o = self.kuchi.codex_yomu()
            g = _koushiki(o, int(time.time()))
            if not g["email"]:
                g["profile_id"] += self._tokumei
            return [g], o
        r = self.kuchi.cli_waku(ai)
        if not r:
            raise ValueError
        mail = self.kuchi.claude_na() if ai == AS.CLAUDE else ""
        return [dict(profile_id="cli:" + ai + mail, label=moji(mail) or "名前は分からない",
                     email=mail, is_active=True, five_hour={"pct": r[0]},
                     seven_day={"pct": r[1], "resets_at": r[2]})], {}

    def _toru(self, ai, jidou=""):
        iru = self.kuchi.iru()
        if jidou:
            # 監視は GoalDesk の部品だけを使う。切り替え直前は部品の控えも使わない。
            if iru != KS.BUHIN:
                raise ValueError
            f = self.kuchi.waku_jidou if jidou == "chokuzen" else self.kuchi.waku
            return iru, f(PROVIDER[ai])["accounts"], {}
        if not iru:
            return 0, *self._cli(ai)
        try:
            accounts = self.kuchi.waku(PROVIDER[ai])["accounts"]
            if not accounts or all(a.get("state") in ("error", "unsupported") or a.get("error_code") for a in accounts):
                if ai == "agy":
                    raise ValueError
        except Exception as exc:
            if isinstance(exc, KS.InaiError):
                return 0, *self._cli(ai)
            if ai != "agy":
                raise
            if iru == KS.BUHIN and not self.kuchi.haitteru(ai):
                return iru, [], {}
            return iru, *self._cli(ai)
        return iru, accounts, {}

    def _yaru(self, ai, e, jidou=""):
        try:
            iru, a, o = jikangire(lambda: self._toru(ai, jidou) if jidou else self._toru(ai), 35 * self.kuchi.bairitsu)
            l, moto = uketori(ai, a, int(time.time()))
            if not l and iru != KS.BUHIN:         # 部品の答えなら、まだ 1 つも登録していない
                raise ValueError
            if not iru:
                l[0]["cli"] = True
            if ai == "Codex":
                self.credit.shuu(l, moto)
                for g in l:
                    if g["ima"] and o:
                        self.credit.oboeru(g["i"], o.get("credits") or o.get("rateLimits", {}).get("credits"),
                                           int(time.time()), "kuchi")
                    g["kc"] = self.credit.joutai(g)
            waku = _jidou_waku(ai, a) if iru == KS.BUHIN else {}
            with self.jou:
                self.jidou_waku[ai] = waku
                mae = {g["i"]: g for g in self.rows if g["ai"] == ai}
                for g in l:
                    if g["st"] == "matsu" and g["i"] in mae:
                        g.update({k: mae[g["i"]][k] for k in ("wk", "h5", "mo", "toki")})
                if not iru:
                    # 別の端末で開き直しても同じ控えを見せる。更新時刻は進めない。
                    mail = moto[l[0]["i"]][2]
                    for i, g in mae.items():
                        if g["ima"] or i in moto or (mail and self._moto.get(i, ("", "", ""))[2] == mail):
                            continue
                        l.append(g)
                for i in mae:
                    self._moto.pop(i, None)
                self._moto.update(moto)
                self.rows = [g for g in self.rows if g["ai"] != ai] + l
                self.mycmux = self._renkei[ai] = iru
                self.dame.pop(ai, None)
        except Exception as exc:
            try:
                inai = not self.kuchi.iru()
            except Exception:
                inai = False
            with self.jou:
                if inai:
                    self.mycmux = self._renkei[ai] = 0
                    # 初回の未ログインでも、ログインする AI を選べるようにする。
                    g = next((g for g in self.rows if g["ai"] == ai and g["ima"]), None)
                    if not g:
                        l, _ = uketori(ai, [dict(profile_id="nai:" + ai, label="名前は分からない",
                                                is_active=True, state="error")], int(time.time()))
                        self.rows.extend(l)
                    else:
                        g.pop("cli", None)
                        g["na"] = "名前は分からない"
                self.dame[ai] = "返事が間に合わなかった" if isinstance(exc, TimeoutError) else DAME
        finally:
            with self.jou:
                self.kiita[ai] = int(time.time())
                self.ver += 1
            try:
                with self.hozon:
                    with self.jou:
                        out = deepcopy(self._ichiran())
                    SR.nokosu(self.p, out)
            except OSError:
                with self.jou:
                    self.dame[ai] = "枠の控えを保存できなかった"
            finally:
                with self.jou:
                    self.sagyou.pop(ai, None)
                    self.ver += 1
                    e.set()
        if ai == "Codex" and ai not in self.dame:
            if self.mycmux:
                self._zandaka()
            self._kiroku_kara()

    def _zandaka(self):
        """公式の返事は使用中の行のメールと合う場合だけ使う。表の更新を待たせない。"""
        g = self.shiyou("Codex")
        if not g:
            return
        try:
            o = jikangire(self.kuchi.codex_yomu, 35 * self.kuchi.bairitsu)
            mail = (o.get("account") or {}).get("email") or o.get("name")
            m = self.moto(g["i"])
            if mail and m and m[2] and mail.casefold() == m[2].casefold():
                self.credit.oboeru(g["i"], o.get("credits") or o.get("rateLimits", {}).get("credits"),
                                   int(time.time()), "kuchi")
                with self.jou:
                    self.ver += 1
        except Exception:
            pass  # 読み取れない時は、記録か初めの値を使う

    def _kiroku_kara(self):
        for p in self.kiroku():
            try:
                t = p.stat().st_mtime_ns
                if self._yomi.get(p) == t or t / 1e9 < time.time() - 30 * KC.HI:
                    continue
                KC.kiroku_kara(p, self)
                self._yomi[p] = t
            except OSError:
                continue
        with self.jou:
            self.ver += 1
