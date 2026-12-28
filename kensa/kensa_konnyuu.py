"""scripts/server_utsusu.py と scripts/konnyuu.py が使う「入っていてはいけない物」の検査を、わざと混ぜた作り物の値で確かめる。

    python -X utf8 kensa/kensa_konnyuu.py <開発フォルダ>
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import server_utsusu as SU  # noqa: E402

# 作り物の値。このファイル自身が検査に当たらないように、途中で切ってある
MAZERU = {
    "この PC の場所": ["C:/Use" + "rs/taro/x", "C:\\\\Use" + "rs\\\\taro", "/Use" + "rs/taro/x"],
    "メールアドレス": ["taro.yamada" + "@gmail.com"],
    "Tailscale の名前": ["mypc.tail0a1b2c" + ".ts.net"],
    "API キー": ["sk-" + "ant-api03-" + "Ab1_" * 8, "gh" + "p_" + "a1B2" * 6, "xox" + "b-1234", "-----BEGIN RSA " + "PRIVATE KEY-----", "AIza" + "Sy_1" * 8],
    "電話番号": ["03-1234" + "-5678", "090-1234" + "-5678"],
}
TOOSU = ["user-a@example.com", "00000000-0000-4000-8000-000000000001", "C:/Users/<名前>/x", 'r"-----BEGIN [A-Z ]*PRIVATE KEY-----"', "data:image/png;base64,WAO03/1234"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    go, dame = SU.kinshi(Path(sys.argv[1])), 0
    mazeru = {**MAZERU, "名前": go.pattern.replace("\\", "").split("|")[:3]}
    for na, l in mazeru.items():
        for w in l:
            if not any(f"a.py:3 {na}:" in x for x in SU.shiraberu({"a.py": f"x = 1\ny = 2\n{w}\n".encode()}, go)):
                dame += 1
                print("見つからない", na, w[:12])
    for w in TOOSU:
        if r := SU.shiraberu({"a.py": w.encode()}, go):
            dame += 1
            print("通すはずの物を止めた", w, r)
    if SU.kaeru({"a.py": b"x"}, [("a.py", "無い字", "y")]) != ["a.py: 無い字"]:
        dame += 1
        print("置き換える字が無いことを見つけない")
    print(f"{sum(map(len, mazeru.values())) + len(TOOSU) + 1} 件・失敗 {dame}")
    return int(bool(dame))


if __name__ == "__main__":
    sys.exit(main())
