"""席の記録の字を、画面に出す字に直す。伏せる物 (鍵・リンク・アドレス・電話・金額・番号・場所) の決まりは fusekata.py にある。"""
from __future__ import annotations

import hashlib
import json
import html
import re
from pathlib import Path
from typing import Any

import cmd_yomi as CY
import fusekata as T
import kishu as KS

HERE = Path(__file__).resolve().parent


E_KAKU = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
MIRU = {".pdf", ".html", ".htm", ".xlsx", ".docx", ".pptx", ".xlsm", ".docm", ".pptm", ".xls", ".doc", ".ppt", ".mp4", ".m4a", ".mp3", ".wav"} | set(E_KAKU)
KAGI = re.compile(r"-----BEGIN[^-]*PRIVATE KEY-----[\s\S]*?-----END[^-]*-----|eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]+|(?i:bearer)\s+[A-Za-z0-9._~+/-]{16,}|(?:xox[a-z]-|sk-|ghp_|gho_|github_pat_|AIza|ya29\.|AKIA)[A-Za-z0-9._-]{10,}")
# 自分の端末でだけ見る画面なので、金額・メール・リンクはそのまま出す。伏せるのは、鍵・合い言葉・長い記号・Slack の番号だけ
HIMITSU = [(KAGI, "［鍵］"), (re.compile(r"(パスワード|PW|ＰＷ|pass(?:word|code)?|token|トークン|暗証番号)\s*(?:は|[:：=＝])\s*(?!⟦)[^\s、。）)|⟦]+", re.I), r"\1［伏せ字］"),
           (re.compile(r"(?<![\w/.⟦|-])(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[a-z])(?=[A-Za-z0-9_\-]*[A-Z])[A-Za-z0-9_\-]{28,}(?![\w/.\-])"), "［長い記号］"),
           (re.compile(r"(?:<@U[A-Z0-9]+>[ \u3000]*)+\n?"), ""), (re.compile(r"<(https?://[^|>\s]+)\|([^>]+)>"), r"[\2](\1)"), (re.compile(r"(?<![\w=/])C0[A-Z0-9]{8,}\b|(?<![\w/])1[67]\d{8}\.\d{6}\b"), "［番号］")]


def himitsu(s: str) -> str:
    for rx, to in HIMITSU:
        s = rx.sub(to, s)
    return s


def fuseru(s: str) -> str:
    """短い字を、画面に出す字にする (していること・言葉・題)。ファイルの場所は名前だけ、リンクは相手の名前だけにする"""
    s = PATH_BUN.sub(lambda m: na((m[1] or m[2]).strip()), himitsu(s))
    s = re.sub(r"https?://([^/\s|）)」』、。<>\"]+)[^\s|）)」』、。<>\"]*", r"\1", s)
    s = T.PATH_.sub(r"\1", T.FOLDER.sub(r"\1", s))
    return T.NOKORI.sub(lambda m: next((x for x in reversed(re.split(r"[\\/]", m[0])) if x), "フォルダ"), s)


def kakikake(w: str) -> str:
    """席の入力欄の書きかけを、画面に出す短い字にする。長い貼り付けは、席の欄では英語の印に畳まれている"""
    w = re.sub(r"\[Pasted (?:text #\d+(?: \+\d+ lines?)?|Content \d+ chars)\](?: #\d+)?", "(貼り付けた長い文)", " ".join(w.split()))
    w = fuseru(w)
    return (w[:60] + "…" if len(w) > 60 else w) or "絵文字か空白"


# ---------- 返事に書いてあるファイル ----------
MIERU = MIRU | {".md", ".txt", ".csv", ".json", ".py", ".js", ".ts", ".tsx", ".css", ".rs", ".swift", ".yaml", ".yml", ".tsv"}
DAME_BASHO = re.compile(r"(?:^|[\\/])(?:cli_account_snapshots|cli_account_backups|cli_accounts\.json|cli_login_staging|\.claude\.json[^\\/]*|gemini_account_snapshots|gemini_accounts\.json|\.env[^\\/]*|[^\\/]*credential[^\\/]*|tokens?|\.ssh|id_(?:rsa|ed25519)[^\\/]*|[^\\/]*\.(?:pem|key|p12|pfx|enc|token)|auth\.json|\.credentials[^\\/]*|cookies\.json|[^\\/]*token[^\\/]*\.json|[^\\/]*secret[^\\/]*|hosts\.yml|access_tokens\.db|storage_state\.json|mcp-auth\.json|\.config|\.tauri|\.docker|\.railway|\.clasprc[^\\/]*|\.codex|\.gemini|\.grok|\.notebooklm|gcloud|GitHub CLI|service_token[^\\/]*)(?:$|[\\/])", re.I)
FAIRU: dict[str, str] = {}                      # 番号 (10 字) → 場所。画面には番号だけを渡す


