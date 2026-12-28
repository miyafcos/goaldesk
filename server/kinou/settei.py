"""役目と文の保存。1 回の操作は読み直しから置き換えまで同じ鍵で守る。"""
from copy import deepcopy
import json
import os
import re
import threading
import time
from pathlib import Path

import ai_shurui as AS
import ai_yobu as A
import moderu as MO
import yaku_bun as Y

O = Path(__file__).resolve().parents[1] / "data"
lock = threading.RLock()
ver = 0
YOBERU_JIDOU = (AS.CLAUDE,)
_koware = {}
_yometa = {}
_matsu = set()
MODOSE = "設定を読めなかった。1 つ前の設定に戻すか、使う設定を保存する"
DAME = "選んだ AI・モデル・effort が一覧に無い"


def junbi(ba, okuranai, dame):
    global O
    O = A.O = Path(ba)
    A.OKURANAI, A.codex_dame = okuranai, dame
    Y.junbi()
    yomu()


def _umeru(p, s):
    q = p.with_name(p.name + ".tmp")
    with q.open("w", encoding="utf-8", newline="") as f:
        f.write(s)
        f.flush()
        os.fsync(f.fileno())
    _kaeru(q, p)


def _kaeru(q, p):
    for i in range(21):
        try:
            os.replace(q, p)
            return
        except PermissionError:
            if i == 20:
                raise
            time.sleep(0.05)


def _kata(y, e):
    return (isinstance(e, (list, tuple)) and len(e) == 3 and all(isinstance(i, str) for i in e)
            and (e[0] in YOBERU_JIDOU or (e[0] == "Codex" and y not in Y.JIDOU))
            and re.fullmatch(r"[\w.-]{1,100}", e[1]) and e[2] in ["", *MO.JUN])


def _hajime(hiku=False):
    e = None
    if hiku:
        try:
            e = json.loads((O / "seirian.json").read_text(encoding="utf-8")).get("era")
        except (OSError, ValueError, AttributeError):
            pass
    return {"kata": 1, "yaku": {y: dict(era=list(e if y not in Y.JIDOU and _kata(y, e) else A.KITEI[y]),
            toki=0, han=0, bun={}, tasu={}, moto={}, mae=[]) for y in Y.YAKU}}


def _yomeru(d):
    if not isinstance(d, dict) or not isinstance(d.get("yaku"), dict) or d.get("kata", 1) != 1:
        raise ValueError
    out = _hajime()
    hen = False
    for y, x in d["yaku"].items():
        if y not in Y.YAKU or not isinstance(x, dict):
            hen = True
            continue
        a = out["yaku"][y]
        if "era" in x:
            if _kata(y, x["era"]):
                a["era"] = x["era"]
            else:
                hen = True
        for k, typ in (("han", (int,)), ("toki", (float, int))):
            z = x.get(k, 0)
            if type(z) in typ and 0 <= z < 10**17:
                a[k] = z
            else:
                hen = True
        for k in ("bun", "tasu", "moto"):
            m = x.get(k, {})
            if not isinstance(m, dict):
                hen = True
                continue
            for i, w in m.items():
                ok = (i in a["bun"] and isinstance(w, str) and re.fullmatch("[0-9a-f]{10}", w)) if k == "moto" else (
                    not Y.kensa(y, {i: w} if k == "bun" else {}, {i: w} if k == "tasu" else {}))
                if ok:
                    a[k][i] = w
                else:
                    hen = True
        l = x.get("mae", [])
        if not isinstance(l, list):
            hen = True
            continue
        for m in l[:20]:
            if (isinstance(m, dict) and type(m.get("toki")) in (int, float) and 0 <= m["toki"] < 10**12
                    and not Y.kensa(y, m.get("bun"), m.get("tasu"))):
                a["mae"].append({k: m[k] for k in ("toki", "bun", "tasu")})
            else:
                hen = True
    return out, hen


def _saido(p):
    for n in range(3):
        try:
            return p.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise
        except OSError:
            if n == 2:
                raise
            time.sleep(.05)


def yomu():
    with lock:
        p = O / "settei.json"
        try:
            text = _saido(p)
            d, hen = _yomeru(json.loads(text))
        except FileNotFoundError:
            if any(O.glob("settei.json.kowareta_*")):
                _koware[O] = None
            d, hen = _hajime(O not in _koware), False
        except OSError:
            # 一時的に開けないファイルを退避しない。次の読み直しまで上書きもしない。
            _matsu.add(O)
            return deepcopy(_yometa[O]) if O in _yometa else _hajime()
        except (ValueError, RecursionError):
            d, hen = _hajime(), None
        else:
            if not hen:
                _koware.pop(O, None)
        if hen is not False:
            st = p.stat()
            key = st.st_mtime_ns, st.st_size
            if _koware.get(O) != key:
                q = O / ("settei.json.kowareta_" + time.strftime("%Y%m%d_%H%M%S_") + str(time.time_ns()))
                if hen:
                    _umeru(q, text)
                else:
                    _kaeru(p, q)
                _koware[O] = key if hen else None
        _matsu.discard(O)
        _yometa[O] = deepcopy(d)
        return d


