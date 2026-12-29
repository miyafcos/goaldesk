"""mycmux で開いているセッションを、GoalDesk に移す。PC の「開いているセッション」のボタンから始める。ふつうのターミナルで動いている物は hikkoshi_hoka.py が移す。

押したときに開いていた物を、手の空いた物から 1 本ずつ移す。作業中の物は、終わるのを待つ。
移す = 続きから開くための控え (data/neru.json) を書いて、mycmux のタブを閉じる。会話は、休んでいるセッション (nemuri.py) として一覧に残る。返事を送るかターミナルを開くと、GoalDesk が同じ会話の続きから起動する。
控えは、押したときに全部の分を書いておく。途中で mycmux が終わっても、残りの会話は一覧から消えない。GoalDesk のサーバーを起動し直しても、続きから移す。

控えの ma    1 = タブはまだ mycmux にある。やめると、控えを消す
             2 = 閉じるように頼んだ。mycmux は、返事が時間切れになってから閉じることがあるので、結果が分かるまで控えを消さない。本人のターミナルの物も、終わるのに何分もかかることがある (pro = そのプロセス)
             3 = 閉じるように頼んだが、移す物ではない (移すのをやめた・文を送るために閉じた)。閉じていれば GoalDesk の物にし、残っていれば mycmux の物に戻す
data/nokotta_tabu.json   GoalDesk の物になった会話のうち、mycmux にタブが残っているかもしれない物 {会話の番号: {t: 時刻}}。タブがあれば閉じる。yame = 移すのをやめた。閉じずに、隠すのだけをやめる。
                         mycmux を起動し直すと、見えているタブは自動で続きから動く。残しておくと、同じ会話が 2 つのプロセスで動いて、記録が混ざる
"""
from __future__ import annotations

import contextlib
import os
import re
import threading
import time
from collections.abc import Callable, Collection, Iterator
from typing import Any

import agento as AG
import ai_shurui as AS
import hikitsugi as HT
import hikkoshi_hoka as HH
import jimae as JM
import kako
import nemuri as NE
import okuri as OK
import psutil
import soto as SO
import soto_shita as SS
import todokeru as TO
import ugoku_seki as US
import yomu as Y
import yomu_hoka as YH
from hikae import Hikae

TABU_P = kako.DATA / "nokotta_tabu.json"
TABU = Hikae(lambda: TABU_P, str, lambda: JM.YOMUDAKE)
MA = 5                                           # まだ移せない物を見直す間隔 (秒)
OCHITSUKU = 10                                   # 番が終わってから、移してよいとみなすまでの秒
SABU = 600                                       # サブエージェントの記録が、最後に書かれてからこの秒までは、まだ動いているとみなす
KIERU = 60                                       # 一覧に無くなってから、本人が閉じたとみなすまでの秒。mycmux は、起動した直後には全部のタブを答えないことがある
AKIRAME = 300                                    # 閉じるように頼んだタブが、この秒を過ぎても残っていれば、もう閉じないとみなす
FURUI = 10                                       # 閉じてからこの秒のあとに取った一覧にも、閉じたタブがあれば、戻ってきた物とみなす
SAGYOU, KAKUNIN, NAI = "作業中", "確認を待っている", "プロセスが見つからない"
TOJINAI, KOTAENAI = "mycmux がタブを閉じなかった", "mycmux が応えない"
HOKA_ARU, HOKA_FUMEI = "そのターミナルで、別の会話を開いている", "ほかの会話を開いていないかを、まだ確かめられない"      # Codex だけ
KOTOWARI = re.compile("busy|last tab|unsaved|needs_confirmation")      # 閉じていないと分かる断り。ほかの失敗は、あとから閉じることがある
ANTHROPIC = re.compile("ANTHROPIC_(?:API_KEY|AUTH_TOKEN|BASE_URL)$|CLAUDE_CODE_USE_")


def pid_of(s: US.Seki) -> int:
    """mycmux のタブの中で動いている CLI のプロセスの番号。分からなければ 0"""
    if AS.claude_gata(s.ai):
        l = [int(f.stem) for ai, d in AS.sessions_ne() if ai == s.ai for f in d.glob("*.json") if f.stem.isdigit() and JM.claude_ima(int(f.stem)).get("sessionId") == s.sid]
    else:
        l = [i for i, (_, na) in JM.hitotoori().items() if na.lower().removesuffix(".exe") == s.ai.lower()]
    r = []
    for i in l:
        with contextlib.suppress(psutil.Error, OSError):
            p = psutil.Process(i)
            if p.environ().get("MYCMUX_PANE_SESSION_ID") == s.g["session_id"]:
                r.append((p.create_time(), i))
    return min(r)[1] if r else 0                 # agy は、同じ名前のプロセスを自分の下にも作る。先に始まった方が親


def hajimari(pid: int) -> float:
    """プロセスが始まった時刻 (epoch の秒)。もう無ければ 0。JM.umare は、同じ物かを見分けるための数で、Windows では単位が違う"""
    with contextlib.suppress(psutil.Error, OSError):
        return float(psutil.Process(pid).create_time())
    return 0.0


def sabu_iru(k: Y.Kaiwa, pid: int) -> bool:
    """会話 k のサブエージェントのうち、プロセス pid の物が、まだ動いていそうか。同じ会話を 2 つのプロセスが動かしていても、記録の置き場は 1 つなので、pid の最後の番が終わるまでに始めた物だけを数える。
    Workflow のサブエージェントは番のあとにも始まるので、フォルダができた時刻で見る。起動してから番の無いプロセス (mycmux が自動で開いたタブ) は、前からある物を動かしていない"""
    t0, t1 = hajimari(pid), float(JM.claude_ima(pid).get("statusUpdatedAt") or 0) / 1000
    kara = t0 if t1 < t0 + 60 else 0
    return any(kara < AG.umare(x.parent if x.parent.parent.name == "workflows" else x) <= t1 + 1 and time.time() - x.stat().st_mtime < SABU for x in NE.sabu(k.path))


