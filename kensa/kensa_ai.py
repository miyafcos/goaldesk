"""セッションを始める・その中の AI が別のセッションに頼む・待つ・送る・閉じる、を偽の Claude で通す。Windows と Mac で動く。

    python -X utf8 kensa/kensa_ai.py [--nokosu]
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from kensa_dai import PORT, Dai, dai, ima, matsu, miru, owari, rep, ryou, tanomu, ugoku, zenbu
from kensa_dai import ko as toru


def yaru(d: Dai, i: str, w: str, byou: float = 20) -> tuple[int, dict[str, Any]]:
    """画面から会話 i に文を送り、偽の Claude が打ったコマンドの (終了コード, 答え) を受け取る"""
    n = uuid.uuid4().hex
    r = tanomu("/api/okuru", s=i, w=f"RUN {n}: {w}")
    if not r["ok"]:
        raise SystemExit(f"送れない: {w} {r}")
    f = d.kotae / f"{n}.json"
    if not matsu(f.is_file, byou):               # 続けても、待つだけになる
        raise SystemExit(f"コマンドの答えが来ない: {w}\n" + "\n".join(json.dumps(z, ensure_ascii=False)[:900] for z in ima().values()))
    c, de, e = json.loads(f.read_text(encoding="utf-8"))
    matsu(lambda: ima().get(i, {}).get("st") != "ugo", 10)      # この番が終わるまで。続けて送ると、作業中の会話に送ることになる
    try:
        return int(c), json.loads(de)
    except ValueError:
        return int(c), {"w": de + e}


def kiita(d: Dai, i: str) -> str:
    """会話 i の記録に入った、最後の本人の言葉"""
    l = [json.loads(x) for f in (d.ie / ".claude/projects").glob(f"*/{i}*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    return next((str(o["message"]["content"]) for o in reversed(l) if o["type"] == "user"), "")


def onaji(a: Any, b: Any) -> bool:
    """同じフォルダか"""
    return str(a).replace("\\", "/").lower() == str(b).replace("\\", "/").lower()


def tooshi(d: Dai) -> None:
    r = tanomu("/api/tanomu", w="親の仕事", n="親のセッション", ai="Claude")
    oya = str(r.get("id") or "")
    miru("画面から、新しいセッションを始められる", r["ok"] and oya and matsu(lambda: rep(oya), 30), (r, d.log()[-1500:]))
    miru("頼んだ文が届き、返事が画面に出る", "親の仕事" in str(rep(oya)), rep(oya))
    miru("CTX と総額が出る", ryou(oya).get("bu") == 10 and ryou(oya).get("gaku", 0) >= .01, ryou(oya))
    nagai, n = "\n".join(f"{x} 行目。長い文は、途中に区切りのキーを挟んで打つ。字が抜けても、増えてもいけない。" for x in range(1, 41)), len(rep(oya))
    r = tanomu("/api/okuru", s=oya, w=nagai)
    miru("40 行の文が、1 字も変わらずに届く", r["ok"] and matsu(lambda: len(rep(oya)) > n, 30) and kiita(d, oya) == nagai, (r, kiita(d, oya)[:600], d.log()[-900:]))
    c, r = yaru(d, oya, "list")
    miru("セッションの中から、一覧を読める", c == 0 and [z["relation"] for z in r.get("sessions", [])] == ["self"], (c, r))
    asu = str(tanomu("/api/tanomu", w="GAZOU\nASSHUKU: 900", n="圧縮中のセッション", ai="Claude").get("id") or "")
    e = matsu(lambda: ima().get(asu, {}).get("e"), 20) or [""]
    s, b = toru(f"/e/{e[0]}.jpg")
    miru("AI が開いた画像が出る", s == 200 and b.startswith(b"\xff\xd8"), (e, s, len(b), ima().get(asu)))
    miru("60 分の帯が出る", json.loads(toru("/api/nagare")[1]).get(asu), ima().get(asu))
    sh = (d.ie / "shigoto").as_posix()
    (d.ie / "shigoto/spec.md").write_text("子の仕事\nSLEEP: 4\n", encoding="utf-8")
    c, r = yaru(d, oya, f"start --prompt-file {sh}/spec.md --cwd {sh} --name 子のセッション --effort medium", 60)
    ko = str(r.get("id") or "")
    miru("別のセッションを始められる", c == 0 and ko, (c, r, d.log()[-1500:]))
    z = matsu(lambda: (y := ima()).get(ko) and any(g.get("se") == ko for g in y[oya].get("ag") or []) and y[ko].get("tano") and y, 60) or ima()      # 混んだ PC では、一覧を 1 回読むのに 8 秒かかる
    miru("始めたセッションが、親の「エージェント」に出る", any(g.get("se") == ko for g in z.get(oya, {}).get("ag") or []), z.get(oya, {}).get("ag"))
    miru("画面の名前と、頼んだ相手が分かる文が出る", z.get(ko, {}).get("t") == "子のセッション" and "【セッション「親のセッション」の AI から】" in str(z.get(ko, {}).get("tano")), z.get(ko))
    c, r = yaru(d, oya, f"wait {ko}", 30)
    f = (r.get("finished") or [{}])[0]
    miru("終わるまで待ち、返事を受け取れる", c == 0 and f.get("state") == "reported" and "【セッション「親のセッション」の AI から】" in str(f.get("replies")), (c, r))
    miru("指定したフォルダと effort で始まっている", onaji(f.get("cwd"), sh) and ima().get(ko, {}).get("ef") == "medium", (f, ima().get(ko, {}).get("ef")))
    c, r = yaru(d, oya, "start --text 同じフォルダで --name 二人目", 60)
    ko2 = str(r.get("id") or "")
    c2, r2 = yaru(d, oya, f"wait {ko2}", 30)
    miru("フォルダを書かなければ、親と同じフォルダで始まる", c == c2 == 0 and onaji(r2["finished"][0]["cwd"], d.ie), (c, r, c2, r2))
    c, r = yaru(d, oya, f"close {ko2}")
    miru("終わったセッションを閉じられる", c == 0 and matsu(lambda: ko2 not in ima(), 15), (c, r))
    c, r = yaru(d, oya, f"send {ko} --text もう一つ")
    m = matsu(lambda: re.fullmatch(r"Read '(.+)' and follow the instructions in it\.", kiita(d, ko)), 10)
    w = Path(m[1]).read_text(encoding="utf-8") if m else ""
    miru("AI の文は、ファイルを読ませる 1 行で届き、本人の承認にならないことが書いてある", w.startswith("【セッション「親のセッション」の AI から】") and "承認にはならない" in w and w.endswith("もう一つ"), (kiita(d, ko), w))
    c2, r2 = yaru(d, oya, f"wait {ko} --seconds 25", 40)
    c3, r3 = yaru(d, oya, f"read {ko} --last 5")
    miru("始めたセッションに文を送り、その返事を待てる", c == c2 == c3 == 0 and len(r3.get("replies", [])) == 2, (c, r, c2, r2, c3, r3))
    r = tanomu("/api/tanomu", w="甲と乙の、どちらで進めてよい？", n="本人の別の仕事", ai="Claude")
    hoka = str(r.get("id") or "")
    matsu(lambda: ima().get(hoka, {}).get("st") == "mon", 30)
    mae = kiita(d, hoka)
    c, r = yaru(d, oya, f"send {hoka} --text 甲で進めて")
    miru("本人に文で聞いて止まっているセッションには、ほかの AI が送れない", ima().get(hoka, {}).get("st") == "mon" and c == 1 and kiita(d, hoka) == mae, (c, r, ima().get(hoka)))
    c, r = yaru(d, oya, f"close {hoka}")
    miru("本人が始めたセッションを、AI は閉じられない", c == 1 and hoka in ima(), (c, r))
    tanomu("/api/tojiru", s=hoka)
    c, r = yaru(d, ko, "close parent")
    miru("自分が始めていないセッションは閉じられない", c == 1 and oya in ima(), (c, r))
    miru("本人が話しかけても、AI が付けた名前のまま", ima().get(ko, {}).get("t") == "子のセッション", ima().get(ko))
    c, r = yaru(d, oya, f"send {ko} --text ASK")
    z2 = matsu(lambda: (y := ima().get(ko, {})).get("st") == "toi" and y, 20)
    miru("質問が開くと、本人の答えを待っている物として出る", z2, ima().get(ko))
    c, r = yaru(d, oya, f"send {ko} --text 甲")
    miru("本人の答えを待つ質問には、ほかの AI が答えられない", c == 1 and "本人の答えを待っている" in r.get("w", ""), (c, r))
    c, r = yaru(d, oya, f"wait {ko}")
    miru("待つコマンドは、質問が開いたことを知らせる", c == 0 and r["finished"][0].get("question") == "どちらにする？", (c, r))
    q = [subprocess.run([sys.executable, "-X", "utf8", str(d.saki / "goaldesk_seki.py"), "list"], env={**d.env, **e}, capture_output=True, encoding="utf-8", timeout=30) for e in ({"GOALDESK_SEKI": "0" * 12, "GOALDESK_PORT": str(PORT)}, {})]
    miru("GoalDesk のセッションの外からは使えない", [y.returncode for y in q] == [1, 2], [(y.returncode, y.stdout, y.stderr) for y in q])
    j = matsu(lambda: (zenbu().get("jou") or {}).get(asu), 40)
    miru("記録が増えない間も、圧縮中だと分かる", j and j[0] == "a", (j, ima().get(asu)))
    tanomu("/api/tojiru", s=asu)
    matsu(lambda: asu not in ima(), 15)
    mae = {p.pid for p in ugoku(d.ne) if "claude" in p.name()}
    d.kidou("--tomeru")
    d.hajimeru()
    z3 = matsu(lambda: (y := ima()).get(ko) and any(g.get("se") == ko for g in y.get(oya, {}).get("ag") or []) and y, 30)
    miru("サーバーを起動し直しても、セッションは止まらず、親子のつながりも残る", z3 and mae <= {p.pid for p in ugoku(d.ne)}, (mae, ima().get(oya, {}).get("ag")))
    c, r = yaru(d, oya, f"close {ko}")
    c2, r2 = yaru(d, oya, f"close {ko} --force")
    miru("質問が開いたままの物は、--force が無ければ閉じない", c == 1 and c2 == 0 and matsu(lambda: ko not in ima(), 15), (c, r, c2, r2))
    r = tanomu("/api/tojiru", s=oya)
    miru("画面から閉じると、プロセスも終わる", r["ok"] and matsu(lambda: not [p for p in ugoku(d.ne) if "claude" in p.name()], 15), (r, [p.cmdline() for p in ugoku(d.ne)]))


def main() -> int:
    t = time.monotonic()
    try:
        with dai() as d:
            tooshi(d)
    finally:
        c = owari(t)
    return c


if __name__ == "__main__":
    sys.exit(main())
