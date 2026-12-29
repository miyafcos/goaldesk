"""ターミナルの様子と、画像。kinou_tsunagu.py から呼ぶ。

  1. ターミナルの表示から、圧縮中・考え中を見分ける (記録が増えないだけのセッションを「動きなし」と出さない)
  2. 本人が送った画像を、会話の記録から取り出す。画面から貼った画像を保存する
"""
from __future__ import annotations
import contextlib
import datetime as dt
import io
import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path
import ai_shurui as AS
from typing import Any

NE = Path(__file__).resolve().parent.parent

GAZOU_P, CHIISAI_P = NE / "okutta_gazou", NE / "_cache" / "chiisai"
ICHI_P = NE / "_cache" / "okutta"                  # 記録をどこまで読んだか。サーバーを起動し直しても、頭から読み直さない


# ---------- 1. ターミナルの表示 ----------
JIKAN = re.compile(r"(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?")
ASSHUKU = re.compile(r"^\s*(?:[^\w\s「『\"'(]\s*)?Compacting (?:conversation|at auto window|context)", re.I)
MAWARU = re.compile(r"^\s*[·✢✳✶✻✽*•]\s+\S[^()]*?(?:…|\.\.\.)?\s*\(([\dhms ]+)(?:\s*[·•)]|\s*$)")


def byou(s: str) -> int:
    m = JIKAN.match(s.strip())
    return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0) if m else 0


def hyouji(gyou: list[str]) -> tuple[str, int]:
    """ターミナルの行から (a = 圧縮中 / k = 作業中の印が出ている / 空, 経った秒)"""
    l = [x for x in gyou if x.strip()][-26:]
    m = next((y for x in reversed(l) if (y := MAWARU.match(x))), None)
    s = byou(m[1]) if m else 0
    if any(ASSHUKU.match(x) for x in l):
        return "a", s
    return ("k", s) if m else ("", 0)


class Miharu:
    """20 秒より長く記録が増えていないセッションだけ、ターミナルを 6 秒ごとに見る。画面を開いている間しか動かない"""

    def __init__(self, moto: str, hoka: Any = None) -> None:
        """moto = mycmux のセッションの分を配るアドレス。hoka = (GoalDesk の側のセッションの一覧を返す関数, その画面を返す関数)"""
        self.moto, self.hoka, self.saigo, self.toki = moto, hoka or (lambda: [], lambda i: None), 0.0, 0.0
        self.jou: dict[str, list[Any]] = {}          # 番号 → [印, 始まりの秒]
        threading.Thread(target=self.mawaru, daemon=True).start()

    def toru(self, p: str) -> Any:
        with urllib.request.urlopen(f"{self.moto}/api/{p}", timeout=20) as r:
            return json.load(r)

    def ichido(self) -> None:
        o = self.toru("ima?v=0")
        now, r = o["now"], {}
        for z in [*o["seki"], *self.hoka[0]()]:
            if z["st"] != "ugo" or now - z["s"] < 20 or not (z.get("kan") or now - z["s"] > 300):
                continue
            try:
                k, s = hyouji(["".join(y[1] for y in x) for x in (self.hoka[1](z["id"]) or self.toru("gamen?s=" + z["id"]))["l"]])
            except (OSError, ValueError, KeyError):
                continue
            if k:
                mae = self.jou.get(z["id"])
                a = round(max(z["s"], now - s) if k == "a" and s else z["s"])
                r[z["id"]] = [k, mae[1] if mae and mae[0] == k and abs(mae[1] - a) < 8 else a]
        self.jou, self.toki = r, time.time()

    def ima(self) -> dict[str, list[Any]]:
        """画面を閉じている間は見ていないので、開き直した直後の古い判定は渡さない"""
        return self.jou if time.time() - self.toki < 30 else {}

    def mawaru(self) -> None:
        while True:
            if time.time() - self.saigo < 15:
                try:
                    self.ichido()
                except (OSError, ValueError, KeyError):
                    pass
            time.sleep(6)


# ---------- 2. 画像 ----------
SHIRUSHI = b'"type":"image","source":{"type":"base64"'
ATTA: dict[str, tuple[Path, int, list[list[Any]]]] = {}
YOMI: dict[str, threading.Thread] = {}
HOZON: dict[str, int] = {}                           # 会話 → ICHI_P に残した場所
JOU2, NARABI = threading.Lock(), threading.Semaphore(3)      # 記録は 1 GB を超える物がある。何本も並べて読むと、ディスクが詰まる


def _gyou(ln: bytes) -> tuple[float, list[dict[str, Any]]] | None:
    """本人が送った画像の行なら (秒, 画像の列)。ツールの結果の画像は入れない"""
    if not ln.startswith(b"{") or b'"api-request-blob"' in ln[:200]:
        return None
    try:
        o = json.loads(ln)
    except ValueError:
        return None
    a = o.get("attachment") or {}
    c = a.get("prompt") if o.get("type") == "attachment" and a.get("type") == "queued_command" else (o.get("message") or {}).get("content") if o.get("type") == "user" and not o.get("isMeta") and not o.get("isSidechain") else None
    l = [x for x in c if isinstance(x, dict) and x.get("type") == "image" and (x.get("source") or {}).get("type") == "base64"] if isinstance(c, list) else []
    t = o.get("timestamp")
    return (dt.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp(), l) if l and t else None