def hima_da(pid: int) -> bool:
    """Claude か claude-codex のプロセス pid の手が空いているか。ほかの AI では、いつも False"""
    return JM.claude_ima(pid).get("status") == "idle"


def okure(k: Y.Kaiwa, pid: int) -> bool:
    """プロセス pid の知らない所で、会話 k が進んだか。手の空いている Claude の最後の返事は、必ず、手が空いた時刻より前にある (12/28 に、手の空いた 25 本で確かめた)"""
    o = JM.claude_ima(pid)
    return o.get("status") in ("idle", "shell") and k.ugoki > float(o.get("statusUpdatedAt") or 0) / 1000 + 3


def betsu(s: US.Seki, pid: int) -> bool:
    """そのセッションだけ別のアカウントか API キーを選んで起動した物か。移すと、何も言わずに PC 全体のアカウントに替わってしまう。claude-codex は、宛先とキーを環境変数で受け取るのがふつうなので、ANTHROPIC の環境変数は見ない"""
    e = psutil.Process(pid).environ()
    return not {"CLAUDE_CODE_OAUTH_TOKEN", "CODEX_HOME", "GROK_HOME"}.isdisjoint(e) or s.ai == "Claude" and any(e.get(k) != os.environ.get(k) for k in {*e, *os.environ} if ANTHROPIC.match(k))


def kotaekake(t: OK.Seki) -> str:
    """質問を開いているターミナル t で、本人が答えかけているか。止めると、その答えが消える。分からないときも、止めない"""
    try:
        q = SO.kotae_kata().scan_ask_question([w for x in t.gamen() if (w := str(x.w).strip())])
    except OSError:
        q = None
    if not q or q.get("layout"):
        return "質問に答えかけているか、質問の画面を読めない"
    return "質問に答えかけている" if q["kind"] == "review" or any(y["answered"] for y in q["tabs"]) or any(o.get("checked") or "draft" in o for o in q["options"]) else ""


def moderu(s: US.Seki) -> dict[str, Any]:
    """いま使っているモデル。agy の記録のモデルは、起動の引数に使えない"""
    return {} if s.ai == "agy" else {"mo": s.gata.get("mid"), "ef": s.gata.get("ef")}


def hikitsugu(s: US.Seki, pid: int) -> dict[str, Any]:
    """動いているタブ s の、続きから開くときに要る物 (nemuri.HIKITSUGU)"""
    p, ai = psutil.Process(pid), s.ai.lower()
    c = p.cmdline()
    ken = JM.kengen(ai, c)
    for n, x in enumerate(c[:c.index("--")] if "--" in c else c):
        if x.partition("=")[0] == "--append-system-prompt":      # 編成で起動したセッションに、mycmux が足した説明
            ken += c[n:n + 1 + ("=" not in x)]
    return {"ai": ai, "na": s.g.get("na"), "cwd": (s.k.cwd if s.k else "") or s.g.get("cwd"), "ken": ken, "env": {k: v for k, v in p.environ().items() if JM.TSURERU.match(k)}, **moderu(s)}


def ma(sid: str) -> int:
    return int((NE.N.get(sid) or {}).get("ma") or 0)


def jibun(sid: str) -> bool:
    """会話 sid が、もう GoalDesk の物か (休んでいるか、動いている)。mycmux のタブは、控えを書き換えずに閉じるだけでよい"""
    return bool(sid in NE.N and not ma(sid) or NE.Nemuri.ugoiteru(sid))


