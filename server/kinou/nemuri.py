"""休んでいるセッション。会話は一覧に残したまま、プロセスだけを止めておく。

GoalDesk が起動したセッション (jimae.py) のうち、手が空いて 1 時間たった Claude のプロセスを止める。1 本が、待っているだけで 100MB ほど使い続けるため。
返事を送るか、ターミナルを開くと、同じ会話の続きから起動し直す。PC の再起動や異常終了で消えたセッションも、ここに移して一覧に残す。

data/neru.json   {会話の番号: {ai, na, cwd, mo, ef, ken, env, t: 止めた時刻, oko, ma}}。ai から env までは、jimae.json から引き継ぐ
                 oko = 決めた時刻に動く予約があるので、頼まれなくても起動し直す。0 = 予約が残っているかを、まだ調べていない。1 から = 起動を試した回数 + 1
                 dame = 3 回試しても起動できないと分かった時刻
                 ma  = mycmux のタブが、まだあるかもしれない (hikkoshi.py)。1 = まだ mycmux の物。2・3 = 閉じるように頼んだ
                 pro = 本人のターミナルで、終わるように頼んだプロセスの [番号, 始まった時刻] (hikkoshi_hoka.py)
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import ai_shurui as AS
import jimae as JM
import kako
import kotoba as KO
import kura as KU
import moderu as MO
import okuri as OK
import psutil
import soto_shita as SS
import todokeru as TO
import ugoku_seki as US
import yomu as Y
import yomu_hoka as YH
from hikae import Hikae

if TYPE_CHECKING:
    from soto import Genba, Jibun

P = kako.DATA / "neru.json"
MACHI = 3600                                     # 手が空いてから止めるまでの秒。mycmux が手の空いたセッションを止めるまでの時間と同じ。短くしても usage は余計に減らない (止めて 1 時間以内に続けた 55 回のうち 54 回は、前の分を prompt cache から読めた) が、起動し直しは増える
KAN = 60                                         # 止めてよい物が無いかを見る間隔 (秒)
NAGASA = 30_000                                  # 起動の引数に入れてよい字数。Windows は、全部で 32,767 字まで。残りは、CLI の場所とほかの引数の分
HIKITSUGU = ("ai", "na", "cwd", "mo", "ef", "ken", "env")
TOCHUU = "作業の途中で、セッションのプログラムが終わった"
YOYAKU_DAME = "決めた時刻に動く予約があるが、セッションを起動できなかった"
N = Hikae(lambda: P, str, lambda: JM.YOMUDAKE)


def ireru(l: dict[str, dict[str, Any]], **shirushi: Any) -> None:
    """会話 l (会話の番号 → HIKITSUGU の中身) を、休んでいる物に足す。shirushi = oko・ma・pro"""
    with JM.JOU:
        N.yominaosu()
        N.update({i: {k: x[k] for k in HIKITSUGU if x.get(k)} | {"t": time.time()} | shirushi for i, x in l.items()})
        N.nokosu()


def shirusu(sid: str, **shirushi: Any) -> bool:
    """控えの中身を書き換える。None なら外す。控えが無ければ False"""
    with JM.JOU:
        N.yominaosu()
        if sid not in N:
            return False
        N[sid] = {k: v for k, v in (N[sid] | shirushi).items() if v is not None}
        N.nokosu()
        return True


def nuku(sid: str) -> None:
    with JM.JOU:
        N.yominaosu()
        if N.pop(sid, None):
            N.nokosu()


def nazukeru(sid: str, na: str) -> None:
    with JM.JOU:
        N.yominaosu()
        if sid in N:
            N[sid]["na"] = na
            N.nokosu()


def sid_of(p: str) -> str:
    """席の番号が休んでいるセッションの物なら、その会話の番号"""
    return p.split(":")[1] if p.startswith("neru:") else ""


def hirakeru(ai: str, sid: str) -> bool:
    """続きから開ける会話か。何も話さないまま終わった会話は、記録が無いので開けない"""
    return bool(next((AS.NE[US.AI_NA[ai]] / "projects").glob(f"*/{sid}.jsonl"), None) if AS.claude_gata(US.AI_NA[ai]) else YH.basho(US.AI_NA[ai], sid))


def narabe(iru: set[str]) -> list[dict[str, Any]]:
    """休んでいるセッションを、一覧と同じ形で返す。iru = いま動いている会話。動き出した物は控えから外し、プロセスが消えた物は控えに足す"""
    with JM.JOU:
        N.yominaosu()
        kawaru, okita, ikiru = False, {}, JM.ikiteru()      # okita = 起動したが、CLI がまだ会話を開いていない物
        for pid, x in list(JM.D.items()):
            sid = str(x.get("sid") or "")
            if not sid or x.get("ura"):
                continue
            if pid in ikiru:
                if sid not in iru:
                    okita[sid] = pid
                elif sid in N and not JM.YOMUDAKE:
                    N.pop(sid)
                    kawaru = True
            elif not JM.YOMUDAKE:
                JM.D.pop(pid)
                kawaru = True
                if sid not in N and hirakeru(x["ai"], sid):
                    N[sid] = {k: x[k] for k in HIKITSUGU if x.get(k)} | {"t": time.time(), "oko": 0}
        if kawaru:                               # 先に N を残してから、起動した物の控えを消す。間で止まっても、どちらかには残る
            N.nokosu()
            JM.D.nokosu()
        r = []
        for s, x in [*N.items(), *((s, JM.D[i]) for s, i in okita.items() if s not in N)]:      # 後の方は、動いているのに、どの会話を開いているかを確かめられなかった物
            if s not in iru:
                i = okita.get(s)
                r.append({"session_id": f"soto:{i}:{JM.D[i]['t']}" if i else f"neru:{s}:{round(x['t'])}", "agent_kind": x["ai"], "agent_session_id": s, "lifecycle": "alive", "ui_state": "idle" if s in N and not x.get("ma") else "", "attention": "", "na": x.get("na") or "",
                          "cwd": str(x.get("cwd") or "").replace("\\", "/"), "workspace": {"name": ""}, "soto": JM.NA, "tsu": f"ji:{s}", "yomu": 0, "utsu": 0, "ji": 1, **({} if i else {"ne": 1})})
        return r


def tomatta(gb: Genba, s: US.Seki) -> None:
    """プロセスが無いので、途中だった作業と裏の作業は、もう続いていない。作業の途中だったら、止まった知らせとして出す"""
    k, z = s.k, gb.z.get(s.id)
    if not k or not k.hai and (k.owatta or k.toi_hiraki()) or (N.get(s.sid) or {}).get("ma") or Nemuri.ugoiteru(s.sid):      # mycmux でまだ動いているか、起動し直したばかりで一覧がまだ古い
        return
    k.hai.clear()
    if not k.owatta and not k.toi_hiraki():
        k.owatta, k.tometa = True, bool((N.get(s.sid) or {}).get("tome"))      # tome = 本人が、Mac のほかのターミナルの会話を「止める」で終わらせた
        k.aki.clear()
        if z and not k.tometa:
            with gb.jou:
                n = len(z["rep"])
                z["rep"].append([round(KU.mi(k.saigo), 1), TOCHUU, 1])
                gb.ver += 1
                _, kara, teisei = gb.rver.get(s.id, (0, n, 0))
                gb.kver[s.id], gb.rver[s.id] = gb.ver, (gb.ver, min(n, kara), teisei)


def kasaneru(gb: Genba, s: US.Seki, r: dict[str, Any]) -> dict[str, Any]:
    """画面に渡す中身 r に、休んでいる印と、次に起動するときのモデルを重ねる。予約のために起動できなかったときは、止まった知らせも重ねる"""
    x = N.get(s.sid) or {}
    dame = {"st": "kire", "q": YOYAKU_DAME, "at": x["dame"], "mita": gb.mita.get(s.id, 0) >= x["dame"], "fs": []} if x.get("dame") and r["st"] not in ("toi", "mon", "kire") else {}
    return {**r, "yasu": 1, **({"mid": x["mo"], "mo": MO.na(x["mo"]), "ef": x.get("ef") or ""} if x.get("mo") else {}), **dame}


# ---------- 休ませてよいか ----------
CRON = re.compile(rb'"toolUseResult":\{"id":"(\w+)","humanSchedule":"(?:[^"\\]|\\.)*","recurring":(true|false),"durable":(?:true|false)(?:,"nextFireAt":(\d+))?(?:,"maxAgeMs":(\d+))?')
KESHITA = re.compile(rb'"content":"Cancelled job (\w+)')
OKIRU = re.compile(rb'"toolUseResult":\{"scheduledFor":(\d+)')      # 取り消すと 0 になる
KIGEN = 30 * 86400                               # くり返しの予約が、作ってから消えるまでの秒。記録に maxAgeMs があれば、そちら


@dataclass
class Yoyaku:
    """会話の記録に書いてある予約。記録は大きいと 2GB あるので、前に読んだ所 (off) から先だけを、小分けに読む"""
    off: int
    cron: dict[bytes, float] = field(default_factory=dict)      # CronCreate の番号 → いつまで残るか。1 回だけの物は、動く時刻
    loop: float = 0                              # ScheduleWakeup で、次に動く時刻。残るのは、最後に決めた 1 つだけ

    def susumu(self, p: Path) -> None:
        with open(p, "rb") as f:
            f.seek(self.off)
            while b := f.read(Y.KAI):
                if not b.endswith(b"\n"):
                    b += f.readline()
                n = b.rfind(b"\n") + 1           # 書いている途中の行は、次に読む
                self.miru(b, n)
                self.off += n
                if n < len(b):
                    return
                time.sleep(.01)                  # 探している間は、ほかのスレッドが動けない

    def miru(self, b: bytes, n: int) -> None:
        if b.find(b'"humanSchedule"', 0, n) >= 0:
            for m in CRON.finditer(b, 0, n):
                ts = Y.TS.search(b, b.rfind(b"\n", 0, m.start()) + 1, b.find(b"\n", m.end()))
                self.cron[m[1]] = (Y.epoch(ts[1].decode() + "Z") if ts else time.time()) + int(m[4] or KIGEN * 1000) / 1000 if m[2] == b"true" else int(m[3] or 0) / 1000
        if b.find(b'"content":"Cancelled job ', 0, n) >= 0:
            for m in KESHITA.finditer(b, 0, n):
                self.cron.pop(m[1], None)
        if b.find(b'"scheduledFor"', 0, n) >= 0:
            for m in OKIRU.finditer(b, 0, n):
                self.loop = int(m[1]) / 1000


YOTEI: dict[Path, Yoyaku] = {}
JOU_Y = threading.Lock()


def yotei(p: Path) -> set[str]:
    """決めた時刻に自分で動き出す予約の、残っている種類。プロセスを止めると、その時刻に動かない。cron = CronCreate (続きから起動し直すと、予約も戻る)、loop = ScheduleWakeup (戻らない)"""
    now = time.time()
    with JOU_Y:
        y = YOTEI.get(p)
        if not y or p.stat().st_size < y.off:
            y = YOTEI[p] = Yoyaku(YH.ichi("Claude", p, now - KIGEN))
        y.susumu(p)
        return {na for na, t in (("cron", max(y.cron.values(), default=0)), ("loop", y.loop)) if t > now - 600}      # 動くのは、決めた時刻から何分か遅れることがある


def sabu(p: Path) -> Iterator[Path]:
    """会話 p のサブエージェントの記録と、Workflow のフォルダ。裏で動くサブエージェントは Claude の中で動くので、プロセスでは見分けられない"""
    d = p.with_suffix("") / "subagents"
    for w in ("agent-*.jsonl", "workflows/*", "workflows/*/agent-*.jsonl"):
        yield from d.glob(w)


def sabu_saigo(p: Path) -> float:
    """会話 p のサブエージェントの記録に、最後に書かれた時刻。無ければ 0"""
    return max((x.stat().st_mtime for x in sabu(p)), default=0.0)


def ko_iru(pid: int, kara: float = 90) -> bool:
    """Claude の下で、コマンドや、ほかのプログラムが動いているか。ターミナルの本体 (conhost) と、Claude が自分で使う検索のプロセスと、起動したときに一緒に始まる物 (MCP サーバーなど) は数えない。
    kara = 起動してからこの秒のあとに始まった物だけを数える"""
    try:
        p = psutil.Process(pid)
        return any(x.name().lower() != "conhost.exe" and x.create_time() - p.create_time() > kara and "--ant-search-server" not in x.cmdline() for x in p.children())
    except psutil.Error:
        return True


def okosenai(e: Exception) -> OK.Kotowari:
    """起動できなかったときの答え。CLI が入っていない・ほかのプロセスが開いている、などの理由が分かっていれば付ける"""
    return OK.Kotowari("セッションを起動できなかったので、送っていない" + "".join("。" + w for w in str(e).split("rejected the request: ")[1:]), str(e))


class Nemuri:
    """手の空いたセッションを休ませ、頼みが来たら起動し直す。td = この PC でセッションを起動する役 (soto.Jibun)"""

    def __init__(self, td: Jibun) -> None:
        self.td, self.gb = td, td.gb
        self.mite: dict[str, float] = {}         # 会話 → 最後に、ターミナルを見たか、頼みを受けた時刻
        self.okita: dict[str, float] = {}        # 会話 → ターミナルを開いて起動した時刻
        self.tameshita: dict[str, float] = {}    # 予約のある会話 → 最後に起動を試した時刻

    # ---------- 休ませる ----------
    def mawaru(self) -> None:
        while True:
            time.sleep(KAN)
            for s in list(self.gb.seki.values()):
                try:
                    if s.g.get("ne"):
                        self.okoshite_oku(s)
                    elif self.yoi(s):
                        self.nemuru(s)
                except Exception as e:          # noqa: BLE001  1 本の失敗で、ほかを止めない
                    self.gb.sokoneta(f"休ませる {s.id}", e)

    def aite_iru(self, s: US.Seki) -> int:
        """手が空いて MACHI 秒たっていれば、プロセスの番号。軽い見分けだけ"""
        g, k, now = s.g, s.k, time.time()
        if not g.get("ji") or g.get("ne") or s.ai != "Claude" or not k or not k.owatta or k.toi_hiraki() or k.aki or k.hai or s.gata.get("ag") or now - self.mite.get(s.id, 0) < min(300, MACHI):
            return 0
        pid = int(g["session_id"].split(":")[1])
        o = JM.claude_ima(pid)
        return pid if o.get("status") == "idle" and o.get("sessionId") == s.sid and now - max(float(o.get("statusUpdatedAt") or now * 1000) / 1000, k.saigo) > MACHI else 0

    def yoi(self, s: US.Seki) -> bool:
        """プロセスを止めてよいか。少しでも続きがありそうなら、止めない"""
        pid = self.aite_iru(s)
        return bool(pid and s.k and not ko_iru(pid) and time.time() - sabu_saigo(s.k.path) > MACHI and not yotei(s.k.path) and self.kara(s.g["session_id"]))

    def kara(self, p: str) -> bool:
        """入力欄が出ていて、何も書かれていないか。一覧や確認が開いているときも、止めない"""
        self.gb.b.kakikake(p)                    # 欄の頭に戻した書きかけは、これで見える
        r = self.gb.b.te("yomu", p)
        y, x = r["kasoru"]
        return 0 <= y < len(r["l"]) and x <= 2 and bool(re.match(r"\s*[❯›>](?:\s|$)", r["l"][y]))

    def nemuru(self, s: US.Seki, aite: Callable[[US.Seki], int] | None = None, **shirushi: int) -> bool:
        """プロセスを止める。aite = 止めてよければ、プロセスの番号を返す物。shirushi = 控えに付ける印 (ireru)"""
        j = self.td._hitotsu(s.id)
        if not j.acquire(blocking=False):        # ちょうど、何かを送っている
            return False
        try:
            with JM.JOU:
                pid = (aite or self.aite_iru)(s)      # 調べている間に、頼みが来たかもしれない
                x = JM.D.get(pid)
                if not x or x.get("sid") != s.sid:
                    return False
                ireru({s.sid: x}, **shirushi)
                JM.tojiru(pid, JM.hitotoori())
            print(time.strftime("%m/%d %H:%M:%S"), "休ませた", s.id, flush=True)
            self.gb.ichiran()                    # 一覧の取り直しを待つ間に送られた文が、止めたプロセスへ向かわないように
            return True
        finally:
            j.release()

    # ---------- 起動し直す ----------
    def okoshite_oku(self, s: US.Seki) -> None:
        """予約が残っている会話を起動し直す。起動するまで、1 分ごとに試す。3 回失敗したら、一覧のそのセッションに出し、あとは 10 分ごとに試す"""
        x, now = N.get(s.sid) or {}, time.time()
        n = x.get("oko")
        if n is None or x.get("ma") or s.k and s.k.toi_hiraki() or self.ugoiteru(s.sid):      # 質問を開いている間は、予約の時刻が来ても、Claude は動き出さない。答えると起動し直すので、予約もそこで戻る
            return
        if not n and not (AS.claude_gata(s.ai) and s.k and "cron" in yotei(s.k.path)):
            shirusu(s.sid, oko=None)
            return
        if n > 3 and not x.get("dame"):
            shirusu(s.sid, dame=round(now))
        if n > 3 and now - self.tameshita.get(s.sid, 0) < 600:
            return
        self.tameshita[s.sid] = now
        shirusu(s.sid, oko=max(n, 1) + 1)
        self.okosu(s)

    def okosu(self, s: US.Seki, bun: str = "") -> int:
        """続きから起動して、プロセスの番号を返す。bun = 起動してすぐに渡す文。もう動いていれば 0"""
        if self.ugoiteru(s.sid):
            return 0
        self.gb.b.mae(s.sid)                     # mycmux とのやりとりと、下の待ちは、一覧を止めないように、鍵の外でする
        if AS.claude_gata(s.ai):
            JM.matsu_tojiru(s.sid)               # 止めたばかりのプロセスが、まだ終わっていないことがある
        elif s.ai == "Codex":
            SS.matsu_codex(s.sid)
        with JM.JOU:
            N.yominaosu()
            x = N.get(s.sid)
            if not x or self.ugoiteru(s.sid):
                return 0
            ai, mo, ef = s.ai, str(x.get("mo") or ""), str(x.get("ef") or "")
            if self.td.kitei and mo:             # 起動の引数でも、既定のモデルが変わる物がある
                self.td.kitei.erabu(ai, mo, MO.na(mo), ef)
            m = MO.kidou(ai, mo, ef)
            a = {"cwd": x.get("cwd"), "label": x.get("na"), "kengen": x.get("ken"), "env": x.get("env"), "sid": s.sid, "bun": bun, "mita": 1}
            a |= {"commandArgv": ["agy", "--conversation", s.sid, *(["--model", m["model"]] if m else [])]} if ai == "agy" else {"target": x["ai"], "resumeSessionId": s.sid, **m}
            return int(self.gb.b.send_request("pane.spawn_tab", a)["sessionId"].split(":")[1])

    @staticmethod
    def ugoku() -> dict[str, int]:
        """この画面から起動して、いま動いている会話 → プロセスの番号"""
        ikiru = JM.ikiteru()
        return {str(x["sid"]): i for i, x in list(JM.D.items()) if i in ikiru and x.get("sid") and not x.get("ura")}

    @staticmethod
    def ugoiteru(sid: str) -> int:
        """会話 sid を動かしているプロセス (この画面から起動した物) の番号。無ければ 0"""
        return Nemuri.ugoku().get(sid, 0)

    def tsukete(self, s: US.Seki, bun: str) -> bool:
        """文を付けて起動する (Claude だけ)。入力欄が使えるのを待って字を打つより早く、途中で止まる所も少ない。文が長いか、もう動いていれば、何もせずに False"""
        if s.ai != "Claude" or not s.k or len(subprocess.list2cmdline([*((N.get(s.sid) or {}).get("ken") or []), bun]).encode("utf-16-le")) // 2 > NAGASA:      # 引用符や絵文字は、1 字が 2 字分になる
            return False
        l = [y for y in self.td.okutta.get(s.id, []) if time.time() - y[1] < 300]
        self.td.okutta[s.id] = [*l, [OK.tsumeru(bun), time.time(), s.k.path.stat().st_size, 0]]
        try:
            pid = self.okosu(s, bun)
        except Exception as e:
            self.td.okutta[s.id] = l
            raise okosenai(e) from e
        if not pid:
            self.td.okutta[s.id] = l
            return False
        t = time.time()
        while time.time() - t < 90:
            if self.td._itta(s, bun, self.td._te(s), .5):
                return True
            if pid not in JM.ikiteru():
                self.td.okutta[s.id] = l
                raise OK.Kotowari("セッションが、起動してすぐに終わった。まだ送っていない")
        raise OK.Kotowari("セッションは起動したが、文が入ったかを確かめられない。「ターミナルを見る」で、確認が出ていないかを見る", "", True)

    def hiraku(self, s: US.Seki) -> str:
        """起動して、入力欄が使えるようになるまで待つ。席の番号を返す"""
        try:
            pid = self.okosu(s) or self.ugoiteru(s.sid)
        except Exception as e:
            raise okosenai(e) from e
        self.gb.ichiran()                        # 次の取り直しを待たない。PC が混んでいると、何十秒もかかる
        if not pid or not OK.matsu(lambda: not s.g.get("ne") or pid not in JM.ikiteru(), 90, .5) or pid not in JM.ikiteru():
            raise OK.Kotowari("セッションが、起動してすぐに終わった。まだ送っていない")
        if not (self.td._hiraita(s.id, "") if AS.claude_gata(s.ai) else self.td._hiraita2(s.id, "", s.ai)):
            raise OK.Kotowari("セッションは起動したが、入力欄が使えるようにならなかった。まだ送っていない")
        return str(s.g["session_id"])

    # ---------- 頼まれる ----------
    def uketa(self, p: str, o: dict[str, Any], s: US.Seki) -> tuple[str, US.Seki]:
        """GoalDesk が起動したセッションへの頼みを受けた。(頼みの種類, いまの相手) を返す"""
        self.mite[s.id] = time.time()
        if p == "/api/okuru" and str(o["w"]).strip() in ("/exit", "/quit"):      # プロセスが終わっただけの物は、休んでいるセッションとして残る
            p = "/api/tojiru"
        if s.g.get("ne") and self.ugoiteru(s.sid):      # もう起動しているのに、一覧が古い。PC が混んでいると、取り直しに何十秒もかかる
            self.gb.ichiran()
            s = self.gb.seki.get(s.sid) or s
        if not s.g.get("ne") and p in ("/api/okuru", "/api/meirei", "/api/kaeru") and time.time() - self.okita.pop(s.id, 0) < 60:      # ターミナルを開いて起動したばかり。入力欄が使えるのを待つ
            self.td._hiraita(s.id, "") if AS.claude_gata(s.ai) else self.td._hiraita2(s.id, "", s.ai)
        return p, s

    def ukeru(self, p: str, o: dict[str, Any], s: US.Seki) -> dict[str, Any]:
        """休んでいるセッションへの頼みを 1 つ済ませる"""
        i, td = s.id, self.td
        if p == "/api/yonda":
            self.gb.yomi(i, float(o["at"]))
            return {"ok": True}
        if p == "/api/tojiru":
            return td.tojiru(i, o.get("mada"))
        if p == "/api/nazukeru":
            return td.nazukeru(i, str(o["n"]))
        if p == "/api/tomeru":
            return {"ok": True, "w": "ちょうど終わった所だった"}
        if p == "/api/kaeru":
            return self.kaeru(s, str(o["mo"]), str(o.get("ef") or ""))
        if p == "/api/kotaeru":
            if not s.k or not s.k.toi or s.k.toi.get("view_id", s.k.toi["id"]) != str(o["toi"]):
                return {"ok": False, "w": TO.TOJITA}
            w = KO.kotae_bun(s.k.toi["q"], o["k"])
            return td.okuru(i, w) if w else {"ok": False, "w": "選んだ番号が、選択肢に無い"}
        if p == "/api/okuru":
            return td.okuru(i, str(o["w"]), str(o.get("waza") or ""))
        if p not in ("/api/meirei", "/api/okosu"):
            return {"ok": False, "w": "セッションを起動している所なので、まだ押していない。画面が出てから、もう一度押す"}
        if td.okuranai:
            return {"ok": True, "w": "セッションに届いた", "mane": 1}
        try:
            with td._hitotsu(i):
                if p == "/api/okosu":
                    if self.okosu(s):
                        self.okita[i] = time.time()
                    return {"ok": True, "w": "起動した"}
                pty = self.hiraku(s)
        except (OK.Kotowari, RuntimeError, OSError) as e:
            return {"ok": False, "w": e.w if isinstance(e, OK.Kotowari) else "セッションを起動できなかった", "aya": str(e)[:200]}
        with self.gb.b.kimeru(pty):
            return td.meirei(i, str(o["w"]))

    def kaeru(self, s: US.Seki, mo: str, ef: str) -> dict[str, Any]:
        """次に起動するときのモデルを替える"""
        x = MO.tadashii(s.ai, mo, ef)
        if not x:
            return {"ok": False, "w": "モデルか effort が一覧に無い"}
        with JM.JOU:
            N.yominaosu()
            if s.sid in N:
                N[s.sid].update(mo=mo, ef=ef)
                N.nokosu()
        self.td.nokoshi[s.id] = [mo, ef, time.time()]      # 起動してから、次の返事が来るまでの間も、替えた方を出す
        return {"ok": True, "w": f"{x[1]}{'・' + ef if ef else ''} に替えた"}


def hajimeru(n: Nemuri) -> None:
    threading.Thread(target=n.mawaru, daemon=True).start()
