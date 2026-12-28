"""検査用のインストーラーで、まっさらな PC (一時フォルダ) に GoalDesk を入れ、開く・新しくする・入れ直す・外す、を通す。Windows だけ。

    python -X utf8 kensa/kensa_app_win.py [--mado] [--nokosu]

先に、ふつうのビルド (scripts/win.py) と、アカウントの部品の検査用ビルド (accounts/README.md) を済ませておく。インストーラーを作るのに 2 分ほどかかる。
本物の置き場・スタートメニュー・ブラウザの設定・本番のポート・本物のホームフォルダは使わない。使うレジストリは HKCU/Software/GoalDesk_kensa だけで、終わりに消す。
--mado   ウィンドウも開いて確かめる (見えない別のデスクトップに出す。メモリを 0.4 GB ほど使う)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
import winreg
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil

from kensa_dai import BOT, ERAA, GAZOU, PORT, SERVER, R, aki, ichiji, kakikaeru, kankyou, katazuke, ko, matsu, miru, owari, ugoku

RJ, CDP = r"Software\GoalDesk_kensa", aki()


def yomu_rj(k: str, na: str = "") -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RJ + "\\" + k) as h:
            return str(winreg.QueryValueEx(h, na)[0])
    except OSError:
        return ""


def kesu_rj(k: str = RJ) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k) as h:
            l = [winreg.EnumKey(h, i) for i in range(winreg.QueryInfoKey(h)[0])]
    except OSError:
        return
    for x in l:
        kesu_rj(k + "\\" + x)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)


def mado(exe: Path, env: dict[str, str], tojiru: Callable[[], None]) -> None:
    """見えないデスクトップでアプリを開き、画面の中を CDP で見る。開いたまま tojiru を呼び、アプリが終わるのを待つ"""
    import win32con
    import win32process
    import win32service
    from playwright.sync_api import sync_playwright
    dt = win32service.CreateDesktop("goaldesk_kensa_app", 0, win32con.GENERIC_ALL, None)
    si = win32process.STARTUPINFO()
    si.lpDesktop = "goaldesk_kensa_app"
    e = {**env, "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={CDP}", "GOALDESK_KENSA": str(exe.parent / "hiraita.txt")}
    _, _, pid, _ = win32process.CreateProcess(None, f'"{exe}"', None, None, False, win32con.CREATE_NO_WINDOW, e, None, si)

    def tsunagu(pw: Any) -> Any:
        try:
            return pw.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP}", timeout=5000)
        except Exception:                        # noqa: BLE001  まだ開いていない
            return None

    with sync_playwright() as pw:
        b = matsu(lambda: tsunagu(pw), 60)
        miru("ウィンドウが開く", b, "WebView2 につながらない")
        if b:
            pg = b.contexts[0].pages[0]
            ok = matsu(lambda: pg.evaluate("location.href + '|' + (typeof AIKOTOBA)"), 40)
            miru("アプリの画面に、サーバーの画面が映る", ok and f"127.0.0.1:{PORT}" in ok, ok)
            GAZOU.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(GAZOU / "app_win.png"))
            b.close()
    tojiru()
    miru("アプリが終わっている", matsu(lambda: not psutil.pid_exists(pid), 30), pid)
    dt.CloseDesktop()


def honmono() -> list[bool]:
    h = Path.home() / "AppData"
    return [p.exists() for p in (h / "Local/GoalDesk", h / "Local/Programs/GoalDesk", h / "Roaming/Microsoft/Windows/Start Menu/Programs/GoalDesk.lnk")]


def tooshi(ne: Path, env: dict[str, str]) -> None:
    t, mae_honmono, kumu = time.monotonic(), honmono(), ne / "kumu/server"
    shutil.copytree(SERVER, kumu, ignore=shutil.ignore_patterns("__pycache__", "data"))
    kakikaeru(kumu)
    k = json.loads((kumu / "_ichiran.json").read_text(encoding="utf-8"))
    deta, oki = ne / "Users/taro/AppData/Local/GoalDesk", ne / "ireru/Programs/GoalDesk"
    for d in (deta, ne / "ireru"):
        d.mkdir(parents=True)
    (deta / "settei.json").write_text(json.dumps({"port": PORT}), encoding="utf-8")
    exe, server = oki / "GoalDesk.exe", deta / "server"

    def ireru() -> int:
        return subprocess.run([str(ne / "ireru/GoalDesk-kensa.exe"), "/S"], env=env, timeout=280).returncode

    def ura() -> int:
        return subprocess.run([str(exe), "--ura"], env=env, timeout=200).returncode

    def han() -> str:
        """動いているサーバーの版 (画面に入れた、検査用の字)"""
        m = re.search(rb"kensa-han-(\w+)", ko("/")[1])
        return m[1].decode() if m else ""

    def kidou_log() -> str:
        return (deta / "kidou.log").read_text(encoding="utf-8", errors="replace")[-1500:]

    (kumu / "pc.html").write_text((kumu / "pc.html").read_text(encoding="utf-8") + "\n<!-- kensa-han-a1 -->\n", encoding="utf-8", newline="\n")
    (kumu / "_ichiran.json").write_text(json.dumps({**k, "han": "a1"}), encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(R / "scripts/win.py"), "--ima", "--kensa", str(ne / "ireru"), str(kumu)], capture_output=True, encoding="utf-8", timeout=280)
    if r.returncode:
        return miru("検査用のインストーラーができる", False, r.stdout[-800:] + r.stderr[-1500:])
    print(f"{time.monotonic() - t:.0f} 秒", r.stdout.strip(), flush=True)
    miru("インストールできる", ireru() == 0 and all((oki / f).is_file() for f in ("GoalDesk.exe", "goaldesk-accounts.exe", "python/python.exe")) and (ne / "ireru/GoalDesk.lnk").is_file(), [p.name for p in oki.glob("*")])
    miru("リンクと、アンインストールが登録される", yomu_rj(r"Classes\goaldesk\shell\open\command") == f'"{exe}" "%1"' and yomu_rj(r"Microsoft\Windows\CurrentVersion\Uninstall\GoalDesk", "DisplayName") == "GoalDesk", yomu_rj(r"Classes\goaldesk\shell\open\command"))
    print(f"{time.monotonic() - t:.0f} 秒 入れた", flush=True)

    c = ura()
    miru("アプリが、入れてあるサーバーを起動する", c == 0 and han() == "a1", (c, han(), kidou_log()))
    l = [p for p in ugoku(ne) if p.name().startswith("python")]
    miru("動いている Python は、全部アプリに入れてある物", l and all(Path(p.exe()).resolve() == (oki / "python/python.exe").resolve() for p in l), [p.exe() for p in l])
    s, b = ko("/api/hajime")
    miru("画面のデータが返る", s == 200 and not json.loads(b).get("kaiwa"), (s, b[:300]))
    bl = server / f"bot/data/log_{BOT}.txt"
    miru("bot のサーバーも起動する", matsu(lambda: bl.is_file() and "http://" in bl.read_text(encoding="utf-8", errors="replace"), 40))
    ko("/api/settei/waku?kiku=hiraita")          # 設定の画面を開いたとき
    w = matsu(lambda: (r := json.loads(ko("/api/settei/waku")[1] or b"{}")).get("mycmux") == 2 and r, 30)
    miru("アプリに入れてあるアカウントの部品につながる", w and any(Path(p.exe()).name == "goaldesk-accounts.exe" for p in ugoku(oki)), ko("/api/settei/waku")[1][:500])
    miru("部品の置き場は、GoalDesk の置き場", (deta / "accounts.lock").is_file(), [p.name for p in deta.iterdir()])
    log = (server / f"data/log_{PORT}.txt").read_text(encoding="utf-8", errors="replace")
    miru("サーバーの記録に、エラーが無い", not ERAA.search(log), log[-2500:])
    (server / "data/kensa_no_deta.txt").write_text("残る", encoding="utf-8")
    print(f"{time.monotonic() - t:.0f} 秒 起動した", flush=True)

    # アプリだけが新しくなった (Mac で .app を入れ替えたときと同じ)。次に開いたときに、広げ直して起動し直す
    w = (oki / "server/pc.html").read_text(encoding="utf-8").replace("kensa-han-a1", "kensa-han-b2")
    (oki / "server/pc.html").write_text(w, encoding="utf-8", newline="\n")
    (oki / "server/_ichiran.json").write_text(json.dumps({**k, "han": "b2", "f": [f for f in k["f"] if f != "gorupc.js"]}), encoding="utf-8")
    mae = {p.pid for p in ugoku(ne)}
    c = ura()
    miru("新しい版を開くと、サーバーが入れ替わる", c == 0 and han() == "b2" and not (server / "gorupc.js").exists(), (c, han(), kidou_log()))
    miru("データは残る", (server / "data/kensa_no_deta.txt").is_file())
    ima = {p.pid for p in ugoku(ne)}
    c = ura()
    miru("同じ版を、もう一度開いても、入れ直さない", c == 0 and ima and ima == {p.pid for p in ugoku(ne)} and not mae & ima, (len(mae), len(ima)))
    print(f"{time.monotonic() - t:.0f} 秒 新しくした", flush=True)

    def mou_ichido() -> None:
        miru("動いている所へ、もう一度インストールできる", ireru() == 0 and exe.is_file())      # ウィンドウとサーバーを、インストーラーが閉じる
    mado(exe, env, mou_ichido) if "--mado" in sys.argv else mou_ichido()
    miru("インストールのあと、サーバーは止まっている", ko("/ping")[0] == 0 and not ugoku(oki), [p.cmdline() for p in ugoku(oki)])
    c = ura()
    miru("入れ直したあとも起動し、データも残る", c == 0 and han() == "a1" and (server / "data/kensa_no_deta.txt").is_file() and (server / "gorupc.js").is_file(), (c, han()))
    print(f"{time.monotonic() - t:.0f} 秒 入れ直した", flush=True)

    c = subprocess.run([str(oki / "uninstall.exe"), "/S"], env=env, timeout=120).returncode
    miru("アンインストールすると、アプリと登録が消える", matsu(lambda: not oki.exists(), 90) and not (ne / "ireru/GoalDesk.lnk").exists() and not yomu_rj(r"Classes\goaldesk", "URL Protocol") and not yomu_rj(r"Microsoft\Windows\CurrentVersion\Uninstall\GoalDesk", "DisplayName"), (c, [p.name for p in oki.glob("*")] if oki.exists() else ""))
    miru("アンインストールしても、データは残る", (server / "data/kensa_no_deta.txt").is_file())
    miru("アンインストールのあと、動いている物が無い", matsu(lambda: not ugoku(ne), 30), [p.cmdline() for p in ugoku(ne)])
    miru("この PC の本物の置き場には、何もできていない", mae_honmono == honmono(), mae_honmono)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    t, ne = time.monotonic(), ichiji()
    try:
        tooshi(ne, kankyou(ne))
    finally:
        kesu_rj()
        print("残した", ne) if "--nokosu" in sys.argv else katazuke(ne)
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
