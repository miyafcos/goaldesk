"""エージェントの編成。どの工程を、どの AI のどのモデルが、何体で、どの視点で受け持つか。

ichiran()        → 画面に出す編成の一覧。モデルは、いま選べる物に合わせる
tadasu(編成)     → 画面から来た編成を確かめて、そろえる。使えなければ ValueError (そのまま画面に出す文)
nokosu(番号, 編成) → 画面で変えた編成を覚える。None なら初めの編成に戻す。番号が j で始まる物は、名前を付けて残した「自分の編成」で、None なら消す
kaku(編成)       → (担当と進め方のファイル, セッションに渡す 1 行)
hiku(編成)       → 新しいセッションを開くときの、mycmux の引数

進行役は、頼みを受けた Claude のセッション。ほかの担当は、進行役がサブエージェントかコマンドで呼ぶ。
"""
from __future__ import annotations

import json
import re
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any

import moderu as MO
from kinou import ai_shurui as AS

DATA = Path(__file__).resolve().parent / "data"
OBOE_P, KAKU_D = DATA / "hensei.json", DATA / "hensei"      # 検査用のサーバーは、haishin.py が別の場所に替える
YAKU = [["shirabe", "調査"], ["youken", "要件定義"], ["sekkei", "設計"], ["kaihatsu", "開発・制作"], ["erabu", "選ぶ"], ["check", "チェック"]]      # この順に進む
YNA = dict(YAKU)
WAKE = {"shirabe": [["kiri", "切り口を分ける"], ["setsu", "原因の説を分ける"]], "kaihatsu": [["bun", "分担する"], ["kura", "作り比べる"]]}      # 2 体以上のときの分け方。初めの物が既定
SHITEN = ["仕様", "不具合", "使いやすさ", "見た目", "安全", "速さ", "前との差", "文章", "正答", "根拠", "数字", "宛先と添付"]
TAI, NIN, NAO = 5, 4, 3                          # 1 行の体数・1 工程の行数・直す回数の上限
JIBUN = re.compile(r"j[0-9a-f]{6}")              # 自分の編成の番号
NA_MAX, JIBUN_MAX = 20, 30                       # 自分の編成の、名前の字数と数の上限
SHIN = ["", "", "", 1]                           # 進行役がする

# 直近 14 日の頼み 300 件を仕事の種類で数えて、9 つから 7 つに組み替えた (2026-12-28)。数えた結果と、外した 3 つの代わりの作り方は、作業フォルダの _README.md
# [番号, 名前, 使う場面, 工程, チェックで落ちたら直す回数]。工程 = [役, [[AI, モデルの目印, effort, 体数] …], 視点か分け方]。AI が空なら進行役
MOTO: list[list[Any]] = [
    ["sugu", "すぐ作る", "小さい直しや試作を、早く見たいとき", [["kaihatsu", [["Codex", "astra", "medium", 1]]], ["check", [SHIN], ["不具合"]]], 1],
    ["kihon", "要件定義から通す", "新しい機能や資料を、抜けなく仕上げたいとき", [["youken", [SHIN]], ["kaihatsu", [["Codex", "astra", "max", 1]]], ["check", [["agy", "neon", "high", 1]], ["仕様", "不具合"]]], 2],
    ["nen", "念入りに作る", "納品物など、あとから直しにくい物を作るとき", [["shirabe", [["Claude", "sonnet", "high", 2]]], ["youken", [SHIN]], ["sekkei", [["Claude", "opus", "xhigh", 1]]], ["kaihatsu", [["Codex", "astra", "max", 1]]],
                                                                ["check", [["Claude", "opus", "xhigh", 1], ["agy", "neon", "high", 1], ["Grok", "grok", "high", 1]], ["仕様", "不具合", "使いやすさ"]]], 3],
    ["kura", "作り比べて選ぶ", "画面や文章など、正解が 1 つでない物を作るとき", [["youken", [SHIN]], ["kaihatsu", [["Claude", "opus", "high", 1], ["Codex", "astra", "high", 1], ["agy", "neon", "high", 1]], "kura"], ["erabu", [["Claude", "opus", "high", 1]]]], 0],
    ["shiraberu", "手分けして調べる", "広く調べて、出典つきでまとめたいとき", [["shirabe", [["Claude", "sonnet", "high", 3], ["Grok", "grok", "high", 1]], "kiri"], ["check", [["Claude", "opus", "high", 1]], ["根拠"]]], 1],
    ["shiten", "視点を分けてチェック", "もう出来ている物を見直すとき", [["check", [["Claude", "opus", "high", 2], ["Codex", "astra", "high", 1], ["agy", "neon", "high", 1]], ["仕様", "不具合", "使いやすさ", "安全"]]], 0],
    ["shougou", "1 体で進めて照合", "返信の下書き・格納・資料など、宛先や数字を間違えたくないとき", [["kaihatsu", [SHIN]], ["check", [["Claude", "opus", "high", 1]], ["前との差", "数字", "宛先と添付"]]], 1],
]
# 画面で工程を足したときの、初めの担当。担当を足したときは TASU の、その工程にまだいない物
HAJIME: list[list[Any]] = [["shirabe", [["Claude", "sonnet", "high", 2]]], ["youken", [SHIN]], ["sekkei", [["Claude", "opus", "high", 1]]], ["kaihatsu", [["Codex", "astra", "max", 1]]], ["erabu", [["Claude", "opus", "high", 1]]], ["check", [["Claude", "opus", "high", 1]], ["仕様", "不具合"]]]
TASU: list[list[Any]] = [["Claude", "opus", "high", 1], ["agy", "neon", "high", 1], ["Codex", "astra", "high", 1], ["Grok", "grok", "high", 1]]
_JOU = threading.Lock()


