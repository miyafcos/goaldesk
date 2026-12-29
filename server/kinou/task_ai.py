"""ゴールをタスクに分けるのと、開いているセッションの整理の案。どちらも、画面のボタンを押したときだけ AI に聞く。案を作るだけで、セッションにもファイルにも触らない。

  wakeru      1 つのゴールを、会話を読んでタスクに分ける。終わったら、会話が書いたファイルをタスクに当てる
  sesshon     開いているセッション全部を見て、1 本にする・分ける・直す順番を決めるなどの案を作る。頼むのは gosei.py (ゴールの案と一緒に作る)
  ichinichi   何度も頼んでいる事 (bot の画面の材料) と、ゴールの分野。1 日に 1 回まで聞き直す

AI・モデル・effort は、画面で最後に選んだ物を使う。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
import ai_shurui as AS
from typing import Any

import ai_yobu as AY
import gowiki as GW
import yaku_bun as YB
import kiku as K
import kotoba as KO
import seiri as SR
import task as TK

HERE = Path(__file__).resolve().parent
Zai = tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]      # 最初の読み込みの答え・開いているセッション・会話 → 報告
SHIRUSHI = re.compile(r"⟦([0-9a-f]{10})\|([^⟧]*)⟧")
JOUTAI = {"ugo": "動いている", "mon": "持ち主に質問を出している", "hou": "報告を出して返事を待っている", "mat": "裏の処理を待っている", "tome": "止めた", "kire": "枠切れ"}
KAIWA_N = 26                                       # 1 つのゴールで AI に読ませる会話の数。古い分は、前の分け方で伝わる
HAZUSU = re.compile(r"/memory/|/\.claude(?:-codex/config)?/|/_backup|/_archive|/node_modules/|/data/|_mae\d*\.|/hikae|/_hikae|\.tmp|/kensa_|/tameshi", re.I)
JI = "普通の日本語で、短く書く。「係」「役」「見張り」「道具」を使わない。「対応」「関連」「効率化」のような中身の無い言葉を使わない。AI のセッションは「セッション」と呼ぶ"

WAKE = """あなたは、AI に任せた仕事を整理する母艦。1 つのゴール (達成したい状態) を、そこへ着くためのタスクに分ける。読む人は、このゴールの持ち主 1 人。何本もの AI のセッションに頼んでいて、全体が見えなくなっている。
分け方:
- いちばん上は 3〜7 個。漏れなく、重ならないように分ける。軸を 1 つに決めて混ぜない (例: 画面の場所ごと、教科ごと、工程ごと)
- 1 つのタスクは「何ができたら終わりか」を 1 文で言える大きさ。大きい物だけ、下に 2〜6 個の小さいタスクを置く。2 段まで
- 会話で実際に頼まれた事だけを書く。頼まれていない事を足さない。もう済んだ物も、済んだ物として書く
- 名前は 20 字以内の普通の日本語。「〜の対応」「〜関連」のような中身の無い名前にしない
- すべての会話を、どれかのタスクに付ける。2 つのタスクをまたぐ会話は両方に付ける
状態 st:
- done 済んだ (会話の中で終わったと分かる物だけ) / ugo セッションが動いている / you 持ち主の答え・確認を待っている / aite ほかの人を待っている / tomari 途中で止まっている / mada まだ始まっていない
答えは JSON だけ:
{"jiku":"分けた軸 (12 字以内)","owari":"このゴールが済んだと言える条件 (40 字以内)","tasks":[{"id":"t1","oya":"","n":"名前","st":"","ka":["会話の番号"],"mono":["成果物の番号"],"w":"いまの様子か、できた物 (34 字以内)","owari":"終わりの条件 (28 字以内)","who":"aite のときの相手"}]}
oya は、上のタスクの id。いちばん上なら空。mono は、会話に出てくる成果物の番号 (10 桁の英数字) から、そのタスクの成果を 3 個まで。"""

MONO = """AI のセッションが書いたファイルを、どのタスクの成果かに分ける。
- 答えは JSON のオブジェクトだけ。{"タスクの番号":["ファイルの番号",…]}。1 つのタスクに 4 個まで。人が開いて見る物 (HTML・Word・PDF・表・図・資料) を先に、次に本体のコードを入れる
- 作業の途中のメモ・検査用のスクリプト・控えは入れない
- そのタスクの担当の会話が書いたファイルだけを当てる。名前と場所から、そのタスクの物だと言える物だけを入れる。言えない物は、どこにも入れない
- 当たる物の無いタスクは、答えに書かない"""

SEIRI = f"""持ち主 1 人が、何本もの AI のセッションを同時に動かしている。その全部を見て、重なっている所・待っている所を片付ける案を出す。案を出すだけで、持ち主が押した物だけが動く。
案の種類 k は 6 つだけ。1 つの案は、必ずどれか 1 つに当たる。
- matome: 2 本以上のセッションが、同じ物を作っているか、同じ相手に同じ話をしている → 1 本にする
- wake: 1 本のセッションが、終わりの条件の違う仕事をいくつも抱えている → 分ける
- yuzuru: 別々の仕事だが、同じファイルを書き換えている → 1 本にはせず、どのセッションから直すかの順番を決める
- kime: 持ち主への質問や報告が、別々のセッションから何本も来ていて、中身が近い → 続けて答える
- tojiru: 頼んだ事が済んでいるか、もう要らない → 閉じる
- hajime: 下の「始めてよいタスク」のどれか → 始める。tid にそのタスクの番号を入れる。ほかのタスクは、持ち主の返事や人を待っているので始めない
守る事:
- yuzuru の ato は、先に直す物から並べる。順番の数字は画面が付けるので、名前に書かない
- kime と tojiru の riyu は、画面でセッションごとの行に載せる。対象のセッション 1 本につき 1 つ、「番号: 理由」と書く。理由は、kime なら聞かれている事、tojiru なら閉じてよい訳。2 本以上に当たる事実は、番号を付けずに書く
- n は、それだけ読めば、どの仕事の何をするのかが分かる文にする。対象の仕事の名前と、する事を必ず書く (例: 「LP のセッション 3 本を 1 本にする」「料金表のファイルを直す順番を決める」「発注書の質問 2 つに続けて答える」)。「まとめる」「順番を決める」だけの文にしない。matome の n には「セッション」を必ず入れる (画面やファイルを 1 つにする話と読まれる)
- 根拠は、下に書いてある事実だけ。数とファイル名を入れる。推測は書かない。ファイルの重なりは、この一覧にある物だけを使い、「◯本が書いている」と本数で書く
- セッションの番号は、下に出てくる物だけを、そのまま書く。文の中で「席」とは書かず「セッション」と書く
- 効き目の大きい物から並べる。同じセッションを 3 つ以上の案に入れない。確かでない物は出さない
- matome・wake・yuzuru・hajime には、それを進める新しいセッションを 1 本だけ付ける (shin)。順番に進む仕事を何本にも分けない。kime と tojiru は、画面のボタンだけで済むので shin を null にする
- shin の yaku・dasu・owari は、持ち主に 1 つ聞いて止まる所までの事だけを書き、互いに食い違わせない。matome は、対象のセッションの残りを 1 枚にまとめて、1 本にしてよいか聞く。wake は、仕事ごとの引き継ぎを書いて、この分け方でよいか聞く。yuzuru は、直す所を比べて順番を確かめ、それぞれのセッションに送る文を書いて、この順でよいか聞く (yaku と dasu では「セッションに送る文」と書く)
- shin.shiji は、そのまま新しいセッションに渡せる指示の全文。何を読むか・何をファイルに書くか・どこで止まって持ち主に聞くかを書く。ほかのセッションを止める・閉じる・ファイルを消す・外に送る事は、させない。最後に「この内容で 1 本にしてよいか」のように、持ち主に 1 つだけ聞いて終わる
- {JI}。「bot」「使い捨て」「母艦」という言葉を、どの欄にも書かない
答えは JSON だけ。an の 1 件は (tid は hajime だけ)
{{"kotae":"","kesu":[],"an":[{{"k":"","tid":"","n":"案 (30 字以内)","g":"主なゴールの番号","ka":["対象のセッションの番号"],"mae":"いま起きている事 (50 字以内)","riyu":["根拠の事実 (36 字以内)"],"ato":[{{"n":"そのあとのセッションの名前 (18 字以内)","ka":["元のセッションの番号"],"yaku":"受け持つ事 (28 字以内)"}}],"toku":"持ち主が楽になる事 (30 字以内)","shin":{{"n":"新しいセッションの名前 (20 字以内。する事を書く。例: LP の引き継ぎを 1 枚にまとめる)","yaku":"する事 (36 字以内)","yomu":["読む物"],"dasu":"できる物 (24 字以内)","owari":"終わりの条件 (30 字以内)","shiji":"指示の全文 (250〜500 字)"}}}}]}}"""
S_ZENTAI = """指示は無い。全部を見直して、案を 5〜8 個作り直す。kesu は空にする。
kotae は、見つけた事を、数を入れて 40 字以内で書く (例: 「同じファイルを直しているセッションが 3 組ある」)。「3 本」とだけ書かず「セッション 3 本」と書く。案が無ければ「重なっているセッションは無い」と書く"""
S_SHIJI = """持ち主の指示が、いちばん優先。
- 指示に書かれた事だけを案にする。頼まれていない案を足さない。ゴールの名前やゴールどうしをまとめる話は、別に案を作っているので、書かない
- 「ここら辺」「これ」は、画面で選んでいるセッションを指す
- 前の案を直すときは、直したあとの案を新しく書き、直す前の案の番号を kesu に入れる。指示で要らなくなった前の案も kesu に入れる。指示に関係の無い前の案は、そのまま残るので、何も書かない
- セッションの事が指示に無ければ、an も kesu も空にして、kotae も空にする
kotae は、持ち主への返事。何をどうしたかを、数を入れて 40 字以内で書く。まだ動かしていないので「まとめた」「始めた」と書かない"""

KURI = f"""あなたは母艦。持ち主が AI に出した指示の一覧を読み、何度も同じ事を頼んでいる物を見つけて、常に動く bot の候補にする。
- 同じ種類の頼みが 3 回以上、別の日か別のセッションに出ている物だけ。1 つの仕事の中の続きの指示 (直して・進めて) は数えない
- 頼む文がほぼ決まっていて、きっかけ (時刻・届いた物・終わった事) を書ける物を選ぶ。毎回中身を考えないといけない物は選ばない
- 多くても 5 つ。無理に出さない。役目が重ならないように、近い物は 1 つにまとめる
- いまある bot と重なる物は kasanaru にその名前を書く
- 送信・公開・削除は、bot にさせない。下書きと案までにする
{JI}
答えは JSON の配列だけ。1 件は
{{"n":"bot の名前 (12 字以内。「係」「役」「見張り」を使わず、「◯◯ bot」と書く)","yaku":"する事 (36 字以内)","rei":["指示の番号 (m で始まる。当たる物を全部)"],"kikkake":"動くきっかけ (24 字以内)","yomu":["読む物"],"dasu":"できる物 (24 字以内)","owari":"1 回ごとの終わりの条件 (30 字以内)","yametoki":"要らなくなったと分かる条件 (30 字以内)","kasanaru":"","g":"結び付くゴールの番号。無ければ空","r":"いま困っている事 (40 字以内)"}}"""

BUNYA = """1 人の持ち主が AI に任せているゴールの一覧。左の欄に階層で並べるために、分野に分ける。
守ること:
- 分野は 6〜8 個。どのゴールも必ず 1 つだけに入る。「その他」は作らない。分ける軸を 1 つにそろえる (だれに何を届ける仕事か)
- 分野の名前は 8 字以内。普通の言葉で、見ただけで何が入るか分かる。「道具」は使わない
- 小分け (ko): 1 つの分野に 9 個以上入るときだけ、取引先か製品の名前で小分けする。要らなければ空
答えは JSON だけ: {"bunya":[{"n":"分野の名前","l":[{"g":"ゴールの番号","ko":""}]}]}"""


HETTA: dict[str, int] = {}                                      # 半分より減る答えを断ったゴール → そのときのタスクの数


def kaita_yomu(ids: set[str], *hiki: str) -> dict[str, dict[str, list[Any]]]:
    """会話が書いたファイル。読めなくても、分けるのは続ける"""
    if not ids:
        return {}
    try:
        _, o, _ = K._hashiru([sys.executable, "-X", "utf8", str(HERE / "kaita.py"), *hiki], json.dumps(sorted(ids)), 300)      # 時間切れのとき、中で分けた 4 つのプロセスまで止める
        return json.loads(o)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print("書いたファイルを数えられなかった", repr(e)[:300], flush=True)
        return {}


def hiru(w: str, n: int) -> str:
    return re.sub(r"\s+", " ", SHIRUSHI.sub(r"\2", w))[:n]


def hm_(h: dict[str, Any]) -> Callable[[float], str]:
    return lambda m: time.strftime("%m/%d %H:%M", time.localtime(h["base"] + m * 60))


def _kaiwa(h: dict[str, Any], rep: dict[str, Any], s: dict[str, Any], z: dict[str, Any] | None) -> str:
    """会話 1 つを、AI に読ませる短い文にする"""
    hm, say = hm_(h), [x for x in s["say"] if x[1]]
    l = [f"### 会話 {s['id']}「{s['t'][:44]}」 {s['ai']} {hm(s['a'])}〜{hm(s['b'])} いま: {JOUTAI.get(z['st'], z['st']) if z else '閉じた'}{' / ' + str(z.get('w') or '')[:80] if z else ''}"]
    l += [f"- {hm(x[0])} 指示: {hiru(x[1], 190)}" for x in (say if len(say) <= 9 else [*say[:3], *say[-6:]])]
    l += [f"- {hm(x[0])} 報告: " + re.sub(r"\s+", " ", SHIRUSHI.sub(r"[\1 \2]", x[1]))[:520] for x in (rep.get(s["id"]) or [])[-3:]]
    return "\n".join(l)


def _mae(d: dict[str, Any] | None) -> str:
    """前の分け方。番号を引き継がせ、本人が直した所を伝える"""
    if not d or not d["tasks"]:
        return ""
    na = {"n": "名前", "owari": "終わりの条件", "st": "状態", "who": "相手"}
    l = [f"- {t['id']}{' (上 ' + t['oya'] + ')' if t['oya'] else ''} {t['n']} [{t['st']}] 担当 {'、'.join(t['ka']) or 'なし'} / {t['w']} / 終わりの条件 {t['owari']}" + (f" ＊持ち主が決めた: {'、'.join(na[k] for k in t['te'])}" if t.get("te") else "") for t in d["tasks"]]
    return "\n\n前に分けた結果。これを、いまの会話に合わせて直す:\n- 同じタスクは、前の id をそのまま使う。新しく足す物だけ n1, n2 … の id にする\n- 「持ち主が決めた」と書いてある所は変えない\n- 済んだタスクも、済んだ物として残す。会話で要らないと決まった物と、二重になった物だけを外す\n" + "\n".join(l) + (f"\n持ち主が消したので、もう出さない物: {'、'.join(x['n'] for x in d['kesu'])}" if d.get("kesu") else "")


def _era(era: K.Era) -> K.Era:
    """ファイルを当てるのは軽い仕事なので、effort を下げる"""
    return (era.kaeru("medium") if isinstance(era, AY.YakuEra) else (*era[:2], "medium")) if era[2] in ("high", "xhigh", "max") else era


def wakeru(z: Zai, g: str, era: K.Era, iu: str = "") -> None:
    h, seki, rep = z
    go = next(x for x in h["ki"]["goals"] if x["id"] == g)
    ima, now = {x["id"]: x for x in seki}, (h["now"] - h["base"]) / 60
    ka = sorted((s for s in h["kaiwa"] if g in (s["g"], *(s.get("gs") or []))), key=lambda s: s["b"])
    if not ka:
        raise RuntimeError("このゴールには、まだ会話が無い")
    l = [s for s in ka if s["b"] > now - 14 * 1440 or s["id"] in ima][-KAIWA_N:] or ka[-KAIWA_N:]
    moto = [i for i, *_ in go.get("moto") or []]
    a = SR.yomu_kakunin(TK.task_p())
    if any((a.get(i) or {}).get("tasks") and i not in ((a.get(g) or {}).get("sui") or []) for i in moto):
        TK.goru(g, lambda d: TK.toriire(d, a, moto))
    mae = SR.yomu_kakunin(TK.task_p()).get(g)
    mo = [f"{k} {x['name']} ({x['st']})" for k, x in h["ki"]["items"].items() if x.get("g") == g]
    q = f"\n\nゴール: {go['name']}\n期日: {go.get('due') or 'なし'}\nまえに書いた成果物: {'、'.join(mo) or 'なし'}{_mae(mae)}{f'{chr(10) * 2}持ち主の指示。分け方・数・名前は、これに合わせる (上の決まりより優先): {iu}' if iu else ''}{GW.tanomi(g, l)}\n\n会話 {len(l)} 件:\n" + "\n\n".join(_kaiwa(h, rep, s, ima.get(s["id"])) for s in l)
    r = AY.kiku(3, era, lambda e: YB.bun("task_ai.WAKE", e) + q, 600,
                lambda a: isinstance(a, dict) and isinstance(a.get("tasks"), list)
                and any(isinstance(x, dict) and str(x.get("n") or "").strip() for x in a["tasks"]))
    ts = r.get("tasks") if isinstance(r, dict) else None
    n = sum(isinstance(x, dict) and bool(str(x.get("n") or "").strip()) for x in ts) if isinstance(ts, list) else 0
    if not n:
        raise RuntimeError("AI の答えを読めなかった。もう一度押すと、聞き直す")
    kiita = {t["id"] for t in (mae or {}).get("tasks") or []}
    if len(kiita) >= 6 and n < len(kiita) / 2 and HETTA.pop(g, 0) != len(kiita):      # 半分より減る答えは、読み違いのことが多い。1 回目は前の分け方を残し、続けて同じように減ったら、まとめ直したと見て受ける
        HETTA[g] = len(kiita)
        raise RuntimeError(f"AI の答えだと、タスクが {len(kiita)} 個から {n} 個に減る。前の分け方を残した。もう一度押して、また減ったときは、その分け方にする")
    HETTA.pop(g, None)
    aru, ugoita = {s["id"] for s in ka}, {s["id"]: h["base"] + s["b"] * 60 for s in ka}

    def ireru(d: dict[str, Any]) -> str:                       # 聞いている間に画面で直した物も守るので、いまの中身に重ねる
        x = TK.awaseru(d, r, aru, ugoita, round(h["now"]), kiita)
        TK.hikaeru(g, d)
        d.clear()
        d.update(x)
        return f"{len(x['tasks'])} のタスクに分けた"
    x = TK.goru(g, ireru)
    try:
        GW.uketoru(g, r.get("wiki"), l)
    except Exception as e:  # noqa: BLE001  分けるのは済んでいる。前提が前のまま残るだけ
        print("前提を残せなかった", g, repr(e)[:300], flush=True)
    with TK.JOU:
        TK.OWATTA[g] = x["r"]
    try:
        ateru(g, era, int(x["r"]))
    except Exception as e:  # noqa: BLE001  分けるのは済んでいる。作った物が付かないだけ
        print("作った物を当てられなかった", g, repr(e)[:300], flush=True)


def ateru(g: str, era: K.Era, wake_b: int = 0) -> None:
    """担当の会話がこの 3 日に書いたファイルを、どのタスクの物かに分ける。言えない物は、どこにも入れない"""
    ts = (SR.yomu_kakunin(TK.task_p()).get(g) or {"tasks": []})["tasks"]
    ha = [t for t in ts if t["ka"] and not any(y["oya"] == t["id"] for y in ts)]
    ka = kaita_yomu({k for t in ha for k in t["ka"]})
    f: dict[str, tuple[str, str]] = {}
    l = []
    for k, x in ka.items():
        m = sorted(((n[1], n[2], p) for p, n in x.items() if not HAZUSU.search(p) and KO.fid(p) and Path(p).is_file()), key=lambda y: (-y[0], y[1]))[:45]
        l += [f"## 会話 {k} が書いたファイル"] if m else []
        for c, _, p in sorted(m, key=lambda y: y[1], reverse=True):
            f[b := f"f{len(f)}"] = (k, p)
            l.append(f"{b} {p.split('/_work/')[-1]} ({c} 回)")
    if not f:
        return
    r = AY.kiku(4, _era(era), lambda e: f"{YB.bun('task_ai.MONO', e)}\n\n# タスク\n" + "\n".join(f"- {t['id']} {t['n']} / {t['w']} / 終わりの条件: {t['owari']} / 担当の会話: {'、'.join(t['ka'])}" for t in ha) + "\n\n" + "\n".join(l),
                300, lambda a: isinstance(a, dict))
    if not isinstance(r, dict):
        return

    def ireru(d: dict[str, Any]) -> None:
        for t in d["tasks"]:
            y = r.get(t["id"])
            n = [f[b][1] for b in (y if isinstance(y, list) else []) if isinstance(b, str) and b in f and f[b][0] in t["ka"]][:4]
            if n:
                y = {KO.fid(p): Path(p).name for p in n}
                d.setdefault("basho", {}).update({KO.fid(p): p for p in n})
                t["kaita"] = ([[i, w] for i, w in y.items()] + [x for x in t.get("kaita") or [] if x[0] not in y])[:8]
    with TK.JOU:
        a = SR.yomu_kakunin(TK.task_p())
        if g in a:
            ireru(a[g])
            for x in TK.RIREKI:                                # 当てている間に画面で直した物を「元に戻す」と戻る中身にも、当てる
                if wake_b and x["g"] == g and x["mae"] and x["r"] > wake_b:
                    ireru(x["mae"])
            TK.nokosu(TK.task_p(), a)


# ---------- 開いているセッションの案 ----------
def _seki(h: dict[str, Any], seki: list[dict[str, Any]], rep: dict[str, Any], gn: dict[str, str]) -> str:
    hm, s, l = hm_(h), {x["id"]: x for x in h["kaiwa"]}, []
    for z in seki:
        x = s.get(z["id"]) or {}
        say = [y for y in x.get("say", []) if y[1]]
        g = z.get("g") or x.get("g") or ""
        l.append(f"## {z['id']}「{z['t'][:46]}」 {z['ai']} {z['mo']} {z['ef']} / ゴール {g} {gn.get(g, '未定')} / {JOUTAI.get(z['st'], z['st'])}: {str(z.get('w') or '')[:60]}")
        l += [f"- 指示 {hm(y[0])} {hiru(y[1], 170)}" for y in (say if len(say) <= 6 else [*say[:2], *say[-4:]])]
        l += [f"- 直近の報告 {hm(y[0])} {hiru(y[1], 420)}" for y in (rep.get(z["id"]) or [])[-1:]]
        if t := z.get("toi"):
            l.append(f"- いま出している質問 {hiru(json.dumps(t, ensure_ascii=False), 400)}")
    return "\n".join(l)


def _teian(x: dict[str, Any], ima: set[str], gn: dict[str, str], haji: dict[str, Any]) -> bool:
    """案 1 件を整える。使えない物は False"""
    if x.get("k") not in ("matome", "wake", "yuzuru", "kime", "tojiru", "hajime") or not str(x.get("n") or "").strip():
        return False
    x["ka"] = [k for k in x.get("ka") or [] if k in ima]
    x["ato"] = [{"n": str(a.get("n") or ""), "ka": [k for k in a.get("ka") or [] if k in ima], "yaku": str(a.get("yaku") or "")} for a in x.get("ato") or [] if isinstance(a, dict)]
    ri, b = x.get("riyu") or [], x.pop("shin", None)
    x["riyu"] = [str(y) for y in ri] if isinstance(ri, list) else [str(ri)]
    x["g"] = x["g"] if isinstance(x.get("g"), str) and x["g"] in gn else ""
    if x["k"] != "hajime":
        x.pop("tid", None)
    # bot = 押すと始まる新しいセッション。名前と指示を持つ
    x["bot"] = {**{k: str(b.get(k) or "") for k in ("n", "yaku", "dasu", "owari", "shiji")}, "yomu": [str(y) for y in b["yomu"]] if isinstance(b.get("yomu"), list) else []} if isinstance(b, dict) and b.get("shiji") else None
    # 始める案は、タスクの一覧にある物だけ。始めるセッションの無い、まとめる・分けるは出さない (押す物が無くなる)
    return bool((x.get("tid") in haji if x["k"] == "hajime" else x["ka"]) and (x["bot"] or x["k"] in ("kime", "tojiru")))


def sid(x: dict[str, Any]) -> str:
    """セッションの案の番号。画面 (bokan.js の teiId) と同じ作り方"""
    return re.sub(r"[\"'`<>&\\]", "_", ".".join([x["k"], *sorted(x.get("ka") or []), (x.get("tid") or "") if x.get("bot") else ""]))


def seiri(z: Zai, bu: dict[str, Any], sa: dict[str, Any], era: K.Era, x: dict[str, Any], mae: list[dict[str, Any]]) -> dict[str, Any] | None:
    """案を聞く。x = 画面からの指示、mae = いま出ている案。{kotae, kesu 要らなくなった案, an}"""
    h, seki, rep = z
    gn, ima = {g["id"]: g["name"] for g in h["ki"]["goals"]}, {y["id"] for y in seki}
    kasa = [f"- {'/'.join(p.split('/')[-2:])}: {'、'.join(f'{k} {n} 回' for k, n in y.items())}" for p, y in sorted(sa.items(), key=lambda y: -len(y[1])) if not re.search(r"/_backup/|_README|/tameshi/", p)][:40]
    bu = {g: b for g, b in bu.items() if g in gn and any(k in ima for y in b["tasks"] for k in y["ka"])}
    haji = {f"{g}/{y['id']}": y for g, b in bu.items() for y in b["tasks"] if y["st"] in ("tomari", "mada") and not any(k in ima for k in y["ka"]) and not any(w["oya"] == y["id"] for w in b["tasks"])}
    maru = {"you": "持ち主の返事待ち", "aite": "人を待っている", "tomari": "止まっている", "mada": "これから", "ugo": "進めている"}
    ta = [f"### {g} {gn[g]} (済む条件: {b['owari']})\n" + "\n".join(f"- {y['n']} [{maru[y['st']]}] {'、'.join(k for k in y['ka'] if k in ima) or '持っているセッションなし'} {y['w']}" for y in b["tasks"] if y["st"] != "done") for g, b in bu.items()]
    q = [SEIRI, S_SHIJI if x["w"] else S_ZENTAI, f"\nいま: {hm_(h)((h['now'] - h['base']) / 60)}", f"\n# 開いているセッション {len(seki)} 本\n{_seki(h, seki, rep, gn)}",
         "\n# 今日、2 本以上のセッションが書いたファイル (書いた操作の回数。拾えていない分があり、少なめに出る)\n" + "\n".join(kasa), "\n# ゴールのタスク (済んだ物を除く)\n" + "\n".join(ta), "\n# 始めてよいタスク\n" + "\n".join(f"- {k} {y['n']} (終わりの条件: {y['owari']})" for k, y in haji.items())]
    if x["w"]:
        eranda = [*(f"- セッション {i}" for i in x["sel"]["s"] if i in ima), *(f"- ゴール {g}「{gn[g]}」" for g in x["sel"]["g"] if g in gn), *(f"- 前の案 p{n}" for n, y in enumerate(mae, 1) if sid(y) in x["sel"]["san"])]
        q += ["\n# 前の案 (まだ動かしていない)\n" + ("\n".join(f"- p{n}: {y['n']} ({y['k']}・対象 {'、'.join(y['ka']) or y.get('tid')}) {y['mae']}" for n, y in enumerate(mae, 1)) or "なし"), "\n# 画面で選んでいる物\n" + ("\n".join(eranda) or "なし"), f"\n# 持ち主の指示\n{x['w']}"]
    r = AY.kiku(5, era, lambda e: "\n".join([YB.bun("task_ai.SEIRI", e), *q[1:]]), 900,
                lambda a: isinstance(a, dict) and isinstance(a.get("an"), list))
    if not isinstance(r, dict) or not isinstance(r.get("an"), list):
        return None
    ok = []
    for y in r["an"]:
        try:                                                   # 1 件の形が違っても、ほかは使う
            if _teian(y, ima, gn, haji):
                ok.append(y)
        except (TypeError, AttributeError, KeyError) as e:
            print("セッションの案の 1 件を使えなかった", repr(e), file=sys.stderr)
    kesu = [sid(mae[int(k[1:]) - 1]) for k in r.get("kesu") or [] if re.fullmatch(r"p\d+", str(k)) and 0 < int(k[1:]) <= len(mae)]
    return {"kotae": str(r.get("kotae") or "").strip()[:200], "kesu": kesu, "an": ok}


def kasanari(seki: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """今日、2 本以上のセッションが書いたファイル"""
    fa: dict[str, dict[str, int]] = defaultdict(dict)
    for i, x in kaita_yomu({s["id"] for s in seki if AS.claude_gata(s["ai"])}, "kyou").items():
        for p, n in x.items():
            if n[0] and not re.search(r"/memory/|/\.claude(?:-codex/config)?/", p):
                fa[p][i] = n[0]
    return {p: x for p, x in fa.items() if len(x) > 1}


def sesshon(z: Zai, era: K.Era, x: dict[str, Any]) -> str:
    """開いているセッションの案を作って残す。x = 画面からの指示 (gosei.py の 1 件。指示が空なら全部を作り直す)。返すのは、持ち主への返事"""
    bu, b, now = SR.yomu_kakunin(TK.task_p()), SR.yomu_kakunin(TK.bokan_p()), round(time.time())
    furui = now - int(b.get("sawattat") or 0) > (21600 if x["w"] else 3600)      # 書いたファイルを数えるのは、混んでいる PC だと 1 分より長くかかる。少し前に数えた物があれば、それを使う
    sa = kasanari(z[1]) if furui else b.get("sawatta") or {}
    nai = {*(b.get("sute") or []), *(y.get("an") for y in b.get("bot") or [])}
    r = seiri(z, bu, sa, era, x, [y for y in b.get("seiri") or [] if sid(y) not in nai])
    if r is None:
        raise RuntimeError("AI の答えを読めなかった。もう一度送ると、聞き直す")
    an = [{**y, "iu": x["i"]} for y in r["an"]]
    shin = {sid(y) for y in an}

    def ireru(b: dict[str, Any]) -> None:
        if x["w"]:                                             # 指示で作った案は、前に見送った物と同じ中身でも出す
            b.update(seiri=[*an, *(y for y in b.get("seiri") or [] if sid(y) not in shin | set(r["kesu"]))], sute=[i for i in b.get("sute") or [] if i not in shin])
        else:
            b.update(seiri=an, t=now)
        if furui:
            b.update(sawatta=sa, sawattat=now)
    TK.bokan(ireru)
    return r["kotae"]


def kurikaeshi(z: Zai, era: K.Era) -> list[dict[str, Any]] | None:
    h = z[0]
    now, hm = (h["now"] - h["base"]) / 60, hm_(h)
    l = sorted(((y[0], x["id"], x["g"], hiru(y[1], 90)) for x in h["kaiwa"] for y in x["say"] if y[1] and y[0] > now - 7 * 1440 and len(y[1]) > 5 and not x["t"].startswith("試し")), key=lambda y: y[0])
    r = AY.kiku(6, era, lambda e: f"{YB.bun('task_ai.KURI', e)}\n\nゴール: " + "、".join(f"{g['id']}={g['name']}" for g in h["ki"]["goals"] if not g.get("toji"))[:6000] + f"\n\n指示 {len(l)} 件 (番号 | 時刻 | ゴール | 文の頭):\n" + "\n".join(f"m{n} | {hm(a)} | {g} | {w}" for n, (a, _, g, w) in enumerate(l)),
                900, lambda a: isinstance(a, list))
    if not isinstance(r, list):
        return None
    out = []
    for x in r:
        m = [l[int(k[1:])] for k in dict.fromkeys(x.get("rei") or []) if re.fullmatch(r"m\d+", str(k)) and int(k[1:]) < len(l)]
        y = {**{k: str(x.get(k) or "") for k in ("n", "yaku", "kikkake", "dasu", "owari", "yametoki", "kasanaru", "g", "r")}, "yomu": [str(w) for w in x.get("yomu") or []], "rei": [{"t": a, "s": s, "w": w} for a, s, _, w in m], "kai": len(m), "seki": len({s for _, s, *_ in m})}
        if y["n"] and len(m) >= 3:
            out.append(y)
    return out


def bunya(z: Zai, bu: dict[str, Any], mae: dict[str, Any], era: K.Era) -> dict[str, Any] | None:
    """開いているゴールを分野に分ける"""
    h = z[0]
    ima, gs = (h["now"] - h["base"]) / 60, [g for g in h["ki"]["goals"] if not g.get("toji")]
    ts, kazu = {g["id"]: 0.0 for g in gs}, dict.fromkeys((g["id"] for g in gs), 0)
    for s in h["kaiwa"]:
        for g in {s["g"], *(s.get("gs") or [])} & set(ts):
            ts[g], kazu[g] = max(ts[g], s["b"]), kazu[g] + 1
    gyou = []
    for g in gs:
        i, t = g["id"], (bu.get(g["id"]) or {}).get("tasks", [])
        gyou.append(f"{i} | {g['name']} | {g.get('due') or 'なし'} | 会話 {kazu[i]} | {f'{(ima - ts[i]) / 1440:.0f} 日前' if ts[i] else '動いた会話なし'} | {'残りのタスク ' + str(sum(x['st'] != 'done' for x in t)) if t else '残りのタスクは未調査'}")
    mb = [y["n"] for y in mae.get("bunya") or []]
    r = AY.kiku(7, era, lambda e: YB.bun('task_ai.BUNYA', e) + (f"\n前に使った分野の名前: {'、'.join(mb)}。合う物はこの名前のまま使い、要る所だけを変える" if mb else "") + "\n\n番号 | 名前 | 期日 | 会話 | 最後に動いた日 | 残り\n" + "\n".join(gyou),
                600, lambda a: isinstance(a, dict) and isinstance(a.get("bunya"), list) and a["bunya"])
    if not isinstance(r, dict) or not r.get("bunya"):
        return None
    mita: set[str] = set()
    bs = []
    for y in r["bunya"]:
        l = [{"g": x["g"], "ko": str(x.get("ko") or "")[:16]} for x in y.get("l") or [] if x.get("g") in ts and x["g"] not in mita and not mita.add(x["g"])]      # type: ignore[func-returns-value]
        if l:
            bs.append({"n": str(y.get("n") or "")[:12], "l": l})
    return {"bunya": bs}


HITOTSU = threading.Lock()


def ichinichi(z: Zai, era: K.Era) -> None:
    """何度も頼んでいる事と、ゴールの分野。前に聞いてから 1 日たっていれば、裏で聞き直す。整理の案ができるのを待たせない"""
    b, now, gs = SR.yomu_kakunin(TK.bokan_p()), round(time.time()), [g["id"] for g in z[0]["ki"]["goals"] if not g.get("toji")]
    sumi = {x["g"] for y in b.get("bunya") or [] for x in y["l"]} | set(b.get("bunyag") or [])      # bunyag = 前に聞いたゴール。AI が分野に入れなかった物も、毎回は聞き直さない
    furui = lambda k: now - int(b.get(k) or 0) > 86400

    def yaru() -> None:
        with HITOTSU:
            for f, iru in ((lambda: {"kuri": kurikaeshi(z, AY.era("botan")), "kurit": now}, furui("kurit")), (lambda: {**(bunya(z, SR.yomu_kakunin(TK.task_p()), b, AY.era("seiri")) or {"bunya": None}), "bunyat": now, "bunyag": gs}, furui("bunyat") or bool(set(gs) - sumi))):
                try:
                    if iru and None not in (r := f()).values():
                        TK.bokan(lambda b, r=r: b.update(r))
                except Exception as e:  # noqa: BLE001  片方がだめでも、もう片方は使う
                    print("何度も頼んでいる事か分野を聞けなかった", repr(e)[:300], flush=True)
    if not HITOTSU.locked():
        threading.Thread(target=yaru, daemon=True).start()


def hajimeru(g: str, zai: Callable[[], Zai], era: K.Era, iu: str = "") -> dict[str, Any]:
    """ゴールを、裏でタスクに分ける。iu = 分け方の指示。同じゴールを 2 つ同時に聞かない"""
    with TK.JOU:
        if g in TK.YOMI:
            return {"ok": False, "w": "いま、AI が読んでいる途中"}
        TK.YOMI[g] = time.time()
        TK.DAME.pop(g, None)
        TK.V["v"] += 1

    def yaru() -> None:
        w = ""
        try:
            wakeru(zai(), g, era, iu)
        except Exception as e:  # noqa: BLE001  裏で動くので、理由を画面に渡して終える
            print("AI に聞けなかった", g, repr(e)[:300], flush=True)
            w = str(e)[:120] if isinstance(e, RuntimeError) else "途中で止まった。もう一度押すと、聞き直す"
        with TK.JOU:
            TK.YOMI.pop(g, None)
            if w:
                TK.DAME[g] = w
            TK.V["v"] += 1
    threading.Thread(target=yaru, daemon=True).start()
    return {"ok": True, "w": "AI が読み始めた", "v": TK.V["v"]}
