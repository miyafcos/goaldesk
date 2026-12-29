"""ふつうのターミナルで動いているセッションを GoalDesk に移す、を偽の Claude と偽のターミナルで通す。ウィンドウは出さない。Windows と Mac で動く。

    python -X utf8 kensa/kensa_hoka.py [--nokosu]
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from kensa_dai import WIN, Dai, dai, ima, matsu, miru, nise, owari, rep, ryou, tanomu, ugoku, zenbu

NA = "Alacritty" if WIN else "kitty"


def hanasu(c: list[str]) -> None:
    """c を、見えないコンソールで起動して、自分はすぐ終わる。この検査を mycmux の中で流していても、mycmux の外で動いている物に見えるように"""
    if WIN:
        si = subprocess.STARTUPINFO()            # type: ignore[attr-defined]
        si.dwFlags, si.wShowWindow = 1, 0
        subprocess.Popen(c, startupinfo=si, creationflags=0x10 | 0x01000000)
    else:
        subprocess.Popen(c, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def hiraku(d: Dai, w: str, n: int, byou: float = 30, furui: bool = False, kotae: bool = True) -> tuple[Path, dict[str, Any]]:
    """偽のターミナルで claude を起動して、一覧に出て、kotae なら 1 つ目の返事が出るのを、byou 秒まで待つ。furui = Windows の昔からのコンソールで動かす。(claude の終わり方が書かれるファイル, セッション)"""
    t = d.ne / ("alacritty.exe" if WIN else "kitty")
    if not t.exists():
        shutil.copy2(nise("nise_tanmatsu"), t)
    f, mae = d.ne / f"owari_{n}.txt", set(ima())
    c = [str(d.ie / ".local/bin" / ("claude.exe" if WIN else "claude")), "--model", "claude-opus-5-6", "--effort", "medium", w]
    subprocess.run([sys.executable, "-X", "utf8", __file__, "--hanasu", str(t), *([] if WIN else ["/usr/bin/script", "-q", "/dev/null"]), *c], env={**d.env, "NISE_TANMATSU": str(f), **({"NISE_FURUI": "1"} if furui else {})}, cwd=d.ie / "shigoto", check=True, timeout=30)
    z = matsu(lambda: next((z for i, z in ima().items() if i not in mae and z.get("soto") == NA and (rep(i) or not kotae)), None), byou)
    if not z:
        raise SystemExit(f"ターミナルのセッションが一覧に出ない: {ima()}\n{d.log()[-1500:]}")
    return f, z


def riyuu(i: str) -> str:
    """まだ移せない理由"""
    return next((x[1] for x in (zenbu().get("hiki") or {}).get("l") or [] if x[0] == i), "")


def okuru(i: str, w: str) -> dict[str, Any]:
    """画面と同じく、見ていたターミナルと会話の番号 (tsu) を付けて送る"""
    return tanomu("/api/okuru", s=i, w=w, tsu=ima().get(i, {}).get("tsu", ""))


def utsutta(i: str) -> bool:
    z = ima().get(i, {})
    return bool(z.get("ji") and z.get("yasu"))


def tooshi(d: Dai) -> None:
    bun = "ターミナルで始めた仕事"
    f, z = hiraku(d, bun, 1)
    i, pid = z["id"], int(z["tsu"].split(":")[1])
    miru("ふつうのターミナルのセッションが、一覧に出る", not z.get("ji") and bun in str(rep(i)), z)
    miru("ほかのターミナルのセッションに、CTX と総額が出る", ryou(i).get("bu") == 10 and ryou(i).get("gaku", 0) >= .01, ryou(i))
    r = tanomu("/api/hikkoshi", k="hajimeru")
    miru("mycmux が無ければ、mycmux から移す頼みは断る", not r["ok"], r)
    r = tanomu("/api/hikkoshi", k="hoka")
    miru("ほかのターミナルから移し始める", r["ok"] and "1 件" in r["w"], r)
    miru("移すと、休んでいるセッションとして残る", matsu(lambda: utsutta(i), 40), (ima().get(i), zenbu().get("hiki"), d.log()[-1200:]))
    miru("元のプロセスは終わり、ターミナルは残る", matsu(lambda: not psutil.pid_exists(pid), 15) and matsu(f.is_file, 5) and any(p.name().lower().startswith(NA.lower()) for p in ugoku(d.ne)), (psutil.pid_exists(pid), f.exists()))
    if WIN:                                      # Mac では SIGTERM を送る。本物の Claude は、それを受けて片付ける
        miru("自分で片付けて終わっている", not (d.ie / f".claude/sessions/{pid}.json").exists(), f.read_text(encoding="utf-8") if f.is_file() else "")
    n = len(rep(i))
    r = okuru(i, "続きの仕事")
    miru("返事を書くと、GoalDesk の中で続きから動く", r["ok"] and matsu(lambda: len(rep(i)) > n and "続きの仕事" in rep(i)[-1], 40), (r, rep(i), d.log()[-1200:]))
    x = matsu(lambda: (y := ima().get(i, {})).get("ji") and not y.get("yasu") and y, 10) or ima().get(i, {})
    miru("モデルと effort を引き継ぐ", x.get("mid") == "claude-opus-5-6" and x.get("ef") == "medium" and not x.get("yasu"), x)
    miru("名前が変わらない", x.get("t") == z["t"] == bun, (z["t"], x.get("t")))
    miru("CTX と総額は、移す前の分から続く", ryou(i).get("bu") == 10 and ryou(i).get("gaku", 0) >= .02, ryou(i))

    f, z = hiraku(d, "SLEEP: 1", 2)
    j, pid2 = z["id"], int(z["tsu"].split(":")[1])
    if not WIN:                                  # Mac では、ほかのターミナルに打てない
        n = len(rep(j))
        r = okuru(j, "Mac の返事")
        miru("返事を書くと、そのセッションだけが GoalDesk に移る", r["ok"] and matsu(lambda: len(rep(j)) > n and ima().get(j, {}).get("ji"), 40) and not psutil.pid_exists(pid2), (r, rep(j), ima().get(j)))
        z = hiraku(d, "SLEEP: 90", 3, kotae=False)[1]
        o, pid3 = z["id"], int(z["tsu"].split(":")[1])
        matsu(lambda: ima().get(o, {}).get("st") == "ugo", 15)
        r = okuru(o, "割り込む返事")
        miru("作業中なら、返事を送らずに理由を出す", not r["ok"] and "作業しているか" in r["w"] and psutil.pid_exists(pid3), (r, ima().get(o)))
        r = tanomu("/api/tomeru", s=o, tsu=ima()[o]["tsu"])
        miru("「止める」を押すと、止めて GoalDesk に移る", r["ok"] and "移した" in r["w"] and matsu(lambda: utsutta(o), 15) and not psutil.pid_exists(pid3), (r, ima().get(o), d.log()[-900:]))
        r = okuru(o, "止めたあとの続き")
        return miru("そのあと、続きから動く", r["ok"] and matsu(lambda: rep(o) and "止めたあとの続き" in rep(o)[-1], 40), (r, rep(o), d.log()[-900:]))
    r = okuru(j, "SLEEP: 14")
    miru("ほかのターミナルのセッションに、移さなくても返事を書ける", r["ok"], r)
    tanomu("/api/hikkoshi", k="hoka")
    miru("作業中の物は、終わるまで待つ", matsu(lambda: riyuu(j) == "作業中", 12) and psutil.pid_exists(pid2), zenbu().get("hiki"))
    tanomu("/api/hikkoshi", k="yameru")
    miru("やめると、元のまま動いている", matsu(lambda: ima().get(j, {}).get("st") != "ugo", 25) and psutil.pid_exists(pid2) and not utsutta(j), ima().get(j))
    okuru(j, "KAKI: 書きかけの文")
    matsu(lambda: ima().get(j, {}).get("st") != "ugo", 15)
    tanomu("/api/hikkoshi", k="hoka")
    miru("入力欄に書きかけがあれば、移さない", matsu(lambda: "書きかけ" in riyuu(j), 40) and psutil.pid_exists(pid2), (riyuu(j), ima().get(j)))
    tanomu("/api/hikkoshi", k="yameru")

    z = hiraku(d, "OSOI: 14", 3)[1]
    o, pid3, t, nai = z["id"], int(z["tsu"].split(":")[1]), time.time(), [0.0, 0.0]      # nai = 一覧に無くなった時刻と、いちばん長かった秒
    tanomu("/api/hikkoshi", k="hoka")
    while time.time() - t < 70 and not (utsutta(o) and not psutil.pid_exists(pid3)):
        nai[0] = 0.0 if o in ima() else nai[0] or time.time()
        nai[1] = max(nai[1], time.time() - nai[0] if nai[0] else 0)
        time.sleep(.3)
    miru("終わるのに 14 秒かかっても、一覧から消えずに移る", utsutta(o) and nai[1] < 4 and time.time() - t > 13, (ima().get(o), nai, d.log()[-1200:]))
    n = len(rep(o))
    r = okuru(o, "遅かった物の続き")
    miru("そのあと、続きから動く", r["ok"] and matsu(lambda: len(rep(o)) > n and "遅かった物の続き" in rep(o)[-1], 40), (r, rep(o), d.log()[-900:]))
    tanomu("/api/hikkoshi", k="yameru")

    l = []
    for n, w in ((4, "ASKK"), (5, "ASK")):       # 質問を開いている 2 つ。はじめの方は、答えかけている
        z = hiraku(d, f"{w} の前の仕事", n)[1]
        r = okuru(z["id"], w)
        miru(f"質問が開く ({w})", r["ok"] and matsu(lambda i=z["id"]: ima().get(i, {}).get("st") == "toi", 25), (r, ima().get(z["id"])))
        l.append((z["id"], int(z["tsu"].split(":")[1])))
    tanomu("/api/hikkoshi", k="hoka")
    (a, pid4), (b, pid5) = l
    miru("質問に答えかけていれば、移さない", matsu(lambda: "答えかけている" in riyuu(a), 60) and psutil.pid_exists(pid4), (riyuu(a), ima().get(a)))
    miru("開いただけの質問なら移り、質問は画面に残る", matsu(lambda: utsutta(b) and not psutil.pid_exists(pid5), 60) and ima()[b].get("st") == "toi", (riyuu(b), ima().get(b), d.log()[-1200:]))
    tanomu("/api/hikkoshi", k="yameru")


def main() -> int:
    t = time.monotonic()
    try:
        with dai() as d:
            tooshi(d)
    finally:
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(hanasu(sys.argv[2:]) if sys.argv[1:2] == ["--hanasu"] else main())
