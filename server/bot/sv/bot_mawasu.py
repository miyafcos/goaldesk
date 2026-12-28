"""自動の仕事を始める。15 秒ごとに時計とセッションを見て、時刻ときっかけを bot_api の jikan に渡す。"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .bot_dai import JST, Obj, kaku
from .bot_toki import kidoushita, owatta
from .bot_tsunagi import TsunagiDame

MATOMERU = timedelta(minutes=10)  # セッションが続けて終わっても、仕事を始めるのは 10 分に 1 回まで
OKURE = 5                         # PC が重くて遅れたとき、さかのぼって見る分の数
HIKAE = timedelta(minutes=5)      # 動いていた時刻をファイルに残す間隔


class Mawasu:
    def __init__(self, ne: Path, ima: Callable[[], Obj], kikkake: Callable[[], set[str]],
                 jikan: Callable[..., object], bot_no_bun: Callable[[str], bool]) -> None:
        self.p, self.ima, self.kikkake, self.jikan, self.bot_no_bun = ne / "jikan.json", ima, kikkake, jikan, bot_no_bun
        self.mae = self.kaita = self._yomu()
        self.fun: datetime | None = None
        self.seki: list[Obj] | None = None
        self.owatta: list[str] = []
        self.hajimete = True  # PC の起動は、このサーバーが始まって最初につながるまでの間だけ見る。時計が飛んでも誤らない
        self.owari_t: datetime | None = None
        self.tome = threading.Event()
        self.thread = threading.Thread(target=self._hashiru, name="bot-jidou", daemon=True)

    def _yomu(self) -> datetime | None:
        """前に動いていた時刻。読めなければ初回と同じに扱い、起動のきっかけでは始めない。"""
        try:
            t = datetime.fromisoformat(json.loads(self.p.read_text(encoding="utf-8"))["mae"])
            return t if t.tzinfo else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _oboeru(self, ima: datetime, sugu: bool = False) -> None:
        self.mae = ima
        if sugu or self.kaita is None or abs(ima - self.kaita) >= HIKAE:
            try:
                kaku(self.p, json.dumps({"mae": ima.isoformat(timespec="seconds")}))
                self.kaita = ima
            except OSError as e:
                # 書けなくても、時刻ときっかけの仕事は始める。次の回にもう一度書く。
                logging.warning("動いていた時刻を保存できなかった (%s)", type(e).__name__)

    def ikkai(self, ima: datetime, keika: float) -> None:
        """keika は PC の起動からの秒数。"""
        kikkake = self.kikkake()
        kidou = kidoushita(self.mae, ima, keika) if self.hajimete else ""
        self.hajimete = bool(kidou)
        if kidou or "owari" in kikkake:
            try:
                seki = self.ima().get("seki")
            except TsunagiDame:
                seki = None
            if isinstance(seki, list):
                if self.seki is not None and "owari" in kikkake:
                    self.owatta += [x for x in owatta(self.seki, seki) if not self.bot_no_bun(x.partition(":")[0])]
                self.seki = seki
                self._oboeru(ima, bool(kidou))
                self.hajimete = False
            else:
                # GoalDesk がまだ開いていない。起動のきっかけは、つながってから渡す。
                kidou = ""
        else:
            self._oboeru(ima)
        if "owari" not in kikkake:
            self.seki, self.owatta = None, []
        owari: tuple[str, ...] = ()
        if self.owatta and (self.owari_t is None or ima - self.owari_t >= MATOMERU):
            owari, self.owatta, self.owari_t = tuple(self.owatta), [], ima  # 同じ仕事は jikan が 1 回にまとめる
        kono = ima.replace(second=0, microsecond=0)
        fun = self.fun + timedelta(minutes=1) if self.fun else kono
        fun = max(fun, kono - timedelta(minutes=OKURE))
        while fun < kono:
            self.jikan(fun)
            fun += timedelta(minutes=1)
        self.jikan(kono, kidou, owari)
        self.fun = kono

    def _hashiru(self) -> None:
        while not self.tome.wait(15):
            try:
                # monotonic は PC の起動から数える。Mac ではスリープの間は進まないが、見るのは最初だけなので誤らない。
                self.ikkai(datetime.now(JST), time.monotonic())
            except Exception as e:
                logging.error("自動の処理が 1 回止まった (%s)", type(e).__name__)

    def hajimeru(self) -> None:
        self.thread.start()

    def owaru(self) -> None:
        self.tome.set()
        if self.thread.ident:
            self.thread.join()
