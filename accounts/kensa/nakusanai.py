"""ログインを失わないことの検査。頼みが重なる・途中で mycmux が起動する・書けない・置き場が消える、の場面。tooshi.py から動かす。"""
from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from buhin_dai import EXE, UGOITEIRU, Buhin, gyou, ie, kaku, koushin_token, login, miru, tsuika, tsukamu, yomu
from nise_saba import N

IRU = "goaldesk.error.mycmux_running"


def koushin(owari: str) -> list[tuple[str, str]]:
    """更新の記録のうち、名前が owari で終わるアカウントの分"""
    return [x[1:] for x in N.dasu("refresh") if x[1].split("-")[1].endswith(owari)]


def hikae(own: Path, pid: str) -> Path:
    return own / "cli_account_snapshots" / f"{pid}.json"


def touroku(b: Buhin, ai: str, *na: str, nokori: float = 28800) -> dict[str, str]:
    return {n: tsuika(b, ai, n, nokori=nokori)["profile"]["id"] for n in na}


def kasanari(ba: Path) -> None:
    """枠の画面は AI ごとに同時に頼む。更新用トークンは 1 回しか使えない"""
    k, h = "同時の頼み", ie(ba)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    claude = touroku(b, "claude", "haruF", "natsuF", "akiF", nokori=-60)
    codex = touroku(b, "codex", "umiF", "yamaF", nokori=-60)
    with N.jou:
        N.osoi.update(dict.fromkeys((*claude, *codex), .6))
    ban = [b.okuru("account.usage", provider=p) for p in ("claude", "codex", "grok")]
    o = [b.uketoru(n) for n in ban]
    miru(k, "3 本同時に頼んでも、更新用トークンを 2 回使わない", sorted(koushin("F")) == sorted((f"r-{n}-1", "ok") for n in (*claude, *codex)), koushin("F"))
    miru(k, "どのアカウントも枠が出る", all(gyou(o[0], n).get("state") == "ok" for n in claude) and all(gyou(o[1], n).get("state") == "ok" for n in codex), o)
    miru(k, "「ログイン切れ」にならない", not any(p["needs_relogin"] for p in b.tanomu("account.list")["profiles"]))
    for ai, na, p in (("claude", "fuyuF", h / ".claude/.credentials.json"), ("codex", "kawaF", h / ".codex/auth.json")):
        pid = touroku(b, ai, na, nokori=-60)[na]
        with N.jou:
            N.osoi[na] = 3
        n = b.okuru("account.usage", provider=ai)
        N.matsu(na)                              # 更新の返事を待っている間
        x = b.tanomu("account.switch", provider=ai, profile_id=pid)
        b.uketoru(n)
        miru(k, f"{ai}: 更新の途中に切り替えても、新しいトークンが使用中に入る", x.get("status") == "switched" and koushin_token(p) == f"r-{na}-2", (x, koushin_token(p)))
        miru(k, f"{ai}: 控えも新しいまま", koushin_token(hikae(ba / "own", pid)) == f"r-{na}-2", koushin_token(hikae(ba / "own", pid)))
    b.shimeru()


