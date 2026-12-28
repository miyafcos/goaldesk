"""GoalDesk への読み書き。送信のやり直しはせず、返事を受け取れなければ結果だけを聞く。"""
from __future__ import annotations

import copy
import http.client
import json
import re
import secrets
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from collections.abc import Iterator
from typing import Any

Kotae = dict[str, Any]
Waku = list[list[Any]]
BAN = re.compile(r"[A-Za-z0-9]{1,64}")
AIKOTOBA = re.compile(rb"""<meta\s+name=["']aikotoba["']\s+content=["']([A-Za-z0-9_-]{1,256})["']\s*/?>""", re.I)
WAKARANAI = "届いたか分からない。セッションで確かめてほしい"


# 1 本の送信の中だけで有効。別の bot の通信は止めない。
_TOME: ContextVar[threading.Event | None] = ContextVar("bot_tome", default=None)


@contextmanager
def tomeru_ka(tome: threading.Event) -> Iterator[None]:
    mae = _TOME.set(tome)
    try:
        yield
    finally:
        _TOME.reset(mae)


def _tometa() -> bool:
    event = _TOME.get()
    return event is not None and event.is_set()


class TsunagiDame(RuntimeError):
    """読めなかったことを、空の一覧や「問題なし」と取り違えないための例外。"""


def aikotoba(html: bytes) -> str:
    """GoalDesk の画面から当回の合い言葉を一つだけ読む。ログやファイルには残さない。"""
    hit = AIKOTOBA.findall(html)
    if len(hit) != 1:
        raise TsunagiDame("GoalDesk の合い言葉を確かめられない")
    return hit[0].decode("ascii")


def codex_dame(waku: Waku) -> str:
    """kinou_tsunagu.Kinou.codex_dame と同じく、使用中の口座で 5 時間・7 日の大きい方を見る。"""
    fumei = "Codex の枠の残りを確かめられないので"
    if not isinstance(waku, list):
        return fumei
    ima = [x for x in waku if isinstance(x, list) and len(x) >= 6 and x[0] == "Codex" and x[5] == 1]
    if len(ima) != 1:
        return fumei
    go, nana = ima[0][2:4]
    go = 0 if go is None else go
    if any(type(x) is not int or x < 0 for x in (go, nana)):
        return fumei
    wari = max(go, nana)
    return f"Codex の枠を {wari}% 使っているので" if wari >= 90 else ""


def _kotae(o: Any) -> Kotae | None:
    """入力中の文や内部情報は受け渡さず、届いたかどうかと理由を残す。"""
    if not isinstance(o, dict) or type(o.get("ok")) is not bool or not isinstance(o.get("w"), str):
        return None
    if "wakaranai" in o and (type(o["wakaranai"]) not in (int, bool) or o["wakaranai"] not in (0, 1)):
        return None
    return {k: o[k] for k in ("ok", "w", "wakaranai", "id", "mane", "mada") if k in o}


