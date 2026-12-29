"""ゴールの「いま・決まったこと・前提」と、この 7 日のトークン数。画面 (goruhyou.js の後ろ) は /api/task の wiki と kazu で受け取る。

  data/task/wiki.json   ゴール → {ima いまの状態, hi 書いた日, kime 決まったこと [{w, moto 元の発言, i 会話, t KU.BASE からの分}], mae 前提 [{w, f ファイルの番号, na その名前}]}
                        タスクを分ける AI (task_ai.py の wakeru) が、分けるのと一緒に書く。このためだけに AI を呼ぶことはない
  data/task/kazu.json   ゴール → {tok AI の会社 → トークン数, skill [[名前, 使った回数]]}。tokun.py が会話の記録から数える
"""
from __future__ import annotations

import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import kishu as KS
import kotoba as KO
import seiri as SR
import task as TK

HERE = Path(__file__).resolve().parent
KIME_N, MAE_N, KOTA_N = 6, 5, 40                   # 決まったこと・前提の数と、AI に読ませる「選択の答え」の数
AIDA, ICHIDO = 900, 40                             # トークン数を数える間隔と、1 回に読む時間 (秒)
FID = re.compile(r"[0-9a-f]{10}")

TANOMI = f"""

分けるのと一緒に、このゴールの前提も書く。答えの JSON に、tasks と並べて wiki を足す:
"wiki":{{"ima":"","kime":[{{"w":"","i":"会話の番号","moto":""}}],"mae":[{{"w":"","f":""}}]}}
- ima: いまの状態と、次に何を待っているか。60 字以内
- kime: 持ち主が決めた事を、新しい物から {KIME_N} 個まで。あとの作業でも守る決まりだけを書き、「進めて」のような 1 回きりの指示は書かない。w は 40 字以内。moto は、その会話の「指示」か「選択の答え」に書いてある言葉を、1 字も変えずに 6〜60 字で写す。写せない物は書かない
- mae: このゴールの仕事を新しく始める AI が、知らないと間違える事だけを {MAE_N} 個まで。w は 40 字以内。どの仕事にも当たる一般の注意と、kime と同じ事は書かない。f は、それが書いてある成果物の番号 (10 桁の英数字)。無ければ空
- 確かでない物は書かない。無ければ空の配列にする"""


def wiki_p() -> Path:
    return TK.OKU["d"] / "wiki.json"


def ima() -> dict[str, Any]:
    """画面に渡す分。ファイルの場所は渡さない。読めなくても、タスクは出す"""
    return {"wiki": {g: {**d, "mae": [{k: v for k, v in x.items() if k != "p"} for x in d.get("mae") or []]} for g, d in SR.yomu(wiki_p()).items()}, "kazu": SR.yomu(TK.OKU["d"] / "kazu.json")}


def oboeru() -> None:
    """起動したとき。前提に付けたファイルの番号を、サーバーに思い出させる"""
    for d in SR.yomu(wiki_p()).values():
        for x in d.get("mae") or []:
            if x.get("p"):
                KO.fid(x["p"])


def _tsume(w: Any) -> str:
    return re.sub(r"\s+", "", re.sub(r"⟦[0-9a-f]{10}\|([^⟧]*)⟧", r"\1", str(w or "")))


def _kota(s: dict[str, Any]) -> list[tuple[float, str, str]]:
    """選択肢で答えた物 (時刻, 問い, 答え)"""
    return [(t, str(q), str(a)) for t, l in s.get("kota") or [] for q, a, *_ in l]


# ---------- AI に頼む ----------
def tanomi(g: str, ka: list[dict[str, Any]]) -> str:
    """分ける頼みに足す文。ka = AI に読ませる会話"""
    l = sorted(((t, s["id"], q, a) for s in ka for t, q, a in _kota(s)), key=lambda x: -x[0])[:KOTA_N]
    d = SR.yomu(wiki_p()).get(g) or {}
    mae = [f"- 決まったこと: {x['w']} (会話 {x['i']}・moto「{x['moto']}」)" for x in d.get("kime") or []] + [f"- 前提: {x['w']}" + (f" (f {x['f']})" if x.get("f") else "") for x in d.get("mae") or []]
    return (TANOMI + ("\n\n選択の答え (新しい順):\n" + "\n".join(f"- 会話 {i}: 問い「{q[:120]}」→ 答え「{a[:120]}」" for _, i, q, a in l) if l else "")
            + ("\n\n前に書いた前提。いまも合っている物は、w と moto をそのまま残し、変わった物・済んだ物だけを直すか外す:\n" + "\n".join(mae) if mae else ""))


