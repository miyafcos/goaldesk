"""画面で書いた言葉を、本物の席に届ける。届いたか分からないときも、送り直さない。

okuru    席に言葉を届ける (作業中の席にも届く)
kotaeru  席が開いている質問に、番号か言葉で答える
tomeru   席の作業を止める
kaeru    動いている席・止まっている席の、モデルと effort をその席だけ替える
tanomu   新しい席を始める・閉じた会話を開き直す。専用のワークスペースの裏で始め、いま見ている画面は変えない
gamen    席の画面をそのまま渡す。kagi はその画面にキーを 1 つ送る (確認や一覧が開いたときのため)
meirei   席のコマンド (/compact など) を 1 つ打つ
nazukeru 席と会話の名前を変える
tojiru   席を閉じる。会話はログに残り、続きから開ける
送る・答える・替える手順は okuri.py。Claude の質問だけは、mycmux-bridge の手順で答える。
okuranai=True のときは mycmux に何も送らず、届いたことにする (検査用)
"""
from __future__ import annotations

import contextlib
import html
import json
import re
import sys
import threading
import time
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any

import dougu as DO
import kitei as KT
import kotoba as KO
import kura as KU
import moderu as MO
import nyuuryoku as NY
import okuri as OK
import seki_kagi as SG
import ugoku_seki as US
import yomu as Y
import yomu_hoka as YH

WS = "画面から頼んだ仕事"
HOME = str(Path.home()).replace("\\", "/")
FUTATSU = "同じ会話のタブが 2 つ開いていて、どちらに渡すか決められない。mycmux で片方を閉じると、ここから使える"
OKIRU = 25                                       # 休止したタブが起動し始めるのを待つ秒数
KIRETA = "mycmux につながっていない"
YOMENAI = "ターミナルを読めなかった"
MADA = "会話は開き直したが、まだ読み込み終わっていない"
UGOITERU = "同じ会話が mycmux の別のタブでまだ動いているので、2 つ目を開かなかった"
AITE = re.compile(r'AGENT_SESSION_ALREADY_RUNNING:.*"ownerSessionId"\s*:\s*"([^"]+)"')      # 続きを開くのを mycmux が断ったときの、動いているタブの番号。断られたタブは mycmux が片付けるので、やり直しても増えない
MATA = {UGOITERU: (120, "同じ会話の前のタブを待っている"), KIRETA: (120, "mycmux につながるのを待っている"), YOMENAI: (120, "ターミナルを読めるのを待っている"), "セッションの様子を読み取れなかった": (120, "ターミナルを読めるのを待っている"), "セッションに書き込めなかった": (120, "ターミナルに書き込めるのを待っている"),
        OK.HAIRANAI: (120, "ターミナルに書き込めるのを待っている"), "ターミナルの画面が変わった": (120, "ターミナルに書き込めるのを待っている"), "セッションに入力欄が出ていない": (20, "入力欄が出るのを待っている"),
        OK.TOCHUU: (120, "ターミナルを読めるのを待っている"), OK.SEMAI: (120, "列の幅が狭すぎる。mycmux でこのセッションを開いて広げると届く"), OK.ZURE: (120, "mycmux の画面が新しくなるのを待っている"), OK.HIRAITERU: (45, "確認が閉じるのを待っている"), OK.HIRAITA: (45, "確認が閉じるのを待っている"), MADA: (150, "会話の読み込みを待っている"), "会話は開き直したが、入力欄が": (150, "会話の読み込みを待っている")}      # 文が何も渡っていない、一時的な失敗。理由の頭 → (はじめに送ってから、自動でやり直してよい秒, その間に出す言葉)
TOJITA = "この質問は、もう閉じている"
WAKE = {"stale_target": "セッションの様子が変わったので、送らなかった", "prompt_changed": "送る直前にターミナルの画面が変わったので、送らなかった", "draft_not_observed": "セッションの入力欄に文が入らなかったので、送らなかった",
        "screen_changed_ambiguously": "セッションの入力欄を確かめられなかったので、送らなかった", "write_failed": "セッションに書き込めなかった", "residue_remains": "文がセッションの入力欄に残ったままになっている", "verification_unavailable": "届いたかを確かめられなかった"}


def yobi(w: str) -> str:
    """会話の記録に残った、skill を呼んだ言葉を、送ったときの字に戻す。ほかの言葉は、そのまま"""
    m = Y.YOBI.search(w)
    return f"/{m[1]} {html.unescape(m[2] or '')}" if m else w


def kotae_bun(q: list[dict[str, Any]], k: list[list[Any]]) -> str:
    """質問への答えを、文にする。質問を出したプロセスが終わると、質問の欄が閉じるため。k = [[何問目, 選んだ番号 (1 から) の並びか、書いた言葉], …]。番号が選択肢に無ければ空"""
    r = []
    for n, v in k:
        o = q[int(n)].get("options") or []
        if not isinstance(v, str) and not (v and all(1 <= int(y) <= len(o) for y in v)):
            return ""
        r.append(f"{q[int(n)].get('question') or ''}\n→ " + (v if isinstance(v, str) else "、".join(str(o[int(y) - 1]["label"]) for y in v)))
    return "質問への答え:\n" + "\n".join(r)


