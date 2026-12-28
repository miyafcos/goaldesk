"""bot の設定は丸ごと入れ替え、記録と頼みの受領・結果は追記する。"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from contextlib import suppress
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .bot_settei import TE, ZAI, hajime

JST = timezone(timedelta(hours=9))
Obj = dict[str, Any]


def jidai() -> str:
    return datetime.now(JST).isoformat(timespec="seconds")


def bango() -> str:
    return secrets.token_hex(8)


def bangou_ka(i: Any) -> bool:
    return isinstance(i, str) and bool(re.fullmatch("[a-zA-Z0-9]{1,64}", i))


def sagasu(l: list[Obj], i: str) -> Obj:
    if bangou_ka(i):
        for x in l:
            if x["id"] == i:
                return x
    raise ValueError("該当する番号が見つからない。画面を開き直してほしい")


def bun(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def kaku(p: Path, w: str) -> None:
    """同じドライブで書き終え、内容の一致を確かめてから置き換える。"""
    p.parent.mkdir(exist_ok=True, parents=True)
    tmp = p.with_name(f".{p.name}.{bango()}.tmp")
    try:
        with tmp.open("xb") as f:
            f.write(w.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        if tmp.read_bytes().decode("utf-8") != w:
            raise OSError("保存した内容が一致しない")
        os.replace(tmp, p)
    except OSError:
        with suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise


def tsuiki(p: Path, o: Obj) -> None:
    line = (bun(o) + "\n").encode("utf-8")
    with p.open("ab") as f:
        hajime = f.tell()
        try:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        except OSError:
            # 半分だけ書けた行に次の行がつながると、次の起動で全部読めなくなる。
            with suppress(OSError):
                f.close()
            with suppress(OSError):
                os.truncate(p, hajime)
            raise


def ichiran(p: Path) -> list[Obj]:
    """異常終了で途切れた末尾だけを分ける。中ほどが壊れていれば起動を断る。"""
    if not p.exists():
        return []
    lines = p.read_bytes().split(b"\n")
    try:
        rows = [json.loads(line) for line in lines[:-1] if line]
    except (ValueError, UnicodeError):
        raise ValueError(f"記録を読めない。途中の行が壊れている: {p}") from None
    if lines[-1]:
        try:
            rows.append(json.loads(lines[-1]))
        except (ValueError, UnicodeError):
            # 控えには読めなかった部分も含めて残す。
            hikae = p.with_name(f"{p.name}.{bango()}.bak")
            with hikae.open("xb") as f:
                f.write(b"\n".join(lines))
            kaku(p, b"\n".join(lines[:-1] + [b""]).decode("utf-8"))
        else:
            with p.open("ab") as f:
                f.write(b"\n")
    return rows


class Dai:
    """変更は API のロックの中でだけ行う。画面と AI に渡す物はその都度写す。"""

    def __init__(self, ne: Path):
        self.ne = ne.resolve()
        self.ne.mkdir(parents=True, exist_ok=True)
        self._kagi = (self.ne / "bot.lock").open("a+b")
        try:
            self._kagi.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._kagi.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._kagi, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._kagi.close()
            raise OSError("この保存先はすでに開いている") from None
        try:
            self._yomu()
        except BaseException:
            self.owaru()
            raise

    def owaru(self) -> None:
        self._kagi.close()

    def _yomu(self) -> None:
        self.p = self.ne / "bot.json"
        self.uketsuke = self.ne / "uketsuke.jsonl"
        (self.ne / "kiroku").mkdir(exist_ok=True)
        self.v = time.time_ns() // 1000
        self._yomu_heya()
        if not self.p.exists():
            self.hozon([hajime()], [])
        else:
            try:
                d = json.loads(self.p.read_bytes())
                self.bots, self.ushi = d["bots"], d["ushi"]
            except (ValueError, KeyError, TypeError):
                raise ValueError(f"bot の設定を読めない。{self.p} を、{self.ne / 'hikae'} の新しい控えに置き換えてほしい") from None
            self.v = max(self.v, d["v"] + 1)
            if not isinstance(self.bots, list) or not isinstance(self.ushi, list):
                raise ValueError("bot の設定を読めない")
        self.log: dict[str, list[Obj]] = {}
        self.by_id: dict[str, dict[str, Obj]] = {}
        self.kotae: dict[str, Obj] = {}
        self.ugoki: dict[str, Obj] = {}
        self.rireki: dict[str, Obj] = {}
        self.kaisu: dict[str, int] = {}
        self.tomatta: dict[str, dict[str, Obj]] = {"tame": {}, "an": {}}
        self.togire: list[tuple[str, str, str]] = []    # 途中で終わった仕事 (bot・仕事・行)。続けて 3 回目なら、時計を動かす前に止める
        for tokoro in [*self.bots, *self.heya]:
            b = tokoro["id"]
            if not bangou_ka(b) or b in self.log:
                raise ValueError("bot かグループの番号が正しくない")
            self.log[b], self.by_id[b] = [], {}
            for row in ichiran(self._log_p(b)):
                self._kasane(b, row)
        for row in ichiran(self.uketsuke):
            ban = row["ban"]
            if "kotae" in row:
                self.kotae[ban] = row["kotae"]
            elif "ugoki" in row:
                self.ugoki[ban] = row["ugoki"]
            elif "owari" in row:
                self.ugoki.pop(ban, None)
            else:
                self.kotae[ban] = {"ok": False, "wakaranai": 1, "w": "途中で止まった。やり直していない", "v": self.v}
        self._fukkyuu()
        # 試した結果と案は記録に保存しない。古い画面から同じ番号を照会しても待ち続けない。
        for r in self.kotae.values():
            for k in ("an", "tame"):
                if r.get(k) and r[k] not in self.tomatta[k]:
                    self.tomatta[k][r[k]] = {"ok": False, "owari": "ng",
                                              "w": "GoalDesk が起動し直したので、" + ("案が残っていない。もう一度頼んでほしい" if k == "an"
                                                   else "結果が残っていない。もう一度試してほしい")}

    def _yomu_heya(self) -> None:
        """グループは別のファイルに置く。前の版に戻しても、bot.json はそのまま読める。"""
        self.ph = self.ne / "heya.json"
        self.heya, self.fu = [], {}
        if not self.ph.exists():
            return
        try:
            d = json.loads(self.ph.read_bytes())
            self.heya, self.fu = d["heya"], d["fu"]
        except (ValueError, KeyError, TypeError):
            aru = any((self.ne / "hikae").glob("heya*.json"))
            raise ValueError(f"グループの設定を読めない。{self.ph} を" + (f"、{self.ne / 'hikae'} の新しい控えに置き換えてほしい" if aru else
                             "別の場所へ移すと、グループの無い状態で始まる")) from None
        if not isinstance(self.heya, list) or not isinstance(self.fu, dict):
            raise ValueError("グループの設定を読めない")
        self.v = max(self.v, d["v"] + 1)

    def _fukkyuu(self) -> None:
        for b, log in self.log.items():
            for row in log:
                if not any(t["st"] == "chuu" for t in row.get("te", [])):
                    continue
                te = deepcopy(row["te"])
                for t in te:
                    if t["st"] == "chuu":
                        t.update(st="wakaranai", ok=False, wakaranai=1, kekka="途中で止まった。届いたか分からない")
                    elif t["st"] == "mada" and t.get("v") == "jibun" and not t.get("kiku"):
                        t.update(st="shinai", kekka="途中で止まったので、していない")
                self.kiroku(b, {"kae": row["id"], "te": te, "owari": "ng", "w": "途中で止まった"})
        for ban, u in list(self.ugoki.items()):
            b, n, k, jibun = u.get("h") or u["b"], u["id"], u["k"], u.pop("bun", None)
            ate, tomari = u.pop("machi", {}), u.pop("tomari", "")
            ato = u.pop("ato", [])
            if jibun and b in self.log and jibun["id"] not in self.by_id[b]:
                self.kiroku(b, jibun)
            if k in ("ugokasu", "kotae") and u.get("s") and u["b"] in self.log:
                self.togire.append((u["b"], u["s"], n if k == "ugokasu" else ""))
            if k in self.tomatta:
                self.tomatta[k][n] = {"ok": False, "owari": "ng", "w": "途中で止まった"}
            elif b in self.log:
                if n not in self.by_id[b]:
                    if u.get("oya") not in self.by_id[b]:
                        u = {k: v for k, v in u.items() if k != "oya"}
                    mae = next((x for x in reversed(self.log[b]) if x.get("oya") == u.get("oya")), {})
                    if tomari in self.by_id[b]:     # まだ始めていない「続ける」は、押す前に戻す
                        self.kiroku(b, {"kae": tomari, "sumi": False})
                    elif k != "tanomu" or u.get("h") and u["b"] or mae.get("w") != "途中で止まった":        # 待っていた文の分だけ重ねない
                        # 答える bot が決まる前なら、宛先を残す。順に答えるはずだった後の bot の分も、1 体ずつ残す
                        for i, x in enumerate([u["b"], *ato]):
                            self.kiroku(b, {**u, **({} if x else ate), **({"id": bango()} if i else {}), "b": x, "bot": x or b, "t": jidai(), "owari": "ng", "w": "途中で止まった", "byou": 0})
                    elif (moto := (u.get("tazu") or [""])[-1]) in self.by_id[b]:
                        self.kiroku(b, {"kae": moto, "yomazu": 1, "tazu": u["tazu"][:-1], **ate})
                else:
                    row = self.by_id[b][n]
                    te = deepcopy(row.get("te", []))
                    for t in te:
                        if t["st"] == "mada" and (k == "yaru" or t.get("v") == "jibun" and not t.get("kiku")):
                            t.update(st="shinai", kekka="途中で止まったので、していない")
                    if te != row.get("te", []):
                        self.kiroku(b, {"kae": n, "owari": "ng", "w": "途中で止まった", "te": te})
            self.owatta(ban)

    def hozon(self, bots: list[Obj], ushi: list[str]) -> None:
        self._oku(self.p, {"v": self.v + 1, "bots": bots, "ushi": ushi})
        self.bots, self.ushi = bots, ushi
        self.v += 1

    def hozon_h(self, heya: list[Obj], fu: Obj) -> None:
        self._oku(self.ph, {"v": self.v + 1, "heya": heya, "fu": fu})
        self.heya, self.fu = heya, fu
        self.v += 1

    def _oku(self, p: Path, o: Obj) -> None:
        """控えは更新順の 20 枠。次の 1 枠だけを差し替える。"""
        if p.exists():
            old = p.read_bytes().decode("utf-8")
            json.loads(old)
            slots = [self.ne / "hikae" / f"{p.stem}{i:02}.json" for i in range(20)]
            kaku(min(slots, key=lambda x: x.stat().st_mtime_ns if x.exists() else 0), old)
        kaku(p, bun(o) + "\n")

    def bot(self, b: str, shimatta: bool = False) -> Obj:
        x = sagasu(self.bots, b)
        if x.get("archive") and not shimatta:
            raise ValueError("この bot はアーカイブしてある")
        return x

    def heya_(self, h: str, shimatta: bool = False) -> Obj:
        x = sagasu(self.heya, h)
        if x.get("archive") and not shimatta:
            raise ValueError("このグループはアーカイブしてある")
        return x

    def is_heya(self, h: str) -> bool:
        return any(x["id"] == h for x in self.heya)

    def tokoro(self, h: str, shimatta: bool = False) -> Obj:
        """話す所。bot 1 体とのトークか、グループ。"""
        return self.heya_(h, shimatta) if self.is_heya(h) else self.bot(h, shimatta)

    def iru(self, h: str, b: str) -> bool:
        """その bot が、いまその所で動いてよいか。アーカイブした所と、外したメンバーには何もさせない。"""
        x = self.tokoro(h, True)
        return not x.get("archive") and not self.bot(b, True).get("archive") and (h == b or b in x["men"])

    def okutta(self) -> list[Obj]:
        """設定から外れた所の、10 分以内の記録。控えに戻した時も、同じ文を二重に送らないために使う。"""
        l = []
        for p in (self.ne / "kiroku").glob("*.jsonl"):
            if p.stem not in self.log and time.time() - p.stat().st_mtime < 900:
                with suppress(ValueError):
                    l += ichiran(p)
        return l

    def kaeru_h(self, x: Obj, *, atarashii: bool = False) -> None:
        h = x["id"]
        if atarashii:
            if h in self.log:
                raise ValueError("このグループはもうある")
            self.hozon_h([*self.heya, x], self.fu)
            self.log[h], self.by_id[h] = [], {}
        else:
            self.heya_(h, True)
            self.hozon_h([x if y["id"] == h else y for y in self.heya], self.fu)
        self.kaisu[h] = self.v

    def kaeru(self, x: Obj, *, atarashii: bool = False) -> None:
        b = x["id"]
        if atarashii:
            if b in self.log:
                raise ValueError("この bot はもうある")
            self.hozon([*self.bots, x], self.ushi)
            self.log[b], self.by_id[b] = [], {}
        else:
            self.bot(b, True)
            self.hozon([x if y["id"] == b else y for y in self.bots], self.ushi)
        self.kaisu[b] = self.v

    def hikaeru(self, key: str, mae: Obj | None) -> str:
        # ponytail: 画面の「元に戻す」は同じ起動中の直近 60 件。設定と記録は再起動後も残る。
        n = bango()
        self.kaisu[key] = self.v
        self.rireki[n] = {"key": key, "v": self.v, "mae": mae}
        if len(self.rireki) > 60:
            self.rireki.pop(next(iter(self.rireki)))
        return n

    def modosu(self, n: str) -> None:
        r = self.rireki.get(n)
        if not r or r["v"] != self.kaisu.get(r["key"]):
            raise ValueError("そのあとに変更があったか、もう元に戻している")
        key = r["key"]
        if key.startswith("ushi/"):
            self.hozon(self.bots, [i for i in self.ushi if i != key[5:]])
            self.kaisu[key] = self.v
        elif self.is_heya(key):
            self.kaeru_h(r["mae"])
        else:
            self.kaeru(r["mae"])
        self.rireki.pop(n)

    def uketa(self, ban: str) -> None:
        tsuiki(self.uketsuke, {"ban": ban})

    def kaesu(self, ban: str, kotae: Obj) -> None:
        self.kotae[ban] = kotae
        tsuiki(self.uketsuke, {"ban": ban, "kotae": kotae})

    def ugokasu(self, ban: str, row: Obj) -> None:
        tsuiki(self.uketsuke, {"ban": ban, "ugoki": row})
        self.ugoki[ban] = row

    def owatta(self, ban: str) -> None:
        tsuiki(self.uketsuke, {"ban": ban, "owari": True})
        self.ugoki.pop(ban, None)

    def _log_p(self, b: str) -> Path:
        if not bangou_ka(b):
            raise ValueError("bot の番号が違う")
        return self.ne / "kiroku" / f"{b}.jsonl"

    def _kasane(self, b: str, row: Obj) -> None:
        if "kae" in row:
            self.by_id[b][row["kae"]].update({k: v for k, v in row.items() if k != "kae"})
        else:
            self.by_id[b][row["id"]] = row
            self.log[b].append(row)

    def kiroku(self, b: str, row: Obj) -> None:
        if b not in self.by_id:
            raise ValueError("この bot が見つからない")
        if "kae" in row:
            if (not bangou_ka(row["kae"]) or row["kae"] not in self.by_id[b]
                    or row.keys() & {"bot", "id", "h", "oya"}):
                raise ValueError("書き換える記録の番号が違う")
        elif (not bangou_ka(row.get("id")) or row["id"] in self.by_id[b]
              or row.get("h", row.get("bot", b)) != b or row.get("oya") and row["oya"] not in self.by_id[b]):
            raise ValueError("記録の番号が違うか、すでに記録してある")
        tsuiki(self._log_p(b), row)
        self._kasane(b, row)
        self.v += 1

    def mono(self, b: str, m: Obj) -> Obj:
        i = bango()
        self.tokoro(b)
        kaku(self.ne / "mono" / b / f"{i}.md", m["w"])
        return {"id": i, "na": m["na"], "sho": m["sho"], "t": jidai()}

    def yomu_mono(self, b: str, i: str) -> Obj:
        self.tokoro(b, True)
        if bangou_ka(i):
            for row in reversed(self.log[b]):
                for m in row.get("mono", []):
                    if m["id"] == i:
                        return {**m, "w": (self.ne / "mono" / b / f"{i}.md").read_bytes().decode("utf-8")}
        raise KeyError(i)
