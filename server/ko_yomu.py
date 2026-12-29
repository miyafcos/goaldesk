"""セッション 1 つが動かした子 (サブエージェント・Workflow・別のタブの作業者・別の CLI) を、終わった分まで含めて渡す。どの記録も読むだけ。

kotaeru(s, v)      会話 s の子の一覧。/api/ko?s=会話&v=画面が持っている版
hitori(s, i, n)    子 1 つの会話。/api/ko?s=会話&i=子&n=画面が持っている行の数
soeru(r, s, tsu)   左の一覧に出す数 (終わった子の数・動いている Workflow) を、セッションの様子に足す

記録は 1 本で 30 MB を超えることがある。一覧は頼みと返した文だけを拾い、読み終えた分は data/ko_matome.json に残す。
読み切れなかった分は mada に数を入れて返し、画面が続きを聞き直す。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import threading
import time
from collections import Counter, OrderedDict
from pathlib import Path
from kinou import ai_shurui as AS
from typing import TYPE_CHECKING, Any, Iterator

import agento as AG
import ko_hitokoto as HI
import ko_nagare as NG
import kotoba as KO
import kura as KU
import moderu as MO
import yomu as Y
import yomu_hoka as YH

if TYPE_CHECKING:
    from tsunagari import Tsunagari
    from ugoku_seki import Genba, Seki

DATA = Path(__file__).resolve().parent / "data"
BYOU = .7                                        # 1 回の問い合わせで、記録を読む秒数の上限
NOKOSU = 30 * 86400
OWATTA = 600                                      # これより長く増えていない記録は、もう増えないとみて、読み手を捨てる
COORD = re.compile(r"^(?:The coordinator|Your caller|The caller|Another agent)[^\n:]{0,80}:\s*")
ATO = re.compile(r"\n+(?:Address this|Continue with|Take this into account|This message was)[^\n]*$")
SYS = re.compile(r"<system-reminder>[\s\S]*?</system-reminder>\s*")
JOU = threading.RLock()

GB: Genba | None = None                          # mycmux のセッション。haishin.py が入れる
SOTO: Any = None                                 # 外のターミナルのセッションを持つ物 (同じ)
KAKU = False                                     # data/ に書くか。tsunagu で決まる。検査用のサーバーでは書かない


def tsunagu(gb: Genba, soto: Any, kaku: bool, kiku: bool) -> None:
    """haishin.py が、立ち上がるときに 1 回だけ呼ぶ"""
    global GB, SOTO, KAKU
    GB, SOTO, KAKU = gb, soto, kaku
    HI.hajimeru(kaku, kiku)


def bun(c: Any) -> str:
    return c if isinstance(c, str) else "\n".join(str(b.get("text") or "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")


class Kiroku(AG.Ko):
    """Claude の記録 1 本。karui なら、頼みと返した文・始まりと終わりだけを拾う。
    ban = 往復 [始まり, 終わり (0 = まだ), 返した文, 途中で止まったか]。頼まれるたびに 1 つ増える。返したあとに自分で動き直した分は、前の往復の続き
    gyo = 会話の行 [時刻, 種類 (q 頼み・iu 途中の言葉・te 作業・re 返した文), 文]"""

    karui = True

    def __post_init__(self) -> None:
        super().__post_init__()
        self.ban: list[list[Any]] = []
        self.gyo: list[list[Any]] = []
        self.watashita = False                   # この往復で、返す道具を使って渡したか。使ったら、そのあとの文は結果に数えない
        self.kaesu: dict[str, str] = {}

    def kakikake(self, ln: bytes, o: dict[str, Any]) -> None:
        super().kakikake(ln, o)
        self.hajimari(ln)

    def torikesu(self) -> None:
        super().torikesu()
        if self.ban:
            self.ban[-1][1:] = [0, "", 0]
        if self.gyo and self.gyo[-1][1] == "re":
            self.gyo.pop()

    def _gyou(self, ln: bytes, at: int, owari: bool | None = None) -> None:
        hito = b'"type":"user"' in ln and b'"message"' in ln
        ai = not hito and b'"type":"assistant"' in ln and b'"message"' in ln
        if not hito and not ai:
            return
        kekka = hito and (b'"tool_result"' in ln[:3000] or len(ln) > Y.OOKII)
        if not self.karui:
            super()._gyou(ln, at, owari)
            self.utsusu()
        if hito and not kekka:
            self.tanomi(ln)
        elif kekka:
            tid = Y.TID.search(ln) if self.kaesu else None
            w = self.kaesu.pop(tid[1].decode(), "") if tid else ""
            if b'"toolEndsTurn":true' in ln:
                self.owari(ln, w, dougu=bool(w))
        elif owari is False:
            self.hajimari(ln)
            if b'"name":"SubagentHandback"' in ln:
                # GPT は呼び出しただけではまだ返していない。同じ道具の結果で文を渡す。
                for b in json.loads(ln)["message"]["content"]:
                    if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SubagentHandback" and b.get("id"):
                        self.kaesu[b["id"]] = str((b.get("input") or {}).get("message") or "").strip()
        elif owari or b'"name":"SubagentHandback"' in ln or b'"stop_reason":"end_turn"' in ln or b'"model":"<synthetic>"' in ln:
            self.kaeshi(ln)
        elif not self.ban or self.ban[-1][1] or not self.model:
            self.hajimari(ln)

    @staticmethod
    def toki(ln: bytes) -> float:
        m = Y.TS.search(ln, max(0, len(ln) - 4000)) or Y.TS.search(ln)
        return Y.epoch(m[1].decode() + "Z") if m else 0.0

    def hajimari(self, ln: bytes) -> None:
        """動き始めた。返したあとなら、前の往復を開き直す。モデルの名前も、ここで拾う"""
        if self.ban:
            self.ban[-1][1] = 0
        elif t := self.toki(ln):
            self.ban.append([t, 0, "", 0])
        if not self.model and AS.kiroku_ai(self.path) == AS.CC:
            with contextlib.suppress(ValueError, AttributeError):
                o = json.loads(ln)
                mo = (o.get("message") or {}).get("model")
                if mo and mo != "<synthetic>":
                    self.model, self.effort = mo, o.get("effort") or ""
        elif not self.model and (m := re.search(rb'"model":"(claude[^"]+)"', ln)):
            self.model = m[1].decode()
            if e := re.search(rb'"effort":"(\w+)"', ln[-3000:]):
                self.effort = e[1].decode()

    def tanomi(self, ln: bytes) -> None:
        try:
            o = json.loads(ln)
        except ValueError:
            return
        t = Y.epoch(o["timestamp"]) if o.get("timestamp") else 0.0
        w = SYS.sub("", bun((o.get("message") or {}).get("content"))).strip()
        if not t or not w or o.get("isCompactSummary") or w.startswith("This session is being continued"):
            return
        if w.startswith("[Request interrupted"):
            if self.ban and not self.ban[-1][1]:
                self.ban[-1][1] = t
                if not self.ban[-1][2]:
                    self.ban[-1][2:] = ["途中で止めた", 1]
            return
        kind = (o.get("origin") or {}).get("kind")
        if o.get("isMeta") and kind != "coordinator" or w.startswith(("<local-command", "<command-name>/", "<task-notification>", "Caveat:")):
            return
        if not self.ban or self.ban[-1][1]:
            self.ban.append([t, 0, "", 0])
            self.watashita = False
        self.gyo.append([round(t), "q", ATO.sub("", COORD.sub("", w)).strip()])

    def kaeshi(self, ln: bytes) -> None:
        try:
            o = json.loads(ln)
        except ValueError:
            return
        m = o.get("message") or {}
        c = m.get("content") or []
        d = next((str((b.get("input") or {}).get("message") or "") for b in c if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SubagentHandback"), "").strip()
        w, tm = d or bun(c).strip(), 0
        if m.get("model") == "<synthetic>" and w and (r := KO.tomari(w)) is not None:
            if not r:
                return
            w, tm = r, 1                         # 返事ではなく、止まった知らせ
        self.hajimari(ln)
        self.owari(ln, w, Y.epoch(o["timestamp"]) if o.get("timestamp") else 0.0, tm, bool(d))

    def owari(self, ln: bytes, w: str, t: float = 0.0, tm: int = 0, dougu: bool = False) -> None:
        """番の終わり。w が空なのは、道具の結果で終わったときと、考えの行と文の行に分かれた返事の、考えの行"""
        if not self.ban:
            return
        b = self.ban[-1]
        b[1] = b[1] or t or self.toki(ln)
        if not w or (tm and b[2]):
            return
        if self.watashita and not dougu:
            self.gyo.append([round(b[1]), "iu", w])
            return
        self.watashita = self.watashita or dougu
        b[2:] = [w, tm]
        mae = next((g for g in reversed(self.gyo) if g[1] in ("q", "re")), None)
        if not mae or mae[1:] != ["re", w]:
            self.gyo.append([round(b[1]), "re", w])

    def utsusu(self) -> None:
        """していたことと、途中の言葉を、会話の行に移す"""
        while self.te:
            x = self.te.popleft()
            if x.k == "iu":
                self.gyo.append([round(x.t), "iu", x.w])
            elif x.k != "kan" and x.w:
                f = KO.yomeru(KO.na(x.f)) if x.f else ""
                self.gyo.append([round(x.t), "te", x.w if not f or f in x.w else f"{x.w}　{f}"])

    def dougu(self, t: float, b: dict[str, Any]) -> None:
        if b.get("name") not in ("SubagentHandback", "StructuredOutput"):
            super().dougu(t, b)


class Zenbu(Kiroku):
    """会話を全部読む。子を 1 つ開いたときだけ使う"""
    karui = False


# ---------- まとめ。記録 1 本 → {sz, mt, mo, ef, ban, q}。鍵やパスワードは、短く切る前に伏せる (切ったあとでは、伏せる決まりに当たらない) ----------
_M: dict[str, dict[str, Any]] | None = None
_K: dict[str, Kiroku] = {}
_KAWATTA, _KAITA = False, 0.0


def _moto() -> dict[str, dict[str, Any]]:
    global _M
    if _M is None:
        try:
            _M = json.loads((DATA / "ko_matome.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _M = {}
    return _M


def nokosu() -> None:
    """読み終えたまとめを、30 秒に 1 回まで書き出す。1 日より前の返した文は、1 行に縮めて持つ"""
    global _KAWATTA, _KAITA
    now, m = time.time(), _moto()
    if not _KAWATTA or not KAKU or now - _KAITA < 30:
        return
    _KAWATTA, _KAITA = False, now
    for x in m.values():
        for b in x["ban"]:
            if b[1] and now - b[1] > HI.ATARASHII and len(b[2]) > 100:
                b[2] = HI.atama(b[2])
    KU.nokosu({k: x for k, x in m.items() if now - x["mt"] <= NOKOSU}, DATA / "ko_matome.json")      # 古い物も、動いている間は覚えておく (捨てると、聞かれるたびに読み直す)


def matome(p: Path, made: float) -> dict[str, Any] | None:
    """記録 1 本のまとめ。時刻 made までに読み切れなければ None (次に続きから読む)"""
    global _KAWATTA
    k0, m = str(p), _moto()
    try:
        st = p.stat()
    except OSError:
        return m.get(k0)
    x = m.get(k0)
    if x and x["sz"] == st.st_size and (AS.kiroku_ai(p) != AS.CC or x.get("cc") == 1 and x["mt"] == st.st_mtime):
        if time.time() - st.st_mtime > OWATTA:
            _K.pop(k0, None)
        return x
    if k0 not in _K and time.time() >= made:
        return None
    k = _K.get(k0) or Kiroku(p.stem, p)
    _K[k0] = k
    while time.time() < made:
        try:
            if not k.tsuzuki():
                break
        except OSError:
            return x
    else:
        return None
    q = next((g[2] for g in k.gyo if g[1] == "q"), "")
    k.gyo = [g for g in k.gyo if g[1] == "q"][:1]      # 一覧で使うのは、名前の代わりにする、はじめの頼みだけ
    r = HI.tadasu({"sz": st.st_size, "mt": st.st_mtime, "mo": k.model, "ef": k.effort, "ban": [[a, z, KO.himitsu(w)[:HI.NAGASA], tm] for a, z, w, tm in k.ban], "q": KO.himitsu(q)[:400]})
    if k.cc:
        r["cc"] = int(k.yonda == st.st_size)
        if k.jikan_machi and k.off == st.st_size:
            r["machi"] = 1
    m[k0] = r
    _KAWATTA = True
    if time.time() - st.st_mtime > OWATTA:
        _K.pop(k0, None)
    return r


# ---------- 子を集める ----------
Moto = tuple[str, Path | None, str, str]          # (会話の番号, 記録, AI, ターミナルの番号)


def kaiwa(s: str) -> Moto | None:
    """画面の 8 字の番号から、会話を探す"""
    for g in (GB, getattr(SOTO, "gb", None)):
        for x in list(getattr(g, "seki", {}).values()):
            if x.id == s:
                return x.sid, x.k.path if x.k else None, x.ai, x.g.get("session_id") or ""
    z = (GB.z if GB else {}).get(s) or getattr(getattr(SOTO, "gb", None), "z", {}).get(s)
    return (z["sid"], Path(z["p"]), z.get("ai") or "Claude", "") if z and z.get("p") else None


_FUDA: dict[str, tuple[int, list[str]]] = {}


def fuda(d: Path) -> list[str]:
    """サブエージェントの番号。フォルダに増減があったときだけ数え直す"""
    try:
        t = d.stat().st_mtime_ns
        if (x := _FUDA.get(str(d))) and x[0] == t:
            return x[1]
        l = [p.name[6:-10] for p in d.iterdir() if p.name.startswith("agent-") and p.name.endswith(".meta.json")]
    except OSError:
        return []
    _FUDA[str(d)] = (t, l)
    return l


def oufuku(i: str, b: list[Any], u: int, mt: float) -> list[Any]:
    """往復 1 つを、画面に渡す [始まり, 終わり, 1 行] にする。途中で止まった物だけ、うしろに 1 が付く"""
    a, z, w, tm = b
    if not z and u:
        return [round(a), 0, ""]
    z = z or mt
    if tm or not w and not b[1]:
        return [round(a), round(z), w or "途中で止まった", 1]
    return [round(a), round(z), HI.hitokoto(f"{i}:{round(z)}", w, z)]


def sabu(d: Path, i: str, made: float, ugo: set[str]) -> tuple[dict[str, Any], bool]:
    """サブエージェント 1 体。(画面に渡す形, 読み切れたか)"""
    p = d / f"agent-{i}.jsonl"
    me, x = AG.memo(p), matome(p, made)
    n = KO.fuseru(str(me.get("description") or ""))
    ai = AS.kiroku_ai(p)
    mo = (x or {}).get("mo") or str(me.get("pickedEffortModel") or "")
    r: dict[str, Any] = {"i": i, "kd": "s", "a": ai, "n": n or (AG.dai(KO.fuseru(x["q"])).rstrip("。") if x else "") or "エージェント", "mo": mo if ai == AS.CC else MO.na(mo), "ef": (x or {}).get("ef") or "", "rn": [], "u": 0}
    try:
        st = p.stat()
    except OSError:
        return r, True
    now = time.time()
    if not x:
        r.update(u=int(i in ugo), rn=[[round(AG.umare(p)), 0 if i in ugo else round(st.st_mtime), ""]])      # まだ読み切っていない間の、仮の 1 行
        return r, False
    b = x["ban"]
    r["u"] = int(bool(b) and not b[-1][1] and (i in ugo or now - st.st_mtime < AG.SHIZUKA))
    r["rn"] = [oufuku(i, y, r["u"], st.st_mtime) for y in b]
    return r, not x.get("machi")


def tabu(sid: str, tsu: Tsunagari) -> list[tuple[str, float]]:
    """別のタブに立てた作業者 (会話の番号, 立てた時刻)。閉じた物も入れる"""
    r = {k: t for k, (o, t) in tsu.oya.items() if o == sid}
    for k, x in list(tsu.d.items()):
        if x[1] == sid and k not in tsu.oya:
            r.setdefault(k, x[2])
    return sorted(r.items(), key=lambda x: x[1])


def hiraki_matome(i: str) -> dict[str, Any] | None:
    """会話 i のまとめ。GoalDesk が起動して開いている会話は、本体にも同じまとめが入るが、そちらの続きは 1 分ごとにしか読まない (ugoku_seki.hoka)"""
    so = getattr(SOTO, "gb", None)
    z = getattr(so, "z", {}).get(i)
    return z if z and any(s.id == i for s in list(so.seki.values())) else (GB.z if GB else {}).get(i) or z


def tabu_ko(k: str, t: float, ugo: set[str]) -> dict[str, Any] | None:
    """別のタブの作業者。返した文は、いちばん新しい報告だけを出す (知らせが届くたびに番が終わるので、全部出すと会話が埋まる)"""
    i = YH.mijika(k)
    z = hiraki_matome(i)
    if not z:
        return None
    rep = next((x for x in reversed(z.get("rep") or []) if len(x) < 3), None)
    a, u = round(t), int(i in ugo)
    e = round(rep[0] * 60 + KU.BASE) if rep else a
    return {"i": i, "se": i, "kd": "t", "a": z.get("ai") or "Claude", "n": z.get("t") or "別のタブの作業者", "mo": MO.na(z.get("model") or ""), "ef": z.get("effort") or "", "u": u,
            "rn": [[a, 0 if u else max(a, e), "" if u or not rep else HI.hitokoto(f"{i}:{e}", rep[1], e)]]}


# 別の CLI。プロセスが終わると消えるので、見えている間に控える。会話 → {番号: [AI, 記録, 始まり, 名前, 頼み, 最後に見た時刻]}
_CLI: dict[str, dict[str, list[Any]]] | None = None
_CLIT = 0.0


def cli_moto() -> dict[str, dict[str, list[Any]]]:
    global _CLI
    if _CLI is None:
        try:
            _CLI = json.loads((DATA / "ko_cli.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _CLI = {}
    return _CLI


def cli_oboe(s: str, pty: str, ag: list[dict[str, Any]], kara: float = 0.0) -> None:
    """kara = 会話の記録ができた時刻。それより前に動き始めた CLI は、同じタブの前の会話 (/clear の前) の物なので控えない"""
    global _CLIT
    ima = {x["i"]: x for x in ag}
    for x in AG.MW.r.get(pty, []):
        i = AG.cli_no(x)
        if i in ima and x["t"] >= kara:
            p, z = AG.kiroku(x), cli_moto().setdefault(s, {})
            z[i] = [x["ai"], str(p) if p else "", round(x["t"]), HI.tadasu(ima[i]["n"]), HI.tadasu(ima[i]["q"]), round(time.time())]
            if KAKU and time.time() - _CLIT > 20:
                _CLIT = time.time()
                for k in list(_CLI or {}):
                    _CLI[k] = {j: y for j, y in _CLI[k].items() if time.time() - y[5] < NOKOSU}      # type: ignore[index]
                KU.nokosu({k: y for k, y in (_CLI or {}).items() if y}, DATA / "ko_cli.json")


_H: OrderedDict[str, tuple[Y.Kaiwa, list[list[Any]]]] = OrderedDict()      # Claude でない記録の (読み手, 画面に渡した行)


def hoka_yomu(ai: str, p: Path, made: float) -> tuple[Y.Kaiwa | None, bool]:
    """Claude でない記録を、前に読んだ続きから読む。(読み手, 読み切れたか)"""
    if str(p) not in _H and time.time() >= made:
        return None, False
    x = _H.pop(str(p), None) or (YH.hiraku(ai, p.stem, p), [])
    _H[str(p)] = x
    while len(_H) > 6:
        _H.popitem(last=False)
    try:
        while time.time() < made:
            if not x[0].tsuzuki():
                return x[0], True
    except OSError:
        return None, True
    return x[0], False


def hoka_gyo(p: Path) -> list[list[Any]]:
    """Claude でない記録の、会話の行。一度渡した行の順は変えず、増えた分だけをうしろに足す (画面は、持っている行の数で続きを聞く)"""
    k, mae = _H[str(p)]
    ari = Counter(map(tuple, mae))
    for y in sorted([*([round(x["t"]), "q", x["w"]] for x in k.say), *([round(x.t), "iu" if x.k == "iu" else "te", x.w] for x in k.te if x.k != "kan" and x.w), *([round(x[0]), "re", x[1]] for x in k.rep)], key=lambda y: y[0]):
        if ari[tuple(y)] > 0:
            ari[tuple(y)] -= 1
        else:
            mae.append(y)
    return mae


def cli_ichiran(s: str, ugo: set[str]) -> Iterator[tuple[str, list[Any]]]:
    """終わって記録も頼みも残らなかった Claude・claude-codex・Codex は、控えにだけ残す"""
    for i, x in list(cli_moto().get(s, {}).items()):
        if i in ugo or x[0] not in ("Claude", AS.CC, "Codex") or x[1] or x[4]:
            yield i, x


def cli_ko(i: str, x: list[Any], ugo: set[str], made: float) -> tuple[dict[str, Any], bool]:
    ai, p, h, n, _, mita = x
    r, sunda = {"i": i, "kd": "c", "a": ai, "n": n, "mo": "", "ef": "", "u": int(i in ugo), "rn": [[h, 0 if i in ugo else mita, ""]]}, True
    if p and i not in ugo:
        kagi = f"{i}:{mita}"
        if not (w := HI.aru(kagi)):
            w, sunda = kaeshita(ai, Path(p), made)
        r["rn"][0][2] = HI.hitokoto(kagi, w, mita)      # type: ignore[index]
    return r, sunda


_KAESHITA: dict[str, tuple[int, str]] = {}         # 記録 → (読んだときの大きさ, 文)。続きを頼まれると増えるので、大きさが変わったら読み直す


def kaeshita(ai: str, p: Path, made: float) -> tuple[str, bool]:
    """終わった CLI と Codex の子が、最後に返した文。(文, 読み切れたか)"""
    try:
        n = p.stat().st_size
    except OSError:
        return "", True
    if (x := _KAESHITA.get(str(p))) and x[0] == n:
        return x[1], True
    if AS.claude_gata(ai):
        m = matome(p, made)
        if not m or m.get("cc") == 0:
            return "", False
        w = m["ban"][-1][2] if m["ban"] else ""
    else:
        k, sunda = hoka_yomu(ai, p, made)
        if not sunda:
            return "", False
        if not k:                                # いまだけ読めない。空の文は覚えない
            return "", True
        w = str(next((y[1] for y in reversed(k.rep) if len(y) < 3), ""))
    _KAESHITA[str(p)] = (n, w)
    return w, True


def codex_ko(sid: str, ugo: set[str], a: float, made: float) -> tuple[list[dict[str, Any]], int]:
    """Codex のサブエージェント。会話が始まった日 (3 日前まで) からの記録のうち、親がこの会話の物。(一覧, 読み切れなかった数)"""
    r, now, mada = [], time.time(), 0
    t = max(a, now - 3 * 86400)
    while t < now + 86400:
        for p in (YH.CODEX / time.strftime("%Y/%m/%d", time.localtime(t))).glob("rollout-*.jsonl"):
            AG.oya_codex(p)
        t += 86400
    for p, (o, n) in list(AG._OYA.items()):
        if o == sid and p.exists():
            i, st = p.stem[-8:], p.stat()
            u = int(i in ugo)
            w, sunda = ("", True) if u else kaeshita("Codex", p, made)
            mada += not sunda
            r.append({"i": i, "kd": "s", "a": "Codex", "n": KO.fuseru(n) or "エージェント", "mo": "", "ef": "", "u": u, "rn": [[round(AG.umare(p)), 0 if u else round(st.st_mtime), HI.hitokoto(f"{i}:{round(st.st_mtime)}", w, st.st_mtime) if w else ""]]})
    return r, mada


# ---------- 画面に渡す ----------
def _ugoki(s: str) -> tuple[Seki | None, set[str]]:
    """会話の席と、いま動いている子の番号"""
    seki = next((x for g in (GB, getattr(SOTO, "gb", None)) for x in list(getattr(g, "seki", {}).values()) if x.id == s), None)
    return seki, {x["i"] for x in (getattr(seki, "gata", None) or {}).get("ag") or []}


def ichiran(s: str) -> dict[str, Any]:
    m = kaiwa(s)
    if not m:
        return {"ko": [], "wf": [], "mada": 0}
    sid, p, ai, pty = m
    made, mada, ko, wf = time.time() + BYOU, 0, [], []
    seki, ugo = _ugoki(s)
    if AS.claude_gata(ai) and p:
        d = p.with_suffix("") / "subagents"
        ji: dict[str, float] = {}
        with contextlib.suppress(OSError), os.scandir(d) as it:      # 1 本ずつ聞くより速い。書いている途中の物は時刻が少し古いことがあるが、並べる順にだけ使う
            ji = {e.name: e.stat().st_mtime for e in it if e.name.endswith(".jsonl")}
        for _, i in sorted(((ji[n], i) for i in fuda(d) if (n := f"agent-{i}.jsonl") in ji), reverse=True):       # 新しい物から読む
            x, sunda = sabu(d, i, made, ugo)
            mada += not sunda
            ko.append(x)
        hai = {f for i, (t, f0, f) in list(seki.k.haik.items()) if t == "f" and i in seki.k.hai} if seki and seki.k else set()
        lw, nokori = NG.ichiran(p.with_suffix(""), made)
        wf = [NG.gamen(p.with_suffix(""), x, x["i"] in hai, made) for x in lw]
        mada += nokori + sum(x.pop("mada", 0) for x in wf)
    elif ai == "Codex" and p:
        ko, mada = codex_ko(sid, ugo, AG.umare(p) if p.exists() else 0, made)
    for k, t in tabu(sid, GB.tsu) if GB else []:
        if x := tabu_ko(k, t, ugo):
            ko.append(x)
    for i, x in cli_ichiran(s, ugo):
        y, sunda = cli_ko(i, x, ugo, made)
        ko.append(y)
        mada += not sunda
    nokosu()
    return {"ko": sorted((x for x in ko if x["rn"]), key=lambda x: x["rn"][0][0]), "wf": sorted(wf, key=lambda x: x["a"]), "mada": mada}


def kotaeru(s: str, v: str = "") -> dict[str, Any]:
    """中身が画面の持っている物と同じなら、版だけを返す"""
    if not re.fullmatch(r"[0-9a-f]{8}", s):
        return {"v": "", "ko": [], "wf": [], "mada": 0}
    with JOU:
        r = HI.tadasu(ichiran(s))
    h = hashlib.blake2b(json.dumps(r, ensure_ascii=False).encode(), digest_size=8).hexdigest()
    return {"v": h, "mada": r["mada"], **({} if h == v else r)}


_Z: OrderedDict[str, Zenbu] = OrderedDict()


def _gyo(g: list[Any]) -> list[Any]:
    t, k, w = g
    return [t, k, HI.tadasu(KO.henji(w)[:16000] if k == "re" else KO.henji(w)[:12000] if k == "q" else KO.fuseru(w)[:1500] if k == "iu" else KO.himitsu(w)[:200])]


def hitori(s: str, i: str, n: int = 0) -> dict[str, Any] | None:
    """子 1 つの会話の、n 行目から先。読み切っていなければ mada = 1"""
    m = kaiwa(s)
    if not m or not re.fullmatch(r"[0-9a-f-]{4,40}", i):
        return None
    sid, p, ai, _ = m
    q, wfi, kai = None, "", ai
    if AS.claude_gata(ai) and p:
        d = p.with_suffix("") / "subagents"
        if (d / f"agent-{i}.jsonl").is_file():
            q = d / f"agent-{i}.jsonl"
        else:
            q = next((d / "workflows").glob(f"wf_*/agent-{i}.jsonl"), None)
            wfi = q.parent.name if q else ""
    elif ai == "Codex":
        q, kai = next((x for x, (o, _) in list(AG._OYA.items()) if o == sid and x.stem.endswith(i)), None), "Codex"
    if not q and (x := cli_moto().get(s, {}).get(i)):
        if not x[1]:
            if not x[4]:                        # 空の頼みを渡すと、記録が見つかったときに 1 行目が抜ける
                return {"g": [], "mada": 0} if i in _ugoki(s)[1] else None
            return {"g": [[x[2], "q", KO.henji(x[4])]][n:], "mada": 0}
        q, kai = Path(x[1]), x[0]
    if not q:
        return None
    if not AS.claude_gata(kai):
        with JOU:
            k, sunda = hoka_yomu(kai, q, time.time() + BYOU)
            g = hoka_gyo(q)[n:] if k else []
        return {"g": [_gyo(y) for y in g], "mada": int(not sunda)}
    with JOU:
        z = _Z.pop(str(q), None) or Zenbu(q.stem, q)
        _Z[str(q)] = z
        while len(_Z) > 6:
            _Z.popitem(last=False)
        made, mada = time.time() + BYOU, 1
        while time.time() < made:
            if not z.tsuzuki():
                mada = int(z.jikan_machi)
                break
        g = z.gyo[n:]
    r: dict[str, Any] = {"g": [_gyo(y) for y in g], "mada": mada}
    if z.cc and z.cc.kari and z.gyo and z.gyo[-1][1] == "re":
        r["kari"] = len(z.gyo) - 1
    if wfi and not mada and (w := NG.kaeshita(p.with_suffix(""), wfi, i)) and not any(y[1] == "re" and y[2].strip() == w.strip() for y in z.gyo[-3:]):      # 文で返した子は、会話の行にもう出ている
        r["wre"] = _gyo([round(q.stat().st_mtime), "re", w])
    return r


def soeru(r: dict[str, Any], s: Seki, tsu: Tsunagari) -> None:
    """r["ow"] = 終わった子の数、r["wf"] = 動いている Workflow [{i, n, h, u 動いている数, o 終わった数}]"""
    try:
        _soeru(r, s, tsu)
    except Exception as e:                       # noqa: BLE001  子の記録が読めなくても、セッションの様子は出し続ける
        if GB:
            GB.sokoneta(f"動かした子の数 {s.id}", e)


def _soeru(r: dict[str, Any], s: Seki, tsu: Tsunagari) -> None:
    ag, ow = r.get("ag") or [], 0
    cli_oboe(s.id, s.g.get("session_id") or "", ag, AG.umare(s.k.path) if s.k and s.k.path.exists() else 0.0)
    if AS.claude_gata(s.ai) and s.k:
        d = s.k.path.with_suffix("")
        sumi = {(f, x["i"]) for f in {x["wf"] for x in ag if x.get("wf")} for x in (NG.yomu(d, f) or {"l": []})["l"] if x["k"]}
        if any((x.get("wf"), x["i"]) in sumi for x in ag):      # 失敗した子は、記録が途中で切れているので、動いているように見える
            r["ag"] = ag = [x for x in ag if (x.get("wf"), x["i"]) not in sumi]
        ima = {x["i"] for x in ag}
        ow += sum(i not in ima for i in fuda(d / "subagents"))
        ugo = {f: s.k.hai[i][0] for i, (t, _, f) in list(s.k.haik.items()) if t == "f" and i in s.k.hai and f}
        ow += sum(1 for f in NG.fuda(d) if f not in ugo and (NG.yomu(d, f) or {}).get("l"))
        wf = []
        for f, h in ugo.items():
            with contextlib.suppress(OSError):
                if w := NG.yomu(d, f):
                    wf.append({"i": f, "n": w["n"], "h": round(h), "u": sum(x.get("wf") == f for x in ag), "o": sum(1 for x in w["l"] if x["k"])})
        if wf:
            r["wf"] = wf
    ima = {x.get("se") for x in ag}
    ow += sum(YH.mijika(k) not in ima for k, _ in tabu(s.sid, tsu))
    ima = {x["i"] for x in ag}
    ow += sum(i not in ima for i, _ in cli_ichiran(s.id, ima))
    if ow:
        r["ow"] = ow
