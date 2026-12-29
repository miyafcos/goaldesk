"""Claude Code の質問。見えている問いとカーソルを、キーを押すたびに照合する。"""
from __future__ import annotations

import copy
import json
import re
import sys
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path
from typing import Any

import nyuuryoku as NY
from okuri_moto import KAKIKAKE, OSOI, Kotowari, Seki, hiraite, matsu, tsumeru

GYOU = re.compile(r"([❯↑↓]?)\s*(\d+)\.\s+(?:(\[[ ✔]\])\s*)?(.*)")
ANNAI = re.compile(r"(?:--INSERT--·)?(?:↑/↓tonavigate·)?(?:←/→toswitch·)?(?:enterto(?:select|confirm|submit)·|spacetotoggle·)?(?:ctrl\+gtoeditinNotepad(?:·esctocancel)?|esctocancel)$")
SHITA = re.compile(r"^(?:↑ \d+ more lines?|\+\d+ more options?|Option \d+ (?:un)?selected)")
YOMENAI = "質問の画面を確かめられなかった。「ターミナル」で答える"
TOCHUU = "途中の質問まで答えが入っている。残りは「ターミナル」で答える"


@dataclass(frozen=True)
class Men:
    toi: int
    ban: int
    shirushi: bool = False
    ji: str | None = None                        # 言葉の行が隠れていれば None
    insert: bool = False
    ichiran: str = ""
    checks: tuple[str, ...] = ()
    sumi: str | None = None


def narasu(w: str) -> str:
    return re.sub(r"[\ufffd│✔]", "", tsumeru(w))


def kotoba(w: str) -> str:
    # 絵文字だけの書きかけも空欄と区別する。
    return tsumeru(w) or "".join(w.split())


def yomu(g: list[str], q: list[dict[str, Any]], mae: int = -1, kaita: str = "") -> Men | None:
    """pane.read には古い行も混ざる。末尾の案内から上に向かって、いまの質問だけを見る。"""
    l = [x.strip() for x in g if x.strip()]
    # 短い画面に替わると、前の案内や行数だけが下に残ることがある。
    e, a, end, annai = len(l), 0, 0, ""
    while e:
        while e and re.fullmatch(r"[↑↓] \d+ more lines?", l[e - 1]):
            e -= 1
        j = next((i for i in range(max(0, e - 14), e) if ANNAI.fullmatch(tsumeru("".join(l[i:e])))), None)
        if j is None:
            break
        a, end, annai = j, j, tsumeru("".join(l[j:e]))
        while a and SHITA.match(l[a - 1]):
            a -= 1
        e = a
    if not annai:
        return None
    h = max((i + 1 for i, w in enumerate(l[:a]) if re.fullmatch("─{8,}", w)), default=0)
    checks = tuple(x for x in l[h:end] if "[✔]" in x or re.match(r"Option \d+ (?:un)?selected", x))
    l = l[h:a]
    if not l:
        return None
    if len(q) > 1 and re.fullmatch(r"❯?\s*2\. Cancel", l[-1]) and re.fullmatch(r"❯?\s*1\. Submit answers", l[-2] if len(l) > 1 else ""):
        if l[-1].startswith("❯") != l[-2].startswith("❯"):
            return Men(len(q), 2 if l[-1].startswith("❯") else 1, ichiran=narasu("".join(l[:-2])))
        return None
    insert = "--INSERT--" in annai
    if kaita and "ctrl+g" in annai and (insert or not NY.vim()) and 0 <= mae < len(q):
        # 長い文では番号まで隠れる。空欄から自分で打った直後だけ、末尾までの一致で追う。
        w = tsumeru("".join(l[:-1] if l[-1] in ("Next", "Submit") else l))
        if len(w) >= 12 and tsumeru(kaita).endswith(w):
            return Men(mae, len(q[mae]["options"]) + 1, True, tsumeru(kaita), insert)
    i = next((j for j in reversed(range(len(l))) if re.match(r"❯\s*(?:\d+\.|Submit$|Next$)", l[j])), -1)
    if i < 0:
        return None
    gyou = [(j, m) for j, w in enumerate(l) if (m := GYOU.fullmatch(w))]
    ue = l[:gyou[0][0] if gyou else i]
    bun = narasu("".join(w for w in ue if w.startswith("│")))
    # 短い問いでは縦線が付かず、見出しの次に 1 行で出る。
    if not bun and len(ue) >= 2 and ue[-2].startswith("Ask ") and not ue[-1].startswith("↑"):
        bun = narasu(ue[-1])
    kouho = []
    for t, x in enumerate(q):
        n = len(x["options"]) + 1
        fuku = bool(x.get("multiSelect"))
        if bun and not narasu(x["question"]).endswith(bun):
            continue
        ban, shirushi, ji, aeru = 0, False, None, False
        sumi = None
        for j, m in gyou:
            b = int(m[2])
            if not 1 <= b <= n or bool(m[3]) != fuku:
                continue
            if b < n:
                na = narasu(x["options"][b - 1]["label"])[:8]
                if not na or not narasu(m[4] + "".join(l[j + 1:j + 4])).startswith(na):
                    continue                      # 説明の途中にも「1. 」がある
                aeru = True
            else:
                ato = l[j + 1:]
                if fuku and ato and re.fullmatch(r"❯?\s*(Submit|Next)", ato[-1]):
                    ato = ato[:-1]
                tsuzuki = "".join(ato)
                w = kotoba(m[4] + tsuzuki)
                # 答え済みのチェックは、折り返すと 1 行目の終わりに付く。
                sumi = kotoba(m[4][:-1] + tsuzuki) if m[4].endswith(" ✔") else None
                ji = "" if w in ("Typesomethingelse", "Typesomething…") else w or "\0"
            if i == j:
                ban, shirushi = b, m[3] == "[✔]"
        if fuku and re.fullmatch(r"❯\s*(Submit|Next)", l[i]):
            ban = n + 1
        if ban and (aeru or bun or t == mae) and (ban == n) == ("ctrl+g" in annai):
            kouho.append(Men(t, ban, shirushi, ji, insert, checks=checks, sumi=sumi))
    return kouho[0] if len(kouho) == 1 else None


