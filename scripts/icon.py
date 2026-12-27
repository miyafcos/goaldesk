"""アイコンの元の絵から、exe に埋め込む .ico と、起動中の画面に出す絵を作る。

小さい大きさ (32px 以下) は、線を太くした絵 (GoalDesk_small_512.png) を使う。
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

T = Path(__file__).resolve().parent.parent
OOKII, CHIISAI = T / "icon/GoalDesk_1024.png", T / "icon/GoalDesk_small_512.png"


def png(p: Path, n: int) -> bytes:
    b = io.BytesIO()
    Image.open(p).convert("RGBA").resize((n, n), Image.Resampling.LANCZOS).save(b, "PNG")
    return b.getvalue()


def main() -> None:
    l = [(n, png(CHIISAI if n <= 32 else OOKII, n)) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    h, i, k = (0).to_bytes(2, "little") + (1).to_bytes(2, "little") + len(l).to_bytes(2, "little"), 6 + 16 * len(l), b""
    for n, b in l:
        h += bytes([n % 256, n % 256, 0, 0]) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little") + len(b).to_bytes(4, "little") + i.to_bytes(4, "little")
        i += len(b)
        k += b
    (T / "icon/goaldesk.ico").write_bytes(h + k)
    m = (T / "src/hajime.moto.html").read_text(encoding="utf-8")
    (T / "src/hajime.html").write_text(m.replace("__ICON__", base64.b64encode(png(OOKII, 192)).decode()), encoding="utf-8", newline="\n")
    print("ok", len(h + k), "バイト")


if __name__ == "__main__":
    main()