def tochuu(ba: Path) -> None:
    """仕事の途中で mycmux が起動する"""
    k, h, own = "途中で mycmux が起動", ie(ba), ba / "own"
    ugo = h / UGOITEIRU
    b = Buhin(h, own)
    b.matsu("ready")
    na = ("haruG", "natsuG", "akiG")
    touroku(b, "claude", *na, nokori=-60)
    with N.jou:
        N.osoi.update(dict.fromkeys(na, 1.5))
    n = b.okuru("account.usage")
    N.matsu(*na)
    ugo.write_text("", encoding="utf-8")
    x = b.uketoru(n)
    miru(k, "次のアカウントの更新を始めない", len(koushin("G")) == 1, koushin("G"))
    miru(k, "枠の答えは「mycmux が動いている」", x.get("dame") == IRU, x)
    ugo.unlink()
    n = b.okuru("account.usage")
    N.matsu(*na)
    t = time.monotonic()
    kode = b.shimeru()
    miru(k, "閉じると、途中の 1 件だけを済ませて終わる", kode == 0 and time.monotonic() - t < 20 and len(koushin("G")) == 2, (kode, time.monotonic() - t, koushin("G")))

    b = Buhin(h, own)
    b.matsu("ready")
    u = b.tanomu("account.usage")
    miru(k, "どのアカウントも、ログインし直さずに使える", all(gyou(u, x).get("state") == "ok" for x in na) and all(x[1] == "ok" for x in koushin("G")), u)
    pid = touroku(b, "claude", "fuyuG")["fuyuG"]
    b.shimeru()
    b = Buhin(h, own)                            # 起動し直すと、トークンの持ち主を聞き直す
    b.matsu("ready")
    with N.jou:
        N.osoi_get["fuyuG"] = 2
    n = b.okuru("account.switch", provider="claude", profile_id=pid)
    N.matsu("fuyuG")
    ugo.write_text("", encoding="utf-8")
    x = b.uketoru(n)
    miru(k, "切り替えを書く前に、もう一度確かめて止まる", x.get("dame") == IRU and not (h / ".claude/.credentials.json").exists(), x)
    ugo.unlink()
    o = b.tanomu("account.login_begin", provider="claude")
    ugo.write_text("", encoding="utf-8")
    login("claude", Path(o["env"]["CLAUDE_CONFIG_DIR"]), "yukiG")
    x = b.matsu("cli-login-failed", 10)
    miru(k, "ログインの追加は、登録せずに知らせる", x.get("code") == IRU and len(yomu(own / "cli_accounts.json")["profiles"]) == 4, x)
    b.shimeru()


def hikaerarenai(ba: Path) -> None:
    """使用中の Claude のログインを控えられないときは、上書きしない"""
    k, h, own = "控えられないログイン", ie(ba), ba / "own"
    ima, dame = h / ".claude/.credentials.json", "cli_account.error.live_login_unsaved"
    b = Buhin(h, own)
    b.matsu("ready")
    pid = touroku(b, "claude", "hanaH", nokori=-7200) | touroku(b, "claude", "soraH")
    b.tanomu("account.switch", provider="claude", profile_id=pid["hanaH"])
    b.shimeru()

    def kaeru(na: str) -> dict[str, Any]:
        """部品を起動し直してから替える。トークンの持ち主は、メモリに残っていない"""
        c = Buhin(h, own)
        c.matsu("ready")
        x = c.tanomu("account.switch", provider="claude", profile_id=pid[na])
        c.shimeru()
        return dict(x)

    def koushin_shita(na: str, ban: int, **a: Any) -> None:
        """CLI がトークンを更新した"""
        with N.jou:
            N.ban[na] = ban
        login("claude", h / ".claude", na, ban, **a)

    koushin_shita("hanaH", 2, nokori=-60)
    with N.jou:
        N.mukou.add("a-hanaH-2")                 # 部品の居ない間に CLI が更新し、そのアクセス用トークンも切れた
    x = kaeru("soraH")
    miru(k, "持ち主を確かめられず、控えにも無ければ、替えない", x.get("status") == "failed" and x.get("error_code") == dame and koushin_token(ima) == "r-hanaH-2", (x, koushin_token(ima)))
    koushin_shita("hanaH", 3)                    # ターミナルで claude を 1 度動かした
    x = kaeru("soraH")
    miru(k, "確かめられれば、控えてから替える", x.get("status") == "switched" and koushin_token(hikae(own, pid["hanaH"])) == "r-hanaH-3" and koushin_token(ima) == "r-soraH-1", x)
    with N.jou:
        N.mukou.add("a-soraH-1")
    x = kaeru("hanaH")
    miru(k, "同じログインが控えにあれば、切れていても替えられる", x.get("status") == "switched" and koushin_token(ima) == "r-hanaH-3", x)
    koushin_shita("hanaH", 4, nokori=-60, owari=-30)
    with N.jou:
        N.mukou.add("a-hanaH-4")
    x = kaeru("soraH")
    miru(k, "ログインそのものの期限が過ぎていれば、替えられる", x.get("status") == "switched" and koushin_token(ima) == "r-soraH-1", x)
    koushin_shita("hanaH", 5, nokori=60)
    with N.jou:
        N.mukou.add("a-hanaH-5")
        N.ban["hanaH"] = 6
    b = Buhin(h, own)
    b.matsu("ready")
    tsuika(b, "claude", "hanaH", ban=6, profile_id=pid["hanaH"])         # 画面で、もう一度ログインした
    b.shimeru()
    x = kaeru("soraH")
    miru(k, "画面でログインし直した物が控えにあれば、替えられて、控えも残る", x.get("status") == "switched" and koushin_token(hikae(own, pid["hanaH"])) == "r-hanaH-6", x)
    login("claude", h / ".claude", "yosoH")      # 名前は soraH のまま、登録していない人のトークンが入った
    moto = yomu(h / ".claude.json")
    kaku(h / ".claude.json", {**moto, "oauthAccount": {"accountUuid": "soraH", "emailAddress": "soraH@example.test"}})
    x = kaeru("soraH")
    miru(k, "登録していない人のログインも、上書きしない", x.get("error_code") == "cli_account.error.live_login_unregistered" and koushin_token(ima) == "r-yosoH-1", x)
    del moto["oauthAccount"]
    kaku(h / ".claude.json", moto)
    x = kaeru("soraH")
    miru(k, "名前の無いログインも、上書きしない", x.get("error_code") == dame and koushin_token(ima) == "r-yosoH-1", x)