Hazu = dict[str, set[str]]
TOJITA = "答えずに質問が閉じられた"


def totonoeru(v: str) -> str:
    v = "".join(c for c in unicodedata.normalize("NFC", " ".join(v.split()))
                if unicodedata.category(c) not in ("Cc", "Cf") or c == "\u200d" or "\U000e0020" <= c <= "\U000e007f")
    if not v.strip("\u200d\ufe0f ") or all("\U000e0020" <= c <= "\U000e007f" for c in v):
        return ""
    return v


def kotae_kouho(q: list[dict[str, Any]], k: dict[str, Any]) -> Hazu:
    hazu: Hazu = {}
    for x in q:
        bun = x["question"]
        v = k[bun]
        if isinstance(v, dict):
            hazu[bun] = {v["text"]}
        else:
            # 名前自体にも「, 」が入る。チェックを付けた順だけが違う答えをすべて作る。
            na = [x["options"][y - 1]["label"] for y in (set(v) if isinstance(v, list) else [v])]
            hazu[bun] = {", ".join(p) for p in permutations(na)}
    return hazu


def nerai(p: str, path: str, toi: str, b: Any, kawaru_mae: Callable[[], None] | None) -> dict[str, Any] | str:
    """記録に質問が出ても、席が入力待ちになるまでに時間がかかる。押す前だけ待つ。"""
    from mycmux_yomu import TOMARI, tokei
    made = tokei() + 20
    epoch, q = None, None
    while not (TOMARI.yame and TOMARI.yame.is_set()):
        r = kiroku_yomu(path)
        if r.get("state") != "pending" or r.get("id") != toi or q is not None and r["questions"] != q:
            return "質問が閉じたか、別の質問に替わった。最新の質問を確認する"
        st = b._status_entry(p)
        if TOMARI.yame and TOMARI.yame.is_set():
            break
        v, a = st["view"], st["view"]["attention"]
        if epoch is not None and v["session_epoch"] != epoch:
            return "セッションが替わった。最新の質問を確認する"
        epoch, q = v["session_epoch"], r["questions"]
        if a.get("kind") == "input" and a.get("attention_id"):
            if kawaru_mae:
                kawaru_mae()
                kawaru_mae = None
                continue                         # 番号の付け替え後の入力の版を使う
            tab = b._exact_registry_entry(p)["tab_id"]
            if TOMARI.yame and TOMARI.yame.is_set():
                break
            return {"tab_id": tab, "epoch": epoch, "attention_id": a["attention_id"],
                    "input_revision": st["input_revision"], "sources": a.get("sources"), "questions": q, "transcript": path, "tool_id": toi}
        nokori = made - tokei()
        if nokori <= 0:
            return "ターミナルの準備がまだできていない。少し待って押し直すか、「ターミナル」で答える"
        time.sleep(min(.2, nokori))
    return "止めた"


