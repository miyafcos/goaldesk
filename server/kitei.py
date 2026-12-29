"""席のモデルを替えると、次から始める会話の既定まで変わる AI がある (Grok と agy はいつも、Codex は一部のモデル)。それを元の値に戻す。

元の値は AI ごとに 1 つだけ data/kitei.json に控える。戻し終わる前に次の席を替えても、控えは書き換えない。
戻すのは、この画面で選んだ値に変わったときだけ。本人が自分で変えた値には触らない。
替えている間は with で囲む。mycmux が応答するのを待って、MATSU 秒よりあとに替わることがある。
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

HOME = Path.home()
BASHO = {"agy": HOME / ".gemini" / "antigravity-cli" / "settings.json", "Grok": HOME / ".grok" / "config.toml", "Codex": HOME / ".codex" / "config.toml"}
KOU = {"agy": ("model",), "Grok": ("default", "default_reasoning_effort"), "Codex": ("model", "model_reasoning_effort")}      # モデルの項目、effort の項目
MATSU = 60                                       # 書き込みは遅れて来る。替えてからこの秒数だけ見る
AGY_EF = re.compile(r" \((?:Low|Medium|High|Extra High|xHigh)\)$", re.I)


def ima(ai: str) -> dict[str, str | None] | None:
    """いまの既定。ファイルが無い・読めないときは None"""
    try:
        o = (json.loads if ai == "agy" else tomllib.loads)(BASHO[ai].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {k: (o.get("models") or {} if ai == "Grok" else o).get(k) for k in KOU[ai]}


def _gyou(ai: str, k: str, v: str) -> str:
    """項目 1 つの、行の中身"""
    return f'"{k}": {json.dumps(v, ensure_ascii=False)}' if ai == "agy" else f"{k} = {json.dumps(v, ensure_ascii=False)}"


def kaku(ai: str, kawari: dict[str, str | None], mae: dict[str, str | None]) -> bool:
    """kawari の項目だけを書き換える (None は、その項目が前に無かったので消す)。ほかの項目が変わる書き換えはしない"""
    p, yomu = BASHO[ai], json.loads if ai == "agy" else tomllib.loads
    s = n = p.read_bytes().decode("utf-8")
    for k, v in kawari.items():
        g = re.escape(_gyou(ai, k, str(mae[k])))
        if v is not None:
            n = re.sub(rf"(?m)^(\s*){g}", lambda m, k=k, v=v: m[1] + _gyou(ai, k, v), n, count=1)
        elif ai == "agy":
            n = re.sub(rf",\s*{g}(?=\s*\}})|{g},\s*", "", n, count=1)
        else:
            n = re.sub(rf"(?m)^\s*{g}[ \t]*\r?\n?", "", n, count=1)
    a, b = yomu(s), yomu(n)
    c = a["models"] if ai == "Grok" else a
    for k, v in kawari.items():
        c.pop(k, None) if v is None else c.update({k: v})
    if a != b or p.read_bytes().decode("utf-8") != s:
        return False
    f, t = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        os.write(f, n.encode("utf-8"))
    finally:
        os.close(f)
    try:
        os.replace(t, p)
    except OSError:                              # ほかで開いていた。呼んだ側が、もう一度来る
        os.unlink(t)
        raise
    return True


class Modoshi:
    def __init__(self, p: Path) -> None:
        self.p, self.jou, self.th = p, threading.Lock(), None
        self.chuu = 0                            # 替えている途中の頼みの数
        try:
            self.d: dict[str, dict[str, Any]] = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.d = {}
        if self.d:                               # 戻す前にサーバーが止まっていた
            self._hajimeru()

    def __enter__(self) -> None:
        with self.jou:
            self.chuu += 1

    def __exit__(self, *_: object) -> None:
        with self.jou:
            self.chuu -= 1
            for x in self.d.values():            # 書き込みは遅れて来るので、終わってからも見る
                x["made"] = max(x["made"], time.time() + MATSU)

    def erabu(self, ai: str, mo: str, na: str, ef: str) -> None:
        """席を替える・新しい席を開く前に呼ぶ。mo = モデルの元の名前、na = 画面の名前"""
        if ai not in KOU or not mo or (i := ima(ai)) is None:
            return
        with self.jou:
            x = self.d.setdefault(ai, {"moto": i, "era": []})
            x["era"].append([na if ai == "agy" else mo, ef])
            x["made"] = time.time() + MATSU
            self._nokosu()
        self._hajimeru()

    def _nokosu(self) -> None:
        self.p.parent.mkdir(parents=True, exist_ok=True)
        self.p.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")

    def _hajimeru(self) -> None:
        if not (self.th and self.th.is_alive()):
            self.th = threading.Thread(target=self._mawaru, daemon=True)
            self.th.start()

    def _mawaru(self) -> None:
        while self.d:
            time.sleep(.4)
            with self.jou:
                for ai in list(self.d):
                    try:
                        self._miru(ai)
                    except (OSError, ValueError, KeyError) as e:      # 別の書き込みと重なった。もう一度見る
                        print("既定を戻せなかった", ai, type(e).__name__, flush=True)

    def _miru(self, ai: str) -> None:
        x, i = self.d[ai], ima(ai)
        if i is None:
            return
        moto, kaeru = x["moto"], {}
        for n, k in enumerate(KOU[ai]):
            if i[k] == moto.get(k):
                continue
            if any((AGY_EF.sub("", str(i[k])) if ai == "agy" else i[k]) == e[n] for e in x["era"]):
                kaeru[k] = moto.get(k)
            else:                                # この画面で選んでいない値 = 本人が変えた。これからは、こちらを元の値とみなす
                moto[k] = i[k]
                self._nokosu()
        if kaeru and (kaku(ai, kaeru, i) or time.time() < x["made"]):
            return
        if time.time() > x["made"] and not self.chuu:      # 書き方が思ったとおりでなくて戻せない物は、ここでやめる
            del self.d[ai]
            self._nokosu()