def mcp(ba: Path) -> None:
    """MCP とプラグインのログインは、アカウントの物ではない"""
    k, h = "MCP のログイン", ie(ba)
    ima = h / ".claude/.credentials.json"
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    pid = touroku(b, "claude", "hanaI", "soraI")
    b.tanomu("account.switch", provider="claude", profile_id=pid["hanaI"])
    kaku(ima, {**yomu(ima), "mcpOAuth": {"srv|1": {"accessToken": "m1"}}, "pluginSecrets": {"p": {"k": "v1"}}, "organizationUuid": "org-hanaI"})
    b.tanomu("account.switch", provider="claude", profile_id=pid["soraI"])
    o = yomu(ima)
    miru(k, "足したばかりのアカウントに替えても残る", koushin_token(ima) == "r-soraI-1" and o.get("mcpOAuth") == {"srv|1": {"accessToken": "m1"}} and o.get("pluginSecrets") == {"p": {"k": "v1"}}, o)
    miru(k, "アカウントに付く項目は、前のアカウントの物を残さない", "organizationUuid" not in o, o)
    o.pop("pluginSecrets", None)
    kaku(ima, {**o, "mcpOAuth": {"srv|1": {"accessToken": "m2"}, "srv|2": {"accessToken": "n1"}}})       # 1 つは CLI が更新し、1 つは足した
    b.tanomu("account.switch", provider="claude", profile_id=pid["hanaI"])
    o = yomu(ima)
    miru(k, "元のアカウントに戻しても、古い物に戻らず、足した物も残る", koushin_token(ima) == "r-hanaI-1"
         and o.get("mcpOAuth") == {"srv|1": {"accessToken": "m2"}, "srv|2": {"accessToken": "n1"}}, o)
    miru(k, "使用中に無い物は、控えの物が残る", o.get("pluginSecrets") == {"p": {"k": "v1"}}, o)
    miru(k, "アカウントに付く項目は、控えから戻る", o.get("organizationUuid") == "org-hanaI", o)
    b.shimeru()


