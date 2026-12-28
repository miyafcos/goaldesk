"""bot を動かすサーバー (bot_sv.py) の起動と停止。GoalDesk を起動する ../kidou.py が、一緒に呼ぶ。

bot_kidou.py            起動する。もう動いていれば何もしない
bot_kidou.py --tomeru   止める。動いている bot があれば止めずに、終了コード 1 で終わる
bot_kidou.py --tomeru --sugu   動いている bot があっても止める (その仕事は「途中で止まった」になる)
bot_kidou.py --tomeru --koko   このフォルダの物だけを止める
"""
from __future__ import annotations

import argparse
import http.client
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import kidou                                     # noqa: E402
import kishu as KS                               # noqa: E402

FUSAGARI = 13


def ugoite_iru(port: int, koko: bool = False) -> psutil.Process | None:
    """そのポートで待っている bot_sv.py だけを返す。ほかのプログラムには触らない。koko なら、このフォルダの物だけ"""
    for i in KS.matte_iru(port):
        try:
            p = psutil.Process(i)
            if any("bot_sv.py" in x for x in p.cmdline()):
                return p if not koko or kidou.kokono(p.cmdline(), HERE / "bot_sv.py") else None
            if koko:
                return None
            sys.exit(f"ポート {port} は、別のプログラム ({p.name()}) が使っている")
        except psutil.NoSuchProcess:
            pass
    return None


def kotaeru(port: int) -> bool:
    """データを読み終わって、頼みに答えられるか。合い言葉が無いので、答えは 403"""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        c.request("GET", "/api/bot/v")
        return c.getresponse().status == 403
    except (OSError, http.client.HTTPException):
        return False
    finally:
        c.close()


def mawasu(hiki: list[str]) -> int:
    """サーバーを動かし続ける。止める合図なしに終わったら起動し直す。10 分に 5 回終わったら、あきらめる"""
    t: list[float] = []
    while (c := subprocess.call([sys.executable, "-B", "-X", "utf8", "-u", str(HERE / "bot_sv.py"), *hiki], cwd=HERE, stdin=subprocess.DEVNULL, creationflags=KS.URA)) not in (0, FUSAGARI):
        t = [x for x in t if time.time() - x < 600] + [time.time()]
        print(time.strftime("%m/%d %H:%M:%S"), f"止める合図なしに終わった (終了コード {c & 0xffffffff:#x})。{'起動し直す' if len(t) < 5 else '続けて終わるので、起動し直さない'}", flush=True)
        if len(t) > 4:
            return 1
        time.sleep(2)
    return 0


def tomeru(port: int, data: Path, sugu: bool, koko: bool) -> int:
    p = ugoite_iru(port, koko)
    if not p:
        print("動いていない")
        return 0
    f, t = data / f"tomaru_{port}", time.time()
    dame = f.with_suffix(".dame")
    dame.unlink(missing_ok=True)
    f.write_text("sugu" if sugu else "", encoding="utf-8")
    while p.is_running() and time.time() - t < 120:      # 動いている AI が終わるのを待つ
        time.sleep(.2)
        if dame.exists():
            dame.unlink()
            print("動いている bot があるので、止めなかった")
            return 1
    print("止めた" if not p.is_running() else "止まらない")
    return int(p.is_running())


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=8975)
    a.add_argument("--saki", type=int, default=KS.HONBAN)
    a.add_argument("--data", type=Path, default=HERE / "data")
    a.add_argument("--tomeru", action="store_true")
    a.add_argument("--sugu", action="store_true")
    a.add_argument("--koko", action="store_true")
    a.add_argument("--mawasu", action="store_true")      # サーバーを動かし続ける、裏のプロセスになる
    x = a.parse_args()
    if sys.stdout is None:                      # スタートアップから pythonw で呼んだとき
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")      # noqa: SIM115
    sys.stdout.reconfigure(encoding="utf-8")    # type: ignore[union-attr]
    hiki = ["--port", str(x.port), "--saki", str(x.saki), "--data", str(x.data)]
    if x.mawasu:
        return mawasu(hiki)
    kagi = kidou.junban(x.port)                  # noqa: F841  起動と停止を 1 つずつにする。終わるまで持っておく
    if x.tomeru:
        return tomeru(x.port, x.data, x.sugu, x.koko)
    if ugoite_iru(x.port):
        print("もう動いている")
        return 0
    x.data.mkdir(parents=True, exist_ok=True)
    log = open(x.data / f"log_{x.port}.txt", "a", encoding="utf-8")      # noqa: SIM115  子のプロセスに渡す
    py = Path(sys.executable).with_name("python.exe") if sys.executable.endswith("pythonw.exe") else sys.executable      # pythonw のままだと、記録が残らない
    subprocess.Popen([str(py), "-B", "-X", "utf8", str(HERE / "bot_kidou.py"), "--mawasu", *hiki], cwd=HERE, stdout=log, stderr=log, stdin=subprocess.DEVNULL, **KS.HANARERU)
    t = time.time()
    while time.time() - t < 60:
        if kotaeru(x.port):
            print(f"動き出した ({time.time() - t:.0f}秒)")
            return 0
        time.sleep(.5)
    print("動き出さない。記録:", log.name)
    return 1


if __name__ == "__main__":
    sys.exit(main())
