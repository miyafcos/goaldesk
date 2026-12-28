"""仕事の時刻ときっかけ。時計は画面と同じ日本時間で渡す。"""
from __future__ import annotations

import calendar
import hashlib
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta

JIDOU = True  # False にすると、自動で動く仕事が全部止まる
KIKKAKE = {"kidou": "PC が起動し直したとき", "owari": "セッションの作業が終わったとき"}
_HI = ("mai", "hei", "w0", "w1", "w2", "w3", "w4", "w5", "w6", "tsuki", "ji")
_JI = re.compile(r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]")


def _fun(ji: str) -> int:
    hour, minute = map(int, ji.split(":"))
    return hour * 60 + minute


def itsu_ok(itsu: dict) -> bool:
    """画面と AI の両方で同じ範囲を認める。7:00 と 07:00 は同じ時刻。"""
    if not isinstance(itsu, dict):
        return False
    kind = itsu.get("k")
    if kind == "yobu":
        return set(itsu) == {"k"}
    if kind == "kikkake":
        key = itsu.get("id")
        return (set(itsu) == {"k", "id", "w"} and isinstance(key, str)
                and key in KIKKAKE and itsu["w"] == KIKKAKE[key])
    if kind != "jikoku" or set(itsu) - {"k", "hi", "ji", "nichi"}:
        return False
    hi = itsu.get("hi")
    if hi not in _HI:
        return False
    # 毎月から他の曜日に替えた直後は、画面に選んでいた日が残る。
    if hi == "tsuki" or "nichi" in itsu:
        nichi = itsu.get("nichi")
        if type(nichi) is not int or not (1 <= nichi <= 28 or nichi == 31):
            return False
    ji = itsu.get("ji", [])
    if not isinstance(ji, list) or len(ji) > 4 or (not ji and hi != "ji"):
        return False
    if not all(isinstance(j, str) and _JI.fullmatch(j) for j in ji):
        return False
    return len({_fun(j) for j in ji}) == len(ji)


def yame_ok(yame: dict) -> bool:
    if not isinstance(yame, dict):
        return False
    if yame.get("k") == "jibun":
        return set(yame) == {"k"}
    if yame.get("k") == "tsukawanai":
        nichi = yame.get("nichi")
        return set(yame) == {"k", "nichi"} and type(nichi) is int and nichi == 30
    if yame.get("k") == "jouken":
        w = yame.get("w")
        return (set(yame) == {"k", "w"} and isinstance(w, str) and 0 < len(w) <= 200
                and w.isprintable() and bool(w.strip()))
    return False


def _au(itsu: dict, ima: datetime) -> bool:
    hi = itsu["hi"]
    if hi == "tsuki":
        matsu = calendar.monthrange(ima.year, ima.month)[1]
        return ima.day == min(itsu["nichi"], matsu)
    if hi == "hei":
        return ima.weekday() < 5
    return hi in ("mai", "ji") or hi == f"w{ima.isoweekday() % 7}"


def tsugi(itsu: dict, ima: datetime) -> datetime | None:
    """今より後の最初の時刻。呼んだとき・きっかけ・不正な設定には予定時刻が無い。"""
    if not itsu_ok(itsu) or itsu["k"] != "jikoku":
        return None
    if itsu["hi"] == "ji":
        return ima.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    fun = sorted(_fun(j) for j in itsu["ji"])
    kyou = ima.replace(hour=0, minute=0, second=0, microsecond=0)
    # 月ごとでも、翌月の同じ日または末日までに必ず次がある。
    for n in range(32):
        hi = kyou + timedelta(days=n)
        if _au(itsu, hi):
            for t in fun:
                yotei = hi + timedelta(minutes=t)
                if yotei > ima:
                    return yotei
    return None


def kidoushita(mae: datetime | None, ima: datetime, keika: float) -> str:
    """前回の確認より後に PC が起動したときだけ、その起動時刻を返す。

    keika は OS の起動からの秒数。前回が不明な初回やサーバーだけの再起動は除く。
    """
    if (mae is None or type(keika) not in (int, float)
            or not 0 <= keika < (ima - mae).total_seconds()):
        return ""
    return (ima - timedelta(seconds=keika)).isoformat(timespec="seconds")


def owatta(mae: list[dict], ima: list[dict]) -> tuple[str, ...]:
    """GoalDesk の seki で「動いている」から「報告」に変わった回だけを選ぶ。"""
    ugo = {s["id"] for s in mae if isinstance(s, dict) and s.get("st") == "ugo"
           and isinstance(s.get("id"), str) and s["id"]}
    owari = []
    for s in ima:
        if not isinstance(s, dict) or s.get("st") != "hou" or s.get("yomenai"):
            continue
        sid, at = s.get("id"), s.get("at")
        if isinstance(sid, str) and sid in ugo and type(at) is int and at > 0:
            owari.append(f"{sid}:{at}")
    return tuple(owari)


def _deban(itsu: dict, ima: datetime, kidou: str, owari: tuple[str, ...]) -> tuple[str, ...]:
    if not itsu_ok(itsu) or itsu["k"] == "yobu":
        return ()
    if itsu["k"] == "kikkake":
        return (kidou,) if itsu["id"] == "kidou" else owari
    if not _au(itsu, ima):
        return ()
    if itsu["hi"] == "ji":
        au = ima.minute == 0
    else:
        au = any(_fun(j) == ima.hour * 60 + ima.minute for j in itsu["ji"])
    return (ima.isoformat(timespec="minutes"),) if au else ()


class Toki:
    """1 分に 1 回以上、同じインスタンスにその時点の一覧と新しい出来事を渡す。"""

    def __init__(self) -> None:
        self._sumi: OrderedDict[str, None] = OrderedDict()
        self._jou = threading.Lock()

    def _ichido(self, ban: str) -> bool:
        with self._jou:
            if ban in self._sumi:
                return False
            self._sumi[ban] = None
            # ponytail: 手元は最近の 4096 件。再起動をまたぐ二重受付は共通の ban で防ぐ。
            if len(self._sumi) > 4096:
                self._sumi.popitem(last=False)
            return True

    def ugokasu(self, bots: list[dict], ima: datetime,
                hajimeru: Callable[[str, str, str], dict],
                kidou: str = "", owari: Iterable[str] = ()) -> list[dict]:
        """hajimeru(bot, 仕事, ban) は自動の受付。実行側で saki と同時実行を確かめる。

        停止中に過ぎた時刻をさかのぼって起動しない。断られた回も自動で再試行しない。
        """
        if not JIDOU:
            return []
        kekka = []
        kanryou = tuple(owari) if isinstance(owari, (tuple, list)) else ()
        for bot in bots:
            if bot.get("archive") is not None:
                continue
            for shigoto in bot.get("shigoto", []):
                if shigoto.get("on") is not True:
                    continue
                itsu = shigoto.get("itsu")
                for dekigoto in _deban(itsu, ima, kidou, kanryou):
                    if not isinstance(dekigoto, str) or not dekigoto:
                        continue
                    b, s = bot["id"], shigoto["id"]
                    moto = f"{b}/{s}/{itsu.get('id', 'jikoku')}/{dekigoto}"
                    ban = "jidou" + hashlib.blake2s(moto.encode(), digest_size=16).hexdigest()
                    if self._ichido(ban):
                        kekka.append(hajimeru(b, s, ban))
        return kekka