def kakenai(ba: Path) -> None:
    """控えのファイルを書けない"""
    k, h, own = "控えを書けない", ie(ba), ba / "own"
    b = Buhin(h, own)
    b.matsu("ready")
    p = hikae(own, touroku(b, "claude", "hanaJ", nokori=-60)["hanaJ"])
    with tsukamu(p):
        g = gyou(b.tanomu("account.usage"), "hanaJ")
    miru(k, "書けなければ、更新を頼まない", g.get("state") == "error" and not koushin("J"), (g, koushin("J")))
    g = gyou(b.tanomu("account.usage"), "hanaJ")
    miru(k, "書けるようになれば、更新して枠が出る", g.get("state") == "ok" and koushin("J") == [("r-hanaJ-1", "ok")], (g, koushin("J")))
    for ai, na, nagasa in (("codex", "umiJ", 3.), ("claude", "soraJ", 14.)):
        p = hikae(own, touroku(b, ai, na, nokori=-60)[na])
        with N.jou:
            N.osoi[na] = 1.5
        n = b.okuru("account.usage", provider=ai)
        N.matsu(na)                              # 更新を頼んだあと、返事が来る前
        with tsukamu(p):
            time.sleep(nagasa)
        b.uketoru(n)
        g = gyou(b.tanomu("account.usage", provider=ai), na)
        okutta = [x for x in koushin("J") if na in x[0]]
        miru(k, f"更新のあとに {nagasa:g} 秒書けなくても、新しいトークンを失わない", g.get("state") == "ok" and okutta == [(f"r-{na}-1", "ok")] and koushin_token(p) == f"r-{na}-2",
             (g, okutta, koushin_token(p)))
    b.shimeru()


def okiba(ba: Path) -> None:
    """mycmux の置き場が消える"""
    k, h, own, my = "mycmux の置き場", ie(ba), ba / "own", ba / "mycmux"
    b = Buhin(h, my)
    b.matsu("ready")
    pid = touroku(b, "claude", "hanaK", "soraK") | touroku(b, "codex", "umiK")
    b.tanomu("account.switch", provider="claude", profile_id=pid["hanaK"])
    b.shimeru()
    for x in ("goaldesk_store.json", "accounts.lock"):
        (my / x).unlink(missing_ok=True)

    def utsusu(saki: Path) -> int:
        a = [str(EXE), "--home", str(h), "--own", str(saki), "--shared", str(my), "--copy"]
        return subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, timeout=30).returncode
    ugo = h / UGOITEIRU
    ugo.write_text("", encoding="utf-8")
    kode = utsusu(ba / "own2")
    miru(k, "mycmux が動いている間も、控えを取れる", kode == 0 and all(hikae(ba / "own2", x).is_file() for x in pid.values()), kode)
    p = hikae(my, pid["soraK"])
    p.write_text(p.read_text(encoding="utf-8").replace("r-soraK-1", "r-soraK-2"), encoding="utf-8")      # mycmux が更新した
    utsusu(ba / "own2")
    miru(k, "取り直すと、控えが新しくなる", koushin_token(hikae(ba / "own2", pid["soraK"])) == "r-soraK-2")
    p.write_text(p.read_text(encoding="utf-8").replace("r-soraK-2", "r-soraK-1"), encoding="utf-8")
    ugo.unlink()

    b = Buhin(h, own, my)
    r = b.matsu("ready")
    my.rename(ba / "keshita_mycmux")             # データごと消した
    login("claude", h / ".claude", "hanaK")      # Claude Code がログインのファイルを書いた
    x = b.matsu("gone", 40)
    try:
        kode = b.p.wait(20)
    except subprocess.TimeoutExpired:
        kode = None
    miru(k, "置き場が消えたら、何も書かずに終わる", r.get("shared") is True and kode == 0 and not my.exists(), (r, x, kode, my.exists()))
    miru(k, "GoalDesk の控えは消えない", all(hikae(own, x).is_file() for x in pid.values()) and len(yomu(own / "cli_accounts.json")["profiles"]) == 3, list((own / "cli_account_snapshots").glob("*")))
    b.shimeru(5)
    b = Buhin(h, own, my)
    r = b.matsu("ready")
    u = b.tanomu("account.usage")
    miru(k, "起動し直すと、控えの方で全部使える", r.get("shared") is False and all(gyou(u, n).get("state") == "ok" for n in pid), u)
    b.shimeru()

    b = Buhin(h, my)                             # mycmux の置き場に、別のアカウントだけがある
    b.matsu("ready")
    touroku(b, "claude", "yosoK")
    b.shimeru()
    (my / "goaldesk_store.json").unlink(missing_ok=True)
    (my / "accounts.lock").unlink(missing_ok=True)
    utsusu(ba / "own2")
    miru(k, "控えと 1 つも合わない登録簿では、控えを消さない", all(hikae(ba / "own2", x).is_file() for x in pid.values()) and len(yomu(ba / "own2/cli_accounts.json")["profiles"]) == 3)