class Todokeru:
    def __init__(self, genba: US.Genba, okuranai: bool = False) -> None:
        self.gb, self.okuranai = genba, okuranai
        self.jou: dict[str, threading.Lock] = {}
        self.jou1 = threading.Lock()                 # 席を開くのは 1 つずつ
        self.jou2 = threading.Lock()                 # つなぎ直すのは 1 つずつ
        self.kg = SG.Kagi()
        self.hiraki: dict[str, tuple[str, float, set[str], str]] = {}      # 会話 → 続きのために開いた (席の番号, 時刻, 開く前にあった席, 名前)。番号が "" なら、開いたかが分からない
        self.kaki: dict[str, str] = {}               # 席 → 質問の欄に最後に打った言葉。途中で断られて残っていたら、次に答えるときに消す
        self.okutta: dict[str, list[tuple[str, float, int]]] = {}      # 席 → 最近送った文 [(空白を詰めた文, 時刻, そのときの会話の記録の長さ)]
        self.nokoshi: dict[str, list[Any]] = {}      # 席 → [モデル, effort, 替えた時刻]。会話の記録に出るまでの間、画面に出す
        self.kitei = KT.Modoshi(KU.DATA / "kitei.json") if not okuranai else None
        genba.tanomi = KU.tanomi()
        genba.kaeta = self.nokoshi

    def _tsunagi(self, mae: Any = None) -> tuple[Any, Any] | None:
        """いまのつながり (b, cli)。切れていれば、1 回だけつなぎ直して、返事が来るかを見る。つながらなければ None。mae = 失敗したときに使っていたつながり (それがまだ使われていれば、つなぎ直す)。
        外のターミナル (kinou/soto.py) は、b と cli が同じ物で、mycmux ではないので、つなぎ直さずにそのまま使う"""
        g = self.gb
        with self.jou2:
            b, c = g.b, g.cli
            if hasattr(c, "_status_entry"):      # 外のターミナル。一覧を取り損ねた間だけ b が空になることがあるので、cli で見分ける
                return c, c
            if b and c and b is not mae:
                return b, c
            try:
                b, c = US.tsunagu()
                b.list_tabs()
            except Exception:                   # noqa: BLE001  mycmux が止まっているか、返事をしない
                return None
            g.cli, g.b = c, b
            return b, c

    def _yomi(self, f: Any) -> Any:
        """mycmux から読む。つながりの失敗なら、つなぎ直して 1 回だけ読み直す。読むだけの物に使う"""
        b = self.gb.b
        try:
            return f()
        except RuntimeError as e:
            if not OK.kireta(e) or not self._tsunagi(b):
                raise
            return f()

    def _seki(self, i: str) -> US.Seki | None:
        return next((s for s in self.gb.seki.values() if s.id == i), None)

    def futatsu(self, i: str) -> bool:
        """同じ会話のタブが 2 つ以上開いていて、どちらに渡すか決められない"""
        s = self._seki(i)
        return bool(s and s.kazu > 1)

    def _hitotsu(self, i: str) -> threading.Lock:
        return self.jou.setdefault(i, threading.Lock())

    def _kekka(self, r: dict[str, Any]) -> dict[str, Any]:
        k = r.get("result") or ""
        if k == "observed_delivered":
            return {"ok": True, "w": "セッションに届いた"}
        return {"ok": False, "wakaranai": int(bool(r.get("enter_sent"))), "w": WAKE.get(k, "届いたかを確かめられなかった"), "aya": str(r.get("detail") or "")[:200]}

    def _kiroku(self, s: US.Seki, off: int, moji: list[str], byou: float = 12) -> bytes:
        """会話の記録の off から後ろに、moji が全部入った行が出るまで待って、その行を返す"""
        if not s.k:
            return b""
        h, t = [json.dumps(w, ensure_ascii=False)[1:-1].encode() for w in moji], time.time()
        while time.time() - t < byou:
            with open(s.k.path, "rb") as f:
                f.seek(off)
                for ln in f:
                    if all(x in ln for x in h):
                        return ln
            time.sleep(.4)
        return b""

    def _itta(self, s: US.Seki, bun: str, byou: float = 12) -> bool:
        """いま送った文が、会話の記録に、本人の言葉として入ったか。同じ文を続けて送っているときは、送った回数だけ入っていること"""
        w, t = OK.tsumeru(bun), time.time()
        l = [x for x in self.okutta.get(s.id, []) if x[0] == w]
        if not s.k or not l:
            return False
        _, kara, off = l[0]
        if not AS.claude_gata(s.ai):
            return bool(OK.matsu(lambda: s.k and sum(x["t"] > kara - 5 and OK.tsumeru(x["w"]) == w for x in s.k.say[-20:]) >= len(l), byou, .4))
        while time.time() - t < byou:
            n: dict[str, int] = {}               # 作業中に送った文は、列に入れた記録と、渡した記録の 2 つが残る。種類ごとに数える
            with open(s.k.path, "rb") as f:
                f.seek(off)
                for ln in f:
                    try:
                        o = json.loads(ln)
                    except ValueError:           # 書いている途中の行
                        continue
                    y = str(o.get("operation") or "") if o.get("type") == "queue-operation" else str(o.get("type"))
                    c = o.get("content") if o.get("type") == "queue-operation" else (o.get("message") or {}).get("content") if y == "user" else None
                    n[y] = n.get(y, 0) + any(OK.tsumeru(yobi(KO.HARI.sub(r"\1", x))) == w for x in ([c] if isinstance(c, str) else [z.get("text") or "" for z in c or [] if isinstance(z, dict)]))
            if max(n.values(), default=0) >= len(l):
                return True
            time.sleep(.4)
        return False

    def _te(self, s: US.Seki, tsu: tuple[Any, Any] | None = None) -> OK.Seki:
        """tsu = 使うつながり (b, cli)。渡すと、途中で別のスレッドが gb.b を空にしても続けられる"""
        t = OK.TE[s.ai](*(tsu or (self.gb.b, self.gb.cli)), s.g["session_id"])
        t.toi = lambda: s.ai != "Codex" and self._toi(s)      # Codex は、質問を出したまま作業を続けるので、その間も言葉を渡せる
        t.sunda = lambda a: s.k and s.k.sunda(a)
        t.onaji_k = lambda a: s.k and OK.matsu(lambda: s.k.off >= s.k.path.stat().st_size, 1.5) and s.k.onaji(a)      # 記録を終わりまで読んでから見る
        return t

    @staticmethod
    def _toi(s: US.Seki) -> bool:
        """会話の記録で、質問が開いているか。答えたばかりで、答えがまだ記録に出ていない物は数えない"""
        x = s.k.toi if s.k and s.k.toi_hiraki() else None
        return bool(x and not (x["id"] == s.kotaeta[0] and time.time() - s.kotaeta[1] < 40))

    def _mata(self, r: dict[str, Any], s: US.Seki | None = None) -> dict[str, Any]:
        """何も渡っていないと言える、一時的な失敗なら、自動でやり直してよい印を付ける (mitodoke.py がやり直す)。本人が押し直すのと同じことをするだけなので、2 回は渡らない。
        確認・質問で断られた物は、番号だけが残っているとき (画面に入力欄が出ていて、質問も開いていない) に限る"""
        x = next((x for w, x in MATA.items() if str(r.get("w")).startswith(w)), None)
        if r["ok"] or r.get("wakaranai") or r.get("ka") or not x:
            return r
        if s and str(r["w"]).startswith((OK.HIRAITERU, OK.HIRAITA)):
            try:
                if self._toi(s) or self._te(s).ran() is None:
                    return r
            except (RuntimeError, OK.Kotowari):
                return r
        return {**r, "mata": x[0], "matsu": x[1]}

    def _okuri(self, s: US.Seki, f: Any, dekita: str, yarinaosu: bool = False) -> dict[str, Any]:
        """okuri.py の手順を 1 つ流して、結果の文にする。yarinaosu = まだ字もキーも書いていない間につながりが切れたら、つなぎ直して 1 回だけやり直す"""
        with self._hitotsu(s.id):
            tsu = self._tsunagi()
            if not tsu:
                return {"ok": False, "w": KIRETA}
            t: OK.Seki | None = None
            try:
                t = self._te(s, tsu)
                try:
                    r = f(t)
                except RuntimeError as e:
                    if not yarinaosu or t.fureta or not OK.kireta(e):
                        raise
                    tsu = self._tsunagi(tsu[0])
                    if not tsu:
                        return {"ok": False, "w": KIRETA, "aya": str(e)[:200]}
                    t = self._te(s, tsu)
                    r = f(t)
                return {"ok": True, "w": dekita, **({"modoshi": KO.fuseru(r)} if isinstance(r, str) and r else {})}
            except OK.Kotowari as e:
                return {"ok": False, "wakaranai": int(e.wakaranai), "w": e.w.replace("{}", KO.kakikake(e.ka[0])) if e.ka else e.w, "aya": e.aya[:200], **({"ka": e.ka[1]} if e.ka else {})}
            except Exception as e:              # noqa: BLE001  送れなかった理由を画面に返す
                aya = f"{type(e).__name__} {e}"[:200]
                if not (t and t.fureta) and isinstance(e, RuntimeError):      # 読んでいる間の失敗。字もキーも、まだ 1 つも書いていない
                    return {"ok": False, "w": KIRETA if OK.kireta(e) else YOMENAI, "aya": aya}
                return {"ok": False, "wakaranai": 1, "w": "セッションを操作している途中で止まった", "aya": aya}

    def _watasu(self, s: US.Seki, t: OK.Seki, bun: str) -> None:
        """席に文を送る。Enter のあとが分からないときは、会話の記録で見る"""
        x = (OK.tsumeru(bun), time.time(), s.k.path.stat().st_size if s.k else 0)
        if AS.claude_gata(s.ai):                     # 見るのは入力欄だけなので、作業中や、会話を要点に縮めている間も届く (席が順に渡す)
            if t.aiteru():
                raise OK.Kotowari(OK.HIRAITERU)
            n, mae = OK.NOKORI.get(t.p, ("", set[int]()))
            han = t.yousu()["input_revision"] if mae else -1
            r = NY.ireru(t.b, t.c, t.p, ai=s.ai)
            if r and r.utta and han in mae and t.yousu()["input_revision"] == han + r.utta:      # 増えた数が、入力モードを替えるために自分で打った数と同じなら、本人は打っていない
                OK.NOKORI[t.p] = (n, mae | {han + r.utta})
        l = self.okutta[s.id] = [*(y for y in self.okutta.get(s.id, []) if x[1] - y[1] < 300), x]
        try:
            t.okuru(bun)
        except OK.Kotowari as e:
            if not e.wakaranai:
                l.remove(x)
                raise
            if not self._itta(s, bun):
                raise
        except RuntimeError:
            if not t.fureta:                     # まだ打っていない。やり直すときに 2 回と数えない
                l.remove(x)
            raise

    def okuru(self, i: str, bun: str, waza: str = "") -> dict[str, Any]:
        """waza = 使う skill の名前"""
        s, bun = self._seki(i), OK.totonoeru(bun)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if not bun and not waza:
            return {"ok": False, "w": "文が空"}
        if waza:
            bun = DO.tsukau(s.ai, waza, bun, False)
        elif n := DO.suteru(s.ai, bun):
            return {"ok": False, "w": f"「/{n}」のうしろに書いた文は、セッションに渡せない。文を消すと「/{n}」だけを送れる。頭の「/{n}」を消すと、文を送れる"}
        elif bun[:1] == "/" and not DO.wakaru(s.ai, bun, s.g.get("cwd") or ""):      # 知らないコマンドは、席が文ごと捨てる。ふつうの文として渡す
            bun = "／" + bun[1:] if s.ai == "Grok" else " " + bun
        if self.okuranai:
            return {"ok": True, "w": "セッションに届いた", "mane": 1}
        if i not in KU.HANASU and KO.dare(bun) == "you":
            KU.HANASU[i] = round(time.time())
            KU.nokosu(KU.HANASU, KU.HANASU_P)
        ato = s.ai == "Grok" and s.k and not s.k.owatta      # Grok だけは、作業の途中に言葉を渡せない
        self.gb.isogu(s)
        r = self._okuri(s, lambda t: self._watasu(s, t, bun), "いまの作業が終わると届く" if ato else "セッションに届いた", True)
        if r["ok"]:
            self.gb.isogu(s)
        return self._mata(r, s)

    def kotaeru(self, i: str, toi: str, kotae: list[list[Any]]) -> dict[str, Any]:
        """kotae = [[問いの番号, 選んだ番号 (1 から) の列 か 言葉], ...]"""
        r = self._kotaeru(i, toi, kotae)
        if r["ok"] and not self.okuranai and (s := self._seki(i)):
            s.kotaeta = (toi, time.time())
        return r

    def _kotaeru(self, i: str, toi: str, kotae: list[list[Any]]) -> dict[str, Any]:
        s = self._seki(i)
        if not s or not s.k or not s.k.toi or s.k.toi["id"] != toi:
            return {"ok": False, "w": TOJITA}
        q = s.k.toi["q"]
        if not s.k.toi_hiraki():
            w = kotae_bun(q, kotae)
            return self.okuru(i, w) if w else {"ok": False, "w": "選んだ番号が、選択肢に無い"}
        k: dict[str, Any] = {}
        for n, v in kotae:
            x = q[int(n)]
            if isinstance(v, str):
                k[x["question"]] = {"text": " ".join(v.split())}        # 席の質問の欄は 1 行だけ
            else:
                v = [int(y) for y in v]
                if not v or not all(1 <= y <= len(x["options"]) for y in v):
                    return {"ok": False, "w": "選んだ番号が、選択肢に無い"}
                k[x["question"]] = v if x.get("multiSelect") else v[0]
        if self.okuranai:
            return {"ok": True, "w": "セッションに届いた", "mane": 1}
        if not AS.claude_gata(s.ai):
            def suru(t: OK.Seki) -> None:
                k0 = s.k
                if not k0 or not k0.toi or k0.toi["id"] != toi or not self._toi(s):      # 順番を待つ間に、別の画面から答えた
                    raise OK.Kotowari(TOJITA)
                t.att, t.toi, t.toi_t = None, lambda: False, float(k0.toi.get("t") or 0)
                t.mada = lambda: bool(s.k and s.k.toi and s.k.toi["id"] == toi)
                t.kotaeru(q, {int(n): " ".join(v.split()) if isinstance(v, str) else [int(y) for y in v] for n, v in kotae}, k0.owatta)
                s.kotaeta = (toi, time.time())
            return self._okuri(s, suru, "セッションに届いた")
        with self._hitotsu(i):
            off, kv = s.k.path.stat().st_size, [y["text"] for y in k.values() if isinstance(y, dict)]
            go = [*kv, *(x["options"][y - 1]["label"] for x in q if not isinstance(v := k.get(x["question"], []), dict) for y in (v if isinstance(v, list) else [v]))]

            def haitta(byou: float, aya: str) -> dict[str, Any]:
                """答えは打った。会話の記録に、その答えで入ったか"""
                ln = self._kiroku(s, off, [toi, "tool_result"], byou)
                if ln and b'"is_error":true' not in ln and all(json.dumps(y, ensure_ascii=False)[1:-1].encode() in ln for y in go):
                    return {"ok": True, "w": "セッションに届いた"}
                return {"ok": False, "wakaranai": 1, "w": "セッションでは、違う答えになっている" if ln else "届いたかを確かめられなかった", "aya": aya[:200]}
            if len(q) > 1:
                self._kawaru_mae(s)
            for kai in range(3):
                try:
                    n = self._nerai(s, toi)
                    if not n:
                        return haitta(3, "") if kai else {"ok": False, "w": TOJITA}
                    return self._kekka(self.gb.b.answer_ask(s.g["session_id"], k, expected_target=n))
                except Exception as e:          # noqa: BLE001
                    dan, x = getattr(e, "ask_stage", "none"), e
                mae, self.kaki[i] = self.kaki.get(i, ""), kv[0] if kv else ""
                if dan in ("submit", "unknown"):
                    return haitta(12, str(x))
                nagai = "does not fit" in str(x) or "1 to 1000" in str(x)
                if nagai or kai == 2 or dan == "next" or len(q) > 1 and dan != "none":
                    break
                with contextlib.suppress(Exception):      # 何も答えていない。途中まで進んだ分を戻して、やり直す。戻さないと、次からも「欄がもう開いている」と断られる
                    t = self._te(s)
                    t.att = None
                    t.toi_modosu(len(q[0]["options"]), self.kaki[i], mae)      # type: ignore[attr-defined]
                time.sleep(1)
            if len(q) > 1 and not nagai and (dan != "none" or "already answered" in str(x) or "do not match" in str(x)):
                return {"ok": False, "w": "途中の質問まで答えが入っている。残りは「ターミナル」で答える", "aya": str(x)[:200]}
            return {"ok": False, "w": "長くて、セッションの質問の欄に入らない。短くするか、選択肢で答える" if nagai else WAKE.get(getattr(x, "kind", ""), "セッションに答えられなかった"), "aya": str(x)[:200]}

    def _kawaru_mae(self, s: US.Seki) -> None:
        """Claude は、質問を開いて 6 秒たっても答えが無いと、番号だけを付け替える。続けて答えている途中で替わると、残りに答えられなくなるので、替わり終わるまで待つ"""
        def ima() -> tuple[str, float]:
            a = self.gb.b._status_entry(s.g["session_id"])["view"].get("attention") or {}
            return str(a.get("attention_id")), (a.get("state_since") or 0) / 1000
        n, a = ima()
        if a - float(s.k.toi.get("t") or 0) < 4 and 5.2 < time.time() - a < 8:      # type: ignore[union-attr]
            OK.matsu(lambda: ima()[0] != n or time.time() - a > 8, 3, .1)

    def _nerai(self, s: US.Seki, toi: str) -> dict[str, Any] | None:
        """答える質問を 1 つに決める情報。会話の記録で開いたままの質問が、画面で見た物と同じときだけ返す"""
        b, p = self.gb.b, s.g["session_id"]
        r = sys.modules["mycmux_bridge"]._support.read_ask_transcript(str(s.k.path))
        if r.get("state") != "pending" or r.get("id") != toi:
            return None
        st = b._status_entry(p)
        v, a = st["view"], st["view"]["attention"]
        return {"tab_id": b._exact_registry_entry(p)["tab_id"], "epoch": v["session_epoch"], "attention_id": a["attention_id"], "input_revision": st["input_revision"], "sources": a.get("sources"),
                "questions": r["questions"], "transcript": str(s.k.path), "tool_id": toi}

    def tomeru(self, i: str) -> dict[str, Any]:
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if self.okuranai:
            return {"ok": True, "w": "止めた", "mane": 1}
        if not AS.claude_gata(s.ai):
            r = self._okuri(s, lambda t: t.tomeru(), "止めた")
            if r["ok"] and s.k and not s.k.owatta:      # 止めたことが記録に残らない AI がある
                s.k.owaru(time.time(), tometa=True)     # type: ignore[attr-defined]
            return r
        with self._hitotsu(i):
            b, c, p = self.gb.b, self.gb.cli, s.g["session_id"]
            try:
                if self._te(s).aiteru():        # Esc が、確認や質問の答えになる
                    return {"ok": False, "w": OK.MATTERU}
                off, x = s.k.path.stat().st_size if s.k else 0, NY.yomu(b, c, p)
                def modotta() -> str:           # 返事を始める前に止めると、記録は残らず、送った文が空だった欄に戻る。戻った文を返す
                    y = NY.yomu(b, c, p) if x and not x.w else None
                    w = "".join(y.w.split()) if y else ""
                    return y.w if y and w and (w in "".join(self._saigo(s).split()) or "[Pastedtext" in w) else ""
                ok = NY.esc(b, p)
                if ok and x and x.ins:          # 1 回目の Esc は、入力モードの切り替えに使われる
                    NY.matsu(lambda: (y := NY.yomu(b, c, p)) and not y.ins, 3)
                    if s.k and not self._kiroku(s, off, ["[Request interrupted"], .6) and not s.k.owatta and not modotta():
                        ok = NY.esc(b, p)
                w = NY.matsu(lambda: self._kiroku(s, off, ["[Request interrupted"], .1) or modotta(), 10) if s.k else ""
                if s.k and isinstance(w, str) and w:
                    s.k.owatta, s.k.tometa, s.k.toi = True, True, None
                    te = self._te(s)
                    te.arau(te.kaki()[1], lambda: NY.ireru(b, c, p, te.uchi, ai=s.ai))
                    return {"ok": True, "w": "止めた"}
                if s.k and not w:
                    return {"ok": s.k.owatta, "w": "ちょうど終わった所だった" if s.k.owatta else "セッションが止まらなかった"}
                x = NY.ireru(b, c, p, ai=s.ai)
                if x and x.w and s.k and "".join(x.w.split()) == "".join(self._saigo(s).split()):      # 取り消した言葉が欄に戻る。ログに残っているので消す
                    self._te(s).kesu(x.w)
                return {"ok": ok, "w": "止めた"}
            except Exception as e:              # noqa: BLE001
                return {"ok": False, "w": "止められなかった", "aya": str(e)[:200]}

    def arau(self, i: str, mi: str) -> dict[str, Any]:
        """席の入力欄の書きかけを消す。mi = 本人が見て「消す」を押した書きかけの印"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if self.okuranai:
            return {"ok": True, "w": "書きかけを消した", "mane": 1}
        return self._okuri(s, lambda t: t.arau(mi, lambda: AS.claude_gata(s.ai) and NY.ireru(t.b, t.c, t.p, t.uchi, ai=s.ai)), "書きかけを消した")

    def kaeru(self, i: str, mo: str, ef: str) -> dict[str, Any]:
        """席のモデルと effort を替える。既定の設定がつられて変わったら、kitei.py が元の値へ戻す"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        x = MO.tadashii(s.ai, mo, ef)
        if not x:
            return {"ok": False, "w": "モデルか effort が一覧に無い"}
        ugoku = bool(s.k and not s.k.owatta)
        dekita = f"{x[1]}{'・' + ef if ef else ''} に替えた" + ("。次の番から変わる" if ugoku and s.ai != "Codex" else "")
        if self.okuranai:
            self.nokoshi[i] = [mo, ef, time.time()]
            return {"ok": True, "w": dekita, "mane": 1}
        assert self.kitei
        self.kitei.erabu(s.ai, mo, x[1], ef)

        def suru(t: OK.Seki) -> None:
            if AS.claude_gata(s.ai):                # 文字を入れられるモードにしてから
                NY.ireru(t.b, t.c, t.p, ai=s.ai)
            t.kaeru(mo, x[1], ef)
        r = self._okuri(s, suru, dekita)
        if r["ok"]:
            self.nokoshi[i] = [mo, ef, time.time()]
        return r

    def gamen(self, i: str) -> dict[str, Any] | None:
        """席の画面。l = [列, 字, 色, 太字, 1 字が何列分か] の並びの行。mi・mo = 画面の印 (キーを送るときに、見ていた画面と同じかを確かめる)。ka = 入力欄の書きかけ"""
        s = self._seki(i)
        if not s or not self.gb.cli:
            return None
        t = self._te(s)
        try:
            mi, mo, ka = self.kg.shirushi(i, t, t.yousu())
        except OK.Kotowari:
            return None
        g = t.nama
        l = [[[y[0], KO.himitsu(y[2]), (y[3] or "") if len(y) > 3 else "", int(bool(len(y) > 5 and y[5] & 1)), y[1]] for y in x if y[2].strip()] for x in g["lines"]]
        while l and not l[-1]:
            l.pop()
        return {"l": l, "w": g["cols"], "t": round(time.time()), "mi": mi, "mo": mo, "ka": KO.kakikake(ka) if ka else ""}

    def kagi(self, i: str, k: str, mi: str, mo: str = "") -> dict[str, Any]:
        """席の画面にキーを 1 つ送る。確認や一覧の行を選ぶための物だけ。mi・mo = 本人が見ていた画面の印。押す直前の様子と違えば、押さない (seki_kagi.py)"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if k not in SG.KEY | SG.MOJI:
            return {"ok": False, "w": "送れないキー"}
        if self.okuranai:
            return {"ok": True, "w": "押した", "mane": 1}
        r = self._okuri(s, lambda t: self.kg.osu(i, t, k, mi, mo), "押した")
        return {**r, "g": self.gamen(i)}

    def meirei(self, i: str, w: str) -> dict[str, Any]:
        """席のコマンドを 1 つ打つ。開いた画面は、席の画面で見て操作する"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        n, _, bun = " ".join(w.split()).partition(" ")
        if n not in {x[0] for x in DO.COMMAND[s.ai]}:
            return {"ok": False, "w": "このコマンドは、この画面からは使えない"}
        if self.okuranai:
            return {"ok": True, "w": "セッションに届いた", "mane": 1}

        def utsu(t: OK.Seki) -> None:
            if AS.claude_gata(s.ai):
                NY.ireru(t.b, t.c, t.p, ai=s.ai)
            t.meirei(f"/{n} {bun}".strip())
        return self._okuri(s, utsu, "セッションに届いた")

    def nazukeru(self, i: str, na: str) -> dict[str, Any]:
        """会話の名前を変える。席が開いていれば、mycmux のタブの名前も同じにする"""
        na, z = " ".join(na.split())[:60], self.gb.z.get(i)
        s = self._seki(i)
        if not na or not (z or s):
            return {"ok": False, "w": "名前が空" if not na else "この会話は見つからない"}
        if self.okuranai:
            return {"ok": True, "w": "名前を変えた", "mane": 1}
        KU.NAMAE[i] = na
        KU.nokosu(KU.NAMAE, KU.NAMAE_P)
        with self.gb.jou:
            for y in (z, s.kari if s else None):
                if y:
                    y["t"] = na
            self.gb.ver += 1
            self.gb.kver[i] = self.gb.ver
        if s and self.gb.cli:
            try:
                self.gb.cli.send_request("pane.rename_tab", {"sessionId": s.g["session_id"], "label": na})
            except Exception as e:              # noqa: BLE001  この画面の名前は変わっている
                return {"ok": True, "w": "名前を変えた。mycmux のタブの名前は変えられなかった", "aya": str(e)[:200]}
        return {"ok": True, "w": "名前を変えた"}

    def tojiru(self, i: str) -> dict[str, Any]:
        if self.okuranai:
            return {"ok": True, "w": "セッションを閉じた", "mane": 1}
        s = self._seki(i)
        if not (pty := s.g["session_id"] if s else str((self.gb.nemu.get(i) or {}).get("session_id") or "")):      # 休止した席は、残っているタブを閉じる
            return {"ok": True, "w": "もう閉じている"}
        with self._hitotsu(i):
            return self._tojiru(pty)

    def _tojiru(self, pty: str) -> dict[str, Any]:
        aya = ""
        for _ in range(6):                      # ほかの席を開け閉めしている間は、断られる
            try:
                r = self.gb.cli.send_request("pane.close_tab", {"sessionId": pty})
                if r and r.get("closed") is False:      # mycmux が確認を出した。まだ閉じていない
                    aya = str(r.get("effect"))
                    break
                self.gb.nuku(pty)
                return {"ok": True, "w": "セッションを閉じた"}
            except Exception as e:              # noqa: BLE001
                aya = str(e)[:200]
                if "busy" not in aya:
                    break
                time.sleep(.7)
        return {"ok": False, "w": "mycmux が、セッションを閉じるのを断った", "aya": aya}

    def _saigo(self, s: US.Seki) -> str:
        """その席に最後に言った言葉"""
        l = (self.gb.z.get(s.id) or {}).get("say") or []
        return str(l[-1][1]) if l else ""

    def _heya(self) -> str:
        """この画面から頼んだ席を置くワークスペースの、席 1 つの番号 (新しい席を、その裏に開く)"""
        c = self.gb.cli
        w = next((x for x in self._yomi(lambda: c.send_request("workspace.list", {}))["workspaces"] if x["name"].startswith(WS)), None)
        if w:
            for p in self._yomi(lambda: c.send_request("pane.list", {"workspaceId": w["id"]}))["panes"]:
                for t in [p, *(p.get("tabs") or [])]:
                    if t.get("sessionId"):
                        return str(t["sessionId"])
        r = c.send_request("workspace.new", {"name": WS, "cwd": HOME, "gridTemplateId": "1x1"})
        return str(r["panes"][0]["sessionId"])

    def tanomu(self, bun: str, g: str = "", na: str = "", ai: str = "Claude", mo: str = "", ef: str = "", tsuzuki: str = "", waza: str = "", gna: str = "", hen: tuple[str, dict[str, str]] | None = None, cwd: str = "", oya: list[str] | None = None) -> dict[str, Any]:
        """新しい席を始める。tsuzuki = 会話の番号 なら、閉じた会話を開き直して、その続きとして渡す。waza = 使う skill。gna = 選んだゴールの名前。
        hen = (編成のファイルを読ませる文, 一緒に使う AI を伝える mycmux の引数)。oya = [席の番号, 会話の番号]。セッションの中の AI が頼んだとき (kinou/ai_seki.py)"""
        if not tsuzuki:
            return self._tanomu(bun, g, na, ai, mo, ef, "", waza, gna, hen, cwd, oya)
        with self._hitotsu("tsuzuki " + tsuzuki):      # 同じ会話へ続けて 2 つ頼まれたら、2 つ目は 1 つ目が開いた席に渡す
            return self._tanomu(bun, g, na, ai, mo, ef, tsuzuki, waza)

    def _tanomu(self, bun: str, g: str, na: str, ai: str, mo: str, ef: str, tsuzuki: str, waza: str, gna: str = "", hen: tuple[str, dict[str, str]] | None = None, cwd: str = "", oya: list[str] | None = None) -> dict[str, Any]:
        bun, z = bun.strip(), self.gb.z.get(tsuzuki) if tsuzuki else None
        if not bun and not waza:
            return {"ok": False, "w": "文が空"}
        if z and self._seki(tsuzuki):            # もう開いている。2 つ目の席を開かない
            if self.futatsu(tsuzuki):
                return {"ok": False, "w": FUTATSU}
            if mo and time.time() - self.hiraki.get(tsuzuki, ("", 0.0))[1] < 300 and (x := self._kaete(tsuzuki, z.get("ai") or "Claude", mo, ef, z)):      # 開き直してすぐのやり直し。選び直したモデルに、まだ替えていない
                return x
            return {**self.okuru(tsuzuki, bun, waza), "id": tsuzuki}
        moto = f"/{waza} {bun}".strip() if waza else bun
        if waza and not z:
            bun = DO.tsukau(ai, waza, bun, True)
        if not z and (gna := " ".join(gna.split())[:80]):      # 書いた文だけでは、どの案件・どのアプリの話かが AI に伝わらない
            bun += f"\n\n(この頼みは GoalDesk の画面で、ゴール「{gna}」を選んで書かれた)"
        if hen:
            bun += "\n\n" + hen[0]
        if tsuzuki and not z:
            return {"ok": False, "w": "この会話は見つからない"}
        ai = (z.get("ai") or "Claude") if z else ai
        if ai == AS.CC and not z:
            mo = mo or str(MO.ichiran().get(ai, {}).get("mo0") or "")
            ef = ef or "xhigh"
            if not mo:
                return {"ok": False, "w": "claude-codex のモデルの一覧を読めない"}
        x = MO.tadashii(ai, mo, ef) if mo else None
        if ai not in OK.TE or (mo and not x):
            return {"ok": False, "w": "モデルか effort が一覧に無い"}
        if self.okuranai:
            return {"ok": True, "w": "始めた", "id": "", "mane": 1}
        if not self._tsunagi():
            return self._mata({"ok": False, "w": KIRETA})
        t0, fu, mae, tanonda = time.time(), "", None, False      # tanonda = 席を開くことを、もう mycmux に頼んだ
        assert self.kitei
        m0 = mo or str((z or {}).get("model") or "")      # 開くときの引数でも、既定が変わる物がある
        self.kitei.erabu(ai, m0, x[1] if x else MO.na(m0), ef or str((z or {}).get("effort") or ""))
        with self.jou1:
            try:
                l = self._yomi(self.gb.narabe)
                c = self.gb.cli
                mae, aru = {y["session_id"] for y in l}, self._mou(l, z["sid"], tsuzuki) if z else []
                if len(aru) > 1:
                    return {"ok": False, "w": FUTATSU}
                pty = self._okosu(aru[0]) if aru else ""
                if not pty:
                    a: dict[str, Any] = {"anchorSessionId": self._heya(), "cwd": (z or {}).get("cwd") or cwd or HOME, "activate": False, "label": na[:40]}
                    if z and ai == "agy":       # agy だけは、mycmux の続きから開く機能が使えない
                        a["commandArgv"] = ["agy", "--conversation", z["sid"], *(["--model", MO.kidou(ai, mo, ef)["model"]] if mo else [])]
                    elif z:
                        a.update(target=ai.lower(), resumeSessionId=z["sid"])
                    else:
                        fu = str(c.write_prompt(bun))
                        a.update(target=ai.lower(), promptFile=fu, **MO.kidou(ai, mo, ef))
                    tanonda = True
                    try:
                        x2 = c.send_request("pane.spawn_tab", {**a, **(hen[1] if hen else {})})
                    except Exception as e:      # noqa: BLE001
                        if not hen or not re.search(r"Unknown .*model", str(e)):
                            raise
                        x2 = c.send_request("pane.spawn_tab", {**a, "collab": hen[1].get("collab", "none")})      # mycmux の知らない新しいモデル。開く前に断られる。使うモデルは、編成のファイルに書いてある
                    pty = str(x2.get("sessionId") or "")
            except Exception as e:              # noqa: BLE001
                if isinstance(e, RuntimeError) and (OK.kireta(e) and not OK.fumei(e) or not tanonda and (OK.kireta(e) or "Terminal IPC timed out" in str(e))):      # つながらなかったか、まだ何も頼んでいない
                    return self._mata({"ok": False, "w": KIRETA, "aya": str(e)[:300]})
                if z and mae is not None and (y := AITE.search(str(e))):      # 閉じたタブが終わりきっていないか、開いたばかりで会話の番号がまだ付いていない。後のほうなら、やり直すときに、そのタブへ渡す
                    self.hiraki[tsuzuki] = (y[1], time.time(), mae, na[:40])
                    return self._mata({"ok": False, "w": UGOITERU, "aya": str(e)[:300]})
                fumei = tanonda and OK.fumei(e)
                pty = self._aita(mae, na[:40]) if fumei and mae is not None else ""      # 返事だけが来なかった。同じ名前の席が増えていれば、開いている
                if not pty:
                    if fumei and z and mae is not None:      # あとから開いたら、次に頼まれたときに、その席を使う
                        self.hiraki[tsuzuki] = ("", time.time(), mae, na[:40])
                    return {"ok": False, "wakaranai": int(fumei), "w": "セッションが開いたかが分からない" if fumei else "セッションを始められなかった", "aya": str(e)[:300]}
            if z:
                self.hiraki[tsuzuki] = (pty, time.time(), mae, na[:40])
        sid = z["sid"] if z and not AS.claude_gata(ai) else self._machi(pty, ai, fu, t0)
        if not z:
            h = {"w": "" if oya else KO.fuseru(moto), **({"oya": oya} if oya else {}), "g": g, "n": KO.fuseru(na)[:34], "t": t0, "p": pty, **({} if ai == "Claude" else {"ai": ai})}
            if sid:
                return {"ok": True, "w": "始めた", "id": self._musubu(sid, h), "pty": pty}
            threading.Thread(target=lambda: (y := self._machi(pty, ai, fu, t0, 1200)) and self._musubu(y, h), daemon=True).start()
            return {"ok": True, "w": "セッションは開いた。会話が始まるのを待っている", "id": "", "pty": pty, "mada": 1}
        if not sid:
            return self._mata({"ok": False, "w": f"{MADA}。左に出てから、もう一度送る", "pty": pty})
        if ai == AS.CC and sid != z["sid"]:
            return {"ok": False, "w": "別の会話が開いたので、送っていない"}
        i = YH.mijika(sid)
        if not (self._hiraita(i, pty) if AS.claude_gata(ai) else self._hiraita2(i, pty, ai)):
            return self._mata({"ok": False, "w": "会話は開き直したが、入力欄が使えるようにならなかった", "id": i})
        if (s := self._seki(i)) and AS.claude_gata(s.ai) and s.k and s.k.toi and s.k.toi["t"] < t0:      # 閉じる前に出ていた質問。開き直すと、Claude はそれを取り消して入力欄を出す (_hiraita が、確認も質問も無いことと、入力欄を見ている)
            s.k.owatta, s.k.toi["kire"] = True, 1
            s.k.aki.clear()
        if x := self._kaete(i, ai, mo, ef, z):
            return x
        t = time.time()
        while True:                             # 開き直した席は、しばらく書き込みを断ることがある。文が 1 字も入らずに断られたときだけ、少し待ってやり直す
            x = self.okuru(i, bun, waza)
            if x["ok"] or x.get("wakaranai") or x.get("aya") not in ("text write was rejected", "target_changed") or time.time() - t > 40:
                return {**x, "id": i}
            time.sleep(1.5)

    def _kaete(self, i: str, ai: str, mo: str, ef: str, z: dict[str, Any]) -> dict[str, Any] | None:
        """続きを始めた会話 i を、選び直したモデルに替える。替えられなければ、断る返事"""
        s = self._seki(i)
        if mo and s and s.k and ai != "agy" and (mo, ef) != (s.k.model or z.get("model"), s.k.effort or z.get("effort")):
            x = self.kaeru(i, mo, ef)
            if not x["ok"]:
                return {**x, "id": i, "w": "会話は開き直したが、モデルを替えられなかったので、送っていない。" + x["w"]}
        return None

    def _mou(self, l: list[dict[str, Any]], sid: str, i: str) -> list[dict[str, Any]]:
        """この会話のタブで、もう mycmux にある物。いま開いている席か、続きのために開きかけた席か、使わずにいて mycmux が AI を終わらせたタブ (1 つ)"""
        p, itsu, mae, na = self.hiraki.get(i, ("", 0.0, set[str](), ""))

        def kore(y: dict[str, Any]) -> bool:
            if y["session_id"] in self.gb.tojita:
                return False
            if y.get("agent_session_id"):
                return y["agent_session_id"] == sid and (y.get("lifecycle") != "alive" or y.get("agent_kind") in US.AI_NA)      # AI だけが終わって、シェルになった席は使わない
            return time.time() - itsu < 180 and (y["session_id"] == p or not p and y["session_id"] not in mae and y.get("label") == na)
        r = [y for y in l if kore(y)]
        return [y for y in r if y.get("lifecycle") == "alive"] or r[:1]

    def _okosu(self, x: dict[str, Any]) -> str:
        """席の番号。AI が終わっているタブなら、そのタブのまま、裏で始め直す。始め直せないタブなら "" (新しく開く)"""
        p = str(x["session_id"])
        if x.get("lifecycle") == "alive":
            return p
        try:
            self.gb.cli.send_request("pane.start_tab", {"sessionId": p})
        except RuntimeError as e:
            if not OK.fumei(e):
                if OK.kireta(e):                # つながらなかっただけ。タブはそのまま残っているので、新しいタブを開かず、自動でやり直す
                    raise
                return ""
        t = time.time()
        while time.time() - t < OKIRU:
            if any(y["session_id"] == p and y.get("lifecycle") == "alive" for y in self._yomi(self.gb.narabe)):
                return p
            time.sleep(1)
        try:                                    # 休止でなく、AI が落ちて終わったタブは、mycmux が「始めた」と返すだけで始まらない。閉じて、新しいタブで開く
            self.gb.cli.send_request("pane.close_tab", {"sessionId": p})
        except RuntimeError:                    # 閉じられなければ、同じ会話を 2 つのプロセスで開かないように、このタブを待つ
            return p
        return ""

    def _hiraita2(self, i: str, p: str, ai: str, byou: float = 60) -> bool:
        """開き直した Codex・Grok・agy の会話の入力欄が、使えるようになるまで待つ。フォルダを聞かれたら、会話のときのフォルダのまま進める"""
        t, mae, te = time.time(), None, OK.TE[ai](self.gb.b, self.gb.cli, p)
        while time.time() - t < byou:
            time.sleep(.9)
            try:
                g = [x.w for x in te.gamen()]
                w = te.ran()
                if w is None and any("Working directory" in x for x in g):
                    te.uchi(key="enter", yoi=lambda: any("Working directory" in x.w for x in te.gamen()))
                if w == "" and g == mae and self._seki(i):
                    return True
                mae = g
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                mae = None
        return False

    def _hiraita(self, i: str, p: str, byou: float = 45) -> bool:
        """開き直した会話の入力欄が使えるようになるまで待つ。2 回続けて同じ様子なら、読み込み終わり"""
        t, mae = time.time(), None
        while time.time() - t < byou:
            time.sleep(.8)
            try:
                k = OK.hiraite(self.gb.b._status_entry(p))
                x = NY.yomu(self.gb.b, self.gb.cli, p) if not k and self._seki(i) else None
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                x = None
            if x and x == mae and (x.ins or (s := self._seki(i)) and s.ai == AS.CC or not NY.vim()):
                return True
            mae = x
        return False

    def _aita(self, mae: set[str], na: str, byou: float = 40) -> str:
        """mae に無かった、この名前のタブ"""
        t = time.time()
        while time.time() - t < byou:
            try:
                if p := next((y["session_id"] for y in (self.gb.b.list_tabs()["sessions"] if self.gb.b else []) if y["session_id"] not in mae and y.get("label") == na), ""):
                    return str(p)
            except Exception:                   # noqa: BLE001  mycmux が忙しい。もう一度見る
                pass
            time.sleep(1)
        return ""

    def _musubu(self, sid: str, h: dict[str, Any]) -> str:
        """開いた席の会話に、頼んだ文・ゴール・名前を結びつける"""
        i = YH.mijika(sid)
        self.gb.tanomi[i] = h
        KU.nokosu(self.gb.tanomi, KU.TANOMI)
        self.gb.ichi = KU.seki_ichiran()
        if x := h.get("oya"):
            self.gb.tsu.d[sid] = [*x, round(h["t"])]
            KU.nokosu(self.gb.tsu.d, self.gb.tsu.basho)
        return i

    def _machi(self, pty: str, ai: str = "Claude", fu: str = "", t0: float = 0, byou: float = 70) -> str:
        """開いた席に、会話の番号が付くまで待つ。Codex と agy は、席の一覧より会話の記録の方が早い"""
        t = time.time()
        while time.time() - t < byou:
            try:
                if ai in ("Codex", "agy") and (sid := YH.fumi_no_kaiwa(ai, Path(fu).name, t0)):
                    return sid
                x = next((y for y in (self.gb.b.list_tabs()["sessions"] if self.gb.b else []) if y.get("session_id") == pty), None)
                if x and x.get("agent_session_id") and (ai != AS.CC or x.get("agent_kind") == AS.CC):
                    return str(x["agent_session_id"])
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                pass
            time.sleep(.5)
        return ""