def kiroku_yomu(path: str) -> dict[str, Any]:
    def yomu_ima() -> dict[str, Any] | None:
        r = sys.modules["mycmux_bridge"]._support.read_ask_transcript(path)
        return None if r.get("state") == "unstable" else r
    return matsu(yomu_ima, 2) or {"state": "unstable"}


def haitta(ln: bytes, toi: str, hazu: Hazu) -> bool | str | None:
    """別の質問や書きかけの行は None。質問一覧には選ばなかった名前も入るので、答えだけを比べる。"""
    try:
        r = json.loads(ln)
        if r.get("type") != "user":              # api-request-blob にも同じ質問の tool_result が入る
            return None
        for a in r["message"]["content"]:
            if a.get("type") == "tool_result" and a.get("tool_use_id") == toi:
                y = r.get("toolUseResult")
                if a.get("is_error"):
                    return TOJITA
                kotae = y.get("answers") if isinstance(y, dict) else None
                return isinstance(kotae, dict) and kotae.keys() == hazu.keys() and all(kotae[x] in v for x, v in hazu.items())
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return None


def kiroku(p: Path, off: int, toi: str, hazu: Hazu, byou: float) -> bool | str | None:
    """答えが長いと 1 行の途中までしか書かれていないことがある。書き終わるまで同じ位置から読み直す。"""
    def yomu_ato() -> tuple[bool | str] | None:
        with p.open("rb") as f:
            f.seek(off)
            for ln in f:
                if b'"tool_result"' in ln and (r := haitta(ln, toi, hazu)) is not None:
                    return (r,)                  # 答えが違う場合も、待つのはここまで
        return None

    kekka = matsu(yomu_ato, byou, .4)
    return kekka[0] if kekka else None


def mazu(b: Any, p: str, nerai: dict[str, Any], k: dict[str, Any], t: Seki, q: list[dict[str, Any]],
         hazu: Hazu, kaki: dict[str, str]) -> None:
    # ブリッジは失敗時にも入力の版を片付ける。この呼び出し専用の写しで、通った手だけを引き継ぐ。
    bridge = copy.copy(b)
    mae: Men | None = None
    l: list[str] = []
    kakikomi = False

    def tanomu(na: str, a: dict[str, Any]) -> Any:
        nonlocal l, mae, kakikomi
        if na == "pane.send_text":
            m = yomu(l, q)
            kakikomi = True
            if m and m.toi < len(q) and m.ban == len(q[m.toi]["options"]) + 1 and a.get("text"):
                kaki[q[m.toi]["question"]] = a["text"]
            r = b.request(na, a)
            if isinstance(r, dict) and r.get("sent") is not False and r.get("ok") is not False:
                mae, t.han = m, {a["expectedInputRevision"] + 1}
            return r
        r = b.request(na, a)
        if na == "pane.read":
            l = r["lines"]
        return r

    bridge.request = bridge.send_request = tanomu
    try:
        bridge.answer_ask(p, k, expected_target=nerai)
        return
    except Exception as e:
        dan = getattr(e, "ask_stage", "unknown" if kakikomi else "none")
        if dan not in ("none", "editing", "next"):
            raise Kotowari(YOMENAI, str(e), True) from e
    kotaeru(t, q, k, hazu, kaki, nerai["epoch"], mae, dan)


