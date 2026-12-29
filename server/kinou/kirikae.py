"""確認画面の印、AI ごとの排他、外部の操作と結果の記録。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import ai_shurui as AS
import kuchi_sou as KS
import kure_credit as KC
import waku_hyou as WH
import login_gamen as LG

CREDIT_ARU_KOTOWARU = True

KIRETA = "確認画面を開いてから時間がたった。もう一度押す"
KASANARI = "ほかの切り替えが終わっていない。少し待ってから、もう一度押す"
LOGIN = "このアカウントはログインが切れている。ログインし直してから切り替える"
CHIGAU = "保存されているログインが別のアカウントの物だった。このアカウントにログインし直す"
TORENAI = "いまのアカウントを確かめられない。更新してから、もう一度押す"
UKENAI = "切り替えを受け付けなかった"
ICHIRAN = "アカウントの一覧が変わった。もう一度確かめてから押す"
TSUKAWARE = "いま使っているアカウントは外せない。別のアカウントに切り替えてから外す"
KEN_MACHI = "券を使えたか分からない。「同じ頼みを送り直す」を押す"
KEN_MIENAI = "前に券を頼んだアカウントを確かめられないので、元の接続に戻して枠を更新する"
RIYUU = dict(
    live_login_unavailable="使用中のログインを読めない。いまのアカウントでログインし直す",
    live_identity_missing="使用中のログインからアカウントを見分けられない。いまのアカウントでログインし直す",
    needs_relogin=LOGIN,
    snapshot_unavailable="選んだアカウントのログインの控えを読めない。ログインし直して登録を更新する",
    snapshot_invalid="選んだアカウントのログインの控えが壊れている。ログインし直して登録を更新する",
    snapshot_foreign=CHIGAU,
    snapshot_provider_mismatch="ログインの控えが別の AI の物だった。選んだアカウントを登録し直す",
    live_token_foreign="使用中のログインが表示名とは別のアカウントの物だった。登録したいアカウントでログインし直す",
    live_token_unverified="使用中のログインの持ち主を確かめられない。ネットの接続を確かめ、少し待ってもう一度押す",
    switch_busy=KASANARI,
    grok_auth_lock_timeout="Grok のログインを別の処理が使っている。少し待ってもう一度押す",
    grok_auth_lock_unavailable="Grok のログインを更新できない。保存先の権限を確かめる",
    accounts_unavailable="アカウントの一覧を読めない。保存先の空きと権限を確かめる",
    profile_not_found="選んだアカウントが見つからない。枠を更新し、一覧から選び直す",
    backup_failed="切り替える前の控えを作れない。保存先の空きと権限を確かめる",
    restore_failed="ログインの控えを反映できない。いまのログインと控えを確かめる",
    registry_save_failed="登録を保存できない。ディスクの空きと保存先の権限を確かめてから、もう一度押す",
    codex_credentials_store_unsupported="Codex のログインの保存先がファイルではない。Codex の保存先の設定を確かめる",
    codex_config_unreadable="Codex の保存先の設定を読めない。設定と読み取り権限を確かめる",
    switch_failed=UKENAI,
    switch_expired=KIRETA,
    login_staging_failed="ログインの準備ができなかった。保存先の空きと権限を確かめる",
    login_identity_mismatch=LG.CHIGAU,
    login_timeout="10 分たってもログインが終わらなかった。もう一度ログインする",
    codex_login_file_missing="Codex のログインを確かめられなかった。もう一度ログインする",
    login_cancelled=LG.KIRETA,
    login_already_running="同じ AI のログインが終わっていない。少し待ってから、もう一度押す",
    remove_failed="外せなかった。保存先の空きと権限を確かめて、もう一度押す",
    rename_failed="名前を保存できなかった。保存先の空きと権限を確かめて、もう一度押す",
    login_refreshing="ログインを更新している。少し待ってから、もう一度押す",
    live_login_unsaved="いまのログインの持ち主を確かめられず、控えを取れない。切り替えると、いまのログインが消える。ターミナルの claude に何か 1 度送ってから、もう一度押す。ログインを求められたら、そこでログインする",
    live_login_unregistered="いまのログインは、一覧に無いアカウントの物なので、切り替えると消える。「アカウントを追加する」で登録してから、もう一度押す",
    live_login_nameless="いまのログインにはアカウントの名前が無く (API キーなど)、切り替えると消える。消してよければ、ターミナルでログアウトしてから、もう一度押す",
    codex_same_workspace="Codex のログインが、一覧にあるアカウントと同じ会社 (ワークスペース) の、別の人の物だった。1 つの会社で登録できるのは 1 人だけ。替えるときは、先に一覧の方を外す。一覧の方を残すときは、ターミナルの codex でログアウトする",
    already_signed_in="いまのログインを読めないか、一覧に無いログインが入っている。「枠を更新」を押して、使用中のアカウントが出たら、もう一度押す。出ないときは、いまのログインを消してよければ、ターミナルでログアウトしてから押す",
)
RIYUU["goaldesk.error.mycmux_running"] = "途中で mycmux が起動したので、登録していない。mycmux を閉じて 1 分ほどたってから、もう一度ログインする"
for _ai in ("Claude", "Codex", "Grok"):
    RIYUU[_ai.lower()+"_identity_unreadable"] = f"{_ai} のログインを読めない。{_ai} でログインを確かめる"
    RIYUU[_ai.lower()+"_identity_invalid"] = f"{_ai} のログインを見分けられない。{_ai} でログインし直す"


def shirase(warnings, na):
    bun = {
        "live_token_filed_to_owner": "",
        "unregistered_live_login_saved": "",
        "active_snapshot_refreshed": "",
        "live_token_not_saved": f"前のアカウント {na} のログインの持ち主を確かめられず、控えられなかった。戻すときにログインし直すことがある。",
        "live_token_foreign_unregistered": "前のログインは未登録のアカウントの物で、控えを更新していない。元のファイルは残っている。",
        "restored_identity_mismatch": "切り替え後のログインが選んだアカウントと一致しない。使用中のログインを確かめる。",
        "switch_metadata_not_saved": "切り替えたが、選んだ履歴を保存できなかった。保存先の権限を確かめる。",
    }
    l = warnings if isinstance(warnings, list) else [warnings]
    words = []
    for code in l:
        if isinstance(code, dict):
            code = code.get("code")
        w = bun.get(str(code).removeprefix("cli_account.warning."), "切り替えたが、確かめが 1 つ残っている。枠を更新して、使用中のアカウントを確かめる。")
        if w and w not in words:
            words.append(w)
    return "".join(words)


def riyuu(code):
    code = str(code or "")
    k = code.removeprefix("cli_account.error.")
    if k not in RIYUU and re.fullmatch(r"[a-z][a-z0-9_.]{0,70}", code):
        print("切り替えの失敗番号", code, flush=True)
    return RIYUU.get(k, UKENAI)


def kekka(k="dame", w=""):
    return {"ok": k in ("kawatta", "onaji", "tsukatta"), "k": k, "w": w}


def dame(w):
    return kekka(w=w)


def modotta(na):
    return kekka("modotta", f"切り替えたあと、{na} に戻っている。動いているセッションが前のログインを書き戻したとみられる。該当する AI のセッションを終わらせてから、もう一度切り替える。")


def dame_kirikae(g):
    if not g or g["ai"] not in ("Claude", "Codex", "Grok") or g["ima"]:
        return "このアカウントには切り替えられない"
    if not g["login"]:
        return LOGIN
    if g["ai"] == "Codex":
        k = g["kc"][0]
        if k == "aru" and CREDIT_ARU_KOTOWARU:
            return "有料クレジットが残っているので、切り替え先にしない"
        if k == "fumei" and (KC.wari(g) is None or KC.wari(g) >= 90):
            return "有料クレジットの有無か枠の残りを確かめられないか、枠を 90% 以上使っているので、切り替え先にしない"
    return ""


def credit_bun(g):
    if g["ai"] != "Codex":
        return ""
    k, t = g["kc"]
    if k == "nai":
        return "有料クレジット: 無い (" + WH.nichiji(t) + " の記録)"
    return ("有料クレジットが残っている。" if k == "aru" else "有料クレジットがあるか分からない。") + "97% を超えたら、GoalDesk からは送れなくなる。"


def ken_nai(g):
    if not g or not g.get("login") or g["ai"] not in ("Claude", "Codex"):
        return "このアカウントでは券を使えない"
    t = g.get("ken") or {}
    if t.get("n") is None:
        return "券の数を確かめられない"
    if t["n"] < 1:
        return "使える券が無かった"
    if t["dame"]:
        return t["dame"]
    if t["waku"] == "fumei" or ken_pct(g) is None:
        return "どの枠が戻る券かを確かめられない"
    return ""


def ken_pct(g, w=None):
    w = w or g["ken"]["waku"]
    if w == "zenbu":
        return g["wk"][0] if g["wk"] else None
    return next((m[1] for m in g["mo"] if m[0] == w), None)


def ken_bun(g):
    t, pct = g["ken"], ken_pct(g)
    z = t["waku"] == "zenbu"
    w = "週の枠" if z else t["waku"] + " の枠だけ"
    hi = (g["wk"] or [None, None])[1]
    return dict(n=t["n"], nokori=t["n"]-1, made=t["made"], waku=t["waku"], pct=pct,
                modoru=f"{w}。いま {pct}% → 0%", modoranai=t.get("modoranai", ""),
                shuu="変わる。使ったあと、最初に Codex を動かした時から 7 日後になる" if t["ugoku"]
                else ("変わらない" + (" (" + WH.nichiji(hi) + ")" if hi else "")),
                chuui=f"まだ {pct}% しか使っていない。いま使うと、残っている {100-pct:g}% の分は無駄になる。" if pct < 95 else "",
                torikeshi="使うと、元に戻せない。")


def ken_riyuu(o):
    """再送の断りは、最初の券が使えたかどうかとは別。外から来た文は表示しない。"""
    login = "ログインが切れているので、ログインし直してから"
    l = {"auth_error": login, "token_stale": login,
         "busy": "ほかの頼みを処理中なので、少し待ってから",
         "rate_limited": "頼める回数の上限に達したので、少し待ってから",
         "cooldown": "前のリセットを処理しているので、少し待ってから",
         "unavailable": "いまは受け付けていないので、少し待ってから",
         "request_expired": "送り直した頼みの期限が切れたので、枠を更新してから",
         "owner_mismatch": "ログイン中のアカウントが違うので、元のアカウントに戻してから",
         "offer_changed": "使える券が変わったので、枚数を確かめてから"}
    for k in ("error_code", "outcome", "status"):
        if w := l.get(str(o.get(k)).split(".")[-1]):
            return w + "「同じ頼みを送り直す」を押す"
    return KEN_MACHI


def ken_kekka(o):
    st = o.get("status")
    r = o.get("outcome")
    if st == "used" or r in ("reset", "already_used", "alreadyRedeemed"):
        return kekka("tsukatta")
    if st == "unconfirmed" or r == "unconfirmed" or not (st or r):
        return kekka("fumei", KEN_MACHI)
    if r in ("nothing_to_reset", "nothingToReset"):
        return kekka("modosu_nashi", "戻す使用量が無かったので、券は使われていない")
    if st == "no_ticket" or r in ("no_ticket", "noCredit"):
        return kekka("ken_nashi", "使える券が無かった")
    w = {"offer_changed": "使える券が変わった。もう一度確かめてから押す", "busy": KASANARI,
         "owner_mismatch": CHIGAU, "auth_error": LOGIN, "token_stale": LOGIN,
         "cooldown": "前のリセットを処理している", "rate_limited": "いまは受け付けていない"}
    return dame("使えなかった。" + w.get(r or str(o.get("error_code")).split(".")[-1], "いまは受け付けていない"))


def ken_akaunto(ai, mail):
    """行の印は接続によって違う。照合用には AI とメール全体の印だけを残す。"""
    if not isinstance(mail, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+", mail.strip()):
        return ""
    return hashlib.sha256((ai + ":" + mail.strip().casefold()).encode()).hexdigest()


class Kyoka:
    """確認内容を読み直したあとで作り、口で 1 回だけ引く。"""
    tsukatta = False


@dataclass
class Shirushi:
    k: str
    ai: str
    ima: dict
    tsugi: dict
    tan: str
    ban: int
    t: float = field(default_factory=time.monotonic)
    saisho: dict | None = None
    ugoku: bool = False
    owari: threading.Event = field(default_factory=threading.Event)
    kotae: dict | None = None


class Kirikae:
    def __init__(self, hyou, okiba: Path):
        self.h = hyou
        self.kuchi = hyou.kuchi
        self.login = LG.Kanri(hyou, self._tashita)
        if b := getattr(self.kuchi, "b", None):
            b.touroku = hyou.kawatta
        self.bai = self.kuchi.bairitsu
        self.p = okiba / "sousa.jsonl"
        self.jou = threading.RLock()
        self.kagi = {ai: threading.Lock() for ai in WH.PROVIDER}
        self.ban = dict.fromkeys(WH.PROVIDER, 0)
        self.shi: dict[str, Shirushi] = {}
        self.mae = {}
        self.kiji = {}
        self.ver = 0
        self._okuri = {}
        self._mata = {}
        self._yomu()

    def _yomu(self):
        if not self.p.is_file():
            return
        with self.p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    x = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(x, dict):
                    continue
                if x.get("k") == "ken":
                    self._kitai(x)
                if x.get("k") == "kirikae" and x.get("kekka") == "kawatta" and x.get("ai") in self.kagi:
                    if re.fullmatch("[a-f0-9]{10}", str(x.get("mae"))):
                        self.mae[x["ai"]] = x["mae"]

    def _nokosu(self, **x):
        with self.jou, self.p.open("a+b") as f:
            # 最終行が書きかけでも、その次の正常な行を巻き込まない。
            if f.tell():
                f.seek(-1, os.SEEK_END)
                if f.read() != b"\n":
                    f.write(b"\n")
            f.write((json.dumps({"t": int(time.time()), **x}, ensure_ascii=False) + "\n").encode())
            f.flush()
            os.fsync(f.fileno())

    def _kiji(self, ai, w):
        with self.jou:
            if w:
                self.kiji[ai] = w
            else:
                self.kiji.pop(ai, None)
            self.ver += 1

    def kesu(self, ai):
        self._kiji(ai, "")
        return {"ok": True, "w": ""}

    def kasaneru(self, x):
        with self.jou:
            mata = {}
            for g in x["l"]:
                if "ken" not in g:
                    continue
                y, w = self._machi(g, x)
                if y:
                    mata[g["i"]] = self._botan(y)
                elif w:
                    g["ken"]["dame"] = w
            x.update(okurinaoseru=mata,
                     kiji=dict(self.kiji), mae=dict(self.mae),
                     ugoku=[a for a, lock in self.kagi.items() if lock.locked() or a in self.h.login])
        for g in x["l"]:
            g["kirikae"] = bool(x["mycmux"] and not g.get("cli") and not g["ima"] and g["login"] and g["ai"] != "agy")
            g["dame_kirikae"] = dame_kirikae(g) if g["kirikae"] else ""
        return x

    def seki(self, ai):
        def ataru(s):
            a, m = s["ai"], s.get("mid") or ""
            if ai == "Codex":
                return AS.codex_waku(a, m)
            if ai == AS.CLAUDE:
                return AS.claude_waku(a, m)
            return ai == a
        l = []
        for s in self.h.seki():
            if s.get("ne") or not ataru(s):
                continue
            st = s.get("st")
            k = "作業中" if st == "ugo" else "要確認" if st in ("toi", "mon", "kaku", "kire", "hou") else "返事待ち"
            l.append({"st": k, "na": WH.moji(s.get("t")) or "名前の無い会話"})
        return sorted(l, key=lambda x: ("作業中", "要確認", "返事待ち").index(x["st"]))

    def _ato(self, x, ai, i):
        return next((g for g in x["l"] if g["ai"] == ai and g["i"] == i), None)

    def kakunin(self, k, ai, i, tan):
        if k not in ("kirikae", "ken", "login", "tsuika", "nozoku") or ai not in self.kagi:
            return dame("この操作はできない")
        x = self.h.ima()
        if k in ("tsuika", "nozoku") or k == "login" and x["mycmux"] == KS.BUHIN:
            return self._kakunin_touroku(x, k, ai, i, tan)
        active = [g for g in x["l"] if g["ai"] == ai and g["ima"]]
        g = self._ato(x, ai, i)
        # ログアウトしたあとは、使用中の物が無い。本当に無いかは、部品が書く直前に確かめる
        nashi = k == "kirikae" and x["mycmux"] == KS.BUHIN and not active
        if not g or len(active) != 1 and not nashi:
            return dame(TORENAI)
        a = active[0] if active else {}
        if k == "login":
            if x["mycmux"] or ai not in LG.MEIREI or not g["ima"]:
                return dame("この操作はできない")
            if tan == "iPhone" and ai != AS.CLAUDE:
                return dame("PC の GoalDesk でログインする")
            r = {"seki": self.seki(ai)}
        elif k == "kirikae":
            if not x["mycmux"]:
                return dame(TORENAI)
            if w := dame_kirikae(g):
                return dame(w)
            r = {"seki": self.seki(ai), "credit": credit_bun(g)}
        else:
            if not x["mycmux"] and (ai != "Codex" or not g["ima"]):
                return dame(TORENAI)
            if w := ken_nai(g):
                return dame(w)
            if w := self._machi(g, x)[1]:
                return dame(w)
            r = {"ken": ken_bun(g)}
        return self._shirushi(k, ai, a, g, tan, **r)

    def _shirushi(self, k, ai, a, g, tan, **r):
        with self.jou:
            self.shi = {t: s for t, s in self.shi.items() if not self._kireta(s) or s.ugoku}
            shi = secrets.token_urlsafe(18)
            self.shi[shi] = Shirushi(k, ai, a, g, tan, self.ban[ai])
        return dict(ok=True, k=k, shi=shi, ai=ai, ima=a, tsugi=g, w="", **r)

    def _kakunin_touroku(self, x, k, ai, i, tan):
        """追加・ログインし直し・外す。使用中のアカウントが分からないときも、できるようにする"""
        g = {} if k == "tsuika" else self._ato(x, ai, i)
        if x["mycmux"] != KS.BUHIN or ai not in LG.MEIREI or g is None:
            return dame("この操作はできない")
        if k == "nozoku":
            if g["ima"]:
                return dame(TSUKAWARE)
        elif tan == "iPhone" and ai != AS.CLAUDE:
            return dame("PC の GoalDesk でログインする")
        ima = self.h.shiyou(ai) or {}
        # 使用中の Codex が無ければ、足した物を使い始める。切り替えの確認画面を通らないので、ここで断る
        credit = credit_bun({"ai": ai, "kc": ["fumei", 0]}) if k == "tsuika" and not ima else ""
        return self._shirushi(k, ai, ima, g, tan, kyouyuu=self.kuchi.kyouyuu(), credit=credit)

    def _kireta(self, s):
        if s.saisho:
            return time.time() - s.saisho["t"] >= 600 * self.bai
        return time.monotonic() - s.t > 120 * self.bai

    def _ichido(self, shi, k, f):
        with self.jou:
            s = self.shi.get(shi)
            if not s or s.k != k or self._kireta(s):
                return dame(KIRETA)
            nido = s.ugoku or s.kotae is not None
            if not nido:
                s.ugoku = True
        if nido:
            s.owari.wait()
            return s.kotae
        lock = self.kagi[s.ai]
        r = dame("処理を終えられなかった。更新してから確かめる")
        try:
            if not lock.acquire(blocking=False):
                r = dame(KASANARI)
            else:
                try:
                    if s.ban != self.ban[s.ai]:
                        r = dame("確認画面を開いている間に操作があった。もう一度確かめてから押す")
                    elif type(self.kuchi) is KS.Yomu:
                        r = dame("検査用なので、切り替えていない")
                    elif s.ai in self.h.login:
                        r = dame("ログインを終えてから、もう一度押す")
                    elif k in ("login", "tsuika", "nozoku"):
                        r = f(s)
                    elif not self.h.torinaoshi(s.ai):
                        r = dame(TORENAI)
                    else:
                        x = self.h.ima()
                        a = self.h.shiyou(s.ai)
                        g = self._ato(x, s.ai, s.tsugi["i"])
                        if not g or not self.h.moto(g["i"]) or s.ima and not a:
                            r = dame(TORENAI)
                        elif a and a["i"] != s.ima.get("i") and (k != "kirikae" or a["na"] != s.ima.get("na")):      # 開いている間に一覧に入ると、番号だけが変わる
                            r = dame(f"開いている間に、使用中のアカウントが {a['na']} に替わった。もう一度確かめてから押す")
                        else:
                            r = f(s, g, x)
                finally:
                    lock.release()
        except OSError:
            r = dame("操作の記録を残せなかった。更新して結果を確かめる")
        finally:
            with self.jou:
                s.kotae, s.ugoku = r, False
                s.owari.set()
                self.ver += 1
        return r

    def login_hiraku(self, shi, tan):
        def hiraku(s):
            ai = s.ai
            if s.tan != tan or (tan == "iPhone" and ai != AS.CLAUDE):
                return dame("確認画面を開いた端末で押す")
            iru = self.kuchi.iru()
            if iru == KS.BUHIN:
                return self._login_tasu(s)
            if iru or s.k == "tsuika":
                return dame(ICHIRAN)
            with self.h.jou:
                g = self.h.shiyou(ai)
                if self.h.mycmux or not g or g["i"] != s.ima["i"] or g["na"] != s.ima["na"]:
                    return dame("使用中のアカウントが変わった。もう一度確かめてから押す")
                if ai in self.h.sagyou:
                    return dame("枠を更新している。終わってからもう一度押す")
                self.h.login.add(ai)
            try:
                r = self.kuchi.login(Kyoka(), ai)
                cli = LG.Nise(ai, r) if type(self.kuchi) is KS.Nise else r["cli"]
                self.ban[ai] += 1
                return self.login.hiraku(ai, cli)
            except Exception:
                self.h.login_ato(ai, True)
                return dame(LG.DAME)
        with self.jou:
            k = getattr(self.shi.get(shi), "k", "")
        return self._ichido(shi, "tsuika" if k == "tsuika" else "login", hiraku)

    def _login_tasu(self, s):
        """使用中のログインを残したままログインする。追加と、一覧のアカウントでのログインし直し"""
        ai, pid = s.ai, ""
        if s.k == "login":
            if not (m := self.h.moto(s.tsugi["i"])):
                return dame(ICHIRAN)
            pid = m[1]
        with self.h.jou:
            self.h.login.add(ai)
        try:
            r = self.kuchi.login(Kyoka(), ai, WH.PROVIDER[ai], pid)
            cli = LG.Nise(ai, r, False) if type(self.kuchi) is KS.Nise else r["cli"]
            self.ban[ai] += 1
            return self.login.hiraku(ai, cli)
        except Exception as e:
            self.h.login_ato(ai, True)
            return dame(riyuu(e) if str(e).startswith("cli_account.") else LG.DAME)

    def _tashita(self, ai, pid):
        """追加かログインし直しが終わった。使用中のアカウントでログインし直したときと、使用中の物がまだ無いときは、続けて使えるようにする"""
        if not self.h.torinaoshi(ai, ato=True):
            return
        a, i = self.h.shiyou(ai), WH.shirushi(pid)
        if pid and (not a or a["i"] == i):
            g = self._ato(self.h.ima(), ai, i)
            if not g or ai == "Codex" and not a and dame_kirikae({**g, "ima": 0}):
                return
            self._nokosu(k="kirikae", ai=ai, mae=i, tsugi=i, tsugi_na=g["na"], tan="login", dan="okuru")
            try:
                o = WH.jikangire(lambda: self.kuchi.kirikaeru(Kyoka(), WH.PROVIDER[ai], pid, not a), 35 * self.bai)
            except Exception:
                o = {"status": "failed"}
            if o.get("status") not in ("switched", "already_active"):
                self._kiji(ai, "ログインできたが、使用中のログインに反映できなかった。" + riyuu(o.get("error_code")))
            else:
                self._kiji(ai, shirase(o.get("warnings") or [], (a or g)["na"]))      # 前にうまくいかなかったときの知らせも、ここで消える
            self.h.torinaoshi(ai, ato=True)

    def nozoku(self, shi):
        """登録を外す。控えてあるログインも消える"""
        def suru(s):
            ai, m = s.ai, self.h.moto(s.tsugi["i"])
            a = self.h.shiyou(ai)
            if not m or self.kuchi.iru() != KS.BUHIN:
                return dame(ICHIRAN)
            if a and a["i"] == s.tsugi["i"]:
                return dame(TSUKAWARE)
            base = dict(k="nozoku", ai=ai, i=s.tsugi["i"], na=s.tsugi["na"], tan=s.tan)
            self._nokosu(**base, dan="okuru")
            self.ban[ai] += 1
            r = self._touroku(lambda: self.kuchi.nozoku(Kyoka(), m[1]), "外せたか分からない。枠を更新して確かめる")
            self._nokosu(**base, dan="kekka", kekka=r["k"])
            if r["ok"]:
                self.h.nozoita(ai, s.tsugi["i"])
            return r
        return self._ichido(shi, "nozoku", suru)

    def namae(self, ai, i, w):
        """アカウントの名前を変える"""
        w = " ".join(w.split()) if isinstance(w, str) else ""
        m = self.h.moto(i)
        if not 1 <= len(w) <= 40 or WH.moji(w) != w:
            return dame("名前は 40 字までで、@ を入れない")
        if not m or m[0] != WH.PROVIDER.get(ai) or self.kuchi.iru() != KS.BUHIN:
            return dame(ICHIRAN)
        r = self._touroku(lambda: self.kuchi.namae(Kyoka(), m[1], w), "変わったか分からない。枠を更新して確かめる")
        if r["ok"]:
            self.h.torinaoshi(ai, ato=True)
        return r

    def _touroku(self, f, w):
        try:
            WH.jikangire(f, 35 * self.bai)
        except KS.KakenaiError as e:
            return dame(str(e))
        except RuntimeError as e:
            return dame(riyuu(e))
        except Exception:
            return dame(w)
        return kekka("kawatta")

    def kirikaeru(self, shi):
        return self._ichido(shi, "kirikae", self._kirikae)

    def _kirikae(self, s, g, x):
        if not x["mycmux"]:
            return dame(TORENAI)
        if w := dame_kirikae(g):
            return dame(w)
        ai = s.ai
        provider, pid, _ = self.h.moto(g["i"])
        base = dict(k="kirikae", ai=ai, mae=s.ima.get("i", ""), tsugi=g["i"], tan=s.tan)
        if s.tan != "jidou":
            base.update(mae_na=s.ima.get("na", ""), tsugi_na=g["na"])
        self._nokosu(**base, dan="okuru")
        self.ban[ai] += 1
        kyoka = Kyoka()
        try:
            o = WH.jikangire(lambda: self.kuchi.kirikaeru(kyoka, provider, pid, not s.ima), 35 * self.bai)
        except KS.KakenaiError as e:
            o = {}
            r = dame(str(e))
        except Exception:
            o = {}
            r = kekka("matteiru", "結果が返ってこない。いまのアカウントを確かめている")
        else:
            if o.get("status") == "already_active":
                r = kekka("onaji")
            elif o.get("status") in ("rejected", "failed") or not o.get("applied"):
                r = dame("切り替えられなかった。" + riyuu(o.get("error_code")))
            elif not o.get("active_known") or not o.get("active_profile_id"):
                r = kekka("fumei", "切り替えたが、いまのアカウントを確かめられない。")
            elif o["active_profile_id"] != pid:
                a = self._ato(x, ai, WH.shirushi(o["active_profile_id"]))
                r = modotta(a["na"] if a else "別のアカウント")
            else:
                r = kekka("kawatta")
        if r["k"] in ("kawatta", "onaji"):
            self.h.kirikaeta(ai, g["i"])
        if r["k"] == "kawatta":
            self._mae(s)
            if o.get("warnings"):
                r["w"] = shirase(o["warnings"], s.ima.get("na", ""))
        self._nokosu(**base, dan="kekka", kekka=r["k"])
        self._kiji(ai, r["w"])
        self._ato_de(s, r["k"], base)
        return r

    def _mae(self, s):
        """「前のアカウント」の印。使用中の物が無かったときは、付け替えない"""
        if s.ima:
            with self.jou:
                self.mae[s.ai] = s.ima["i"]

    def _ato_de(self, s, k, base):
        """すぐに、さらに 10 秒後に 1 回だけ確かめる。切り替えは再送しない。"""
        ai = s.ai
        ban = self.ban[ai]

        def miru(okure):
            if ban != self.ban[ai] or not self.h.torinaoshi(ai):
                return
            a = self.h.shiyou(ai)
            if not a or ban != self.ban[ai]:
                return
            if k == "matteiru":
                if a["i"] == s.tsugi["i"]:
                    self._mae(s)
                    self._nokosu(**base, dan="kakunin", kekka="kawatta")
                    self._kiji(ai, "")
                else:
                    self._kiji(ai, "切り替えられなかった。使用中のアカウントは " + a["na"])
            if okure and k == "kawatta" and a["i"] != s.tsugi["i"]:
                self._kiji(ai, modotta(a["na"])["w"])

        threading.Thread(target=miru, args=(False,), daemon=True).start()
        t = threading.Timer(10 * self.bai, miru, args=(True,))
        t.daemon = True
        t.start()

    def _kitai(self, x):
        """送った記録だけ残った場合も、最初の依頼から 10 分以内なら同じ番号を再利用する。"""
        rid = x.get("rid")
        if not isinstance(rid, str) or not re.fullmatch("[a-f0-9-]{36}", rid):
            return
        with self.jou:
            if x.get("dan") == "okuru" and x.get("ai") in ("Claude", "Codex"):
                self._okuri.setdefault(rid, x)
            elif x.get("dan") == "kekka" and x.get("kekka") != "unconfirmed":
                self._okuri.pop(rid, None)
                self._mata.pop(rid, None)

    def _botan(self, x):
        rid = x["rid"]
        if rid not in self._mata:
            self._mata[rid] = secrets.token_urlsafe(18)
        return {"r": self._mata[rid], "ai": x["ai"], "made": x["t"] + 600 * self.bai}

    def _onaji(self, y, g):
        """同じなら真、別と分かれば偽。照合できない時は新しい番号も出さない。"""
        m = self.h.moto(g["i"])
        a = ken_akaunto(g["ai"], m[2]) if m else ""
        if y.get("aka") and a:
            return y["aka"] == a
        # 以前の記録や宛先が読めない時に、行の印だけで同じ人とは決めない。
        return None

    def _machi(self, g, x):
        with self.jou:
            self._okurinaoseru()
            w = ""
            for y in self._okuri.values():
                if y["ai"] != g["ai"]:
                    continue
                same = self._onaji(y, g)
                if same and (x["mycmux"] or g["ai"] == "Codex" and g["ima"] and g.get("cli")):
                    return y, KEN_MACHI
                if same is not False:
                    w = KEN_MIENAI
            return None, w

    def _okurinaoseru(self):
        with self.jou:
            l = {}
            for rid, x in list(self._okuri.items()):
                if time.time() - x["t"] >= 600 * self.bai:
                    self._okuri.pop(rid)
                    self._mata.pop(rid, None)
                    self._kiji(x["ai"], "枚数を確かめてから、もう一度押す")
                    continue
                l[x["i"]] = self._botan(x)
            return l

    def ken(self, shi):
        return self._ichido(shi, "ken", self._ken)

    def ken_mata(self, r):
        with self.jou:
            self._okurinaoseru()
            x = next((self._okuri[k] for k, v in self._mata.items() if v == r), None)
            if not x:
                return dame("枚数を確かめてから、もう一度押す")
            # 同時押しだけ結果を共有する。読み直しに失敗した後の押し直しは新たに確かめる。
            if r not in self.shi or self.shi[r].kotae is not None:
                a = self.h.ima()
                l = [g for g in a["l"] if g["ai"] == x["ai"]]
                ima = [g for g in l if g["ima"]]
                g = next((g for g in l if self._machi(g, a)[0] is x), None)
                if not g or len(ima) != 1:
                    return dame(KEN_MIENAI)
                # 接続が同じ間は、最初の確認から使用中の人が替わっていないかも引き続き確かめる。
                active = {"i": x["ima"]} if x["mycmux"] == a["mycmux"] and x["i"] == g["i"] else ima[0]
                self.shi[r] = Shirushi("ken_mata", x["ai"], active, g, x["tan"],
                                       self.ban[x["ai"]], saisho=x)
        result = self._ichido(r, "ken_mata", self._ken)
        if result["k"] == "dame" and result["w"] == TORENAI:
            return dame("いまのアカウントを確かめられない。接続が戻ったら「同じ頼みを送り直す」を押す")
        return result

    def _ken(self, s, g, x):
        ai, t = s.ai, g.get("ken") or {}
        moto = s.saisho
        old = moto or s.tsugi["ken"]
        if moto:
            if self._machi(g, x)[0] is not moto:
                return dame(KEN_MIENAI)
            # 次の券の対象が違う場合も、初回に確認した枠だけで判断する。
            mae, ima = old.get("pct"), ken_pct(g, old["waku"])
            if (t.get("n") == old["n"] - 1 and type(mae) in (int, float)
                    and ima is not None and ima < mae):
                ato = dict(moto, t=time.time(), dan="kekka", kekka="tsukatta")
                self._nokosu(**ato)
                self._kitai(ato)
                self._kiji(ai, "")
                self.ban[ai] += 1
                return kekka("tsukatta")
            if t.get("n") != old["n"] or t.get("waku") != old["waku"] or ken_nai(g):
                return kekka("fumei", "券を使えたか分からない。少し待って「同じ頼みを送り直す」を押す")
        if (t.get("n"), t.get("waku")) != (old["n"], old["waku"]):
            return dame("開いている間に、券の枚数か戻る枠が変わった。もう一度確かめてから押す")
        if w := ken_nai(g):
            return dame(w)
        if not x["mycmux"] and (ai != "Codex" or not g["ima"]):
            return dame(TORENAI)
        if not moto and (w := self._machi(g, x)[1]):
            return dame(w)
        provider, pid, mail = self.h.moto(g["i"])
        rid = moto["rid"] if moto else str(uuid.uuid4())
        base = dict(k="ken", ai=ai, i=g["i"], na=g["na"], rid=rid, tan=s.tan, ima=s.ima["i"],
                    mycmux=x["mycmux"], aka=ken_akaunto(ai, mail), n=t["n"], waku=t["waku"], pct=ken_pct(g))
        record = dict(**base, t=time.time(), dan="okuru")
        self._nokosu(**record)
        self._kitai(record)
        self.ban[ai] += 1
        kyoka = Kyoka()

        def yobu():
            if x["mycmux"]:
                return self.kuchi.ken(kyoka, provider, pid, rid, mail)
            return self.kuchi.codex_ken(kyoka, rid)

        o = {}
        try:
            o = WH.jikangire(yobu, 35 * self.bai)
            r = ken_kekka(o)
        except KS.KakenaiError as e:
            r = dame(str(e))
        except Exception:
            r = ken_kekka({})
        # 送り直しが断られても、最初の頼みの成否は決まらない。記録にも未確定と残す。
        if moto and r["k"] not in ("tsukatta", "modosu_nashi", "ken_nashi"):
            r = kekka("fumei", ken_riyuu(o if isinstance(o, dict) else {}))
        ato = dict(**base, dan="kekka", kekka="unconfirmed" if r["k"] == "fumei" else r["k"])
        self._nokosu(**ato)
        with self.jou:
            self._kitai(ato)
            self._kiji(ai, r["w"])
            if r["k"] == "fumei":
                self._okurinaoseru()
                if rid in self._okuri:
                    r.update(self._botan(self._okuri[rid]))
        self._ato_de(s, r["k"], base)
        return r