def _kaku(d, modoshi=False):
    global ver
    p = O / "settei.json"
    if O in _matsu:
        raise PermissionError("設定を読み直せない")
    if p.exists() and O not in _koware and not modoshi:
        _umeru(O / "settei.json.mae", p.read_text(encoding="utf-8"))
    _umeru(p, json.dumps(d, ensure_ascii=False, indent=1, allow_nan=False))
    _koware.pop(O, None)
    _yometa[O] = deepcopy(d)
    ver += 1


def _mae():
    try:
        d, hen = _yomeru(json.loads(_saido(O / "settei.json.mae")))
        return None if hen else d
    except (FileNotFoundError, ValueError, RecursionError):
        return None


def _fukkyuu():
    if O in _matsu or O not in _koware:
        return ""
    if _koware[O] is not None:
        return "ichibu"
    try:
        return "mae" if _mae() else "hajime"
    except OSError:
        # 控えを一時的に開けない場合は、初期化の判断をしない。
        return "matsu"


def mae_no_settei(k="mae"):
    with lock:
        try:
            yomu()
            if O in _matsu or O not in _koware or _koware[O] is not None:
                return {"ok": False, "w": "設定の状態が変わった。設定を開き直す"}
            d = _mae()
            if (d is not None) != (k == "mae"):
                return {"ok": False, "w": "控えの状態が変わった。設定を開き直す"}
            _kaku(d if d is not None else _hajime(), True)
            return {"ok": True}
        except OSError:
            return {"ok": False, "w": "設定を読み書きできなかった。少し待って設定を開き直す"}


def _erabu(y, x, mo):
    e = x["era"]
    ai = e[0]
    l = mo[ai]["mo"]
    a = next((r for r in l if r[0] == e[1]), None)
    if a and (not e[2] or e[2] in a[3]):
        return A.YakuEra(e, y, x["bun"], x["tasu"]), ""
    r = next((r for r in l if r[0] == mo[ai]["mo0"]), l[0])
    w = f"{MO.na(e[1])} が一覧から無くなったので、{r[1]} で動かしている"
    return A.YakuEra((ai, r[0], r[2] if r[2] in r[3] else ""), y, x["bun"], x["tasu"]), w


def era(y):
    return _erabu(y, yomu()["yaku"][y], MO.ichiran())[0]


def fukugen(y, moto):
    x = yomu()["yaku"][y]
    if _kata(y, moto):
        x["era"] = list(moto)
    return _erabu(y, x, MO.ichiran())[0]


def tadashii(y, e):
    return isinstance(y, str) and y in Y.YAKU and _kata(y, e) and MO.tadashii(*e)


def era_oku(y, e):
    if not tadashii(y, e):
        return DAME
    with lock:
        d = yomu()
        d["yaku"][y].update(era=list(e), toki=time.time())
        _kaku(d)
    return ""


def bun_oku(y, han, bun, tasu):
    if ran := Y.kensa(y, bun, tasu):
        return {"ok": False, "ran": ran, "w": "印のある欄を直す"}
    with lock:
        d = yomu()
        a = d["yaku"][y]
        if type(han) is not int or han != a["han"]:
            return {"ok": False, "k": "saki", "w": "ほかの画面で先に保存された。書いた文は残してある"}
        h = Y.hajime(y)
        b = {k: w for k, w in bun.items() if h[k] != w}
        t = {k: w for k, w in tasu.items() if w.strip()}
        moto = {k: a["moto"][k] if a["bun"].get(k) == w and k in a["moto"] else Y.shirushi(h[k]) for k, w in b.items()}
        now = time.time()
        mae = dict(toki=a["toki"] or now - .001, bun=a["bun"], tasu=a["tasu"])
        a.update(han=han+1, toki=now, bun=b, tasu=t, moto=moto, mae=[mae, *a["mae"][:19]])
        _kaku(d)
        return {"ok": True, "han": han+1}


def modosu(y, ran, han):
    with lock:
        if not isinstance(ran, str) or ran not in {**Y.hajime(y), **Y.tasu_ran(y)}:
            return {"ok": False, "w": "戻す欄を選ぶ"}
        x = yomu()["yaku"][y]
        x["bun"].pop(ran, None)
        x["tasu"].pop(ran, None)
        return bun_oku(y, han, x["bun"], x["tasu"])