def fid(p: str) -> str:
    """見せてよいファイルに番号を付ける。見せない物は空"""
    p = p.replace("\\", "/")
    if p.startswith("~/"):
        p = str(Path.home()).replace("\\", "/") + p[1:]
    p = re.sub(r"^/([cdgx])/", lambda m: m[1].upper() + ":/", p)
    p = re.sub(r"(\.[A-Za-z0-9]{2,5})(?::\d+(?:-\d+)?)+$", r"\1", p)
    if not re.match(KS.NE, p) or Path(p).suffix.lower() not in MIERU or DAME_BASHO.search(p) or "/../" in p:
        return ""
    k = hashlib.sha1(p.lower().encode()).hexdigest()[:10]
    FAIRU.setdefault(k, p)
    return k


PATH_BUN = re.compile(rf"`((?:{KS.NE}|~/)[^`\n]+?)`|\[[^\]\n]*\]\((?:file://{'' if KS.MAC else '/'})?((?:{KS.NE})[^)\n]+?)\)")


def basho(t: str) -> list[str]:
    """返事に書いてあるファイルの場所"""
    r: list[str] = []
    for m in PATH_BUN.finditer(t):
        p = (m[1] or m[2]).replace("\\", "/")
        if p.startswith("~/"):
            p = str(Path.home()).replace("\\", "/") + p[1:]
        if p not in r:
            r.append(p)
    return r


def _chippu(m: re.Match[str]) -> str:
    p = (m[1] or m[2]).strip()
    k, n = fid(p), re.sub(r"[⟦⟧|]", "", na(p))
    return f"⟦{k}|{n}⟧" if k else n


def henji(s: str) -> str:
    """AI の返事 1 件の全文。ファイルの場所は、押すと中身が開く印 ⟦番号|名前⟧ に替える"""
    s, url = himitsu(PATH_BUN.sub(_chippu, s)), []

    def oku(m: re.Match[str]) -> str:           # リンクは、場所を名前に替える間だけ外しておく
        url.append(m[0])
        return f"\x02{len(url) - 1}\x03"
    s = re.sub(r"https?://[^\s|）)」』、。<>\"`]+", oku, s)
    s = T.PATH_.sub(r"\1", T.FOLDER.sub(r"\1", s))
    s = T.NOKORI.sub(lambda m: next((x for x in reversed(re.split(r"[\\/]", m[0])) if x), "フォルダ"), s)
    s = re.sub(r"\x02(\d+)\x03", lambda m: url[int(m[1])], s)
    s = re.sub(r"(?<!`)`(?!`)|(?<!`)``(?!`)", "", s)
    return re.sub(r"^([ \t]*```)\S+[ \t]*$", r"\1", s, flags=re.M).strip()


# ---------- 返事の代わりに出る、止まった知らせ ----------
TOMARI = ((re.compile(r"^No response requested"), ""),
          (re.compile(r"^API Error: (?:Can't reach|Connection|The response stopped|Unable to connect|Request timed out)"), "通信が切れて止まった"),
          (re.compile(r"^API Error\b"), "AI のサーバーの不具合で止まった"),
          (re.compile(r"^This session belongs to another account"), "別のアカウントの会話だったので、送られずに止まった"))
JOUGEN = re.compile(r"^You've hit your ([\w-]+) limit(?:.*?resets (?:([A-Z][a-z]{2}) (\d+), )?(\d+)(?::(\d+))?(am|pm))?")
TSUKI = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def tomari(w: str) -> str | None:
    """AI の返事ではなく、止まった知らせなら、その理由 (画面に出さない物は空の文)。ふつうの返事は None"""
    for p, r in TOMARI:
        if p.match(w):
            return r
    m = JOUGEN.match(w)
    if not m:
        return None
    r = f"{'週' if m[1] == 'weekly' else '時間あたり'}の上限に達して止まった"
    if m[4]:
        r += f"。{f'{TSUKI.index(m[2]) + 1}/{m[3]} ' if m[2] in TSUKI else ''}{int(m[4]) % 12 + 12 * (m[6] == 'pm')}:{m[5] or '00'} に戻る"
    return r


