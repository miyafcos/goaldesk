"""前提の一覧。会話の中で AI が読んだファイルのうち、今もある物を「もらった物・仕様」「決まり・覚え書き」「前の仕事の資料」「この仕事で作った物」に分ける。

zentei(会話の並び)   → [[組, [[番号, 画面に出す名前, 置き場所, 最後に触った分, 読んだ回数, 直した=1], …], 残りの数], …]
名前は、決まりや覚え書きのように英字の名前の文書では、中の見出しか説明を使う。
"""
from __future__ import annotations

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import kishu as KS
import kotoba as KO
import kura as KU

KUMI = ["もらった物・仕様", "決まり・memory", "前の仕事の資料", "この仕事で作った物"]
KIMARI = re.compile(r"/\.claude(?:-codex/config)?/(?:projects/[^/]+/memory|references|rules)/|/\.claude(?:-codex/config)?/CLAUDE\.md$|/(?:wiki|yoi-shigoto|基準|決まり)/|_?(?:決まり|仕様書?|ルール|要綱|spec-?lock)[^/]*$", re.I)
MORATTA = re.compile(r"^(?:X:|G:|//)|/(?:Downloads|受領|受信|先方|もらった|支給|素材)[^/]*/", re.I)
# 作業の途中で出来る物と、名前から中身が分からない物
TOCHUU = re.compile(r"[{}*<>]|/(?:_?cold-read|_?raw|_?tmp|_?temp|_ためし|_試し[^/]*|_?bak|_?backup|_archive|_quarantine|logs?|cache|state|dist|build|target|\.[a-z]+-wt|out|stderr)(?:/|$)|/(?:round\d\w*|body|prompt|result|output|done|status|progress|stderr|stdout|answer|reply|claim|final|page|index|report|merge_report|match|changes|[a-z0-9]{1,3})\.(?:md|txt|html?|csv|tsv)$|(?:_log|\.log|_err|_out|_diff|std(?:out|err))\.(?:txt|md)$|/log_\w+\.txt$|-(?:DONE|REVIEW|ASK|ANSWER|PROGRESS)[-\d]*\.md$|\.bak", re.I)
MISENAI = re.compile(r"/memory/(?:MEMORY|INDEX_[^/]*|ARCHIVE)\.md$|/_?(?:CHANGELOG|README|HANDOFF|PLAN|TODO)[^/]*\.(?:md|txt)$|/(?:SKILL|AGENTS)\.md$", re.I)
WABUN = re.compile(r"[ぁ-んァ-ヶ一-鿿]")
BASHO = [(re.compile(r"/\.claude(?:-codex/config)?/projects/[^/]+/memory/"), "memory"), (re.compile(r"/yoi-shigoto/"), "良い仕事の基準"), (re.compile(r"/\.claude(?:-codex/config)?/(?:references|rules)/|/\.claude(?:-codex/config)?/CLAUDE\.md$"), "CLAUDE.md・rules"), (re.compile(r"/skills/"), "skill")]
KAGIRI, TSUGI = 260, 24                          # 調べる数 (新しい順) と、1 組に出す数
_IRU: dict[str, tuple[float, bool, float]] = {}  # 場所 → (調べた時刻, あるか, 作られた時刻)


def _aru(p: str) -> tuple[bool, float]:
    """今もあるか。会社の Dropbox と Google ドライブは、問い合わせが遅いので 10 分は聞き直さない"""
    z = _IRU.get(p)
    if z and time.time() - z[0] < 600:
        return z[1], z[2]
    try:
        s = os.stat(p)
        r = (True, s.st_ctime)
    except OSError:
        r = (False, 0.0)
    _IRU[p] = (time.time(), *r)
    return r


def _folder(p: str) -> str:
    """置き場所。決まりと覚え書きは役割の名前、ほかはひとつ上のフォルダ (英字だけの名前なら、もうひとつ上)"""
    for r, w in BASHO:
        if r.search(p):
            return w
    l = [x.name for x in list(Path(p).parents)[:4]]
    return KO.yomeru(next((x for x in l if WABUN.search(x)), l[0] if l else ""))


@lru_cache(maxsize=2048)
def _dai(p: str) -> str:
    """英字の名前の文書を、中の見出しか説明で呼ぶ。無ければ空"""
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            t = f.read(3000)
    except OSError:
        return ""
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    a = re.search(r"^#\s+(.+)$", t[m.end() if m else 0:], re.M)
    b = re.search(r"^description:\s*[\"']?(.+?)[\"']?\s*$", m[1], re.M) if m else None
    for x in (a, b):
        if x and WABUN.search(x[1]):
            w = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", lambda y: y[1] or "", x[1]).strip()
            w = re.split(r"(?<=[^\s(（])。| \(\d{4}-", w)[0]
            return KO.fuseru(w if len(w) <= 60 else w[:59] + "…")
    return ""


def _na(p: str) -> str:
    n = Path(p).name
    return (_dai(p) if n.lower().endswith((".md", ".txt")) and not WABUN.search(n) else "") or KO.yomeru(n)


def zentei(l: list[dict[str, Any]]) -> list[list[Any]]:
    d: dict[str, list[Any]] = {}
    for z in l:
        hajime = z["say"][0][0] * 60 + KU.BASE if z.get("say") else 0
        for i, (r, w, t) in (z.get("fa") or {}).items():
            p = KO.FAIRU.get(i)
            if not p or not re.match(rf"{KS.NE}|//", p) or TOCHUU.search(p) or MISENAI.search(p):
                continue
            x = d.setdefault(i, [0, 0, 0, hajime, p])
            x[0], x[1], x[2], x[3] = x[0] + r, x[1] + w, max(x[2], t), min(x[3] or hajime, hajime)
    n = sorted(d.items(), key=lambda x: -x[1][2])[:KAGIRI]
    with ThreadPoolExecutor(16) as ex:
        aru = list(ex.map(lambda x: _aru(x[1][4]), n))
    kumi: dict[str, list[Any]] = {k: [] for k in KUMI}
    mita: set[str] = set()
    for (i, (r, w, t, hajime, p)), (ok, tsukutta) in zip(n, aru):
        na = Path(p).name
        if not ok or na.lower() in mita:         # 同じ名前の写しは、最後に触った 1 つだけ
            continue
        mita.add(na.lower())
        k = KUMI[1] if KIMARI.search(p) else KUMI[0] if MORATTA.search(p) and not w else KUMI[3] if w or tsukutta > hajime else KUMI[2]
        if k in KUMI[2:] and not WABUN.search(na) and not (na.lower().endswith((".md", ".html")) and _dai(p)):     # 英字だけの名前は、途中の物がほとんど
            continue
        kumi[k].append([i, p, t, r, int(w > 0)])
    return [[k, [[i, _na(p), _folder(p), t, r, w] for i, p, t, r, w in x[:TSUGI]], max(0, len(x) - TSUGI)] for k, x in kumi.items() if x]
