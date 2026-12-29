"""いま動いている席を読み続けて、画面に渡す形で持つ。

席の一覧は mycmux に聞き (プロセスは立てない)、席の中身は会話の記録の続きだけを読む。どちらも読むだけ。
Genba.mawaru() が別スレッドで回り、変わった席と会話に版の番号 (ver) を付ける。画面は「この番号より後に変わった物」だけを受け取る。
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import threading
import time
import traceback
from collections.abc import Callable, Collection
from functools import lru_cache
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any

import agento as AG
import cmd_yomi as CY
import kishu as KS
import kotoba as KO
import kura as KU
import moderu as MO
import mono_e as ME
import mycmux_yomu as MY
import okuri as OK
import ko_yomu as KD
import tsunagari as TG
import yomu as Y
import yomu_hoka as YH

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
MITA = DATA / "mita.json"                       # 「読んだ」を押した報告 (会話 → 報告の時刻)
SAKANOBORU = 3 * 3600                           # 席の今の様子を作るために、さかのぼって読む秒数
OBI_HABA = 900                                  # 帯に渡す作業の、さかのぼる秒数 (毎回渡す分)
NAGARE_HABA = 7200                              # 「流れ」に渡す分
SERVER_TO_MINASU = 2 * 3600                     # 背景の作業がこれより長ければ、待っている作業ではなくサーバーとみなす
AI_NA = {"claude": "Claude", "claude-codex": AS.CC, "codex": "Codex", "agy": "agy", "antigravity": "agy", "grok": "Grok"}
FAIRU_SHIRUSHI = re.compile(r"⟦([0-9a-f]{10})\|([^⟧]*)⟧")


def tsunagu() -> Any:
    """mycmux につなぐ。つなぎ方は mycmux-bridge のスクリプトの物をそのまま使う"""
    sp = importlib.util.spec_from_file_location("mycmux_bridge", KS.bridge())
    assert sp and sp.loader
    m = importlib.util.module_from_spec(sp)
    sys.modules["mycmux_bridge"] = m
    sp.loader.exec_module(m)
    MY.semai_toi(m)
    cli = KS.mycmux_cli(m)
    return m.Bridge(cli.send_request), cli


BUNSHO = {".md", ".txt", ".csv", ".tsv"}
E_NI_NARU = {".pdf", ".xlsx", ".docx", ".pptx", ".xlsm", ".docm", ".pptm", ".xls", ".doc", ".ppt", ".html", ".htm", ".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".svg"}      # 縮小の絵で出すファイル
KAKUNIN = {"approval": "セッションが、作業を続けてよいかを確認している", "input": "セッションが、答えを待っている", "rate_limited": "使える枠の上限に達して止まっている", "error": "セッションでエラーが出て止まっている"}
KARI = re.compile(r"^(?:b[0-9a-z]{8}|[0-9a-f]{8,}|tmp\w*)\.\w+$")       # 作業の出力などの、仮の名前。手元の物として出さない
YOMASE = re.compile(rf"[Rr]ead\s+[\"']?((?:{KS.NE})[^\"'\n]+?\.(?:md|txt))\b")      # 「このファイルを読んで進めて」の、ファイル
WABUN = re.compile(r"[ぁ-んァ-ヶ一-鿿]")
SAGYOU = re.compile(r"\s*(?:exit \d+|\d+(?:,\d+)?[acd]\d+(?:,\d+)?|={3,}|@@.*@@.*)\s*")      # 差分と終了値の行
SHIRUSHI = re.compile(r"\*\*|`")                 # 太字とコードの印


def yomiyasuku(w: str) -> str:
    """文書の印 (見出し・太字・表の線) と、読んだときに付く行の番号を外す"""
    l = w.split("\n")
    if sum(bool(re.match(r"\s{0,6}\d+(?:\t|→|[:-](?=\S))", x)) for x in l) >= max(1, len(l) * .5):
        l = [re.sub(r"^\s{0,6}\d+(?:\t|→|[:-](?=\S))", "", x) for x in l]
    r = []
    for x in l:
        if re.fullmatch(r"\s*\|?[\s:|-]{3,}\|?\s*", x) and "-" in x or SAGYOU.fullmatch(x):
            continue
        x = SHIRUSHI.sub("", re.sub(r"^\s*(?:#{1,6}\s+|>\s?|<\s)", "", x))
        r.append(re.sub(r"\s*\|\s*", "　", x.strip().strip("|").strip()) if x.lstrip().startswith("|") else x)
    return "\n".join(r).strip()


def bunshou(w: str) -> bool:
    """日本語の文か。文書の中のプログラムや記録の行は、手元の絵に出さない"""
    s = re.sub(r"\s", "", w[:900])
    return len(s) > 20 and len(WABUN.findall(s)) > len(s) * .4


@lru_cache(maxsize=512)
def _bun(p: str) -> str:
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read(6000)
    except OSError:
        return ""


def tanonda(w: str) -> str:
    """ほかの席や台本が渡した頼み。ファイルを読ませる形なら、そのファイルの頭"""
    m = YOMASE.search(w)
    w = _bun(m[1]) or w if m else w
    l = [x for x in yomiyasuku(w).split("\n") if x.strip()]
    return KO.fuseru("\n".join(l[:12]))[:700]


@lru_cache(maxsize=512)
def saisho(p: Path) -> str:
    """Claude の会話の、最初の頼み (頭の 40 万バイトから拾う)"""
    k = Y.Kaiwa("x", p)
    try:
        with open(p, "rb") as f:
            for ln in f.read(400_000).split(b"\n")[:-1]:
                k.gyou(ln, 0)
                if k.tano or k.say:
                    break
    except OSError:
        pass
    return k.tano[1] if k.tano else ""


def sabu_ugoku(k: Y.Kaiwa, i: str, now: float) -> bool:
    """2 時間より長いサブエージェントが、まだ動いているか。その会話の記録が、30 分以内に増えているかで見る"""
    if k.haik.get(i, ("",))[0] != "a":
        return False
    try:
        return now - (k.path.with_suffix("") / "subagents" / f"agent-{i}.jsonl").stat().st_mtime < 1800
    except OSError:
        return False


def fairu_wo_hirou(bun: str) -> list[list[str]]:
    """返事の中の、押すと開くファイルの [番号, 名前]。同じ物は 1 回"""
    r: list[list[str]] = []
    for k, n in FAIRU_SHIRUSHI.findall(bun):
        if not any(x[0] == k for x in r):
            r.append([k, n])
    return r


class Seki:
    """mycmux の席 1 つ"""
    yomi_jou = threading.Lock()                 # 記録の続きを読むのは 1 つずつ (見回りと、送ったあとに急いで読むスレッドがある)。席ごとに別の物に替える
    isogi = 0.0                                 # この時刻まで、急いで読む

    def __init__(self, g: dict[str, Any], sid: str, path: Path | None) -> None:
        self.yomi_jou = threading.Lock()
        self.g, self.sid, self.id = g, sid, YH.mijika(sid) if len(sid) == 36 else sid[-8:]
        self.ai = AI_NA[g["agent_kind"]]
        self.k = YH.hiraku(self.ai, self.id, path) if path else None
        if self.k and not self.k.cwd:
            self.k.cwd = str(g.get("cwd") or "")
        self.gata: dict[str, Any] = {}
        self.kari: dict[str, Any] = {}          # まだログに載せていない会話のまとめ
        self.moto = ""
        self.ver = 0
        self.hata: bool | None = None           # まだ会話の記録が無い席が、動いているか
        self.kaku: tuple[str, float] = ("", 0.0)    # 席で開いている確認の種類と、初めて見た時刻
        self.itsu = 0.0                         # それが変わった時刻
        self.kazu = 1                           # 同じ会話で開いているタブの数
        self.miru = (0.0, True)                 # 席の画面を見た時刻と、質問が開いていたか
        self.kotaeta = ("", 0.0)                # この画面から答えた質問と、その時刻


class Genba:
    jibun: Callable[[], Collection[str]] = staticmethod(lambda: ())      # GoalDesk が自分で動かしている会話。同じ会話のタブが mycmux で動き出しても、出すのは GoalDesk の方 (kinou/hikkoshi.py)

    def __init__(self) -> None:
        self.jou = threading.RLock()
        self.ver = 1
        self.z: dict[str, dict[str, Any]] = json.loads(KU.KURA.read_text(encoding="utf-8")) if KU.KURA.exists() else {}      # 新しく置いた PC では、まだ無い
        KO.FAIRU.update(json.loads(KU.FAIRU.read_text(encoding="utf-8")) if KU.FAIRU.exists() else {})
        self.ichi = KU.seki_ichiran()
        self.kver: dict[str, int] = {}          # 会話 → 最後に変わった版
        self.rver: dict[str, tuple[int, int, int]] = {}  # 会話 → (版, 返事を渡す開始位置, 報告を訂正した版)
        self.seki: dict[str, Seki] = {}
        self.jun: list[str] = []
        self.tanomi: dict[str, dict[str, Any]] = {}     # この画面から頼んだ席 (会話の番号 → 頼んだ言葉・成果物)
        self.mita: dict[str, float] = json.loads(MITA.read_text(encoding="utf-8")) if MITA.exists() else {}
        self.nemu: dict[str, dict[str, Any]] = {}  # タブは残っているが、mycmux が AI を終わらせた (休止した) 会話 → タブ
        self.nemu_deta: set[str] = set()           # そのうち、読んでいない物として画面に出した会話。「読んだ」のあとも、元に戻せるように出しておく
        self.tojita: set[str] = set()              # 画面から閉じたタブ (PTY の番号)。一覧の取り直しを待たずに外す
        self.kaeta: dict[str, list[Any]] = {}      # 画面から替えたモデルと effort (todokeru.py が入れる)
        self.tsu = TG.Tsunagari(DATA / "oyako.json")      # 別のタブの作業者と、立てたセッションのつながり
        self.sokone: dict[str | tuple[str, str], tuple[str, float]] = {}     # 読み損ねた所 → (中身, 記録に残した時刻)
        self.tomare = threading.Event()
        self.aya = ""                           # 席の一覧が取れないときの理由
        self.b: Any = None
        self.cli: Any = None
        self.files: dict[str, Path] = {}
        self.t_ichiran = self.t_files = self.t_hoka = self.t_kaku = self.t_tabu = 0.0      # t_tabu = tabu を mycmux に頼んだ時刻

    # ---------- 会話の記録 ----------
    def yomikomi(self, s: Seki) -> None:
        """席の会話を開く。まとめに入っている所までは様子を作るためだけに読み、その先は記録にも足す"""
        k, z = s.k, self.z.get(s.id)
        if not k:
            return
        if not z:
            z = s.kari = KU.atarashii(s.sid, k.path, s.ai)
            z["off"] = YH.ichi(s.ai, k.path, max(KU.BASE, k.path.stat().st_ctime - 60))
        saigo = max((x[-1][0] * 60 + KU.BASE for x in (z["say"], z["rep"], z["ev"]) if x), default=9e15)
        k.off = min(z["off"], YH.ichi(s.ai, k.path, min(time.time() - SAKANOBORU, saigo - 300)))      # 最後に動いたのが何日前でも、そのときの質問が開いたままのことがある
        while k.off < z["off"]:
            a = k.off
            k.tsuzuki(min(Y.KAI, z["off"] - k.off))
            if k.off == a:
                break
        KU.hoka(z, k)
        k.say, k.rep, k.ev, k.yo, k.kota, k.waza = [], [], [], [], [], []
        k.dai = k.dai or z.get("dai", "")
        k.model, k.effort = k.model or z.get("model", ""), k.effort or z.get("effort", "")
        self.oitsuku(s.id, z, k)

    def oitsuku(self, i: str, z: dict[str, Any], k: Y.Kaiwa) -> bool:
        """記録の続きを読んで、まとめに足す"""
        a, n, mada = k.off, len(z["rep"]), True
        kawaru = nokoshinaosu = False
        if k.cc:
            sz = k.path.stat().st_size
            if ("cc" not in z and z["rep"] or sz < k.off or
                    z.get("cc") and not k.cc.kari and sz != z["off"]):
                # 旧版のまとめ・作り直した記録・末尾を時間で決めて閉じた後の追記は、古い報告を引き継がない。
                k.__init__(k.sid, k.path)
                k.off = YH.ichi(AS.CC, k.path, KU.BASE)
                z = KU.atarashii(z["sid"], k.path, AS.CC)
                kawaru, nokoshinaosu, n = True, True, 0
        while mada:
            mada = k.tsuzuki()
            if k.torikeshi:
                nokoshinaosu = True
                n = max(0, n-1)
            kawaru |= KU.ireru(z, k, KU.BASE)
        if k.off == a and not kawaru and i in self.z:
            return False
        z["off"], z["cwd"] = k.yonda, k.cwd or z.get("cwd", "")
        z["dai"], z["model"], z["effort"] = k.dai or z.get("dai", ""), k.model or z.get("model", ""), k.effort or z.get("effort", "")
        kawaru |= KU.tanomi_ireru(z, self.tanomi.get(i, {}))
        if not z["say"] and z["rep"] and not z.get("ai") and (w := k.tano[1] if k.tano else saisho(k.path)):      # ほかのセッションが頼んで開いたタブ。頼みの文を、最初の言葉として入れる
            z["say"].append([min(z["rep"][0][0], round(KU.mi(k.tano[0]), 1) if k.tano else z["rep"][0][0]), "別のセッションからの依頼: " + tanonda(w), 0, 0])
            z["yoso"] = kawaru = True
        if not z["say"] or (z.get("ai") and i not in self.ichi and i not in self.tanomi and i not in KU.HANASU and not YH.hito(z["say"])):      # Codex・Grok・agy は、ほとんどがほかの席の頼んだ会話
            return False
        if not KU.nazukeru(z, self.ichi):
            z["g"], z["t"] = "kioku", KU.NAMAE.get(z["id"]) or KO.fuseru(z["dai"] or "名前の無い会話")
        if i in self.tanomi and self.tanomi[i].get("g"):
            z["g"] = self.tanomi[i]["g"]
        with self.jou:
            if i not in self.z:                  # はじめて画面に出す会話。前に読んであった返事も、初めから渡す
                kawaru, n = True, 0
            self.z[i] = z
            if kawaru:
                self.ver += 1
                self.kver[i] = self.ver
                if len(z["rep"]) > n or nokoshinaosu:
                    _, kara, teisei = self.rver.get(i, (0, n, 0))
                    self.rver[i] = (self.ver, min(n, kara), self.ver if nokoshinaosu else teisei)
        return True

    def morau(self, z: dict[str, Any]) -> None:
        """mycmux の席でない所で見つけた会話 (kinou/soto.py) を、まとめに入れる。続きは hoka が読む"""
        with self.jou:
            if z["id"] in self.z:
                return
            self.z[z["id"]] = json.loads(json.dumps(z))
            self.ver += 1
            self.kver[z["id"]], self.rver[z["id"]] = self.ver, (self.ver, 0, 0)
            self.t_kaku = min(self.t_kaku, time.time() - 540)      # 1 分以内に、ファイルにも残す

    def hoka(self) -> None:
        """席として開いていない会話のうち、増えた物を読む"""
        aite = {s.id for s in self.seki.values()}
        for sid, p in [*self.files.items(), *((z["sid"], Path(z["p"])) for z in list(self.z.values()) if z.get("ai"))]:
            i = YH.mijika(sid)
            if i in aite or self.tomare.is_set():
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            z = self.z.get(i)
            if z and (st.st_size > z["off"] or z.get("ai") == AS.CC and ("cc" not in z or st.st_size < z["off"])):
                k = YH.hiraku(z.get("ai") or AS.kiroku_ai(p), i, p, off=z["off"], dai=z.get("dai", ""), cwd=z.get("cwd", ""), model=z.get("model", ""), effort=z.get("effort", ""))
                self.oitsuku(i, z, k)

    def sagasu(self) -> dict[str, Path]:
        """Claude の会話の記録の一覧 (会話の番号 → ファイル)"""
        return Y.sagasu()

    # ---------- 席 ----------
    def ichiran(self) -> None:
        """mycmux の席の一覧を取り直す"""
        if not self.b and not self.iru():       # mycmux を使っていない PC か、終わらせたあと。前の一覧を残すと、もう無いセッションが動いて見える
            with self.jou:
                if self.seki or self.aya or self.cli:
                    self.seki, self.jun, self.tabu, self.aya, self.cli, self.nemu = {}, [], [], "", None, {}
                    self.ver += 1
            return
        try:
            if not self.b:
                self.b, self.cli = tsunagu()
            t = time.time()
            l = self.tabu = self.narabe()
            self.t_tabu, self.aya = t, ""
        except Exception as e:                  # noqa: BLE001  mycmux が止まっていても、ログは見られるようにする
            self.b, self.aya = None, f"{type(e).__name__}: {e}"[:200]
            return
        if any(AS.claude_gata(AI_NA.get(x.get("agent_kind") or "", "")) and x.get("agent_session_id") and x["agent_session_id"] not in self.files for x in l):
            self.files = self.sagasu()
        ima: dict[str, Seki] = {}
        jun = []
        nemu: dict[str, dict[str, Any]] = {}
        jibun = self.jibun()
        for x in l:
            try:
                s = None if x.get("agent_session_id") in jibun else self._ichiran_1(x, nemu)
            except Exception as e:             # noqa: BLE001  この席だけ前の表示を残す
                pty = x.get("session_id") or ""
                self.sokoneta(f"席 {pty[:8]}", e, ichido=True)
                s = self.seki.get(x.get("agent_session_id") or pty)
            if s is None:
                continue
            s.kazu = s.kazu + 1 if s.sid in ima else 1
            ima[s.sid] = s
            jun.append(s.sid)
        aite = {s.id for s in ima.values()}
        nemu = {i: x for i, x in nemu.items() if i not in aite}      # 同じ会話が別のタブで動いていれば、そちらを出す
        with self.jou:
            if set(ima) != set(self.seki) or set(nemu) != set(self.nemu):
                self.ver += 1
            self.seki, self.jun, self.nemu = ima, jun, nemu
            self.nuku()

    def _ichiran_1(self, x: dict[str, Any], nemu: dict[str, dict[str, Any]]) -> Seki | None:
        """1 席を読み、読み終わってから新しい表示に替える"""
        kind = x.get("agent_kind") or ""
        if kind not in AI_NA or x["session_id"] in self.tojita:
            return None
        if x.get("lifecycle") != "alive":
            if i := x.get("agent_session_id"):
                nemu.setdefault(YH.mijika(i) if len(i) == 36 else i[-8:], x)
            return None
        ai = AI_NA[kind]
        sid = x.get("agent_session_id") or (x["session_id"] if not AS.claude_gata(ai) else "")
        if not sid:
            return None
        s = self.seki.get(sid)
        if s is None or s.k is None:
            p = self.files.get(sid) if AS.claude_gata(ai) else YH.basho(ai, sid)
            if s is None or p:
                mae, s = s, Seki(x, sid, p)
                self.yomikomi(s)
                if mae and not s.gata:       # 次に読み終えるまでは、前の様子を出す
                    s.gata, s.ver = mae.gata, mae.ver
        s.g = x
        return s

    def nuku(self, pty: str = "") -> None:
        """画面から閉じた席を、一覧から外す。pty = いま閉じた席"""
        with self.jou:
            self.tojita |= {pty} - {""}
            n = [sid for sid, s in self.seki.items() if s.g["session_id"] in self.tojita]
            if n:
                self.seki, self.jun = {k: s for k, s in self.seki.items() if k not in n}, [k for k in self.jun if k not in n]
                self.ver += 1
            if m := [i for i, x in self.nemu.items() if x["session_id"] in self.tojita]:
                self.nemu = {i: x for i, x in self.nemu.items() if i not in m}
                self.ver += 1

    def narabe(self) -> list[dict[str, Any]]:
        """開いているタブの一覧。agy の席は会話の番号が付いていないので、agy の記録から足す。Codex は、mycmux が付け損ねることがある"""
        b, c = self.b, self.cli                  # 読んでいる間に、別のスレッドが空にすることがある
        if not b or not c:
            raise RuntimeError("cannot read mycmux port: つながっていない")
        l = b.list_tabs()["sessions"]
        t = {y["sessionId"]: y for p in c.send_request("pane.list_all", {}).get("panes") or [] for y in p.get("tabs") or [] if y.get("sessionId")}
        agy = None
        for x in l:
            y = t.get(x["session_id"]) or {}
            x["na"], x["cwd"] = y.get("display_name") or x.get("label") or "", y.get("cwd") or ""
            if AI_NA.get(y.get("liveAgentKind") or "") == "agy":
                agy = YH.agy_no_seki() if agy is None else agy
                x["agent_kind"], x["agent_session_id"] = "agy", agy.get(x["session_id"], "")
            elif x.get("agent_kind") == "codex" and not x.get("agent_session_id"):
                x["agent_session_id"] = YH.codex_no_tabu(x["session_id"], x.get("lifecycle") == "alive")
        return l

    def ikiteru(self, p: str) -> bool:
        """タブ p で、まだ AI が動いているか (次の ichiran で載るか)。読めない間は、動いているとみなす"""
        try:
            return p not in self.tojita and any(x["session_id"] == p and x.get("lifecycle") == "alive" and x.get("agent_kind") in AI_NA for x in self.narabe())
        except Exception:                       # noqa: BLE001  mycmux が忙しい
            return True

    def kakunin(self, s: Seki) -> str:
        """席で開いている確認の種類。質問の道具で聞いている物は別 (k.toi_hiraki)。一瞬だけの物は数えない。長く残っている物は、AI からの「片付いた」の知らせが抜けただけのことがあるので、席の画面を 10 秒ごとに見て、入力欄が出ていれば数えない"""
        k = s.g.get("attention") or ""
        if k not in KAKUNIN or (s.k and s.k.toi_hiraki()):
            s.kaku = ("", 0.0)
            return ""
        if s.kaku[0] != k:
            s.kaku = (k, time.time())
        tatta = time.time() - s.kaku[1]
        j = OK.JIBUN.get(s.g["session_id"], (9e15, 0))
        mou = tatta > OK.OSOI or tatta > OK.OKURE and (j[0] < s.kaku[1] < j[1] + OK.HOOK + 5 or bool(s.k and s.k.sunda(s.kaku[1] - 3)))      # 番号だけが残っているかもしれない。一覧は何秒かおきなので、開いたのは、初めて見たときより少し前
        if mou and s.ai in OK.TE and time.time() - s.miru[0] > 10:
            try:
                s.miru = (time.time(), OK.TE[s.ai](self.b, self.cli, s.g["session_id"]).ran() is None)
            except (RuntimeError, OK.Kotowari):
                s.miru = (time.time(), True)
        return k if tatta > 5 and (not mou or s.miru[1]) else ""

    def toi_aru(self, s: Seki) -> bool:
        """agy の質問が、まだ開いているか。mycmux は、agy が質問を出して待っている間も「動いていない」とだけ返すので、席の画面を 10 秒ごとに見る"""
        if s.ai != "agy" or not s.k or not s.k.toi:
            return False
        if time.time() - s.miru[0] > 10:
            try:
                s.miru = (time.time(), OK.Agy(self.b, self.cli, s.g["session_id"]).hirai())
            except RuntimeError:
                s.miru = (time.time(), True)
        return s.miru[1]

    def gata(self, s: Seki) -> dict[str, Any]:
        """席 1 つを、画面に渡す形にする。時刻は秒"""
        k, g, now = s.k, s.g, time.time()
        z = self.z.get(s.id) or {}
        if z.get("yoso") and g.get("na") and s.id not in KU.NAMAE:      # 頼みの文でなく、タブの名前を題にする
            z["t"] = KO.fuseru(str(g["na"]))
        mo, ef = (k.model, k.effort) if k else ("", "")
        if x := self.kaeta.get(s.id):           # 画面から替えたモデル。会話の記録に出るまでは、替えた方を出す
            if len(x) < 4:
                x.append([mo, ef])
            if [mo, ef] == x[3]:
                mo, ef = x[0], x[1]
            else:
                self.kaeta.pop(s.id, None)
        r: dict[str, Any] = {"id": s.id, "ai": s.ai, "mo": MO.na(mo, s.ai), "ef": ef, "mid": mo,
                             "t": z.get("t") or KO.fuseru(str(g.get("na") or "") or (k.dai if k else "")) or "名前の無い会話", "g": z.get("g") or "", "ws": (g.get("workspace") or {}).get("name") or "", "st": "ugo"}
        kaku = self.kakunin(s)
        if not k:                               # まだ会話が始まっていない席。動いているか止まったかと、それが変わった時刻だけを出す。Claude は、頼めばすぐ記録ができるので、止まっていれば、まだ何も頼まれていない
            u = g.get("ui_state") == "working"
            if u != s.hata:                     # 初めて見た席が止まっていたら、前に「読んだ」を押した時刻を使う (起動し直すたびに並びへ戻さない)
                s.itsu = now if u or s.hata is not None else self.mita.get(s.id) or now
                s.hata = u
            t = round(s.itsu)
            r.update(st="ugo" if u else "kaku" if kaku else "hima" if AS.claude_gata(s.ai) else "hou", w="", te=[], ob=[], h=t if u else 0, s=t, yomenai=1, **({} if u else {"at": t, "q": KAKUNIN.get(kaku, ""), "mita": not kaku and self.mita.get(s.id, 0) >= t, "fs": []}))
            return r
        if not AS.claude_gata(s.ai) and not k.owatta and g.get("ui_state") in ("idle", "done") and now - max(k.saigo, k.hajime) > 25 and not self.toi_aru(s):      # 番の途中で止めた会話と、席だけが閉じて開き直された会話
            k.owaru(k.saigo, tometa=True)
        hai = [w for i, (t, w) in list(k.hai.items()) if now - t < SERVER_TO_MINASU or sabu_ugoku(k, i, now)]
        saigo = z["rep"][-1] if z.get("rep") else [0, ""]
        kire = saigo[1] if len(saigo) > 2 and k.owatta and not k.tometa else ""       # 通信切れや上限で止まった理由
        bun = next((x[1] for x in reversed(z.get("rep") or []) if len(x) < 3), "")
        toi = KO.toi_wo_sagasu(bun) if k.owatta and bun else ""
        if (shitsumon := k.toi) and not kaku and not (shitsumon["id"] == s.kotaeta[0] and now - s.kotaeta[1] < 40):      # 答えが席の記録に出るまで、数秒かかることがある。その間は、もう一度聞かない
            r["st"] = "toi"
            r["toi"] = {"id": shitsumon.get("view_id", shitsumon["id"]), "t": round(shitsumon["t"]), "q": [{"q": KO.fuseru(str(q.get("question") or "")), "h": KO.fuseru(str(q.get("header") or "")), "m": bool(q.get("multiSelect")),
                                                                        "o": [[KO.fuseru(str(o.get("label") or "")), KO.fuseru(str(o.get("description") or ""))] for o in q.get("options") or [] if isinstance(o, dict)]} for q in shitsumon["q"] if isinstance(q, dict)]}
        elif kaku:
            r["st"] = "kaku"
        elif k.owatta:
            r["st"] = "tome" if k.tometa else "kire" if kire else "mat" if hai and not toi else "mon" if toi else "hou" if z.get("rep") or k.rep else "hima"
        x = k.ima()
        r["w"] = hai[-1] if r["st"] == "mat" else "" if not x else x.w if x.k not in ("iu", "kan") or CY.WABUN.search(x.w) else "考えている"
        r["kan"] = bool(not k.owatta and not k.aki)     # 道具を動かしていない = 考えているか、書いている
        r["k"] = x.k if x else ""
        r["h"], r["s"] = round(k.hajime), round(k.saigo)
        r["hai"] = hai
        r["ag"] = sorted(AG.narabe(s.ai, s.sid, g["session_id"], k) + self.tsu.ko(s, self.seki), key=lambda x: x["h"])
        r["hc"] = AG.komando(k, SERVER_TO_MINASU)
        KD.soeru(r, s, self.tsu)
        if k.mado:
            r["bu"] = Y.wariai(k.mado)
        te = [y for y in k.te if y.t > now - 7200 and not (y.k == "kan" and not CY.WABUN.search(y.w))]      # 英語の考えは出さない
        x2 = next((y for y in reversed(te) if y.k == "iu" and y.t >= k.hajime and CY.WABUN.search(y.w)), None)
        if x2:                                  # AI が自分で言った、いまの作業
            r["iu"] = [round(x2.t), SHIRUSHI.sub("", KO.fuseru(x2.w))[:260]]
        r["sa"] = self.sawatta(k)
        if not z.get("say"):
            w = k.tano[1] if k.tano else saisho(k.path) if AS.claude_gata(s.ai) else k.say[0]["w"] if k.say else (s.kari.get("say") or [[0, ""]])[0][1]
            if w:
                r["tano"] = tanonda(w)
        r["te"] = [[round(y.t), y.k, SHIRUSHI.sub("", KO.fuseru(y.w)) if y.k in ("iu", "kan") else y.w, KO.yomeru(KO.na(y.f)) if y.f else "", round(y.owari) if y.owari else 0] for y in te[-14:]]
        r["ob"] = self.obi(s, OBI_HABA)
        e = next((y for y in reversed(te) if y.e), None)
        if e and e.e:
            r["e"] = [f"{s.id}/{e.e[0]}", round(e.t), KO.yomeru(KO.na(e.f)) if e.f else ""]
        b = next((y for y in reversed(te) if y.b and y.f and Path(y.f).suffix.lower() in BUNSHO and not KARI.match(Path(y.f).name) and bunshou(y.b)), None)     # 書いている文。プログラムは出さない
        if b:
            r["b"] = [round(b.t), KO.yomeru(KO.na(b.f)) if b.f else "", KO.himitsu(yomiyasuku(b.b[:900])), int(b.k == "w")]
        for y in reversed(te):                  # 扱っている PDF・Excel・HTML など。縮小の絵で出す
            if y.f and Path(y.f).suffix.lower() in E_NI_NARU and (i := KO.fid(y.f)):
                r["m"] = [round(y.t), i, KO.yomeru(KO.na(y.f))]
                break
        if x and x.f:
            i = KO.fid(x.f)
            if i:
                r["f"] = [i, KO.yomeru(KO.na(x.f))]
        r["dan"] = [[d["s"], KO.fuseru(d["w"])] for d in k.dan.values() if d["s"] != "deleted"][:24]
        if r["st"] in ("toi", "mon", "hou", "kire", "kaku"):
            t = r["toi"]["t"] if r["st"] == "toi" else round(s.kaku[1]) if r["st"] == "kaku" else round(z["rep"][-1][0] * 60 + KU.BASE) if z.get("rep") else r["s"]
            r["at"] = t
            r["q"] = r["toi"]["q"][0]["q"] if r["st"] == "toi" and r["toi"]["q"] else KAKUNIN[kaku] if r["st"] == "kaku" else kire or KO.fuseru(toi)
            r["mita"] = self.mita.get(s.id, 0) >= t
            r["fs"] = fairu_wo_hirou(bun)
        return r

    @staticmethod
    def sawatta(k: Y.Kaiwa) -> list[list[Any]]:
        """いまの番で触ったファイル。新しい順に [番号, 名前, 秒, 直した=1, 回数]"""
        d: dict[str, list[Any]] = {}
        for y in list(k.te):
            if y.t < k.hajime - 2 or not y.f or y.k not in ("r", "w", "x") or KARI.match(Path(y.f).name) or not (i := KO.fid(y.f)):
                continue
            x = d.pop(i, [i, KO.yomeru(KO.na(y.f)), 0, 0, 0])
            d[i] = [x[0], x[1], round(y.t), int(x[3] or y.k == "w"), x[4] + 1]
        return list(reversed(d.values()))[:8]

    def obi(self, s: Seki, haba: int) -> list[list[int]]:
        """帯の線 [始まり, 書いた=1, 終わり]"""
        t = time.time() - haba
        return [[round(y.t), 1 if y.k == "w" else 0, round(y.owari) if y.owari else 0] for y in list(s.k.te) if y.t > t and y.k not in ("iu", "kan")] if s.k else []

    def nagare(self) -> dict[str, list[list[int]]]:
        """「流れ」を開いたときに渡す 60 分ぶん"""
        with self.jou:
            return {s.id: self.obi(s, NAGARE_HABA) for s in self.seki.values()}

    def mawasu(self) -> None:
        """1 回ぶん読む"""
        now = time.time()
        if now - self.t_files > 60:
            self.files, self.t_files = self.sagasu(), now
        if now - self.t_ichiran > 2:
            self.ichiran()
            self.t_ichiran = time.time()
        if self.tsu.mawasu(self.seki) and not self.yomudake:
            KU.kaku(self.tsu.d, self.tsu.basho)
        for s in list(self.seki.values()):
            try:
                self.hitotsu(s)
            except Exception as e:              # noqa: BLE001  1 席の読み損ねで、ほかの席の更新を止めない
                self.sokoneta(f"セッション {s.id}", e)
        if self.noko:
            self.noko.miru()
        if now - self.t_hoka > 60:
            self.hoka()
            self.t_hoka = time.time()
        if not self.t_kaku:                     # 1 回目は、始めて 1 分後に残す
            self.t_kaku = now - 540
        elif now - self.t_kaku > 600:
            self.nokosu()
            self.t_kaku = now

    def isogu(self, s: Seki, byou: float = 20) -> None:
        """文を送った席だけを、見回りを待たずに続けて読む。動き出したことが、すぐ画面に出る"""
        mou = s.isogi > time.time()
        s.isogi = time.time() + byou
        if not mou:
            threading.Thread(target=self._isogu, args=(s,), daemon=True).start()

    def _isogu(self, s: Seki) -> None:
        while time.time() < s.isogi:
            x = self.seki.get(s.sid) or s        # 初めの記録ができると、席は作り直される
            try:
                if x.k and (x.k.jikan_machi or x.k.path.stat().st_size != x.k.off):
                    self.hitotsu(x)
            except Exception as e:              # noqa: BLE001  読み損ねても、見回りが読む
                self.sokoneta(f"セッション {s.id}", e)
            time.sleep(.5 if x.gata.get("st") == "ugo" else .15)

    def hitotsu(self, s: Seki) -> None:
        with s.yomi_jou:
            self._hitotsu(s)

    def _hitotsu(self, s: Seki) -> None:
        """席 1 つの記録の続きを読み、画面に渡す中身を作り直す"""
        if s.k and s.id in self.z:
            self.oitsuku(s.id, self.z[s.id], s.k)
        elif s.k:
            self.oitsuku(s.id, s.kari, s.k)
        mita = self.mita.get(s.id)
        r = self.gata(s)
        m = json.dumps({**r, "ob": len(r.get("ob") or [])}, ensure_ascii=False)
        if m != s.moto:
            with self.jou:
                if self.mita.get(s.id) != mita:      # 作っている間に「読んだ」が押された。次の回で作り直す
                    return
                self.ver += 1
                s.gata, s.moto, s.ver = r, m, self.ver
            for y in (r.get("sa") or [])[:3]:   # 触っている物の絵は、画面が取りに来る前に作っておく
                if Path(KO.FAIRU.get(y[0], "")).suffix.lower() in E_NI_NARU:
                    ME.ookii(y[0])

    def sokoneta(self, na: str, e: Exception, *, ichido: bool = False) -> None:
        """一覧では同じ席・同じ文につき 1 回だけ。それ以外は従来どおり 10 分ごと"""
        w = f"{type(e).__name__} {e}"
        key = (na, w) if ichido else na
        mae = self.sokone.get(key)
        if not mae or (not ichido and (mae[0] != w or time.time() - mae[1] > 600)):
            self.sokone[key] = (w, time.time())
            print("読み損ね", na, w, *(f"{Path(x.filename).name}:{x.lineno}" for x in traceback.extract_tb(e.__traceback__)[-4:]), flush=True)

    def tsunagu_gamen(self) -> None:
        """1 秒に 1 席ずつ、席の画面を読む。間が空くと、mycmux が作る画面が途切れて、押しても届かなくなる (okuri.gamen_yomu)"""
        if self.cli and self.jun:
            self.ban = (self.ban + 1) % len(self.jun)
            if (s := self.seki.get(self.jun[self.ban])) and s.ai in OK.TE:
                try:
                    OK.TE[s.ai](self.b, self.cli, s.g["session_id"]).ran()      # 空の欄に出ている案内の字も、ここで控わる
                except (RuntimeError, OK.Kotowari):
                    pass

    def mawaru(self) -> None:
        while not self.tomare.is_set():
            t = time.time()
            try:
                self.mawasu()
                self.tsunagu_gamen()
            except Exception as e:              # noqa: BLE001  1 回の読み損ねで、止まらない
                self.sokoneta("全体", e)
            self.tomare.wait(max(.2, 1 - (time.time() - t)))
        self.nokosu()

    ban = 0                                     # 次に画面を読む席の順番
    tabu: list[dict[str, Any]] = []             # mycmux のタブの全部。mycmux を起動してから、まだ開いていない物も入る
    iru: Callable[[], bool] = staticmethod(lambda: True)      # mycmux が動いているか。kinou_tsunagu.py が、調べる関数を入れる
    noko: Any = None                            # 閉じた会話の質問 (noko.py)。haishin.py が、mycmux のセッションの分だけに入れる
    yomudake = False                            # 検査用のサーバーは、読むだけで記録を書かない (本番と同じファイルなので)

    def nokosu(self) -> None:
        if self.yomudake:
            return
        with self.jou:
            z, f = dict(self.z), dict(KO.FAIRU)
        KU.kaku(z, KU.KURA)
        KU.kaku(f, KU.FAIRU)

    # ---------- 画面へ ----------
    def nemuri(self) -> list[dict[str, Any]]:
        """mycmux が AI を終わらせた席のうち、読んでいない報告か質問がある物を、画面に渡す形にする。ne = 1。
        休止は、待っている間のメモリを空けるための物なので、答えていない質問まで「要確認」から消さない"""
        r: list[dict[str, Any]] = []
        for i, x in self.nemu.items():
            z = self.z.get(i)
            if self.noko and self.noko.toi(i):      # 選択肢つきの質問が開いたまま終わった席。報告としてでなく、質問として noko.py が出す
                continue
            if not z or not z["rep"] or z["say"] and z["say"][-1][0] > z["rep"][-1][0]:      # 返事の無いまま終わった席は、報告ではない
                continue
            saigo = z["rep"][-1]
            at = round(saigo[0] * 60 + KU.BASE)
            mita = self.mita.get(i, 0) >= at
            if mita and i not in self.nemu_deta:
                continue
            self.nemu_deta.add(i)
            bun = next((y[1] for y in reversed(z["rep"]) if len(y) < 3), "")
            kire = saigo[1] if len(saigo) > 2 else ""
            toi = "" if kire or not bun else KO.toi_wo_sagasu(bun)
            mo = z.get("model", "")
            r.append({"id": i, "ne": 1, "ai": z.get("ai") or "Claude", "mo": MO.na(mo, z.get("ai") or ""), "ef": z.get("effort", ""), "mid": mo, "t": z.get("t") or "名前の無い会話", "g": z.get("g") or "", "ws": (x.get("workspace") or {}).get("name") or "",
                      "st": "kire" if kire else "mon" if toi else "hou", "w": "", "kan": False, "k": "", "h": at, "s": at, "hai": [], "ag": [], "hc": [], "sa": [], "te": [], "ob": [], "dan": [],
                      "at": at, "q": kire or KO.fuseru(toi), "mita": mita, "fs": fairu_wo_hirou(bun)})
        return r

    def nemu_tasu(self, o: dict[str, Any]) -> None:
        """画面への答え (api/ima) に、休止した席を足す。一覧が変わらない回は足さない"""
        if "jun" not in o:
            return
        with self.jou:
            l = [z for z in self.nemuri() if z["id"] not in o["jun"]]
        o["jun"] = [*o["jun"], *(z["id"] for z in l)]
        o["seki"] = [*(o.get("seki") or []), *l]

    def kaiwa(self, i: str) -> dict[str, Any]:
        """会話 1 本 (返事の全文は抜く)"""
        z = self.z[i]
        r = {"id": i, "g": z["g"], "t": z["t"], "ai": z.get("ai") or "Claude", "mo": MO.na(z.get("model", ""), z.get("ai") or ""), "ef": z.get("effort", ""), "mid": z.get("model", ""), "say": z["say"], **KU.kizami(z)}
        if z.get("ko"):                         # 質問に答えて決めたこと
            r["kota"] = z["ko"]
        if i in self.tanomi:
            r["ko"] = 1
        return r

    def yomi(self, i: str, t: float) -> None:
        """その席の報告を読んだ、と残す。画面に渡す中身にもすぐ反映する。見回りを待つと、「元に戻す」のあとに、戻す前の様子が遅れて届く"""
        with self.jou:
            self.mita[i] = t
            self.ver += 1
            for s in self.seki.values():
                if s.id == i and "at" in s.gata:
                    s.gata, s.ver = {**s.gata, "mita": t >= s.gata["at"]}, self.ver
        if not self.yomudake:
            KU.kaku(self.mita, MITA)

    def ima(self, v: int) -> dict[str, Any]:
        """版 v より後に変わった物"""
        with self.jou:
            if v == self.ver:
                return {"v": self.ver, "now": time.time()}
            r: dict[str, Any] = {"v": self.ver, "now": time.time(), "jun": [self.seki[s].id for s in self.jun], "seki": [s.gata for s in self.seki.values() if s.gata and s.ver > v]}
            if self.aya:
                r["aya"] = self.aya
            r["kaiwa"] = [self.kaiwa(i) for i, n in self.kver.items() if n > v]
            if self.noko and (self.noko.ver > v or not v):
                r["noko"] = self.noko.l
            r["rep"] = {i: [n0, self.z[i]["rep"][n0:]] + ([1] if teisei and teisei > v else [])
                        for i, (n, n0, teisei) in self.rver.items() if n > v}
            return r