def gamen(y="", mae=""):
    import task as TK
    import seiri as SR

    with lock:
        d = yomu()["yaku"]
        akenai = O in _matsu and O not in _yometa
        fukkyuu = _fukkyuu()
    mo = MO.ichiran()
    l = []
    for k, (na, itsu) in Y.YAKU.items():
        a = d[k]
        e, w = _erabu(k, a, mo)
        l.append(dict(y=k, na=na, itsu=itsu, era=list(e), kawari=w, jidou=k in Y.JIDOU,
                      ai=list(YOBERU_JIDOU) if k in Y.JIDOU else ["Claude", "Codex"],
                      naoshita=bool(a["bun"] or a["tasu"]), saigo=A.saigo(k), yasumi=A.yasumi(k, a["toki"])))
    r = dict(l=l, moderu={i: mo[i] for i in ("Claude", "Codex")},
             akenai=akenai, kowareta=bool(fukkyuu), fukkyuu=fukkyuu,
             kimari=sum(not i.get("yame") for i in TK.kimari(SR.yomu_kakunin(TK.bokan_p()))))
    if not y:
        return r
    if y not in d:
        return {"ok": False, "w": "役目を選ぶ"}
    x = d[y]
    m = next((a for a in x["mae"] if str(a["toki"]) == str(mae)), None) if mae else x
    if not m:
        return {"ok": False, "w": "その前の文はもう残っていない"}
    ran = Y.ran(y)
    for a in ran:
        k = a["k"]
        a.update(w=m["bun"].get(k, a["hajime"]), atarashii=k in x["moto"] and Y.shirushi(a["hajime"]) != x["moto"][k])
    tasu = [dict(k=k, na=n, w=m["tasu"].get(k, ""), hajime="", atarashii=False) for k, n in Y.tasu_ran(y).items()]
    r.update(y=y, ran=ran, tasu=tasu, han=x["han"], mae=[a["toki"] for a in x["mae"]])
    return r


def tamesu(kn, y, e, bun, tasu):
    import ko_hitokoto as H
    import kotoba as KO
    import teian as TE
    import tsuke as TS
    if not isinstance(y, str) or y not in Y.JIDOU or not tadashii(y, e):
        return dict(ok=False, w="自動の役目と Claude のモデルを選ぶ")
    if ran := Y.kensa(y, bun, tasu):
        return dict(ok=False, ran=ran, w="印のある欄を直す")
    if kn.okuranai or A.OKURANAI:
        return dict(ok=False, w="検査用なので、AI には聞いていない")
    a = A.YakuEra(e, y, bun, tasu)
    a.tameshi = {}
    start = time.monotonic()
    l = []
    if y == "hitokoto":
        z = [("報告 1", "案内文の誤字を 2 か所直しました。"),
             ("報告 2", "予定表を更新し、来週の打ち合わせを追加しました。"),
             ("報告 3", "写真を 4 枚選びました。表紙は確認待ちです。")]
        r = H.kiku1(z, a)
        l = [[i, r.get(i, "使える答えなし"), ""] for i, _ in z]
    else:
        h, _, rep = kn._zairyou()
        kai = sorted(h["kaiwa"], key=lambda s: s["b"], reverse=True)
        if y == "goruan":
            z = [TE.zairyou(s, rep) for s in [s for s in kai if rep.get(s["id"])][:3]]
            if not z:
                return dict(ok=False, w="報告のある会話がまだ無い")
            g, goals = TE.goals_bun(h)
            r = TE.kiku(z, goals, a)
            for s in z:
                an = r.get(s["id"], {}).get("l")
                for x in an[:3] if isinstance(an, list) else []:
                    if isinstance(x, dict):
                        n = "単発" if x.get("k") == "tanpatsu" else g.get(str(x.get("g"))) or x.get("n")
                        if n:
                            l.append([s["dai"], n, x.get("r") or ""])
        else:
            gs = {g["id"] for g in h["ki"]["goals"]}
            for s in kai:
                w = next((x[1] for x in s["say"] if x[1]), "")
                if s["g"] in gs and w:
                    na, ow, ts = TS._goal(s["g"])
                    if not ts:
                        continue
                    x = TS.erabu(na, ow, ts, {"1": w}, a).get("1")
                    if x:
                        n = "、".join(t["n"] for t in ts if t["id"] in x.get("t", []))
                        l.append([s["t"], n or x.get("n") or "付けない", ""])
                    break
            else:
                return dict(ok=False, w="タスクがあるゴールの会話がまだ無い")
    k = a.tameshi.get("k", "yomenai")
    if k != "ok" or not l:
        return dict(ok=False, w=A.KOTAE[k if k != "ok" else "yomenai"].format(ai=e[0]))
    def anzen(w):
        return Y.MAIL.sub("…", KO.fuseru(KO.himitsu(str(w))))[:180]
    return dict(ok=True, l=[[anzen(w) for w in t] for t in l], byou=round(time.monotonic()-start, 1))