def zoku(mo: str) -> str:
    """Claude のモデルの、opus・sonnet などの名前。サブエージェントには、この名前でしか頼めない"""
    return m[1] if (m := re.match(r"claude-([a-z]+)", mo)) else mo


def erameru() -> dict[str, list[list[Any]]]:
    """担当に選べるモデル。Claude は、サブエージェントに頼める、それぞれのいちばん新しい物だけ"""
    r = {a: x["mo"] for a, x in MO.ichiran().items()}
    c: dict[str, list[Any]] = {}
    for m in r["Claude"]:
        c.setdefault(zoku(m[0]), m)
    return {**r, "Claude": list(c.values())}


def _tou(x: list[Any], e: dict[str, list[list[Any]]]) -> list[Any]:
    """モデルの目印を、いま選べる物に替える。無くなっていれば、その AI の先頭の物にする"""
    ai, me, ef, n = x
    if not ai:
        return list(SHIN)
    m = next((m for m in e[ai] if me in m[0]), e[ai][0])
    return [ai, m[0], ef if ef in m[3] else m[2], n]


def _kumu(x: list[Any], e: dict[str, list[list[Any]]]) -> dict[str, Any]:
    i, n, s, dan, nao = x
    r = []
    for y, t, *k in dan:
        d: dict[str, Any] = {"y": y, "t": [_tou(z, e) for z in t]}
        if y in WAKE:
            d["wa"] = k[0] if k else WAKE[y][0][0]
        if y == "check":
            d["shi"] = list(k[0])
        r.append(d)
    return {"i": i, "n": n, "s": s, "dan": r, "nao": nao}


def _oboe() -> dict[str, Any]:
    try:
        r = json.loads(OBOE_P.read_text(encoding="utf-8"))
        return {k: v for k, v in r.items() if isinstance(v, dict)} if isinstance(r, dict) else {}
    except (OSError, ValueError):
        return {}


def _imano(ai: Any, mo: Any, e: dict[str, list[list[Any]]]) -> Any:
    """覚えているモデルが一覧から消えていれば (新しい版が出た)、同じ系統の、いまのモデルの元の名前"""
    if ai not in e or not isinstance(mo, str) or any(k[0] == mo for k in e[ai]):
        return mo
    zo = zoku if ai == "Claude" else lambda s: (re.findall(r"[a-z]+", s) or [""])[-1]
    return next((k[0] for k in e[ai] if zo(k[0]) == zo(mo)), mo)


def _oboeta(o: dict[str, Any], e: dict[str, list[list[Any]]]) -> dict[str, Any]:
    """覚えている編成の、消えたモデルと effort を、いまの物に替える。中身が壊れていれば、そのまま返す (tadasu が断る)"""
    try:
        dan = [{**d, "t": [list(x) for x in d["t"]]} for d in o["dan"]]
        for x in (x for d in dan for x in d["t"] if x[0]):
            x[1] = _imano(x[0], x[1], e)
            k = next((k for k in e[x[0]] if k[0] == x[1]), None)
            if k and k[3] and x[2] not in k[3]:
                x[2] = k[2]
        return {**o, "dan": dan}
    except (KeyError, TypeError, ValueError, IndexError):
        return o


