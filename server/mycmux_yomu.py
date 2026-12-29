"""mycmux に頼んで席の画面を読む。読むだけの頼みは、一時的な失敗なら、読めるまで頼み直す。

mycmux (0.91.4) の読み取りは、PC が混むと失敗することがある。表示していないタブの画面は、頼まれるたびに mycmux が組み直していて、文だけの読み方 (pane.read) は 0.2 秒、
色の付いた読み方 (pane.screen) は 4 秒で打ち切られる。mycmux の画面が固まっている間は、どの頼みも 30 秒で打ち切られる。どれも、頼み直せば読める。
12/27 までは 1 回の失敗で送信をやめていて、1 字も書いていないのに「届いたかが分からない」と出ていた。
書く頼みは、2 重に入ることがあるので、ここでは頼み直さない (okuri_moto.Seki.uchi が、入力の版を見てから頼み直す)。タブを開く・起動する頼みだけは、渡っていないと分かる失敗に限って頼み直す (wataru)。
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from collections.abc import Callable
from typing import Any

SEN = re.compile(r"^\s*(?:─{10,}|─+ (?:[↑↓] \d+ more(?: lines?)?|History \d+/\d+(?: · [↑↓] \d+ more(?: lines?)?)?) ─+)\s*$")      # 入力欄の上下の線。History は、↑ で前に送った言葉を呼び出しているとき
TOJIRU = re.compile(r"Esc to (?:cancel|close|exit)|Enter to (?:select|confirm)|to navigate", re.I)      # 確認・質問・一覧の下に出る、操作の案内
KIRETE = r"cannot read mycmux port|WinError 10061"      # mycmux が動いていない
FUMEI = ("mycmux socket request failed", "mycmux closed the socket", "mycmux returned an invalid", "Frontend response timed out", "Frontend dropped the request")      # 頼んだあとの返事が来なかった。済んだかは分からない
KAKUMAE = re.compile(r"^(?:pane\.send_text(?! owner window did not respond)|Frontend not ready|cannot read mycmux port|mycmux rejected the request)|WinError 10061")      # 書き込む前に断られたと分かる失敗。ほかの失敗は、書き込まれたかもしれない
ICHIJI = re.compile(rf"^(?:Terminal IPC timed out|Frontend (?:response timed out|dropped the request|not ready)|mycmux (?:socket request failed|closed the socket|returned an invalid))|(?:generation|lifetime) changed|requires a full snapshot|owner (?:request expired|window did not respond)|{KIRETE}")      # 頼み直せば済む失敗。閉じたタブ・休止中のタブ・断られた頼みは入れない
OCHITE = "mycmux が動いていない。mycmux を開いてから、もう一度試す"
KATAMATTA = "mycmux の画面が応答しない。mycmux を開き直してから、もう一度試す"
MIJIKAI = .8                                     # 裏の見回りが、読めなかった画面を頼み直す秒。長くすると、ほかの席の見回りが遅れる
NEBARU = 10                                      # 送っている途中の読み取りを、少なくともこれだけは頼み直す秒
DASU = 1                                         # 頼み直しがこの秒を超えたら、待っている理由を画面に出す
KUICHIGAI_BYOU = 3                               # 質問に答えるとき、席の様子の版の食い違いで断られた書き込みを、書き直す秒
SEMAI = 15                                       # この桁より狭いペインでは、入力欄の線の字が欠ける (sen_soroeru)
SEMAI_TOI = 36                                   # この桁より狭いペインでは、質問の下に答え方の案内が出ない (semai_toi)
MIENAI = 5                                       # この桁より狭いペインでは、入力欄の字が「…」に縮められて読めない。mycmux は、ペインを並べすぎると 2 桁まで縮める
UENO = re.compile(r" ?↑ ?\d*(?: ?mo?r?e?)?(?: ─*)?")      # 狭いペインの、高い入力欄の上の線


class Tomari(threading.local):
    """スレッドごとに持つ。byou = mycmux が応えなかった秒。uketa = 画面からの頼みを受けた時刻 (haishin.py が入れる)"""
    byou = 0.0
    uketa = 0.0
    yame: threading.Event | None = None         # 「止める」が押された印 (mitodoke.py が入れる)。押されたら、頼み直すのをやめる
    dasu: Callable[[str], None] | None = None    # 待っている理由を、送った文の下に出す (mitodoke.py が入れる)
    wa = ""                                      # いま出している理由


TOMARI = Tomari()


def tokei() -> float:
    """mycmux が応えなかった間は進まない時計。字が画面に出るのを待つ秒は、これで計る。ふつうの時計で計ると、固まっていた間に待つ秒を使い切り、戻ったすぐあとに、まだ出ていない字をあきらめてしまう"""
    return time.time() - TOMARI.byou


def mada_matsu(made: float) -> bool:
    """時刻 made まで、まだ頼み直してよいか"""
    return time.time() < made and not (TOMARI.yame and TOMARI.yame.is_set())


def matteru(w: str) -> None:
    """頼み直している間、待っている理由を画面に出す。w = 失敗の文。"" なら、読めたので消す"""
    wa = "" if not w else "ターミナルが応答するのを待っている" if "ターミナルから返事が無い" in w else "mycmux につながるのを待っている" if re.search(KIRETE, w) else "mycmux の画面が応答するのを待っている"
    if TOMARI.dasu and wa != TOMARI.wa:
        TOMARI.wa = wa
        TOMARI.dasu(wa)


def ichiji(e: Exception) -> bool:
    """頼み直せば済む失敗か"""
    return bool(ICHIJI.search(str(e)))


def fumei(e: Exception) -> bool:
    """mycmux の返事だけが来なかった失敗。つながらなかったときは、何も頼めていない"""
    return str(e).startswith(FUMEI) and "WinError 10061" not in str(e)


def kireta(e: Exception) -> bool:
    """mycmux とのつながりの失敗か (返事が来ない・受け付ける用意ができていない)"""
    return fumei(e) or bool(re.search(rf"^Frontend not ready|{KIRETE}", str(e)))


def naze(w: str) -> str:
    """頼み直してもだめだった失敗 w の、画面に出す理由と、すること。mycmux の側の理由でなければ ""。"""
    if re.search(KIRETE, w):
        return OCHITE
    if ICHIJI.search(w):
        return KATAMATTA
    return "このセッションのタブは、mycmux で閉じているか、休止している" if re.search(r"no terminal buffer|not a known pane|exactly one session", w) else ""


def tanonde_nai(e: Exception) -> bool:
    """mycmux に頼みが渡っていないと分かる、待てば済む失敗。書く頼みも、そのまま頼み直してよい"""
    return ichiji(e) and bool(KAKUMAE.search(str(e)))


def nando(f: Callable[[], Any], made: float = 0.0, naoshi: dict[str, int] | None = None) -> Any:
    """読むだけの頼み f を、一時的な失敗なら、時刻 made まで頼み直す (過ぎていても MIJIKAI 秒は頼み直す)。naoshi = 頼み直した記録 (失敗の文 → 回数)"""
    t, aida = time.time(), .05
    while True:
        t1 = time.time()
        try:
            r = f()
            matteru("")
            return r
        except RuntimeError as e:
            if not ichiji(e):
                raise
            TOMARI.byou += time.time() - t1
            if time.time() > t + DASU:
                matteru(str(e))
            if time.time() > t + MIJIKAI and not mada_matsu(made):
                raise
            if naoshi is not None:
                naoshi[str(e)[:60]] = naoshi.get(str(e)[:60], 0) + 1
        time.sleep(aida)
        TOMARI.byou += aida
        aida = min(1, aida * 1.7)


def wataru(f: Callable[[], Any], made: float) -> Any:
    """タブを開く・起動する頼み f を、mycmux に渡っていないと分かる失敗なら、時刻 made まで頼み直す"""
    while True:
        try:
            r = f()
            matteru("")
            return r
        except RuntimeError as e:
            if not tanonde_nai(e) or not mada_matsu(made):
                raise
            matteru(str(e))
        time.sleep(1)


def matsu(f: Callable[[], Any], byou: float, aida: float = .15) -> Any:
    """f が真になるまで待つ。ならなければ最後の値"""
    t = tokei()
    while not (r := f()) and tokei() - t < byou:
        time.sleep(aida)
    return r


def haba(w: str) -> list[list[Any]]:
    """文を、1 字の幅が同じかたまりに分ける。pane.screen の行と同じ並び"""
    r: list[list[Any]] = []
    n = 0
    for c in w:
        k = 2 if unicodedata.east_asian_width(c) in "WF" else 1
        if r and r[-1][1] == k:
            r[-1][2] += c
        else:
            r.append([n, k, c, None, None, 0])
        n += k
    return r


def sen_tsunagu(g: dict[str, Any]) -> None:
    """何行かに折れて返ってきた横線を、1 行に戻す。ペインを狭めたあとに表示していないタブは、CLI が前の幅で描いた画面を、mycmux が今の幅で折り直して返す。
    線の続きが「入力欄の 1 行目」に見えるので、そのままでは、入力欄が出ていないと取り違える"""
    r: list[Any] = []
    y, mae = g["cursor"]["row"], False           # mae = 前の行が、右端まである線
    for i, x in enumerate(g["lines"]):
        w = "".join(z[2] for z in x).rstrip()
        if mae and w and not w.strip("─"):
            g["cursor"]["row"] -= i <= y
            mae = len(w) == g["cols"]
            continue
        r.append(x)
        mae = bool(w and not w.strip("─") or SEN.match(w)) and len(w) == g["cols"]
    g["lines"] = r


def gyou_ji(x: list[Any]) -> str:
    """行 x の字。かたまりの間の空きは、空白で埋める"""
    w, n = "", 0
    for z in x:
        w, n = w + " " * max(0, z[0] - n) + z[2], z[0] + z[1] * len(z[2])
    return w.rstrip()


def sen_soroeru(g: dict[str, Any]) -> None:
    """入力欄の線のうち、ふつうの線 (SEN) と字の違う物を、SEN の字に置き換える (Claude Code 2.1.358 の出方)。
    - 14 桁までの狭いペイン。9 桁までは線が 10 字に届かず、高い欄の上の線は「 ↑ 363 more ─」のように欠ける
    - /rename で名前を付けたセッション。上の線の右に「──── 第2章の直し ─」と名前が入る。狭いと、隠れている行の数は出ない"""
    r, w = g["lines"], g["cols"]
    l = [gyou_ji(x) for x in r]

    def kaeru(i: int, takai: bool) -> None:
        k = re.search(r"↑ ?(\d+)", l[i])
        l[i] = f"── ↑ {k[1] if k else 1} more ──" if takai else "─" * 20
        r[i] = [[0, 1, l[i], None, None, 0]]
    for i in range(len(l)) if w < SEMAI else ():
        if l[i] == "─" * w or UENO.fullmatch(l[i]):
            kaeru(i, "↑" in l[i])
    z = max((i for i in range(len(l)) if SEN.match(l[i])), default=0)      # 欄の下の線
    if w < MIENAI and z > 2 and "↑" in l[z - 2] + l[z - 1]:      # 4 桁までのペインに、行の多い文がある。見えているのは、途中の行の頭か、何も無い。2 桁では「 ↑」が、欄の中の行に重なる
        r[z - 2], r[z - 1] = [[0, 1, "─" * 20, None, None, 0]], [[0, 1, "❯…", None, None, 0]]
        return
    if w < MIENAI and z:                         # 「/」で始まる文は、1 字ずつ縦に出る。全角の字は見えない
        a = next((i for i in range(z - 1, -1, -1) if SEN.match(l[i])), z)
        if z + 2 < len(l) and l[z + 1][:1] == "❯" and g["cursor"]["row"] > z:      # 長くて、下の線が画面の外に出ている
            r[z + 1:] = [[[0, 1, "❯…", None, None, 0]], [[0, 1, "─" * 20, None, None, 0]]]
            return
        if z - a > 3 and l[a + 1][:1] == "❯":    # 空の欄は 2 行まで
            r[a + 1:z] = [[[0, 1, "❯…", None, None, 0]], *([] for _ in range(z - a - 2))]
    for i in range(z - 2, -1, -1):
        if SEN.match(l[i]):
            return
        if l[i].endswith("─") and l[i + 1][:1] in ("❯", "!"):
            return kaeru(i, False)
        if l[i].endswith("─") and max(y[0] + y[1] * len(y[2].rstrip()) for y in r[i]) == w and all(not y or y[:2] == "  " for y in l[i + 1:z]):      # 欄の中の字は、右の端の 2 桁には届かない
            return kaeru(i, True)


def shita_tasu(g: dict[str, Any]) -> None:
    """入力欄が画面の下へはみ出して、欄の下の線が見えないとき、線を足す (hikui)。高さが 11 行までのペインで、折り返して 3 行を超える文を入れると、こうなる (Claude Code 2.1.358)。
    そのままでは入力欄が出ていないように見え、続きを打てず、消すこともできない。
    見分け方: いちばん下の横線に、隠れた行の数が出ているか、次の行に頭の印があり、そこから画面の終わりまでが欄の中の行で、カーソルもそこにある"""
    l = [gyou_ji(x) for x in g["lines"]]
    z = max((i for i in range(len(l) - 1) if SEN.match(l[i])), default=-1)
    g["hikui"] = bool(z >= 0 and not SEN.match(l[-1]) and z < g["cursor"]["row"] and ("↑" in l[z] or l[z + 1][:1] in ("❯", "!")) and all(not w or w[:2] == "  " for w in l[z + 2:]) and l[z + 1][:2].strip() in ("", "❯", "!"))
    if g["hikui"]:
        g["lines"].append([[0, 1, "─" * 20, None, None, 0]])


def insert_da(l: list[str]) -> bool:
    """入力欄の下の行 l に「-- INSERT --」が出ているか。15 桁までの狭いペインでは、折り返して出る"""
    return "--INSERT--" in re.sub(r"\s", "", "".join(l))


def jisage(x: list[Any]) -> int:
    """行 x の字が始まる桁"""
    return next((z[0] + len(z[2]) - len(z[2].lstrip()) for z in x if z[2].strip()), 0)


def kakure(g: dict[str, Any]) -> str:
    """入力欄が画面より高くて、上の線が画面の外にあるときに、その線の代わりにする行。ふつうの画面では ""。
    24 行のペイン (mycmux で一度も表示していないセッションは、この大きさ) では、全角 700 字ほどで上の線が隠れる。そのままでは入力欄が出ていないように見え、続きを打てず、消すこともできない。
    見分け方: 下の線より上が全部、字下げの付いた欄の中の行で (右の端で折れた行の続きは除く)、カーソルか入力モードの表示が、そこが入力欄だと示している。
    画面の外の行は、scrollback を付ければ読めるが、使わない。描き直しの残りが混ざって、同じ行が 2 回出ることがある"""
    r, l = g["lines"], ["".join(z[2] for z in x).rstrip() for x in g["lines"]]
    z = next((i for i in range(len(l) - 1, 0, -1) if SEN.match(l[i])), 0)
    k = jisage(r[z]) if z else 0
    if not z or SEN.match(l[0]) and jisage(r[0]) == k or any(TOJIRU.search(w) for w in l[z + 1:]):
        return ""
    if any(l[i] and jisage(r[i]) < k + 2 and not (r[i - 1] and r[i - 1][-1][0] + r[i - 1][-1][1] * len(r[i - 1][-1][2]) >= g["cols"] - 1) for i in range(1, z)):
        return ""
    if not (g["cursor"].get("visible", True) and 0 <= g["cursor"]["row"] < z or insert_da(l[z + 1:])):
        return ""
    return " " * k + ("─" * 20 if l[0][:1] in ("❯", "!", "›", ">") and jisage(r[0]) == k else "── ↑ 1 more ──")      # 頭の印のある行が見えていれば、ふつうの線。無ければ、CLI が自分で欄を縮めたときと同じ線


def gamen_yomu(c: Any, p: str, yomi: Callable[[Callable[[], Any]], Any] = nando) -> dict[str, Any]:
    """席の画面の、いちばん下。yomi = 頼み直し方。次の 2 つのときは、文だけの読み方 (pane.read) に替える。色とカーソルの位置は無くなり、moji が付く。
    - 見えていないタブの画面は、mycmux が最近の出力だけから作る。長く読まずにいると、点滅する印のほかが空で返る
    - 本人が mycmux で上へスクロールして読んでいる席は、その古い所が返り、カーソルの位置が無い (null)
    ue = 入力欄の上の線が画面の外にあるときに、その代わりにする行 (kakure)。mienai = 狭くて、入力欄の字が読めない"""
    g = yomi(lambda: c.send_request("pane.screen", {"sessionId": p, "scrollback": 0}))
    ue = not g.get("atBottom", True)
    if ue or sum(bool(x) for x in g["lines"]) < 4:
        l = yomi(lambda: c.send_request("pane.read", {"sessionId": p, "lines": g["rows"]}))["lines"]
        if ue or sum(bool(x.strip()) for x in l) > sum(bool(x) for x in g["lines"]):
            g.update(lines=[haba(x) for x in l], cursor=None, moji=True)
    g["cursor"] = g.get("cursor") or {"row": -1, "col": -1, "visible": False}
    sen_tsunagu(g)
    sen_soroeru(g)
    shita_tasu(g)
    g["ue"], g["mienai"] = kakure(g), g["cols"] < MIENAI
    return g


NUKEYOU = re.compile(r"(?:↑/↓ to navigate · )?(?:←/→ to switch · )?enter to (submit|confirm) · ctrl\+g to edit in [^·]+ · esc to cancel")      # 言葉で答える行にカーソルがあるときの、ふつうの入力モードの案内 (Claude Code 2.1.358・40〜140 桁)


def semai_toi(m: Any) -> None:
    """mycmux-bridge (m) の質問の読み方を、36〜44 桁のペインでも使えるようにする。出る案内は 45 桁と同じで、折り返しが増えるだけ (Claude Code 2.1.358 の
    36・38・40・44 桁で確かめた)。これより狭いと、答え方の案内が省かれるので読めない。mycmux-bridge は vim の入力モードの案内しか知らないので、ふつうの入力モードの案内 (NUKEYOU) も読む。
    mycmux-bridge のファイルはほかのセッションも使うので変えず、この中だけで替える"""
    s = getattr(m, "_support", None)
    if not (moto := getattr(s, "ask_footer", None)):      # 無ければ、何も替えない。Mac は、mycmux が置いた別の版を使う
        return

    def yomu(r: list[str], t: bool, w: int, *a: Any, **k: Any) -> Any:
        if x := moto(r, t, max(w, 45) if w >= SEMAI_TOI else w, *a, **k):
            return x
        return next(((i, {"submit": "input", "confirm": "multi_input"}[y[1]]) for i in range(max(0, len(r) - 4), len(r)) if all(r[i:]) and (y := NUKEYOU.fullmatch(" ".join(r[i:])))), None)
    s.ask_footer = yomu


def semakute(c: Any, p: str) -> str:
    """席 p のペインが狭くて、質問を読めなかったときの理由の文。狭くなければ空"""
    try:
        n = int(c.send_request("pane.screen", {"sessionId": p, "scrollback": 0})["cols"])
    except (RuntimeError, KeyError, TypeError):
        return ""
    return "" if n >= SEMAI_TOI else f"mycmux でのペインの幅が {n} 桁と狭く、選択肢を読み取れなかった。何も押していない。ペインを広げるか、「ターミナル」で答える"


def naosu_tsunagari(c: Any, made: float) -> Callable[[str, dict[str, Any]], Any]:
    """つながり c の、読むだけの頼みを時刻 made まで頼み直す send_request。mycmux-bridge の、質問に答える手順 (answer_ask) に渡す。
    書く頼みは、返事が来なければ、押せたかが分からないという印を付ける (answer_ask は、自分の失敗にしか付けない)。
    席の様子の版 (session_revision) が古いとだけ言われたら、いまの版で書き直す。質問の欄に書くと、少し遅れて版が進むので、続けて書くと食い違い、3 回やり直しても通らないことがある (12/28 に 0.91.5 で起きた)。
    書き直すのは、ターミナル・質問・入力の版がどれも同じときだけ。answer_ask が画面を確かめたあとで、だれも打っていない"""
    def kaku(a: dict[str, Any]) -> Any:
        try:
            return c.send_request("pane.send_text", a)
        except RuntimeError as e:
            if not KAKUMAE.search(str(e)):
                e.ask_stage = "unknown"          # type: ignore[attr-defined]
            raise

    def tanomu(cmd: str, a: dict[str, Any]) -> Any:
        if cmd != "pane.send_text":
            return nando(lambda: c.send_request(cmd, a), made)
        t = time.time()
        while True:
            r = kaku(a)
            if not isinstance(r, dict) or r.get("sent") is not False or r.get("reason") != "session_revision" or time.time() - t > KUICHIGAI_BYOU:
                return r
            y = next(iter(nando(lambda: c.send_request("session.state_view", {"session_id": a["sessionId"]}), made)["sessions"]), {})      # noqa: B023
            v = y.get("view") or {}
            if (v.get("session_epoch"), (v.get("attention") or {}).get("attention_id") or None, y.get("input_revision")) != (a.get("expectedSessionEpoch"), a.get("expectedAttentionId"), a.get("expectedInputRevision")):
                return r
            a = {**a, "expectedSessionRevision": v.get("session_revision")}
            time.sleep(.05)
    return tanomu
