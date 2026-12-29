"""設定画面の API。枠の値を返す処理では外部の応答を待たない。"""
from __future__ import annotations

import json
from pathlib import Path

import jimae as JM
import login_gamen as LG
import settei as S
import ai_yobu as A
import yaku_bun as Y
import ai_shurui as AS
import kirikae as KR
import jidou_kirikae as JK
import waku_hyou as WH
import skill_oku as SK
import kuchi_sou as KS


KEN_TSUKAU = True


class Uke:
    def __init__(self, kn, okiba: Path):
        self.kn = kn
        self.skill = SK.Okiba(okiba, not kn.okuranai and type(kn.kuchi) is KS.Honmono)
        self.hyou = WH.Hyou(kn.kuchi, self.seki, okiba)
        self.kiri = KR.Kirikae(self.hyou, okiba)
        self.jidou = JK.Jidou(self.kiri, okiba)
        if not kn.okuranai:
            self.hyou.kiroku = self.kiroku

    def kiroku(self):
        import yomu_hoka as YH
        with self.kn.td.gb.jou:
            files = [z.get("p") for z in self.kn.td.gb.z.values() if z.get("ai") == "Codex" and z.get("p")]
        for p in map(Path, files):
            if p.match("rollout-*.jsonl") and p.resolve().is_relative_to(YH.CODEX.resolve()):
                yield p

    def seki(self):
        r = self.kn.td.gb.ima(0)
        self.kn.soto.mazeru(r, 0)
        return [s for s in r.get("seki", []) if not s.get("ne")]

    def ima(self, o):
        o["stv"] = f"{self.hyou.ver}.{self.kiri.ver}.{S.ver}.{A.ver}.{self.skill.ver}"
        if hasattr(self, "jidou"):
            o["stv"] += f".{self.jidou.ver}"
        if k := self.hyou.credit.keikoku():
            o["keikoku"] = [k["pct"], k["n"]]
            o["stv"] += f".{k['pct']}.{k['n']}"

    def yomu(self, p, q):
        if p == "/api/settei/login":
            r = self.kiri.login.ima(q.get("t", ""))
            return json.dumps(r, ensure_ascii=False).encode(), "application/json; charset=utf-8", 200, 0
        if p == "/api/settei/skill":
            r = self.skill.ichiran(q.get("tan") == "PC")
            r["account_mode"] = r["mycmux"] = self.kn.kuchi.iru()
            return json.dumps(r, ensure_ascii=False).encode(), "application/json; charset=utf-8", 200, 0
        if p == "/api/settei/ai":
            r = S.gamen(q.get("y", ""), q.get("mae", ""))
            return json.dumps(r, ensure_ascii=False).encode(), "application/json; charset=utf-8", 200, 0
        if p == "/api/settei/waku":
            self.hyou.kiku(q.get("kiku"))
            r = self.kiri.kasaneru(self.hyou.ima())
            r["keikoku"] = self.hyou.credit.keikoku(r["l"])
            r["ken_tsukau"] = KEN_TSUKAU
            r["jidou"] = self.jidou.hyouji(r) if hasattr(self, "jidou") else {}
            r["naze"] = "" if r["account_mode"] else self.kn.kuchi.naze()      # アカウントの一覧を出せない理由
            r["tsuika"] = [ai for ai, c in LG.MEIREI.items() if JM.doko(c[0])] if r["account_mode"] == KS.BUHIN else []      # アカウントを足せる AI
            if not KEN_TSUKAU:
                r["okurinaoseru"] = {}
            return json.dumps(r, ensure_ascii=False).encode(), "application/json; charset=utf-8", 200, 0
        return None

    def ukeru(self, p, o):
        if p == "/api/settei/jidou":
            return self.jidou.settei(o)
        if p == "/api/settei/login":
            return self.kiri.login_hiraku(str(o.get("shi") or ""), o.get("tan", "PC"))
        if p == "/api/settei/login_moji":
            return self.kiri.login.moji(str(o.get("t") or ""), o.pop("w", ""))
        if p == "/api/settei/login_yameru":
            return self.kiri.login.yameru(str(o.get("t") or ""))
        if p == "/api/settei/oku":
            return self.skill.oku(o.get("n"))
        if p == "/api/settei/hazusu":
            return self.skill.hazusu(o.get("n"))
        if p in ("/api/settei/mae", "/api/settei/hajime"):
            return S.mae_no_settei(p.rsplit("/", 1)[1])
        if p in ("/api/settei/era", "/api/settei/bun", "/api/settei/modosu", "/api/settei/tamesu"):
            y = o.get("y")
            if not isinstance(y, str) or y not in Y.YAKU:
                return {"ok": False, "w": "役目を選ぶ"}
            try:
                if p.endswith("/era"):
                    w = S.era_oku(y, o.get("era"))
                    return {"ok": not w, "w": w}
                if p.endswith("/modosu"):
                    return S.modosu(y, o.get("ran"), o.get("han"))
                if p.endswith("/tamesu"):
                    return S.tamesu(self.kn, y, o.get("era"), o.get("bun"), o.get("tasu"))
                return S.bun_oku(y, o.get("han"), o.get("bun"), o.get("tasu"))
            except OSError:
                return {"ok": False, "w": "設定を読み書きできなかった。保存先の空きを確かめて、もう一度試す"}
        if p in ("/api/settei/ken", "/api/settei/ken_mata") or (p == "/api/settei/kakunin" and o.get("k") == "ken"):
            if not KEN_TSUKAU or "rid" in o:
                return KR.dame("券は使えない")
        if p == "/api/settei/ken_mata":
            return self.kiri.ken_mata(str(o.get("r") or ""))
        if p == "/api/settei/kakunin":
            return self.kiri.kakunin(str(o.get("k")), str(o.get("ai")), str(o.get("i")),
                                     "iPhone" if o.get("tan") == "iPhone" else "PC")
        if p == "/api/settei/namae":
            return self.kiri.namae(str(o.get("ai")), str(o.get("i")), o.get("w"))
        if p == "/api/settei/kiji":
            return self.kiri.kesu(str(o.get("ai")))
        f = {"/api/settei/kirikae": self.kiri.kirikaeru, "/api/settei/ken": self.kiri.ken, "/api/settei/nozoku": self.kiri.nozoku}.get(p)
        return f(str(o.get("shi") or "")) if f else None

    def tomeru(self, uketoru):
        """押された時の一覧を使い、通常の「止める」と同じ手順で 1 本ずつ処理する。"""
        _, seki = self.hyou.credit.taishou()
        l = []
        for s in seki:
            na = WH.moji(s.get("t")) or "名前の無い会話"
            if self.kn.okuranai:
                l.append(dict(na=na, ok=True, mane=1, w=""))
                continue
            try:
                r = uketoru("/api/tomeru", {"s": s["id"], "tsu": s.get("tsu") or ""})
                ok = bool(r and r.get("ok"))
            except Exception:
                ok = False  # 残りの席も試す。端末からのエラー本文を画面やログに渡さない。
            l.append(dict(na=na, ok=ok, w="" if ok else "止められなかった"))
        n = sum(not x["ok"] for x in l)
        return dict(ok=not n, k="dame" if n else "tometa", l=l, w=f"{n} 本を止められなかった" if n else "")

    def _kotowaru(self, i, o):
        # 端末から送られた文は信用せず、見ていた確認の選択肢で「断る」を判定する。
        x = self.kn.sh.ima().get(i)
        if x and x["i"] == o.get("i"):
            n = o.get("n")
            if isinstance(n, int) and 0 <= n < len(x["o"]):
                a = x["o"][n]
                return a[0].startswith(("No,", "Never allow")) or a[0] == "No" or a[3].startswith("断")
        return False

    def tomeru_riyuu(self, p, o):
        """送る直前の判定。止める、閉じる、断る操作は妨げない。"""
        if p == "/api/kagi":
            # 承認を進める文字・決定キーも本文と同じ枠で止める。移動・中止は残す。
            import seki_kagi as SG
            if str(o.get("k")) not in (SG.KIMERU - {"esc"}) | {"tab"}:
                return ""
        elif p not in ("/api/tanomu", "/api/okuru", "/api/kotaeru", "/api/meirei", "/api/erabu"):
            return ""
        i = str((o.get("tsuzuki") if p == "/api/tanomu" else o.get("s")) or "")
        if p == "/api/erabu" and self._kotowaru(i, o):
            return ""
        td = self.kn.td
        s = (td._seki(i) or self.kn.soto.kore(i)) if i else None
        z = td.gb.z.get(i, {})
        ai = s.ai if s else z.get("ai") or o.get("ai", "")
        # Tab で次の番に文を回す可能性があるのは Codex の席だけ。
        if p == "/api/kagi" and o.get("k") == "tab" and ai != "Codex":
            return ""
        mo = ((s.gata or {}).get("mid") if s else z.get("model")) or (o.get("mo") if not i else "") or ""
        if ai == AS.CC and s:
            # 記録が追い付く前にモデルを替えて続けて送ったときも、使用する枠を先に見る。
            for t in (td, getattr(self.kn.soto, "td", None)):
                if x := getattr(t, "nokoshi", {}).get(i):
                    mo = x[0]
                    break
        # 再開時は元の会話と、続ける前に選び直したモデルの両方を調べる。
        if ai == AS.CC and p == "/api/tanomu" and o.get("mo") and AS.codex_waku(ai, o["mo"]):
            mo = o["mo"]
        if not AS.codex_waku(ai, mo):
            return ""
        if not s and (p == "/api/tanomu" or p == "/api/okuru" and i in td.gb.nemu):
            w = self.kn.codex_dame()
            return w + "、始めていない" if w else ""
        return self.hyou.credit.dame_okuru(ai, mo) if s else ""