def _hajime(i: str) -> tuple[Path | None, int, list[list[Any]]]:
    """記録のファイルと、前のサーバーが読み終えた場所"""
    p = AS.kiroku(i)
    with contextlib.suppress(OSError, ValueError):
        n, r = json.loads((ICHI_P / f"{i}.json").read_text(encoding="utf-8"))
        if p and p.stat().st_size >= n:
            HOZON[i] = n
            return p, n, r
    return p, 0, []


def _tsuzuki(i: str) -> None:
    """会話 i の記録を、前に読み終えた場所から、いまの終わりまで読む"""
    with NARABI:
        p, n, r = ATTA.get(i) or _hajime(i)
        if not p or not p.is_file():
            return
        r = list(r)
        with open(p, "rb", buffering=1 << 22) as f:
            f.seek(n)
            for ln in f:
                if not ln.endswith(b"\n"):
                    break
                if SHIRUSHI in ln and (x := _gyou(ln)):
                    r.append([round(x[0]), n, len(ln), len(x[1])])
                n += len(ln)
        ATTA[i] = (p, n, r)
        if n - HOZON.get(i, 0) > 5e6:
            with contextlib.suppress(OSError):
                ICHI_P.mkdir(parents=True, exist_ok=True)
                k = ICHI_P / f"{i}.{os.getpid()}"
                k.write_text(json.dumps([n, r]), encoding="utf-8")
                k.replace(ICHI_P / f"{i}.json")
                HOZON[i] = n


def okutta(i: str, matsu: float = 1.0) -> list[list[Any]] | None:
    """会話 i で本人が送った画像 [秒, 行の場所, 行の長さ, 枚数]。
    大きい記録は、読み終わるまで数分かかることがある。matsu 秒で読み終わらなければ None を返し、裏で読み続ける"""
    if not re.fullmatch(r"[0-9a-f]{8}", i):
        return []
    with JOU2:
        t = YOMI.get(i)
        if t is None or not t.is_alive():
            t = YOMI[i] = threading.Thread(target=_tsuzuki, args=(i,), daemon=True)
            t.start()
    t.join(matsu)
    return None if t.is_alive() else list(ATTA[i][2]) if i in ATTA else []


def okutta_e(i: str, basho: int, ban: int, haba: int) -> tuple[bytes, str] | None:
    import base64
    def aru() -> list[Any] | None:
        return next((x for x in (ATTA[i][2] if i in ATTA else []) if x[1] == basho and ban < x[3]), None)
    x = aru() or (okutta(i, 20) and aru())
    if not x:
        return None
    k = CHIISAI_P / f"{i}_{basho}_{ban}_{haba}.jpg"
    if haba and k.is_file():
        return k.read_bytes(), "image/jpeg"
    with open(ATTA[i][0], "rb") as f:
        f.seek(basho)
        y = _gyou(f.read(x[2]))
    if not y:
        return None
    s = y[1][ban]["source"]
    b = base64.b64decode(s["data"])
    return (chiisaku(b, k, haba), "image/jpeg") if haba else (b, s.get("media_type") or "image/png")


def chiisaku(b: bytes, k: Path, haba: int) -> bytes:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(b)))
    im.thumbnail((haba, haba * 2), Image.LANCZOS)
    if im.mode not in ("RGB", "L"):
        m = im.convert("RGBA")
        im = Image.new("RGB", m.size, "#ffffff")
        im.paste(m, mask=m.getchannel("A"))
    k.parent.mkdir(parents=True, exist_ok=True)
    im.save(k, "JPEG", quality=84)
    return k.read_bytes()


KATACHI = {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}
NAMAE = re.compile(r"gazou_\d{6}_\d{6}_\d{3}\.(?:png|jpg|gif|webp)")


def hozon(b: bytes) -> dict[str, Any]:
    """画面から貼った画像を保存する。中身を開いて確かめ、名前はこちらで付ける"""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(b)) as im:
            im.verify()
            kd = KATACHI.get(im.format or "")
    except Exception:                                # noqa: BLE001  壊れた画像は、PIL がいろいろな例外を出す
        kd = None
    if not kd:
        return {"ok": False, "w": "この形式の画像は送れない。PNG・JPEG・GIF・WebP なら送れる"}
    GAZOU_P.mkdir(exist_ok=True)
    n = time.time()
    p = GAZOU_P / f"gazou_{time.strftime('%y%m%d_%H%M%S', time.localtime(n))}_{int(n * 1000) % 1000:03d}.{kd}"
    with open(p, "xb") as f:
        f.write(b)
    return {"ok": True, "na": p.name, "p": p.as_posix()}


def haritsuke(na: str, haba: int) -> tuple[bytes, str] | None:
    if not NAMAE.fullmatch(na):
        return None
    p = next((f for d in (GAZOU_P, NE / "okutta_gazou") if (f := d / na).is_file()), None)      # 検査用のサーバーは保存先が別。会話には、本物で送った画像も出る
    if not p:
        return None
    k = CHIISAI_P / f"{na}_{haba}.jpg"
    if haba:
        return (k.read_bytes() if k.is_file() else chiisaku(p.read_bytes(), k, haba)), "image/jpeg"
    return p.read_bytes(), "image/" + {"jpg": "jpeg"}.get(p.suffix[1:], p.suffix[1:])
