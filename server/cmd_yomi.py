"""コマンドの中身から、「していること」を日本語にする。説明が英語だけのときと、説明の付かない AI (Codex) の作業に使う。

yomi(コマンド, 作業フォルダ) → (種類, していること, 触っているファイル, 書いている字)
種類: r=読む x=動かす w=書く m=待つ
"""
from __future__ import annotations

import re

import kishu as KS

KAKU = "png|jpe?g|webp|gif|svg|pdf|html?|xls[xm]?|doc[xm]?|ppt[xm]?|mp4|mov|csv|tsv|md|jsonl?|py|js|mjs|ts|tsx|css|rs|swift|toml|ya?ml|txt|ps1|cmd|sh"
ZETTAI = re.compile(rf"(?:{KS.NE}|/[cdgx]/|~/)[^\s'\"`<>|*?;,(){{}}\[\]$]*?\.(?:{KAKU})\b", re.I)
KAKOI = re.compile(rf"['\"`]((?:{KS.NE}|/[cdgx]/|~/|\.{{0,2}}[\\/])?[^'\"`\n<>|*?;$]{{1,240}}?\.(?:{KAKU}))['\"`]", re.I)       # 空白の入った場所は、引用符の中だけで拾う
SOTAI = re.compile(rf"(?<![\w./\\:~-])((?:[\w\-.぀-ヿ一-鿿々ー（）()]+[\\/])*[\w\-.぀-ヿ一-鿿々ー（）()]+\.(?:{KAKU}))(?![\w\\/])", re.I)
WABUN = re.compile(r"[ぁ-んァ-ヶ一-鿿]")
MAEOKI = re.compile(r"^\s*(?:(?:\$OutputEncoding\s*=\s*)?\[Console\]::OutputEncoding\s*=[^;\n]*[;\n]|\$\w+\s*=\s*'[^'\n]*'\s*[;\n]|\$\w+\s*=\s*\"[^\"\n]*\"\s*[;\n]|\$ErrorActionPreference[^;\n]*[;\n]|cd\s+[^;&\n]+(?:&&|;|\n)|Set-Location[^;\n]*[;\n]|export\s+\w+=\S*\s*[;&\n]+|[A-Z_]+=\S+\s+(?=\S)|&\s+)", re.I)
PATCH = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$", re.M)

NEMURU = re.compile(r"^(?:Start-Sleep|sleep)\b[^;|&\n]*$", re.I)
TEST = re.compile(r"\b(?:pytest|vitest|jest|unittest|cargo\s+(?:\+\S+\s+)?(?:test|nextest)|npm\s+(?:run\s+)?test\S*|playwright\s+test|go\s+test|swift\s+test|xcodebuild\b[^\n]*\btest)\b", re.I)
SHIRABE = re.compile(r"(?:\btsc\b|typescript[\\/]bin[\\/]tsc|\bmypy\b|\bpyright\b|\beslint\b|\bruff\b|cargo\s+(?:check|clippy)|py_compile|node\s+--check)", re.I)
BUILD = re.compile(r"(?:npm\s+run\s+build|vite\s+build|cargo\s+build|\bxcodebuild\b|\bmsbuild\b|tauri\s+build)", re.I)
GIT = re.compile(r"\bgit\s+(?:-[Cc]\s+\S+\s+|--\S+\s+)*([a-z][a-z-]*)", re.I)
KAKI = re.compile(r"write_text|write_bytes|Set-Content|Out-File|Add-Content|WriteAll(?:Text|Lines|Bytes)|open\([^()\n]*,\s*['\"][wa]b?\+?['\"]|\.save\(|\bCopy-Item\b|\bNew-Item\b|\bcp\s+-?\w*\s*\S+\s+\S+|\bmkdir\b|\btee\b|json\.dump\(", re.I)
SAGASU = re.compile(r"(?:^|[\s;|&(])(?:rg|grep|egrep|findstr|Select-String|sls)(?=\s)", re.I)
RETSU = re.compile(r"(?:^|[\s;|&(])(?:Get-ChildItem|gci|ls|dir|find|fd|tree|Test-Path|Get-Item|Resolve-Path)(?=\s|$)|rg\s+(?:-\S+\s+)*--files", re.I)
YOMU = re.compile(r"(?:^|[\s;|&(=])(?:Get-Content|gc|cat|sed\s+-n|head|tail|type|less|bat)(?=\s)|read_text|read_bytes|ReadAll(?:Text|Lines|Bytes)|json\.loads?\(|open\(", re.I)
WEB = re.compile(r"\b(?:curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|irm)\b[^\n]*?https?://([^/\s'\"]+)", re.I)
DAIHON = re.compile(r"(?:python3?(?:\.exe)?|\bpy|node|bash|powershell(?:\.exe)?|pwsh)['\"]?\s+(?:-(?:X\s+utf8|[A-Za-z]+(?:\s+Bypass)?)\s+)*['\"]?([^\s'\"]+\.(?:py|js|mjs|sh|ps1))", re.I)
TOKI = re.compile(r"^(?:Get-Date|date|pwd|Get-Location|whoami|hostname)\b", re.I)
SENTAN = {"status", "diff", "log", "show", "blame", "grep", "ls-files", "rev-parse", "branch", "merge-base", "ls-tree", "cat-file", "describe", "rev-list", "shortlog", "reflog", "fetch"}


