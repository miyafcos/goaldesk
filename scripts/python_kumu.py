"""アプリに入れる Python を組む。使う PC に Python が入っていなくても、サーバー (server/) が動くように。

    python -X utf8 scripts/python_kumu.py <できた物の置き場>
    python3.12 -X utf8 scripts/python_kumu.py <できた物の置き場> --moto <コピーする Python の場所> --site <パッケージの場所> …

- 動かした Python 3.12 (--moto があれば、そちら) の標準ライブラリから、使わない物を除いてコピーする
- scripts/requirements.txt のパッケージだけを、site-packages (--site があれば、そちら) からコピーする。版が違えば止まる
- 本人が別に入れたパッケージ (ユーザーごとの site-packages) は読ませない。.pyc は先に全部作っておき、アプリのフォルダには書き込ませない
"""
from __future__ import annotations

import argparse
import importlib.metadata as M
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIN = sys.platform == "win32"
# 標準ライブラリのうち、入れない物
NOZOKU = re.compile(r"^(?:test|idlelib|tkinter|turtledemo|ensurepip|lib2to3|site-packages|config-3\.\d+[^/]*)(?:/|$)|(?:^|/)(?:__pycache__|tests?)(?:/|$)|^turtle\.py$|\.(?:pyc|whl)$|^EXTERNALLY-MANAGED$|_?tkinter[^/]*$|_test\w*\.")
DLL_NOZOKU = re.compile(r"^(?:_test|_ctypes_test|_tkinter|tcl|tk|xxlimited|zlib1)", re.I)
# パッケージのうち、入れない物。使う人のフォルダの外 (../../Scripts)・検査・開発用のヘッダー・pywin32 の画面の部品
PA_NOZOKU = re.compile(r"^\.\.|(?:^|/)(?:__pycache__|tests?|demos?|mupdf-devel)(?:/|$)|^(?:pythonwin|adodbapi|isapi|win32comext)/|\.(?:pyc|chm|lib|h)$|^win32/(?:scripts|include|libs)/|^win32com/(?:HTML|servers|makegw)/", re.I)


def yoso() -> dict[str, str]:
    """requirements.txt の {名前: 版}。この OS で使う物だけ"""
    r = {}
    for ln in (HERE / "requirements.txt").read_text(encoding="utf-8").splitlines():
        ln, _, jouken = ln.partition("#")[0].partition(";")
        if m := re.fullmatch(r"\s*([\w.-]+)==(\S+)\s*", ln):
            if "win32" in jouken and not WIN or "darwin" in jouken and WIN:
                continue
            r[m[1].lower()] = m[2]
    return r


def sagasu(site: list[Path], na: str, han: str) -> Iterator[tuple[Path, Path]]:
    """パッケージ 1 つの (コピー元, site-packages からの場所)"""
    k = [d for s in site for d in M.distributions(path=[str(s)]) if re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower() == na and d.version == han]
    if not k:
        sys.exit(f"{na}=={han} が無い。pip install -r scripts/requirements.txt を済ませた Python で動かす")
    for f in k[0].files or []:
        if not PA_NOZOKU.search(f.as_posix()) and (p := Path(str(k[0].locate_file(f)))).is_file():
            yield p, Path(f.as_posix())


