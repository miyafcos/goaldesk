"""会話の名前・案件・試しの会話かどうかを決める"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
TAMESHI = re.compile(r"の返答|返答の指示|返答指[示定]|返信指示|[」』](?:のみ)?の返信$|PING|疎通確認|足し算|読み取り確認|テキストの読み取り|左半分の色|逆順文字列|綴り反転|行テスト|画像テスト|長文(?:送信テスト|入力確認)|描画テスト|表示テスト|エージェントプロンプト|agent-prompts|指示ファイル|北斗学院|合い言葉|の2倍|5たす6|会話復旧プロンプト|\.py ?ファイル.*一覧|テスト応答|prompt_a|頼み_席へ_|[Rr]eply with|話題の一行要約|「はい」と|エージェント指示|chk0915|数字だけ答えて|とだけ返して|1 語で答えて|「はい」(?:だけ|のみ)で|ツールは使わない|とだけ答え|^te?s[tu]")
MUIMI = re.compile(r"seat_request|spec\.md|handoff|引き継ぎ$|からの引き継ぎ|^Image #|添付画像|画像の(?:内容|整理|確認)|^$|仕様書$|起動の頼み|立ち上げ_|\d{8}T\d{6}Z")

HAJIME = "cho｜そのほか｜."                          # 分け方をまだ書いていない PC


@lru_cache(maxsize=1)
def kimari() -> list[tuple[str, str, re.Pattern[str]]]:
    r, p = [], DATA / "goru.txt"
    for ln in (p.read_text(encoding="utf-8") if p.is_file() else HAJIME).splitlines():
        if ln.strip() and not ln.startswith("#"):
            i, n, rx = ln.split("｜", 2)
            r.append((i, n, re.compile(rx)))
    return r


def anken(dai: str, kotoba: list[str], cwd: str = "") -> str:
    """題 → 最初の 3 つの言葉 → 作業フォルダの順に当てる"""
    if re.search(r"pocket-ultra-seat|_research", cwd):
        return "cho"
    for s in (dai, " ".join(kotoba[:3])[:400]):
        for i, _, rx in kimari()[:-1]:
            if s and rx.search(s):
                return i
    return "cho"


def tameshi(dai: str, kotoba: list[str]) -> bool:
    """アプリの試験で AI が打った会話"""
    return bool(TAMESHI.search(dai)) or (bool(kotoba) and all(TAMESHI.search(w) for w in kotoba[:6]))


def namae(dai: str, kotoba: list[str]) -> str:
    """会話の名前。題が中身を言っていないときは、最初の言葉から取る"""
    s = re.sub(r"\s*の?引き継ぎ$", "", dai).strip()
    if MUIMI.search(dai) or not s:
        w = next((x for x in kotoba if len(x) >= 6 and not re.match(r"(?:続き|進捗|おｋ|OK)", x)), "")
        w = re.split(r"[\n。？?]", re.sub(r"\s+", " ", w))[0].strip()
        s = w[:30] + ("…" if len(w) > 30 else "") if w else s or "名前の無い会話"
    return s[:34]