def na(p: str) -> str:
    n = re.split(r"[\\/]", p.rstrip("\\/"))[-1]
    return n if len(n) <= 34 else n[:20] + "…" + n[-12:]


def tadasu(p: str, cwd: str) -> str:
    """場所を、ドライブから始まる形にそろえる"""
    p = p.strip().replace("\\\\", "\\").replace("\\", "/")
    if re.match(rf"(?:{KS.NE}|/[cdgx]/|~/)", p):
        return p
    return cwd.replace("\\", "/").rstrip("/") + "/" + re.sub(r"^(?:\./)+", "", p) if cwd else p


def basho(c: str, cwd: str = "") -> list[str]:
    """コマンドに書いてあるファイル。出てきた順、同じ物は 1 回"""
    r: list[str] = []
    s = c[:20000]
    l = sorted([(m.start(), m[0]) for m in ZETTAI.finditer(s)] + [(m.start(1), m[1]) for m in KAKOI.finditer(s)] + [(m.start(1), m[1]) for m in SOTAI.finditer(s)])
    saki = -1
    for i, p in l:
        if i < saki or "://" in p:
            continue
        q = tadasu(p, cwd)
        saki = i + len(p)
        if q not in r and "/../" not in q and not re.search(r"/(?:python|node|npm|git|powershell)\.\w+$", q):
            r.append(q)
    return r


def honmei(l: list[str]) -> str:
    """いくつかあるファイルのうち、画面に出す 1 つ。人が読む物 → 絵 → ほか、の順で最後の物"""
    for rx in (r"\.(?:pdf|doc[xm]?|xls[xm]?|ppt[xm]?|html?|mp4|mov)$", r"\.(?:md|txt|csv|tsv)$", r"\.(?:png|jpe?g|webp|svg)$"):
        x = [p for p in l if re.search(rx, p, re.I)]
        if x:
            return x[-1]
    return l[-1] if l else ""


HONBUN = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n[\s\S]*?\n\1\b")
KIDOU = r"(?<![\w.])(?:python3?(?:\.exe)?|py|node|bash|powershell(?:\.exe)?|pwsh|\$\{?(?:P|PY|PYTHON|NODE)\}?)['\"]?\s"
UGOKASU = re.compile(KIDOU + r"+(?:-(?:X\s+utf8|[A-Za-z]+(?:\s+Bypass)?)\s+)*['\"]?([^\s'\";|&<>]+\.(?:py|js|mjs|sh|ps1))\b", re.I)
DAIHON_NA = re.compile(r"[^\s'\";|&<>()]+\.(?:py|js|mjs|sh|ps1)\b", re.I)


