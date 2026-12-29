"""アプリに入れた Rust の部品 (アプリ本体と accounts/) の、名前・版・ライセンスの文を 1 つのファイルにまとめる。Mac 用。

    python3 scripts/raisensu.py <書き出すファイル> [--offline]

ライセンスの文が入っていない部品のうち、MIT だけの物には、作者の名前と MIT の文を書く。ほかは、名前とライセンスの種類と配布元だけを書く。ライセンスの種類も分からない部品があれば、何も書かずに止まる。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

NE = Path(__file__).resolve().parents[1]
JIBUN = {"goaldesk", "goaldesk-accounts"}        # 自分で書いた物。LICENSE と accounts/LICENSE に従う
BUN = ("LICENSE", "LICENCE", "COPYING", "UNLICENSE", "NOTICE")

MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def buhin(d: Path, offline: bool) -> list[dict[str, Any]]:
    """フォルダ d のプログラムが使う部品。ビルドにだけ使う物も入る"""
    r = subprocess.run(["cargo", "metadata", "--format-version", "1", "--filter-platform", "aarch64-apple-darwin", *(["--offline"] if offline else [])], cwd=d, capture_output=True, check=True)
    return [p for p in json.loads(r.stdout)["packages"] if p["name"] not in JIBUN and p["source"]]      # source が無い物は、このリポジトリの中の物


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    l = {(p["name"], p["version"]): p for d in (NE, NE / "accounts") for p in buhin(d, "--offline" in sys.argv)}
    if fumei := [f"{n} {v}" for (n, v), p in sorted(l.items()) if not (p["license"] or p["license_file"])]:
        sys.exit("ライセンスの分からない部品がある: " + "、".join(fumei))
    w = ["GoalDesk に入っている Rust の部品と、そのライセンス\n"]
    for (n, v), p in sorted(l.items()):
        w.append("=" * 78 + f"\n{n} {v}\nライセンス: {p['license'] or p['license_file']}\n配布元: {p['repository'] or 'https://crates.io/crates/' + n}\n")
        b = [f"--- {f.name}\n{f.read_text(encoding='utf-8', errors='replace').strip()}\n" for f in sorted(Path(p["manifest_path"]).parent.iterdir()) if f.is_file() and f.name.upper().startswith(BUN)]
        w += b or ([f"--- MIT\nCopyright (c) {', '.join(p['authors']) or n + ' contributors'}\n\n{MIT}"] if p["license"] == "MIT" else [])
    Path(sys.argv[1]).write_text("\n".join(w), encoding="utf-8")
    print(f"部品 {len(l)} 個のライセンス  {sys.argv[1]}")


if __name__ == "__main__":
    main()
