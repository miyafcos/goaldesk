"""役目の欄は元の定数から作る。答えの形、目印、安全の行を編集対象にしない。"""
from __future__ import annotations

import hashlib
from importlib import import_module
import re

import kotoba as KO

YAKU = {
    "goruan": ("ゴールの案を出す", "自動。報告が届いた会話ごとに 1 回"),
    "tasktsuke": ("会話をタスクに付ける", "自動。頼んだとき・ゴールに入れたとき"),
    "taskwake": ("ゴールをタスクに分ける", "ボタンを押したとき"),
    "seiri": ("ゴールとセッションを整理する", "ボタンを押したとき・指示を送ったとき"),
    "botan": ("bot の案を出す", "整理で全体を見直したとき。1 日 1 回まで"),
    "kako": ("過去の会話から整える", "ボタンを押したとき"),
    "hitokoto": ("担当の報告を 1 行にする", "自動。画面を開いている間、担当が報告を返したとき"),
}
JIDOU = frozenset(("goruan", "tasktsuke", "hitokoto"))
# 欄の名前と初めの文の出どころ。番号は 1 から。離れた行の間には固定文がある。
RAN = {
    "goruan": [("kazu", "案の数の決め方", "teian.YAKU", (2,)), ("riyuu", "理由の書き方", "teian.YAKU", (7,))],
    "tasktsuke": [("erabikata", "タスクの選び方", "tsuke.YAKU", (2, 3))],
    "taskwake": [("wakekata", "分け方", "task_ai.WAKE", (3, 4, 5, 6, 7)), ("mono", "成果物の選び方", "task_ai.MONO", (3, 4))],
    "seiri": [("kotoba", "言葉づかい", "task_ai.JI", ()), ("bunya", "分野の分け方", "task_ai.BUNYA", (3, 4))],
    "botan": [("kouho", "候補の選び方", "task_ai.KURI", (2, 3, 4)), ("kotoba", "言葉づかい", "task_ai.JI", ())],
    "kako": [("tabane", "束ね方", "seirian.TABA", (2, 4)), ("wakekata", "分け方", "seirian.WAKE", (2,))],
    "hitokoto": [("chijime", "縮め方", "ko_hitokoto.YAKU", (3, 4, 6, 7))],
}
# 定数 → 呼び出しの番号、役目、足す指示の欄、挿入先の行。MONO だけは答えの形を末尾へ移す。
WAKE = {
    "teian.YAKU": (1, "goruan", "tasu", 8),
    "tsuke.YAKU": (2, "tasktsuke", "tasu", 7),
    "task_ai.WAKE": (3, "taskwake", "tasu", 10),
    "task_ai.MONO": (4, "taskwake", "tasu", 0),
    "task_ai.SEIRI": (5, "seiri", "sesshon", 20),
    "task_ai.S_ZENTAI": (5, "seiri", "", 0),
    "task_ai.S_SHIJI": (5, "seiri", "", 0),
    "task_ai.KURI": (6, "botan", "tasu", 8),
    "task_ai.BUNYA": (7, "seiri", "", 0),
    "gosei.GOSEI": (8, "seiri", "", 0),
    "gosei.SHIJI": (8, "seiri", "", 0),
    "gosei.ZENTAI": (8, "seiri", "", 0),
    "gosei.KATACHI": (8, "seiri", "goru", 1),
    "gosei.KAKO": (9, "kako", "tasu", 13),
    "seirian.WAKE": (10, "kako", "tasu", 5),
    "seirian.TABA": (11, "kako", "tasu", 6),
    "seirian.AWASE": (12, "kako", "tasu", 10),
    "ko_hitokoto.YAKU": (13, "hitokoto", "tasu", 9),
}
JI = ("task_ai.SEIRI", "task_ai.KURI", "gosei.GOSEI")
TASU = "持ち主が足した指示。上の決まりより優先する。答えの形は変えない:"
MAIL = re.compile(r"[\w.+%-]+@[\w.-]+\.\w+")
_SHIRUSHI = re.compile(r"〔[^〔〕\n]+〕")
_chuui = set()


