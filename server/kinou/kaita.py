"""会話が、この 3 日にどのファイルに書いたか。タスクの「作った物」と、同じファイルに書いているセッションの重なりに使う。

  kaita.py < 会話の番号の列 (JSON)   → {会話: {ファイル: [今日の回数, 3 日の回数, 最後に書いた時刻 (UTC)]}}
  kaita.py kyou < …                  今日の分だけを読む (母艦の見直し用。24 本を 3 日分読むと 1 分近くかかる)

記録が数百 MB になり、読んでいる間は画面の返事が遅くなるので、サーバーとは別のプロセスで動かす (task_ai.py の kaita_yomu)。
会話の記録にあるツール呼び出しから数える。Edit・Write は対象のファイルを、シェルは書き込む命令 (>・sed -i・cp・mv・書き込みを含む Python) と
同じ区切りに出てくるファイルだけを数える。読んだだけのファイルは入れない。
ponytail: 別のスクリプトの中で組み立てたパスは拾えない。漏れが困るようになったら、フォルダの変更をその場で記録する方式に替える"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import ai_shurui as AS
from typing import Any


YONDA = Path(tempfile.gettempdir()) / "makaseta_kaita.json"      # 前に読んだ所と、そこまでの結果。今日の分だけで数 GB あり、毎回頭から読むと 1 分を超える。消えても、次に読み直すだけ
KAKU = r"\.(?:js|css|py|html|md|json|xlsx|docx|pptx|pdf|ts|tsx|rs|svg|yaml|yml|swift)"
HERE_D = re.compile(r"([^\n]*?)<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n(.*?)\n\2(?=\n|$|\))", re.S)
KOTO = re.compile(r"['\"]([^'\"\n]{1,220}?" + KAKU + r")['\"]")
KAKIKOMI = re.compile(r"write_text|write_bytes|open\([^)\n]{0,160}?['\"][wax]b?\+?['\"]|shutil\.(?:copy|move)|\.save\(")
SAKI = re.compile(r"(?<![0-9&])>>?\s*(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|<>()]+))")
KARI = re.compile(r"/(?:tmp|temp|scratchpad)/|/_cache/|/_tmp", re.I)


def naosu(p: str, moto: str) -> str:
    """Git Bash と Windows の書き方をそろえ、相対パスは、そのときの作業フォルダからのパスにする"""
    p = p.strip().replace("\\\\", "/").replace("\\", "/")
    p = re.sub(r"^/([a-zA-Z])/", lambda m: m[1].upper() + ":/", p)
    if not re.match(r"[A-Za-z]:/", p):
        if p.startswith(("/", "~", "$", "http")) or not moto:
            return ""
        p = moto.rstrip("/") + "/" + p
    return posixpath.normpath(p[:1].upper() + p[1:])


def shell(c: str, cwd: str) -> Iterator[str]:
    """シェルの命令 1 回が書いたファイル"""
    moto = naosu(cwd, "") if cwd else ""

    def cd(w: str) -> None:
        nonlocal moto
        for m in re.finditer(r"(?:^|[;&|(\n])\s*(?:cd|Set-Location)\s+(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|)]+))", w):
            moto = naosu(next(x for x in m.groups() if x), moto) or moto

    def gyou(w: str) -> Iterator[str]:
        for s in re.split(r"[;\n]|&&|\|\|?", w):
            cd(s)
            for m in SAKI.finditer(s):
                yield naosu(next(x for x in m.groups() if x), moto)
            t = [x.strip("\"'") for x in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", s)]
            if t and (t[0] in ("cp", "mv", "Copy-Item", "Move-Item") or (t[0] == "sed" and "-i" in t)):
                for x in t[-1:] if t[0] != "sed" else t[2:]:
                    if re.search(KAKU + r"$", x):
                        yield naosu(x, moto)

    i = 0
    for m in HERE_D.finditer(c):
        yield from gyou(c[i:m.start()] + m[1] + " " + m[3])
        i = m.end()
        if re.search(r"python|\bpy\b|node|\$P\b", m[1] + m[3], re.I) and KAKIKOMI.search(m[4]):
            yield from (naosu(x, moto) for x in KOTO.findall(m[4]))
    yield from gyou(c[i:])


def kaita(x: dict[str, Any], cwd: str) -> set[str]:
    i, n = x.get("input") or {}, x.get("name")
    r: set[str] = set()
    if n in ("Edit", "Write", "MultiEdit"):
        p = naosu(str(i.get("file_path") or ""), cwd)
        r.add(p)
        w = str(i.get("content") or "")
        if p.endswith(".py") and KARI.search(p + "/") and KAKIKOMI.search(w):      # 一時フォルダに書いた直し用のスクリプト。流すと、中に名前のあるファイルが替わる
            r |= {naosu(y, "") for y in KOTO.findall(w)}
    elif n in ("Bash", "PowerShell"):
        r |= set(shell(str(i.get("command") or ""), cwd))
    return {p for p in r if p and re.search(KAKU + r"$", p) and not KARI.search(p)}


def kiwa(f: Path, kara: str) -> int:
    """kara より前の行を飛ばす位置。記録は時刻の順に足されるので、二分探索で足りる (1 本 1 GB を超える記録があり、頭から読むと遅い)"""
    a, b = 0, f.stat().st_size
    with open(f, "rb") as h:
        while b - a > 8_000_000:
            m = (a + b) // 2
            h.seek(m)
            h.readline()
            t = next((x[1].decode() for x in (re.search(rb'"timestamp":"([0-9T:-]{19})', h.readline()) for _ in range(40)) if x), "")
            a, b = (m, b) if t and t < kara else (a, m)
    return max(0, a - 8_000_000)


def yomu(f: Path, kara: str, kyou: str, mae: tuple[int, dict[str, list[Any]]] | None = None) -> tuple[int, dict[str, list[Any]]]:
    """(読んだ所, {ファイル: [今日書いた回数, 全部の回数, 最後に書いた時刻]})。mae = 前に読んだ所と結果。記録は後ろに足されるだけなので、続きから読む"""
    made, r = mae if mae and mae[0] <= f.stat().st_size else (0, {})
    with open(f, "rb") as h:
        if made:
            h.seek(made)
        elif made := kiwa(f, kara):
            h.seek(made)
            made += len(h.readline())
        for g in h:
            if not g.endswith(b"\n"):                  # 書いている途中の行。次に読む
                break
            made += len(g)
            if b'"tool_use"' not in g or len(g) > 600_000:
                continue
            m = re.search(rb'"timestamp":"([0-9T:-]{19})', g)
            if not m or m[1].decode() < kara:
                continue
            try:
                o = json.loads(g)
            except ValueError:
                continue
            c = (o.get("message") or {}).get("content")
            for x in c if isinstance(c, list) else []:
                if isinstance(x, dict) and x.get("type") == "tool_use":
                    for p in kaita(x, str(o.get("cwd") or "")):
                        x1 = m[1].decode()
                        n = r.get(p, [0, 0, ""])
                        r[p] = [n[0] + (x1 >= kyou), n[1] + 1, max(n[2], x1)]
    return made, r


def utc(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t))


def oboeru(yo: dict[str, Any]) -> None:
    kari = YONDA.with_name(f"{YONDA.name}.{os.getpid()}")
    try:
        kari.write_text(json.dumps(yo, ensure_ascii=False), encoding="utf-8")
        kari.replace(YONDA)
    except OSError:                                        # 覚えられなくても、答えは出せる
        kari.unlink(missing_ok=True)


def toru(ids: set[str], dake: bool = False) -> dict[str, dict[str, list[Any]]]:
    kyou = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    kara = kyou if dake else kyou - 2 * 86400
    fs = sorted((f for d in AS.kiroku_ne() for f in d.glob("*/*.jsonl") if f.name[:8] in ids and f.stat().st_mtime > kara), key=lambda f: -f.stat().st_size)
    if not fs:
        return {}
    al: dict[str, dict[str, list[Any]]] = {}
    han = f"{utc(kara)}/{utc(kyou)}/"
    try:
        yo = {k: v for k, v in json.loads(YONDA.read_text(encoding="utf-8")).items() if utc(kyou) in k}      # きのうまでの分は捨てる
    except (OSError, ValueError):
        yo = {}
    with ProcessPoolExecutor(min(4, len(fs))) as ex:       # 文字列を読む計算が主なので、スレッドでは速くならない
        te = {ex.submit(yomu, f, utc(kara), utc(kyou), yo.get(han + str(f))): f for f in fs}
        for t in as_completed(te):
            yo[han + str(te[t])] = list(t.result())
            oboeru(yo)                                     # 終わった物から 1 本ごとに。途中で止められても、次は続きから読める
    for f in fs:
        y = al.setdefault(f.name[:8], {})                  # 同じ会話の記録が 2 つのフォルダに分かれていれば足す
        for q, n in yo[han + str(f)][1].items():
            o = y.get(q, [0, 0, ""])
            y[q] = [o[0] + n[0], o[1] + n[1], max(o[2], n[2])]
    return al


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")              # type: ignore[union-attr]
    print(json.dumps(toru(set(json.load(sys.stdin)), "kyou" in sys.argv[1:]), ensure_ascii=False))
