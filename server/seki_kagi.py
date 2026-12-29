"""席の画面に、キーを 1 つずつ送る。見ていた画面と、押すときに席で開いている物が違えば、押さない。

席の画面は、混んでいると遅れて映る。前の確認が映ったまま次の確認が開いていると、押したキーが、見ていない確認の答えになる。
そこで、画面の印に「開いている確認の番号」を混ぜる。次のどれかに当たれば、押さない。
  - 前に押したキーで画面が変わるのを、まだ見ていない (12 秒まで。それでも変わらなければ、効き目の無いキーだったとみなす)。番号の付かない質問では、人が席で打ったすぐあとも同じ
  - 画面か番号が、見ていた物から変わった (矢印は、選んでいる行だけが変わったときは押す)
決めるキーは、次のときも押さない。
  - 番号が替わったのに、映っている画面は前の番号のときのまま (10 秒まで。番号が消えたときは 20 秒まで)
  - 確認が開いているのに、画面には入力欄が映っている
番号が付いてすぐは、少し待って見直す。
Claude は、開いて 6 秒たっても答えが無いと、同じ確認をもう一度知らせるので、番号だけが替わる。会話の記録で許可を待ったままなら、初めの番号のまま扱う。
"""
from __future__ import annotations

import contextlib
import time
from typing import Any

import okuri as OK

KEY = {"enter", "esc", "tab", "up", "down", "left", "right", "space", "backspace", "ctrl-c"}
MOJI = set("123456789yn")
YAJI = {"up", "down", "left", "right"}
KIMERU = {"enter", "esc", "space"} | MOJI         # 押すと決まるキー
KIKANAI = 12                                     # これだけ画面が変わらなければ、効き目の無いキーだったとみなす秒。席が何も書き出していなければ、その半分
KAWATTA = "ターミナルの画面が、見ていた物から変わったので、押していない。いまの画面を見て、もう一度押す"
MADA = "ターミナルの画面が、まだ追いついていないので、押していない。画面が変わってから、もう一度押す"
MAE = "前に押したキーが、まだターミナルの画面に出ていないので、いま押したキーは送っていない。画面が変わってから、もう一度押す"


class Kagi:
    def __init__(self) -> None:
        self.mite: dict[str, tuple[str, str]] = {}      # 席 → (画面の印, その画面が見え始めたときの確認の番号)
        self.ban: dict[str, tuple[str, float]] = {}      # 席 → (確認の番号, それを初めて見た時刻)
        self.hajime: dict[str, tuple[str, float]] = {}      # 席 → (いま開いている確認の、初めの番号, それが付いた時刻)
        self.oshita: dict[str, tuple[str, tuple[str, str], float]] = {}      # 席 → 最後に押したキー (名前, 押したときの画面, 時刻)。画面が変わるのを見たら消す
        self.han: dict[str, tuple[int, tuple[str, str]]] = {}      # 席 → 前に見たときの (入力の版, 画面)

    def bangou(self, i: str, t: OK.Seki, st: dict[str, Any]) -> str:
        """いま開いている確認の番号。無ければ空"""
        n, a = "" if t.furui(st) else OK.hiraite(st), ((st["view"].get("attention") or {}).get("state_since") or 0) / 1000
        m, ta = self.hajime.get(i, ("", 0.0))
        if n and m and n != m and t.onaji_k(ta):
            return m
        if n != m:
            self.hajime[i] = (n, a)
        return n

    def shirushi(self, i: str, t: OK.Seki, st: dict[str, Any]) -> tuple[str, str, str]:
        """画面と番号を合わせた印 (選んでいる行まで含めた物, 含めない物) と、欄の書きかけ。st = 画面より先に取った席の様子"""
        n, (a, b, ka) = self.bangou(i, t, st), t.shirushi()
        m = self.mite.get(i)
        if not m or m[0] != b or not m[1]:       # 番号は、画面より少しあとに付く
            self.mite[i] = (b, n)
        if self.ban.get(i, ("", 0.0))[0] != n:
            self.ban[i] = (n, time.time())
        v, h = st["input_revision"], self.han.get(i)
        if h and h[0] != v and not n and i not in self.oshita:      # 席で何か打たれた。どのキーかは分からない
            self.oshita[i] = ("", h[1], time.time())
        self.han[i] = (v, t.mitame(None))
        return f"{a}.{n[-12:]}", f"{b}.{n[-12:]}", ka

    def osu(self, i: str, t: OK.Seki, k: str, mi: str, mo: str = "") -> None:
        """mi・mo = 本人が見ていた画面の印 (選んでいる行まで含めた物, 含めない物)"""
        t.att = None                             # 番号は、印に混ぜて見る
        onaji = lambda x: x[0] == mi or k in YAJI and x[1] == mo      # noqa: E731
        self._matsu(i, t, k, onaji)
        try:
            t.uchi(**({"key": k} if k in KEY else {"w": k}), yoi=lambda: onaji(self.shirushi(i, t, t.st)) and not self._mada(i, t))
        except OK.Kotowari as x:
            if not x.wakaranai:
                x.w = KAWATTA if x.w in (OK.KAWATTA, OK.KAKENAI) else x.w      # mycmux が動いていないなどの理由は、そのまま出す
                raise
            self.oshita[i] = (k, t.mitame(None), time.time())
            raise
        self.oshita[i] = (k, t.mitame(None), time.time())      # 押す直前に読んだ画面
        t.made = 0.0                             # もう押せた。このあとの画面を読めなくても、待たせない
        with contextlib.suppress(OK.Kotowari, RuntimeError):
            OK.matsu(lambda: not self._mada(i, t), .9)

    def _mada(self, i: str, t: OK.Seki) -> bool:
        """前に押したキーで画面が変わるのを、まだ見ていないか。上下の矢印は、選んでいる行が動いたかで見る"""
        o = self.oshita.get(i)
        if not o:
            return False
        t.gamen()
        (s0, z0), (s, z), ta = o[1], t.mitame(None), time.time() - o[2]
        if ta < KIKANAI and s == s0 and (z == z0 or o[0] in ("up", "down") and bool(OK.ERANDA.search(s0))) and not (ta > KIKANAI / 2 and (t.yousu()["view"].get("last_output_at") or 9e15) / 1000 < o[2]):
            return True
        self.oshita.pop(i, None)
        return False

    def _matsu(self, i: str, t: OK.Seki, k: str, onaji: Any) -> None:
        """押してよくなるまで待つ"""
        t0 = OK.tokei()
        while True:
            st = t.yousu()
            x = self.shirushi(i, t, st)
            if self._mada(i, t):
                if OK.tokei() - t0 > 4:
                    raise OK.Kotowari(MAE)
                time.sleep(.2)
                continue
            if not onaji(x):
                raise OK.Kotowari(KAWATTA)
            if k not in KIMERU:
                return
            n, a, m = self.bangou(i, t, st), (st["view"].get("attention") or {}).get("state_since"), self.mite[i][1]
            tatta = time.time() - (a / 1000 if n and a else self.ban.get(i, ("", 0.0))[1])      # 番号が付いてから (無くなってから) の秒
            if m != n and tatta < (10 if n else 20) or n and t.ai != "Codex" and t.ran() is not None:
                raise OK.Kotowari(MADA)
            if not n or tatta >= OK.OKURE:
                return
            time.sleep(.2)
