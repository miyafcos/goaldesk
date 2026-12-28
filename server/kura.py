"""12/8 からの会話を全部まとめて持つ (ログの元)。会話の記録は読むだけ。

kura.py          全部を読み直して data/kura.json と data/fairu.json に書く (約 3 分)
サーバーは kura.json を読み、そこに書いてある位置 (off) から続きだけを読む。
会話の名前と案件は、data/seki.txt (手で決めた物) → bunrui.py (題と最初の言葉から) の順に決める。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from kinou import ai_shurui as AS
from typing import Any

import bunrui as BU
import kishu as KS
import kotoba as KO
import yomu as Y
import yomu_hoka as YH

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
KURA, FAIRU, TANOMI = DATA / "kura.json", DATA / "fairu.json", DATA / "tanomi.json"
NAMAE_P = DATA / "namae.json"                    # 画面で変えた名前 (会話の番号 → 名前)
NAMAE: dict[str, str] = json.loads(NAMAE_P.read_text(encoding="utf-8")) if NAMAE_P.exists() else {}
HANASU_P = DATA / "hanashita.json"               # 画面から話しかけた会話 (会話の番号 → 初めて話した時刻)。Codex・Grok・agy は、これに入っていればログに入れる
HANASU: dict[str, float] = json.loads(HANASU_P.read_text(encoding="utf-8")) if HANASU_P.exists() else {}
BASE = dt.datetime(2026, 12, 8).timestamp()      # 画面の時刻の 0 分
MAE = dt.datetime(2026, 12, 24, 21, 40).timestamp()


# 前提の一覧に出すファイル。人が読む形の物だけで、台本・手順・渡した依頼文・途中の出力は外す
ZENTEI = {".md", ".txt", ".pdf", ".docx", ".xlsx", ".xlsm", ".pptx", ".docm", ".pptm", ".doc", ".xls", ".ppt", ".html", ".htm", ".csv", ".tsv"}
NOZOKU = re.compile(r"/(?:agent-prompts|tool-results|node_modules|\.git|__pycache__|sessions|brain|shell-snapshots|tasks|dispatch|scratchpad)/|/(?:SKILL|AGENTS|README|CHANGELOG|HANDOFF|DONE)\.md$|/skills/.+/|requirements[^/]*\.txt$", re.I)


def mi(t: float) -> float:
    return (t - BASE) / 60


def seki_ichiran() -> dict[str, dict[str, str]]:
    """手で決めた、会話 → ゴールと名前"""
    r, p = {}, DATA / "seki.txt"
    for ln in p.read_text(encoding="utf-8").splitlines() if p.is_file() else ():
        if ln.strip() and not ln.startswith("#"):
            k, g, n = ln.split(" ", 2)
            r[k] = {"g": g, "n": n}
    for k, t in tanomi().items():
        if t.get("w") or t.get("oya"):               # oya = セッションの中の AI が始めた物
            r.setdefault(k, {"g": t.get("g") or BU.anken(t["n"], [t["w"]]), "n": t["n"]})
    return r


def tanomi() -> dict[str, dict[str, Any]]:
    """画面から頼んだ席 (会話の番号 → 言葉・ゴール・名前)"""
    return json.loads(TANOMI.read_text(encoding="utf-8")) if TANOMI.exists() else {}


def tanomi_ireru(z: dict[str, Any], t: dict[str, Any]) -> bool:
    """画面から頼んだ席の最初の言葉。記録には「ファイルを読んで進める」とだけ残るので、頼んだ文を入れる"""
    if not t.get("w") or any(x[1] == t["w"][:1200] for x in z["say"][:3]):
        return False
    z["say"].insert(0, [round(mi(t["t"]), 1), t["w"][:1200], 0, 0])
    return True


def kizami(k: dict[str, Any]) -> dict[str, Any]:
    """作業の時刻から、画面が使う形 (動いた時間の区切り・220 に割った濃さ・指示ごとの作業) を作る"""
    say, ev = k["say"], k["ev"]
    ts = sorted([t for t, _ in ev] + [x[0] for x in say])
    seg: list[list[float]] = []
    for t in ts:                                    # 10 分あいたら、別の区切り
        if seg and t - seg[-1][1] <= 10:
            seg[-1][1] = t
        else:
            seg.append([t, t])
    act = sum(max(1, b - a) for a, b in seg) or 1
    n, w, r = 220, [0] * 220, [0] * 220
    acc, x = [], 0.0
    for a, b in seg:
        acc.append((a, b, x))
        x += max(1, b - a)

    def pos(t: float) -> float:
        lo, hi = 0, len(acc) - 1
        while lo < hi:
            m = (lo + hi) // 2
            if t <= acc[m][1]:
                hi = m
            else:
                lo = m + 1
        a, b, x0 = acc[lo]
        return x0 + min(max(0, t - a), max(1, b - a))
    for t, c in ev:
        i = min(n - 1, int(pos(t) / act * n))
        (w if c == "w" else r)[i] += 1

    def h(L: list[int], d: float) -> str:
        return "".join("0123456789"[min(9, round(v / d + .3))] if v else "0" for v in L)
    wk, i = [], 0
    for j, y in enumerate(say):
        hi = say[j + 1][0] if j + 1 < len(say) else 1e9
        c = {"r": 0, "x": 0, "w": 0, "a": 0}
        while i < len(ev) and ev[i][0] < y[0]:
            i += 1
        while i < len(ev) and ev[i][0] < hi:
            c[ev[i][1]] += 1
            i += 1
        wk.append([c["r"] + c["x"], c["w"], c["a"], round(sum(max(0, min(b, hi) - max(a, y[0])) for a, b in seg))])
    return {"a": round(min(say[0][0] if say else 1e9, ts[0] if ts else 1e9)) if ts else 0, "b": round(ts[-1]) if ts else 0, "act": round(act), "seg": [[round(a), round(b)] for a, b in seg],
            "mk": [round(pos(x[0]) / act * 1000) for x in say], "w": h(w, 1), "r": h(r, 4),
            "n": [sum(c in "rx" for _, c in ev), sum(c == "w" for _, c in ev), sum(c == "a" for _, c in ev)], "wk": wk}


NAMA: dict[tuple[str, float, str], str] = {}      # (会話, 分, 画面に出す文) → 言葉の全文。長い物と貼り付けのある物だけ。送った文が届いたかを見比べるときに使う (mitodoke.py)


HOKA: dict[str, list[list[Any]]] = {}             # 会話 → 画面に本人の言葉として出さない頼み [分, 文, 0, 0, 全文, 時刻]。「Read …」で始まる文・名前だけの skill・画像だけの文。使い道は NAMA と同じ


def hoka(z: dict[str, Any], k: Y.Kaiwa) -> None:
    """読んだ分から、HOKA に入れる物を拾う"""
    i, now = str(z.get("id") or ""), time.time()
    for t, w in [*((y["t"], y["w"]) for y in k.say), *k.yobi]:
        if now - t < 7200 and (KO.dare(w) != "you" or not KO.hanasu(w)[0]):
            r = [round(mi(t), 1), KO.hanasu(w)[0][:1200], 0, 0, KO.marugoto(w)[:200_000], t]
            if r not in HOKA.get(i, []):         # 同じ会話を、mycmux と外のターミナルの両方で読むことがある
                HOKA[i] = [*HOKA.get(i, []), r][-30:]
    k.yobi = []


def ireru(z: dict[str, Any], k: Y.Kaiwa, kara: float = 0) -> bool:
    """読んだ分を、まとめに足す。言葉か返事が増えたら True"""
    hoka(z, k)
    n = len(z["say"]), len(z["rep"])
    if k.cc:
        if k.torikeshi:
            if z.get("cc") and z["rep"]:
                z["rep"].pop()
                n = -1, -1
            k.torikeshi = False
        z["cc"] = k.cc.kari
    for y in k.say:
        if y["t"] >= kara and y["k"] == "you":
            s = KO.hanasu(y["w"])
            if len(s[0]) > 1 or s[1] or s[2] or s[0] and z["say"]:      # 1 字の言葉は、返事 (「2」など) のときだけ入れる。打ち間違えただけの会話は出さない
                r = [round(mi(y["t"]), 1), s[0][:1200], s[1], s[2]]
                z["say"].append(r)
                if (s[2] or len(y["w"]) > 550) and time.time() - y["t"] < 7200:
                    NAMA[(str(z.get("id") or ""), r[0], r[1])] = KO.marugoto(y["w"])[:200_000]
                    while len(NAMA) > 100:
                        NAMA.pop(next(iter(NAMA)), None)
    for t, w, *x in k.rep:                          # x = 止まった知らせの印
        if t >= kara and w.strip():
            z["rep"].append([round(mi(t), 1), KO.henji(w)[:12000], *x])
    z["ev"] += [[round(mi(t), 2), c] for t, c in k.ev if t >= kara]
    for t, p, c in k.yo:                            # 前提。番号 → [読んだ回数, 直した回数, 最後に触った分]
        p = p.replace("\\", "/")
        if t >= kara and Path(p).suffix.lower() in ZENTEI and not NOZOKU.search(p) and (i := KO.fid(p)):
            x = z.setdefault("fa", {}).setdefault(i, [0, 0, 0])
            x[c == "w"] += 1
            x[2] = max(x[2], round(mi(t)))
    for t, l in k.kota:                             # 質問に答えた物
        if t >= kara and l and not any(abs(x[0] - mi(t)) < .1 for x in z.get("ko", [])[-3:]):
            z.setdefault("ko", []).append([round(mi(t), 1), [[KO.fuseru(q)[:400], KO.fuseru(a)[:600]] for q, a in l]])
            n = -1, -1                              # 決めたことが増えたら、画面にも渡す
    for w in k.waza:                                # 使った skill。道具箱の「よく使う」に出す
        z.setdefault("wa", {})[w] = (z.get("wa") or {}).get(w, 0) + 1
    k.say, k.rep, k.ev, k.yo, k.kota, k.waza = [], [], [], [], [], []
    return n != (len(z["say"]), len(z["rep"]))


def atarashii(sid: str, p: Path, ai: str = "Claude") -> dict[str, Any]:
    return {"id": YH.mijika(sid), "sid": sid, "g": "", "t": "", "say": [], "rep": [], "ev": [], "off": 0, "dai": "", "model": "", "effort": "", "cwd": "", "p": str(p), **({} if ai == "Claude" else {"ai": ai})}


def nazukeru(z: dict[str, Any], ichi: dict[str, dict[str, str]]) -> bool:
    """名前と案件を決める。試しの会話なら False"""
    ko = [x[1] for x in z["say"][:6] if x[1]]
    if z["id"] in ichi:                             # 案件が - の物は、試しの会話として外す
        z["g"], z["t"] = ichi[z["id"]]["g"], NAMAE.get(z["id"]) or ichi[z["id"]]["n"]
        return z["g"] != "-"
    if BU.tameshi(z["dai"], ko):
        return False
    z["g"], z["t"] = BU.anken(z["dai"], ko, z["cwd"]), NAMAE.get(z["id"]) or KO.fuseru(BU.namae(z["dai"], ko))
    return True


def hitotsu(a: tuple[str, str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    """会話 1 本を、12/8 から読む"""
    sid, p, ai = a
    z = atarashii(sid, Path(p), ai)
    k = YH.hiraku(ai, z["id"], Path(p))
    k.off = YH.ichi(ai, k.path, BASE)
    while k.tsuzuki():
        ireru(z, k, BASE)
    ireru(z, k, BASE)
    z["off"], z["dai"], z["model"], z["effort"], z["cwd"] = k.yonda, k.dai, k.model, k.effort, k.cwd
    z["say"].sort(key=lambda x: x[0])
    z["ev"].sort(key=lambda x: x[0])
    f = dict(KO.FAIRU)
    KO.FAIRU.clear()
    return z, f


def hito_no_kaiwa() -> set[str]:
    """本人が打った会話の番号。入力の履歴から拾う"""
    r = set()
    for d in AS.NE.values():
        if not (d / "history.jsonl").is_file():
            continue
        with open(d / "history.jsonl", "rb") as f:
            for ln in f:
                try:
                    o = json.loads(ln)
                except ValueError:
                    continue
                if o.get("timestamp", 0) / 1000 >= BASE and KO.dare(o.get("display") or "") == "you":
                    r.add(o.get("sessionId") or "")
    return r


def hoka_no_kaiwa(ichi: dict[str, dict[str, str]]) -> list[tuple[str, str, str]]:
    """Codex・Grok・agy の会話のうち、ログに入れる物 (手で決めた物と、画面から頼んだ物)。ほとんどは、ほかの席が頼んだ会話なので入れない"""
    r = []
    for ai, l in (("Codex", (p.stem[-36:] for d in (YH.CODEX, YH.FURUI) for p in d.glob("**/rollout-*.jsonl"))), ("Grok", (d.name for d in YH.GROK.glob("*/*") if d.is_dir())), ("agy", (d.name for d in (YH.AGY / "brain").glob("*") if d.is_dir()))):
        for sid in l:
            if (YH.mijika(sid) in ichi or YH.mijika(sid) in HANASU) and (p := YH.basho(ai, sid)):
                r.append((sid, str(p), ai))
    return r


KAKU_JOU = threading.Lock()


def kaku(o: Any, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(".tmp")
    with KAKU_JOU:                                  # 同じ物を 2 つ同時に書かない
        t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for n in range(8):
            try:
                os.replace(t, p)
                return
            except PermissionError:                 # ほかのプログラムが、ちょうど読んでいる
                if n == 7:
                    raise
                time.sleep(.2)


def nokosu(o: Any, p: Path) -> None:
    """席に頼んだ・話したことの控え。書けなくても、席への操作は済んでいるので、止めずに記録へ出す"""
    try:
        kaku(o, p)
    except OSError as e:
        print("控えを書けなかった", p.name, type(e).__name__, e, flush=True)


def main() -> None:
    t0, ix, ichi = time.time(), Y.sagasu(), seki_ichiran()
    hito = hito_no_kaiwa() | {x for x in ix if YH.mijika(x) in ichi}
    ids = sorted([(s, str(ix[s]), AS.kiroku_ai(ix[s])) for s in ix if s in hito] + hoka_no_kaiwa(ichi), key=lambda x: -Path(x[1]).stat().st_size)
    print(len(ids), "会話", f"{sum(Path(x[1]).stat().st_size for x in ids) / 1e9:.1f} GB", flush=True)
    r, f, tame, tn = {}, {}, 0, tanomi()
    with ProcessPoolExecutor(4, initializer=KS.karuku) as ex:
        for n, (z, g) in enumerate(ex.map(hitotsu, ids)):
            f.update(g)
            if n % 100 == 99:
                print(n + 1, f"{time.time() - t0:.0f}秒", flush=True)
            tanomi_ireru(z, tn.get(z["id"], {}))
            if not z["say"]:
                continue
            if nazukeru(z, ichi):
                r[z["id"]] = z
            else:
                tame += 1
    kaku(r, KURA)
    kaku(f, FAIRU)
    print(len(r), "会話 (試し", tame, "は外した)", sum(len(z["say"]) for z in r.values()), "指示", sum(len(z["rep"]) for z in r.values()), "返事", sum(len(z["ev"]) for z in r.values()), "作業", len(f), "ファイル", f"{time.time() - t0:.0f}秒  {KURA.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
