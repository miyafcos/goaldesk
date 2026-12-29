"""公式 CLI のログイン。画面はその都度読む。URL・コード・端末の字を記録しない。"""
import atexit
import contextlib
import re
import secrets
import threading
import time
from urllib.parse import unquote

import ai_shurui as AS
import jimae as JM
import soto as SO

MEIREI = {AS.CLAUDE: ["claude", "auth", "login"], "Codex": ["codex", "login"], "Grok": ["grok", "login"]}
OKIBA = {AS.CLAUDE: "CLAUDE_CONFIG_DIR", "Codex": "CODEX_HOME", "Grok": "GROK_HOME"}
KIRETA = "ログインの画面が閉じている。もう一度開く"
DAME = "ログインの画面を開けなかった。PC に CLI が入っているか確かめる"
MOJI = "コードを貼る欄が出ていない。ログインの画面を確かめる"
TOJITA = "ログインが終わる前に、ログインの画面が閉じた。もう一度ログインする"
CHIGAU = "選んだアカウントとは別のアカウントでログインしていた。ログインのページでアカウントを替えて、もう一度ログインする"
TOMATTA = "ログインが終わる前に、GoalDesk のアカウントの部品が止まったので、登録していない。もう一度ログインする"
MACHI = 20       # CLI が閉じてから、部品が登録し終えるまで待つ秒


def dame(w):
    return {"ok": False, "dan": "dame", "w": w}


class Cli:
    """端末を識別するのは起動したプロセスの番号と開始時刻の組。"""
    w = ""                                       # ログインできなかった理由
    kawaru = True                                # 使用中のログインが替わるか

    def __init__(self, ai, o):
        # 部品から専用フォルダが渡らなければ起動しない。使用中のログインを上書きしないため。
        env = o.get("env")
        d = env.get(OKIBA[ai]) if isinstance(env, dict) else None
        if not isinstance(d, str) or not d.strip() or o.get("command") != MEIREI[ai][0]:
            raise RuntimeError(DAME)
        self.ai = ai
        self.k = SO.Kawari()
        self.pid = JM.hajimeru({"commandArgv": [o["command"], *o["args"]], "env": o.get("env"), "unset": o.get("unset"), "ura": 1, "label": "login"})
        self.t = JM.D[self.pid]["t"]
        self.p = f"soto:{self.pid}:{self.t}"
        if not self.t:
            raise RuntimeError
        self.okutta = False

    def owari(self):
        return JM.umare(self.pid) != self.t

    def _yomu(self):
        r = self.k.te("yomu", self.p)
        return r, JM.login_ran(r["l"], r["retsu"])

    def ima(self):
        if self.owari():
            return {"dan": "owari"}
        if self.okutta:
            return {"dan": "matsu"}
        try:
            _, z = self._yomu()
        except RuntimeError:
            return {"dan": "matsu"}  # 起動直後はまだコンソールにつながらない
        u = z.get("url", "")
        if "@" in unquote(u) or len(u) > 16384:
            return dame("ログインの画面を読み取れなかった。PC の CLI で確かめる")
        dan = "moji" if z.get("moji") and self.ai == AS.CLAUDE else "hiraku" if u else "matsu"
        return {"dan": dan, "url": u}

    def moji(self, w):
        if self.ai != AS.CLAUDE or self.okutta or self.owari():
            return False
        # 貼る直前にも欄を見直し、入力時にカーソルと行の一致を確かめる。
        r, z = self._yomu()
        y = r["kasoru"][0]
        if not z.get("moji") or not 0 <= y < len(r["l"]):
            return False
        self.k.te("utsu", self.p, w=w, key="", gyou=r["l"][y], kasoru=r["kasoru"])
        self.okutta = True
        time.sleep(.6)
        if not self.owari():
            self.k.te("utsu", self.p, w="", key="enter")
        return True

    def yameru(self):
        with JM.JOU:
            if JM.D.get(self.pid, {}).get("t") == self.t:
                JM.tojiru(self.pid, SO._hitotoori())


class Tsuika(Cli):
    """使用中のログインを残したまま、部品が用意したフォルダでログインさせる。終わったかは、CLI が閉じたかでなく、部品が登録したかで決める。"""
    kawaru = False

    def __init__(self, ai, b, o):
        self.b, self.li, self.shimatta, self.profile = b, o["login_id"], 0.0, {}
        self.moto, self.tomatta = b.p, 0.0        # ログインを見ている部品のプロセスと、それが終わった時刻
        try:
            super().__init__(ai, o)
        except Exception:
            self._torikesu()
            raise

    def _torikesu(self):
        with contextlib.suppress(ConnectionError, RuntimeError, TimeoutError):
            self.b.tanomu("account.login_cancel", {"login_id": self.li}, 5)

    def owari(self):
        na, x = self.b.login.get(self.li, ("", {}))
        if na == "completed":
            self.profile = x.get("profile") or {}
            return True
        if na:
            import kirikae as KR
            self.w = CHIGAU if na == "identity-mismatch" else KR.riyuu(x.get("code"))
        elif self.moto and self.moto.poll() is not None:
            self.tomatta = self.tomatta or time.monotonic()
            if time.monotonic() - self.tomatta > 2:      # 終わる直前の知らせが届くのを待ってから決める
                self.w = self.b.naze() or TOMATTA
        elif super().owari():
            self.shimatta = self.shimatta or time.monotonic()
            if time.monotonic() - self.shimatta > MACHI:
                self.w = TOJITA
        return bool(self.w)

    def ima(self):
        if self.owari():
            return {"dan": "owari"}
        return {"dan": "matsu"} if self.shimatta else super().ima()

    def yameru(self):
        if not self.profile:
            self._torikesu()
        super().yameru()


