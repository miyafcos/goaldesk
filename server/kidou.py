"""画面のサーバーを、裏で起動する (もう動いていれば入れ直す)。PC を再起動したあとも、これ 1 つで元どおりになる。

kidou.py                      本番 (ポート 8997・書いた言葉が本物の席に届く)
kidou.py --port 8998 --okuranai   検査用 (席へは何も送らない)
kidou.py --hiraku             動いていなければ起動して、画面をブラウザで開く (「GoalDeskを開く.cmd」から呼ぶ)
kidou.py --iru                動いていなければ起動する。ブラウザは開かない (GoalDesk.exe と、Windows のスタートアップから呼ぶ)
kidou.py --tomeru             止める。次に起動するまで、GoalDesk.exe も起動し直さない (data/tometa_<ポート>)
kidou.py --tomeru --koko      このフォルダの物だけを止める。ほかのフォルダから起動した GoalDesk には触らない (GoalDesk.exe が、自分のサーバーを新しくするとき)
"""
from __future__ import annotations

import argparse
import contextlib
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import IO

import psutil

import kishu as KS

HERE = Path(__file__).resolve().parent
FUSAGARI = 13                                    # haishin.py の終了コード。同じポートのサーバーがもう動いている


def kokono(c: list[str], f: Path) -> bool:
    """コマンド c が、ファイル f を動かす物か"""
    return any(os.path.normcase(x) == os.path.normcase(f) for x in c)


def ugoite_iru(port: int) -> list[psutil.Process]:
    """そのポートで待っている haishin.py だけを返す。ほかのプログラムには触らない"""
    r = []
    for i in KS.matte_iru(port):
        try:
            p = psutil.Process(i)
            if any("haishin.py" in x for x in p.cmdline()):
                r.append(p)
            else:
                sys.exit(f"ポート {port} は、別のプログラム ({p.name()}) が使っている")
        except psutil.NoSuchProcess:
            pass
    return r


def adoresu(port: int) -> str:
    """ブラウザで開くアドレス。Tailscale の割り当てをしていない Mac と、Tailscale に聞けないときは、この PC の中のアドレス"""
    if not KS.MAC:
        with contextlib.suppress(*KS.TORENAI):
            return f"https://{KS.tailscale()[0]}:8447/"
    return f"http://127.0.0.1:{port}/"