def _moto(k):
    name, attr = k.split(".")
    return getattr(import_module(name), attr)


def _ichido(k, w):
    if k not in _chuui:
        _chuui.add(k)
        print(w, flush=True)


def junbi():
    for k in (*JI, "gosei.KAKO"):
        if _moto(k).count(_moto("task_ai.JI")) != 1:
            _ichido(k, f"{k} の言葉づかいの位置が変わったので、初めの文を使う")


def hajime(yaku):
    out = {}
    for k, _, name, ns in RAN[yaku]:
        w = _moto(name)
        l = w.split("\n")
        out[k] = "\n".join(l[n-1] for n in ns) if ns else w
    return out


def shirushi(w):
    return hashlib.sha256(w.encode()).hexdigest()[:10]


def tasu_ran(yaku):
    if yaku == "seiri":
        return {"goru": "足す指示 (ゴールの案)", "sesshon": "足す指示 (セッションの案)"}
    return {"tasu": "足す指示"}


def ran(yaku):
    h = hajime(yaku)
    return [dict(k=k, na=na, hajime=h[k]) for k, na, _, _ in RAN[yaku]]


def kensa(yaku, bun, tasu):
    if not isinstance(yaku, str) or yaku not in YAKU or not isinstance(bun, dict) or not isinstance(tasu, dict):
        return {"_": "役目と欄を確かめる"}
    e = {}
    for d, keys in ((bun, hajime(yaku)), (tasu, tasu_ran(yaku))):
        for k, w in d.items():
            if k not in keys or not isinstance(w, str) or re.search(r"[\ud800-\udfff\x00\ufffd]", w):
                e["_"] = "欄と入力した文字を確かめる"
            elif d is bun and not w.strip():
                e[k] = "空にはできない。使わないなら「初めの文に戻す」を押す"
            elif len(w) > 2000:
                e[k] = f"2,000 字までにする (いま {len(w):,} 字)"
            elif MAIL.search(w):
                e[k] = "メールアドレスの全文は書かない"
            elif KO.himitsu(w) != w or re.search(r"(?i)(?:password|パスワード)\s*[:=：]\s*\S+", w):
                e[k] = "鍵かパスワードに見える文字がある。消してから保存する"
            elif m := _SHIRUSHI.search(w):
                e[k] = f"{m[0]} は GoalDesk が使う記号なので、書けない"
    return e


def bun(teisuu, era):
    moto = _moto(teisuu)
    _, y, ta, before = WAKE[teisuu]
    if not hasattr(era, "nao"):
        _ichido("era", "役目が付いていないので、初めの文を使う")
        return moto
    if not (era.nao or era.tasu):
        return moto
    l = moto.split("\n")
    if teisuu in JI and "kotoba" in era.nao:
        ji = _moto("task_ai.JI")
        if moto.count(ji) != 1:
            _ichido(teisuu, f"{teisuu} の言葉づかいの位置が変わったので、初めの文を使う")
        else:
            # 差し替えた文に改行があっても、後ろの行番号はずらさない。
            l = [w.replace(ji, era.nao["kotoba"]) for w in l]
    for k, _, name, ns in RAN[y]:
        if name != teisuu or k not in era.nao:
            continue
        lines = era.nao[k].split("\n")
        for j, n in enumerate(ns):
            # 束ね方の 3 行目と縮め方の 5 行目は、欄の行数を変えても必ず残す。
            l[n-1] = ("\n".join(lines[j:]) if j == len(ns)-1 else lines[j]) if j < len(lines) else None
    if ta and (w := era.tasu.get(ta, "")) and w.strip():
        extra = [TASU, w]
        if teisuu == "task_ai.MONO":
            l.extend([*extra, l[1]])
            l[1] = None
        else:
            l[before-1:before-1] = extra
    return "\n".join(w for w in l if w is not None)
