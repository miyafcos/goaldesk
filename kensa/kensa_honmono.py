"""本物の Claude Code を GoalDesk で動かし、始める・送る・答える・止める・モデルを替える・別のセッションを始める・ターミナルから移す、を通す。Windows だけ。

    python -X utf8 kensa/kensa_honmono.py [Claude Code の実行ファイル] [--vim] [--fullscreen] [--nokosu]      ファイルを書かなければ、~/.local/bin/claude.exe

AI にはつながない。返事は 127.0.0.1 の偽の API (nise_api.py) が返す。ホーム・設定・API キーは偽物で、ほかの宛先への通信は、待つ相手のいないプロキシ (127.0.0.1:9) へ向ける。
実行ファイルは一時フォルダへコピーして使う (約 330 MB)。止める物を、一時フォルダから起動した物だけに限るため。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import kensa_dai as KD
import nise_api
import psutil
from kensa_dai import WIN, Dai, dai, ima, matsu, owari, rep, tanomu, ugoku, zenbu
from kensa_hoka import hiraku, okuru, utsutta

KAGI = "-".join(["sk", "ant", "api03", *["dummy"] * 4, "0123456789abcdefghij"])      # 偽物。続けて書くと、GitHub に上げる前の検査が本物と見分けられない
BASH = Path("C:/Program Files/Git/bin/bash.exe")      # AI がコマンドを動かすのに要る
CLI = '"$GOALDESK_PYTHON" -X utf8 "$GOALDESK_CLI" '
T0 = time.monotonic()


def miru(nani: str, ok: Any, sonota: Any = "") -> bool:
    """確かめて、途中経過も出す"""
    KD.miru(nani, ok, sonota)
    print(f"  {time.monotonic() - T0:4.0f} 秒 {'○' if ok else '×'} {nani}", flush=True)
    return bool(ok)


def junbi(d: Dai) -> None:
    """初めての案内とログインを済ませた状態にする。自動モードは、偽の API では安全の検査が動かないので使わない"""
    han = subprocess.run([str(d.ie / ".local/bin/claude.exe"), "--version"], env=d.env, capture_output=True, text=True, timeout=60).stdout.split(" ")[0]
    proj = {str(p).replace("\\", "/"): {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True, "projectOnboardingSeenCount": 9} for p in (d.ie, d.ie / "shigoto")}
    (d.ie / ".claude.json").write_text(json.dumps({
        "hasCompletedOnboarding": True, "theme": "dark", "numStartups": 9, "autoUpdates": False, "installMethod": "native", "lastOnboardingVersion": han,
        "customApiKeyResponses": {"approved": [KAGI[-20:]], "rejected": []}, "projects": proj}), encoding="utf-8")
    (d.ie / ".claude/settings.json").write_text(json.dumps({"editorMode": "vim" if "--vim" in sys.argv else "normal", "permissions": {"allow": ["Bash"], "defaultMode": "default", "disableAutoMode": "disable"}, "disableDeepLinkRegistration": "disable",
                                                                    **({"tui": "fullscreen"} if "--fullscreen" in sys.argv else {})}), encoding="utf-8")
    d.env |= {"ANTHROPIC_API_KEY": KAGI, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{nise_api.hajimeru()}", "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
              "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost", "CLAUDE_CODE_GIT_BASH_PATH": str(BASH)}
    print("Claude Code", han, *[x for x in sys.argv[1:] if x.startswith("--")], flush=True)


def kiroku(d: Dai, i: str) -> list[str]:
    """会話 i の記録にある、本人の言葉"""
    l = [json.loads(x) for f in (d.ie / ".claude/projects").glob(f"*/{i}*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    return [w for o in l if o.get("type") == "user" and not o.get("isMeta") and not (w := nise_api.ji(o["message"]["content"])).startswith("<") and w]


def henji(i: str, w: str, byou: float = 60) -> Any:
    """返事のどれかに w が入るのを待つ"""
    return matsu(lambda: any(w in x for x in rep(i)), byou)


def owatta(i: str, byou: float = 40) -> Any:
    return matsu(lambda: ima().get(i, {}).get("st") not in ("ugo", "mat", None), byou)


def gamen(d: Dai, i: str) -> str:
    """失敗したときに読む、いまの画面とサーバーの記録の終わり"""
    o = json.loads(KD.ko(f"/api/gamen?s={i}")[1] or b"{}")
    return "\n".join("".join(str(x[1]) for x in g) for g in o.get("g") or o.get("l") or [])[-1800:] + "\n" + d.log()[-900:]


def ai(d: Dai, i: str, w: str) -> dict[str, Any]:
    """会話 i の AI に、goaldesk_seki.py のコマンドを動かさせて、その答えを受け取る"""
    n = len(nise_api.KEKKA)
    r = okuru(i, f"RUN: {CLI}{w}")
    if not r["ok"] or not matsu(lambda: nise_api.KEKKA[n:], 90):
        return {"w": f"答えが来ない {r}\n{gamen(d, i)}"}
    owatta(i)
    s = nise_api.KEKKA[n]
    try:
        return dict(json.loads(s[s.index("{"):s.rindex("}") + 1]))
    except ValueError:
        return {"w": s}


def kagi(i: str, k: str) -> dict[str, Any]:
    """いま映っているターミナルの画面に、キーを 1 つ送る"""
    g = json.loads(KD.ko(f"/api/gamen?s={i}")[1] or b"{}")
    return tanomu("/api/kagi", s=i, k=k, mi=g.get("mi", ""), mo=g.get("mo", ""), tsu=ima().get(i, {}).get("tsu", ""))


def shitsumon(i: str, w: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """会話 i に質問を開かせて、中身が一覧に出るのを待つ。(送った結果, 一覧の行)

    Claude Code 2.1.358 は、PC が混んでいると、開いた質問を会話の記録に書かず、閉じたときに書くことがある。一覧には「答えを待っている」とだけ出て、本人はターミナルの画面のキーで答える (下の toi の最後)。ここでは Esc で閉じて、開き直させる"""
    r: dict[str, Any] = {}
    z: dict[str, Any] = {}
    for _ in range(6):
        r = okuru(i, w)
        z = r["ok"] and matsu(lambda: (y := ima().get(i, {})).get("st") in ("toi", "kaku") and y, 60) or {}
        if z.get("st") == "kaku":
            z = matsu(lambda: (y := ima().get(i, {})).get("st") == "toi" and y, 10) or {}
            if not z:
                print("       質問が会話の記録に書かれないので、Esc で閉じて、開き直す", kagi(i, "esc")["w"], flush=True)
                matsu(lambda: ima().get(i, {}).get("st") not in ("toi", "kaku", "ugo", "mat", None), 40)
                continue
        break
    return r, z


def toi(d: Dai, i: str, na: str) -> None:
    """会話 i に質問を開かせて、4 通りに答える。そのあと、ターミナルの画面のキーでも答える"""
    for w, shu, kotae, kekka in (("ASK", "選択肢で", [[0, [2]]], "乙"), ("ASK", "自分の言葉で", [[0, "自分で書いた答え"]], "自分で書いた答え"), ("ASK2", "いくつも選んで", [[0, [1, 3]]], "式"),
                                 ("ASK3", "2 つまとめて", [[0, "まとめて書いた答え"], [1, [2, 3]]], "図")):
        n = len(rep(i))
        r, z = shitsumon(i, w)
        r2 = tanomu("/api/kotaeru", s=i, toi=z["toi"]["id"], k=kotae, tsu=z.get("tsu", "")) if z else {"ok": False}
        miru(f"{na}: 開いた質問に、{shu}答えられる", r2["ok"] and matsu(lambda n=n, k=kekka: any(k in x for x in rep(i)[n:]), 60), (r, r2, rep(i)[n:], z.get("toi"), gamen(d, i)))
        owatta(i)
    n = len(rep(i))
    r, z = shitsumon(i, "ASK")
    r2 = kagi(i, "2") if z else {"ok": False}
    miru(f"{na}: 開いた質問に、ターミナルの画面のキーで答えられる", r2["ok"] and matsu(lambda: any("乙" in x for x in rep(i)[n:]), 60), (r, r2, rep(i)[n:], gamen(d, i)))
    owatta(i)


def ta(d: Dai, na: str, n: int, furui: bool) -> str:
    """ほかのターミナルで始めたセッションに、移さずに返事を書き、質問に答え、そのあと移す。会話の番号を返す"""
    hajime, mae, ato = f"{na}で始めた仕事", f"{na}に移す前の文", f"{na}から移したあとの文"
    f, z = hiraku(d, hajime, n, 90, furui)
    j, pid = z["id"], int(z["tsu"].split(":")[1])
    miru(f"{na}のセッションが、一覧に出る", not z.get("ji") and henji(j, hajime), z)
    owatta(j)
    r = okuru(j, mae)
    miru(f"{na}のセッションに、移さなくても返事を書ける", r["ok"] and henji(j, f"受け取った: {mae}"), (r, gamen(d, j)))
    owatta(j)
    if furui:                                    # 「↑」などが 2 桁になって字が欠けるので、質問と長い文は、読めずに断ることがある (README)
        n = len(rep(j))
        _, z = shitsumon(j, "ASK")
        r = tanomu("/api/kotaeru", s=j, toi=(z.get("toi") or {}).get("id", ""), k=[[0, [2]]], tsu=z.get("tsu", ""))
        time.sleep(1)
        miru(f"{na}で開いた質問は、答えられるか、何も押さずに断る", z and (matsu(lambda: any("乙" in x for x in rep(j)[n:]), 30) if r["ok"] else ima()[j]["st"] == "toi"), (r, gamen(d, j)))
        if not r["ok"]:
            r = kagi(j, "esc")
            miru(f"{na}で開いた質問を、画面から Esc を送って閉じられる", r["ok"] and matsu(lambda: ima()[j]["st"] not in ("toi", "ugo", "mat"), 40), (r["w"], ima().get(j)))
    else:
        nagai = "\n".join(f"{x} 行目。{na}でも、同じように届く。" for x in range(1, 31))
        r = okuru(j, nagai)
        miru(f"{na}のセッションにも、30 行の文が届く", r["ok"] and matsu(lambda: nagai in kiroku(d, j), 60), (r, [x[:300] for x in kiroku(d, j)[-2:]], gamen(d, j)))
        owatta(j)
        toi(d, j, na)
    r = tanomu("/api/hikkoshi", k="hoka")
    miru(f"{na}から移すと、元のプロセスが片付けて終わる", r["ok"] and matsu(lambda: utsutta(j), 90) and not psutil.pid_exists(pid) and matsu(f.is_file, 10) and not (d.ie / f".claude/sessions/{pid}.json").exists(),
         (r, ima().get(j), zenbu().get("hiki"), d.log()[-900:]))
    r = okuru(j, ato)
    miru(f"{na}から移した会話が、GoalDesk の中で続く", r["ok"] and henji(j, f"受け取った: {ato}", 90) and [x for x in kiroku(d, j) if x in (hajime, mae, ato)] == [hajime, mae, ato], (r, kiroku(d, j), gamen(d, j)))
    miru(f"{na}から移したセッションは、GoalDesk が起動した物になる", matsu(lambda: (y := ima().get(j, {})).get("ji") and not y.get("yasu"), 15), ima().get(j))
    owatta(j)
    return j


def tooshi(d: Dai) -> None:
    r = tanomu("/api/tanomu", w="はじめの仕事", n="はじめのセッション", ai="Claude")
    i = str(r.get("id") or "")
    miru("画面から、新しいセッションを始められる", r["ok"] and i and henji(i, "はじめの仕事", 90), (r, d.log()[-1500:]))
    owatta(i)
    r = okuru(i, "短い文")
    if not miru("1 行の文が届く", r["ok"] and henji(i, "受け取った: 短い文"), (r, gamen(d, i))):
        return                                   # 続けても、待つだけになる
    owatta(i)
    nagai = "\n".join(f"{x} 行目。長い文は、途中に区切りのキーを挟んで打つ。字が抜けても、増えてもいけない。" for x in range(1, 41))
    r = okuru(i, nagai)
    miru("40 行の文が、1 字も変わらずに届く", r["ok"] and matsu(lambda: nagai in kiroku(d, i), 60), (r, [x[:300] for x in kiroku(d, i)[-2:]], gamen(d, i)))
    owatta(i)

    toi(d, i, "GoalDesk のセッション")

    r = okuru(i, "NAGAI: 60")
    matsu(lambda: ima().get(i, {}).get("st") == "ugo", 30)
    time.sleep(4)                                # 返事の字が出始めるまで
    r2 = tanomu("/api/tomeru", s=i, tsu=ima().get(i, {}).get("tsu", ""))
    miru("作業を途中で止められる", r["ok"] and r2["ok"] and owatta(i, 20), (r, r2, ima().get(i), gamen(d, i)))
    r = okuru(i, "止めたあとの文")
    miru("止めたあとも、次の文が届く", r["ok"] and henji(i, "止めたあとの文"), (r, gamen(d, i)))
    owatta(i)

    r = tanomu("/api/kaeru", s=i, mo="claude-sonnet-5-6", ef="low", tsu=ima().get(i, {}).get("tsu", ""))
    okuru(i, "モデルを替えたあとの文")
    henji(i, "モデルを替えたあとの文")
    x = next((x for x in reversed(nise_api.KITA) if x[2] == "モデルを替えたあとの文"), None)
    miru("モデルと effort を替えられる", r["ok"] and x and "sonnet" in x[0] and x[1] == "low", (r, x, gamen(d, i)))
    owatta(i)

    if BASH.is_file():
        ko = ai(d, i, "start --text 子の仕事 --name 子のセッション")
        c = str(ko.get("id") or "")
        miru("AI が、別のセッションを始められる", c and matsu(lambda: c in ima(), 60), (ko, d.log()[-900:]))
        w = ai(d, i, f"wait {c} --seconds 60")
        miru("AI が、始めたセッションの返事を受け取れる", "子の仕事" in str((w.get("finished") or [{}])[0].get("replies")), w)
        s, w = ai(d, i, f"send {c} --text もう一つ"), ai(d, i, f"wait {c} --seconds 60")
        miru("AI が、始めたセッションに続けて頼める", "もう一つ" in str((w.get("finished") or [{}])[0].get("replies")), (s, w))
        w = ai(d, i, f"close {c}")
        miru("AI が、終わったセッションを閉じられる", matsu(lambda: c not in ima(), 30), w)

    r = [tanomu("/api/tojiru", s=x) for x in (i, ta(d, "ターミナル", 1, False), ta(d, "昔からのコンソール", 2, True))]
    miru("画面から閉じると、プロセスも終わる", all(x["ok"] for x in r) and matsu(lambda: not [p for p in ugoku(d.ne) if "claude" in p.name().lower()], 30), (r, [p.cmdline() for p in ugoku(d.ne)]))


def main() -> int:
    if not WIN:
        raise SystemExit("Windows だけで動く (Mac の Claude Code は、ホームを替えてもキーチェーンの本物のログインを読みにいく)")
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    t = time.monotonic()
    try:
        with dai(Path(a[0]) if a else Path.home() / ".local/bin/claude.exe", junbi) as d:
            assert re.search(r"goaldesk-kensa-", str(d.ie))
            tooshi(d)
    finally:
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
