"""GitHub に上げる前に、上げる commit の全部のファイルと commit の文に、名前・場所・アドレス・API キーが無いかを調べる。1 つでもあれば終了コード 1。

    python -X utf8 scripts/konnyuu.py <開発フォルダ> [調べる範囲。例 origin/master..master。省くと master の全部]

開発フォルダは、server_utsusu.py に渡す物と同じ (名前の一覧がある)。.env と *credentials*.json は開かずに、場所だけを出す。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import server_utsusu as SU

AKENAI = re.compile(r"(?:^|/)(?:\.env[^/]*|[^/]*credentials[^/]*\.json)$", re.I)


def git(*a: str, ire: str = "") -> bytes:
    return subprocess.run(["git", "-c", "core.quotepath=false", *a], cwd=SU.NE, input=ire.encode(), capture_output=True, check=True).stdout


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    hani = sys.argv[2] if len(sys.argv) > 2 else "master"
    b = {i: p for i, _, p in (x.partition(" ") for x in git("rev-list", "--objects", hani).decode("utf-8").splitlines()) if p}
    shurui = dict(x.split() for x in git("cat-file", "--batch-check=%(objectname) %(objecttype)", ire="\n".join(b)).decode().splitlines())
    b = {i: p for i, p in b.items() if shurui[i] == "blob"}
    l = {f"{p} ({i[:8]})": git("cat-file", "blob", i) for i, p in b.items() if not AKENAI.search(p) and not SU.YOMANAI.search(p)}
    dame = SU.shiraberu({**l, "commit の文と作者": git("log", hani, "--format=%h %an %cn%n%B")}, SU.kinshi(Path(sys.argv[1])))
    print(*dame, sep="\n")
    print("開いていないファイル:", *([f"{p} {i}" for i, p in b.items() if AKENAI.search(p)] or ["無し"]))
    print(f"ファイル {len(l)} 個と commit {len(git('rev-list', hani).split())} 個・見つかった物 {len(dame)} 件")
    return int(bool(dame))


if __name__ == "__main__":
    sys.exit(main())