def _namae(n: Any) -> str:
    n = re.sub(r"\s+", " ", n).strip() if isinstance(n, str) else ""
    if not n or len(n) > NA_MAX or not n.isprintable():
        raise ValueError(f"編成の名前は、1 字から {NA_MAX} 字にする")
    return n


def tadasu(h: Any, e: dict[str, list[list[Any]]] | None = None) -> dict[str, Any]:
    """画面から来た編成を確かめて、そろえる。使えなければ ValueError (そのまま画面に出す文)。
    一覧に無い番号 (自分の編成と、前の版で書く欄に付けてあった編成) は、画面から来た名前を使う"""
    e = e or erameru()
    if not isinstance(h, dict) or not re.fullmatch(r"[a-z][a-z0-9]{0,11}", str(h.get("i"))) or not isinstance(h.get("dan"), list):
        raise ValueError("この編成は無い")
    m = next((x for x in MOTO if x[0] == h["i"]), None) or [h["i"], _namae(h.get("n")), ""]
    r: dict[str, dict[str, Any]] = {}
    for d in h["dan"]:
        y = d.get("y") if isinstance(d, dict) else None
        t = d.get("t") if isinstance(y, str) and y in YNA and y not in r else None
        if not isinstance(t, list) or not 1 <= len(t) <= NIN:
            raise ValueError("編成の工程の中身が違う")
        l = []
        for x in t:
            if not isinstance(x, list) or len(x) != 4 or type(x[3]) is not int or not 1 <= x[3] <= TAI:
                raise ValueError(f"「{YNA[y]}」の担当の体数が違う")
            ai, mo, ef, n = x
            if ai == "":
                l.append(list(SHIN))
                continue
            k = next((k for k in e.get(ai) or [] if k[0] == mo), None) if isinstance(ai, str) else None
            if not k or (ef not in k[3] if k[3] else ef):
                raise ValueError(f"「{YNA[y]}」のモデルか effort が一覧に無い")
            l.append([ai, mo, ef, n])
        o: dict[str, Any] = {"y": y, "t": l}
        if y in WAKE:
            o["wa"] = d["wa"] if d.get("wa") in [w[0] for w in WAKE[y]] else WAKE[y][0][0]
        if y == "check":
            s = d.get("shi")
            o["shi"] = [w for w in SHITEN if w in s] if isinstance(s, list) else []
            if not o["shi"]:
                raise ValueError("チェックの視点が 1 つも選ばれていない")
        r[y] = o
    if not r:
        raise ValueError("編成に工程が 1 つも無い")
    nao = h.get("nao")
    if type(nao) is not int or not 0 <= nao <= NAO:
        raise ValueError("直す回数が違う")
    return {"i": m[0], "n": m[1], "s": m[2], "dan": [r[y] for y, _ in YAKU if y in r], "nao": nao}


def ichiran() -> dict[str, Any]:
    """画面に出す編成の一覧。覚えている編成が使えなくなっていれば (モデルが無くなった) 、初めの編成を出す"""
    e, o, l = erameru(), _oboe(), []
    for x in MOTO:
        h = _kumu(x, e)
        try:
            k = tadasu({**_oboeta(o.get(x[0]) or {}, e), "i": x[0]}, e)
            l.append({**k, "k": 1} if k != h else h)      # k = 初めの編成から変えてある
        except ValueError:
            l.append(h)
    for i, x in o.items():
        if JIBUN.fullmatch(i):
            try:
                l.append({**tadasu({**_oboeta(x, e), "i": i}, e), "j": 1})      # j = 自分の編成
            except ValueError:
                continue
    return {"l": l, "y": YAKU, "wa": WAKE, "shi": SHITEN, "e": e, "h": _kumu(["", "", "", HAJIME, 0], e)["dan"], "ta": [_tou(x, e) for x in TASU]}


