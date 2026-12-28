"""指定されたフォルダの直下にある文書だけを読む。"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from typing import BinaryIO

NE = (Path.home() / "_work", Path.home() / "reports")
# _work と reports の一部は、容量のため D: に移してあり、C: からはリンクで開く。リンクの先だけをここで許す。
SAKI = (*NE, Path("D:/cold/_work"), Path("D:/home/reports"))
BUN = frozenset(".md .txt .csv .tsv .rst .log .json .jsonl .xml .html .htm .py .js .css .ts .yaml .yml .toml".split())
HIMITSU = re.compile(
    r"credential|password|secret|token|service.?account|cookie|パスワード|暗証|(?:^|[_ .-])pw(?:$|[_ .-])|^\.env(?:$|\.)|^id_(?:rsa|dsa|ecdsa|ed25519)|"
    r"^(?:auth\.json|\.ssh|\.gnupg|\.git)$|\.(?:pem|key|p12|pfx|ppk)(?:$|\.)", re.I)
DAME = "このフォルダは読めない。_work か reports の中のフォルダを選んでほしい"


def _haninai(p: Path, basho: tuple[Path, ...] = SAKI) -> bool:
    if not p.is_absolute() or not any(ne in p.parents for ne in basho):
        return False
    parts = [s.casefold() for s in p.parts[1:]]
    if any(":" in s or s.endswith((" ", ".")) or HIMITSU.search(s) for s in parts):
        return False
    return ("yomi", "data") not in zip(parts, parts[1:])


def _folder(saki: str) -> Path:
    if not isinstance(saki, str) or not saki or "\0" in saki:
        raise ValueError(DAME)
    p = Path(saki)
    try:
        if _haninai(p, NE):
            ne = p.resolve(strict=True)
            if _haninai(ne) and ne.is_dir():
                return ne
    except (OSError, ValueError, RuntimeError):
        pass
    raise ValueError(DAME)


def folder_ok(saki: str) -> bool:
    try:
        _folder(saki)
        return True
    except ValueError:
        return False


def _hiraita(f: BinaryIO, p: Path) -> bool:
    """名前を確かめてから開くまでに、別の場所に差し替わっていないか。"""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        path = ctypes.create_unicode_buffer(32768)
        getpath = ctypes.windll.kernel32.GetFinalPathNameByHandleW
        getpath.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
        getpath.restype = wintypes.DWORD
        n = getpath(msvcrt.get_osfhandle(f.fileno()), path, len(path), 0)
        if not 0 < n < len(path) or Path(path.value.removeprefix("\\\\?\\")) != p:
            return False
    elif p.resolve(strict=True) != p:
        return False
    opened = os.fstat(f.fileno())
    return stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1 and os.path.samestat(opened, p.stat())


def _bun(p: Path) -> str | None:
    if not _haninai(p) or p.suffix.lower() not in BUN:
        return None
    try:
        # フォルダの外にある物を、内側の別名から読ませない。ハードリンクも除く。
        if p.resolve(strict=True) != p or not p.is_file() or p.stat().st_nlink != 1:
            return None
        with p.open("rb") as f:
            if not _hiraita(f, p):
                return None
            data = f.read(64 * 1024 + 1)
        if len(data) > 64 * 1024 or b"\0" in data:
            return None
        s = data.decode("utf-8-sig")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|-----BEGIN [A-Z ]*PRIVATE KEY-----", s):
            return None
        return s
    except (OSError, RuntimeError, UnicodeError):
        return None


def folder(saki: str) -> dict[str, object]:
    ne = _folder(saki)
    # ponytail: 1 回の入力を抑える。子フォルダをたどらず、上限と省略の有無も渡す。
    files: list[dict[str, str]] = []
    nokori, habuita = 24000, False
    try:
        for p in ne.iterdir():
            if len(files) >= 30 or not nokori:
                habuita = True
                break
            s = _bun(p)
            if s is None:
                habuita = True
                continue
            files.append({"na": p.name, "w": s[:nokori]})
            habuita |= len(s) > nokori
            nokori -= len(s[:nokori])
    except OSError as exc:
        raise ValueError("フォルダを開けなかった") from exc
    return {"直下の文書": files, "省いた部分がある": habuita}