class Tsunagi:
    """接続先は同じ PC の指定ポートのみ。プロキシ設定や転送先をたどらない。"""

    def __init__(self, saki: int = 8997, *, yomu_byou: float = 12, okuru_byou: float = 240) -> None:
        if type(saki) is not int or not 0 < saki < 65536:
            raise ValueError("つなぎ先の番号が違う")
        self.saki, self.yomu_byou, self.okuru_byou = saki, yomu_byou, okuru_byou

    def _http(self, path: str, b: bytes | None = None, ai: str = "") -> tuple[int, bytes]:
        okuru = b is not None
        c = http.client.HTTPConnection("127.0.0.1", self.saki, timeout=self.okuru_byou if okuru else self.yomu_byou)
        try:
            if okuru:
                c.request("POST", path, body=b, headers={"X-Aikotoba": ai, "Content-Type": "application/json"})
            else:
                c.request("GET", path)
            with c.getresponse() as r:
                return r.status, r.read()
        except (OSError, http.client.HTTPException) as exc:
            raise TsunagiDame("GoalDesk につながらない") from exc
        finally:
            c.close()

    def _yomu(self, path: str, kata: type = dict) -> Any:
        st, b = self._http(path)
        if st != 200:
            raise TsunagiDame(f"GoalDesk から読み取れなかった（{st}）")
        try:
            o = json.loads(b)
        except (ValueError, RecursionError) as exc:
            raise TsunagiDame("GoalDesk の返事を読めなかった") from exc
        if not isinstance(o, kata):
            raise TsunagiDame("GoalDesk の返事の形が違う")
        return o

    def ima(self) -> Kotae:
        return self._yomu("/api/ima")

    def hajime(self) -> Kotae:
        return self._yomu("/api/hajime")

    def rep(self, s: str) -> Kotae:
        """実際に見る会話の分だけ聞く。空の k で全件取ってしまわないようにする。"""
        if not isinstance(s, str) or not all(BAN.fullmatch(i) for i in s.split(",")):
            raise TsunagiDame("セッションの番号が違う")
        return self._yomu("/api/rep?k=" + s)

    def waku(self) -> Waku:
        return self._yomu("/api/waku", list)

    def task(self) -> Kotae:
        return self._yomu("/api/task")

    def okuru(self, s: str, w: str, tsu: str = "") -> Kotae:
        return self._tanomu("okuru", s, w, tsu)

    def tsuzuki(self, s: str, w: str) -> Kotae:
        return self._tanomu("tsuzuki", s, w)

    def hajimeru(self, w: str) -> Kotae:
        return self._tanomu("hajimeru", "", w)

    def tojiru(self, s: str, tsu: str = "") -> Kotae:
        return self._tanomu("tojiru", s, "", tsu)

    def _tanomu(self, k: str, s: str, w: str, tsu: str = "") -> Kotae:
        if k != "hajimeru" and (not isinstance(s, str) or not BAN.fullmatch(s)):
            return {"ok": False, "w": "セッションの番号が違う"}
        if k != "tojiru":
            if not isinstance(w, str) or not w.strip() or len(w) > (2000 if k == "hajimeru" else 600):
                return {"ok": False, "w": "送る文が空か、長すぎる"}
            if w.lstrip().startswith("/") or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", w):
                return {"ok": False, "w": "コマンドや制御文字は送れない"}
        if not isinstance(tsu, str) or len(tsu) > 512:
            return {"ok": False, "w": "セッションの情報が違う"}
        return self._okuri(k, s, w, tsu)

    def _okuri(self, k: str, s: str, w: str, tsu: str) -> Kotae:
        # 再起動で合い言葉が変わる。送信前の失敗と、送ったあとで返事を読めない場合を分ける。
        try:
            st, html = self._http("/")
            if st != 200:
                raise TsunagiDame(f"GoalDesk を開けなかった（{st}）")
            ai = aikotoba(html)
        except TsunagiDame as exc:
            return {"ok": False, "w": str(exc) + "。送っていない"}
        path = "/api/tanomu" if k in ("tsuzuki", "hajimeru") else "/api/" + k
        ban = "bot" + secrets.token_hex(16)
        o = {"ban": ban}
        if s:
            o["tsuzuki" if k == "tsuzuki" else "s"] = s
        if w:
            o["w"] = w
        if tsu:
            o["tsu"] = tsu
        # 合い言葉を取りに行っている間に止めた場合は POST を送らない。
        if _tometa():
            return {"ok": False, "w": "止めたので、していない", "tometa": True}
        try:
            st, b = self._http(path, json.dumps(o).encode("ascii"), ai)
            if st in (200, 400, 403, 404, 413):
                if (r := _kotae(json.loads(b))) and (st == 200 or not r["ok"]):
                    return r
        except (TsunagiDame, ValueError, RecursionError):
            pass
        # POST を繰り返すと、相手の再起動を挟んだときに二重に届く。
        try:
            x = self._yomu("/api/kekka?ban=" + ban)
            if x.get("aru") == 1 and (r := _kotae(x.get("r"))):
                return r
        except TsunagiDame:
            pass
        return {"ok": False, "w": WAKARANAI, "wakaranai": 1}


class NiseTsunagi(Tsunagi):
    """検査用。data に返したい一覧、kotae に送信結果を置く。ネットワークは使わない。"""

    def __init__(self, *, ima: Kotae | None = None, hajime: Kotae | None = None,
                 rep: Kotae | None = None, waku: Waku | None = None, task: Kotae | None = None,
                 kotae: Kotae | list[Kotae] | None = None) -> None:
        self.data = {"ima": ima if ima is not None else {"seki": []},
                     "hajime": hajime if hajime is not None else {"kaiwa": [], "base": 0},
                     "rep": rep if rep is not None else {}, "waku": waku if waku is not None else [],
                     "task": task if task is not None else {}}
        self.kotae = kotae
        self.okutta: list[tuple[str, str, str]] = []
        self.jou = threading.Lock()

    def _http(self, path: str, b: bytes | None = None, ai: str = "") -> tuple[int, bytes]:
        raise AssertionError("検査用では HTTP を呼ばない")

    def _yomu(self, path: str, kata: type = dict) -> Any:
        na, _, k = path.removeprefix("/api/").partition("?k=")
        val = self.data[na]
        if not isinstance(val, kata):
            raise TsunagiDame("GoalDesk の返事の形が違う")
        return copy.deepcopy({i: val[i] for i in k.split(",") if i in val} if k else val)

    def _okuri(self, k: str, s: str, w: str, tsu: str) -> Kotae:
        with self.jou:
            if _tometa():
                return {"ok": False, "w": "止めたので、していない", "tometa": True}
            self.okutta.append((k, s, w))
            if self.kotae is None:
                bun = {"okuru": "セッションに届いた", "tsuzuki": "始めた", "hajimeru": "始めた", "tojiru": "セッションを閉じた"}
                return {"ok": True, "w": bun[k], "mane": 1}
            if isinstance(self.kotae, list):
                if not self.kotae:
                    raise AssertionError("用意した数より多く送ろうとした")
                return copy.deepcopy(self.kotae.pop(0))
            return copy.deepcopy(self.kotae)
