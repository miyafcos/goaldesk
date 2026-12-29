"""席 (Claude Code) の入力欄を、席の画面から読む。打ってある文と、入力モードを見分け、文を入れられるモードに戻す"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import okuri as OK
from kinou import ai_shurui as AS
from mycmux_yomu import insert_da

SETTEI = Path.home() / ".claude" / "settings.json"
MODE = 10                                        # モードを替えるキーの結果が、画面に出るまで待つ秒


@dataclass
class Ran:
    w: str                                       # 打ってある文。案内の薄い字は入れない
    ins: bool | None                             # 「-- INSERT --」が出ている。None = ペインが狭くて、見えない
    normal: bool = False                         # claude-codex は設定を開かず、画面の表示だけを見る


def vim() -> bool:
    try:
        return json.loads(SETTEI.read_text(encoding="utf-8")).get("editorMode") == "vim"
    except (OSError, ValueError):
        return False


def yomu(t: OK.Seki) -> Ran | None:
    """入力欄。確認や一覧が開いていて、欄が画面に無いときは None"""
    w = t.ran()
    if w is None:
        return None
    l = ["".join(y[2] for y in x) for x in t.nama["lines"]]
    n = max(i for i, x in enumerate(l) if OK.SEN.match(x))      # 欄の下の線。入力モードは、その下に出る
    ato = l[n + 1:]
    return Ran(w, None if t.nama["mienai"] else insert_da(ato),
               t.ai == AS.CC and "--NORMAL--" in "".join("".join(ato).split()))


def junbi(t: OK.Seki) -> None:
    """文を送る前に、入力モードをそろえる。替えた字は自分で打った物なので、欄に残した文の控えの、入力の版も進める。本人が打ったと取り違えない"""
    n, mae = OK.NOKORI.get(t.p, ("", set[int]()))
    han = t.yousu()["input_revision"] if mae else -1
    ireru(t)
    if han in mae and t.han == {han + t.kaita}:
        OK.NOKORI[t.p] = (n, mae | t.han)


def ireru(t: OK.Seki, kaki: bool = False) -> Ran | None:
    """文を入れられるモードにして、欄の様子を返す。書きかけの文がある欄には触らない。kaki = 書きかけがあっても触る"""
    r: Ran | None = OK.matsu(lambda: yomu(t), 2)      # 描き直している途中の画面では、欄が見えない
    if r and r.ins is None and not r.w and t.yousu():
        t.derumade()
        r = yomu(t)
    if not r or r.w and not kaki or r.ins or not (r.normal if t.ai == AS.CC else vim()):
        return r
    mae = r
    if r.ins is None:                            # 「ix」と打つと、NORMAL モードなら i で切り替わって x だけが、INSERT モードなら ix が入る。2 字消すと、どちらでも、字を入れられるモードの、元の欄になる
        t.uchi("\x1b[Fix" if r.w else "ix", yoi=lambda: yomu(t) == mae)
        if not OK.matsu(lambda: (x := yomu(t)) and x.w, OK.OSOI):
            t._nokosu("ix")
            raise OK.Kotowari(OK.HAIRANAI)
        t.uchi("\x7f\x7f")
        if not mae.w:
            OK.KARA[t.p] = t.ima
        return OK.matsu(lambda: (x := yomu(t)) and x.w == mae.w and x, MODE) or yomu(t)
    t.uchi("\x1b[Fi" if r.w else "i", yoi=lambda: yomu(t) == mae)      # mycmux は 0.91.5 から、欄に字があると、字だけの文を断る。頭に End を付ける
    OK.matsu(lambda: (x := yomu(t)) and (x.ins or x.w != mae.w), MODE)
    r = OK.matsu(lambda: yomu(t), 2)
    utta = bool(r and len(r.w) == len(mae.w) + 1)      # もう入れられるモードだった (貼り付けのすぐあとは、-- INSERT -- が出ない)。打った 1 字を消す
    if r and (utta or not r.w):                  # 0.91.5 は、打った i も「Enter を待っている文」とみなして次の文を断る。消すキーを押すと、待っていないことになる。空の欄では何も起こらない
        ima = r
        t.uchi(key="backspace", yoi=lambda: yomu(t) == ima)
        r = OK.matsu(lambda: (x := yomu(t)) and x.w == mae.w and x, MODE) or r
    return r