def nokosu(i: str, h: Any) -> dict[str, Any]:
    x, j = next((x for x in MOTO if x[0] == i), None), bool(JIBUN.fullmatch(i))
    if not x and not j:
        return {"ok": False, "w": "この編成は無い"}
    try:
        k = tadasu({**h, "i": i}) if h else None
    except (TypeError, ValueError) as er:
        return {"ok": False, "w": str(er)}
    with _JOU:
        o = _oboe()
        if j and k and i not in o and sum(1 for z in o if JIBUN.fullmatch(z)) >= JIBUN_MAX:
            return {"ok": False, "w": f"自分の編成は {JIBUN_MAX} 個まで。使わない物を消すと残せる"}
        if k:
            o[i] = {**({"n": k["n"]} if j else {}), "dan": k["dan"], "nao": k["nao"]}      # 今ある物は、並びを変えずに置き換える
        else:
            o.pop(i, None)
        t = OBOE_P.with_name(OBOE_P.name + ".tmp")
        t.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
        t.replace(OBOE_P)
    if not x:
        return {"ok": True, "h": {**k, "j": 1} if k else None}
    m = _kumu(x, erameru())
    return {"ok": True, "h": {**k, "k": 1} if k and k != m else m}


# ---------- 起動 ----------
def tsukau(h: dict[str, Any], ai: str) -> list[list[Any]]:
    """編成の中で、この AI を使う担当"""
    return [x for d in h["dan"] for x in d["t"] if x[0] == ai]


def hiku(h: dict[str, Any]) -> dict[str, str]:
    """mycmux の、一緒に使う AI の指定。Claude の新しいセッションを開くときにだけ付けられる"""
    r, l = {}, [a for a in ("Codex", "agy", "Grok") if tsukau(h, a)]
    if l:
        r["collab"] = ",".join(a.lower() for a in l)
    for a in l:
        t, k = tsukau(h, a), "collab" + a.capitalize()
        r[k + "Model"] = ",".join(dict.fromkeys(MO.kidou(a, x[1], x[2])["model"] for x in t))
        if a != "agy" and len(e := {x[2] for x in t}) == 1:      # agy の effort は、モデルの名前に入っている
            r[k + "Effort"] = e.pop()
    if c := dict.fromkeys(zoku(x[1]) for x in tsukau(h, "Claude")):
        r["subagentModel"] = ",".join(c)
    return r


# ---------- 担当と進め方のファイル ----------
def wari(shi: list[str], n: int) -> list[list[str]]:
    """視点を n 体に分ける。体数の方が多ければ、同じ視点を 2 体以上で見る"""
    return [shi[i::n] or [shi[i % len(shi)]] for i in range(n)]


def na(x: list[Any]) -> str:
    ai, mo, ef, _ = x
    return f"{ai} の {MO.na(mo, ai)}" + (f" (effort {ef})" if ef else "") if ai else "進行役 (このセッション)"


def _dan(d: dict[str, Any], h: dict[str, Any]) -> str:
    """工程ごとの進め方"""
    k, saki = sum(x[3] for x in d["t"]), [x["y"] for x in h["dan"]]
    if d["y"] == "shirabe":
        return ("先に、原因の説を担当の数だけ立てる。1 体が 1 つの説を受け持ち、裏付けになる事実と、打ち消す事実の両方を探す。すべての結果を比べてから、進行役が原因を決める。" if d["wa"] == "setsu" else
                ("担当ごとに調べる範囲を分け、重ならないようにする。" if k > 1 else "") + "結果には、出典 (URL かファイルのフルパス) を必ず付けさせる。進行役が、食い違いを確かめて 1 つにまとめる。")
    if d["y"] == "youken":
        return "作る物、使う人、入れる物と入れない物、合格の条件を決めて、ファイルに書く。合格の条件は、あとの担当がそのまま照らし合わせられる文にする。本人にしか決められないことだけを聞き、ほかは自分で決める。"
    if d["y"] == "sekkei":
        return "ファイルの分け方、作る順番、壊れやすい所と確かめ方を決めて、ファイルに書く。"
    if d["y"] == "kaihatsu":
        if not any(x[0] for x in d["t"]):
            return "進行役が自分で進め、動かすか開いて確かめてから、次の工程に渡す。"
        if k > 1 and d["wa"] == "kura":
            return "全員に同じ依頼文を渡し、別々のフォルダに 1 つずつ作らせる。ほかの担当の物は見せない。" + ("" if "erabu" in saki else "出来た物を合格の条件で比べて、進行役が 1 つを選ぶ。")
        return ("ファイル単位で仕事を分ける。同じファイルを 2 体に同時に書かせない。つなぎ合わせるのは進行役。" if k > 1 else "") + "作った担当に、動かして確かめるところまでさせる。"
    if d["y"] == "erabu":
        return "作った AI の名前を伏せ、A・B・C のように呼んで、合格の条件で比べさせる。1 つを選び、ほかの案の良い所があれば取り込む。"
    w = wari(d["shi"], k)
    t = [x for x in d["t"] for _ in range(x[3])]
    m = "視点は次のとおり分ける。\n" + "\n".join(f"   - {na(x)}: {'・'.join(s)}" for x, s in zip(t, w, strict=True))
    if not any(x[0] for x in t):
        return "進行役が、出来た物を自分で動かすか開いて確かめる。作った担当の報告だけで合格にしない。" + m
    return "作った担当とは別の担当に、成果物と合格の条件だけを渡す。作った担当の説明や、進行役の見立ては渡さない。ファイルは直させず、「どこで・何が起きるか・重さ」で返させる。" + m