# ---------- 人の言葉 ----------
JIDOU = re.compile(rf"^\s*(?:Read ['\"]?(?:{KS.NE})|Handoff from previous|\[mycmux\]|<(?:task-notification|system-reminder|cross-session|agent-message|teammate|local-command|command-name|command-message)|【bridge-|【api-|【セッション「|This session is being continued|Caveat:|\d\d の席から)")


def dare(w: str) -> str:
    """だれの言葉か。you = 本人、seki = ほかの席や自動の文、空 = 画面に出さない"""
    s = w.strip()
    if not s or re.fullmatch(r"/[a-z][\w:-]*(?: .*)?", s):         # /model などの操作
        return ""
    return "seki" if JIDOU.match(s) else "you"


HARI = re.compile(r"<pasted_content[^>]*>([\s\S]*?)</pasted_content[^>]*>")
YOBI = re.compile(r"^\s*(?:<command-message>[^<]*</command-message>\s*)?<command-name>(/[\w:-]+)</command-name>\s*(?:<command-args>([\s\S]*?)</command-args>)?\s*$")


def kotae_bun(q: list[dict[str, Any]], kotae: list[list[Any]]) -> str:
    """画面から消えた質問に、言葉で答えるときの文。書き方は、閉じた会話の質問に答えるとき (okuru.js の tojiKotae) と同じ。番号が選択肢に無ければ空"""
    if not all(isinstance(v, str) or v and all(1 <= int(y) <= len(q[int(n)].get("options") or []) for y in v) for n, v in kotae):
        return ""
    return "\n".join(f"「{q[int(n)]['question']}」の答え: " + (v if isinstance(v, str) else "、".join(str(q[int(n)]["options"][int(y) - 1]["label"]) for y in v)) for n, v in kotae)


def moto(w: str) -> str:
    """会話の記録に残った本人の言葉を、送ったときの字に戻す。貼り付けた文と、skill・コマンドの呼び出しは、別の書き方で残る"""
    return HARI.sub(r"\1", YOBI.sub(lambda m: f"{m[1]} {html.unescape(m[2] or '')}", w))


WAZA = re.compile(r"^(?:「([a-z][\w:-]*)」の skill を使って進めてほしい \(手順は [^)]*\)。|\$([a-z][\w:-]*)(?=\s|$))\s*")


def _soroeru(w: str) -> str:
    m = WAZA.match(w.strip())
    return f"/{m[1] or m[2]} {w.strip()[m.end():]}" if m else w


def marugoto(w: str) -> str:
    """人の言葉の全文。貼り付けた物も、印だけを外して残す。送った文と見比べるときに使う (画面に出す hanasu は、600 字までで切り、貼り付けた物を抜く)"""
    return HARI.sub(r"\1", _soroeru(w))


def hanasu(w: str) -> tuple[str, int, int]:
    """人の言葉を [文, 画像の数, 貼り付けた行の数] に分ける。skill の呼び出しは、AI ごとに違う書き方を「/名前 文」にそろえる"""
    n = 0
    w = _soroeru(w)

    def f(m: re.Match[str]) -> str:
        nonlocal n
        n += m[1].strip().count("\n") + 1
        return " "
    w = HARI.sub(f, w)
    r = T.shitai(w)
    s, img, p = fuseru(r[0]), r[1], r[2] + n
    return s.strip(), img, p


# ---------- していること ----------
ICHIDAN = "見得経寝出着似煮居射鋳"
E_DAN = "いきしちにひみりぎじびえけせてねへめれげぜでべ"
ONBIN = {"う": "って", "つ": "って", "む": "んで", "ぶ": "んで", "ぬ": "んで", "く": "いて", "ぐ": "いで", "す": "して"}
OWARI = re.compile(r"\s*[（(](?:読むだけ|再|続き|\d+)[^）)]*[)）]\s*$")
GODAN_RU = re.compile(r"(?:入|切|知|走|帰|要|限|減|滑|握|散|参|照|練|茂|湿|焦|蹴|遮|覆|罵|絞|作|送|取|測|計|図|残|直|回|戻|移|写|貼|張|割|縛|削|擦|掘|彫|織|折|売|乗|載|触|通|守|回|渡|払|配|治|始ま|終わ|止ま|集ま|まと|当た|変わ|上が|下が|分か|見つか|かか|やり直|決ま|そろ|なお|なく)る$")


