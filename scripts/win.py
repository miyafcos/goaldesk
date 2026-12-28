"""Windows のインストーラー dekita/GoalDesk-<版>-setup.exe を作る。

    python -X utf8 scripts/win.py [--offline] [--ima] [--kensa フォルダ サーバーのコード]

要る物: Rust (stable・x86_64-pc-windows-msvc)、scripts/requirements.txt を入れた Python 3.12、NSIS 3 (makensis)。
--offline   手元にあるクレートだけでビルドする
--ima       ビルドせずに、今ある実行ファイルで組む
--kensa     本物の置き場を使わない、検査用のインストーラー <フォルダ>/GoalDesk-kensa.exe を作る
アプリに入れる Python (dekita/win/python) は、無いときだけ組む。requirements.txt を変えたら、そのフォルダをどけてから動かす。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent


def makensis() -> str:
    l = [os.environ.get("MAKENSIS", ""), shutil.which("makensis") or "", str(Path(os.environ.get("LOCALAPPDATA", ""), "tauri/NSIS/makensis.exe")), str(Path(os.environ.get("ProgramFiles(x86)", ""), "NSIS/makensis.exe"))]
    return next((x for x in l if x and Path(x).is_file()), "") or sys.exit("makensis が無い。NSIS 3 を入れるか、環境変数 MAKENSIS に場所を書く")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    nsis = makensis()
    if "--ima" not in sys.argv:
        for d in (R, R / "accounts"):
            subprocess.run(["cargo", "build", "--release", *(["--offline"] if "--offline" in sys.argv else [])], cwd=d, check=True)
    py = R / "dekita/win/python"
    if not (py / "python.exe").is_file():
        subprocess.run([sys.executable, "-X", "utf8", str(R / "scripts/python_kumu.py"), str(py)], check=True)
    m = re.search(r'^version = "([\d.]+)"', (R / "Cargo.toml").read_text(encoding="utf-8"), re.M)
    assert m
    de, server, kensa = R / "dekita" / f"GoalDesk-{m[1]}-setup.exe", R / "server", []
    if "--kensa" in sys.argv:
        k, server = (Path(x) for x in sys.argv[sys.argv.index("--kensa") + 1:][:2])
        de, kensa = k / "GoalDesk-kensa.exe", [f"-DKENSA={k}", f"-DSERVER={server}", f"-DAKAUNTO={R / 'accounts/target/kensa/debug/goaldesk-accounts.exe'}"]      # 部品も検査用ビルド。ふつうのビルドは、本物のホームフォルダのログインを読む
    exe = [R / "target/release/GoalDesk.exe", R / "accounts/target/release/goaldesk-accounts.exe"]
    kb = sum(p.stat().st_size for d in (py, server) for p in d.rglob("*") if p.is_file()) + sum(p.stat().st_size for p in exe)
    subprocess.run([nsis, "-INPUTCHARSET", "UTF8", "-V2", "-WX", f"-DHAN={m[1]}", f"-DDE={de}", f"-DKB={kb // 1024}", *kensa, str(R / "scripts/win.nsi")], check=True)
    print(f"できた {de}  {de.stat().st_size / 1e6:.0f} MB (入れたあと {kb / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
