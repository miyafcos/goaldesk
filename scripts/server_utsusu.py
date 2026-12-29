"""サーバー (Python と画面のファイル) のコードを、開発フォルダからこのリポジトリの server/ に写す。

    python -X utf8 scripts/server_utsusu.py <開発フォルダ> [--miru]

直すのは開発フォルダの方で、server/ は直接直さない。このスクリプトを流して作り直す。--miru は、書かずに調べるだけ。

- 写すのは、下の IRU に当たるファイルだけ。IRU にも IRANAI にも当たらない新しいファイルがあれば、何も書かずに止まる
- 1 台の PC にしか合わない言葉は、KAERU と、開発フォルダの buhin/github/kaeru.json (名前の入った分) で置き換える
- 場所・アドレス・API キーと、buhin/github/kinshi.py が出す名前が残っていれば、何も書かずに止まる
- 最後に、ファイルの一覧と中身のハッシュを server/_ichiran.json に書く。アプリは、これが変わっていたらサーバーを入れ替える
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

NE = Path(__file__).resolve().parents[1]
SAKI = NE / "server"
ICHIRAN = "_ichiran.json"
GITHUB = "buhin/github"                          # 開発フォルダの中の、名前の入った表の置き場

IRU = re.compile(r"""
    [\w]+\.(?:js|css)
  | (?:pc|iphone)\.html | icon\.svg | icon-180\.png | favicon\.ico
  | (?:agento|bunrui|claude_toi|cmd_yomi|dougu|fumi|fusekata|goaldesk_seki|haishin|hensei|ki_yomu|kidou|kinou_tsunagu|kishu|kitei|ko_hitokoto|ko_nagare|ko_yomu|kotoba|kura
      |mitodoke|moderu|mono_e|mycmux_yomu|naosu|naosu_ji|naosu_xl|noko|nyuuryoku|office|okuri|okuri_arau|okuri_erabu|okuri_ji|okuri_kiroku|okuri_kotoba|okuri_moto
      |seki_kagi|tanomi_ban|todokeru|tsuchi|tsunagari|ugoku_seki|yomu|yomu_hoka|zentei)\.py
  | kinou/\w+\.py | kinou/henji_prompt\.txt | kinou/bridge/\w+\.py | kinou/mycmux_kuchi/(?:mycmux_agent_cli\.py|_moto\.txt)
  | bot/bot_(?:kidou|sv)\.py | bot/ga/\w+\.(?:js|css|json) | bot/ga/pets/[\w-]+\.webp | bot/sv/\w+\.py
""", re.X)
# 開発で使う物。検査・調べもの・使い方のページを作るスクリプト・前の版の CSS
IRANAI = re.compile(r"""
    buhin/.* | bot/kensa_\w+/.* | tsukaikata/.* | (?:.*/)?_README\.md | \.gitignore | .*\.gitattributes
  | (?:basho_atsume|effort_umeru|hakaru_hashi|kazoeru|ki_miru|kiroku_miru|matome_moto|mieru|mihon_dasu|shirabe\w*|toru)\.py
  | ki_dasu\.js | (?:pc[345]|ip[34])\.css
