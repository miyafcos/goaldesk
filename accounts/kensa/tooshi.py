"""アカウントの部品を、偽のホーム・偽のログイン・偽のサーバー (nise_saba.py) で通しで動かす。

    cargo build --offline --features kensa --target-dir target/kensa
    python -X utf8 kensa/tooshi.py [シナリオの名前 …]

動かすのは検査用ビルドだけ。検査用ビルドは、本物のホームフォルダも本物のサービスも使えない (src/homes.rs)。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import nise_saba
from nise_saba import N, jwt

NE = Path(__file__).resolve().parent.parent
EXE = NE / "target" / "kensa" / "debug" / ("goaldesk-accounts.exe" if os.name == "nt" else "goaldesk-accounts")
ISSUER = "https://auth.x.ai"
KEKKA: list[tuple[str, str, bool, str]] = []


def miru(ban: str, nani: str, ok: bool, sonota: Any = "") -> None:
    KEKKA.append((ban, nani, bool(ok), "" if ok else str(sonota)[:400]))


class Buhin:
    """部品のプロセス 1 つ"""

    def __init__(self, ie: Path, own: Path, shared: Path | None = None) -> None:
        a = [str(EXE), "--home", str(ie), "--own", str(own)] + (["--shared", str(shared)] if shared else [])
        self.p = subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
        self.jou = threading.Condition()
        self.henji: dict[int, dict[str, Any]] = {}
        self.shirase: list[dict[str, Any]] = []
        self.owari = False
        self.ban = 0
        threading.Thread(target=self._yomu, daemon=True).start()

    def _yomu(self) -> None:
        assert self.p.stdout
        for w in self.p.stdout:
            o = json.loads(w)
            with self.jou:
                if "event" in o:
                    self.shirase.append(o)
                else:
                    self.henji[o["id"]] = o
                self.jou.notify_all()
        with self.jou:
            self.owari = True
            self.jou.notify_all()

    def okuru(self, cmd: str, **args: Any) -> int:
        assert self.p.stdin
        self.ban += 1
        self.p.stdin.write(json.dumps({"id": self.ban, "cmd": cmd, "args": args}) + "\n")
        self.p.stdin.flush()
        return self.ban

    def tanomu(self, cmd: str, **args: Any) -> Any:
        """答え。失敗は {"dame": 名前}"""
        ban = self.okuru(cmd, **args)
        with self.jou:
            if not self.jou.wait_for(lambda: ban in self.henji or self.owari, 60) or ban not in self.henji:
                return {"dame": "答えが来ない"}
            o = self.henji.pop(ban)
        return o["result"] if o["ok"] else {"dame": o["error"]}

    def matsu(self, na: str, byou: float = 15) -> dict[str, Any]:
        """知らせ na が来るまで待つ"""
        def aru() -> dict[str, Any] | None:
            return next((x for x in self.shirase if x["event"].endswith(na)), None)
        with self.jou:
            self.jou.wait_for(lambda: aru() is not None or self.owari, byou)
            x = aru()
            if x:
                self.shirase.remove(x)
            return x["payload"] if x else {}

    def shimeru(self, byou: float = 40) -> int | None:
        assert self.p.stdin
        self.p.stdin.close()
        try:
            return self.p.wait(byou)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return None


# ---------- 偽のログイン ----------

def ms(byou: float) -> int:
    return int((time.time() + byou) * 1000)


def kaku(p: Path, o: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o), encoding="utf-8")


def login(ai: str, doko: Path, na: str, ban: int = 1, nokori: float = 28800) -> None:
    """CLI がログインを終えたときと同じファイルを doko に作る。トークンは偽の字"""
    kireru = int(time.time() + nokori)
    if ai == "claude":
        kaku(doko / ".credentials.json", {"claudeAiOauth": {"accessToken": f"a-{na}-{ban}", "refreshToken": f"r-{na}-{ban}", "expiresAt": ms(nokori),
                                                          "refreshTokenExpiresAt": ms(2592000), "subscriptionType": "max", "scopes": ["user:inference"]}})
        moto = doko / ".claude.json" if doko.name != ".claude" else doko.parent / ".claude.json"
        o = json.loads(moto.read_text(encoding="utf-8")) if moto.exists() else {}
        kaku(moto, {**o, "oauthAccount": {"accountUuid": na, "emailAddress": f"{na}@example.test", "organizationName": "Kensa"}})
    elif ai == "codex":
        kaku(doko / "auth.json", {"auth_mode": "chatgpt", "tokens": {"access_token": jwt(na, ban, kireru), "id_token": jwt(na, ban, kireru),
                                                                  "refresh_token": f"r-{na}-{ban}", "account_id": na}, "last_refresh": "2026-12-01T00:00:00Z"})
    else:
        t = time.gmtime(time.time() + nokori)
        kaku(doko / "auth.json", {f"{ISSUER}::cli": {"user_id": na, "email": f"{na}@example.test", "auth_mode": "oidc", "oidc_issuer": ISSUER, "oidc_client_id": "cli",
                                                    "key": jwt(na, ban, kireru), "refresh_token": f"r-{na}-{ban}", "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", t)}})


def tsuika(b: Buhin, ai: str, na: str, nokori: float = 28800, **args: Any) -> dict[str, Any]:
    """画面の「アカウントを追加」と同じ流れ。登録された中身を返す"""
    o = b.tanomu("account.login_begin", provider=ai, **args)
    if "dame" in o:
        return o
    login(ai, Path(next(iter(o["env"].values()))), na, nokori=nokori)
    return b.matsu("cli-login-completed")


def gyou(o: dict[str, Any], na: str) -> dict[str, Any]:
    """枠の答えから、アカウント na の行"""
    return next((r for r in o.get("accounts", []) if (r["email"] or "").startswith(na + "@")), {})


def ie(ba: Path) -> Path:
    """Claude Code を入れただけで、まだログインしていない PC"""
    h = ba / "home"
    kaku(h / ".claude.json", {"theme": "dark", "numStartups": 3})
    return h


# ---------- シナリオ ----------

def mada_nai_pc(ba: Path) -> None:
    """mycmux の無い PC で、ログインの追加から切り替えまで"""
    k, h = "新しい PC", ie(ba)
    b = Buhin(h, ba / "own")
    r = b.matsu("ready")
    miru(k, "mycmux が無くても始まる", r.get("shared") is False, r)
    miru(k, "初めは 1 つも無い", b.tanomu("account.list").get("profiles") == [])
    o = b.tanomu("account.login_begin", provider="claude")
    miru(k, "追加するコマンドと環境を返す", o.get("command") == "claude" and "CLAUDE_CONFIG_DIR" in o.get("env", {}) and "ANTHROPIC_API_KEY" in o.get("unset", []), o)
    x = b.tanomu("account.login_begin", provider="claude")
    miru(k, "同じ AI の追加は 1 つずつ", x.get("dame") == "cli_account.error.login_already_running", x)
    x = b.tanomu("account.login_cancel", login_id=o["login_id"])
    y = b.matsu("cli-login-failed")
    miru(k, "追加をやめられる", x == {} and y.get("login_id") == o["login_id"], (x, y))
    miru(k, "やめたあとの一時フォルダが残らない", not Path(o["env"]["CLAUDE_CONFIG_DIR"]).exists())
    ids: dict[str, str] = {}
    for ai, na in (("claude", "hanaA"), ("claude", "soraA"), ("codex", "umiA"), ("codex", "yamaA"), ("grok", "kumoA"), ("grok", "yukiA")):
        x = tsuika(b, ai, na)
        ids[na] = (x.get("profile") or {}).get("id", "")
        miru(k, f"{ai} の {na} を追加できる", x.get("profile", {}).get("email") == f"{na}@example.test", x)
    miru(k, "追加しただけでは、使用中のログインは変わらない", not (h / ".codex").exists() and not any(x["present"] for x in b.tanomu("account.list")["live"]))
    for ai, a, c in (("claude", "hanaA", "soraA"), ("codex", "umiA", "yamaA"), ("grok", "kumoA", "yukiA")):
        x = b.tanomu("account.switch", provider=ai, profile_id=ids[a])
        miru(k, f"{ai}: ログインの無い所から {a} に切り替わる", x.get("status") == "switched" and x.get("applied") and x.get("active_profile_id") == ids[a], x)
        x = b.tanomu("account.switch", provider=ai, profile_id=ids[c])
        miru(k, f"{ai}: {a} から {c} に切り替わる", x.get("status") == "switched" and x.get("active_profile_id") == ids[c] and x.get("wrote_back_to") == ids[a], x)
        x = b.tanomu("account.switch", provider=ai, profile_id=ids[c])
        miru(k, f"{ai}: 同じアカウントなら替えない", x.get("status") == "already_active" and not x.get("applied") and x.get("active_profile_id") == ids[c], x)
    moto = json.loads((h / ".claude.json").read_text(encoding="utf-8"))
    miru(k, "Claude のほかの設定が残る", moto.get("theme") == "dark" and moto["oauthAccount"]["accountUuid"] == "soraA", moto)
    x = b.tanomu("account.switch", provider="claude", profile_id="nai")
    miru(k, "無いアカウントへは替えない", x.get("status") == "rejected" and x.get("active_profile_id") == ids["soraA"], x)
    u = b.tanomu("account.usage")
    for na in ids:
        g = gyou(u, na)
        miru(k, f"{na} の枠が出る", g.get("state") == "ok" and g.get("seven_day"), g)
        miru(k, f"{na} の「使用中」が合う", g.get("is_active") == (na in ("soraA", "yamaA", "yukiA")), g)
    u = b.tanomu("account.usage", provider="codex")
    miru(k, "AI を選んで枠を聞ける", {r["provider"] for r in u.get("accounts", [])} == {"codex"} and len(u["accounts"]) == 2, u)
    x = b.tanomu("account.rename", profile_id=ids["hanaA"], label="はな")
    miru(k, "名前を変えられる", any(p["label"] == "はな" for p in b.tanomu("account.list")["profiles"]), x)
    b.tanomu("account.remove", profile_id=ids["hanaA"])
    miru(k, "登録を外せる", ids["hanaA"] not in [p["id"] for p in b.tanomu("account.list")["profiles"]])
    miru(k, "知らない頼みは断る", b.tanomu("account.nazo").get("dame") == "unknown command")
    miru(k, "引数の足りない頼みは断る", b.tanomu("account.switch", provider="claude").get("dame") == "account.switch.invalid_args")
    miru(k, "ふつうに終わる", b.shimeru() == 0)


def koushin(ba: Path) -> None:
    """使っていないアカウントのトークンの更新と、更新の途中で終わったとき"""
    k, h = "トークンの更新", ie(ba)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    tsuika(b, "claude", "hanaB", nokori=-60)
    tsuika(b, "codex", "umiB", nokori=-60)
    u = b.tanomu("account.usage")
    miru(k, "期限切れでも、更新して枠を取る", all(gyou(u, n).get("state") == "ok" for n in ("hanaB", "umiB")), u)
    miru(k, "更新は 1 回ずつ", [x[1:] for x in N.dasu("refresh") if x[1][2:7] in ("hanaB", "umiB-")] == [("r-hanaB-1", "ok"), ("r-umiB-1", "ok")] or
         sorted(x[1:] for x in N.dasu("refresh") if "hanaB" in x[1] or "umiB" in x[1]) == [("r-hanaB-1", "ok"), ("r-umiB-1", "ok")], N.dasu("refresh"))
    miru(k, "更新したトークンで聞く", ("usage", "a-hanaB-2", "ok") in N.kita)
    tsuika(b, "claude", "soraB", nokori=-60)
    with N.jou:
        N.osoi["soraB"] = 4
    b.okuru("account.usage")
    time.sleep(1.5)
    t = time.time()
    kode = b.shimeru()
    miru(k, "更新の途中で閉じても、返事を待ってから終わる", kode == 0 and 1 < time.time() - t < 12, (kode, time.time() - t))
    miru(k, "その更新は通っている", ("refresh", "r-soraB-1", "ok") in N.kita)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    u = b.tanomu("account.usage")
    miru(k, "次に起動しても、ログインし直さずに使える", gyou(u, "soraB").get("state") == "ok" and ("usage", "a-soraB-2", "ok") in N.kita, gyou(u, "soraB"))
    miru(k, "使えなくなったトークンを 1 度も送っていない", not [x for x in N.dasu("refresh") if x[2] != "ok" and "B-" in x[1]], N.dasu("refresh"))
    with N.jou:
        N.kotowaru.add("kieB")
    tsuika(b, "claude", "kieB", nokori=-60)
    g = gyou(b.tanomu("account.usage"), "kieB")
    miru(k, "断られたら「ログインし直し」になる", g.get("state") == "needs_relogin" and g.get("needs_relogin") is True, g)
    with N.jou:
        N.kotowaru.discard("kieB")
    x = b.tanomu("account.login_begin", provider="claude", profile_id=g.get("profile_id"))
    d = Path(x["env"]["CLAUDE_CONFIG_DIR"])
    login("claude", d, "betsuB")
    y = b.matsu("cli-login-identity-mismatch")
    miru(k, "ログインし直しで別のアカウントに入ったら、登録しない", y.get("email") == "betsuB@example.test" and len(b.tanomu("account.list")["profiles"]) == 4, y)
    login("claude", d, "kieB")
    y = b.matsu("cli-login-completed")
    miru(k, "入り直せば、同じアカウントが直る", y.get("updated_existing") is True and (y.get("profile") or {}).get("needs_relogin") is False, y)
    b.shimeru()


def ken(ba: Path) -> None:
    """リセット券"""
    k, h = "リセット券", ie(ba)
    with N.jou:
        N.ken.update(hanaC=2, umiC=1)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    hana = tsuika(b, "claude", "hanaC")["profile"]["id"]
    umi = tsuika(b, "codex", "umiC")["profile"]["id"]
    kumo = tsuika(b, "grok", "kumoC")["profile"]["id"]
    u = b.tanomu("account.usage")
    miru(k, "枚数が出る", [(gyou(u, n).get("reset_tickets") or {}).get("available") for n in ("hanaC", "umiC")] == [2, 1], u)
    x = b.tanomu("account.use_reset_ticket", provider="claude", profile_id=hana, request_id="k-1", expected_email="hanaC@example.test")
    miru(k, "Claude の券を使える", (x.get("status"), x.get("resets_left"), x.get("error_code")) == ("used", 1, None), x)
    x = b.tanomu("account.use_reset_ticket", provider="claude", profile_id=hana, request_id="k-1", expected_email="hanaC@example.test")
    miru(k, "同じ番号でもう一度頼んでも、2 枚目を使わない", x.get("status") == "used" and len([y for y in N.dasu("ken") if y[1] == "hanaC"]) == 1, (x, N.dasu("ken")))
    x = b.tanomu("account.use_reset_ticket", provider="claude", profile_id=hana, request_id="k-2", expected_email="chigau@example.test")
    miru(k, "メールアドレスが違えば使わない", x.get("status") != "used" and len([y for y in N.dasu("ken") if y[1] == "hanaC"]) == 1, x)
    x = b.tanomu("account.use_reset_ticket", provider="codex", profile_id=umi, request_id="k-3", expected_email="umiC@example.test")
    miru(k, "Codex の券を使える", (x.get("status"), x.get("resets_left")) == ("used", 0), x)
    x = b.tanomu("account.use_reset_ticket", provider="codex", profile_id=umi, request_id="k-4", expected_email="umiC@example.test")
    miru(k, "無ければ「券が無い」", x.get("status") == "no_ticket" and x.get("resets_left") == 0, x)
    x = b.tanomu("account.use_reset_ticket", provider="grok", profile_id=kumo, request_id="k-5")
    miru(k, "Grok には券が無いと返す", x.get("status") == "not_usable", x)
    x = b.tanomu("account.use_reset_ticket", provider="claude", profile_id=hana, request_id="だめ")
    miru(k, "番号の字がおかしければ断る", x.get("status") == "rejected" and x.get("error_code") == "reset_ticket.error.invalid_request_id", x)
    b.shimeru()


def hikitsugi(ba: Path) -> None:
    """mycmux に登録済みのアカウントの引き継ぎと、mycmux を消したあと"""
    k, h, own, my = "mycmux からの引き継ぎ", ie(ba), ba / "own", ba / "mycmux"
    b = Buhin(h, my)
    b.matsu("ready")
    hana = tsuika(b, "claude", "hanaD")["profile"]["id"]
    sora = tsuika(b, "claude", "soraD")["profile"]["id"]
    b.tanomu("account.switch", provider="claude", profile_id=hana)
    b.shimeru()
    for p in ("goaldesk_store.json", "accounts.lock"):
        (my / p).unlink(missing_ok=True)

    b = Buhin(h, own, my)
    r = b.matsu("ready")
    miru(k, "ログインし直さずに、mycmux のアカウントが出る", r.get("shared") is True and len(b.tanomu("account.list")["profiles"]) == 2, r)
    ugo = h / "mycmux_ga_ugoiteiru"
    ugo.write_text("", encoding="utf-8")
    x = [b.tanomu("account.switch", provider="claude", profile_id=sora), b.tanomu("account.usage"), b.tanomu("account.list")]
    miru(k, "mycmux が動いている間は、何もしない", all(y.get("dame") == "goaldesk.error.mycmux_running" for y in x), x)
    x2 = Buhin(h, ba / "own2", my)
    y = x2.matsu("failed", 10)
    miru(k, "mycmux が動いているときは起動もしない", y.get("error") == "goaldesk.error.mycmux_running" and x2.p.wait(10) == 1, y)
    ugo.unlink()
    x2 = Buhin(h, own, my)
    y = x2.matsu("failed", 10)
    miru(k, "2 つ目は起動しない", y.get("error") == "goaldesk.error.already_running" and x2.p.wait(10) == 1, y)
    x = b.tanomu("account.switch", provider="claude", profile_id=sora)
    miru(k, "切り替わる", x.get("status") == "switched", x)

    def naka(d: Path) -> Any:
        return json.loads((d / "cli_accounts.json").read_text(encoding="utf-8"))
    miru(k, "mycmux の登録簿にも書かれ、GoalDesk に控えがある", naka(my)["active"].get("claude") == sora and naka(my) == naka(own), naka(own))
    miru(k, "控えのログインも同じ数", len(list((own / "cli_account_snapshots").glob("*.json"))) == len(list((my / "cli_account_snapshots").glob("*.json"))) == 2)
    b.shimeru()
    my.rename(ba / "keshita_mycmux")
    b = Buhin(h, own, my)
    r = b.matsu("ready")
    u = b.tanomu("account.usage")
    miru(k, "mycmux を消しても、全部使える", r.get("shared") is False and all(gyou(u, n).get("state") == "ok" for n in ("hanaD", "soraD")), u)
    x = b.tanomu("account.switch", provider="claude", profile_id=hana)
    miru(k, "mycmux を消しても、切り替わる", x.get("status") == "switched", x)
    b.shimeru()


def soto(ba: Path) -> None:
    """ターミナルでのログインと、CLI によるトークンの更新"""
    k, h = "ターミナルでの変化", ie(ba)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    login("claude", h / ".claude", "hanaE")
    x = b.matsu("registered", 50)
    l = b.tanomu("account.list")
    miru(k, "ターミナルでログインしたアカウントが、登録される", x.get("profile_id") and [p["email"] for p in l["profiles"]] == ["hanaE@example.test"], (x, l))
    sora = tsuika(b, "claude", "soraE")["profile"]["id"]
    with N.jou:
        N.ban["hanaE"] = 2
    login("claude", h / ".claude", "hanaE", ban=2)          # CLI がトークンを更新した
    time.sleep(1)
    b.tanomu("account.switch", provider="claude", profile_id=sora)
    b.tanomu("account.usage", refresh=True)
    miru(k, "CLI が更新したトークンが、切り替えのときに控えられる", ("usage", "a-hanaE-2", "ok") in N.kita, [y for y in N.kita if "hanaE" in y[1]])
    login("claude", h / ".claude", "hanaE", ban=2)          # ターミナルで、元のアカウントに戻した
    a = next(y for y in b.tanomu("account.list")["live"] if y["provider"] == "claude")
    miru(k, "ターミナルで替えても、使用中が合う", a["email"] == "hanaE@example.test" and a["matched_profile_id"], a)
    b.shimeru()


SHINARIO: dict[str, Callable[[Path], None]] = {f.__name__: f for f in (mada_nai_pc, koushin, ken, hikitsugi, soto)}


def main() -> int:
    w = subprocess.run([str(EXE), "--version"], capture_output=True, encoding="utf-8").stdout.strip()
    if not w.endswith("(kensa)"):
        print("検査用ビルドではないので、動かさない:", w)
        return 2
    s = nise_saba.hajimeru()
    ne = Path(tempfile.mkdtemp(prefix="goaldesk-accounts-kensa-"))
    na = sys.argv[1:] or list(SHINARIO)
    try:
        with ThreadPoolExecutor(len(na)) as ex:
            shigoto = {n: ex.submit(SHINARIO[n], ne / n) for n in na}
            for n, f in shigoto.items():
                try:
                    f.result()
                except Exception as e:                      # 1 本が落ちても、ほかの結果は出す
                    miru(n, "最後まで動く", False, f"{type(e).__name__}: {e}")
    finally:
        s.shutdown()
        shutil.rmtree(ne, ignore_errors=True)
    miru("全体", "偽のサーバーに、知らない通信先への要求が無い", not N.dasu("404"), N.dasu("404"))
    for ban, nani, ok, sonota in KEKKA:
        print("OK" if ok else "NG", f"[{ban}]", nani, sonota)
    dame = sum(not x[2] for x in KEKKA)
    print(f"{len(KEKKA)} 件・失敗 {dame}")
    return int(bool(dame))


if __name__ == "__main__":
    raise SystemExit(main())
