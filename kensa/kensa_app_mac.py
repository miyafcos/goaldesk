"""GoalDesk.app を一時フォルダにコピーし、まっさらな Mac として、開く・新しくする・止める、を通す。Mac だけ。

    dekita/mac/python/bin/python3.12 -B -X utf8 kensa/kensa_app_mac.py [--mado]

先に、scripts/mac.sh と、アカウントの部品の検査用ビルド (accounts/README.md) を済ませておく。
本物のホームフォルダ・本物の Keychain・動いている GoalDesk のポートは使わない。アカウントの部品は、Keychain を使わない検査用ビルドに替える。
--mado   ウィンドウを開いて、閉じずに動き続けるかを見る (その Mac の画面に出る)
"""
from __future__ import annotations

import json
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from kensa_dai import BOT, ERAA, PORT, R, ichiji, kakikaeru, kankyou, katazuke, ko, matsu, miru, owari, ugoku


def tooshi(ne: Path, env: dict[str, str]) -> None:
    app = ne / "Applications/GoalDesk.app"
    app.parent.mkdir()
    subprocess.run(["ditto", str(R / "dekita/GoalDesk.app"), str(app)], check=True)
    miru("署名が正しい", subprocess.run(["codesign", "--verify", "--strict", str(app)]).returncode == 0)
    s0 = app / "Contents/Resources/server"
    kakikaeru(s0)
    shutil.copy2(R / "accounts/target/kensa/debug/goaldesk-accounts", app / "Contents/MacOS/goaldesk-accounts")
    k = json.loads((s0 / "_ichiran.json").read_text(encoding="utf-8"))
    deta = ne / "Users/taro/Library/Application Support/GoalDesk"
    deta.mkdir(parents=True)
    (deta / "settei.json").write_text(json.dumps({"port": PORT}), encoding="utf-8")
    exe, server = app / "Contents/MacOS/GoalDesk", deta / "server"

    def ura() -> int:
        return subprocess.run([str(exe), "--ura"], env=env, timeout=200).returncode

    def han() -> str:
        m = re.search(rb"kensa-han-(\w+)", ko("/")[1])
        return m[1].decode() if m else ""

    def kaeru(h: str) -> None:
        w = re.sub(r"\n<!-- kensa-han-\w+ -->\n$", "", (s0 / "pc.html").read_text(encoding="utf-8"))
        (s0 / "pc.html").write_text(f"{w}\n<!-- kensa-han-{h} -->\n", encoding="utf-8")
        (s0 / "_ichiran.json").write_text(json.dumps({**k, "han": h}), encoding="utf-8")

    def yomu(p: Path) -> str:
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

    def python_no_naka() -> set[tuple[str, int, int]]:
        """アプリに入れてある Python のファイルと、大きさ・更新日時"""
        return {(str(p), (s := p.stat()).st_size, s.st_mtime_ns) for p in (app / "Contents/Resources/python").rglob("*") if p.is_file()}

    mae = python_no_naka()
    kaeru("a1")
    c = ura()
    miru("アプリが、入れてあるサーバーを起動する", c == 0 and han() == "a1", (c, han(), yomu(deta / "kidou.log")[-1500:], yomu(server / f"data/log_{PORT}.txt")[-1500:]))
    l = [p for p in ugoku(ne) if "python" in p.name()]
    miru("動いている Python は、全部アプリに入れてある物", l and all(p.exe().startswith(str(app)) for p in l), [p.exe() for p in l])
    s, b = ko("/api/hajime")
    miru("画面のデータが返り、会話もゴールも無い", s == 200 and not json.loads(b).get("kaiwa"), (s, b[:300]))
    ko("/api/settei/waku?kiku=hiraita")          # 設定の画面を開いたとき
    w = matsu(lambda: (r := json.loads(ko("/api/settei/waku")[1] or b"{}")).get("mycmux") == 2 and r, 30)
    miru("アプリに入れてあるアカウントの部品につながる", w and any(p.name() == "goaldesk-accounts" for p in ugoku(ne)), ko("/api/settei/waku")[1][:500])
    miru("bot のサーバーも起動する", matsu(lambda: "http://" in yomu(server / f"bot/data/log_{BOT}.txt"), 40), yomu(server / f"bot/data/log_{BOT}.txt")[-1500:])
    time.sleep(12)                               # 裏の処理が 1 回りするのを待つ
    w = yomu(server / f"data/log_{PORT}.txt")
    miru("サーバーの記録に、エラーが無い", not ERAA.search(w), w[-2500:])
    (server / "data/kensa_no_deta.txt").write_text("残る", encoding="utf-8")
    kaeru("b2")
    c = ura()
    miru("アプリを新しい版に入れ替えて開くと、サーバーも入れ替わり、データは残る", c == 0 and han() == "b2" and (server / "data/kensa_no_deta.txt").is_file(), (c, han()))
    ima = {p.pid for p in ugoku(ne)}
    c = ura()
    miru("同じ版を、もう一度開いても、入れ直さない", c == 0 and ima and ima == {p.pid for p in ugoku(ne)})
    if "--mado" in sys.argv:
        p = subprocess.Popen([str(exe)], env={**env, "GOALDESK_KENSA": str(ne / "link.txt")})
        time.sleep(12)
        miru("ウィンドウが開いたままになる", p.poll() is None, p.poll())
        p.send_signal(signal.SIGTERM)
        p.wait(20)
    c = subprocess.run([str(exe), "--tomeru"], env=env, timeout=100).returncode
    miru("--tomeru で、サーバーが止まる", c == 0 and matsu(lambda: ko("/ping")[0] == 0, 20) and matsu(lambda: not ugoku(ne), 20), (c, [p.cmdline() for p in ugoku(ne)]))
    kaita = {x[0].split("/python/", 1)[1] for x in mae ^ python_no_naka()}
    miru("アプリの中には、何も書き込んでいない。書き込むと、署名が合わなくなる", not kaita and not list(s0.rglob("__pycache__")), (len(kaita), sorted(kaita)[:6]))


def main() -> int:
    t, ne = time.monotonic(), ichiji()
    try:
        tooshi(ne, kankyou(ne))
    finally:
        print("残した", ne) if "--nokosu" in sys.argv else katazuke(ne)
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
