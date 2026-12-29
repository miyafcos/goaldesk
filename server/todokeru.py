"""画面で書いた言葉を、本物の席に届ける。mycmux が応えない間は、待って続ける (MATSU 秒まで)。届いたか分からないときも、送り直さない。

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
import json
import re
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import dougu as DO
import kitei as KT
import kotoba as KO
import kura as KU
import moderu as MO
from kinou import ai_shurui as AS
import mycmux_yomu as MY
import nyuuryoku as NY
import okuri as OK
import seki_kagi as SG
import ugoku_seki as US
import yomu_hoka as YH
from kinou import ai_shurui as AS
from okuri_kiroku import deta, gyou_wo_matsu, kaeta, matteiru, modotta, nokori, nokotta

WS = "画面から頼んだ仕事"
HOME = str(Path.home()).replace("\\", "/")
FUTATSU = "同じ会話のタブが 2 つ開いていて、どちらに渡すか決められない。mycmux で片方を閉じると、ここから使える"
OKIRU = 25                                       # 休止したタブが起動し始めるのを待つ秒数
KIRETA = "mycmux につながっていない"
MATSU = 360                                      # mycmux の画面が固まったとき・開き直しているときに、戻るのを待つ秒。頼みを受けてから数える。12/25〜28 に固まった 157 回は、どれも 351 秒までに戻った (150 秒を超えた物が 3 回)
MADA = "会話は開き直したが、まだ読み込み終わっていない"
UGOITERU = "同じ会話が mycmux の別のタブでまだ動いているので、2 つ目を開かなかった"
AITE = re.compile(r'AGENT_SESSION_ALREADY_RUNNING:.*"ownerSessionId"\s*:\s*"([^"]+)"')      # 続きを開くのを mycmux が断ったときの、動いているタブの番号。断られたタブは mycmux が片付けるので、やり直しても増えない
MATA = {UGOITERU: (120, "同じ会話の前のタブを待っている"), OK.SEMAI: (120, "列の幅が狭すぎる。mycmux でこのセッションを開いて広げると届く"), KIRETA: (120, "mycmux につながるのを待っている"), MY.OCHITE: (120, "mycmux につながるのを待っている"), MY.KATAMATTA: (120, "mycmux の画面が応答するのを待っている"), "ターミナルが応答しない": (120, "ターミナルを読めるのを待っている"), "セッションの様子を読み取れなかった": (120, "ターミナルを読めるのを待っている"), "セッションに書き込めなかった": (120, "ターミナルに書き込めるのを待っている"),
        OK.HAIRANAI: (120, "ターミナルに書き込めるのを待っている"), OK.FUTASHIKA: (120, "ターミナルに書き込めるのを待っている"), "ターミナルの画面が変わった": (120, "ターミナルに書き込めるのを待っている"), "セッションに入力欄が出ていない": (20, "入力欄が出るのを待っている"),
        OK.FURUI: (120, "mycmux の画面が新しくなるのを待っている"), OK.HIRAITERU: (45, "確認が閉じるのを待っている"), OK.HIRAITA: (45, "確認が閉じるのを待っている"), MADA: (150, "会話の読み込みを待っている"), OK.UMARE: (480, "会話の読み込みを待っている"), "会話は開き直したが、入力欄が": (150, "会話の読み込みを待っている")}      # 文が何も渡っていない、一時的な失敗。理由の頭 → (はじめに送ってから、自動でやり直してよい秒, その間に出す言葉)
HIRAKI = 600                                     # 続きのために開いたタブを、まだ会話の番号が付いていなくても、その会話の物とみなす秒。会話が始まるのを待つ 200 秒より長くしないと、送り直したときに 2 つ目を開く
NORU = 60                                        # 始めたばかりのセッションが一覧に載るまで待つ秒。12/28 に測って 3〜5 秒
TOMERU_MATSU = 30                                # 「止める」で、mycmux が応えるのを待つ秒。長く待つと、そのあとに始まった別の作業を止めてしまう。画面 (hon.js) が頼み直すのをやめる秒と同じ
TOJITA = "この質問は、もう閉じている"
WAKE = {"stale_target": "セッションの様子が変わったので、送らなかった", "prompt_changed": "送る直前にターミナルの画面が変わったので、送らなかった", "draft_not_observed": "セッションの入力欄に文が入らなかったので、送らなかった",
        "screen_changed_ambiguously": "セッションの入力欄を確かめられなかったので、送らなかった", "write_failed": "セッションに書き込めなかった", "residue_remains": "文がセッションの入力欄に残ったままになっている", "verification_unavailable": "届いたかを確かめられなかった"}


class Todokeru:
    def __init__(self, genba: US.Genba, okuranai: bool = False) -> None:
        self.gb, self.okuranai = genba, okuranai
        self.jou: dict[str, threading.Lock] = {}
        self.jou1 = threading.Lock()                 # 席を開くのは 1 つずつ
        self.jou2 = threading.Lock()                 # つなぎ直すのは 1 つずつ
        self.naze = ""                               # 最後に mycmux へつながらなかった理由
        self.kg = SG.Kagi()
        self.hajimeta: dict[str, tuple[str, float]] = {}      # ここで始めた新しい会話 → (席の番号, 時刻)
        self.hiraki: dict[str, tuple[str, float, set[str], str]] = {}      # 会話 → 続きのために開いた (席の番号, 時刻, 開く前にあった席, 名前)。番号が "" なら、開いたかが分からない
        self.kaki: dict[str, str] = {}               # 席 → 質問の欄に最後に打った言葉。途中で断られて残っていたら、次に答えるときに消す
        self.okutta: dict[str, list[list[Any]]] = {}      # 席 → 最近送った文 [[空白を詰めた文, 時刻, そのときの会話の記録の長さ (Claude のほかは、もう出ていた同じ文の数), ターミナルの番号]]
        self.kara: dict[str, int] = {}               # 席 → 最後に送った文を打つ前の、会話の記録の長さ
        self.nokoshi: dict[str, list[Any]] = {}      # 席 → [モデル, effort, 替えた時刻]。会話の記録に出るまでの間、画面に出す
        self.kitei = KT.Modoshi(KU.DATA / "kitei.json") if not okuranai else None
        genba.tanomi = KU.tanomi()
        genba.kaeta = self.nokoshi

    def _tsunagi(self, made: float = 0.0) -> tuple[Any, Any] | None:
        """いまのつながり (b, cli)。無ければ、時刻 made まで、つながるのを待つ。つながらなければ None (理由は self.naze)。
        つながりは、頼むたびに mycmux のポートを読み直すので、mycmux を開き直したあとも、そのまま使える。
        外のターミナル (kinou/soto.py) は、b と cli が同じ物で、mycmux ではないので、つなぎ直さずにそのまま使う"""
        g = self.gb

        def tsunagu() -> tuple[Any, Any]:
            b, c = US.tsunagu()
            b.list_tabs()
            return b, c
        with self.jou2:
            if hasattr(g.cli, "_status_entry"):      # 外のターミナル。一覧を取り損ねた間だけ b が空になることがあるので、cli で見分ける
                return g.cli, g.cli
            b, c = g.b, g.cli
            if b and c:
                return b, c
            try:
                b, c = OK.nando(tsunagu, made)
            except Exception as e:              # noqa: BLE001  mycmux が止まっているか、返事をしない
                self.naze = str(e)
                return None
            g.cli, g.b = c, b
            return b, c

    def _kirete(self) -> dict[str, Any]:
        return {"ok": False, "w": MY.naze(self.naze) or KIRETA, "aya": self.naze[:200]}

    def _yomi(self, f: Any, made: float) -> Any:
        """mycmux から読む。つながりが無ければつなぎ直し、応えない間は、時刻 made まで頼み直す。読むだけの物に使う"""
        def g() -> Any:
            self._tsunagi(made)
            return f()
        return OK.nando(g, made)

    @staticmethod
    def _made(byou: float = 0.0) -> float:
        """mycmux が応えるのを、いつまで待つか (時刻)。同じ席への前の頼みを待っている間に過ぎていても、20 秒は試す"""
        byou = byou or MATSU
        return max((MY.TOMARI.uketa or time.time()) + byou, time.time() + min(20, byou))

    @staticmethod
    def _aida(byou: float) -> Callable[[], bool]:
        """byou 秒たっていない間は真。mycmux が応えない間は数えない (それも _made まで)"""
        t, made = OK.tokei(), max(time.time() + byou, Todokeru._made())
        return lambda: OK.tokei() - t < byou and time.time() < made

    def _seki(self, i: str) -> US.Seki | None:
        return next((s for s in self.gb.seki.values() if s.id == i), None)

    def _noru(self, i: str) -> US.Seki | None:
        """会話 i のセッション。ここで始めたばかりなら、一覧に載るまで待つ。待たないと、すぐ続けて送った文を「見つからない」と断る"""
        (p, t), mada = self.hajimeta.get(i, ("", 0.0)), self._aida(NORU)
        while not (s := self._seki(i)) and time.time() - t < HIRAKI and mada() and self.gb.ikiteru(p):
            time.sleep(.2)
        return s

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

    def _itta(self, s: US.Seki, bun: str, t: OK.Seki, byou: float = 12, nanashi: bool = False, watatta: bool = False) -> bool:
        """いま送った文が、会話の記録に、本人の言葉として入ったか。同じ文を続けて送っているときは、送った回数だけ入っていること。nanashi・watatta は okuri_kiroku.py の nokotta と同じ"""
        l = [x for x in self.okutta.get(s.id, []) if x[0] == OK.tsumeru(bun)]
        if not s.k or not l:
            return False
        _, kara, off, u = l[0]
        f = (lambda: nokotta(s.k.path, off, bun, nanashi, matteiru(s.k.path, off, bun, u), watatta)) if AS.claude_gata(s.ai) else lambda: deta(self.gb.z.get(s.id), bun, kara) - off
        return bool(OK.matsu(lambda: s.k and f() >= len(l), byou, .4))

    def _te(self, s: US.Seki, tsu: tuple[Any, Any] | None = None, made: float = 0.0) -> OK.Seki:
        """tsu = 使うつながり (b, cli)。渡すと、途中で別のスレッドが gb.b を空にしても続けられる。made = 読めない画面を、いつまで頼み直すか (時刻)"""
        t = OK.TE[s.ai](*(tsu or (self.gb.b, self.gb.cli)), s.g["session_id"])
        t.made = made
        t.toi = lambda: s.ai != "Codex" and self._toi(s) and not self._mukashi(s, t)      # Codex は、質問を出したまま作業を続けるので、その間も言葉を渡せる
        t.sunda = lambda a: s.k and s.k.sunda(a)
        t.onaji_k = lambda a: s.k and OK.matsu(lambda: s.k.off >= s.k.path.stat().st_size, 1.5) and s.k.onaji(a)      # 記録を終わりまで読んでから見る
        return t

    @staticmethod
    def _toi(s: US.Seki) -> bool:
        """会話の記録で、質問が開いているか。答えたばかりで、答えがまだ記録に出ていない物は数えない"""
        x = s.k.toi if s.k and s.k.toi_hiraki() else None
        return bool(x and not (x["id"] == s.kotaeta[0] and time.time() - s.kotaeta[1] < 40))

    @staticmethod
    def _mukashi(s: US.Seki, t: OK.Seki) -> bool:
        """記録に残っている質問が、いまのターミナルを開く前の物か。PC や mycmux が落ちて会話が開き直されると、質問は画面から消え、記録には答えの行が付かないまま残る。t は、席の様子を 1 回見たあとの物"""
        return bool(AS.claude_gata(s.ai) and s.k and s.k.toi and s.k.toi["t"] * 1000 < (t.ima[0] or 0))

    def _kieta(self, s: US.Seki) -> bool:
        """答える質問が、もう画面に無いか"""
        with contextlib.suppress(RuntimeError, OK.Kotowari):
            return bool(tsu := self._tsunagi()) and not (t := self._te(s, tsu)).aiteru() and self._mukashi(s, t)
        return False

    def _mata(self, r: dict[str, Any], s: US.Seki | None = None) -> dict[str, Any]:
        """何も渡っていないと言える、一時的な失敗なら、自動でやり直してよい印を付ける (mitodoke.py がやり直す)。本人が押し直すのと同じことをするだけなので、2 回は渡らない。
        確認・質問で断られた物は、番号だけが残っているとき (画面に入力欄が出ていて、質問も開いていない) に限る"""
        x = next((x for w, x in MATA.items() if str(r.get("w")).startswith(w)), None)
        if r["ok"] or r.get("wakaranai") or r.get("ka") or not x:
            return r
        if s and str(r["w"]).startswith((OK.HIRAITERU, OK.HIRAITA)):
            try:
                if (t := self._te(s)).ran() is None or t.yousu() and t.toi():
                    return r
            except (RuntimeError, OK.Kotowari):
                return r
        return {**r, "mata": x[0], "matsu": x[1]}

    def _okuri(self, s: US.Seki, f: Any, dekita: str, byou: float = 0.0) -> dict[str, Any]:
        """okuri.py の手順 f を 1 つ流して、結果の文にする。f が辞書を返せば、それを結果に重ねる。文字列なら、欄に戻す言葉。
        mycmux が応えない間は、byou 秒 (0 なら MATSU 秒) まで待つ。keika = かかった秒と、頼み直した回数 (サーバーの記録に残すだけで、画面には出さない)"""
        with self._hitotsu(s.id):
            hajime, made = time.time(), self._made(byou)
            if not (tsu := self._tsunagi(made)):
                return self._kirete()
            t = self._te(s, tsu, made)
            try:
                x = f(t)
                r = {"ok": True, "w": dekita, **(x if isinstance(x, dict) else {"modoshi": KO.himitsu(x)} if isinstance(x, str) and x else {})}
            except OK.Kotowari as e:
                r = {"ok": False, "wakaranai": int(e.wakaranai), "w": e.w.replace("{}", KO.kakikake(e.ka[0])) if e.ka else e.w, "aya": e.aya[:200], **({"ka": e.ka[1]} if e.ka else {})}
            except Exception as e:              # noqa: BLE001  できなかった理由を画面に返す。1 字も打っていなければ、何も届いていない
                r = {"ok": False, "wakaranai": int(t.fureta), "w": t.riyuu(e, "") or "セッションを操作している途中で止まった", "aya": f"{type(e).__name__} {e}"[:200]}
            n = "、".join(f"{w} ×{k}" for w, k in t.naoshi.items())
            return {**r, "keika": f"{time.time() - hajime:.1f} 秒" + (f"・頼み直し {n}" if n else "") + ("・期待値なし" if t.nuki else "")}

    def _watasu(self, s: US.Seki, t: OK.Seki, bun: str) -> None:
        """席に文を送る。Enter のあとが分からないときは、会話の記録で見る"""
        x: list[Any] = [OK.tsumeru(bun), time.time(), 0 if not s.k else s.k.path.stat().st_size if AS.claude_gata(s.ai) else deta(self.gb.z.get(s.id), bun, time.time()), 0]
        t.nuki_ok = s.ai != "agy"                # agy は、mycmux が文の控えを作らず、Enter の前に何も確かめない
        if AS.claude_gata(s.ai):                # 見るのは入力欄だけなので、作業中や、会話を要点に縮めている間も届く (席が順に渡す)
            if t.aiteru():
                raise OK.Kotowari(OK.HIRAITERU)
            n = OK.NOKORI.get(t.p, ("",))[0]
            if n and s.k and OK.tsumeru(n) != x[0] and nokotta(s.k.path, self.kara.get(t.p, x[2]), n):
                OK.NOKORI.pop(t.p, None)         # 欄に残した文は、本人がターミナルで送った。いま欄にある字は、同じ文でも、本人が打った物
            self.kara[t.p], x[3] = x[2], t.ima[0] or 0      # 送っている間に開き直されても、列にあった文は、送る前のターミナルの番号で数える
            NY.junbi(t)
            t.fureta = False                     # 文は、まだ打っていない
            t.itta = lambda: self._itta(s, bun, t, 0, True)
        l = self.okutta[s.id] = [*(y for y in self.okutta.get(s.id, []) if x[1] - y[1] < (300 if AS.claude_gata(s.ai) else 3600)), x]      # Claude のほかは、列で待っている文が記録に残らない
        try:
            t.okuru(bun)
            if t.mienakatta and s.k and bun[:1] != "/":      # Enter の返事が来なかったか、ペインが狭くて、欄の「…」が案内か、残った文かを見分けられない。コマンドは、会話の記録に別の書き方で残るので、照らせない
                raise OK.Kotowari("届いたかを確かめられなかった", "", True)
        except OK.Kotowari as e:
            if not e.wakaranai:
                l.remove(x)
                raise
            umare = e.w == OK.UMARE and s.k and (AS.claude_gata(s.ai) or s.ai == "Codex")
            if not AS.claude_gata(s.ai) and e.w == OK.NOKOTTA or not self._itta(s, bun, t, *((40, t.nama["mienai"]) if t.mienakatta else (12,)), watatta=bool(umare)):      # 列に入った行は、本人の hook が終わってから書かれる
                if t.mienakatta:                 # 残っているかもしれない。次に送るときは、書きかけとして扱う
                    OK.KARA.pop(t.p, None)
                if umare and not self._itta(s, bun, t, 0, True):      # 前のターミナルの AI は、もう終わっている。記録に無ければ、渡っていない。列に入った所までなら、読まれたかは分からない
                    l.remove(x)
                    raise OK.Kotowari(e.w, e.aya) from e
                raise
        except RuntimeError:
            if not t.fureta:                     # まだ打っていない。やり直すときに 2 回と数えない
                l.remove(x)
            raise

    def okuru(self, i: str, bun: str, waza: str = "") -> dict[str, Any]:
        """waza = 使う skill の名前"""
        s, bun = self._noru(i), OK.totonoeru(bun)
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
        r = self._okuri(s, lambda t: self._watasu(s, t, bun), "いまの作業が終わると届く" if ato else "セッションに届いた")
        if r["ok"]:
            self.gb.isogu(s)
        elif not AS.claude_gata(s.ai) and r["w"] == OK.NOKOTTA and len(OK.tsumeru(bun)) < 20:      # このあと記録に出る同じ短い文は、本人がターミナルで打って、読まれるのを待っていた物かもしれない
            r["retsu"] = 1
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
        if not s.k.toi_hiraki():                 # 質問を出したプロセスが終わって、質問の欄は閉じている。文で答える
            return self.okuru(i, KO.kotae_bun(q, kotae))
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
        if self._kieta(s):                       # 会話が開き直されて、質問の画面はもう無い。閉じた会話の質問と同じに、言葉で渡す
            def kotoba(t: OK.Seki) -> None:
                if not s.k or not s.k.toi or s.k.toi["id"] != toi or not self._toi(s):      # 順番を待つ間に、別の画面から答えた
                    raise OK.Kotowari(TOJITA)
                self._watasu(s, t, OK.totonoeru(KO.kotae_bun(q, kotae)))
                s.kotaeta = (toi, time.time())
            return self._okuri(s, kotoba, "セッションに届いた")
        with self._hitotsu(i):
            made = self._made()
            if not (tsu := self._tsunagi(made)):
                return self._kirete()
            b = tsu[0] if tsu[0] is tsu[1] else type(tsu[0])(MY.naosu_tsunagari(tsu[1], made))      # 読むだけの頼みは、読めるまで頼み直す
            off, kv = s.k.path.stat().st_size, [y["text"] for y in k.values() if isinstance(y, dict)]
            go = [*kv, *(x["options"][y - 1]["label"] for x in q if not isinstance(v := k.get(x["question"], []), dict) for y in (v if isinstance(v, list) else [v]))]

            def haitta(byou: float, aya: str) -> dict[str, Any]:
                """答えは打った。会話の記録に、その答えで入ったか"""
                ln = gyou_wo_matsu(s.k.path, off, [toi, "tool_result"], byou) if s.k else b""
                if ln and b'"is_error":true' not in ln and all(json.dumps(y, ensure_ascii=False)[1:-1].encode() in ln for y in go):
                    return {"ok": True, "w": "セッションに届いた"}
                return {"ok": False, "wakaranai": 1, "w": "セッションでは、違う答えになっている" if ln else "届いたかを確かめられなかった", "aya": aya[:200]}
            if len(q) > 1:
                self._kawaru_mae(s, b)
            for kai in range(3):
                try:
                    n = self._nerai(s, toi, b)
                    if not n:
                        return haitta(3, "") if kai else {"ok": False, "w": TOJITA}
                    return self._kekka(b.answer_ask(s.g["session_id"], k, expected_target=n))
                except Exception as e:          # noqa: BLE001
                    dan, x = getattr(e, "ask_stage", "none"), e
                mae, self.kaki[i] = self.kaki.get(i, ""), kv[0] if kv else ""
                if dan in ("submit", "unknown"):
                    return haitta(12, str(x))
                nagai = "does not fit" in str(x) or "1 to 1000" in str(x)
                if nagai or kai == 2 or dan == "next" or len(q) > 1 and dan != "none":
                    break
                with contextlib.suppress(Exception):      # 何も答えていない。途中まで進んだ分を戻して、やり直す。戻さないと、次からも「欄がもう開いている」と断られる
                    t = self._te(s, tsu, made)
                    t.att = None
                    t.toi_modosu(len(q[0]["options"]), self.kaki[i], mae)      # type: ignore[attr-defined]
                time.sleep(1)
            if len(q) > 1 and not nagai and (dan != "none" or "already answered" in str(x) or "do not match" in str(x)):
                return {"ok": False, "w": "途中の質問まで答えが入っている。残りは「ターミナル」で答える", "aya": str(x)[:200]}
            return {"ok": False, "w": "長くて、セッションの質問の欄に入らない。短くするか、選択肢で答える" if nagai else MY.naze(str(x)) or dan == "none" and "could not be parsed" in str(x) and MY.semakute(tsu[1], s.g["session_id"]) or WAKE.get(getattr(x, "kind", ""), "セッションに答えられなかった"), "aya": str(x)[:200]}

    def _kawaru_mae(self, s: US.Seki, b: Any) -> None:
        """Claude は、質問を開いて 6 秒たっても答えが無いと、番号だけを付け替える。続けて答えている途中で替わると、残りに答えられなくなるので、替わり終わるまで待つ"""
        def ima() -> tuple[str, float]:
            a = b._status_entry(s.g["session_id"])["view"].get("attention") or {}
            return str(a.get("attention_id")), (a.get("state_since") or 0) / 1000
        n, a = ima()
        if a - float(s.k.toi.get("t") or 0) < 4 and 5.2 < time.time() - a < 8:      # type: ignore[union-attr]
            OK.matsu(lambda: ima()[0] != n or time.time() - a > 8, 3, .1)

    def _nerai(self, s: US.Seki, toi: str, b: Any) -> dict[str, Any] | None:
        """答える質問を 1 つに決める情報。会話の記録で開いたままの質問が、画面で見た物と同じときだけ返す"""
        p = s.g["session_id"]
        r = sys.modules["mycmux_bridge"]._support.read_ask_transcript(str(s.k.path))
        if r.get("state") != "pending" or r.get("id") != toi:
            return None
        st = b._status_entry(p)
        v, a = st["view"], st["view"]["attention"]
        return {"tab_id": b._exact_registry_entry(p)["tab_id"], "epoch": v["session_epoch"], "attention_id": a["attention_id"], "input_revision": st["input_revision"], "sources": a.get("sources"),
                "questions": r["questions"], "transcript": str(s.k.path), "tool_id": toi}

    def tomeru(self, i: str, bun: str = "") -> dict[str, Any]:
        """bun = 押した端末が、止めたあとで、自分で書く欄に戻す文"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if self.okuranai:
            return {"ok": True, "w": "止めた", "mane": 1}
        if AS.claude_gata(s.ai):
            return self._okuri(s, lambda t: self._tomeru(s, t, bun), "止めた", TOMERU_MATSU)
        r = self._okuri(s, lambda t: t.tomeru(), "止めた", TOMERU_MATSU)
        if r["ok"] and s.k and not s.k.owatta:      # 止めたことが記録に残らない AI がある
            s.k.owaru(time.time(), tometa=True)     # type: ignore[attr-defined]
        return r

    def _tomeru(self, s: US.Seki, t: OK.Seki, bun: str) -> dict[str, Any] | str | None:
        """Claude の作業を止める。文が会話から外れたら、書く欄に戻す文を返す。いつもの「止めた」でなければ、結果を返す"""
        def esc() -> None:
            t.han = None
            try:
                t.uchi(key="esc")
            except OK.Kotowari as e:
                e.w = OK.MATTERU if e.w == OK.HIRAITA else e.w
                raise

        def ran() -> tuple[str, list[str]] | None:      # 空だった欄に戻った字と、その文。Esc のあとに席で打たれた字は、本人の書きかけ
            y = NY.yomu(t) if s.k and x and not x.w else None
            l = modotta(s.k.path, y.w, self._saigo(s), t.nama["mienai"]) if y and y.w.strip() and not t.hen() else []      # type: ignore[union-attr]
            return (y.w, l) if y and l else None
        if t.aiteru():                           # Esc が、確認や質問の答えになる
            raise OK.Kotowari(OK.MATTERU)
        off, x = s.k.path.stat().st_size if s.k else 0, OK.matsu(lambda: NY.yomu(t), 1)
        esc()
        if x and x.ins is not False:             # 1 回目の Esc は、入力モードの切り替えに使われる
            OK.matsu(lambda: (y := NY.yomu(t)) and not y.ins, 3)
            if s.k and not gyou_wo_matsu(s.k.path, off, ["[Request interrupted"], .6) and (not s.k.owatta or t.ugoiteru()) and not ran():
                esc()
        w = OK.matsu(lambda: s.k and gyou_wo_matsu(s.k.path, off, ["[Request interrupted"], .1) or ran(), 10) if s.k else ""
        te = self._te(s, (t.b, t.c), t.made)
        if s.k and not w:
            if not s.k.owatta:
                raise OK.Kotowari("セッションが止まらなかった")
            return {"w": "ちょうど終わった所だった"}
        if not isinstance(w, tuple):             # 中断の行が残った。待っていた文の番まで続けて止まっていれば、その文は欄に戻っている
            w = ran() if (y := NY.ireru(te)) and y.w else None
        if w and s.k:
            s.k.owatta, s.k.tometa, s.k.toi = True, True, None
            if k := OK.matsu(lambda: (z := te.kaki())[0] == w[0] and z[1], 1):      # 戻った文のままのときだけ消す。字と印を分けて読むと、間に本人が打った字も消してしまう
                with contextlib.suppress(OK.Kotowari):      # 消す前に本人が打てば、残る。作業は止まっている
                    te.arau(k, lambda: NY.ireru(te, True))
                    return nokori(w[1], bun)
        return None

    def arau(self, i: str, mi: str) -> dict[str, Any]:
        """席の入力欄の書きかけを消す。mi = 本人が見て「消す」を押した書きかけの印"""
        s = self._seki(i)
        if not s:
            return {"ok": False, "w": "このセッションは、もう開いていない"}
        if self.okuranai:
            return {"ok": True, "w": "書きかけを消した", "mane": 1}
        return self._okuri(s, lambda t: t.arau(mi, lambda: AS.claude_gata(s.ai) and NY.ireru(t, True)), "書きかけを消した")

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
        off = s.k.path.stat().st_size if s.k else 0

        def suru(t: OK.Seki) -> None:
            if AS.claude_gata(s.ai):            # 文字を入れられるモードにしてから
                t.kaeta = lambda na: bool(s.k) and kaeta(s.k.path, off, na)
                NY.ireru(t)
            t.kaeru(mo, x[1], ef)
        with self.kitei:
            self.kitei.erabu(s.ai, mo, x[1], ef)
            r = self._okuri(s, suru, dekita)
        if r["ok"]:
            self.nokoshi[i] = [mo, ef, time.time()]
        return r

    def gamen(self, i: str) -> dict[str, Any] | None:
        """席の画面。l = [列, 字, 色, 太字, 1 字が何列分か] の並びの行。mi・mo = 画面の印 (キーを送るときに、見ていた画面と同じかを確かめる)。ka = 入力欄の書きかけ。
        開いていない席なら None。いまは読めないだけなら RuntimeError"""
        s, b, c = self._seki(i), self.gb.b, self.gb.cli
        if not s or not c:
            return None
        if hasattr(c, "_status_entry"):          # 外のターミナル (_tsunagi と同じ)
            b = c
        if not b:                                # 一覧を取れなかったすぐあと。つなぎ直すのは、一覧か、次の送信
            raise RuntimeError(self.naze or KIRETA)
        t = self._te(s, (b, c))
        try:
            mi, mo, ka = self.kg.shirushi(i, t, t.yousu())
        except OK.Kotowari as e:
            raise RuntimeError(e.aya or e.w) from e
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
        with contextlib.suppress(RuntimeError):      # 押したあとの画面を読めなくても、押せたかどうかは返す
            r["g"] = self.gamen(i)
        return r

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
            t.nuki_ok = s.ai != "agy" and n in ("compact", "clear", "new")      # 一覧を開くコマンドは、続きのキーが画面側だけが古い席に入らず、開いたままになる
            if AS.claude_gata(s.ai):
                NY.ireru(t)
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
        w = next((x for x in c.send_request("workspace.list", {})["workspaces"] if x["name"].startswith(WS)), None)
        if w:
            for p in c.send_request("pane.list", {"workspaceId": w["id"]})["panes"]:
                for t in [p, *(p.get("tabs") or [])]:
                    if t.get("sessionId"):
                        return str(t["sessionId"])
        r = c.send_request("workspace.new", {"name": WS, "cwd": HOME, "gridTemplateId": "1x1"})
        return str(r["panes"][0]["sessionId"])

    def tanomu(self, bun: str, g: str = "", na: str = "", ai: str = "Claude", mo: str = "", ef: str = "", tsuzuki: str = "", waza: str = "", gna: str = "", hen: tuple[str, dict[str, str]] | None = None, cwd: str = "", oya: list[str] | None = None) -> dict[str, Any]:
        """新しい席を始める。tsuzuki = 会話の番号 なら、閉じた会話を開き直して、その続きとして渡す。waza = 使う skill。gna = 選んだゴールの名前。
        hen = (編成のファイルを読ませる文, 一緒に使う AI を伝える mycmux の引数)。oya = [席の番号, 会話の番号]。セッションの中の AI が頼んだとき (kinou/ai_seki.py)"""
        with self.kitei or contextlib.nullcontext(), self._hitotsu("tsuzuki " + tsuzuki) if tsuzuki else contextlib.nullcontext():      # 同じ会話へ続けて 2 つ頼まれたら、2 つ目は 1 つ目が開いた席に渡す
            return self._tanomu(bun, g, na, ai, mo, ef, tsuzuki, waza, *(() if tsuzuki else (gna, hen, cwd, oya)))

    def _tanomu(self, bun: str, g: str, na: str, ai: str, mo: str, ef: str, tsuzuki: str, waza: str, gna: str = "", hen: tuple[str, dict[str, str]] | None = None, cwd: str = "", oya: list[str] | None = None) -> dict[str, Any]:
        bun, z = bun.strip(), self.gb.z.get(tsuzuki) if tsuzuki else None
        if not bun and not waza:
            return {"ok": False, "w": "文が空"}
        if tsuzuki and self._noru(tsuzuki):      # もう開いている。2 つ目の席を開かない
            if self.futatsu(tsuzuki):
                return {"ok": False, "w": FUTATSU}
            if z and mo and time.time() - self.hiraki.get(tsuzuki, ("", 0.0))[1] < 300 and (x := self._kaete(tsuzuki, z.get("ai") or "Claude", mo, ef, z)):      # 開き直してすぐのやり直し。選び直したモデルに、まだ替えていない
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
        t0, fu, mae, tanonda = time.time(), "", None, False      # tanonda = 席を開くことを、もう mycmux に頼んだ
        made = self._made()
        if not (tsu := self._tsunagi(made)):
            return self._kirete()
        c = tsu[1]

        assert self.kitei
        m0 = mo or str((z or {}).get("model") or "")      # 開くときの引数でも、既定が変わる物がある
        self.kitei.erabu(ai, m0, x[1] if x else MO.na(m0), ef or str((z or {}).get("effort") or ""))
        with self.jou1:
            try:
                l = self._yomi(self.gb.narabe, made)
                mae, aru = {y["session_id"] for y in l}, self._mou(l, z["sid"], tsuzuki) if z else []
                if len(aru) > 1:
                    return {"ok": False, "w": FUTATSU}
                pty = self._okosu(aru[0], made) if aru else ""
                if not pty:
                    a: dict[str, Any] = {"anchorSessionId": self._yomi(self._heya, made), "cwd": (z or {}).get("cwd") or cwd or HOME, "activate": False, "label": na[:40]}
                    if z and ai == "agy":       # agy だけは、mycmux の続きから開く機能が使えない
                        a["commandArgv"] = ["agy", "--conversation", z["sid"], *(["--model", MO.kidou(ai, mo, ef)["model"]] if mo else [])]
                    elif z:
                        a.update(target=ai.lower(), resumeSessionId=z["sid"])
                    else:
                        fu = str(c.write_prompt(bun))
                        a.update(target=ai.lower(), promptFile=fu, **MO.kidou(ai, mo, ef))
                    tanonda = True
                    try:
                        x2 = MY.wataru(lambda: c.send_request("pane.spawn_tab", {**a, **(hen[1] if hen else {})}), made)
                    except Exception as e:      # noqa: BLE001
                        if not hen or not re.search(r"Unknown .*model", str(e)):
                            raise
                        x2 = MY.wataru(lambda: c.send_request("pane.spawn_tab", {**a, "collab": hen[1].get("collab", "none")}), made)      # mycmux の知らない新しいモデル。開く前に断られる。使うモデルは、編成のファイルに書いてある
                    pty = str(x2.get("sessionId") or "")
            except Exception as e:              # noqa: BLE001
                if isinstance(e, RuntimeError) and (OK.ichiji(e) if not tanonda else OK.tanonde_nai(e)):
                    return {"ok": False, "w": MY.naze(str(e)), "aya": str(e)[:300]}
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
        sid = z["sid"] if z and not AS.claude_gata(ai) else self._machi(pty, ai, fu, t0, 200 if z else 70)      # 新しい会話は、始まるのを待たずに返せる。続きは、始まらないと文を渡せない。12/28 までの 51 件は、会話が始まるまでに 中央値 35 秒・最大 156 秒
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
            return time.time() - itsu < HIRAKI and (y["session_id"] == p or not p and y["session_id"] not in mae and y.get("label") == na)
        r = [y for y in l if kore(y)]
        return [y for y in r if y.get("lifecycle") == "alive"] or r[:1]

    def _okosu(self, x: dict[str, Any], made: float) -> str:
        """席の番号。AI が終わっているタブなら、そのタブのまま、裏で始め直す。始め直せないタブなら "" (新しく開く)。mycmux が応えない間は、時刻 made まで待つ"""
        p = str(x["session_id"])
        if x.get("lifecycle") == "alive":
            return p
        try:
            MY.wataru(lambda: self.gb.cli.send_request("pane.start_tab", {"sessionId": p}), made)
        except RuntimeError as e:
            if not OK.fumei(e):
                if OK.kireta(e):                # 待っても、つながらなかった。タブはそのまま残っているので、新しいタブを開かない
                    raise
                return ""
        mada = self._aida(OKIRU)
        while mada():
            if any(y["session_id"] == p and y.get("lifecycle") == "alive" for y in self._yomi(self.gb.narabe, made)):
                return p
            time.sleep(1)
        try:                                    # 休止でなく、AI が落ちて終わったタブは、mycmux が「始めた」と返すだけで始まらない。閉じて、新しいタブで開く
            self.gb.cli.send_request("pane.close_tab", {"sessionId": p})
        except RuntimeError:                    # 閉じられなければ、同じ会話を 2 つのプロセスで開かないように、このタブを待つ
            return p
        return ""

    def _hiraita2(self, i: str, p: str, ai: str, byou: float = 150) -> bool:
        """開き直した Codex・Grok・agy の会話の入力欄が、使えるようになるまで待つ。フォルダを聞かれたら、会話のときのフォルダのまま進める"""
        mada, mae, oshita = self._aida(byou), None, 0.0
        while mada():
            time.sleep(.9)
            try:
                te = OK.TE[ai](*(self._tsunagi() or (None, None)), p)
                g = [x.w for x in te.gamen()]
                w = te.ran()
                if w is None and any("Working directory" in x for x in g) and time.time() - oshita > 12:      # 画面は遅れて変わる。続けて押すと、次に開いた確認の答えになる
                    oshita = time.time()
                    te.uchi(key="enter", yoi=lambda te=te: any("Working directory" in x.w for x in te.gamen()))
                if w == "" and g == mae and self._seki(i):
                    return True
                mae = g
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                mae = None
        return False

    def _hiraita(self, i: str, p: str, byou: float = 150) -> bool:
        """開き直した会話の入力欄が使えるようになるまで待つ。2 回続けて同じ様子なら、読み込み終わり"""
        mada, mae = self._aida(byou), None
        while mada():
            time.sleep(.8)
            try:
                s = self._seki(i)
                te = OK.TE[s.ai if s else AS.CLAUDE](*(self._tsunagi() or (None, None)), p)
                x = NY.yomu(te) if s and not OK.hiraite(te.yousu()) else None
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                x = None
            if x and x == mae and (x.ins is not False or te.ai == AS.CC or not NY.vim()):
                return True
            mae = x
        return False

    def _tabu(self) -> list[dict[str, Any]]:
        """いま開いているタブ"""
        b = self.gb.b
        return OK.nando(b.list_tabs)["sessions"] if b else []      # type: ignore[no-any-return]

    def _aita(self, mae: set[str], na: str, byou: float = 40) -> str:
        """mae に無かった、この名前のタブ"""
        mada = self._aida(byou)
        while mada():
            try:
                if p := next((y["session_id"] for y in self._tabu() if y["session_id"] not in mae and y.get("label") == na), ""):
                    return str(p)
            except Exception:                   # noqa: BLE001  mycmux が忙しい。もう一度見る
                pass
            time.sleep(1)
        return ""

    def _musubu(self, sid: str, h: dict[str, Any]) -> str:
        """開いた席の会話に、頼んだ文・ゴール・名前を結びつける"""
        i = YH.mijika(sid)
        self.gb.tanomi[i], self.hajimeta[i] = h, (h["p"], time.time())
        KU.nokosu(self.gb.tanomi, KU.TANOMI)
        self.gb.ichi = KU.seki_ichiran()
        if x := h.get("oya"):
            self.gb.tsu.d[sid] = [*x, round(h["t"])]
            KU.nokosu(self.gb.tsu.d, self.gb.tsu.basho)
        return i

    def _machi(self, pty: str, ai: str = "Claude", fu: str = "", t0: float = 0, byou: float = 70) -> str:
        """開いた席に、会話の番号が付くまで待つ。Codex と agy は、席の一覧より会話の記録の方が早い"""
        mada = self._aida(byou)
        while mada():
            try:
                if ai in ("Codex", "agy") and (sid := YH.fumi_no_kaiwa(ai, Path(fu).name, t0)):
                    return sid
                x = next((y for y in self._tabu() if y.get("session_id") == pty), None)
                if x and x.get("agent_session_id") and (ai != AS.CC or x.get("agent_kind") == AS.CC):
                    return str(x["agent_session_id"])
            except Exception:                   # noqa: BLE001  立ち上がりの途中。もう一度見る
                pass
            time.sleep(.5)
        return ""
