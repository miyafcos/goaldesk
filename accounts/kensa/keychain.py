"""Mac の Keychain に長いログインを書き、1 字も欠けずに読み戻せるかを確かめる。Mac だけ。

    python3 -X utf8 kensa/keychain.py

使い捨てのキーチェーン・偽のホーム・ダミーの値だけを使う。本物の Keychain には触らず、終わりに、設定が前と同じかを見る。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

R = Path(__file__).resolve().parents[1]
SHIKEN = "a_real_keychain_keeps_every_letter"      # src/cli_accounts/keychain.rs


def security(*a: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(["/usr/bin/security", *a], env=env, capture_output=True, encoding="utf-8", check=True).stdout


def ima(env: dict[str, str] | None = None) -> list[list[str]]:
    """既定のキーチェーンと、探すキーチェーンの一覧"""
    return [re.findall(r'"(.+)"', security(k, env=env)) for k in ("default-keychain", "list-keychains")]


def main() -> int:
    if sys.platform != "darwin":
        sys.exit("Mac だけで動く")
    p = subprocess.run(["cargo", "test", "--offline", "--no-run"], cwd=R, stderr=subprocess.PIPE, encoding="utf-8", check=False)      # 偽のホームでは、cargo がクレートを見つけられない。先にビルドしておく
    exe = re.search(r"\((\S*/deps/goaldesk_accounts-\w+)\)", p.stderr)
    if p.returncode or not exe:
        sys.exit(f"テストのビルドができない\n{p.stderr[-2000:]}")
    mae = ima()
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="goaldesk-kensa-") as d:
        env, k = {**os.environ, "HOME": d, "GOALDESK_KENSA_KEYCHAIN": "1"}, f"{d}/Library/Keychains/kensa.keychain-db"
        for f in ("Keychains", "Preferences"):
            (Path(d) / "Library" / f).mkdir(parents=True)
        security("create-keychain", "-p", "kensa", k, env=env)
        try:
            security("list-keychains", "-s", k, env=env)
            security("default-keychain", "-s", k, env=env)
            security("unlock-keychain", "-p", "kensa", k, env=env)
            if ima(env) != [[k], [k, "/Library/Keychains/System.keychain"]]:      # OS の物は、一覧にいつも出る。書くのは既定の物だけ
                sys.exit(f"使い捨てのキーチェーンだけになっていないので、止める: {ima(env)}")
            r = subprocess.run([str(R / exe[1]), SHIKEN, "--nocapture"], env=env, stdout=subprocess.PIPE, encoding="utf-8", check=False)
        finally:
            security("delete-keychain", k, env=env)
    n, onaji = len(re.findall(r"^\d+ 文字を書いて読み戻した$", r.stdout, re.M)), ima() == mae
    print(r.stdout.strip())
    print("OK" if not r.returncode and n else "NG", f"長い値が全部残る ({n} 通り)")
    print("OK" if onaji else "NG", "本物の Keychain の設定は、前のまま")
    return int(bool(r.returncode) or not n or not onaji)


if __name__ == "__main__":
    sys.exit(main())