""", re.X)

# 置き換える字。左の字が 1 度も出てこなければ、開発の側が変わっているので止まる
KAERU: list[tuple[str, str, str]] = [
    ("ki_yomu.py", r're:^KUMI = \{.*?\}.*$', "KUMI: dict[str, str] = {}                            # 木のファイル → 左の一覧の見出し"),
    ("ki_yomu.py", r're:^FAIRU_KAWARI = \{.*?\}.*$', "FAIRU_KAWARI: dict[str, str] = {}                    # 木の中だけで通じる絵の名前 → ファイル"),
    ("gamen.js", r"re:\n   直したら [A-Z]:/\S+ で、過去の質問に当てて見る \*/", " */"),
    ("kinou/task_ai.py", r"re:(?<=kasanaru にその名前を書く): 窓口 bot .*$", ""),
    ("kinou/henji.py", r're:^# .*返事 \d+ 通の方向.*\nKATAYORI = ".*"$', 'KATAYORI = ""                                       # 使う人の、返事の書き方の偏り。1 文で書くと、返信文の提案が寄る'),
]
# 場所・アドレス・API キー。1 行ずつ当てる。例に使う名前 (example など) は通す
DAME = [
    ("この PC の場所", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<)[\w.-]+|/Users/(?!<)[a-z][\w.-]+", re.I)),
    ("メールアドレス", re.compile(r"[\w.+-]+@(?!(?:[\w-]+\.)*example\.(?:com|test|jp))[\w-]+(?:\.[\w-]+)*\.(?:com|jp|net|org|dev|io)\b")),
    ("Tailscale の名前", re.compile(r"[\w-]+\.tail[0-9a-f]+\.ts\.net")),
    ("API キー", re.compile(r"xox[abprs]-\d|sk-(?:ant-|proj-)?[\w-]{20}|gh[pousr]_[A-Za-z0-9]{20}|github_pat_\w{20}|AIza[\w-]{30}|ya29\.[\w-]{20}|AKIA[A-Z0-9]{12}|^\s*-----BEGIN [A-Z ]*PRIVATE KEY-----\s*$")),
    ("電話番号", re.compile(r"(?<![\d-])0\d{1,3}-\d{2,4}-\d{4}(?![\d-])")),
]
YOMANAI = re.compile(r"\.(?:png|ico|webp)$|(?:^|/)emoji\.json$")      # 字を調べない物。emoji.json は、絵文字の名前の一覧


def kinshi(moto: Path) -> re.Pattern[str]:
    """入っていてはいけない名前"""
    r = subprocess.run([sys.executable, "-X", "utf8", str(moto / GITHUB / "kinshi.py")], capture_output=True, encoding="utf-8")
    go = [x for x in r.stdout.splitlines() if x.strip()]
    if r.returncode or not go:
        sys.exit(f"名前の一覧を作れないので、調べられない: {r.stderr.strip()[-300:]}")
    return re.compile("|".join(sorted(map(re.escape, go), key=len, reverse=True)))


def ls(moto: Path) -> list[str]:
    r = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=moto, capture_output=True, encoding="utf-8", check=True).stdout
    return sorted(x for x in r.splitlines() if (moto / x).is_file())


def kaeru(l: dict[str, bytes], hyou: list[tuple[str, str, str]]) -> list[str]:
    """置き換えの表を当てる。1 度も当たらなかった物を返す"""
    dame = []
    for f, a, b in hyou:
        n = 0
        for k in (l if f == "*" else [f]):
            if k not in l or k.endswith((".png", ".ico", ".webp")):
                continue
            w = l[k].decode("utf-8")
            w, c = re.subn(a[3:], lambda _: b, w, flags=re.M) if a.startswith("re:") else (w.replace(a, b), w.count(a))
            n, l[k] = n + c, w.encode("utf-8")
        if not n:
            dame.append(f"{f}: {a}")
    return dame


def shiraberu(l: dict[str, bytes], go: re.Pattern[str]) -> list[str]:
    """入っていてはいけない物"""
    r = []
    for f, b in l.items():
        if YOMANAI.search(f):
            continue
        for n, ln in enumerate(re.sub(r"(?<=;base64,)[A-Za-z0-9+/=]+", "", b.decode("utf-8", errors="replace")).splitlines(), 1):
            r += [f"{f}:{n} {na}: {m[0]}  …{ln[max(0, m.start() - 20):m.end() + 20]}…" for na, d in [*DAME, ("名前", go)] for m in d.finditer(ln)]
    return r


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("moto", type=Path)
    a.add_argument("--miru", action="store_true")
    x = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")    # type: ignore[union-attr]
    f = ls(x.moto)
    if shiranai := [k for k in f if not IRU.fullmatch(k) and not IRANAI.fullmatch(k)]:
        print("IRU にも IRANAI にも無いファイル。どちらかに足す:", *shiranai, sep="\n  ")
        return 1
    l = {k: (x.moto / k).read_bytes() for k in f if IRU.fullmatch(k) and not IRANAI.fullmatch(k)}
    hyou = [(str(p), str(q), str(r)) for p, q, r in json.loads((x.moto / GITHUB / "kaeru.json").read_text(encoding="utf-8"))]
    if dame := kaeru(l, hyou + KAERU):
        print("置き換える字が見つからない。開発の側が変わったので、表を直す:", *dame, sep="\n  ")
        return 1
    for k, b in l.items():
        if k.endswith(".py"):
            compile(b, k, "exec")
    if dame := shiraberu(l, kinshi(x.moto)):
        print("入っていてはいけない物が残っている:", *dame, sep="\n  ")
        return 1
    h = hashlib.sha256()
    for k in sorted(l):
        h.update(k.encode() + b"\0" + hashlib.sha256(l[k]).digest())
    print(f"{len(l)} 本・{sum(map(len, l.values())) // 1024} KB・{h.hexdigest()[:12]}")
    if x.miru:
        return 0
    mae = json.loads((SAKI / ICHIRAN).read_text(encoding="utf-8"))["f"] if (SAKI / ICHIRAN).is_file() else []
    for k, b in l.items():
        (SAKI / k).parent.mkdir(parents=True, exist_ok=True)
        (SAKI / k).write_bytes(b)
    for k in set(mae) - set(l):                  # 前に写して、いまは無いファイル
        (SAKI / k).unlink(missing_ok=True)
    (SAKI / ICHIRAN).write_text(json.dumps({"han": h.hexdigest(), "f": sorted(l)}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    print("書いた", SAKI)
    return 0


if __name__ == "__main__":
    sys.exit(main())