def kotaeru(t: Seki, q: list[dict[str, Any]], k: dict[str, Any], hazu: Hazu,
            kaki: dict[str, str], epoch: int, mae: Men | None, dan: str) -> None:
    """途中のタブからなら先頭に戻る。1 手の結果を見届けるまで、次のキーは押さない。"""
    t.att, t.matte, t.toi = None, False, lambda: False
    utta, tochuu = dan != "none", dan == "next"
    kaita = ""
    ima = -1

    def miru() -> Men | None:
        return yomu([x.w for x in t.gamen()], q, ima, kaita)

    def matsu_men(yoi: Callable[[Men], bool]) -> Men:
        def mieta() -> Men | None:
            st = t.yousu()
            if not hiraite(st) or st["view"]["attention"]["kind"] != "input" or st["view"]["session_epoch"] != epoch or not t.mada():
                raise Kotowari("質問が閉じたか、別の質問に替わった。最新の質問を確認する")
            if t.han is None or st["input_revision"] not in t.han:
                raise Kotowari("ターミナルでキーが押されたので止めた。「ターミナル」で答える")
            m = miru()
            return m if m and yoi(m) else None
        if not (m := matsu(mieta, OSOI if utta else 10)):
            raise Kotowari(YOMENAI)
        return m

    def osu(key: str, w: str = "") -> None:
        nonlocal utta
        def onaji() -> bool:
            st = t.yousu()
            return bool(hiraite(st)) and st["view"]["attention"]["kind"] == "input" and st["view"]["session_epoch"] == epoch and miru() == m and t.mada()
        t.uchi(w, key, onaji)
        utta = True

    def jibun(a: Men) -> bool:
        w = kotoba(kaki.get(bun, ""))
        return bool(w) and w in (a.ji, a.sumi)

    def idou(saki: int) -> None:
        nonlocal m
        while m.ban != saki:
            ue = m.ban > saki or m.ban == 1 and saki == n
            ato = n if m.ban == 1 and ue else m.ban + (-1 if ue else 1)
            osu("up" if ue else "down")
            m = matsu_men(lambda a: a.toi == ima and a.ban == ato)

    try:
        m = matsu_men(lambda a: a != mae)
        while m.toi > 0:
            tochuu = True
            ima = m.toi
            if ima < len(q) and m.ban == (n := len(q[ima]["options"]) + 1):
                idou(n - 1)                      # 言葉の欄で ← は、タブでなく字の中を動く
            osu("left")
            m = matsu_men(lambda a: a.toi == ima - 1)
        for ima in range(m.toi, len(q)):
            x = q[ima]
            bun = x["question"]
            v, n = k[bun], len(x["options"]) + 1
            fuku = bool(x.get("multiSelect"))
            if m.ji and not jibun(m):
                raise Kotowari(KAKIKAKE)
            if m.ji != "" or isinstance(v, dict):
                idou(n)
                if m.ji and not jibun(m):
                    raise Kotowari(KAKIKAKE)
                if NY.vim() and not m.insert:
                    idou(n - 1)
                    idou(n)
                    if not m.insert:
                        raise Kotowari(YOMENAI)
                if m.ji and (not isinstance(v, dict) or kaki.get(bun) != v["text"]):
                    if not jibun(m):
                        raise Kotowari(KAKIKAKE)
                    osu("", "\x7f" * len(kaki[bun]))
                    m = matsu_men(lambda a: a.toi == ima and a.ban == n and a.ji == "")
                    kaki.pop(bun, None)
            if fuku:
                # 畳まれた行にも前のチェックが残る。全部の行で、付けたいチェックと比べる。
                for b in range(1, n):
                    idou(b)
                    iru = isinstance(v, list) and b in v
                    if m.shirushi != iru:
                        osu("enter")
                        m = matsu_men(lambda a: a.toi == ima and a.ban == b and a.shirushi == iru)
            if isinstance(v, dict):
                idou(n)
                if m.ji is None or NY.vim() and not m.insert:
                    raise Kotowari(KAKIKAKE)
                kaita = v["text"]
                if kotoba(kaita) in ("Typesomethingelse", "Typesomething…"):
                    raise Kotowari("入力欄の案内と見分けられない。「ターミナル」で答える")
                if m.ji == "":
                    kaki[bun] = kaita
                    osu("", kaita)
                elif kaki.get(bun) != kaita or not jibun(m):
                    raise Kotowari(KAKIKAKE)
                m = matsu_men(lambda a: a.toi == ima and a.ban == n and bool(a.ji)
                              and jibun(a) and (not fuku or a.shirushi))
                if fuku:
                    idou(n + 1)
            else:
                idou(n + 1 if fuku else v)
                if m.ji:
                    raise Kotowari(KAKIKAKE)
            osu("enter")
            if len(q) == 1:
                return
            tochuu, kaita = True, ""
            m = matsu_men(lambda a: a.toi == ima + 1)
        ima = len(q)
        if m.ban == 2:
            osu("up")
            m = matsu_men(lambda a: a.toi == ima and a.ban == 1)
        # 高さが足りないときも、一覧の見えている末尾は全部一致すること。
        kouho = [{narasu(x["header"] + ":" + v) for v in hazu[x["question"]]} for x in q]
        def au(zenbu: str) -> bool:
            return m.ichiran.endswith(zenbu) or zenbu.endswith(m.ichiran)
        if not m.ichiran or not any(au("".join(p)) for p in product(*kouho)):
            raise Kotowari(TOCHUU)
        osu("enter")
    except Kotowari as e:
        # 本人が Enter を押した直後は、入力の版が先に進み、記録は少し遅れて閉じる。
        if e.wakaranai or utta and matsu(lambda: not t.mada(), 1):
            raise Kotowari(e.w, e.aya, True) from e
        w = TOCHUU if tochuu and e.w != KAKIKAKE else e.w
        raise Kotowari(w if utta else "何も押していない。" + w, e.aya) from e
