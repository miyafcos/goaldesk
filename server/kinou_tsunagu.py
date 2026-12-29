"""あとから足した機能 (kinou/) を、サーバー (haishin.py) につなぐ。

  tasu     ターミナルの様子 (圧縮中・考え中) と、送った画像
  shounin  ターミナルで開いている承認と選択。画面を開いている間だけ、ターミナルを読む
  soto     GoalDesk が起動したセッション (jimae) と、mycmux の外 (Windows Terminal・Warp など) で開いている CLI。手の空いた物は、プロセスを止めて休ませる (nemuri)
  ai_seki  セッションの中の AI が、別のセッションを始める・送る・閉じる (../goaldesk_seki.py)
  hikkoshi mycmux で開いているセッションを、GoalDesk に移す。動くのは、ボタンを押したときだけ
  seiri    ゴールの整理。本人が決めた分を data/kettei.json に持ち、画面に渡す前に重ねる
  teian    ゴールの提案。AI (Sonnet・medium) に聞くのは、本番の画面を開いている間だけで、1 会話につき 1 回
  seirian  過去の会話からの整理案。AI に聞くのは、ボタンを押したときだけ。AI (Claude か Codex)・モデル・effort は画面で選ぶ
  kako     12/8 より前の会話
  tsuke    始めたセッションと、ゴールに結び付けたセッションを、そのゴールのタスクに付ける。AI (Sonnet・medium) に聞くのは、「頼む」か「結び付ける」を押したときと、その会話の最初の報告が届いたとき
  gowiki   ゴールの、決まったこと・前提・トークン数
  task     ゴールのタスクと、整理の案 (data/task/)。分けるのは task_ai、整理の案を作るのは gosei。AI に聞くのは、ボタンを押したときと、指示を書いて送ったときだけ

kinou/ のファイルは、サーバーのデータを HTTP で読んで動く。重ねる前のデータが要るので、/moto/api/… から読ませる。
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "kinou"))

import agento as AG  # noqa: E402
import ai_seki as AI  # noqa: E402
import gosei as GO  # noqa: E402
import gowiki as GW  # noqa: E402
import henji as HN  # noqa: E402
import hensei as HE  # noqa: E402
import hikkoshi as HK  # noqa: E402
import jimae as JM  # noqa: E402
import kotoba as KO  # noqa: E402
import kuchi_sou as KS  # noqa: E402
import moderu as MO  # noqa: E402
import seiri as SR  # noqa: E402
import seirian as SE  # noqa: E402
import settei as SET  # noqa: E402
import settei_uke as ST  # noqa: E402
import shounin as SN  # noqa: E402
import soto as SO  # noqa: E402
import task as TK  # noqa: E402
import task_ai as TI  # noqa: E402
import tasu as TA  # noqa: E402
import teian as TE  # noqa: E402
import tsuke as TS  # noqa: E402
import todokeru as TO  # noqa: E402
import waku_jibun as WJ  # noqa: E402

Kaeshi = tuple[bytes, str, int, int]              # 中身・種類・状態・ブラウザに取っておかせる秒
JSON = "application/json; charset=utf-8"
KAWARI = "この会話を開いているターミナルが替わったので、送っていない。いまの画面を見て、もう一度送る"      # kinou/soto.py の Soto.ukeru と同じ文


def js(o: Any) -> bytes:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode()


class Kinou:
    def __init__(self, port: int, okuranai: bool, honban: bool, hajime: Callable[[], bytes], td: TO.Todokeru, okiba: Path | None = None) -> None:
        """hajime() = 重ねる前の、最初の読み込みの答え。td = mycmux のセッションに届ける物"""
        if okiba is not None and not okuranai:
            raise ValueError("検査用の置き場は --okuranai の時だけ")
        self.okuranai, self.moto, self.td = okuranai, hajime, td
        self.kuchi = KS.tsukuru(port, okuranai)
        self.okiba = HERE / "data"
        if okuranai:                              # 検査用。本人の決定と画像には触らない
            d = okiba.resolve() if okiba is not None else HERE / "_cache"
            self.okiba = d if okiba is not None else d / "kensa"
            for p in (HERE / "data", *(Path.home() / n / "skills" for n in (".codex", ".claude", ".agents"))):
                if d.is_relative_to(p.resolve()):
                    raise ValueError("実物の置き場を検査用には使えない")
            self.okiba.mkdir(parents=True, exist_ok=True)
            WJ.okiba(self.okiba)
            TA.GAZOU_P, SR.KETTEI_P, SR.SEIRI_P, SO.MITA_P = d / "kensa_gazou", d / "kensa_kettei.json", d / "kensa_seirian.json", d / "kensa_soto_mita.json"
            HE.OBOE_P, HE.KAKU_D = d / "kensa_hensei.json", d / "kensa_hensei"
            TK.kensa(d / "kensa_task")
        SET.junbi(self.okiba, okuranai, self.codex_dame)
        TK.oboeru()
        GW.oboeru()
        TS.HIRAKI = self.hiraki
        if not okuranai:
            threading.Thread(target=TS.mawaru, args=(td.gb.z,), daemon=True).start()
        TE.MOTO = f"http://127.0.0.1:{port}/moto"
        self.mi = TA.Miharu(TE.MOTO, (self._soto_seki, self._gamen))      # 見るだけなので、休ませない印 (gamen) は付けない
        self.soto = SO.Soto(okuranai, self.miteru, td)
        self.hikkoshi = HK.Hikkoshi(td, self.soto)
        td.gb.iru, AG.SEKI, JM.PORT, self.ai = SO.mycmux_iru, JM.seki, port, AI.AiSeki(self)
        self.sh = SN.Miharu(TE.MOTO, lambda: time.time() - self.mi.saigo < 15, KO.himitsu, self._osu, (self._soto_seki, self.gamen))
        self.settei = ST.Uke(self, self.okiba)
        if honban and not okuranai:
            threading.Thread(target=TE.mawaru, args=(self.miteru,), daemon=True).start()
            if not okuranai:
                GW.hajimeru(port)

    def miteru(self) -> bool:
        """画面を開いているか"""
        return time.time() - self.mi.saigo < 30

    # ---------- 重ねる ----------
    def ima(self, o: dict[str, Any], sv: int, tn: int = 0) -> None:
        """sv = 画面が持っている、外のセッションの分の版。tn = 画面が受け取った、いちばん新しい提案の時刻"""
        self.mi.saigo = time.time()
        self.soto.mazeru(o, sv)
        self.td.gb.nemu_tasu(o)                   # 外のターミナルで動いている物を先に入れる。同じ会話なら、動いている方を出す
        SR.kasaneru(o)
        if te := SR.teian_ato(tn):
            o["teian"] = te
        o["tk"] = TK.V["v"]
        if hi := self.hikkoshi.ima():
            o["hiki"] = hi
        if n := len({s.id for s in self.hikkoshi.nete()}):      # mycmux にあるが、まだ起動していないタブ。一覧には出ていない
            o["hikn"] = n
        self._tanmatsu(o)
        self.settei.ima(o)

    def hajime(self) -> bytes:
        o = json.loads(self.moto())
        SR.kasaneru(o, True)
        self._tanmatsu(o)
        return js(o)

    def _tanmatsu(self, o: dict[str, Any]) -> None:
        """ターミナルから読んだ物"""
        o["jou"], o["shou"], o["shoun"] = self.mi.ima(), self.sh.ima(), self.sh.nashi()

    def _soto_ka(self, i: str) -> bool:
        """外のセッションに渡してよいか。同じ会話が mycmux でも開いていれば、画面に出しているのは mycmux の方"""
        return self.td._seki(i) is None

    def _soto_seki(self) -> list[dict[str, Any]]:
        j = self.soto.jun
        return [] if j is None else [z for z in self.soto.gb.ima(0).get("seki") or [] if z["id"] not in j]

    def gamen(self, i: str) -> dict[str, Any] | None:
        """人が見ているターミナル。見ている間は、休ませない"""
        self.soto.td.neru.mite[i] = time.time()
        return self._gamen(i)

    def _gamen(self, i: str) -> dict[str, Any] | None:
        """外のセッションのターミナル。mycmux のセッションなら None"""
        try:
            return self.soto.gamen(i) if self._soto_ka(i) else None
        except RuntimeError:                      # ターミナルが応えない
            return None

    # ---------- 読む ----------
    def yomu(self, p: str, q: dict[str, str]) -> Kaeshi | None:
        if p.startswith("/api/settei/"):
            return self.settei.yomu(p, q)
        if p == "/api/ai":
            r, st = self.ai.yomu(q)
            return js(r), JSON, st, 0
        haba = min(1600, int(q.get("w") or 0))
        if p == "/api/okutta":
            return js(TA.okutta(q.get("s") or "")), JSON, 200, 0
        if m := re.fullmatch(r"/o/([0-9a-f]{8})/(\d+)/(\d+)", p):
            return self._e(TA.okutta_e(m[1], int(m[2]), int(m[3]), haba))
        if m := re.fullmatch(r"/o/([\w.]+)", p):
            return self._e(TA.haritsuke(m[1], haba))
        if p == "/api/seirian":
            return js(SE.ima()), JSON, 200, 0
        if p == "/api/henji_ari":
            return js(HN.ari()), JSON, 200, 0
        if p == "/api/task":
            try:
                return js({**TK.ima(), **TS.ima(), **GW.ima()}), JSON, 200, 0
            except (OSError, ValueError) as e:    # 読めないファイルを空とみなすと、画面から全部のタスクが消えて見える
                print("タスクを読めない", repr(e), flush=True)
                return b"{}", JSON, 503, 0
        if p == "/api/kako":                      # 決めたゴールを重ねて渡す
            k = SR.kumu(SR.MOTO, SR.kettei())
            return js([[x[0], x[1], k["kaiwa"].get(x[0], x[2]), *x[3:], *([k["gs"][x[0]]] if x[0] in k["gs"] else [])] for x in SR.kako()]), JSON, 200, 0
        if p == "/api/kakorep":
            i = q.get("i") or ""
            f = SR.KAKO_P.parent / "kako_rep" / f"{i}.json"
            ok = bool(re.fullmatch(r"[0-9a-f]{8}", i)) and f.is_file()
            return f.read_bytes() if ok else b"[]", JSON, 200 if ok else 404, 0
        return None

    @staticmethod
    def _e(r: tuple[bytes, str] | None) -> Kaeshi:
        return (*r, 200, 86400) if r else (b"", "text/plain", 404, 0)

    # ---------- 頼まれる ----------
    def _era(self, o, y="kako"):
        """どの画面から選んでも同じ役目へ保存する。"""
        if "era" in o:
            e = o["era"]
            if not SET.tadashii(y, e):
                return SE.KITEI, SET.DAME
        else:
            e = SET.era(y)
        if e[0] == "Codex" and (w := self.codex_dame()):
            return SE.KITEI, w + "、始めていない"
        if "era" in o:
            if w := SET.era_oku(y, e):
                return SE.KITEI, w
            e = SET.fukugen(y, e)
        return e, ""

    def codex_dame(self) -> str:
        """Codex を使えない理由。使えるなら空"""
        return self.settei.hyou.credit.dame_hajime()

    def waku(self, byou: float = 0, dake: str = "") -> list[list[Any]]:
        h = self.settei.hyou
        if byou and dake:
            h.tashikameru(dake, byou)
        else:
            h.kiku("hiraita")
        return [x for x in h.furui_kata() if dake in ("", x[0])]

    def waku_ima(self) -> list[list[Any]]:
        return self.waku()

    def dare(self, tsuzuki: str = "") -> TO.Todokeru:
        """新しいセッションを開く役。この画面が自分で起動する。続きを頼まれた会話 (tsuzuki) を mycmux で開いているときだけは、そのタブへ渡す"""
        return self.td if self.okuranai or tsuzuki and self.td._seki(tsuzuki) else self.soto.td

    def _watasu(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        """外のセッションへの頼みなら、ここで済ませる。mycmux のセッションなら None。
        o["tsu"] = 画面が見ていた、外のターミナルと会話の番号。mycmux の側に開き直されていたら、どちらにも渡さない"""
        self.hikkoshi.matsu(str(o.get("s") or ""))
        if p == "/api/tojiru":
            self.hikkoshi.hazusu(str(o.get("s") or ""))
        if self._soto_ka(str(o.get("s") or "")):
            return self.soto.ukeru(p, o)
        return {"ok": False, "w": KAWARI} if o.get("tsu") else None

    def _osu(self, i: str, k: str, mi: str, mo: str, tsu: str) -> dict[str, Any]:
        """承認と選択に答えるキーを押す"""
        r = self._watasu("/api/kagi", {"s": i, "k": k, "mi": mi, "mo": mo, "tsu": tsu})
        return r if r is not None else {"ok": False, "w": TO.FUTATSU} if self.td.futatsu(i) else self.td.kagi(i, k, mi, mo)

    def oshita(self, i: str, r: dict[str, Any]) -> None:
        """人がキーを押したあとの画面で、承認と選択をすぐに出し直す"""
        if (g := r.get("g")) and g.get("l"):
            self.sh.ireru(i, g)

    def gazou(self, b: bytes) -> dict[str, Any]:
        """画面から貼った画像"""
        return TA.hozon(b)

    def ukeru(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        """この中の機能への頼みでなければ None"""
        if (r := HN.ukeru(p, o, self.okuranai and not os.environ.get("GOALDESK_HENJI"))) is not None:
            return r
        if p.startswith("/api/settei/"):
            return self.settei.ukeru(p, o)
        if p == "/api/ai":
            return self.ai.ukeru(o)
        if w := self.settei.tomeru_riyuu(p, o):
            return {"ok": False, "w": w}
        if p == "/api/seiri":
            if not SR.MOTO["goals"]:              # サーバーを起動し直したあとも、画面は開いたまま
                self.hajime()
            r = SR.suru(o)
            if r["ok"]:                           # 画面の「反映した整理」の一覧も新しくする
                TK.V["v"] += 1
                if not self.okuranai:
                    TS.musunda(o, self.td.gb.z)
            return r
        if p == "/api/task":
            return self._task(o)
        if p == "/api/hikkoshi":
            return self.hikkoshi.ukeru(str(o.get("k")))
        if p == "/api/erabu":                    # 承認と選択に答える
            return {"ok": True, "w": "答えた", "mane": 1} if self.okuranai else self.sh.erabu(str(o["s"]), str(o["i"]), str(o["b"]), int(o["n"]), str(o.get("c") or ""))
        if p == "/api/tanomu":
            self.hikkoshi.matsu(str(o.get("tsuzuki") or ""))
        i = str(o.get("s") or o.get("tsuzuki") or "") if p in ("/api/okuru", "/api/tanomu") else ""
        r = self.hikkoshi.hikitoru(i)
        if r and r["ok"] and o.get("mo"):         # 休止した席は、選び直したモデルが文と一緒に来る
            r = self.soto.ukeru("/api/kaeru", {**o, "s": i})
        if r and not r["ok"]:
            return r
        if p == "/api/tanomu" and (s := self.soto.kore(str(o.get("tsuzuki") or ""))) and (s.g["ji"] or s.g["utsu"]):      # もう開いている。そのまま、続きとして送る
            return {**(self.soto.ukeru("/api/okuru", {**o, "s": s.id, "tsu": s.g["tsu"]}) or {}), "id": s.id}
        if p == "/api/tanomu" and s:              # 同じ会話を 2 つ目のプロセスで開かない
            return {"ok": False, "w": f"この会話は {s.g['soto']} で開いているので、続きは始めていない。開いているセッションを一覧で選んで、そちらへ送る"}
        if p not in ("/api/seirian", "/api/bunkatsu"):
            if (r := self._watasu(p, o)) is not None and p == "/api/kagi":
                self.oshita(str(o["s"]), r)
            return r
        if o.get("k") in ("kesu", "modosu"):
            try:
                return (SE.kesu if o["k"] == "kesu" else SE.modosu)(list(o.get("l") or []), o.get("t"))
            except (OSError, ValueError):
                return {"ok": False, "w": "整理案のファイルを書き換えられなかった"}
        if self.okuranai:
            return {"ok": False, "w": "検査用なので、AI には聞いていない"}
        iu = str(o.get("iu") or "")[:2000]        # 画面で書いた、整理のしかたの指示
        era, w = self._era(o)
        if w:
            return {"ok": False, "w": w}
        h = json.loads(self.hajime())
        if p == "/api/seirian":
            return SE.hajimeru(h, str(o.get("haba")), era, iu)
        l = SE.wakeru(h, str(o.get("g")), None, era, iu)
        return {"ok": True, "l": l} if l is not None else {"ok": False, "w": "AI の答えを読めなかった"}

    # ---------- 始めたセッションを、タスクに付ける ----------
    def hiraki(self) -> set[str]:
        """いま開いている会話"""
        i = self.td.gb.ima(0)
        self.soto.mazeru(i, 0)
        return {z["id"] for z in i.get("seki") or []}

    def tsuke_mae(self, o: dict[str, Any]) -> Callable[[dict[str, Any]], None]:
        """新しいセッションの頼み o を受けたとき。返す関数に、始めた結果を渡す"""
        g = "" if o.get("tsuzuki") or self.okuranai else str(o.get("g") or "")
        if g and not SR.MOTO["goals"]:            # サーバーを起動し直したあとも、画面は開いたまま
            self.hajime()
        ato = TS.hajime(g, str(o.get("w") or ""), str(o.get("tk") or ""))
        return lambda r: ato(r, self.td.gb.tanomi) if r.get("ok") and not r.get("mane") else None

    # ---------- ゴールのタスクと、整理の案 ----------
    def _task(self, o: dict[str, Any]) -> dict[str, Any]:
        if not SR.MOTO["goals"]:                  # サーバーを起動し直したあとも、画面は開いたまま
            self.hajime()
        gs = SR.kumu(SR.MOTO, SR.kettei())["goals"]
        g = str(o.get("g") or "")
        if o.get("k") not in ("wake", "minaosu"):
            return TK.suru(o, {x["id"] for x in gs} | {i for x in gs for i, *_ in x.get("moto") or []})
        if o["k"] == "wake" and g not in {x["id"] for x in gs}:
            return {"ok": False, "w": "このゴールは、もう無い"}
        if self.okuranai:
            return {"ok": False, "w": "検査用なので、AI には聞いていない"}
        y = "taskwake" if o["k"] == "wake" else "kako" if o.get("doko") == "kako" else "seiri"
        era, w = self._era(o, y)
        if w:
            return {"ok": False, "w": w}
        return TI.hajimeru(g, self._zairyou, era, str(o.get("iu") or "").strip()[:2000]) if o["k"] == "wake" else GO.tanomu(o, self._zairyou, era)

    def _zairyou(self) -> TI.Zai:
        """AI に読ませる物。会話とゴール・開いているセッション・報告"""
        h, i = json.loads(self.hajime()), self.td.gb.ima(0)
        self.soto.mazeru(i, 0)
        SR.kasaneru(i)
        with urllib.request.urlopen(f"{TE.MOTO}/api/rep", timeout=60) as r:
            return h, i.get("seki") or [], json.load(r)