class Hikkoshi:
    """hon = mycmux のセッションに届ける物。soto = GoalDesk が起動するセッションを受け持つ物"""

    def __init__(self, hon: TO.Todokeru, soto: SO.Soto) -> None:
        self.hon, self.soto = hon, soto
        self.nokori: dict[str, str] = {}         # 移す会話のうち、まだの物 → まだ移せない理由
        self.tanonda: dict[str, HH.Tanomi] = {}      # 本人のターミナルで、終わるように頼んだ会話 → そのプロセス
        self.zenbu, self.sunda = 0, 0.0          # 始めたときの本数と、最後に 1 本済んだ時刻
        self.kieta_n = 0                         # そのうち、移す前に、本人が閉じた本数
        self.mikaki = False                      # 押したばかりで、控えをまだ書いていない
        self.ima_no = ""                         # いま移している会話
        self.kieta: dict[str, float] = {}        # タブの様子が変わるのを待っている会話 → 待ち始めた時刻
        self.hoka: dict[int, tuple[float, str]] = {}      # 別の会話を開いていた Codex のプロセス → (見た時刻, 移せない理由)
        self.kiroku: dict[str, float] = {}       # 起動していないタブの会話 → 続きから開けるなら 0。開けなければ、調べた時刻
        self.futa: dict[str, list[dict[str, Any]]] = {}      # GoalDesk でも mycmux でも動いている会話 → mycmux のタブ
        self.yobu = threading.Event()            # 次の見直しを待たずに、すぐ回る
        soto.gb.b.mae, soto.td.owaraseru = self.mae, self.owaraseru
        JM.D.yominaosu()                         # 本体が初めて一覧を取る前に読む。読まないと、起動した直後だけ、mycmux の方が一覧に出る
        hon.gb.jibun = NE.Nemuri.ugoku
        if not hon.okuranai:
            threading.Thread(target=self.mawaru, daemon=True).start()

    # ---------- mycmux のタブ ----------
    def nete(self, i: str = "") -> list[US.Seki]:
        """mycmux にある、起動していないタブ (休止した物と、mycmux を起動してから、まだ開いていない物)。i = その会話だけ"""
        h, r = self.hon.gb, []
        aru = {s.id for s in list(h.seki.values())}
        for x in h.tabu:
            if x.get("lifecycle") != "alive" and x.get("agent_kind") in US.AI_NA and x.get("agent_session_id") and x["session_id"] not in h.tojita:
                s = US.Seki(x, x["agent_session_id"], None)
                if i in ("", s.id) and s.id not in aru:
                    t = self.kiroku.get(s.sid, -1.0)
                    if t and time.time() - t > 60:      # 記録の無い会話は、調べるのに 1 回 0.2 秒かかる
                        t = self.kiroku[s.sid] = 0.0 if NE.hirakeru(s.ai.lower(), s.sid) else time.time()
                    r += [] if t else [s]
        return r

    def tabu_ima(self, sid: str) -> list[dict[str, Any]] | None:
        """いま mycmux に聞き直した、会話 sid のタブ。mycmux が動いていなければ空。応えなければ None"""
        if not SO.mycmux_iru():
            return []
        try:
            return [x for x in self.hon._yomi(self.hon.gb.narabe, 0.0) if x.get("agent_session_id") == sid]
        except Exception as e:                   # noqa: BLE001
            if not isinstance(e, RuntimeError):  # mycmux が応えないのとは違う
                print("タブの一覧を読み損ねた", type(e).__name__, e, flush=True)
            return None

    def shimeru(self, p: str) -> bool | None:
        """mycmux のタブ p を閉じる。閉じたかが分からなければ None"""
        r = self.hon._tojiru(p)
        if "last tab" in str(r.get("aya")):      # ワークスペースの最後の 1 枚は閉じられない。空のシェルのタブを足してから閉じる
            with contextlib.suppress(Exception):
                self.hon.gb.cli.send_request("pane.spawn_tab", {"anchorSessionId": p, "target": "shell", "activate": False})
                r = self.hon._tojiru(p)
        if r["ok"]:
            return True
        aya = str(r.get("aya") or "")
        self.hon.gb.sokoneta(f"タブを閉じる {p}", RuntimeError(aya))
        if KOTOWARI.search(aya):
            return False
        if not self.tojita(p):
            return None
        self.hon.gb.nuku(p)
        return True

    def tojita(self, p: str, byou: float = 20) -> bool | None:
        """タブ p が、mycmux の一覧から無くなったか。mycmux が混んでいると、閉じたのに返事だけが時間切れになるので、しばらく見る。一覧を読めなければ None"""
        r, t = None, time.time()
        while not r and time.time() - t < byou and SO.mycmux_iru():
            with contextlib.suppress(Exception):
                r = p not in {x["session_id"] for x in self.hon.gb.narabe()}
            if not r:
                time.sleep(2)
        return r

    def mae(self, sid: str) -> None:
        """会話 sid の続きを、GoalDesk が起動する直前。同じ会話のタブが mycmux に残っていれば閉じる。もう動いているか、閉じられなければ、起動させない"""
        if not sid or self.hon.okuranai:
            return
        HH.owaru_made(self, sid)
        l = self.tabu_ima(sid)
        if l is None and (ma(sid) or sid in TABU or any(x.get("agent_session_id") == sid for x in self.hon.gb.tabu)):
            raise RuntimeError(f"mycmux rejected the request: {KOTAENAI}ので、この会話が mycmux で動いていないかを確かめられない")
        if any(x.get("lifecycle") == "alive" for x in l or []):
            self.hon.gb.tojita -= {x["session_id"] for x in l or []}      # 閉じたあとで mycmux を起動し直して、同じ番号で戻った物。一覧に出す
            raise RuntimeError("mycmux rejected the request: この会話は、いま mycmux で動いている")
        if l and self.tojite(sid, [US.Seki(x, sid, None) for x in l], str):
            if jibun(sid):
                self.oboeru(sid)
            raise RuntimeError("mycmux rejected the request: 同じ会話のタブが mycmux に残っていて、閉じられない")
        if ma(sid):                              # 移す順が来る前に、GoalDesk で続けることになった。起動に失敗しても、休んでいるセッションとして残る
            self.oeru(sid, False)

    # ---------- 控え ----------
    def hikae(self, i: str, g: dict[str, Any]) -> dict[str, Any]:
        """プロセスの無い会話 i の、続きから開くときに要る物。会話のまとめから取る。g = タブ"""
        z = self.hon.gb.z.get(i) or {}
        ai = US.AI_NA[g["agent_kind"]] if g else z.get("ai") or "Claude"
        mo, ef = (self.hon.gb.kaeta.get(i) or [z.get("model"), z.get("effort")])[:2]      # 画面から替えたばかりのモデルは、まだ記録に出ていない
        return {"ai": ai.lower(), "na": g.get("na") or z.get("t"), "cwd": z.get("cwd") or g.get("cwd"), **({} if ai == "agy" else {"mo": mo, "ef": ef})}

    @staticmethod
    def oboeru(sid: str) -> None:
        """会話 sid のタブが、mycmux に残っているか、あとで戻ってくるかもしれない"""
        with JM.JOU:
            TABU[sid] = {"t": time.time()}
            TABU.nokosu()

    def hikaeru(self, owatta: bool) -> None:
        """移す会話の控えを、全部書いておく。書けなかった物は、1 本ずつ移すときに書く。owatta = その前に mycmux が終わった"""
        aru: dict[str, dict[str, Any]] = {}
        nete: dict[str, dict[str, Any]] = {}
        for i in [i for i in list(self.nokori) if not HH.aru(self, i)]:
            try:
                self.yonda(i)
                if owatta:
                    if sid := str((self.hon.gb.z.get(i) or {}).get("sid") or ""):
                        aru[sid] = self.hikae(i, {})
                elif s := self.hon._seki(i):
                    if (pid := pid_of(s)) and not betsu(s, pid) and NE.hirakeru(s.ai.lower(), s.sid):
                        aru[s.sid] = hikitsugu(s, pid)
                elif l := self.nete(i):
                    nete[l[0].sid] = self.hikae(i, l[0].g)
            except Exception as e:               # noqa: BLE001  1 本の失敗で、ほかを止めない
                self.hon.gb.sokoneta(f"移す前の控え {i}", e)
        with JM.JOU:
            for l2, oko in ((aru, {"oko": 0}), (nete, {})):
                NE.ireru({k: x for k, x in l2.items() if YH.mijika(k) in self.nokori and k not in NE.N and not jibun(k)}, ma=1, **oko)
        self.dasu([*aru, *nete] if owatta else nete)

    def dasu(self, l: Collection[str]) -> None:
        """控えに足した会話 l を、休んでいるセッションの一覧に、すぐに出す。先にタブを閉じると、次の取り直しまでの 2 秒、画面から消える (休止した席は、もう一覧に出ている)"""
        if set(l) - set(self.soto.gb.seki):
            self.soto.gb.ichiran()
            for s in [s for i in l if (s := self.soto.gb.seki.get(i))]:
                self.soto.gb.hitotsu(s)

    def yonda(self, i: str) -> None:
        """会話 i の報告を、もう読んであれば、GoalDesk の側でもそうする"""
        if (t := self.hon.gb.mita.get(i, 0)) > self.soto.gb.mita.get(i, 0):
            self.soto.gb.yomi(i, t)

    # ---------- 頼まれる ----------
    def ukeru(self, k: str) -> dict[str, Any]:
        if k == "yameru":
            return self.yameru()

        def ookisa(s: US.Seki) -> int:
            with contextlib.suppress(OSError):
                return s.k.path.stat().st_size if s.k else 0
            return 0
        # 起動していないタブが先。開いているタブを先に閉じると、mycmux が隣のタブを起動することがある。開いている物は、記録の小さい物から。大きい物は、予約を調べるのに時間がかかる
        l = dict.fromkeys(s.id for s in sorted(HH.aru(self), key=ookisa)) if k == "hoka" else dict.fromkeys([*(s.id for s in self.nete()), *(s.id for s in sorted((s for s in list(self.hon.gb.seki.values()) if s.k), key=ookisa))])
        with JM.JOU:
            if not (l := [i for i in l if i not in self.nokori]):
                return {"ok": True, "w": "もう移し始めている"} if self.nokori else {"ok": False, "w": "移せるセッションが無い"}
            if self.hon.okuranai:
                return {"ok": True, "w": f"{len(l)} 件を移し始めた", "mane": 1}
            self.tasu(l)
            self.mikaki = True
        self.yobu.set()
        return {"ok": True, "w": f"{len(l)} 件を移し始めた"}

    def tasu(self, l: list[str]) -> None:
        self.zenbu, self.kieta_n = (self.zenbu + len(l), self.kieta_n) if self.nokori else (len(l), 0)
        self.nokori |= dict.fromkeys(l, "")

    def yameru(self) -> dict[str, Any]:
        """移すのをやめる。まだの物は、mycmux のままにする。mycmux がもう終わっていれば、休んでいるセッションとして残す"""
        try:
            iru = SO.mycmux_iru()
        except Exception:                        # noqa: BLE001  分からないときは、控えを残す。消すと、どちらの一覧からも無くなることがある
            iru = False
        with JM.JOU:
            n = self.zenbu - len(self.nokori) - self.kieta_n
            self.nokori, self.zenbu, self.mikaki = {}, 0, False
            for sid in [k for k in NE.N if ma(k)]:
                if ma(sid) > 1:                  # 閉じるように頼んである。結果は mawaru が見る
                    NE.N[sid]["ma"] = 3
                elif iru:
                    NE.N.pop(sid)
                else:
                    NE.N[sid].pop("ma")
            NE.N.nokosu()
            for x in TABU.values():
                x["yame"] = 1
            TABU.nokosu()
        return {"ok": True, "w": f"移すのをやめた。{n} 件は、もう移してある" if n > 0 else "移すのをやめた"}

    def hazusu(self, i: str) -> None:
        """会話 i を閉じるように頼まれた。移すのをやめる"""
        for sid, l in list(self.futa.items()):
            for x in l if YH.mijika(sid) == i else []:      # mycmux でも動いている。残すと、GoalDesk の方を閉じたあとに、mycmux のセッションとして一覧に出る
                self.oboeru(sid)
                self.shimeru(x["session_id"])
        with JM.JOU:
            if any(YH.mijika(k) == i and (k in self.tanonda or x.get("pro")) for k, x in NE.N.items()):      # 本人のターミナルで、終わるように頼んである。ここからは閉じられない (soto.py が断る) ので、控えを消さない。消すと、終わったときに、どの一覧からも消える
                return
            self.nokori.pop(i, None)
            for sid in [k for k in NE.N if ma(k) and YH.mijika(k) == i]:
                NE.nuku(sid)
        for s in [s for s in list(self.soto.gb.seki.values()) if s.id == i and s.g.get("ne")] if self.hon._seki(i) else []:
            self.soto.gb.nuku(s.g["session_id"])      # 残すと、mycmux のタブを閉じたとたんに、次の取り直しまで、休んでいるセッションとして出る

    def hikitoru(self, i: str) -> dict[str, Any] | None:
        """文を送られる会話 i のタブが、休止などで起動していなければ、休んでいるセッションに替える。起動する直前に閉じるだけでは、起動するまでの何秒か、一覧から消える。替える物が無ければ None"""
        if self.hon.okuranai or not i:
            return None
        with self.hon._hitotsu(i):
            if self.hon._seki(i) or not (l := self.nete(i)) or NE.Nemuri.ugoiteru(l[0].sid):
                return None
            sid = l[0].sid
            self.yonda(i)
            with JM.JOU:
                if sid not in NE.N:
                    NE.ireru({sid: self.hikae(i, l[0].g)}, ma=3)
            self.dasu([sid])
            if w := self.tojite(sid, l, lambda: self.okita(l[0])):
                return {"ok": False, "w": ("この会話は、いま mycmux で動き出したので" if w == SAGYOU else w + "ので") + "、まだ送っていない。もう一度送る", "mata": 60, "matsu": "mycmux に残っているタブが閉じるのを待っている"}
            self.oeru(sid)
        return {"ok": True}

    def ima(self) -> dict[str, Any] | None:
        """画面に出す進み具合。n = まだの数、z = 始めたときの数、k = 移す前に本人が閉じた数、l = [[会話, まだ移せない理由], …]。済んだら、しばらくは n = 0 を返して知らせる"""
        l = list(self.nokori.items())
        return {"n": len(l), "z": self.zenbu, "k": self.kieta_n, "l": l} if self.zenbu and (l or time.time() - self.sunda < 60) else None

    def matsu(self, i: str) -> None:
        """会話 i をちょうど移していれば、終わるまで待つ。閉じかけのタブに文を送らないため"""
        if i and i == self.ima_no:
            with self.hon._hitotsu(i):
                pass

    # ---------- 移す ----------
    def mawaru(self) -> None:
        nai = 0                                  # 続けて何回、mycmux のプロセスが見つからなかったか。1 回だけなら、調べ損ねたのかもしれない
        while not self.hon.gb.tomare.is_set():
            try:
                nai = self.ikkai(nai) if self.hon.gb.t_ichiran else 0
            except Exception as e:               # noqa: BLE001  1 回の失敗で、止まらない
                self.hon.gb.sokoneta("mycmux から移す", e)
            self.yobu.wait(1 if nai == 1 else MA)
            self.yobu.clear()

    def miru(self) -> dict[str, None]:
        """見る会話。移す物と、閉じるように頼んだ結果がまだ分からない物と、2 つのプロセスで動いている物"""
        return dict.fromkeys([*self.nokori, *(YH.mijika(k) for k in [*(k for k in list(NE.N) if ma(k) == 3), *self.tanonda]), *(YH.mijika(k) for k in self.futa)])

    def ikkai(self, nai: int) -> int:
        """全部の会話を 1 歩ずつ進める"""
        self.hirou()
        if not (l := self.miru()):
            return 0
        nai = 0 if SO.mycmux_iru() else nai + 1
        if nai == 1:
            return nai
        if self.mikaki:
            self.mikaki = False
            self.hikaeru(nai > 0)
        for i in l:
            if i not in self.miru():             # ちょうど、やめた
                continue
            try:
                w = self.susumeru(i, nai > 0)
            except Exception as e:               # noqa: BLE001  1 本の失敗で、ほかを止めない
                self.hon.gb.sokoneta(f"移す {i}", e)
                w = "移せなかった。もう一度試している"
            with JM.JOU:
                if not w:
                    self.kieta_n += i in self.nokori and not any(YH.mijika(k) == i for k in [*(k for k in NE.N if not ma(k)), *NE.Nemuri.ugoku()])
                    self.sumi(i)
                elif i in self.nokori:
                    self.nokori[i] = w
        return nai

    def sumi(self, i: str) -> None:
        """会話 i は、もう見なくてよい"""
        self.kieta.pop(i, None)
        if self.nokori.pop(i, None) is not None:
            self.sunda = time.time()             # 全部済んだときの分。先に入れておかないと、画面が「移している途中」から急に消える

    def hirou(self) -> None:
        """移す物を足す。サーバーを起動し直す前に移していた物と、GoalDesk の物になったのに、mycmux に残っているか戻ってきたタブ"""
        h, g, now = self.hon.gb, self.soto.gb, time.time()
        with JM.JOU:
            NE.N.yominaosu()
            TABU.yominaosu()
            l = [YH.mijika(k) for k in NE.N if ma(k) in (1, 2)]
            aru = {x.get("agent_session_id"): x["session_id"] for x in h.tabu}
            futa: dict[str, list[dict[str, Any]]] = {}
            ugoku = NE.Nemuri.ugoku() if h.b else {}
            for y in h.tabu if h.b and not h.aya else []:
                if y.get("lifecycle") == "alive" and (sid := str(y.get("agent_session_id") or "")) in ugoku and not (y["session_id"] in h.tojita and h.t_tabu - float((TABU.get(sid) or {}).get("t") or 0) < FURUI):      # 閉じたばかりのタブが、まだ一覧に残っているだけの物は除く
                    futa.setdefault(sid, []).append(y)
                    if sid not in TABU:          # mycmux が動いていない間に、GoalDesk で続けていた会話。もう GoalDesk の物
                        self.oboeru(sid)
            self.futa = futa
            for sid, x in list(TABU.items()) if h.b and not h.aya else []:
                if sid not in aru:
                    if now - self.kieta.setdefault(sid, now) > KIERU:      # もう無い
                        self.kieta.pop(sid)
                        TABU.pop(sid)
                        TABU.nokosu()
                    continue
                self.kieta.pop(sid, None)
                if sid in futa:
                    continue
                if aru[sid] in h.tojita:
                    if h.t_tabu - x["t"] < FURUI:
                        continue
                    h.tojita.discard(aru[sid])
                if not x.get("yame"):
                    l.append(YH.mijika(sid))
            if n := [i for i in dict.fromkeys(l) if i not in self.nokori]:
                self.tasu(n)
            # mycmux が終わったときに、すぐ画面に出せるように、休んでいるセッションの側でも、少しずつ読んでおく
            g.utsutta |= set([i for k in NE.N if ma(k) and (i := YH.mijika(k)) in (g.shitteru or ()) and i not in g.utsutta][:3])

    def susumeru(self, i: str, owatta: bool) -> str:
        """会話 i を 1 歩進める。まだなら、その理由。移したか、見なくてよくなれば空。owatta = mycmux が終わっている"""
        if (w := HH.susumu(self, i)) is not None:
            return w
        h, now = self.hon.gb, time.time()
        s = None if owatta else self.hon._seki(i)
        l = [] if owatta or s else self.nete(i)
        sid = s.sid if s else l[0].sid if l else next((k for k in [*NE.N, *TABU] if YH.mijika(k) == i), "")
        if not sid and i in self.nokori and now - self.kieta.setdefault(i, now) < KIERU:      # 本人が閉じたか、一覧を読み損ねた
            return self.nokori[i] or SAGYOU
        if owatta:
            if ma(sid):
                if (x := self.hikae(i, {})).get("mo"):      # 待っている間に、モデルを替えたかもしれない
                    NE.shirusu(sid, mo=x["mo"], ef=x["ef"])
                self.oeru(sid, False)            # mycmux を起動し直している途中かもしれない。予約のための起動は、見回りに任せる
            return ""
        if h.aya or not sid:                     # 一覧を読めていないか、もう何も無い
            self.kieta.pop(i, None)
            return sid and (self.nokori.get(i) or SAGYOU)
        futago = self.futa.get(sid)
        if s and not futago and i in self.nokori:
            self.kieta.pop(i, None)
            return self.utsusu(s)
        with self.hitotsu(i) as ok:
            if not ok:
                return SAGYOU
            if futago:
                return self.futago(sid, futago)
            ikiru = any(x.get("agent_session_id") == sid and x.get("lifecycle") == "alive" and x["session_id"] not in h.tojita for x in h.tabu)      # GoalDesk の方を止めたすぐあと (modosu) は、まだ s が無い
            if s or ikiru or l and i not in self.nokori:      # 閉じるように頼んだが、移す物ではない。いつまでも残っていれば、mycmux の物に戻す
                if now - self.kieta.setdefault(i, now) < AKIRAME:
                    return SAGYOU
                NE.nuku(sid)
            elif l:
                self.kieta.pop(i, None)
                return self.utsusu_nete(l)
            elif ma(sid) == 1 and not NE.Nemuri.ugoiteru(sid):      # タブが無い。まだ頼んでいないので、本人が mycmux で閉じた
                if now - self.kieta.setdefault(i, now) < KIERU:
                    return self.nokori.get(i) or SAGYOU
                NE.nuku(sid)
            elif ma(sid):                        # 頼んだとおりに閉じた
                self.oeru(sid)
        return ""

    @contextlib.contextmanager
    def hitotsu(self, i: str) -> Iterator[bool]:
        """この間は、会話 i に文を送らせない。ちょうど何かを送っていれば False"""
        j = self.hon._hitotsu(i)
        if not j.acquire(blocking=False):
            yield False
            return
        try:
            self.ima_no = i
            yield True
        finally:
            self.ima_no = ""
            j.release()

    def hima(self, s: US.Seki, pid: int, toi: bool = False) -> str:
        """タブ s のプロセスの側から見て、閉じてよいか。まだなら、その理由。toi = 質問を開いたまま移せる"""
        if not pid:
            return NAI
        if AS.claude_gata(s.ai):
            o = JM.claude_ima(pid)
            ok = o.get("status") in ("idle", "waiting") and time.time() - (o.get("statusUpdatedAt") or 0) / 1000 > OCHITSUKU
        else:                                    # 本人のターミナルの物は、会話の記録だけで決める (mada)
            ok = bool(s.g.get("soto")) or any(x["session_id"] == s.g["session_id"] and x.get("ui_state") in ("idle", "done") for x in self.tabu_ima(s.sid) or [])
        if not ok:
            return SAGYOU
        t = (self.soto.td if s.g.get("soto") else self.hon)._te(s)
        r = "" if s.g.get("utsu") else t.ran()   # Mac では、ほかのターミナルの画面を読めない。押したときの知らせに、書きかけは消えると出す (kabe.js)
        if r and r.strip() not in ("/exit", "/quit") or r is None and not toi:      # 終わらせるコマンドだけなら、書きかけではない
            return "入力欄に書きかけがある" if r else "確認か一覧が開いている"
        return (kotaekake(t) if r is None else "") or (SAGYOU if NE.ko_iru(pid) else "")

    def hoka_no(self, s: US.Seki, pid: int) -> str:
        """Codex のプロセス pid が、別の会話を開いているか。終わらせると、そちらが消える。調べるのに何秒もかかることがあるので、開いていた物は、30 秒おきに見る"""
        t, w = self.hoka.get(pid, (0.0, ""))
        if time.time() - t > 30:
            r = SS.codex_dake(pid, s.k.path, hajimari(pid)) if s.k else None
            w = "" if r else HOKA_FUMEI if r is None else HOKA_ARU
            self.hoka[pid] = (time.time() if w else 0.0, w)
        return w

    def mada(self, s: US.Seki, pid: int) -> str:
        """まだ移せない理由。移してよければ空"""
        if (w := self._mada(s, pid)) or s.ai != "Codex" or (w := self.hoka_no(s, pid)):
            return w
        (self.soto if s.g.get("soto") else self.hon).gb.hitotsu(s)      # 調べている間に、次の番が始まったかもしれない
        return self._mada(s, pid)

    def _mada(self, s: US.Seki, pid: int) -> str:
        k = s.k
        if s.kazu > 1:
            return "同じ会話のタブが 2 つある"
        if not k or not pid:
            return NAI
        if AS.claude_gata(s.ai) and k.saigo < hajimari(pid):      # 途中の番は、前のプロセスの物。mycmux を起動し直すと、見えているタブは続きから開き、何もせずに待っている
            return self.hima(s, pid)
        toi = k.toi_hiraki() and set(k.aki) <= {k.toi["id"]}      # type: ignore[index]  # 質問は、移したあとも画面に残り、そこで答えられる
        if not toi and (s.kaku[0] or AS.claude_gata(s.ai) and JM.claude_ima(pid).get("status") == "waiting"):
            return KAKUNIN
        if toi and s.ai == "Codex" and not k.owatta:
            return "質問に答えて、作業が終わると移る"      # Codex は、質問を出したまま作業を続ける
        if isinstance(k, YH.Codex):              # 起動してすぐに始めた裏のコマンド。hima の数え方では、一緒に始まった MCP サーバーなどと見分けられない
            t0 = hajimari(pid)
            if k.ura_mita != pid:                # サーバーを起動し直すと、記録は 3 時間前からしか読まない
                for x, t in YH.ura_codex(k.path, t0, t0 + 900).items():
                    k.ura.setdefault(x, t)
                k.ura_mita = pid
            if (l := [t - t0 for t in list(k.ura.values()) if t > t0]) and NE.ko_iru(pid, min(l) - 5):
                return SAGYOU
        if not toi and (not k.owatta or k.aki) or k.hai or s.gata.get("ag") or time.time() - k.saigo < OCHITSUKU:
            return SAGYOU                        # 番が終わったすぐあとは、待たせていた文で、次の番が始まることがある
        return self.hima(s, pid, toi)

    def utsusu(self, s: US.Seki) -> str:
        """mycmux で動いている 1 本を移す。まだ移せなければ、その理由を返す"""
        pid, x, mo = pid_of(s), NE.N.get(s.sid) or {}, moderu(s)
        if ma(s.sid) == 1 and mo.get("mo") and any(v and x.get(k) != v for k, v in mo.items()):      # 待っている間に、モデルを替えた
            NE.shirusu(s.sid, **mo)
        if w := self.mada(s, pid) or self.dame(s, pid):
            return w
        with self.hitotsu(s.id) as ok:
            return self._utsusu(s, pid) if ok else SAGYOU

    @staticmethod
    def dame(s: US.Seki, pid: int) -> str:
        """手が空いていても移せない理由。移してよければ空"""
        if s.k and AS.claude_gata(s.ai) and "loop" in NE.yotei(s.k.path):
            return "決めた時刻に動く予約がある"
        if betsu(s, pid):
            return "別のアカウントで起動している"
        if na := HT.tsugenai(s.ai.lower(), psutil.Process(pid).cmdline()):
            return f"起動のときの指定 ({na}) を、GoalDesk では引き継げない"
        if not NE.hirakeru(s.ai.lower(), s.sid):
            return "会話の記録が見つからない"
        return SAGYOU if s.k and AS.claude_gata(s.ai) and time.time() - NE.sabu_saigo(s.k.path) < SABU else ""

    def owaraseru(self, s: US.Seki, pid: int, b: str, tomeru: bool) -> str:
        """Mac で、本人が、ターミナル b の会話 s に文を送ったか、止めた (soto.Jibun.utsusu)。すぐに終わらせて、休んでいるセッションにする。できなければ、画面に返す文。tomeru = 作業中でも止める"""
        n, m = ("止めて", "止める") if tomeru else ("送って", "送る")
        y = HH.yousu(s, pid)
        self.soto.gb.hitotsu(s)                  # 記録を、いまの分まで読む
        if not tomeru and self.soto.td.isogashii(s, pid):
            return SO.ISOGASHII.format(b)
        w = self.dame(s, pid) or (self.hoka_no(s, pid) if s.ai == "Codex" else "") or (SAGYOU if NE.ko_iru(pid) else "")      # 記録が大きいと、予約を調べるのに 20 秒近くかかる
        if w and w != SAGYOU:
            return f"{w}ので、{n}いない。{b} で{m}"
        if w and not tomeru:
            return SO.ISOGASHII.format(b)
        w = HH.sugu(self, s, pid, y, tomeru)
        if w == SAGYOU:                          # 調べている間に、番が始まったか、本人が別の会話を開いた。何もしていない
            return f"{b} では、もう別の会話を開いている。まだ止めていない" if tomeru else SO.ISOGASHII.format(b)
        return f"{b} のセッションに、終わるように頼んだが、まだ終わらない。終わると GoalDesk に移るので、そのあとで{m}" if w else ""

    def _utsusu(self, s: US.Seki, pid: int) -> str:
        """先に GoalDesk の側へ足してから、タブを閉じる。どこで止まっても、会話が一覧から消えないように"""
        g, t0, o = self.soto.gb, JM.umare(pid), hikitsugu(s, pid)
        g.utsusu(s.id)                           # 名前・ゴール・言葉・報告を引き継ぐ
        self.yonda(s.id)
        with JM.JOU:
            if s.id not in self.nokori:          # ちょうど、やめた
                return SAGYOU
            NE.ireru({s.sid: o}, oko=0, **({} if jibun(s.sid) else {"ma": 1}))
        g.utsutta.add(s.id)
        g.ichiran()
        if t := g.seki.get(s.sid):
            g.hitotsu(t)
        if w := self.tojite(s.sid, [s], lambda: self.mada(s, pid) or self.yameta(s.id)):      # ここまでに何秒もかかることがある。その間に動き出していれば、閉じない
            return w
        self.kirikaeru(s.sid)
        if not OK.matsu(lambda: not JM.iru(pid, t0), 15, .3):      # タブを閉じても終わらない。残すと、続きを起動したときに、同じ会話が 2 つのプロセスで開く
            with contextlib.suppress(OSError):
                os.kill(pid, 9)
        self.oeru(s.sid)
        return ""

    def utsusu_nete(self, l: list[US.Seki]) -> str:
        """起動していないタブ l (同じ会話) を移す。プロセスが無いので、閉じるだけ"""
        s = l[0]
        with JM.JOU:
            if s.id not in self.nokori:          # ちょうど、やめた
                return SAGYOU
            if ma(s.sid):
                NE.shirusu(s.sid, ma=1)
            elif not jibun(s.sid) and s.sid not in TABU:      # TABU にあるのに控えが無いのは、本人が GoalDesk で閉じた物。タブを閉じるだけで、一覧には戻さない
                NE.ireru({s.sid: self.hikae(s.id, s.g)}, ma=1)
        self.dasu([s.sid])
        if w := self.tojite(s.sid, l, lambda: self.okita(s) or self.yameta(s.id)):
            return w
        self.oeru(s.sid)
        return ""

    def yameta(self, i: str) -> str:
        return "" if i in self.nokori else SAGYOU

    def okita(self, s: US.Seki) -> str:
        """起動していなかったタブ s の会話を、本人が mycmux で開いたか。画面に出している一覧は古いことがあるので、閉じる直前に聞き直す"""
        l = self.tabu_ima(s.sid)
        if l is None:
            return KOTAENAI
        ugoku = any(x.get("lifecycle") == "alive" for x in l) or AS.claude_gata(s.ai) and not NE.Nemuri.ugoiteru(s.sid) and JM.hiraiteru(s.sid)
        return SAGYOU if ugoku else ""

    def tojite(self, sid: str, l: list[US.Seki], mada: Callable[[], str]) -> str:
        """会話 sid のタブ l を閉じる。まだなら、その理由。mada = 閉じる直前の見直し"""
        ok: bool | None = False
        with JM.JOU:
            if ma(sid) == 1:
                NE.shirusu(sid, ma=2)
        try:
            for s in l:
                ok = False
                if w := mada():
                    return w
                if not (ok := self.shimeru(s.g["session_id"])):
                    return TOJINAI
            return ""
        finally:
            if not ok:
                self.nokotta(sid, ok)

    def nokotta(self, sid: str, ok: bool | None) -> None:
        """会話 sid のタブを閉じられなかった (False) か、閉じたかが分からない (None)"""
        i = YH.mijika(sid)
        with JM.JOU:
            if not ma(sid):                      # もう GoalDesk の物
                return
            if ok is None:
                NE.shirusu(sid, ma=2 if i in self.nokori else 3)
            elif i in self.nokori:
                NE.shirusu(sid, ma=1)
            else:
                NE.nuku(sid)

    def futago(self, sid: str, l: list[dict[str, Any]]) -> str:
        """GoalDesk が動かしている会話が、mycmux でも動いている (mycmux を起動し直すと、見えているタブは自動で続きから動く)。進んでいる方だけを残す。
        ふつうは GoalDesk の方。画面と文の相手にして (Genba.jibun)、mycmux の方は、手が空いていれば閉じる。本人が mycmux で会話を進めていれば、mycmux の方を残す。GoalDesk の方は、その分を知らない"""
        g, pid = self.soto.gb, NE.Nemuri.ugoiteru(sid)
        t = g.seki.get(sid)
        if not pid or not t or not t.k:          # ちょうど終わったか、一覧にまだ出ていない
            return SAGYOU
        g.hitotsu(t)
        naka = JM.hontai(pid)                    # claude-codex は、起動した物の中で Claude が動く
        for x in l:
            s = US.Seki(x, sid, None)
            p = pid_of(s)
            if okure(t.k, naka) or hima_da(naka) and JM.claude_ima(p).get("status") == "busy":
                if hima_da(naka) and not NE.ko_iru(naka) and not sabu_iru(t.k, naka) and self.soto.td.neru.kara(t.g["session_id"]):
                    self.modosu(t, pid, l)
                return SAGYOU
            if w := self.hima(s, p):
                return w
            if sabu_iru(t.k, p):
                return SAGYOU
            if not self.shimeru(x["session_id"]):
                return TOJINAI
        self.oboeru(sid)
        return ""

    def modosu(self, t: US.Seki, pid: int, l: list[dict[str, Any]]) -> None:
        """会話 t を動かしている GoalDesk のプロセス pid を止めて、mycmux のタブ l の物に戻す。移している途中なら、このあと、ふつうに移す"""
        if self.soto.td.neru.nemuru(t, lambda _: pid if hima_da(JM.hontai(pid)) else 0, oko=0, ma=1 if t.id in self.nokori else 3):
            with JM.JOU:
                TABU.pop(t.sid, None)
                TABU.nokosu()
            self.hon.gb.tojita -= {x["session_id"] for x in l}

    def kirikaeru(self, sid: str) -> None:
        """画面に出す物を、mycmux の分から GoalDesk の分に替える"""
        with SO.JOU:
            if self.soto.jun:
                self.soto.kawatta([i for i in self.soto.jun if i != YH.mijika(sid)])

    def oeru(self, sid: str, okosu: bool = True) -> None:
        """会話 sid を、GoalDesk の休んでいるセッションにする。okosu = 決めた時刻に動く予約があれば、すぐに起動し直す"""
        i = YH.mijika(sid)
        self.kirikaeru(sid)
        self.yonda(i)
        self.oboeru(sid)
        with JM.JOU:
            NE.shirusu(sid, ma=None, pro=None)
            self.sumi(i)
        print(time.strftime("%m/%d %H:%M:%S"), "移した", i, flush=True)
        if okosu and (t := self.soto.gb.seki.get(sid)):
            try:
                self.soto.td.neru.okoshite_oku(t)
            except Exception as e:               # noqa: BLE001  見回りがまた試す
                self.hon.gb.sokoneta(f"予約のために起動し直す {i}", e)
