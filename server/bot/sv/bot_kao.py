"""bot のアイコン。設定には 1 本の文字列で持つ。

""                          名前の 1 文字目を出す
w/<地の色>/<字の色>/<文字>   絵文字か文字を 1〜3 個。色は 16 進 6 桁
e/<番号>.<webp|png|jpg>     画面で切り抜いた画像。本体は data/kao/ に置く
p/<ID>                      カタログのペット。画像は ga/pets/ に置く
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import unicodedata
from pathlib import Path

_GA = Path(__file__).resolve().parents[1] / "ga"
_PET_ID = re.compile(r"[a-z0-9-]{1,48}")
_PET_HEADER = b"// pet-ids "
GAZOU = re.compile(r"[0-9a-f]{16}\.(?:webp|png|jpg)")
MOJI = re.compile(r"w/[0-9a-f]{6}/[0-9a-f]{6}/(.{1,40})", re.S)
MUKASHI = re.compile(r"(?:ren|mado|news|nippo|shippitsu|kosei|keiji|hikae)(?:\.webp)?")  # 前にあった、用意した絵の名前。いまは名前の 1 文字目を出す
SHURUI = {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg"}
UE = "eaf0f6"  # 案の絵文字の地の色
OOKISA = 400_000
_TSUNAGU = "\u200d"


def kazu(w: str) -> int:
    """見た目の文字数。つないだ絵文字・肌の色・囲みは前の字に、国旗は 2 つで 1 字に数える。"""
    n, hata, tsuzuki = 0, 0, False
    for c in w:
        if c == _TSUNAGU:
            tsuzuki = True
            continue
        if "\U0001F1E6" <= c <= "\U0001F1FF":
            hata += 1
            n += hata % 2
        elif not (tsuzuki or "\U0001F3FB" <= c <= "\U0001F3FF" or "\U000E0020" <= c <= "\U000E007F"
                  or c in "\uff9e\uff9f" or unicodedata.category(c) in ("Mn", "Me")):
            n += 1
        tsuzuki = False
    return n


def _mienai(c: str) -> bool:
    """幅の無い空白・向きの印・ハングルと点字の空白。絵文字をつなぐ字と、旗の中の字は除く。"""
    return c in "\u115f\u1160\u2800\u3164\uffa0" or (
        unicodedata.category(c) == "Cf" and c != _TSUNAGU and not "\U000E0020" <= c <= "\U000E007F")


def moji_ok(w: str) -> bool:
    return (type(w) is str and 0 < len(w) <= 40 and w == w.strip() and 1 <= kazu(w) <= 3
            and not any(map(_mienai, w))
            # Python の文字の表より新しい絵文字は「まだ無い字」になる。絵文字の範囲だけは通す。
            and not any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn", "Zl", "Zp")
                        and not "\U0001F300" <= c <= "\U0001FAFF" for c in w))


def _pet(i: str, *, zenbu: bool) -> bytes | None:
    """配布中の絵だけを読む。選択時は先頭 12 バイトで形式を確かめ、全体を読むのは画像の表示時だけ。"""
    if not _PET_ID.fullmatch(i):
        return None
    try:
        with (_GA / "bot_pet_catalog.js").open("rb") as f:
            line = f.readline(65537)
        if len(line) > 65536 or not line.startswith(_PET_HEADER):
            return None
        ids = json.loads(line[len(_PET_HEADER):].decode("utf-8"))
        if not isinstance(ids, list) or i not in ids:
            return None
        p = _GA / "pets" / (i + ".webp")
        if p.resolve(strict=True) != p or not p.is_file():
            return None
        with p.open("rb") as f:
            b = f.read() if zenbu else f.read(12)
        return b if _shurui(b) == "webp" else None
    except (OSError, ValueError, RuntimeError):
        return None


def kao_ok(x: object, ne: Path | None) -> str:
    """ne は利用者の画像の置き場。無いとき (案と検査) は利用者の画像を認めない。"""
    if type(x) is str:
        if x == "" or MUKASHI.fullmatch(x):
            return ""
        if (m := MOJI.fullmatch(x)) and moji_ok(m[1]):
            return x
        if x.startswith("p/") and _pet(x[2:], zenbu=False) is not None:
            return x
        if x.startswith("e/") and GAZOU.fullmatch(x[2:]) and ne is not None and (ne / x[2:]).is_file():
            return x
    raise ValueError("アイコンを選び直してほしい")


def an_kao(w: object) -> str:
    """AI が案に入れた絵文字。使えなければ名前の 1 文字目にする。"""
    w = w.strip() if type(w) is str else ""
    return f"w/{UE}/17324f/{w}" if moji_ok(w) and kazu(w) == 1 and not w.isalnum() else ""


def _shurui(b: bytes) -> str:
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    raise ValueError("この画像は使えない。別の画像を選んでほしい")


def ireru(ne: Path, e: object) -> str:
    """画面が 256px 四方に切り抜いた画像を置く。名前は中身から決めるので、同じ画像は 1 つだけ残る。

    ponytail: 使わなくなった画像は消さない。1 枚 20KB ほど。増えたら、設定と「元に戻す」から外れた物だけを消す。
    """
    if type(e) is not str or len(e) > OOKISA * 4 // 3 + 8:
        raise ValueError("画像が大きすぎる")
    try:
        b = base64.b64decode(e, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("画像を読み取れなかった") from None
    na = f"{hashlib.sha256(b).hexdigest()[:16]}.{_shurui(b)}"
    ne.mkdir(parents=True, exist_ok=True)
    if not (ne / na).exists():
        kari = ne / (na + ".kari")
        kari.write_bytes(b)
        kari.replace(ne / na)
    return "e/" + na


def yomu(ne: Path, na: str) -> tuple[bytes, str] | None:
    if na.startswith("pets/") and na.endswith(".webp"):
        b = _pet(na[5:-5], zenbu=True)
        return (b, SHURUI["webp"]) if b is not None else None
    if not GAZOU.fullmatch(na) or not (ne / na).is_file():
        return None
    return (ne / na).read_bytes(), SHURUI[na.rsplit(".", 1)[1]]