class Nise:
    """検査では本物の端末を持たない。貼った値は記憶しない。"""
    w = ""
    profile = {}

    def __init__(self, ai, kaeri, kawaru=True):
        self.ai, self.kawaru = ai, kawaru
        self.dan = kaeri.get("status")
        if self.dan == "opened":
            self.dan = "moji" if ai == AS.CLAUDE else "matsu"
        if self.dan not in ("moji", "matsu", "owari"):
            raise RuntimeError

    def owari(self):
        return self.dan == "owari"

    def ima(self):
        return {"dan": self.dan}

    def moji(self, w):
        if self.ai != AS.CLAUDE or self.dan != "moji":
            return False
        self.dan = "owari"
        return True

    def yameru(self):
        self.dan = "dame"


class Kanri:
    def __init__(self, hyou, tashita=lambda ai, i: None):
        """tashita(ai, 登録の番号) = 使用中のログインを残したまま、ログインが終わった"""
        self.h, self.tashita = hyou, tashita
        self.jou = threading.RLock()
        self.d = {}
        self.sumi = {}

    def hiraku(self, ai, cli):
        t = secrets.token_urlsafe(24)
        with self.jou:
            self.d[t] = [cli, time.monotonic()]
            try:
                threading.Thread(target=self._miru, args=(t,), daemon=True).start()
            except RuntimeError:
                self.d.pop(t)
                cli.yameru()
                raise
            if isinstance(cli, Cli):
                atexit.register(cli.yameru)
        return {"ok": True, "t": t}

    def _miru(self, t):
        # ブラウザを閉じたあとも、終わったら枠を取り直す。
        while True:
            time.sleep(1)
            with self.jou:
                if t not in self.d:
                    return
                cli, mita = self.d[t]
                if cli.owari():
                    self._owari(t)
                    return
                if time.monotonic() - mita > 600:
                    self.yameru(t)
                    return

    def _owari(self, t, yame=False):
        cli = self.d[t][0]
        if yame or cli.w:
            cli.yameru()
        if isinstance(cli, Cli):
            atexit.unregister(cli.yameru)
            if not yame and cli.kawaru and cli.ai == AS.CLAUDE:
                import waku_jibun as WJ
                WJ.CLAUDE_KARA = time.time()
        del self.d[t]
        self.sumi[t] = dame(KIRETA) if yame else dame(cli.w) if cli.w else {"ok": True, "dan": "owari"}
        if len(self.sumi) > 32:
            self.sumi.pop(next(iter(self.sumi)))
        self.h.login_ato(cli.ai, yame or not cli.kawaru)
        if not (yame or cli.w or cli.kawaru):
            if isinstance(cli, Cli):              # 登録は済んだ。CLI が自分で閉じなければ閉じる
                threading.Timer(5, cli.yameru).start()
            threading.Thread(target=self.tashita, args=(cli.ai, str(cli.profile.get("id") or "")), daemon=True).start()
        return self.sumi[t]

    def ima(self, t):
        with self.jou:
            if t not in self.d:
                return self.sumi.get(t, dame(KIRETA))
            self.d[t][1] = time.monotonic()
            try:
                z = self.d[t][0].ima()
                if z["dan"] == "owari":
                    return self._owari(t)
                if z["dan"] == "dame":
                    self.yameru(t)
                return {"ok": True, **z}
            except Exception:
                self.yameru(t)
                return dame(DAME)

    def moji(self, t, w):
        if not isinstance(w, str) or not re.fullmatch(r"[\x21-\x7e]{4,2000}", w.strip()):
            return dame("コードに使えない字が入っている。もう一度コピーして貼る")
        with self.jou:
            if t in self.d:
                with contextlib.suppress(Exception):
                    if self.d[t][0].moji(w.strip()):
                        return {"ok": True}
            return dame(MOJI)

    def yameru(self, t):
        with self.jou:
            if t in self.d:
                try:
                    self._owari(t, not self.d[t][0].owari())
                except Exception:
                    return dame("ログインの画面を閉じられなかった。PC で確かめる")
            return {"ok": True}