def basho_kesu(moto: Path, saki: Path, lib: Path) -> None:
    """Mac の Python に書いてある、コピー元の場所を消す。使う Mac には無い場所で、ビルドした人の名前が入っている"""
    for p in lib.glob("_sysconfigdata_*.py"):
        p.write_text(p.read_text(encoding="utf-8").replace(str(moto), "/install"), encoding="utf-8")
    for p in (saki / "lib").glob("libpython3.12*.dylib"):
        subprocess.run(["install_name_tool", "-id", f"@rpath/{p.name}", str(p)], check=True, capture_output=True)
        subprocess.run(["codesign", "--force", "-s", "-", str(p)], check=True, capture_output=True)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("saki", type=Path)
    a.add_argument("--moto", type=Path, default=Path(sys.base_prefix))
    a.add_argument("--site", type=Path, nargs="+")
    x = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    if sys.version_info[:2] != (3, 12):
        sys.exit("Python 3.12 で動かす")
    if x.saki.exists():
        sys.exit(f"{x.saki} がもうある。どけてから動かす")
    moto, saki = x.moto.resolve(), x.saki
    lib = Path("Lib") if WIN else Path("lib/python3.12")
    site = x.site or [moto / lib / "site-packages"]
    paketto = [(p, r) for na, han in yoso().items() for p, r in sagasu(site, na, han)]      # 足りない物があれば、書き始める前に止まる
    l: list[tuple[Path, Path]] = [(p, lib / r) for p in (moto / lib).rglob("*") if p.is_file() and not NOZOKU.search((r := p.relative_to(moto / lib)).as_posix())]
    if WIN:
        l += [(moto / n, Path(n)) for n in ("python.exe", "pythonw.exe", "python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt")]
        l += [(Path(os.environ["SYSTEMROOT"], "System32/msvcp140.dll"), Path("msvcp140.dll"))]      # Visual C++ のランタイム。PyMuPDF と greenlet が使う。入っていない Windows がある
        l += [(p, Path("DLLs") / p.name) for p in (moto / "DLLs").iterdir() if p.suffix in (".pyd", ".dll") and not DLL_NOZOKU.search(p.name)]
    else:
        l += [(moto / "bin/python3.12", Path("bin/python3.12"))]
        l += [(p, Path("lib") / p.name) for p in (moto / "lib").glob("libpython3.12*.dylib")]
    l += [(p, lib / "site-packages" / r) for p, r in paketto]
    for p, r in l:
        (saki / r).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, saki / r)
    if not WIN:
        basho_kesu(moto, saki, saki / lib)
    s = saki / lib / "site.py"
    w = s.read_text(encoding="utf-8")
    assert w.count("\nENABLE_USER_SITE = None\n") == 1
    s.write_text(w.replace("\nENABLE_USER_SITE = None\n", "\nENABLE_USER_SITE = False\n"), encoding="utf-8", newline="\n")
    py = saki / ("python.exe" if WIN else "bin/python3.12")
    # 更新日時で見分ける .pyc が 1 つでも残ると、使う Mac で動かしたときに書き直されて、.app の署名が合わなくなる。-f が無いと、この Python が起動しただけで書いた分が残る
    subprocess.run([str(py), "-B", "-X", "utf8", "-m", "compileall", "-q", "-f", "-j", "0", "--invalidation-mode", "unchecked-hash", str(saki / lib)], check=False, stdout=subprocess.DEVNULL)
    furui = [p for p in (saki / lib).rglob("*.pyc") if p.read_bytes()[4] != 1]      # 1 = 元のファイルと見比べない .pyc
    if furui:
        sys.exit(f"見比べる .pyc が {len(furui)} 個残った: {furui[:3]}")
    r = subprocess.run([str(py), "-X", "utf8", "-c", "import ctypes, sqlite3, ssl, tomllib, zoneinfo, PIL.Image, docx, fitz, lxml.etree, openpyxl, pptx, psutil, playwright.sync_api, sys; print(sys.version.split()[0])" + ("; import pythoncom, win32api, win32com.client, win32gui, win32process, winreg; assert win32api.GetModuleFileName(win32api.GetModuleHandle('msvcp140.dll')).lower().startswith(sys.prefix.lower())" if WIN else "")], capture_output=True, encoding="utf-8")
    if r.returncode:
        sys.exit("できた Python で、使うモジュールを読めない\n" + r.stderr)
    mb = sum(p.stat().st_size for p in saki.rglob("*") if p.is_file()) / 1e6
    print(f"Python {r.stdout.strip()}・パッケージ {len(yoso())}・{mb:.0f} MB  {saki}")


if __name__ == "__main__":
    main()