def ura_yomi(c: str) -> str:
    """裏で動かし続けるコマンドの題。準備で書いたファイルでなく、最後に動かすプログラムを言う。見つからなければ空"""
    s = HONBUN.sub("\n", c)
    l = UGOKASU.findall(s) or (DAIHON_NA.findall(s) if re.search(KIDOU, s, re.I) else [])      # 起動を短い関数にまとめ、台本の名前を引数で渡す書き方もある
    return f"{na(l[-1])} を動かしている" if l else ""


def yomi(c: str, cwd: str = "") -> tuple[str, str, str, str]:
    c = c.strip()
    m = PATCH.findall(c)
    if m:
        f = tadasu(m[-1][1], cwd)
        t = "\n".join(x[1:] for x in c.split("\n") if x.startswith("+"))[:1600]
        return "w", f"{na(f)} を{'書いて' if m[-1][0] == 'Add' else '消して' if m[-1][0] == 'Delete' else '直して'}いる" + (f"（ほか {len(m) - 1} ファイル）" if len(m) > 1 else ""), f, t
    while (x := MAEOKI.match(c)) and x.end():
        c = c[x.end():].lstrip()
    if NEMURU.match(c):
        return "m", "時間を置いて待っている", "", ""
    if TEST.search(c):
        return "x", "テストを動かしている", "", ""
    if SHIRABE.search(c):
        return "x", "プログラムの誤りを調べている", "", ""
    if BUILD.search(c):
        return "x", "アプリを組み立てている", "", ""
    g = GIT.match(c)
    if g:
        v = g[1].lower()
        return ("r", "変更の記録を見ている", "", "") if v in SENTAN else ("x", "変更を記録している" if v in ("add", "commit") else "変更をまとめている", "", "")
    l = basho(c, cwd)
    f = honmei(l)
    if KAKI.search(c):
        return "w", f"{na(f)} を書いている" if f else "ファイルを書いている", f, ""
    w = WEB.search(c)
    if w:
        return "r", f"{w[1]} を読んでいる", "", ""
    d = DAIHON.search(c)
    if d:
        p = tadasu(d[1], cwd)
        z = [x for x in l if x != p and not re.search(r"\.(?:py|js|mjs|sh|ps1)$", x, re.I)]
        return "x", f"{na(p)} を動かしている", honmei(z), ""
    if RETSU.search(c) and not YOMU.search(c):
        return "r", "ファイルを探している", "", ""
    if SAGASU.search(c) and not re.match(r"(?:Get-Content|cat|gc)\b", c, re.I):
        m2 = next((x for x in re.findall(r"['\"]([^'\"\n]{2,60})['\"]", c) if WABUN.search(x) and "/" not in x and "\\" not in x), "")
        return "r", f"「{m2[:24]}」を探している" if m2 else f"{na(f)} の中を探している" if len(l) == 1 else "ファイルの中を探している", f if len(l) == 1 else "", ""
    if YOMU.search(c) and f:
        return "r", f"{na(f)} を読んでいる" + (f"（ほか {len(l) - 1} ファイル）" if len(l) > 1 else ""), f, ""
    if TOKI.match(c):
        return "r", "作業の場所と時刻を見ている", "", ""
    if f:
        return "x", f"{na(f)} を調べている", f, ""
    return "x", "コマンドを動かしている", "", ""


# ---------- Codex は、JavaScript の中からコマンドを呼ぶ ----------
MOJI = re.compile(r"`((?:[^`\\]|\\.)*)`|\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'", re.S)
COMMAND = re.compile(r"^\s*(?:@'|&\s|\$\w+\s*=|\[Console\]|(?:rg|git|python|py|node|npm|npx|cargo|ls|dir|cat|sed|grep|curl|pwd|date|cd|if|foreach|Get-|Set-|Select-|Test-|Start-|New-|Copy-|Move-|Remove-|Resolve-|Write-|Invoke-|Measure-|ConvertFrom-)\S*)", re.I)


