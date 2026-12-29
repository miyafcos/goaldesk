"""GoalDesk を初めて入れる PC (CLI も記録も無い) で、サーバーを起動して画面を開く。

    python -X utf8 kensa/kensa_massara.py [--gamen]

アプリに入れる Python (dekita/) があれば、それで動かす。アカウントの部品の検査用ビルド (accounts/README.md) があれば、一緒に動かす。
--gamen   ブラウザ (見えない Edge か Chrome) で主な画面を PC と iPhone の幅で開き、dekita/gamen/ に画像を残す
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from kensa_dai import BOT, ERAA, GAZOU, PORT, PYTHON, WIN, R, ichiji, kankyou, katazuke, ko, matsu, miru, owari, tomeru, utsusu

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
BUHIN = R / "accounts/target/kensa/debug" / ("goaldesk-accounts" + (".exe" if WIN else ""))      # アカウントの部品の、検査用ビルド


def gamen() -> None:
    from playwright.sync_api import sync_playwright
    GAZOU.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge" if WIN else "chrome", headless=True)
        for na, k in (("pc", {"viewport": {"width": 1280, "height": 800}}), ("iphone", {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "has_touch": True, "is_mobile": True, "user_agent": IPHONE})):
            g = b.new_context(**k).new_page()    # type: ignore[arg-type]
            err: list[str] = []
            yonda = [False]                      # 読み込み直すと、途中の通信が切れる。それは失敗に数えない
            g.on("pageerror", lambda e, l=err: l.append(str(e)[:300]))
            g.on("console", lambda m, l=err, y=yonda: l.append("console: " + m.text[:300]) if m.type == "error" and (y[0] or "Failed to fetch" not in m.text) else None)
            w = ""
            for h in ("ban", "goal", "bot", "log", "settei/akaunto", "settei/ai", "settei/skill"):
                yonda[0] = False
                g.goto(f"http://127.0.0.1:{PORT}/#{h}")
                g.reload()
                yonda[0] = True
                g.wait_for_timeout(1500)
                g.screenshot(path=str(GAZOU / f"{na}_{h.replace('/', '_')}.png"))
                w += g.evaluate("document.body.innerText")
            miru(f"{na}: 画面のエラーが無い", not err, err)
            if BUHIN.is_file():
                miru(f"{na}: CLI が無ければ、アカウントを足す所に、入れる物を書く", "claude・codex・grok が、この PC に入っていない" in w)
            miru(f"{na}: 画面に、この PC の本人の名前や mycmux が出ない", Path.home().name not in w and "mycmux" not in w, next((w[max(0, m.start() - 200):m.end() + 200] for m in re.finditer(re.escape(Path.home().name) + "|mycmux", w)), ""))
        b.close()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    t, ne, py = time.monotonic(), ichiji(), PYTHON if PYTHON.is_file() else Path(sys.executable)
    env, saki = kankyou(ne), ne / "Users/taro/GoalDesk/server"
    if BUHIN.is_file():
        env["GOALDESK_AKAUNTO"] = str(BUHIN)
    utsusu(saki)
    log = saki / f"data/log_{PORT}.txt"
    try:
        r = subprocess.run([str(py), "-X", "utf8", str(saki / "kidou.py"), "--iru"], env=env, cwd=saki, capture_output=True, encoding="utf-8", timeout=150)
        miru("サーバーが起動する", r.returncode == 0, (r.returncode, r.stdout[-600:], r.stderr[-1500:]))
        if r.returncode:
            return 1
        s, b = ko("/")
        m = re.search(rb"window\.IE=(\"[^\"]*\")", b)
        miru("画面が返る", s == 200 and len(b) > 500_000, (s, len(b)))
        miru("ホームの場所が、その PC の物になる", m and json.loads(m[1]).endswith("Users/taro"), m and m[1])
        s, b = ko("/api/hajime")
        h = json.loads(b) if s == 200 else {}
        miru("会話もゴールも無い", s == 200 and not h.get("kaiwa") and not (h.get("ki") or {}).get("goals"), (s, str(h)[:600]))
        bl = saki / f"bot/data/log_{BOT}.txt"
        miru("bot のサーバーも起動する", matsu(lambda: bl.is_file() and "http://" in bl.read_text(encoding="utf-8", errors="replace"), 40), bl.read_text(encoding="utf-8", errors="replace")[-1500:] if bl.is_file() else "記録が無い")
        if "--gamen" in sys.argv:
            gamen()
        time.sleep(12)                           # 裏の処理が 1 回りするのを待つ
        w = log.read_text(encoding="utf-8", errors="replace")
        miru("サーバーの記録に、エラーが無い", not ERAA.search(w), w[-3000:])
        soto = [str(p.relative_to(ne)) for p in (ne / "Users/taro").rglob("*") if p.is_file() and not {"GoalDesk", "Temp", "Library", "Caches"} & set(p.parts)]
        miru("GoalDesk の置き場の外には、何も書かない", not soto, soto[:10])
    finally:
        tomeru(saki, py, env)
        miru("止まる", matsu(lambda: ko("/ping")[0] == 0, 20))
        katazuke(ne)
        shutil.rmtree(ne, ignore_errors=True)
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
