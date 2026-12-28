"""画面に出す字の、伏せ方。リンク・アドレス・電話・鍵・金額・番号を伏せ、ファイルの場所は名前だけにする。"""
from __future__ import annotations

import re
from typing import Any

KESU_MAE = [(re.compile(r"https?://\S+"), "［リンク］"), (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "［アドレス］"), (re.compile(r"\b0\d{1,3}-\d{2,4}-\d{3,4}\b"), "［電話］"),
        (re.compile(r"(xox[a-z]-|sk-|ghp_|AIza|ya29\.)\S+"), "［鍵］"), (re.compile(r"[\d,]{3,}\s*円"), "〇円"), (re.compile(r"¥\s?[\d,]+"), "〇円"), (re.compile(r"\d+万円"), "〇円"),
        (re.compile(r"(パスワード|PW|ＰＷ|pass(?:word|code)?|token|トークン)\s*(?:は|[:：=＝])\s*[^\s、。）)]+", re.I), r"\1［伏せ字］"), (re.compile(r"(?<![\w/])(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{24,}(?![\w/])"), "［長い記号］")]
# 順番に意味がある。リンクは場所 (PATH_) より先に消す (後だと「https:/」を場所と読んで「httpedit」のようなかすが残る)
KESU = [(re.compile(r"<https?://[^|>\s]+\|([^>]+)>"), r"\1"), (re.compile(r"<?https?://[^\s|）)」』、。<>\"]+>?"), "［リンク］"),
        (re.compile(r"(?:<@U[A-Z0-9]+>[ \u3000]*)+\n?"), ""), (re.compile(r"\br-\d{8,}\b|(?<![\w=])C0[A-Z0-9]{8,}\b|\b1[67]\d{8}\.\d{6}\b"), "［番号］"),
        (re.compile(r"(?<=[（(])@\s?\d[\d,.]*"), "@〇"), (re.compile(r"[\d,.]+\s*[万億]\s*円"), "〇円"), (re.compile(r"[¥￥]\s?[\d,]+"), "〇円"), (re.compile(r"〒\s?\d{3}-?\d{4}"), "［郵便番号］"), *KESU_MAE[1:]]
PATH_ = re.compile(r"[`\"“]?(?:[A-Za-z]:[\\/]|\\\\?|~/)[^`\"”\n]*?([^\\/`\"”\n]+)[`\"”]?(?=\s|$|[、。)）|])")
FOLDER = re.compile(r"(?:[A-Za-z]:[\\/]|~/)(?:[^\s`\"”、。）)|]*[\\/])?([^\s`\"”\\/、。）)|]+)[\\/](?=[`\s、。）)|]|$)", re.M)
NOKORI = re.compile(r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|/(?:Users|opt|Volumes|private|home|c)/)[^\s、。）)|（「」『』：:,`\"”]*")


def kirei(s: str) -> str:
    for rx, to in KESU:
        s = rx.sub(to, s)
    return s


def shitai(s: str) -> list[Any]:
    """入力の文から、貼り付けと画像を数えて外す。"""
    img, pst = len(re.findall(r"\[Image #\d+\]", s)), re.findall(r"\[Pasted text #\d+(?: \+(\d+) lines)?\]", s)
    s = re.sub(r"\[Image #\d+\]|\[Pasted text #\d+(?: \+\d+ lines)?\]|＋{3,}|‘{2,}", " ", s)
    return [re.sub(r"[ \u3000]*\n\s*", "\n", kirei(s)).strip()[:600], img, sum(int(n or 1) for n in pst)]
