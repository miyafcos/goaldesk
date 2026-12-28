"""別のタブで動いている作業者を、立てたセッションの「エージェント」に出す。どの記録も読むだけ。

親は、次の 3 つでだけ決める。番号が一致しただけの会話を親にすると、記録を読んだだけのセッションと取り違える。
会話の記録   起動コマンド (mycmux の spawn) の返り値に、開いたタブの番号が出る。yomu.py が控えた物 (Kaiwa.hiraita) のうち、子の会話がそのころにできた物
GoalDesk     セッションの中の AI が、GoalDesk に頼んで始めた物 (kinou/ai_seki.py)。始めたときに、todokeru.py が d に足す
台帳         session-dispatch の ledger.jsonl。引き継いだセッションに書き直されるので、両方にあれば台帳を使う
サーバーを起動し直すと、会話は 3 時間前からしか読まないので、つながりは data/oyako.json に残す。
"""
from __future__ import annotations

import datetime as dt
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import agento as AG

if TYPE_CHECKING:
    from ugoku_seki import Seki

DAICHOU = Path.home() / ".claude" / "dispatch" / "ledger.jsonl"
MATSU = 300                                      # 起動の返り値が出てから、子の会話ができるまでに待つ秒数 (実物は 7〜95 秒)
NOKOSU = 30 * 86400
KOTAE = {"toi", "mon", "kaku"}                   # あなたの答えを待っている様子


class Tsunagari:
    def __init__(self, basho: Path, daichou: Path = DAICHOU) -> None:
        self.basho, self.daichou = basho, daichou
        self.d: dict[str, list[Any]] = {}        # 子の会話 → [親のタブ, 親の会話, 起動した時刻]
        self.dai: dict[str, list[Any]] = {}      # 子のタブ → 同じ物 (台帳の分)
        self.off = 0
        self.mada: list[tuple[str, str, str, float, float]] = []      # 子の会話がまだ無い物 (子のタブ, 親のタブ, 親の会話, 起動コマンドの始まりと終わり)
        self.hoka: Callable[[], dict[str, Seki]] = dict      # mycmux の外のセッション。kinou/soto.py が入れる
        self.oya: dict[str, tuple[str, float]] = {}      # 開いている子の会話 → (開いている親の会話, 起動した時刻)
        try:
            self.d = {k: x for k, x in json.loads(basho.read_text(encoding="utf-8")).items() if time.time() - x[2] < NOKOSU}
        except (OSError, ValueError, TypeError, AttributeError, IndexError):
            pass

    def daichou_yomu(self) -> None:
        """台帳の増えた分"""
        try:
            n = self.daichou.stat().st_size
            if n == self.off:
                return
            with open(self.daichou, "rb") as f:
                f.seek(self.off if n > self.off else 0)
                b = f.read()
                e = b.rfind(b"\n") + 1
                self.off = f.tell() - len(b) + e
        except OSError:                          # session-dispatch を使っていない PC
            return
        for ln in b[:e].splitlines():
            if b'"parent_session_id"' not in ln:
                continue
            try:
                o = json.loads(ln)
                k, p = o.get("tab_session_id") or o.get("session_id"), o["parent_session_id"]
                t = dt.datetime.fromisoformat(o["ts"]).timestamp()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if k and p and k != p:
                self.dai[k] = [p, o.get("parent_claude_session_id") or "", self.dai[k][2] if k in self.dai else t]

    def mawasu(self, seki: dict[str, Seki]) -> bool:
        """開いているセッションの親を決め直す。覚えておく物が増えたら True"""
        self.daichou_yomu()
        seki = {**self.hoka(), **seki}
        ima, n = {s.g["session_id"]: s for s in seki.values()}, len(self.d)
        for s in seki.values():
            if s.k and s.k.hiraita:
                self.mada += [(p, s.g["session_id"], s.sid, a, b) for p, a, b in s.k.hiraita]
                s.k.hiraita = []
        nokori = []
        for m in self.mada:
            p, op, o, a, b = m
            x = ima.get(p)
            if x and x.k:
                if x.sid != o and a - 5 <= AG.umare(x.k.path) <= b + MATSU:
                    self.d.setdefault(x.sid, [op, o, round(a)])
            elif time.time() - b < MATSU:
                nokori.append(m)
        self.mada = nokori
        r = {}
        for s in seki.values():
            l = self.dai.get(s.g["session_id"]) or self.d.get(s.sid)
            y = l and (seki.get(l[1]) or ima.get(l[0]))      # 親の会話を開き直していればその会話、/clear していれば同じタブ
            if l and y and y is not s:
                r[s.sid] = (y.sid, l[2])
        self.oya = r
        return len(self.d) != n

    def ko(self, oya: Seki, seki: dict[str, Seki]) -> list[dict[str, Any]]:
        """oya が別のタブに立てた作業者のうち、動いている物と、あなたの答えを待っている物"""
        r, seki = [], {**self.hoka(), **seki}
        for k, (o, t) in self.oya.items():
            s = seki.get(k)
            g = s.gata if s else {}
            st = g.get("st")
            if o != oya.sid or not s or st not in KOTAE | {"ugo", "mat"} or (st == "mon" and g.get("mita")):
                continue
            h = g.get("at") if st in KOTAE else g.get("h")      # 左の欄と同じ時間。立ててから何日もたつ作業者がいる
            x = AG.gyou(s.id, s.ai, s.k, h or t, g["t"], g.get("tano") or "")
            x["se"] = s.id
            if st in KOTAE:
                x.update(w="あなたの答えを待っている", u=0, ma=1)
            elif st == "mat":
                x.update(w=g["w"], u=1)
            elif not s.k:
                x["w"] = "動き始めている"
            r.append(x)
        return r