def kotaeru(port: int) -> bool:
    """サーバーが応答するか"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ima?v=0", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def ikiteru(port: int, byou: float) -> bool:
    """動いているサーバーが、byou 秒のうちに応答するか。PC が混んでいると、動いていても遅い"""
    t = time.time()
    while time.time() - t < byou:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/icon.svg", timeout=15) as r:
                return r.status == 200
        except OSError:
            time.sleep(1)
    return False


def mawasu(port: int, okuranai: bool) -> int:
    """サーバーを動かし続ける。止める合図なしに終わったら、終了コードを記録して起動し直す。10 分に 5 回終わったら、あきらめる"""
    t: list[float] = []
    tometa = HERE / "data" / f"tometa_{port}"
    while (c := subprocess.call([sys.executable, "-X", "utf8", "-u", str(HERE / "haishin.py"), "--port", str(port), *(["--okuranai"] if okuranai else [])], cwd=HERE, stdin=subprocess.DEVNULL, creationflags=KS.URA)) not in (0, FUSAGARI):
        t = [x for x in t if time.time() - x < 600] + [time.time()]
        print(time.strftime("%m/%d %H:%M:%S"), f"サーバーが、止める合図なしに終わった (終了コード {c & 0xffffffff:#x})。{'起動し直す' if len(t) < 5 else '続けて終わるので、起動し直さない'}", flush=True)
        if len(t) > 4:
            return 1
        time.sleep(2)
        if tometa.exists():                      # 起動し直す前に、止めるように頼まれた
            break
    return 0


def hanareru(c: list[str], log: IO[str] | int) -> None:
    """呼んだ側が終わっても残るように起動する。Windows では、ジョブからも抜ける。セッションの中から起動し直したサーバーが、そのセッションと一緒に止まらないように"""
    f, env = dict(KS.HANARERU), {k: v for k, v in os.environ.items() if k not in ("GOALDESK_SEKI", "MYCMUX_PANE_SESSION_ID")}      # 残すと、サーバーが裏で動かす AI が、起動し直したセッションの物に見える
    for nuke in (0, 0x01000000)[::-1] if not KS.MAC else (0,):      # CREATE_BREAKAWAY_FROM_JOB。抜けられないジョブの中なら、付けずに起動する
        try:
            subprocess.Popen(c, cwd=HERE, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, **({**f, "creationflags": f["creationflags"] | nuke} if nuke else f))
            return
        except PermissionError:
            if not nuke:
                raise


def junban(port: int) -> IO[str]:
    """同じポートの起動と停止を、1 つずつにする。続けて 2 回動かしたときの 2 つ目は、1 つ目が終わるまで待つ。返した物は、終わるまで持っておく"""
    f, t = open(HERE / "data" / f"kidou_{port}.lock", "a+", encoding="utf-8"), time.time()      # noqa: SIM115
    while True:
        try:
            KS.hitorijime(f)
            return f
        except OSError:
            if time.time() - t > 660:
                sys.exit("別の起動が終わらないので、やめた")
            time.sleep(.3)


def bot(port: int, okuranai: bool) -> None:
    """bot を動かすサーバー (bot/bot_sv.py) も起動する。もう動いていれば、何も変わらない。別のプロセスなので、GoalDesk を起動し直しても、動いている bot は止まらない"""
    if port == KS.HONBAN and not okuranai:
        hanareru([sys.executable, "-B", "-X", "utf8", str(HERE / "bot" / "bot_kidou.py")], subprocess.DEVNULL)


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=KS.HONBAN)
    a.add_argument("--okuranai", action="store_true")
    a.add_argument("--tomeru", action="store_true")
    a.add_argument("--koko", action="store_true")
    a.add_argument("--hiraku", action="store_true")
    a.add_argument("--iru", action="store_true")
    a.add_argument("--mawasu", action="store_true")      # サーバーの番をする、裏のプロセスになる
    x = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")    # type: ignore[union-attr]
    if x.mawasu:
        return mawasu(x.port, x.okuranai)
    (HERE / "data").mkdir(exist_ok=True)         # 初めて起動した PC
    kagi = junban(x.port)                        # noqa: F841  終わるまで持っておく
    tometa = HERE / "data" / f"tometa_{x.port}"
    if (x.hiraku or x.iru) and kotaeru(x.port):
        bot(x.port, x.okuranai)
        if x.hiraku:
            webbrowser.open(adoresu(x.port))
        return 0
    if x.iru and ugoite_iru(x.port) and ikiteru(x.port, 60):
        bot(x.port, x.okuranai)
        return 0
    if x.tomeru and x.koko and not any(kokono(p.cmdline(), HERE / "haishin.py") for p in ugoite_iru(x.port)):
        print("このフォルダの物は、動いていない")
        return 0
    if x.tomeru:
        tometa.touch()
    for p in ugoite_iru(x.port):                # 席に送っている途中の物と、立てた Word などを片付けてから止まってもらう
        f, t = HERE / "data" / f"tomaru_{x.port}", time.time()
        if (o := p.parent()) and "--mawasu" in o.cmdline():      # 番をしているプロセスを先に止める。止めないと、起動し直してしまう
            o.terminate()
        f.touch()
        while p.is_running() and time.time() - t < (3 if f.exists() else 600):      # 受け取ると、印が消える
            time.sleep(.2)
        if p.is_running():
            p.terminate()
            p.wait(10)
        f.unlink(missing_ok=True)
    if x.tomeru:
        print("止めた")
        return 0
    tometa.unlink(missing_ok=True)
    log = open(HERE / "data" / f"log_{x.port}.txt", "a", encoding="utf-8")   # noqa: SIM115  子のプロセスに渡す
    hanareru([sys.executable, "-X", "utf8", str(HERE / "kidou.py"), "--mawasu", "--port", str(x.port), *(["--okuranai"] if x.okuranai else [])], log)
    bot(x.port, x.okuranai)                      # GoalDesk の答えを待つ前に起動する。混んでいて 90 秒を超えても始まるように。bot は、GoalDesk につながるまで待つ
    t = time.time()
    while time.time() - t < 90:
        if kotaeru(x.port):
            print(f"動き出した ({time.time() - t:.0f}秒)  http://127.0.0.1:{x.port}/")
            if x.hiraku:
                webbrowser.open(adoresu(x.port))
            return 0
        time.sleep(.5)
    print("動き出さない。記録:", log.name)
    return 1


if __name__ == "__main__":
    sys.exit(main())
