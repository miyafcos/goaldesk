"""GoalDesk が起動したセッションの中の AI が、別のセッションを始める・様子を見る・文を送る・閉じる。AI が打つコマンドは ../goaldesk_seki.py。

だれの頼みかは、起動するときに渡した環境変数 GOALDESK_SEKI の値で見分ける。ほかの物からの頼みは受けない。
渡す文の頭には、どのセッションの AI が書いたかを付ける。本人の言葉と取り違えないように (kotoba.py の dare も、これで見分ける)。
本人の答えを待つ質問か確認が開いているセッションには送らない。送った文が、その答えになってしまう。
閉じられるのは、自分が始めたセッションだけ。親子は tsunagari.py が覚える。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import ai_shurui as AS
import jimae as JM
import kotoba as KO

if TYPE_CHECKING:
    from kinou_tsunagu import Kinou
    from ugoku_seki import Seki

ATAMA = "【セッション「{}」の AI から】"
NAI = "GoalDesk が起動したセッションの中からだけ使える"
AI = {x.lower(): x for x in ("Claude", "Codex", "agy", "Grok", AS.CC)}
YOUSU = {"ugo": "working", "mat": "waiting_background", "toi": "question_open", "kaku": "approval_open", "mon": "asked", "hou": "reported",
         "hima": "idle", "kire": "limit_or_error", "tome": "stopped_by_user"}
HIRAITERU = {"toi", "kaku"}                      # 本人の答えを待っている
OWARI = {"mon", "hou", "kire", "tome"}


def dame(w: str) -> dict[str, Any]:
    return {"ok": False, "w": w}


class AiSeki:
    def __init__(self, kn: Kinou) -> None:
        self.kn = kn
        self.watashita: dict[str, float] = {}    # 会話 → 最後に頼みを渡し始めた時刻。それより前の報告を、終わったと数えない

    def _zen(self) -> dict[str, Seki]:
        """動いているか休んでいるセッション。同じ会話が両方にあれば、mycmux の方"""
        return {s.id: s for gb in (self.kn.soto.gb, self.kn.td.gb) for s in list(gb.seki.values())}

    def dare(self, ban: str) -> Seki | None:
        """環境変数 GOALDESK_SEKI の値から、頼んだセッション"""
        w, gb = JM.seki(ban), self.kn.soto.gb
        return next((s for s in list(gb.seki.values()) if gb.b.ne(s.g["session_id"]) == int(w.split(":")[1])), None) if w else None

    def _oya(self, s: Seki) -> str:
        return str(self.kn.td.gb.tsu.oya.get(s.sid, ("",))[0])

    def _sagasu(self, i: str, jibun: Seki) -> Seki | None:
        """番号のセッション。parent = 自分を始めたセッション"""
        z = self._zen()
        return next((s for s in z.values() if s.sid == self._oya(jibun)), None) if i == "parent" else z.get(i[:8])

    def _rep(self, s: Seki) -> list[list[Any]]:
        """返事。本人の言葉が無い会話は、画面のまとめ (z) に入らないので、読みかけの控え (kari) から"""
        z = next((x for gb in (self.kn.td.gb, self.kn.soto.gb) if (x := gb.z.get(s.id))), s.kari)
        return list(z.get("rep") or [])

    def _st(self, s: Seki) -> tuple[str, str]:
        """様子と、答えを待っている問い。画面のまとめに入らない会話は、画面では「報告なし」になるので、返事から決める"""
        st, l = str(s.gata.get("st") or ""), self._rep(s)
        if st != "hima" or not l:
            return st, str(s.gata.get("q") or "") if st in HIRAITERU | {"mon", "kire"} else ""
        if len(l[-1]) > 2:                       # 通信切れや上限で止まった理由
            return "kire", str(l[-1][1])
        q = KO.toi_wo_sagasu(l[-1][1])
        return "mon" if q else "hou", q

    def _owatta(self, s: Seki, st: str) -> bool:
        """最後に渡した頼みが終わったか。それより前の報告は数えない"""
        kara = self.watashita.get(s.id, 0) - (0 if AS.claude_gata(s.ai) else 1)      # Claude のほかは、記録の時刻が秒までのことがある
        return st in HIRAITERU or bool(s.k) and st in OWARI and s.k.saigo > kara

    def _yousu(self, s: Seki, jibun: Seki) -> dict[str, Any]:
        g, (st, q) = s.gata, self._st(s)
        r: dict[str, Any] = {"id": s.id, "name": str(g.get("t") or ""), "ai": s.ai, "state": YOUSU.get(st, "starting"), "cwd": str(s.g.get("cwd") or (s.k.cwd if s.k else "")),
                             "relation": "self" if s.sid == jibun.sid else "child" if self._oya(s) == jibun.sid else "parent" if self._oya(jibun) == s.sid else "",
                             "finished": self._owatta(s, st)}
        if q:
            r["question"] = q
        return r

    # ---------- 読む ----------
    def yomu(self, q: dict[str, str]) -> tuple[dict[str, Any], int]:
        jibun = self.dare(q.get("oya") or "")
        if not jibun:
            return dame(NAI), 403
        if not q.get("s"):
            return {"ok": True, "sessions": [self._yousu(s, jibun) for s in self._zen().values()]}, 200
        s = self._sagasu(q["s"], jibun)
        if not s:
            return dame("そのセッションは、開いていない"), 404
        n = max(1, min(20, int(q.get("n") or 1)))
        return {"ok": True, **self._yousu(s, jibun), "replies": [x[1] for x in self._rep(s) if len(x) < 3][-n:]}, 200

    # ---------- 頼まれる ----------
    def ukeru(self, o: dict[str, Any]) -> dict[str, Any]:
        jibun = self.dare(str(o.get("oya") or ""))
        if not jibun:
            return dame(NAI)
        k, w = str(o.get("k") or ""), str(o.get("w") or "").strip()
        if k in ("start", "send") and not w:
            return dame("文が空")
        if k == "start":
            return self._hajimeru(o, w, jibun)
        s = self._sagasu(str(o.get("s") or ""), jibun)
        if not s:
            return dame("そのセッションは、開いていない")
        if s.sid == jibun.sid:
            return dame("自分のセッションには使えない")
        return self._okuru(s, w, jibun) if k == "send" else self._tojiru(s, bool(o.get("force")), jibun) if k == "close" else dame("知らない頼み")

    @staticmethod
    def _atama(jibun: Seki) -> str:
        return ATAMA.format(str(jibun.gata.get("t") or jibun.id).translate({ord(x): None for x in "「」【】\n"})[:40])

    def _hajimeru(self, o: dict[str, Any], w: str, jibun: Seki) -> dict[str, Any]:
        ai, mo, ef = AI.get(str(o.get("ai") or "claude").lower()), str(o.get("mo") or ""), str(o.get("ef") or "")
        if not ai:
            return dame("AI の名前が違う。" + "・".join(AI) + " のどれか")
        cwd = str(o.get("cwd") or jibun.g.get("cwd") or (jibun.k.cwd if jibun.k else ""))
        if not Path(cwd).is_dir():
            return dame(f"フォルダが無い: {cwd}")
        if x := self.kn.settei.tomeru_riyuu("/api/tanomu", {"ai": ai, "mo": mo}):      # 有料クレジットの残る Codex など
            return dame(x)
        z, t = self.kn.soto.gb.z.get(jibun.id) or self.kn.td.gb.z.get(jibun.id) or {}, time.time()
        r = self.kn.dare().tanomu(f"{self._atama(jibun)}この頼みは、本人でなく、ほかのセッションの AI が書いた。\n\n{w}", str(z.get("g") or ""), " ".join(str(o.get("na") or w.split("\n")[0]).split())[:40],
                                  ai, mo, ef, cwd=cwd, oya=[jibun.g["session_id"], jibun.sid])
        if r.get("id"):
            self.watashita[r["id"]] = t
        return r

    def _okuru(self, s: Seki, w: str, jibun: Seki) -> dict[str, Any]:
        if s.gata.get("st") in HIRAITERU:
            return dame("本人の答えを待つ質問か確認が開いているので、送っていない。答えが済んでから、もう一度送る")
        w, t = f"{self._atama(jibun)}\n{w}", time.time()
        r = self.kn.ukeru("/api/okuru", {"s": s.id, "w": w, "tsu": s.g.get("tsu") or ""})
        r = self.kn.td.okuru(s.id, w) if r is None else r      # mycmux のタブ
        if r["ok"]:
            self.watashita[s.id] = t
        return r

    def _tojiru(self, s: Seki, sugu: bool, jibun: Seki) -> dict[str, Any]:
        if self._oya(s) != jibun.sid:
            return dame("閉じられるのは、このセッションが始めた物だけ")
        if not sugu and s.gata.get("st") in HIRAITERU | {"ugo", "mat"}:
            return dame("作業しているか、本人の答えを待っている。止めてよければ --force を付ける")
        r = self.kn.ukeru("/api/tojiru", {"s": s.id, "tsu": s.g.get("tsu") or ""})
        return self.kn.td.tojiru(s.id) if r is None else r