def teiru(s: str) -> str:
    """「〜を読む」を「〜を読んでいる」にする。決まりに合わない物は、そのまま返す"""
    s = OWARI.sub("", s.strip().rstrip("。."))
    if not s or not re.search(r"[ぁ-んァ-ヶ一-龠]", s):
        return s
    if s.endswith(("いる", "いない", "した", "ない", "だけ")):
        return s
    if s.endswith("する"):
        return s[:-2] + "している"
    if s.endswith("来る") or s.endswith("くる"):
        return s[:-2] + ("来ている" if s.endswith("来る") else "きている")
    if s.endswith("行く") or s.endswith("いく"):
        return s[:-1] + "っている"
    e = s[-1]
    if e in ONBIN:
        return s[:-1] + ONBIN[e] + "いる"
    if e == "る" and len(s) > 1:
        p = s[-2]
        if GODAN_RU.search(s):
            return s[:-1] + "っている"
        if p in ICHIDAN or p in E_DAN:
            return s[:-1] + "ている"
        return s[:-1] + "っている"
    if re.search(r"(?:確認|取得|実行|検査|点検|修正|更新|作成|変換|照合|整理|検索|調査|テスト|集計|比較|抽出|保存|削除|追加|反映|登録|計測|測定|検証|配布|起動|再起動|停止|表示|一覧|検証|列挙|特定|解析|計算|生成|撮影|記録|展開|格納|読み込み|書き出し|読み戻し|突き合わせ|洗い出し)$", s):
        return s + ("している" if not s.endswith(("一覧", "み", "し", "せ")) else "をしている")
    return s


def na(p: str) -> str:
    return re.split(r"[\\/]", str(p).rstrip("\\/"))[-1]


def yomeru(n: str) -> str:
    """ファイルの名前。長い物は中を略す"""
    return n if len(n) <= 34 else n[:20] + "…" + n[-12:]


MCP = {"slack": "Slack", "gmail": "メール", "beeper": "LINE", "drive": "Google ドライブ", "calendar": "カレンダー", "board": "AI 掲示板", "chrome": "ブラウザ", "browser": "ブラウザ", "playwright": "ブラウザ", "notion": "Notion"}
PATHS = re.compile(rf"(?:{KS.NE}|/[cdgx]/|~/)[^\s'\"`<>|*?;,(){{}}\[\]$]*?\.(?:png|jpe?g|webp|gif|pdf|html?|xls[xm]?|doc[xm]?|ppt[xm]?|mp4|csv|md|json|py|js|ts|tsx|css|rs|txt)\b", re.I)


def shite(n: str, i: dict[str, Any]) -> tuple[str, str, str]:
    """道具の呼び出しから、[していること, 触っているファイル, 書いている字]"""
    if n in ("Bash", "PowerShell"):
        c, d = str(i.get("command") or ""), str(i.get("description") or "")
        ps = PATHS.findall(c)
        v = [p for p in ps if Path(p).suffix.lower() in MIRU]
        bun = ""
        m = re.search(r"<<\s*['\"]?(\w+)['\"]?\r?\n([\s\S]*?)\n\1\b", c)
        if m:
            bun = m[2]
        if not CY.WABUN.search(d):              # 説明が無いか、英語だけ。コマンドの中身から言う
            y = CY.yomi(c)
            if y[0] == "w" and i.get("run_in_background"):
                y = ("x", CY.ura_yomi(c) or y[1], *y[2:])
            return fuseru(y[1]), (v or ps or [y[2]])[-1], bun[:1600]
        return teiru(fuseru(d)), (v or ps or [""])[-1], bun[:1600]
    f = str(i.get("file_path") or i.get("notebook_path") or i.get("path") or "")
    if n == "Read" and re.search(r"[\\/]agent-prompts[\\/]", f):          # 席を開くときに渡した言葉のファイル
        return "頼まれたことを読んでいる", "", ""
    if n == "Read":
        return f"{yomeru(na(f))} を{'見' if f.lower().endswith(E_KAKU) else '読んで' if not f.lower().endswith('.pdf') else '見'}{'て' if f.lower().endswith((*E_KAKU, '.pdf')) else ''}いる", f, ""
    if n in ("Edit", "NotebookEdit"):
        return f"{yomeru(na(f))} を直している", f, str(i.get("new_string") or i.get("new_source") or "")[:1600]
    if n == "Write":
        return f"{yomeru(na(f))} を書いている", f, str(i.get("content") or "")[:1600]
    if n == "Grep":
        return f"「{fuseru(str(i.get('pattern') or ''))[:24]}」を探している", "", ""
    if n == "Glob":
        return "ファイルを探している", "", ""
    if n == "WebSearch":
        return f"「{fuseru(str(i.get('query') or ''))[:40]}」を調べている", "", ""
    if n == "WebFetch":
        m = re.search(r"https?://([^/]+)", str(i.get("url") or ""))
        return f"{m[1] if m else 'ページ'} を読んでいる", "", ""
    if n in ("Agent", "Task"):
        return f"サブエージェントに頼んでいる「{fuseru(str(i.get('description') or ''))[:30]}」", "", ""
    if n == "Workflow":
        return "workflow を動かしている", "", ""
    if n == "Skill":
        return f"skill「{i.get('skill') or ''}」を読み込んでいる", "", ""
    if n == "AskUserQuestion":
        return "あなたに聞いている", "", ""
    if n == "SendMessage":
        return "ほかのセッションに伝えている", "", ""
    if n in ("Yield", "TaskOutput", "GetTask"):
        return "バックグラウンドタスクが終わるのを待っている", "", ""
    if n == "Monitor":
        return teiru(fuseru(str(i.get("description") or "変わるのを見ている"))), "", ""
    if n in ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList"):
        return "タスクの一覧を更新している", "", ""
    if n == "ListAgents":
        return "ほかのセッションを見ている", "", ""
    if n == "ToolSearch":
        return "使うツールを読み込んでいる", "", ""
    if n in ("CronCreate", "CronDelete", "CronList"):
        return "cron を設定している", "", ""
    if n.startswith("mcp__"):
        a = n.lower()
        return f"{next((v for k, v in MCP.items() if k in a), 'MCP サーバー')} を見ている", "", ""
    return "作業している", "", ""