def _yobu(h: dict[str, Any]) -> list[str]:
    r = []
    if c := tsukau(h, "Claude"):
        r.append("- **Claude**: Agent ツールで呼ぶ。`subagent_type` は `general-purpose`。" + "、".join(dict.fromkeys(f"{MO.na(x[1])} は `model: \"{zoku(x[1])}\"`" + (f"・`effort: \"{x[2]}\"`" if x[2] else "") for x in c)) + "。" + ("Fable の prompt は `[FABLE-OK]` で始める。" if any(zoku(x[1]) == "fable" for x in c) else ""))
    for x in {(x[1], x[2]): x for x in tsukau(h, "Codex")}.values():
        r.append(f"- **{na(x)}**: 依頼文をファイルに書き、Bash で次を流す。有料クレジット・fast モード・`service_tier=\"priority\"` は使わない。\n\n  ```bash\n  codex exec --model {x[1]} -c model_reasoning_effort={x[2]} -c features.fast_mode=false -c 'notify=[]' --skip-git-repo-check -C \"<作業フォルダ>\" -o \"<答えのファイル>\" - < \"<依頼文のファイル>\"\n  ```\n")
    for x in {(x[1], x[2]): x for x in tsukau(h, AS.CC)}.values():
        r.append(f'- **{na(x)}** は、依頼文をファイルに書き、次のコマンドで呼ぶ。標準入力は使わない。\n\n  ```bash\n  claude-codex.cmd --backend gpt --model {x[1]} --effort {x[2]} -p "<依頼文のフルパス> を読んで、そのとおりにする"\n  ```')
    for x in {(x[1], x[2]): x for x in tsukau(h, "agy")}.values():
        r.append(f"- **{na(x)}**: 依頼文をファイルに書き、作業フォルダで次を流す。`-p` は最後に置く。\n\n  ```bash\n  agy --model {MO.kidou('agy', x[1], x[2])['model']} -p \"<依頼文のファイルのフルパス> を読んで、そのとおりにする\" > \"<答えのファイル>\"\n  ```\n")
    for x in {(x[1], x[2]): x for x in tsukau(h, "Grok")}.values():
        r.append(f"- **{na(x)}**: 依頼文をファイルに書き、次を流す。\n\n  ```bash\n  grok -m {x[1]}{f' --effort {x[2]}' if x[2] else ''} --cwd \"<作業フォルダ>\" --output-format plain --prompt-file \"<依頼文のファイル>\" > \"<答えのファイル>\"\n  ```\n")
    if any(tsukau(h, a) for a in ("Codex", AS.CC, "agy", "Grok")):
        r.append("- コマンドは 10 分を超えることがあるので、`run_in_background` で流し、終わりの通知を待つ。")
        r.append(f'- 流す前に、使った枠を `"{Path(sys.executable).as_posix()}" -X utf8 "{Path(__file__).resolve().as_posix()}" waku` で見る。' + ("Codex は、90% 以上使っていたら流さずに知らせる (有料クレジットで動き始めるアカウントがあるため)。" if tsukau(h, "Codex") else ""))
    if tsukau(h, AS.CC):
        r.append("- claude-codex は、呼ぶたびに先に Codex の使用中の枠を見る。5 時間か週のどちらかが 90% 以上か、残りが分からない場合は呼ばずに知らせる。有料クレジットと fast モードは使わない。")
    return r