def _toku(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": ""}.get(m[1], m[1]), s, flags=re.S)


def js_yomi(js: str, cwd: str = "") -> tuple[str, str, str, str]:
    """Codex の 1 回の呼び出しから、[種類, していること, ファイル, 書いている字]"""
    js = js[:60000]
    if "*** Begin Patch" in js:
        return yomi(js if "\n*** " in js else _toku(js), cwd)
    m = re.search(r"view_image\(\s*\{[^}]*?path\s*:\s*(?:`([^`]*)`|\"([^\"]*)\"|'([^']*)')", js)
    if m:
        p = tadasu(_toku(next(x for x in m.groups() if x)), cwd)
        return "r", f"{na(p)} を見ている", p, ""
    if "web__run" in js or "web.run" in js:
        q = re.search(r"\bq\s*:\s*(?:`([^`]*)`|\"([^\"]*)\"|'([^']*)')", js)
        if q:
            return "r", f"「{next(x for x in q.groups() if x)[:40]}」を調べている", "", ""
        u = re.search(r"https?://([^/\s'\"`]+)", js)
        return "r", f"{u[1]} を読んでいる" if u else "ウェブで調べている", "", ""
    y = kariyobi(js, cwd)                       # 前に置いた短い関数を呼んでいるとき
    if y:
        return y
    cs = [_toku(next((x for x in y if x), "")) for y in MOJI.findall(js)]
    cs = [x for x in cs if COMMAND.match(x) and len(x) > 2]
    if not cs:
        if "write_stdin" in js:
            return "m", "動かした物が終わるのを待っている", "", ""
        if "clock__" in js:
            return "r", "作業の場所と時刻を見ている", "", ""
        return yomi(js, cwd) if re.search(r"Get-Content|rg |Select-String", js) else ("x", "コマンドを動かしている", "", "")
    r = [yomi(x, cwd) for x in cs]
    # いくつも一緒に動かしたときは、書く物 → 動かす物 → 読む物、の順で 1 つを出す
    return next((x for k in "wxr" for x in r if x[0] == k and x[1] != "コマンドを動かしている"), r[0])


YOBI = re.compile(r"\bload\(\s*['\"`](\w*)['\"`]\s*\)")
NAOSU = re.compile(r"\b(?:edit|write|change|patch|replace|apply|save|insert)\w*\(|load\(\s*['\"`](?:edit|write|change|patch|replace|apply|save|insert)", re.I)
SAGASHI = re.compile(r"load\(\s*['\"`](?:rg|q|grep|match|hit|find|search)", re.I)


def kariyobi(js: str, cwd: str) -> tuple[str, str, str, str] | None:
    """Codex は、読む・探す・直すの短い関数を先に置いて、名前で呼ぶことが多い。名前とファイルから言う"""
    if not YOBI.search(js) or re.match(r"\s*store\(", js):
        return None
    l = basho(_toku(js), cwd)
    f = honmei(l)
    if not f:
        return None
    hoka = f"（ほか {len(l) - 1} ファイル）" if len(l) > 1 else ""
    if NAOSU.search(js):
        return "w", f"{na(f)} を直している" + hoka, f, ""
    if SAGASHI.search(js) and len(l) < 2:
        return "r", f"{na(f)} の中を探している", f, ""
    return "r", f"{na(f)} を読んでいる" + hoka, f, ""


def hirou(c: str, cwd: str = "") -> list[str]:
    """読んだファイルとして残す物 (前提の一覧に使う)"""
    return basho(c, cwd) if YOMU.search(c) or SAGASU.search(c) else []