# 結果に付いている英語の決まり文句。長い出力の前置き・システムの知らせ・囲みの印
KAZARI = re.compile(r"\A\s*<persisted-output>\s*Output too large[^\n]*\s*(?:Preview \([^\n]*\):[^\n]*\n)?|<system-reminder>.*?(?:</system-reminder>|\Z)|</?(?:persisted-output|retrieval_status|tool_use_error)\b[^>]*>", re.S)


def kekka(ln: bytes) -> str:
    """結果の行から、頭の字だけを取る"""
    try:
        c = json.loads(ln)["message"]["content"]
        for b in c:
            if b.get("type") == "tool_result":
                x = b.get("content")
                s = x if isinstance(x, str) else "\n".join(y.get("text", "") for y in x or [] if isinstance(y, dict))
                return KAZARI.sub("", s[:2400]).strip("\n")[:1600]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return ""


def hitokoto(s: str) -> str:
    """長い文の、最初の 1 文"""
    s = re.sub(r"\*\*|`|^#+\s*", "", s.strip()).split("\n")[0]
    b = bun_ni(s)
    return (b[0] if b and len(b[0]) >= 6 else s)[:120]


def bun_ni(x: str) -> list[str]:
    """文に分ける。かぎかっこ・丸かっこの中では切らない"""
    r, cur, d = [], "", 0
    for c in x:
        cur += c
        d += (c in "「『（(") - (c in "」』）)")
        if c in "。？?！!" and d <= 0:
            r.append(cur.strip())
            cur, d = "", 0
    return [y for y in [*r, cur.strip()] if y]


NEGAI = re.compile(r"(?:言って|教えて|答えて|選んで|決めて|確かめて|見て|確認して|知らせて|送って|書いて|伝えて|試して|開いて)(?:ほしい|ください|くれ)")


def toi_wo_sagasu(t: str) -> str:
    """返事の終わりにある、本人への問いか頼み。無ければ空"""
    l = [re.sub(r"\*\*|`|^[-・]\s*|^#+\s*", "", x).strip() for x in t.strip().split("\n") if x.strip()]
    for n in range(len(l) - 1, max(-1, len(l) - 7), -1):
        s = bun_ni(l[n])
        for i in range(len(s) - 1, -1, -1):
            if re.search(r"[？?]$", s[i]):
                if s[i].startswith("それとも"):      # 比べる相手が前の文にあるので、一緒に出す
                    mae = s[i - 1] if i else (bun_ni(l[n - 1]) or [""])[-1] if n else ""
                    if re.search(r"[？?]$", mae):
                        return f"{mae} {s[i]}"
                return s[i]
        for y in reversed(s):
            if NEGAI.search(y):
                return y
    return ""
