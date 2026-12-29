"""ターミナルに出ている承認画面・選択画面を読み取り、「あなたの番」に出せる形にする。kinou_tsunagu.py から呼ぶ。

承認を待っていることを mycmux が知らせてくるのは Claude だけ。Codex の承認画面は mycmux では「作業中」のままで、フォルダを信用するかの確認は、どの CLI でも知らせが無い。
そこで、記録が増えていないセッションのターミナルを読み、画面のいちばん下に選択肢が並んでいれば、答えを待っているとみなす。

  yomu()        画面の行 → {k, q, c, o, i …}。選択肢が開いていなければ None
  kiroku_de()   Claude と Grok の長いコマンドは画面に入りきらないので、会話の記録から全部を取る
  Miharu        開いているセッションを順に読み、開いている物を持っておく。画面 (ブラウザ) を開いている間しか動かない。erabu() は、選んだ物のキーを送る
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import ai_shurui as AS

# 外の台本が kinou だけを検索先にしていても、送信側と同じ文を読む。
V4 = str(Path(__file__).resolve().parents[1])
if V4 not in sys.path:
    sys.path.insert(0, V4)
from okuri_kotoba import SUUJI  # noqa: E402

GROK_K = Path.home() / ".grok" / "sessions"

SEN = re.compile(r"^\s*[─━╌═]{8,}\s*$")
FUTOI = re.compile(r"^\s*[─━]{8,}\s*$")
BOU = "│┃▏▎|"                                    # 左の縦線。Grok は承認の全体、Claude はコマンドと注意書きに付く
# 選択肢の行。番号つき (Claude・Codex・agy) / 番号と丸 (Grok。番号が飛ぶことと、番号の無い行がある) / 選んでいる行に印だけ (agy) / 終わりに押すキー (Grok のフォルダの確認)
BANGOU = re.compile(r"^(\s*)([❯›>●]\s*)?(\d)[.)]\s+(?:\[(.)\]\s+)?(\S.*)$")
GROK = re.compile(r"^(\s*)(?:(\d|z)\s+)?([(\[])(.)[)\]]\s+(\S.*)$")
SHIRUSHI = re.compile(r"^(\s*)([❯›>])\s*(\S.*)$")
OWARI = re.compile(r"^\s*(Yes\b.*?|No\b.*?|Trust\b.*?|Quit\b.*?)\s{3,}([yn])\s*$")
KAKKO = re.compile(r"\s*\((?:y|p|n|a|d|s|esc|enter)\)$")      # Codex の選択肢の終わりに付く、押すキー
# 選択肢のすぐ下に出る、キーの案内
ANNAI = re.compile(r"\b(?:esc|enter|tab|space|ctrl|shift)\b.*\b(?:to|cancel|confirm|select|back|next|option|toggle|navigate|close)\b|[↑↓←→].*\b(?:navigate|scope|select|more lines?)\b|\d/\d:select|\[(?:stable|beta|alpha)\]\s*$", re.I)
TSUZUKI = re.compile(r"[↑↓]\s*\d+ more lines?")
TATANDA = re.compile(r"\bCtrl\+F to expand\b")          # Grok。長いコマンドは、頭の 2 行だけが出る
TOI = re.compile(r"[?？]\s*$")
MIDASHI = re.compile(r"^\s*(Environment|Reason):")      # Codex の承認の見出し
UGOKI = re.compile(r"\bto interrupt\b", re.I)            # 作業中に出る案内。これが下にある選択肢は、会話の中の例文
KAIWA = re.compile(r"^(?:[●•❯⏺○■♦✻✽]|› |\s{0,3}[⎿└])\s*\S")      # 会話の行。承認の画面は、これより下
# mycmux や GoalDesk が、モデルを替えるときに自分で開く一覧。人の番ではない
JIBUN = re.compile(r"^\s*(?:Select model|Select Model|Switch Model|Select Reasoning Level.*|More reasoning.*)\s*$", re.M)
# 何を聞いているか。上から順に、初めに合った物
SHU: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"trust\b.*\b(?:contents?|folder|directory|project|files?)|safety check", re.I), "s", "このフォルダを信用して始めていい？"),
    (re.compile(r"hooks? needs? review", re.I), "s", "hook を動かしていい？"),
    (re.compile(r"network access|allow this host|fetch content", re.I), "s", "外への通信を許可していい？"),
    (re.compile(r"implement this plan|ready to (?:code|execute)|written up a plan|proceed with (?:this|the) plan", re.I), "s", "この計画で進めていい？"),
    (re.compile(r"(?:make|accept) th(?:is|e following|ese) (?:file )?edits?|\b(?:edit|create|overwrite|write)\b[^?\n]*\?|requested edits?", re.I), "s", "このファイルを書き換えていい？"),
    (re.compile(r"^\s*read files?\b", re.I | re.M), "s", "このファイルを読んでいい？"),
    (re.compile(r"send input to", re.I), "s", "動いているコマンドに、この字を送っていい？"),
    (re.compile(r"run (?:the following|this) command|\b(?:bash|powershell|shell) command\b|^\s*run\b[^?\n]*\?|command requires approval", re.I | re.M), "s", "このコマンドを実行していい？"),
    (re.compile(r"allow calling this tool|grant these permissions|requested permission|\btool use\b|app tool call", re.I), "s", "このツールを使っていい？"),
    (re.compile(r"update available|update now", re.I), "e", "CLI の新しい版がある。更新する？"),
    (re.compile(r"\b(?:proceed|allow|approve|permission)\b", re.I), "s", "この操作を進めていい？"),
]
HAYAI, NAMI, OSOI = 2.4, 8.0, 20.0               # 答えを待っていそうなセッション・作業中の Claude・ほかのセッションを読み直す間隔 (秒)
SHIZUKA = 3                                      # 記録がこれだけ増えなければ、ターミナルを見る (秒)
MATSU1 = .3                                      # 押したあと、閉じたかを見直す間 (秒)
MATSU2 = 360                                     # ターミナルを読めない間、読み直す秒 (todokeru.MATSU と同じ)
# 消す操作が入っているかもしれないコマンドの承認に付く案内。残りの時間が 1 秒ごとに減り、0 になると Claude Code が自分で断る。幅の狭いターミナルでは、何行にも折れる
KIGEN = re.compile(r"⚠\s*Claude Code will automatically block this request in (?:\d{1,2}:\d\d|\d+s|\d+m(?: \d+s)?), to avoid holding up an unattended session\.?$")
MATSU = 20                                       # 問いの文の無い一覧は、人が自分で開いて選んでいる途中のことがある。これだけ開いたままなら出す (秒)


# 選択肢の英語 → 画面に出す日本語。無い物は、英語のまま出す
YAKU: list[tuple[re.Pattern[str], str]] = [(re.compile(a), b) for a, b in [
    (r"^Yes, (?:proceed|allow)$", "許可する"), (r"^(?:Yes, allow once|Yes, just this once|Allow once)$", "今回だけ許可する"),
    (r"^Yes, (?:and )?don't ask again for commands that start with [`'\"](.+)[`'\"].*$", "許可して、「\\1」で始まるコマンドは次から聞かない"),
    (r"^Yes, and always allow in this conversation for commands that start with [`'\"](.+)[`'\"].*$", "許可して、「\\1」で始まるコマンドはこの会話では聞かない"),
    (r"^Yes, and don't ask again for these files$", "許可して、このファイルは次から聞かない"),
    (r"^Yes, and don't ask again for anything.*$", "許可して、これからは何も聞かない"),
    (r"^Yes, and don't ask again for:? (.+) commands in .+$", "許可して、このフォルダでは「\\1」を次から聞かない"),
    (r"^Yes, and don't ask again for:? (.+)$", "許可して、「\\1」は次から聞かない"),
    (r"^Yes, allow all edits during this session.*$", "許可して、このセッションの編集は次から聞かない"),
    (r"^Yes, allow reading from (.+) during this session$", "許可して、このセッションでは「\\1」を読むときに聞かない"),
    (r"^Always allow: (.+)$", "「\\1」をいつも許可する"), (r"^Never allow: (.+)$", "「\\1」をいつも断る"),
    (r"^No, (?:and )?tell \S+ what to do differently.*$", "断って、代わりにすることを伝える"), (r"^No, (?:reject|deny)\b.*$", "断る"),
    (r"^Yes, I trust this folder$", "信用して始める"), (r"^No, (?:exit|quit)$", "始めずに終わる"),
    (r"^Yes, and use auto mode$", "進める (auto mode)"), (r"^Yes, manually approve edits$", "進める。編集は 1 つずつ確認する"), (r"^Tell Claude what to change.*$", "直す所を伝える"),
    (r"^Yes, implement this plan.*$", "この計画で進める"), (r"^No, stay in Plan mode.*$", "計画を続ける"),
    (r"^Update now.*$", "更新する"), (r"^Skip$", "今回は更新しない"), (r"^Skip until next version$", "次の版が出るまで聞かない"),
    (r"^Yes$", "許可する"), (r"^No$", "断る"),
]]
# 注意書きの英語 → 日本語
CHUUI: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^Dangerous rm operation not ruled out"), "ファイルを消すコマンドが入っているかもしれない"),
    (re.compile(r"^Rule .+ says to ask"), "このコマンドは、実行の前に聞く設定になっている"),
    (re.compile(r"^Claude Code can't be sure it read this command the way the shell will, so it can't rule out a dangerous removal\. Read the command, and don't go ahead if you can't tell what it does\.$"), "コマンドの書き方が込み入っていて、ファイルを消す操作が入っていないかを Claude Code が確かめられなかった"),
]


def yaku(w: str, l: list[tuple[re.Pattern[str], str]] = YAKU) -> str:
    return next((m.expand(j) for r, j in l if (m := r.search(w))), w)


def moji(gyou: list[list[Any]]) -> list[str]:
    """/api/gamen の行 [[列, 字, 色, 太字, 1 字が何列分か], …] を、空きも含めた字にする"""
    r = []
    for x in gyou:
        w, c = "", 0
        for y in x:
            w += " " * max(0, y[0] - c) + y[1]
            c = y[0] + len(y[1]) * (y[4] if len(y) > 4 else 1)
        r.append(w.rstrip())
    return r


def _bou(w: str) -> bool:
    return w.lstrip()[:1] in BOU and bool(w.strip())


def _nuki(w: str) -> str:
    """左の縦線と、右の枠を外す"""
    return re.sub(rf"\s*[{BOU}]\s*$", "", re.sub(rf"^(\s*)[{BOU}] ?", r"\1", w)) if _bou(w) else w


def _shita(l: list[str]) -> bool:
    """選択肢の下にあるのが、キーの案内だけか。入力欄や文があれば、選択肢は会話の中の物。案内の下には、モデルの名前などの行が 1 つ付くことがある"""
    n = [w for w in l if w.strip()]
    return len(n) <= 5 and not any(UGOKI.search(w) for w in n) and all(ANNAI.search(w) or TSUZUKI.search(w) for w in n[:max(1, len(n) - 1)]) and not any(re.match(r"^\s*[❯›>│]\s*$", w) for w in n)


def _narabi(l: list[str]) -> tuple[int, int, list[dict[str, Any]]] | None:
    """画面のいちばん下の選択肢 (始まりの行, 終わりの次の行, [{w 字, k 押すキー, e 選んでいる, x いくつでも選べる印}])"""
    o: list[dict[str, Any]] = []
    a = z = 0
    for i, w0 in enumerate(l):
        w = _nuki(w0)
        if m := BANGOU.match(w):                 # 1 から始まり、1 つずつ増える、いちばん下の並び
            if m[3] == "1":
                o, a = [], i
            elif not o or not o[-1]["k"] or int(m[3]) != int(o[-1]["k"]) + 1:
                continue
            o.append({"w": KAKKO.sub("", m[5].strip()), "k": m[3], "e": bool(m[2]), "h": m.start(5), **({"x": m[4] != " "} if m[4] else {})})
        elif m := GROK.match(w):
            if not o or z != i:
                o, a = [], i
            o.append({"w": m[5].strip(), "k": m[2] or "", "e": m[3] == "(" and m[4] not in " ○", "h": m.start(5), **({"x": m[4] not in " ○"} if m[3] == "[" else {})})
        elif o and z == i and w.strip() and len(w) - len(w.lstrip()) >= o[-1]["h"] - 1 and not ANNAI.search(w):      # 折り返した続き
            o[-1]["w"] = KAKKO.sub("", o[-1]["w"] + " " + w.strip())
        else:
            continue
        z = i + 1
    if len(o) > 1 and _shita(l[z:]) and (any(x["e"] or "x" in x for x in o) or any(ANNAI.search(w) for w in l[z:])):      # 選んでいる印もキーの案内も無い並びは、会話の中の箇条書き
        return a, z, o
    b = [(i, m) for i, w in enumerate(l) if (m := OWARI.match(w))]
    if len(b) > 1 and _shita(l[b[-1][0] + 1:]):      # Yes, proceed   y / No, quit   n
        return b[0][0], b[-1][0] + 1, [{"w": m[1].strip(), "k": m[2], "e": False} for _, m in b]
    n = next((i for i in range(len(l) - 1, max(-1, len(l) - 5), -1) if ANNAI.search(l[i])), None)      # > Yes, I trust this folder / No, exit。下に、キーの案内がある
    if n is None or not _shita(l[n:]):
        return None
    while n and not l[n - 1].strip():
        n -= 1
    i = next((i for i in range(n - 1, max(-1, n - 9), -1) if SHIRUSHI.match(l[i])), None)
    if i is None:
        return None
    h = SHIRUSHI.match(l[i]).start(3)            # type: ignore[union-attr]
    onaji = lambda w: bool(w.strip()) and abs(len(w) - len(w.lstrip()) - h) <= 1 and not SEN.match(w) and not TOI.search(w)      # noqa: E731
    a, z = i, i + 1
    while a and onaji(l[a - 1]):
        a -= 1
    while z < n and onaji(l[z]):
        z += 1
    return (a, z, [{"w": (SHIRUSHI.match(l[j])[3] if j == i else l[j]).strip(), "k": "", "e": j == i} for j in range(a, z)]) if z - a > 1 and z == n else None      # type: ignore[index]


def _ue(ue: list[str], bou: bool) -> int:
    """承認の画面の上の端。縦線の枠なら枠の頭、ほかは、会話の行か、枠の頭の横線のすぐ下。コマンドと注意書きを分ける横線では止まらない"""
    for i in range(len(ue) - 1, -1, -1):
        if bou and not _bou(ue[i]):
            return i + 1
        if bou:
            continue
        mae = next((w for w in reversed(ue[:i]) if w.strip()), "")
        ato = next((w for w in ue[i + 1:] if w.strip()), "")
        if KAIWA.match(ue[i]) or FUTOI.match(ue[i]) and not _bou(mae) and not _bou(ato):
            return i + 1
    return 0


def _kumi(l: list[str]) -> str:
    """見せる中身。まわりの空きを外し、字下げをそろえる"""
    l = ["" if SEN.match(w) else w.rstrip() for w in l]
    while l and not l[0].strip():
        l.pop(0)
    while l and not l[-1].strip():
        l.pop()
    s = min((len(w) - len(w.lstrip()) for w in l if w.strip()), default=0)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(w[s:] for w in l))


def _tsunagu(l: list[str]) -> str:
    """画面の幅で折れた文を 1 行に戻す。日本語の間には空きを入れない"""
    r = ""
    for w in (w.strip() for w in l if w.strip()):
        r += ("" if not r or ord(r[-1]) > 0x2e7f or ord(w[0]) > 0x2e7f else " ") + w
    return r


def _wakeru(l: list[str], q: str) -> tuple[str, str, str]:
    """中身を (コマンドや差分, 何のためか, 注意書き) に分ける"""
    nn = [_nuki(w) for w in l]
    if any(re.match(r"^\s*(?:Environment|Reason):", w) for w in nn):      # Codex
        i = next((i for i, w in enumerate(nn) if re.match(r"^\s*\$ ", w)), len(nn))
        midashi: dict[str, str] = {}
        nokori = set(range(i))
        for j, w in enumerate(nn[:i]):
            if m := MIDASHI.match(w):            # 見出しの続きは、次の見出しまで。「$」の行が無い編集では、空の行まで (そのあとは、ファイルの名前と差分)
                z = next((z for z in range(j + 1, i) if MIDASHI.match(nn[z]) or i == len(nn) and not nn[z].strip()), i)
                midashi[m[1]] = _tsunagu([w[m.end():], *nn[j + 1:z]])
                nokori -= set(range(j, z))
        basho = f"（場所: {midashi['Environment']}）" if midashi.get("Environment") else ""
        return _kumi([*(nn[j] for j in sorted(nokori)), *(re.sub(r"^(\s*)\$ ", r"\1  ", w) if j == 0 else w for j, w in enumerate(nn[i:]))]), midashi.get("Reason", "") + basho, ""
    if l and all(_bou(w) or not w.strip() for w in l) and any(_bou(_nuki(w)) for w in l):      # Grok。二重の縦線の行がコマンド。幅で折れた続きは「:」で始まり、折れた所の空きは「·」になる
        c, hoka = [], []
        for w in nn:
            if _bou(w):
                c.append(_nuki(w))
            elif c and (m := re.match(r"^\s*: ?(.*)$", w)):
                c[-1] = re.sub(r"·$", " ", c[-1]) + m[1]
            elif not ANNAI.search(w) and not TATANDA.search(w):
                hoka.append(w)
        return _kumi([re.sub(r"·$", "", w) for w in c]), _tsunagu([re.sub(r"^\s*[❯›>]\s*", "", w) for w in hoka]), ""
    s = [i for i, w in enumerate(l) if SEN.match(w)]
    if s:                                        # Claude。題・何のためか ／ 中身 ／ 注意書き。題が画面の外に出ていれば、線は中身のうしろの 1 本だけ
        mae, naka, ato = ([], nn[:s[0]], nn[s[0] + 1:]) if len(s) == 1 else (nn[:s[0]], nn[s[0] + 1:s[-1]], nn[s[-1] + 1:])
        return _kumi(naka), _tsunagu([w for w in mae if w.strip()][1:]), _tsunagu([w for w in ato if not w.strip().startswith("/permissions")])
    return _kumi(nn), "", ""


def _kigen(l: list[str]) -> tuple[list[str], bool]:
    """自動で断るまでの残り時間の案内を外す。(残りの行, 案内があったか)。残したまま印を作ると、印が 1 秒ごとに変わり、押したボタンが必ず断られる。
    Claude のコマンドの枠 (左に縦線の行と、その下の横線) が見えていて、それより下にある物だけを外す。コマンドが 1 行も見えていなければ、違うコマンドを見分けられないので残す"""
    w = next((i for i in range(1, len(l)) if SEN.match(l[i]) and _bou(l[i - 1])), len(l))
    for a in range(len(l) - 1, w, -1):
        if l[a].lstrip().startswith("⚠") and not any(_bou(x) for x in l[a:]):
            z = next((z for z in range(a, len(l)) if not l[z].strip() or _bou(l[z])), len(l))
            if KIGEN.match(_tsunagu(l[a:z])):
                return l[:a] + l[z:], True
    return l, False


def yomu(gyou: list[list[Any]] | list[str]) -> dict[str, Any] | None:
    """開いている承認か選択。
    k = s 承認 / e 選択、q = 日本語の問い、m = 画面の問いの文、c = コマンドや差分、s = 何のためか、r = 注意書き、
    o = 選択肢 [字, 押すキー (無ければ空。矢印で選ぶ), 選んでいる, 日本語]、x = いくつでも選べる、kire = 画面に入りきっていない、i = 中身の印"""
    l = moji(gyou) if gyou and not isinstance(gyou[0], str) else [str(x).rstrip() for x in gyou]
    while l and not l[-1].strip():
        l.pop()
    l, kigen = _kigen(l[-90:])
    y = _narabi(l)
    if not y:
        return None
    a, z, o = y
    bou = _bou(l[a])
    ue = l[:a]
    s = _ue(ue, bou)
    n = [_nuki(w).strip() for w in ue]
    # 問いの文。知っている英語の問い → 選択肢のすぐ上の段落の、? で終わる行 → その段落の頭
    dan = a
    while dan > s and n[dan - 1:dan] == [""]:
        dan -= 1
    e = dan
    while dan > s and n[dan - 1]:
        dan -= 1
    t = next((i for i in range(s, a) if TOI.search(n[i]) and re.match(r"(?:Would|Do|Allow|Run|Accept|Implement|Approve|Is|Trust|Proceed|Continue)\b", n[i])), None)
    t = next((i for i in range(e - 1, dan - 1, -1) if TOI.search(n[i])), None) if t is None else t
    m = "" if t is None else n[t]
    aida = [w for w in ue[t + 1:] if w.strip()] if t is not None else []
    naka = ue[t + 1:] if aida else ue[s:t] if t is not None else ue[s:]
    if not aida and t is not None and re.match(r"Do you trust", m):
        naka = ue[s:t]
    zenbu = "\n".join(n[s:])
    if JIBUN.search(zenbu):
        return None
    yesno = any(re.match(r"(?:Yes|No)\b", x["w"]) for x in o)
    k, q = next(((k, q) for p, k, q in SHU if p.search(zenbu)), ("e", "")) if m or yesno else ("e", "")
    if yesno and not q and not m:
        k, q = "s", "このコマンドを実行していい？" if bou else "この操作を進めていい？"
    if not q:                                    # 知らない問い。画面の文をそのまま出す
        q = m or next((w for w in n[dan:e] if w), "") or "選ぶのを待っている"
        naka = naka if m else ue[s:dan]
    c, tame, r = _wakeru(naka, q)
    p = [[x["w"], x["k"], int(x["e"]), re.sub(r"\s{2,}(?=[\u3000-\u9fff])", "", yaku(x["w"]) if k == "s" or yesno or "更新" in q else x["w"])] for x in o]
    kire = any(TSUZUKI.search(w) for w in l[z:])
    shita = any(TATANDA.search(w) for w in naka)      # コマンドの下が畳まれている
    # 印は、見せる形に分ける前の字の全部から作る。分け方の都合で落ちた行があっても、違う物を同じとみなさない
    i = hashlib.sha256(json.dumps([_kumi([_nuki(w) for w in naka]), m, c, tame, r, [x[:2] for x in p]], ensure_ascii=False).encode()).hexdigest()[:12]
    # zen = 画面の字の全部、ue = 上が画面の外に出ている。記録と照らすときに使い、画面には渡さない
    return {"k": k, "q": q, "m": m, "c": c[:6000], "s": tame, "r": "。".join(w for w in (yaku(r, CHUUI), "2 分ほど答えないと、自動で断られる" if kigen else "") if w), "o": p, "i": i, "zen": _tsume(zenbu), **({"x": 1} if any("x" in x for x in o) else {}), **({"kire": 1} if kire else {}), **({"shita": 1} if shita else {}), **({"ue": 1} if kire or sum(bool(SEN.match(w)) for w in naka) == 1 else {})}


# ---------- Claude の会話の記録 ----------
def _tsume(s: str) -> str:
    return re.sub(rf"[\s{BOU}]+", "", s)


def _tochuu(p: Path, haba: int) -> list[tuple[str, dict[str, Any]]]:
    """記録の終わりの方で、まだ結果の返っていないツールの呼び出し [(名前, 引数)]。新しい順"""
    with open(p, "rb") as f:
        f.seek(max(0, p.stat().st_size - haba))
        l = f.read().split(b"\n")
    d: dict[str, tuple[str, dict[str, Any]]] = {}
    for ln in l:
        if b'"tool_use' not in ln and b'"tool_result"' not in ln:
            continue
        try:
            c = (json.loads(ln).get("message") or {}).get("content")
        except ValueError:                       # 途中から読んだ、頭の行
            continue
        for y in c if isinstance(c, list) else []:
            if isinstance(y, dict) and y.get("type") == "tool_use":
                d[str(y.get("id"))] = (str(y.get("name") or ""), y.get("input") or {})
            elif isinstance(y, dict) and y.get("type") == "tool_result":
                d.pop(str(y.get("tool_use_id")), None)
    return list(reversed(d.values()))


def _tochuu_grok(p: Path) -> list[tuple[str, dict[str, Any]]]:
    """Grok の記録の終わりの方で、まだ終わっていないコマンド [(名前, 引数)]。新しい順"""
    with open(p, "rb") as f:
        f.seek(max(0, p.stat().st_size - 1_500_000))
        l = f.read().split(b"\n")
    d: dict[str, tuple[str, dict[str, Any]]] = {}
    for ln in l:
        if b'"sessionUpdate":"tool_call' not in ln:
            continue
        try:
            u = json.loads(ln)["params"]["update"]
        except (ValueError, KeyError, TypeError):      # 途中から読んだ、頭の行
            continue
        if u.get("sessionUpdate") == "tool_call" and "command" in (u.get("rawInput") or {}):
            d[str(u.get("toolCallId"))] = (str(u.get("title") or ""), u["rawInput"])
        elif u.get("status") in ("completed", "failed"):
            d.pop(str(u.get("toolCallId")), None)
    return list(reversed(d.values()))


def _hikisuu(na: str, a: dict[str, Any]) -> tuple[str, str]:
    """ツールの引数を (中身, 何のためか) に"""
    if "command" in a:
        return str(a["command"]), str(a.get("description") or "")
    if na == "Read":
        return str(a.get("file_path")), ""
    if na == "Write":
        return f"{a.get('file_path')}\n\n{a.get('content') or ''}", ""
    if "old_string" in a:
        sa = lambda k, w: "\n".join(k + x for x in str(w or "").split("\n"))      # noqa: E731
        return f"{a.get('file_path')}\n\n{sa('- ', a['old_string'])}\n{sa('+ ', a.get('new_string'))}", ""
    return "\n".join(f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}" for k, v in a.items()), str(a.get("description") or "")


def _kore(x: dict[str, Any], na: str, a: dict[str, Any], t: tuple[str, str]) -> bool:
    """いま画面 x に出ている確認が、このツールの呼び出しの物か。t = 中身 (鍵を伏せた物, そのまま)"""
    mi, zen = _tsume(x["c"]), x.get("zen") or _tsume(x["c"])
    if "command" in a:                           # 見えている字の全部で比べる。短い行も捨てない
        if x.get("shita"):                       # 頭だけが出ている
            return len(mi) > 4 and any(y.startswith(mi) for y in t)
        if not x.get("ue") and not x.get("kire"):
            return bool(mi) and mi in t
        # 上が画面の外に出ているときだけ、終わりが同じならよい。短い字だけでは決めない (「ls」は「echo tools」の終わりにもある)。行の頭から見えているか、40 字より長く合うこと
        gyou = [_tsume(w) for w in str(a["command"]).split("\n")]
        return len(mi) > 2 and any(y == mi or y.endswith(mi) and (len(mi) > 40 or any(mi == "".join(gyou[n:]) for n in range(len(gyou)))) or x.get("kire") and len(mi) > 40 and mi in y for y in t)
    if a.get("file_path"):                       # 編集は、画面では差分の形に変わる。ファイルの名前が出ていて、半分より多くの行が合えばよい
        if _tsume(str(a["file_path"]).replace("\\", "/").rsplit("/", 1)[-1]) not in zen:
            return False
    elif re.sub(r"[\s_]", "", na.rsplit("__", 1)[-1]).lower() not in zen.replace("_", "").lower():      # ほかの道具は、名前が出ている物だけ
        return False
    l = [w for w in (_tsume(re.sub(r"^\s*[A-Z]\w+\((.*)\)\s*$", r"\1", w)) for w in x["c"].split("\n")) if len(w) > 2]      # 「Read(名前)」は名前だけを比べる
    return bool(l) and sum(w in t[0] + t[1] for w in l) >= max(1, len(l) * .5)


def kiroku_de(i: str, x: dict[str, Any], fuseru: Any) -> None:
    """会話 i の記録から、x で聞いているツールの引数を全部取って、x の c と s を置き換える。画面の字と合わない物は使わない。fuseru = 鍵などを伏せる処理"""
    if not re.fullmatch(r"[0-9a-f]{8}", i):
        return
    if p := AS.kiroku(i):
        ko = sorted((p.parent / p.stem / "subagents").glob("*.jsonl"), key=lambda f: -f.stat().st_mtime)[:6]      # サブエージェントの確認も、親の画面に出る
        l = [y for f, haba in [(p, 1_500_000), *((f, 400_000) for f in ko)] for y in _tochuu(f, haba)]
    elif p := next(iter(GROK_K.glob(f"*/*{i}*/updates.jsonl")), None):
        l = _tochuu_grok(p)
    else:
        return
    au: dict[str, tuple[str, dict[str, Any], str, str]] = {}
    for na, a in l:
        if na in ("Agent", "Task"):
            continue
        c, s = _hikisuu(na, a)
        if _kore(x, na, a, (_tsume(fuseru(c)), _tsume(c))):
            au.setdefault(c, (na, a, c, s))
    if len(au) == 1:                             # 2 つ以上に合うときは、どれの確認か決められない。画面の字のまま出す
        na, a, c, s = next(iter(au.values()))
        z = fuseru(c)
        x["c"], x["s"], x["zc"] = z[:20000] + ("\n(長いので、ここまで。続きは「ターミナル」で見る)" if len(z) > 20000 else ""), fuseru(s) or x["s"], c      # zc = 切る前の全文
        x["q"] = "このコマンドを実行していい？" if "command" in a else "このファイルを書き換えていい？" if na == "Write" or "old_string" in a else x["q"]      # 長いと、題が画面の外に出ている
        x.pop("kire", None)
        x.pop("shita", None)


class Miharu:
    """答えを待っていそうなセッションのターミナルを順に読む"""

    def __init__(self, moto: str, miteru: Any, fuseru: Any, osu: Any, hoka: Any = None) -> None:
        """moto = 本物のサーバー、miteru() = いま画面を開いているか、fuseru(字) = 鍵などを伏せる処理、osu(会話, キー, 印, 印, 相手) = キーを送る処理 (相手 = 画面を読んだときの g["tsu"]。mycmux の物は空)、hoka = 本物のサーバーに無いセッション (一覧を返す関数, 画面を返す関数)"""
        self.moto, self.miteru, self.fuseru, self.osu, self.hoka = moto, miteru, fuseru, osu, hoka or (lambda: [], lambda i: None)
        self.moto_seki: dict[str, dict[str, Any]] = {}      # 本物のサーバーの分
        self.jou = threading.Lock()
        self.toki = 0.0                              # 最後に一回りした時刻
        self.mita = 0.0                              # 最後に、画面が開いていた時刻
        self.ban: Any = None                         # 本物のサーバーの起動の番号
        self.v = 0
        self.seki: dict[str, dict[str, Any]] = {}    # 開いているセッション
        self.d: dict[str, dict[str, Any]] = {}       # 会話 → 開いている物 (yomu の答え + t 初めて見た時刻・b 確認の番号)
        self.ran: set[str] = set()                   # 選択肢が無く、入力欄が出ている会話。本物のサーバーが「確認」のままでも、もう待っていない
        self.yonda: dict[str, float] = {}            # 会話 → 最後に読んだ時刻
        self.yaji: set[str] = set()                  # 数字と y・n のキーを断られた AI。mycmux 0.91.5 は、番号の付かない確認 (Codex の承認) に、字を送らせない
        self.kari: dict[str, tuple[str, float]] = {}      # 会話 → まだ出していない一覧の (印, 初めて見た時刻)
        threading.Thread(target=self.mawaru, daemon=True).start()

    def toru(self, p: str) -> Any:
        with urllib.request.urlopen(f"{self.moto}/api/{p}", timeout=20) as r:
            return json.load(r)

    def ireru(self, i: str, g: dict[str, Any] | None) -> dict[str, Any] | None:
        """読んだ画面 g を反映する"""
        x, now = yomu(g.get("l") or []) if g else None, time.time()
        if x and g and g.get("tsu"):                 # mycmux の外の物。同じ字でも、別のターミナルの物とは区別する
            x["i"] = hashlib.sha256(f"{x['i']} {g['tsu']}".encode()).hexdigest()[:12]
        with self.jou:
            self.yonda[i] = now
            (self.ran.add if g and not x and g["mi"] == g["mo"] else self.ran.discard)(i)
            if not x:
                self.d.pop(i, None)
                self.kari.pop(i, None)
                return None
            b = str(g["mo"]).partition(".")[2]       # type: ignore[index]
            mae = self.d.get(i)
            if mae and mae["i"] == x["i"] and not (b and mae["b"] and b != mae["b"]):      # 選んでいる行だけが動いた。確認の番号は、あとから付くことも、途中で消えることもある
                mae.update(o=x["o"], b=b or mae["b"])
                if not mae.get("mada"):
                    return x
                now, b = mae["t"], mae["b"]          # 記録は、画面より遅れて書かれる
            if not mae and x["k"] == "e" and not x["m"]:
                h = self.kari.get(i)
                if not h or h[0] != x["i"]:
                    self.kari[i] = h = (x["i"], now)
                if now - h[1] < MATSU:
                    return x
            self.kari.pop(i, None)
        y = self.zenbu(i, x, now, b)
        with self.jou:
            self.d[i] = y
        return x

    def zenbu(self, i: str, x: dict[str, Any], now: float, b: str) -> dict[str, Any]:
        """画面に出す形。中身は、会話の記録から全部取る"""
        y = {**x, "t": round(now), "b": b, **{k: self.fuseru(x[k]) for k in ("c", "s", "r")}}
        try:
            kiroku_de(i, y, self.fuseru)
        except OSError:
            pass
        y["mada"] = int("zc" not in y and any(y.get(k) for k in ("kire", "ue", "shita")))      # 画面に入りきっていないのに、まだ記録から取れていない
        if y.pop("shita", None) and y["c"]:
            y["c"] += "\n(長いので、ターミナルに出ている所まで)"
        zc = str(y.pop("zc", y["c"]))                # 伏せる前・切る前の全文。印を作るだけで、画面には渡さない
        return {**y, "ci": hashlib.sha256(zc.encode("utf-8", "replace")).hexdigest()[:8]}      # ci = 記録から補った全文の印。見えている字と番号が同じでも、中身が違うことがある

    def kawatta(self, i: str, x: dict[str, Any], b: str) -> bool:
        """画面の字は同じでも、記録から取った中身が、本人に見せた物と違うか。違えば、新しい方を出し直す"""
        y = self.zenbu(i, x, time.time(), b)
        with self.jou:
            mae = self.d.get(i)
            if not mae or mae["i"] != x["i"] or mae["ci"] == y["ci"]:
                return False
            self.d[i] = {**y, "b": b or mae["b"]}
        return True

    def yomu1(self, i: str, made: float = 0) -> tuple[dict[str, Any] | None, dict[str, Any]] | None:
        """会話 i のターミナルを読む。(開いている物, 画面)。一時的に読めないだけなら、時刻 made まで読み直す"""
        aida = MATSU1
        while True:
            try:
                g = self.hoka[1](i) or self.toru("gamen?s=" + i)
                break
            except (OSError, ValueError, RuntimeError) as e:      # RuntimeError = mycmux の外のターミナルを読めなかった。404 = もう開いていない
                if getattr(e, "code", 0) == 404 or time.time() > made:
                    return None
            time.sleep(aida)
            aida = min(2, aida * 1.5)
        return self.ireru(i, g), g

    def erabu(self, i: str, mi: str, b: str, n: int, ci: str = "") -> dict[str, Any]:
        """n 番目の選択肢を選ぶ。mi・b・ci = 本人が見ていた物の、中身の印と確認の番号と全文の印。いま開いている物と違えば、押さない"""
        oshita, dame, matta, moto = "", 0, 0, None
        b0, c0, ugoita = "", "", False               # 初めに押したときの、確認の番号と全文の印 / 番号を押したすぐあとに、同じ確認の中で選ぶ所が動いたか
        made, ai = time.time() + MATSU2, str(self.seki.get(i, {}).get("ai"))
        for _ in range(60):
            y = self.yomu1(i, made)
            if not y:
                return {"ok": False, "w": "ターミナルを読めなかった", **({"wakaranai": 1} if oshita else {})}
            x, g = y
            b1 = str(g["mo"]).partition(".")[2]
            kimeta = oshita in ("enter", "y", "n") or oshita.isdigit()
            if not x or x["i"] != mi or b and b1 and b != b1:
                if kimeta:
                    break                            # 決めたので、閉じたか、次の物が開いた
                return {"ok": False, "w": "選択肢が、もう閉じているか、別の物に替わっている。押していない"}
            if not 0 <= n < len(x["o"]):
                return {"ok": False, "w": "その選択肢は無い"}
            e = next((j for j, o in enumerate(x["o"]) if o[2]), None)
            if not oshita:
                if b and not b1 and matta < 4:       # 見ていたときの番号が、いまは無い。一瞬だけ消えることがあるので、少し待つ
                    matta += 1
                    time.sleep(MATSU1)
                    continue
                if b and not b1:                     # 消えたまま。同じ物かを番号では決められないので、出し直して、もう一度見てもらう
                    with self.jou:
                        if i in self.d:
                            self.d[i]["b"] = ""
                    return {"ok": False, "w": "確認の番号を読めなくなったので、出し直した。もう一度見てから押す。まだ押していない"}
                if self.kawatta(i, x, b1) or ci and self.d.get(i, {}).get("ci") != ci:
                    return {"ok": False, "w": "中身の続きを読めたので、出し直した。もう一度見てから押す。まだ押していない"}
                moto, b0, c0, matta = e, b1, str(self.d.get(i, {}).get("ci") or ""), 0
            # 番号を押すと、選ぶ所だけが動く CLI。同じ確認の中で動いたのを見てから Enter。確認の番号があれば、同じ番号の物だけ。無ければ、押したすぐあとの画面で動いていた物だけ (あとから読んだ画面は、次の確認かもしれない)
            utsutta = oshita.isdigit() and moto is not None and e == n and moto != n and b1 == b0 and (bool(b0) or ugoita)
            if utsutta and (self.kawatta(i, x, b1) or str(self.d.get(i, {}).get("ci") or "") != c0):
                break                                # 中身が、初めに押した物と違う。番号で決まって、次の確認が開いた
            if kimeta and not utsutta:               # 決めるキーは 1 回だけ。閉じるのを待つ間に続けて押すと、次の物の答えになる
                if matta >= 12:
                    return {"ok": False, "wakaranai": 1, "w": "押したが、確認がまだ開いている"}
                matta += 1
                time.sleep(MATSU1)
                continue
            if x["o"][n][1] and not oshita and ai not in self.yaji:
                k = x["o"][n][1]
            elif e is None:
                return {"ok": False, "w": "選んでいる行が分からない。ターミナルを見て、キーで選ぶ"}
            else:                                    # 番号の無い選択肢か、番号を押しても選ぶだけの物
                k = "enter" if e == n else "down" if e < n else "up"
            r = self.osu(i, k, g["mi"], g["mo"], str(g.get("tsu") or ""))
            if not r.get("ok"):
                if str(r.get("w")).startswith(SUUJI) and ai not in self.yaji:      # 何も書かれていない。矢印で選んで Enter に替える
                    self.yaji.add(ai)
                    continue
                dame += 1
                if r.get("wakaranai") or dame > 3:
                    return r
                time.sleep(.4)                       # 画面が動いた直後。読み直して、同じ物のままなら、もう一度
                continue
            oshita, matta = k, 0
            if r.get("mane"):
                break
            if r.get("g") and (k == "enter" or len(k) == 1):
                x = self.ireru(i, r["g"])
                if not x or x["i"] != mi:
                    break
                ugoita = next((j for j, o in enumerate(x["o"]) if o[2]), None) == n
        else:
            return {"ok": False, "w": "選べなかった。ターミナルを見て、キーで選ぶ"}
        return {"ok": True, "w": "答えた"}

    def ima(self) -> dict[str, dict[str, Any]]:
        """画面を閉じている間は見ていないので、開き直した直後の古い物は渡さない"""
        with self.jou:
            return {i: {k: v for k, v in x.items() if k not in ("m", "zen", "ue", "mada")} for i, x in self.d.items()} if time.time() - self.toki < 30 else {}

    def nashi(self) -> list[str]:
        """本物のサーバーは「確認」のままだが、もう何も開いていない会話。答えたあと、向こうの状態が変わるまで 20 秒ほどかかることがある"""
        with self.jou:
            return [i for i, z in self.seki.items() if z["st"] == "kaku" and i in self.ran] if time.time() - self.toki < 30 else []

    def ichido(self) -> None:
        o = self.toru(f"ima?v={self.v}")
        if o["boot"] != self.ban and self.v:         # 本物のサーバーが起動し直した
            self.v, self.ban = 0, o["boot"]
            o = self.toru("ima?v=0")
        self.ban, self.v = o["boot"], o["v"]
        if o.get("jun") is not None:
            self.moto_seki.update({z["id"]: z for z in o["seki"]})
            self.moto_seki = {i: z for i, z in self.moto_seki.items() if i in o["jun"]}
        self.seki = {**{z["id"]: z for z in self.hoka[0]()}, **self.moto_seki}
        now, l = o["now"], []
        for i, z in self.seki.items():
            ugo = z["st"] == "ugo" and now - z["s"] > SHIZUKA
            if z["st"] == "toi":                     # 質問の道具で聞いている物は、本物のサーバーが読んでいる
                self.ireru(i, None)
                continue
            ma = HAYAI if i in self.d or i in self.kari or z["st"] == "kaku" or ugo and not AS.claude_gata(z["ai"]) else NAMI if ugo else OSOI
            if time.time() - self.yonda.get(i, 0) >= ma - .3:
                l.append((ma, i))
        for _, i in sorted(l):
            self.yomu1(i)
        with self.jou:
            for d in (self.d, self.kari, self.yonda):
                for i in [i for i in d if i not in self.seki]:
                    d.pop(i)                         # type: ignore[attr-defined]
        self.toki = time.time()

    def yomu_ka(self) -> bool:
        """画面が開いているか、閉じてから 75 秒以内か。
        ブラウザは、裏のタブからの問い合わせを 1 分に 1 回まで間引く。すぐに読むのをやめると、ほかのタブを見ている間、毎回「待ちなし」になる"""
        if self.miteru():
            self.mita = time.time()
        return time.time() - self.mita < 75

    def mawaru(self) -> None:
        while True:
            t = time.time()
            if self.yomu_ka():
                try:
                    self.ichido()
                except Exception as e:                # noqa: BLE001  ここで止まると、承認がずっと出なくなる
                    print("承認を読めなかった", type(e).__name__, str(e)[:200], flush=True)
            time.sleep(max(.5, HAYAI - (time.time() - t)))
