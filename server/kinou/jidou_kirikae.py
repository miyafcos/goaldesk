"""GoalDesk の使用枠を監視し、選ばれた会社と登録の範囲でだけ切り替える。"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import kirikae as KR
import kuchi_sou as KS
import waku_hyou as WH

AI = ("Claude", "Codex", "Grok")
KANKAKU = 180
MACHI = "使用中のアカウントと最新の枠を確認中"
NASHI = "アカウントの一覧を取得できるまで、切り替えを保留中"      # mycmux が動いている・部品が無い。理由は画面の上に出ている (akaunto_buhin.naze)
KAKUNIN = "切り替え結果を確認できません。使用中のアカウントを確かめてから、オフにして再度オンにしてください"
SEKI = "Codex を使う会話が開いている間は切り替えを保留します"
HOZON = "設定を保存できません。保存先を確認してください"


def _ids(l):
    return (type(l) is list and all(isinstance(i, str) and re.fullmatch("[a-f0-9]{10}", i) for i in l)
            and len(set(l)) == len(l))


def _atai(ai, d):
    return (ai in AI and type(d.get("on")) is bool and type(d.get("limit")) is int
            and d["limit"] in ((90, 100) if ai == "Codex" else (100,)) and _ids(d.get("excluded")))


def _yomu(p):
    try:
        o = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    # 不完全な控えから許可や未実行を推測しない。
    if not isinstance(o, dict):
        raise ValueError
    for ai, d in o.items():
        if (not isinstance(d, dict) or set(d) != {"on", "limit", "known", "excluded", "last"}
                or not _atai(ai, d) or not _ids(d["known"]) or not set(d["excluded"]) <= set(d["known"])):
            raise ValueError
        z = d["last"]
        if z is not None and (not isinstance(z, dict) or set(z) != {"src", "dst", "at", "kind"}
                              or not _ids([z["src"], z["dst"]]) or type(z["at"]) is not int
                              or z["kind"] not in ("sent", "done", "failed")):
            raise ValueError
    return o


class Jidou:
    def __init__(self, kiri, okiba):
        self.kiri, self.h = kiri, kiri.h
        self.p = okiba / "jidou_kirikae.json"
        self.jou = threading.RLock()
        self.miru = {ai: threading.Lock() for ai in AI}
        self.ugoku = set()
        self.horyuu = {}
        self.ver = 0
        self.tsugi = dict.fromkeys(AI, 0)
        self.tomare = None
        self.yomenai = False
        try:
            self.d = _yomu(self.p)
        except (ValueError, OSError):
            self.d, self.yomenai = {}, True

    def _nokosu(self, ai, d):
        """切替の前に、相手の印と実行中であることをまとめて永続化する。"""
        o = {**self.d, ai: d}
        tmp = self.p.with_suffix(".tmp")
        self.p.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(o, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.p)
        self.d = o
        self.ver += 1

    def settei(self, o):
        ai = o.get("ai")
        w = ""
        with self.jou:
            if not _atai(ai, o):
                w = "会社と切り替え条件を確認してください"
            elif self.yomenai:
                w = "自動切り替えの設定を読み込めません"
            elif type(self.h.kuchi) is KS.Yomu:
                w = "読み取り専用です"
            elif ai in self.ugoku:
                w = "切り替え中です。終わってから設定を変更してください"
            else:
                x = self.h.ima()
                ids = sorted(g["i"] for g in x["l"] if g["ai"] == ai)
                known = o.get("known", ids)
                mae = self.d.get(ai, {})
                if mae and "known" not in o:
                    known = mae["known"]
                if not o["on"] and mae.get("on"):
                    # 接続が切れても停止できる。以前の許可は広げない。
                    d = {**mae, "on": False, "last": None}
                elif not x["account_mode"]:
                    w = "アカウントの一覧を取得できるようになってから、もう一度設定してください"
                elif (not _ids(ids) or not _ids(known) or sorted(known) != ids or not set(o["excluded"]) <= set(ids)
                      or not self._buhin(ai, x) or not ids):
                    w = "アカウントの一覧を更新して、もう一度設定してください"
                else:
                    d = dict(on=o["on"], limit=o["limit"], known=ids, excluded=sorted(o["excluded"]),
                             last=mae.get("last"))
                if not w:
                    try:
                        self._nokosu(ai, d)
                    except OSError:
                        w = HOZON
                    else:
                        self.tsugi[ai] = 0
                        self.horyuu.pop(ai, None)
        return dict(ok=not w, w=w, jidou=self.hyouji(self.h.ima()))

    def _buhin(self, ai, x):
        with self.h.jou:
            return (x["account_mode"] == self.h._renkei.get(ai) == KS.BUHIN
                    and ai not in self.h.dame and ai not in x["shippai"] and ai not in self.h.login
                    and ai in self.h.jidou_waku)

    def _erabu(self, ai, x, d, since=0):
        """表示と実行の判定を共通にする。先に尽きる枠の残量が多い順。"""
        now = time.time()
        if not x["account_mode"]:
            return None, [], NASHI
        with self.h.jou:
            if not self._buhin(ai, x) or not 0 <= now - self.h.kiita.get(ai, 0) <= KANKAKU:
                return None, [], MACHI
            waku = self.h.jidou_waku[ai]
            rows = [g for g in x["l"] if g["ai"] == ai]
            moto = {g["i"]: self.h.moto(g["i"]) for g in rows}

        def tadashii(g):
            m = moto[g["i"]]
            return (g["i"] in waku and m and m[0] == WH.PROVIDER[ai] and WH.shirushi(m[1]) == g["i"]
                    and g.get("login") and not g.get("cli") and g.get("st") in ("ok", "kara")
                    and since <= g["toki"] <= now and now - g["toki"] <= KANKAKU
                    and (g.get("retry") or 0) <= now
                    and all(not v or not v[1] or v[1] > now for v in (g["wk"], g["h5"])))

        ima = [g for g in rows if g["ima"]]
        if len(ima) != 1 or not tadashii(ima[0]):
            return None, [], MACHI
        a = ima[0]
        if not a["wk"] and (ai != "Claude" or not a["h5"]):
            return None, [], "週の枠を確認中"
        tsugi = []
        for g in rows:
            if g["ima"] or not tadashii(g) or not g["wk"] or KR.dame_kirikae(g):
                continue
            if ai == "Codex" and (not g["h5"] or g["kc"][0] != "nai"):
                continue
            v = waku[g["i"]]
            if max(v) < (90 if ai == "Codex" else 100):
                tsugi.append((max(v), sum(v), g["i"]))
        ids = [i for _, _, i in sorted(tsugi)]
        if d and a["i"] not in d["known"]:
            return None, ids, "新しいアカウントです。切り替え先を確認してください"
        return (a, max(waku[a["i"]])), ids, ""

    def _hyouji(self, ai, x):
        d = self.d.get(ai, {})
        on, n, z = d.get("on", False), d.get("limit", 100), d.get("last") or {}
        ids = {g["i"] for g in x["l"] if g["ai"] == ai}
        hazusu = (ids - set(d.get("known", ids))) | (ids & set(d.get("excluded", [])))
        ima, l, w = self._erabu(ai, x, d)
        tsugi = next((i for i in l if i not in hazusu), "")
        if self.yomenai:
            state, w = "error", "設定を読み込めないため停止中"
        elif not on:
            state, w = "off", ""
        elif ai in self.ugoku:
            state, w = "switching", "切り替え中"
        elif z.get("kind") in ("sent", "failed"):
            state, w = "error", KAKUNIN
        elif ai in self.horyuu:
            state, w = "waiting", self.horyuu[ai]
        elif not ima:
            state = "waiting"
        elif z and ima[0]["i"] == z["src"] and ima[1] >= n:
            state, w = "error", "切り替え前のログインに戻っています。使用中のアカウントを確認してください"
        elif z and ima[0]["i"] == z["dst"] and time.time() - z["at"] <= KANKAKU:
            state, w = "done", "切り替えました"
        elif not tsugi:
            state, w = "waiting", "使える切り替え先がありません" if not l else "切り替え先を選んでください"
        else:
            state, w = "ready", "枠を確認中" if ima[1] >= n else ""
        return dict(on=on, limit=n, eligible=l, excluded=sorted(hazusu), next=tsugi,
                    state=state, reason=w, at=z.get("at", 0))

    def hyouji(self, x):
        with self.jou:
            return {ai: self._hyouji(ai, x) for ai in AI}

    def hajimeru(self, tomare):
        # 本番サーバーがポートを取り、起動中の会話を読み終わった後に一度だけ呼ぶ。
        with self.jou:
            if self.tomare is not None or type(self.h.kuchi) not in (KS.Honmono, KS.Nise):
                return
            self.tomare = tomare
            threading.Thread(target=self._mawaru, daemon=True).start()

    def _mawaru(self):
        if self.tomare.wait(15):
            return
        while not self.tomare.is_set():
            for ai in AI:
                with self.jou:
                    if not self.d.get(ai, {}).get("on") or self.tsugi[ai] > time.monotonic():
                        continue
                    self.tsugi[ai] = time.monotonic() + KANKAKU
                self.shiraberu(ai)
            self.tomare.wait(3)

    def _tomaru(self):
        return self.tomare is not None and self.tomare.is_set()

    def shiraberu(self, ai):
        """同じ会社の監視は一度に一つ。外の返事を待つ間、画面とオフ操作を塞がない。"""
        if not self.miru[ai].acquire(blocking=False):
            return
        try:
            with self.jou:
                d = self.d.get(ai)
                if not d or not d["on"] or self._tomaru() or type(self.h.kuchi) is KS.Yomu:
                    return
            if self.kiri.kagi[ai].locked() or ai in self.h.login or ai in self.h.sagyou:
                # 同じ 3 分周期の画面の更新と重なっても毎回見送らない。
                with self.jou:
                    self.tsugi[ai] = time.monotonic() + 10
                return
            if self.h.kuchi.iru() != KS.BUHIN:
                return                            # mycmux が動いている間など。読み直しの失敗にすると、CLI から読んだ名前と枠まで消える
            if not self.h.torinaoshi(ai, jidou="kanshi"):
                return
            x = self.h.ima()
            with self.jou:
                if self.d[ai] is not d or self._tomaru():
                    return
                if self.horyuu.pop(ai, None):
                    self.ver += 1
                ima, l, _ = self._erabu(ai, x, d)
                if not ima:
                    return
                a, pct = ima
                z = d["last"]
                if z:
                    if z["kind"] != "done":
                        # 途中で終了した場合、同じ依頼は送らず反映済みかだけを確認する。
                        if z["kind"] == "sent" and a["i"] == z["dst"]:
                            self._nokosu(ai, {**d, "last": {**z, "kind": "done"}})
                        return
                    if z["src"] == a["i"]:
                        if pct < d["limit"]:
                            self._nokosu(ai, {**d, "last": None})
                        return
                dst = next((i for i in l if i in d["known"] and i not in d["excluded"]), "")
                if not dst or pct < d["limit"]:
                    return
                ban = self.kiri.ban[ai]
            lock = self.kiri.kagi[ai]
            if lock.acquire(blocking=False):
                try:
                    self._jikkou(ai, d, a["i"], dst, ban)
                finally:
                    lock.release()
        except Exception as e:
            # 外部の返事や例外の文面は画面にもログにも残さない。
            with self.jou:
                self.horyuu[ai] = HOZON if isinstance(e, OSError) else MACHI
                self.ver += 1
        finally:
            self.miru[ai].release()

    def _jikkou(self, ai, d, src, dst, ban):
        if (self._tomaru() or ai in self.h.login or self.kiri.ban[ai] != ban
                or not self.h.torinaoshi(ai, jidou="chokuzen")):
            return
        # 旧ログインのまま動く会話がある間は、切り替えで有料残高の判定先を変えない。
        if self.h.kuchi.iru() != KS.BUHIN:
            return
        seki = ai == "Codex" and self.kiri.seki(ai)
        with self.jou, self.h.jou:
            if (self._tomaru() or self.d[ai] is not d or self.kiri.ban[ai] != ban
                    or ai in self.h.login or ai in self.h.sagyou):
                return
            x = self.h.ima()
            ima, l, _ = self._erabu(ai, x, d, time.time() - 60)
            tsugi = next((i for i in l if i in d["known"] and i not in d["excluded"]), "")
            if not ima or ima[0]["i"] != src or ima[1] < d["limit"] or tsugi != dst:
                self.horyuu[ai] = "切り替え直前に枠と登録を確認できなかったため保留中"
                self.ver += 1
                return
            if seki and ima[0]["kc"][0] != "nai":
                w = "有料残高があります。" if ima[0]["kc"][0] == "aru" else "有料残高を確認できません。"
                self.horyuu[ai] = w + SEKI
                self.ver += 1
                return
            g = self.kiri._ato(x, ai, dst)
            s = KR.Shirushi("kirikae", ai, ima[0], g, "jidou", ban)
            z = dict(src=src, dst=dst, at=int(time.time()), kind="sent")
            self._nokosu(ai, {**d, "last": z})
            self.ugoku.add(ai)
        try:
            # 手動の確認用の印は発行しない。実行・一回限りの許可・結果の再確認は手動と共通。
            r = self.kiri._kirikae(s, g, x)
            if r["k"] in ("kawatta", "onaji"):
                kind = "done"
            elif r["k"] in ("matteiru", "fumei"):
                return
            else:
                kind = "failed"
            with self.jou:
                self._nokosu(ai, {**d, "last": {**z, "kind": kind}})
        finally:
            with self.jou:
                self.ugoku.discard(ai)
                self.ver += 1