def bun(h: dict[str, Any]) -> str:
    """担当と進め方。進行役のセッションが読む"""
    hoka = [a for a in AS.AI5 if tsukau(h, a)]
    hyo = [f"| {i} | {YNA[d['y']]} | {na(x)} | {x[3]} 体 |" for i, d in enumerate(h["dan"], 1) for x in d["t"]]
    check = any(d["y"] == "check" for d in h["dan"])
    nao = [] if not check else [f"- チェックで直す所が出たら、{'作った担当' if any(d['y'] == 'kaihatsu' for d in h['dan']) else '進行役'}が直し、同じ視点でもう一度チェックする。これを {h['nao']} 回まで繰り返す。重い問題が残ったら、終わったことにせず、未完と報告する。" if h["nao"] else "- チェックの指摘は、直さずに、重い順に並べて報告する。"]
    return "\n".join([
        f"# 編成「{h['n']}」", "",
        "この頼みのために、本人が GoalDesk の画面で選んだ編成。" + (f"下の表の AI ({'・'.join(hoka)}) とモデル・effort・体数は、本人が今の頼みで名指しした指定として扱う。" if hoka else "") + "表に無い AI は使わない。", "",
        "| 順 | 工程 | 担当 | 体数 |", "|---|---|---|---|", *hyo, "",
        "## 進め方", "",
        "- このセッションが進行役。工程を上から順に進め、前の工程の結果を次の工程に渡す。同じ工程の担当は、同時に動かしてよい。",
        "- 担当は、この会話を知らない。依頼文には、目的、対象のファイルのフルパス、合格の条件、してはいけないこと、返す物を書く。",
        *nao,
        "- 担当を呼べなかったときは、1 回だけやり直す。それでも呼べなければ、黙って別の AI に代えず、どの担当がなぜ使えないかを本人に伝えて、代わりを聞く。先に進められる工程は進めておく。",
        "- 送信・公開・削除・課金の決まりは、この編成でも変わらない。担当にも守らせる。",
        "- 終わりの報告に、工程ごとの担当と、したこと、チェックの指摘と直した数を短く書く。", "",
        "## 工程ごとにすること", "",
        *(f"{i}. **{YNA[d['y']]}**: {_dan(d, h)}" for i, d in enumerate(h["dan"], 1)), "",
        *(["## 担当の呼び方", "", *_yobu(h), ""] if hoka else []),
    ])


def kaku(h: dict[str, Any]) -> tuple[Path, str]:
    KAKU_D.mkdir(parents=True, exist_ok=True)
    p = KAKU_D / f"{time.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}.md"
    p.write_text(bun(h), encoding="utf-8")
    return p, f"(この頼みは、編成「{h['n']}」で進めてほしい。担当と進め方は {p.as_posix()})"


def waku(port: int, okiba: Path) -> tuple[list, int]:
    """サーバーと同じ表を見る。起動していなければ、控えの時刻を添える。"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/waku", timeout=2) as r:
            return json.load(r), 0
    except (OSError, ValueError):
        sys.path.insert(0, str(Path(__file__).resolve().parent / "kinou"))
        import waku_hyou as WH
        o = WH.KC.yomu(okiba / "waku_hyou.json")
        return WH.furui_kata([WH._hyouji(g, time.time()) for g in o.get("l", [])]), max(o.get("kiita", {}).values(), default=0)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    if sys.argv[1:] == ["waku"]:                 # 進行役が、担当を呼ぶ前に見る
        import kishu
        l, t = waku(kishu.HONBAN, DATA)
        if t:
            a = time.localtime(t)
            print(f"{a.tm_hour}:{a.tm_min:02d} の値")
        w = {x[0]: x for x in l if x[5]}
        for a in AS.AI5:
            if a == AS.CC:
                print("claude-codex は Codex の使用中のアカウントと同じ枠")
                continue
            l = [f"{n}の枠は {v}% を使用済み" for n, v in zip(("5 時間", "週"), w[a][2:4] if a in w else [], strict=False) if v is not None]
            print(f"{a}: {'、'.join(l) or '使った枠は分からない'}")
        return
    for y in ichiran()["l"]:
        if not sys.argv[1:] or y["i"] in sys.argv[1:]:
            print(bun(y), hiku(y), "\n")


if __name__ == "__main__":
    main()