def namae_nashi(ba: Path) -> None:
    """Codex に API キーでログインしている"""
    k, h = "Codex の API キー", ie(ba)
    p = h / ".codex/auth.json"
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    pid = touroku(b, "codex", "umiL")["umiL"]
    kaku(p, {"auth_mode": "apikey", "OPENAI_API_KEY": "sk-kensa", "tokens": None})
    x = b.tanomu("account.switch", provider="codex", profile_id=pid)
    miru(k, "API キーのログインは、上書きしない", x.get("error_code") == "cli_account.error.live_login_nameless" and yomu(p).get("OPENAI_API_KEY") == "sk-kensa", x)
    p.unlink()                                   # codex logout
    x = b.tanomu("account.switch", provider="codex", profile_id=pid)
    miru(k, "ログアウトすれば、替えられる", x.get("status") == "switched" and koushin_token(p) == "r-umiL-1", x)
    b.shimeru()


def shinaoshi(ba: Path) -> None:
    """使用中のアカウントで、画面からログインし直した"""
    k, h = "ログインし直し", ie(ba)
    b = Buhin(h, ba / "own")
    b.matsu("ready")
    for ai, na, p in (("claude", "hanaM", h / ".claude/.credentials.json"), ("codex", "umiM", h / ".codex/auth.json")):
        pid = touroku(b, ai, na)[na]
        b.tanomu("account.switch", provider=ai, profile_id=pid)
        time.sleep(2.5)                          # Codex は、ファイルの時刻と 2 秒より離れていれば、控えの方が新しいと見る
        with N.jou:
            N.ban[na] = 2
        tsuika(b, ai, na, ban=2, profile_id=pid)
        x = b.tanomu("account.switch", provider=ai, profile_id=pid)
        miru(k, f"{ai}: 新しいログインが、使用中に入る", x.get("status") == "switched" and koushin_token(p) == f"r-{na}-2", (x, koushin_token(p)))
        x = b.tanomu("account.switch", provider=ai, profile_id=pid)
        miru(k, f"{ai}: もう一度頼んでも、替えない", x.get("status") == "already_active", x)
    pid = touroku(b, "claude", "kariM")["kariM"]
    x = b.tanomu("account.switch", provider="claude", profile_id=pid, only_if_signed_out=True)
    miru(k, "「使用中の物が無いときだけ」と頼むと、使用中の物を替えない", x.get("error_code") == "cli_account.error.already_signed_in" and koushin_token(h / ".claude/.credentials.json") == "r-hanaM-2", x)
    moto = (h / ".claude.json").read_bytes()
    (h / ".claude.json").write_bytes(b"{ kowareta")      # CLI が書いている途中で、読めない
    x = b.tanomu("account.switch", provider="claude", profile_id=pid, only_if_signed_out=True)
    miru(k, "使用中のログインを読めないときも、替えない", x.get("error_code") == "cli_account.error.already_signed_in" and koushin_token(h / ".claude/.credentials.json") == "r-hanaM-2", x)
    (h / ".claude.json").write_bytes(moto)
    x = b.tanomu("account.switch", provider="grok", profile_id=touroku(b, "grok", "kumoM")["kumoM"], only_if_signed_out=True)
    miru(k, "使用中の物が無ければ、使い始める", x.get("status") == "switched" and (h / ".grok/auth.json").is_file(), x)
    (h / ".claude/.credentials.json").unlink()   # 名前だけが残った
    pid = touroku(b, "claude", "soraM")["soraM"]
    x = b.tanomu("account.switch", provider="claude", profile_id=pid)
    miru(k, "ログインのファイルが無くても、替えられる", x.get("status") == "switched" and koushin_token(h / ".claude/.credentials.json") == "r-soraM-1", x)
    b.shimeru()


SHINARIO: dict[str, Callable[[Path], None]] = {f.__name__: f for f in (kasanari, tochuu, hikaerarenai, mcp, kakenai, okiba, namae_nashi, shinaoshi)}


if __name__ == "__main__":
    raise SystemExit("tooshi.py から動かす。例: python -X utf8 kensa/tooshi.py " + " ".join(SHINARIO))