def uketoru(g: str, r: Any, ka: list[dict[str, Any]]) -> bool:
    """AI の答えを確かめて残す。元の発言が会話に無い「決まったこと」は入れない。読めない答えなら、前の物を残す"""
    if not isinstance(r, dict) or not isinstance(r.get("kime"), list) or not isinstance(r.get("mae"), list):
        print("前提の答えを読めなかったので、前の物を残した", g, flush=True)
        return False
    kai = {s["id"]: s for s in ka}
    with TK.JOU:
        a = SR.yomu_kakunin(wiki_p())
        mae = a.get(g) or {}
        kime: list[dict[str, Any]] = []
        for x in r["kime"]:
            if not isinstance(x, dict) or not (w := _mijikaku(x.get("w"), 60)) or len(m := _tsume(x.get("moto"))) < 4:
                continue
            s = kai.get(str(x.get("i") or "")) or {}
            t = [y[0] for y in s.get("say") or [] if m in _tsume(y[1])] + [t for t, q, k in _kota(s) if m in _tsume(k) or m in _tsume(q)]
            if t:
                kime.append({"w": w, "moto": _mijikaku(x["moto"], 90), "i": s["id"], "t": round(max(t))})
            elif y := next((y for y in mae.get("kime") or [] if _tsume(y["moto"]) == m), None):      # 前に確かめた物。元の会話が古くなって、今回は読ませていない
                kime.append({**y, "w": w})
            else:
                print("元の発言が会話に無いので外した", g, w, flush=True)
        a[g] = {"ima": _mijikaku(r.get("ima"), 90), "hi": f"{time.localtime().tm_mon}/{time.localtime().tm_mday}", "kime": sorted(kime, key=lambda x: -x["t"])[:KIME_N],
                "mae": [y for x in r["mae"] if isinstance(x, dict) and (y := _mae(x, mae))][:MAE_N]}
        TK.nokosu(wiki_p(), a)
    return True


def _mijikaku(w: Any, n: int) -> str:
    return re.sub(r"\s+", " ", str(w or "")).strip()[:n]


def _mae(x: dict[str, Any], mae: dict[str, Any]) -> dict[str, Any] | None:
    """前提 1 つ。ファイルは、画面に出してよい物として番号が付いていて、いまもある物だけ"""
    f, w = str(x.get("f") or ""), _mijikaku(x.get("w"), 60)
    p = (KO.FAIRU.get(f) or next((y.get("p") for y in mae.get("mae") or [] if y.get("f") == f), None)) if FID.fullmatch(f) else None
    return ({"w": w, "f": f, "na": Path(p).name, "p": p} if p and Path(p).is_file() else {"w": w}) if w else None


# ---------- トークン数 ----------
def mawaru(port: int) -> None:
    """本番だけ。裏の別のプロセスで少しずつ数え、数が変わったら画面に取りに来させる"""
    f = TK.OKU["d"] / "kazu.json"
    while True:
        time.sleep(60)
        try:
            mae = f.stat().st_mtime_ns if f.exists() else 0
            r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "tokun.py"), str(port), str(ICHIDO)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, creationflags=KS.URA)
            if r.returncode:
                print("トークン数を数えられなかった", r.stderr[-300:], flush=True)
            elif f.stat().st_mtime_ns != mae:
                with TK.JOU:
                    TK.V["v"] += 1
        except (OSError, subprocess.SubprocessError) as e:
            print("トークン数を数えられなかった", repr(e)[:300], flush=True)
        time.sleep(AIDA)


def hajimeru(port: int) -> None:
    threading.Thread(target=mawaru, args=(port,), daemon=True).start()
