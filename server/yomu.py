"""席の記録 (Claude Code の会話ファイル) を、続きだけ読んで「いま何をしているか」に直す。会話ファイルは読むだけ。

Kaiwa 1 つが会話 1 本。tsuzuki() を呼ぶたびに、前に読んだ所から先だけを読む。
画像の入った行は大きいので JSON にせず、場所 (行の始まりと長さ) だけを控えて、出すときに読む。
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from kinou import ai_shurui as AS
import moderu as MO
from typing import Any

import cmd_yomi as CY
import kotoba as KO

HOME = Path.home()
PROJECTS = HOME / ".claude" / "projects"
OOKII = 400_000          # これより長い行は、要る所だけを正規表現で拾う (画像の入った結果)
KAI = 8_000_000          # 1 回に読む量の上限
E_KAKU = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TS = re.compile(rb'"timestamp":"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z"')
TID = re.compile(rb'"tool_use_id":"([^"]+)"')
DAI = re.compile(rb'"(aiTitle|customTitle)":"((?:[^"\\]|\\.)*)"')
KAKU_DOUGU = {"Write", "Edit", "NotebookEdit"}
TANOMU_DOUGU = {"Agent", "Task", "Workflow"}
HAI = re.compile(rb'"(?:content|text)":"(?:\{\\"resultType\\":\\"task\\",\\"taskId\\":\\"([a-z0-9]+)\\",\\"status\\":\\"working\\"|Async agent launched successfully[^"]{0,500}?agentId: ([a-z0-9]+)|Monitor started \(task ([a-z0-9]+)|Command running in background with ID: ([a-z0-9]+)|Command (?:did not complete within its \S+ timeout and )?was moved to the background \(ID: ([a-z0-9]+)|Workflow launched in background\. Task ID: ([a-z0-9]+)|\{\\"success\\":true,\\"message\\":\\"Resuming agent [^"\\]{0,200}\\",\\"resumedAgentId\\":\\"([a-z0-9]+))')
HAI_SHU = "xamxxfa"  # HAI の何番目に当たったか → x=コマンド a=サブエージェント (最後の a は、SendMessage で再開した物) m=監視 f=workflow
DEGUCHI = re.compile(rb'Output is being written to: ((?:[^"\\]|\\\\)+?\.output)')
NAGARE = re.compile(rb"workflows\\\\?(wf_[0-9a-z-]+)|workflows/(wf_[0-9a-z-]+)")
YOUYAKU = re.compile(rb'\\nSummary: ((?:[^"\\]|\\[^n])+)')
TABU = re.compile(rb'sessionId\\*"\s*:\s*\\*"(pty-[0-9a-f-]{70,})\\*"(?:(?!sessionId|slug)[^}]){0,900}?placement\\*"\s*:\s*\\*"(?:tab|pane)')      # 起動コマンドの返り値。開いたタブの番号
UGOITA = re.compile(rb'"toolUseId":"([^"]+)"')
HAI_OWARI = re.compile(rb"<task-id>([a-z0-9]+)</task-id>")
# CTX の上限。端末の下に出る CTX の % と、記録のトークン数から逆算した (12/29・5 つのモデルの 3,351 件で、どれも約 40 万。モデル自体の上限の 100 万ではなく、自動で圧縮する量)。分からないモデルは出さない
MADO = dict.fromkeys(("claude-opus-5-6", "claude-opus-5-5", "claude-fable-5-2", "claude-sonnet-5-6", "claude-haiku-5-5"), 400_000)
ASSHUKU = re.compile(rb'"postTokens":(\d+)')
NAMAE = {"Opus 5.6": "claude-opus-5-6", "Fable 5.2": "claude-fable-5-2", "Sonnet 5.6": "claude-sonnet-5-6", "Haiku 5.5": "claude-haiku-5-5", "Opus 5.5": "claude-opus-5-5"}
YOBI = re.compile(r"<command-name>/([a-z][\w:-]*)</command-name>\s*(?:<command-args>([\s\S]*?)</command-args>)?")
SOUSA = set("model effort fast resume compact rate-limit-options btw clear logout login exit copy rename status buddy remote-control context mcp config init agents reload-plugins cost usage plan doctor workflows feedback voice release-notes stickers passes statusline branch add-dir theme insights help hooks memory permissions plugin export vim bug ide terminal-setup upgrade tasks todos skills stats extra-usage privacy-settings pr-comments output-style sandbox rewind auto-mode-setup".split())
KAETA = re.compile(r"Set model to `?([A-Z][a-z]+ [\d.]+)`?(?:[^<\n]*?`(\w+)` effort)?|Set effort level to (\w+)")
MATSU_DOUGU = {"Yield", "Monitor", "ScheduleWakeup", "TaskOutput"}
KIRETA = b'"content":"[Tool call interrupted: the session ended before'      # 質問を開いたままプロセスが終わった会話を続きから開くと、Claude が、答えの代わりに書く文


def jougen(mo: str) -> int | None:
    """モデルの CTX の上限"""
    return MADO.get(re.sub(r"-\d{8}$", "", mo))


def ryou(u: dict[str, Any]) -> int:
    """返事 1 つの usage から、文脈に入っている量"""
    return sum(int(u.get(x) or 0) for x in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def asshuku(ln: bytes) -> int:
    """圧縮した行から、圧縮したあとの量。書かれていなければ 0"""
    m = ASSHUKU.search(ln)
    return int(m[1]) if m else 0


def wariai(m: Any) -> int:
    """(使った分, 上限) を % に"""
    return min(100, round(m[0] / m[1] * 100))


def epoch(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


@dataclass
class Ima:
    """作業 1 つ。w = していること、f = 触っているファイル、e = 画像の場所 (行の始まり, 長さ)、b = 書いている字"""
    t: float
    k: str
    w: str
    id: str = ""
    f: str = ""
    b: str = ""
    e: tuple[int, int] | None = None
    owari: float = 0.0
    ugoita: float = 0.0                              # 許可が済んで、動き始めた時刻。記録に出るのは、Claude の Bash・Write・Edit などだけ


class CCHenji:
    """claude-codex の GPT が分けて書く、返事 1 つ分の行を突き合わせる。"""

    def __init__(self) -> None:
        # _gyou に渡す owari は GPT の行だけ True (返事) / False (途中)。ほかは None で元の判定を使う。
        self.mid = ""
        self.dougu = False
        self.machi: tuple[bytes, int] | None = None
        self.end = False
        self.kari = False

    def gyou(self, k: Kaiwa, ln: bytes, at: int) -> None:
        if b'"type":"assistant"' in ln and b'"message"' in ln:
            try:
                o = json.loads(ln)
            except ValueError:
                return
            m = o.get("message") or {}
            mo = str(m.get("model") or "").lower()
            mid = (m.get("id") or f"@{at}") if mo.startswith(("gpt-", "anthropic/gateway/codex/gpt-")) else ""
            if mid != self.mid:
                self.kimeru(k)
                self.mid, self.dougu = mid, False
            if mid:
                blocks = [b for b in m.get("content") or [] if isinstance(b, dict)]
                if any(b.get("type") == "tool_use" for b in blocks):
                    self.dougu = True
                    self.kimeru(k)
                stop = m.get("stop_reason")
                if not self.dougu and stop in (None, "end_turn") and any(
                        b.get("type") == "text" and (b.get("text") or "").strip() for b in blocks):
                    if self.machi:
                        self.kimeru(k, tochuu=True)
                    self.machi, self.end = (ln, at), stop == "end_turn"
                    k.kakikake(ln, o)
                    return
                k._gyou(ln, at, False)
                return
        elif self.machi:
            if b'"type":"system"' in ln and (b'"subtype":"stop_hook_summary"' in ln or b'"subtype":"turn_duration"' in ln):
                self.kimeru(k, sunda=True)
            elif b'"type":"user"' in ln or b'"type":"cost-state"' in ln:
                self.kimeru(k)
        k._gyou(ln, at)

    def kimeru(self, k: Kaiwa, *, sunda: bool = False, tochuu: bool = False) -> None:
        if not self.machi:
            return
        ln, at = self.machi
        owari = (self.end or sunda) and not (self.dougu or tochuu)
        if self.kari and not owari:
            k.torikesu()
        if not self.kari or not owari:
            k._gyou(ln, at, owari)
        self.machi, self.kari = None, False

    def sue(self, k: Kaiwa, mt: float) -> None:
        # 実物では一言から同じ番号の道具まで最大236ミリ秒、間に tools-used も挟む。完結した末尾だけ1秒待つ。
        if self.machi and self.end and not self.kari and time.time() - mt >= 1:
            k._gyou(*self.machi, True)
            self.kari = True


@dataclass
class Kaiwa:
    sid: str
    path: Path
    off: int = 0
    dai: str = ""
    cwd: str = ""
    model: str = ""
    effort: str = ""
    say: list[dict[str, Any]] = field(default_factory=list)     # 人の言葉 {t, w, jidou}
    oyako: deque[tuple[str, str]] = field(default_factory=lambda: deque(maxlen=4))      # 前に足した言葉の [記録の中の親の番号, 文]
    rep: list[list[Any]] = field(default_factory=list)          # 区切りの返事 [時刻, 全文]。止まった知らせは [時刻, 理由, 1]
    ev: list[tuple[float, str]] = field(default_factory=list)   # 作業 (時刻, r=読む x=動かす w=書く a=任せる)
    te: deque[Ima] = field(default_factory=lambda: deque(maxlen=1500))
    aki: dict[str, Ima] = field(default_factory=dict)           # 始まって終わっていない作業
    saki: dict[str, float] = field(default_factory=dict)        # 作業の行より先に書かれた、動き始めた時刻
    toi: dict[str, Any] | None = None                           # 答えていない質問。kire = プロセスが終わって、席の質問の欄は閉じた (toi_hiraki)
    dan: dict[str, dict[str, str]] = field(default_factory=dict)  # 段取り (TaskCreate・TodoWrite)
    hajime: float = 0.0                                         # いまの番の始まり
    saigo: float = 0.0
    ugoki: float = 0.0                                          # AI が最後に返事か作業をした時刻
    owatta: bool = True                                         # 返事を出して止まっている
    kangae: str = ""
    hai: dict[str, tuple[float, str]] = field(default_factory=dict)  # 背景で動いている作業。番号 → (始まり, していること)
    haik: dict[str, tuple[str, str, str]] = field(default_factory=dict)      # 背景の作業の番号 → (種類, 頼んだ作業の番号, 出力のファイルか workflow のフォルダ)
    yameta: dict[str, float] = field(default_factory=dict)     # TaskStop で止めた作業の番号 → 時刻
    tometa: bool = False                                        # 人が途中で止めた
    mae: tuple[float, bool, bool] | None = None      # コマンドで番を始める前の (始まり, 終わった, 止めた)
    kota: list[tuple[float, list[list[str]]]] = field(default_factory=list)      # 質問に答えた物 (時刻, [[問い, 答え], ...])
    yo: list[tuple[float, str, str]] = field(default_factory=list)               # 読んだ・直したファイル (時刻, 場所, r か w)
    waza: list[str] = field(default_factory=list)      # 使った skill の名前
    yobi: list[tuple[float, str]] = field(default_factory=list)                  # 本人が名前だけで呼んだ skill (時刻, /名前)。言葉 (say) には入れない
    tano: tuple[float, str] | None = None                       # ほかの席や台本が渡した、いちばん新しい頼み
    hiraita: list[tuple[str, float, float]] = field(default_factory=list)      # 起動コマンドで開いたタブ (番号, コマンドの始まり, 終わり)。tsunagari.py が使う
    mado: tuple[int, int] | None = None                         # 文脈の量 (使った分, 上限)

    cc: CCHenji | None = field(init=False, default=None, repr=False)
    torikeshi: bool = field(init=False, default=False, repr=False)

    def __post_init__(self) -> None:
        if AS.kiroku_ai(self.path) == AS.CC:
            self.cc = CCHenji()

    def kakikake(self, ln: bytes, o: dict[str, Any]) -> None:
        """頼みの行が無い子や、記録を途中から開いた席も、確定を待つ間は作業中。"""
        if o.get("timestamp"):
            t = epoch(o["timestamp"])
            self.saigo = max(t, self.saigo)
            self.model = o["message"]["model"]
            self.effort = o.get("effort") or self.effort
            if self.owatta:
                self.owatta, self.tometa, self.hajime = False, False, t

    def torikesu(self) -> None:
        """時間で一度確定したあとに同じ番号の道具が追記された。まとめに移した分は ireru で戻す。"""
        if self.rep:
            self.rep.pop()
        else:
            self.torikeshi = True

    @property
    def yonda(self) -> int:
        """読み直しの出発点。判定待ちの文は次回も読む。"""
        return self.cc.machi[1] if self.cc and self.cc.machi and not self.cc.kari else self.off

    def sawaru(self, t: float, f: str, k: str) -> None:
        """読んだ・直したファイルを控える"""
        if f and k in ("r", "w"):
            self.yo.append((t, f, k))

    def toi_hiraki(self) -> bool:
        """席の質問の欄が開いているか。開いたままプロセスが終わった質問は、だれかが次に何か言うまで toi に残すが、欄はもう無いので、答えは文で送る"""
        return bool(self.toi and not self.toi.get("kire"))
    @property
    def jikan_machi(self) -> bool:
        return bool(self.cc and self.cc.machi and self.cc.end and not self.cc.kari)

    # ---------- 読む ----------
    def tsuzuki(self, kagiri: int = KAI) -> bool:
        """増えた分を読む。まだ残りがあれば True"""
        try:
            st = self.path.stat()
            sz = st.st_size
        except OSError:
            return False
        if sz < self.off:                       # 作り直された記録。頭から読み直す
            if self.cc:
                self.__init__(self.sid, self.path)
            else:
                self.off = 0
        if sz == self.off:
            if self.cc:
                self.cc.sue(self, st.st_mtime)
            return False
        with open(self.path, "rb") as f:
            f.seek(self.off)
            buf = f.read(kagiri)
            while buf and b"\n" not in buf:      # 1 行が上限より長い
                more = f.read(kagiri)
                if not more:
                    break
                buf += more
        end = buf.rfind(b"\n") + 1
        if not end:
            return False                        # 書きかけの行。次に読む
        at = self.off
        for ln in buf[:end].splitlines(keepends=True):
            self.gyou(ln, at)
            at += len(ln)
        self.off = at
        if self.cc and at == sz:
            self.cc.sue(self, st.st_mtime)
        return self.off < sz and end > 0

    def gyou(self, ln: bytes, at: int) -> None:
        if self.cc:
            self.cc.gyou(self, ln, at)
        else:
            self._gyou(ln, at)

    def _gyou(self, ln: bytes, at: int, owari: bool | None = None) -> None:
        if b'"type":"assistant"' in ln and b'"message"' in ln:
            self.ai(ln, owari)
        elif b'"type":"user"' in ln and b'"message"' in ln:
            self.hito(ln, at)
        elif b'"subtype":"compact_boundary"' in ln[:600]:
            if self.mado and (n := asshuku(ln)):
                self.mado = (n, self.mado[1])
        elif b'"aiTitle"' in ln or b'"customTitle"' in ln:
            m = DAI.search(ln)
            if m and (m[1] == b"customTitle" or b'"type":"ai-title"' in ln):
                self.dai = json.loads(b'"' + m[2] + b'"')
        elif b'"type":"queued_command"' in ln and len(ln) < OOKII:
            for i in HAI_OWARI.findall(ln):
                self.hai.pop(i.decode(), None)
            self.tochuu(ln)
        elif ln.startswith(b'{"type":"call-started"'):
            i, ts = UGOITA.search(ln), TS.search(ln)
            if i and ts:
                n, t = i[1].decode(), epoch(ts[1].decode() + "Z")
                if n in self.aki:
                    self.aki[n].ugoita = t
                else:
                    self.saki = dict([*self.saki.items(), (n, t)][-40:])

    def sunda(self, a: float) -> bool:
        """時刻 a に開いた確認が、もう片付いたと、記録から言えるか。動いている作業が無いか、全部が a よりあとに許可されて動き始めていれば、片付いている"""
        l = list(self.aki.values())
        return all(x.ugoita > a for x in l) if l else self.saigo > a

    def onaji(self, a: float) -> bool:
        """時刻 a に開いた確認が、まだ開いたままだと、記録から言えるか。許可を待っている作業があり、a のあとに始まった作業も、終わった作業も無い。
        a と同じころの行は、待っている作業そのもの。別の AI の中の確認は、この記録に出ないので、言えない"""
        l = list(self.aki.values())
        return any(not x.ugoita and x.k != "a" for x in l) and all(x.ugoita <= a for x in l) and self.saigo <= a + 1

    def tochuu(self, ln: bytes) -> None:
        """作業の途中で打たれた言葉"""
        try:
            o = json.loads(ln)
        except ValueError:
            return
        a = o.get("attachment") or {}
        w = a.get("prompt")
        if isinstance(w, list):
            w = "\n".join(b.get("text", "") for b in w if isinstance(b, dict))
        if not w or not o.get("timestamp") or o.get("isSidechain"):
            return
        if (a.get("origin") or {}).get("kind") not in (None, "human") or a.get("commandMode") not in (None, "prompt"):
            return
        self.iu(epoch(o["timestamp"]), str(w))

    def iu(self, t: float, w: str, oya: str = "") -> None:
        """人の言葉を 1 つ足す。oya = 記録の中の親の番号。送ってすぐ Esc で戻し、同じ文を送り直すと、親も文も同じ物が 2 つ残るので、1 つだけにする"""
        k = KO.dare(w)
        yobi = not k and (m := re.fullmatch(r"\s*/([a-z][\w:-]*)\s*", w)) and m[1] not in SOUSA
        if (k or yobi) and not self.toi_hiraki():
            self.toi = None
        if not k:
            if yobi:
                self.yobi.append((t, w.strip()))
            return
        if k == "seki" and not w.lstrip().startswith(("<", "This session", "Caveat")):
            self.tano = (t, w[:4000])
        if oya and (oya, w) in self.oyako:
            return
        self.oyako.append((oya, w))
        self.say.append({"t": t, "w": w, "k": k})

    def ai(self, ln: bytes, owari: bool | None = None) -> None:
        self.mae = None
        try:
            o = json.loads(ln)
        except ValueError:
            return
        if o.get("isSidechain") or not o.get("timestamp"):
            return
        t, m = epoch(o["timestamp"]), o.get("message") or {}
        self.saigo = max(self.saigo, t)
        self.cwd = o.get("cwd") or self.cwd
        if m.get("model") and m["model"] != "<synthetic>":
            self.ugoki = max(self.ugoki, t)
            self.model = m["model"]
            self.effort = o.get("effort") or self.effort
            u, j = m.get("usage") or {}, jougen(m["model"])
            if u:                                 # 上限の分からないモデルに替えたら、前のモデルの割合を残さない
                self.mado = (ryou(u), j) if j else None
        bun = []
        for b in m.get("content") or []:
            if not isinstance(b, dict):
                continue
            ty = b.get("type")
            if ty == "text" and (b.get("text") or "").strip():
                bun.append(b["text"].strip())
            elif ty == "thinking" and (b.get("thinking") or "").strip():
                self.kangae = b["thinking"].strip()
                self.te.append(Ima(t, "kan", KO.hitokoto(self.kangae)))
            elif ty == "tool_use":
                self.dougu(t, b)
        if owari is None:
            owari = m.get("stop_reason") == "end_turn" or (m.get("model") == "<synthetic>" and bool(bun))
        if owari:
            if bun:
                w = "\n".join(bun)
                x = KO.tomari(w) if m.get("model") == "<synthetic>" else None
                if x != "":
                    self.rep.append([t, x, 1] if x else [t, w])
                self.owatta = True
                self.aki.clear()
        else:
            if self.owatta:
                self.owatta, self.tometa, self.hajime = False, False, t
            for x in bun:
                self.te.append(Ima(t, "iu", x))

    def dougu(self, t: float, b: dict[str, Any]) -> None:
        n, i = b.get("name") or "", b.get("input") or {}
        if self.owatta:
            self.owatta, self.tometa, self.hajime = False, False, t
        k = "w" if n in KAKU_DOUGU else "a" if n in TANOMU_DOUGU else "m" if n in MATSU_DOUGU else "r" if n in ("Read", "Glob", "Grep", "WebFetch", "WebSearch") else "x"
        w, f, bun = KO.shite(n, i)
        x = Ima(t, k, w, id=b.get("id") or "", f=f, b=bun)
        if n in ("Bash", "PowerShell"):
            for p in CY.hirou(str(i.get("command") or ""), self.cwd):
                self.sawaru(t, p, "r")
        elif n in ("Read", "Edit", "Write", "NotebookEdit"):
            self.sawaru(t, f, k)
        self.ev.append((t, "x" if k == "m" else k))
        if n == "TaskStop":
            self.hai.pop(str(i.get("task_id") or i.get("shell_id") or ""), None)
            self.yameta[str(i.get("task_id") or "")] = t
        if n == "Skill" and i.get("skill"):
            self.waza.append(str(i["skill"]))
        if n == "AskUserQuestion":
            self.toi = {"t": t, "id": x.id, "q": i.get("questions") or []}
        elif n == "TodoWrite":
            self.dan = {str(z): {"w": str(y.get("content") or ""), "s": str(y.get("status") or "")} for z, y in enumerate(i.get("todos") or [])}
        elif n == "TaskUpdate" and str(i.get("taskId")) in self.dan:
            d = self.dan[str(i["taskId"])]
            d["s"] = str(i.get("status") or d["s"])
            d["w"] = str(i.get("subject") or d["w"])
        elif n == "TaskCreate":
            self.dan[f"+{x.id}"] = {"w": str(i.get("subject") or ""), "s": "pending"}
        self.te.append(x)
        if x.id:
            self.aki[x.id] = x
            x.ugoita = self.saki.pop(x.id, 0.0)

    def hito(self, ln: bytes, at: int) -> None:
        ts = TS.search(ln, max(0, len(ln) - 4000)) or TS.search(ln)
        if not ts:
            return
        t = epoch(ts[1].decode() + "Z")
        if b'"tool_result"' in ln[:3000] or (len(ln) > OOKII and b'"tool_use_id"' in ln):
            if b'"isSidechain":true' in ln[:400]:
                return
            self.saigo = max(self.saigo, t)
            i = TID.search(ln)
            x = self.aki.pop(i[1].decode(), None) if i else None
            if x:
                x.owari = t
                h = HAI.search(ln) if len(ln) < OOKII else None
                if h:
                    self.haikei(x, h, ln)
                if len(ln) < OOKII:
                    self.tabu(x, ln)
                if b'"type":"image"' in ln:
                    x.e = (at, len(ln))
                elif x.k in ("x", "r") and len(ln) < OOKII and not x.b:
                    x.b = KO.kekka(ln)
                if x.id and f"+{x.id}" in self.dan:
                    m = re.search(rb"Task #(\d+)", ln[:3000])
                    if m:
                        self.dan[m[1].decode()] = self.dan.pop(f"+{x.id}")
            if self.toi and i and i[1].decode() == self.toi["id"]:
                if KIRETA in ln:
                    self.toi["kire"] = 1
                else:
                    self.kotaeta_q(t, ln)
                    self.toi = None
            return
        for i in HAI_OWARI.findall(ln) if len(ln) < OOKII else ():
            self.hai.pop(i.decode(), None)
        if len(ln) > OOKII * 20:
            return
        try:
            o = json.loads(ln)
        except ValueError:
            return
        if o.get("isSidechain") or o.get("isMeta") or o.get("isCompactSummary"):
            return
        c = (o.get("message") or {}).get("content")
        w = c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
        self.cwd = o.get("cwd") or self.cwd
        kind = (o.get("origin") or {}).get("kind")
        if kind != "human" and "__orphan_summary__" in w:      # 続きから開いたときに入る、「前のセッションの裏のコマンドが、済まないまま終わった」の知らせ。これだけでは、番は始まらない
            return
        if w.startswith("<local-command"):      # コマンドの結果。AI は動いていないので、直前にコマンドで始めた番を取り消す
            if self.mae:
                self.hajime, self.owatta, self.tometa = self.mae
                self.mae = None
            if AS.kiroku_ai(self.path) == AS.CC and "Set model to " in w:
                s = w.partition("Set model to ")[2].lstrip("`")
                for mo, label in sorted(MO.CC_MO.items(), key=lambda x: -len(x[1])):
                    if any(re.match(re.escape(n) + r"(?=`|<| with |$)", s) for n in (label, mo)):
                        self.model, self.mado = mo, None
                        if e := re.search(r"`(\w+)` effort", s):
                            self.effort = e[1]
                        break
            if m := KAETA.search(w):
                self.model, self.effort = NAMAE.get(m[1] or "", self.model), m[2] or m[3] or self.effort
            return
        if self.toi and kind == "human" and (self.toi_hiraki() or not ((c := YOBI.search(w)) and c[1] in SOUSA)):      # 質問が開いている間は、本人の言葉は行にならない。行になったのは、会話が開き直されて、質問が画面から消えたあと。途中で切れた質問 (kire) は、/model などの操作では消さない
            self.owatta, self.tometa, self.toi = True, True, None
            self.aki.clear()
        if self.owatta and not w.startswith("[Request interrupted"):
            self.mae = (self.hajime, True, self.tometa) if w.lstrip().startswith("<command-") else None
            self.owatta, self.tometa, self.hajime = False, False, t
        self.saigo = max(self.saigo, t)
        if m := YOBI.search(w):                  # skill を呼んだ言葉。/model のような席の操作は入れない
            if kind != "ai" and m[1] not in SOUSA:
                self.mae = None
                self.waza.append(m[1])
                self.iu(t, f"/{m[1]}\n{html.unescape(m[2] or '').strip()}", str(o.get("parentUuid") or ""))
            return
        if w.startswith("[Request interrupted"):
            self.owatta, self.tometa, self.toi = True, True, None
            self.aki.clear()
            return
        if kind == "human" or (kind is None and not w.lstrip().startswith("<")):
            self.iu(t, w, str(o.get("parentUuid") or ""))

    def tabu(self, x: Ima, w: bytes) -> None:
        """別のタブに立てた作業者を控える"""
        if b"placement" in w:
            self.hiraita += [(p.decode(), x.t, x.owari) for p in dict.fromkeys(TABU.findall(w))]

    def haikei(self, x: Ima, h: re.Match[bytes], ln: bytes) -> None:
        """返事を待たずに動き続ける作業を控える"""
        i, s, f, w = h[h.lastindex or 0].decode(), HAI_SHU[(h.lastindex or 1) - 1], "", x.w
        if s == "f":
            if m := NAGARE.search(ln):
                f = (m[1] or m[2]).decode()
            if m := YOUYAKU.search(ln):
                w = json.loads(b'"' + m[1] + b'"')
        elif m := DEGUCHI.search(ln):
            f = json.loads(b'"' + m[1] + b'"').replace("\\\\", "\\")
        if s == "a" and x.k != "a":              # SendMessage で再開した物。「ほかのセッションに伝えている」のままにしない
            w = "サブエージェントに頼んだ続きを待っている"
        self.hai[i], self.haik[i] = (x.t, w), (s, x.id, f)

    def kotaeta_q(self, t: float, ln: bytes) -> None:
        """質問の答え。断った (選ばずに閉じた) ときは入れない"""
        try:
            a = (json.loads(ln).get("toolUseResult") or {}).get("answers") or {}
        except (ValueError, AttributeError):
            return
        l = [[str(q), " / ".join(map(str, x)) if isinstance(x, list) else str(x)] for q, x in a.items()]
        if l:
            self.kota.append((t, l))

    # ---------- いま ----------
    def ima(self) -> Ima | None:
        """いちばん新しい「していること」。動いている作業があればそれ、無ければ最後の作業か言葉"""
        l = [x for x in self.aki.values() if x.k != "m"] or list(self.aki.values())
        if l:
            return l[-1]
        return self.te[-1] if self.te else None

    def gazou(self, x: Ima) -> bytes | None:
        """結果の行に入っている画像を取り出す"""
        import base64
        if not x.e:
            return None
        with open(self.path, "rb") as f:
            f.seek(x.e[0])
            ln = f.read(x.e[1])
        m = re.search(rb'"data":"([A-Za-z0-9+/=]{200,})"', ln)
        return base64.b64decode(m[1]) if m else None


def sagasu() -> dict[str, Path]:
    """会話の番号 (頭の 8 字) → 会話ファイル"""
    r: dict[str, Path] = {}
    for d in AS.kiroku_ne():
        for p in d.glob("*/*.jsonl"):
            if p.stem not in r or AS.atarashii(p) > AS.atarashii(r[p.stem]):
                r[p.stem] = p
    return r


def ichi(p: Path, t: float) -> int:
    """時刻 t より前で、いちばん近い行の始まり。二分して探す"""
    lo, hi = 0, p.stat().st_size
    with open(p, "rb") as f:
        while hi - lo > 2_000_000:
            mid = (lo + hi) // 2
            f.seek(mid)
            f.readline()
            z, ts = mid, None
            for _ in range(400):                # 時刻の付いた行に当たるまで
                ln = f.readline()
                if not ln:
                    break
                m = TS.search(ln, max(0, len(ln) - 4000)) or (TS.search(ln) if len(ln) < OOKII else None)
                if m:
                    ts = epoch(m[1].decode() + "Z")
                    break
            if ts is None or ts >= t:
                hi = z
            else:
                lo = z
        if lo:
            f.seek(lo)
            f.readline()
            return f.tell()
    return 0
