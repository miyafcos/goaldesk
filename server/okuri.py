"""席の入力欄・質問・切り替えの画面を操作する。AI ごとに画面とキーが違う所を、ここにまとめる。共通の土台と、できることの一覧は okuri_moto.py"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Any

from okuri_moto import (  # noqa: F401  ほかのファイルは、土台の物も OK.○○ で使う
    EFNA, ERANDA, FUMEI, HIRAITERU, KAKIKAKE, KIGOU, MATTERU, MORE, NOKORI, OKURE, OSOI, SEMAI, TOCHUU, USUI, WAKARANAI, ZURE, Gyou, Kotowari, Seki, annai_da, fumei, gamen_yomu, hame, hiraite, kakomi, kireta, matsu, nakami, nando,
    narabi, shita, totonoeru, tsumeru,
    HAIRANAI,
    HIRAITA,
)


# ---------- Claude ----------
class Claude(Seki):
    GYOU = re.compile(r"^\s*(❯)?\s*(?:\d+\.|([▸▾]))\s+(.*?)\s*$")
    EF = re.compile(r"^\s*\S\s*(Low|Medium|High|Extra high|xHigh|X-?High|Max|Ultra)\s+effort", re.I)
    KEKKA = re.compile(r"Set model to|Kept model as|Set effort")
    mae: tuple[list[str], bool] = ([], False)    # 「/model」を打つ前の画面にあった、前に替えたときの結果 (_kekka_gyou の答え)

    def annai(self, l: list[list[Any]]) -> None:
        """「/名前 」のあとに出る、続きの書き方の案内 (「[all]」など)。カーソルから右と、その下の行にある、同じ灰色の字"""
        i, j = self.kasoru
        if not 0 <= i < len(l) or not re.fullmatch(r"\s*❯\s*/[\w:-]+\s*", "".join(y[2] for y in l[i] if y[0] < j)):
            return
        iro = next((y[3] for y in l[i] if y[0] >= j and y[2].strip()), None)
        for n in range(i, len(l)) if iro else ():
            if n > i and l[n] and l[n][0][2].startswith("─"):
                break
            for y in l[n]:
                if (n > i or y[0] >= j) and y[3] == iro and len(y) > 5:
                    y[5] |= USUI

    def _hako(self, g: list[Gyou]) -> str | None:
        n = kakomi(g, "❯") or kakomi(g, "!")
        return nakami(g, n, "❯") if n else None

    def utsu(self, w: str, mae: str = "") -> None:
        """短く区切って打つ。一度に入れると、会話に「貼り付けた物」の印が付いて渡り、本人の言葉として扱われない"""
        if len(w) > 6000:                        # ここまで長い文は、資料を貼った物とみなす
            return super().utsu(w, mae, str)
        self.kizamu(w, mae, str)

    def toi_modosu(self, n: int, *kaki: str) -> None:
        """選択肢が n 個の質問で、言葉で答える行に入ったままになっていれば、打った言葉 (kaki のどれか) を消して選択肢の行へ戻る。ほかの字が書いてあれば触らない"""
        kore = re.compile(rf"^\s*❯\s*{n + 1}\.\s+")

        def kaita() -> str | None:
            g = [x.w for x in self.gamen()]
            i = next((i for i in range(len(g) - 1, -1, -1) if kore.match(g[i])), None)
            if i is None:
                return None
            z = next((j for j in range(i + 1, len(g)) if not g[j].strip()), len(g))
            r = tsumeru(kore.sub("", g[i]) + "".join(g[i + 1:z]))
            return "" if r == "Typesomethingelse" else r
        r = kaita()
        if r and (w := next((w for w in kaki if tsumeru(w).startswith(r)), "")):
            self.uchi("\x7f" * len(w), yoi=lambda: (x := kaita()) and tsumeru(w).startswith(x))
            matsu(lambda: kaita() == "", 12)
        if kaita() == "":
            self.uchi(key="up", yoi=lambda: kaita() == "")
            matsu(lambda: kaita() is None, 12)

    def _ichiran(self) -> list[tuple[bool, str]]:
        """モデルの一覧の行 (選んでいるか, 字)。ほかのモデルを畳んだ行は ▸、開いた行は ▾ で始まる"""
        g = [x.w for x in self.gamen()]
        a = next((i for i in range(len(g) - 1, -1, -1) if g[i].strip() == "Select model"), None)
        return [(bool(m[1]), (m[2] or "") + m[3]) for x in g[a:] if (m := self.GYOU.match(x))] if a is not None else []

    def _erabu(self, na: str) -> None:
        """一覧で na の行まで動く。畳んである行は開いて探す"""
        kore = self._kono(na)
        for _ in range(40):
            l = self._ichiran()
            i = next((i for i, y in enumerate(l) if y[0]), -1)
            s = next((i for i, y in enumerate(l) if kore.match(y[1])), -1)
            if i < 0:
                raise Kotowari("ターミナルの一覧を読み取れなかった")
            if i == s:
                return
            if s < 0 and not any(y[1][0] in "▸▾" for y in l):
                break
            if s < 0 and l[i][1][0] == "▸":
                self._uchi1("", lambda: any(y[0] and y[1][0] == "▸" for y in self._ichiran()), "enter")
                matsu(lambda: any(y[1][0] == "▾" for y in self._ichiran()), 12)
                continue
            if not self.susumu("up" if 0 <= s < i else "down", lambda: next((y[1] for y in self._ichiran() if y[0]), "")):
                break
        raise Kotowari(f"このセッションでは {na} を選べない。新しいセッションなら選べる")

    @staticmethod
    def _kono(na: str) -> re.Pattern[str]:
        return re.compile(rf"^(?!Default)(?:.*\s)?{re.escape(na)}(?=\s|$)")

    def _ef(self) -> str:
        m = next((m for x in reversed(self.gamen()) if (m := self.EF.match(x.w))), None)
        w = m[1].lower().replace("-", "") if m else ""
        return "xhigh" if w in ("extra high", "xhigh") else w

    def kaeru(self, mo: str, na: str, ef: str) -> str:
        self.mae = self._kekka_gyou()
        self._meirei("/model")
        try:
            if not matsu(lambda: len(x := self._ichiran()) > 2 and (time.sleep(.2) or self._ichiran() == x), 20):      # 描き終わるまで待つ
                raise Kotowari("セッションで、モデルの一覧が開かなかった")
            self._erabu(na)
            mita: list[str] = []
            while ef and (e := self._ef()) and e != ef:      # effort は左右で動く。ひと回りしても無ければ、選べない
                if len(mita) > 12:
                    raise Kotowari(f"{na} では、effort の {ef} を選べない")
                mita.append(e)
                j = list(EFNA)
                if not self.susumu("right" if e in j and ef in j and j.index(ef) > j.index(e) else "left", self._ef):
                    raise Kotowari(f"{na} では、effort の {ef} を選べない")
            self._uchi1("s", lambda: any(y[0] and self._kono(na).match(y[1]) for y in self._ichiran()) and (not ef or self._ef() in ("", ef)))      # この席だけ。Enter は、新しい会話の既定まで変わる
            r = matsu(self._kekka, 20)
            if r == "toi":                       # 会話が長いと「読み直すので遅くなる」と聞かれる。1 行目が「はい」
                self._uchi1("", lambda: self._kekka() == "toi", "enter")
                r = matsu(lambda: (x := self._kekka()) and x != "toi" and x, 20)
            if not r:
                raise Kotowari("切り替わったかを確かめられなかった", "", True)
            return str(r)
        except (Kotowari, RuntimeError):
            self.tojiru(lambda: self._ichiran() or self._kekka() == "toi")
            raise

    def _kekka_gyou(self) -> tuple[list[str], bool]:
        """替えた結果の文の全部と、いちばん下の物が入力欄のすぐ上にあるか"""
        g = self.gamen()
        n = kakomi(g, "❯")
        return [x.w.strip(" ⎿") for x in g if self.KEKKA.search(x.w)], bool(n and self.KEKKA.search(next((x.w for x in reversed(g[:n[0]]) if x.w.strip()), "")))

    def _kekka(self) -> str:
        """今回の結果の文。確認を聞かれていれば "toi"。前に替えたときの結果は、画面に残っていても数えない。確認は、一覧が閉じてから少し遅れて開くことがある"""
        # 本文の引用に答えないよう、選択肢の下にはキーの案内だけが続くことを確かめる。
        g = [x.w.strip() for x in shita(self.gamen(), 12)]
        for i, w in enumerate(g):
            if w == "2. No, go back" and any(x.startswith("❯ 1. Yes, switch") for x in g[:i]):
                ato = tsumeru("".join(g[i + 1:])).lower()  # 狭い席では案内が折り返す
                if not ato or ato == tsumeru("enter to confirm · esc to cancel"):
                    return "toi"
        if self.ran() is None:
            return ""
        l, sugu = self._kekka_gyou()
        return l[-1] if l and (l != self.mae[0][-len(l):] or sugu and not self.mae[1]) else ""


# ---------- Codex ----------
class Codex(Seki):
    ai = "Codex"
    HIRAKU = "\x1b[1;2D"                         # 質問の欄を開く (shift+←)
    TENMETSU = re.compile(r"^\s*[•◦]")
    GYOU = re.compile(r"^\s*(›)?\s*(\d+)\.\s+(.*)$")

    def _hako(self, g: list[Gyou]) -> str | None:
        n = kakomi(g, "›")
        return "\n".join(x.koi for x in g[n[0] + 1:n[1]]).lstrip()[1:].strip() if n else None

    def utsu(self, w: str, mae: str = "") -> None:
        super().utsu(" " + w if w[:1] == "/" and not mae else w, mae)      # 「/」で始まる文は、コマンドの候補が開いて字が変わる。頭に空白があれば文として渡り、空白は送るときに落ちる

    def _erabi(self, ashi: str) -> tuple[str, list[tuple[bool, str]]]:
        """ashi の行で終わる一覧の、上の字と、[選んでいるか, 行の字]"""
        g = [x.w for x in self.gamen()]
        z = next((i for i in range(len(g) - 1, -1, -1) if ashi in g[i]), None)
        if z is None:
            return "", []
        l: list[tuple[bool, str]] = []
        a = z
        for i in range(z - 1, max(-1, z - 30), -1):
            if m := self.GYOU.match(g[i]):
                l.insert(0, (bool(m[1]), m[3].strip()))
                a = i
                if m[2] == "1":
                    break
        return "\n".join(g[max(0, a - 6):a]), l

    def kotaeru(self, q: list[dict[str, Any]], k: dict[int, list[int] | str], owatta: bool) -> None:
        kotoba = "\n".join(f"「{q[n]['question']}」には: {v if isinstance(v, str) else '、'.join(q[n]['options'][i - 1]['label'] for i in v)}" for n, v in k.items())
        if owatta or self.ran() is not None and not self._hiraku(q[0]):      # 番が終わったあとは質問の欄が開かないので、言葉で答える
            return self._kotobade(kotoba)
        for n, x in enumerate(q):
            if not self._deru(lambda x=x: self._kore(x), lambda: self._erabi("enter submit")[1]):
                if not n and matsu(lambda: self.ran() is not None, 3) and self.ran() == "":      # 開いたあとで番が終わり、質問の欄が閉じた
                    return self._kotobade(kotoba)
                raise Kotowari("セッションの質問が、画面で見た物と違う", "", n > 0)
            try:
                self._hitotsu(x, k[n])
            except Kotowari as e:                # 答えている間に番が終わると、席は質問の欄を閉じ、打ってあった答えを「> 質問」と一緒に入力欄へ移す
                if e.wakaranai or n or not matsu(lambda: self.ran() is not None, 3):
                    raise
                if self.ran() and not (isinstance(k[n], str) and self.kesu(f"> {x['question']} {k[n]}")):
                    raise
                return self._kotobade(kotoba)

    def _kotobade(self, w: str) -> None:
        self.att, self.mada = "", lambda: True   # 質問の欄はもう無い。ふつうの文として送る
        self.okuru(w)

    def _hitotsu(self, x: dict[str, Any], v: list[int] | str) -> None:
        """開いている質問 1 つに答える"""
        l, dake = self._erabi("enter submit")[1], lambda: True
        ima = lambda: next((i for i, y in enumerate(self._erabi("enter submit")[1]) if y[0]), -1)      # noqa: E731
        saki = len(l) - 1 if isinstance(v, str) else v[0] - 1
        self.ugokasu(ima, saki)
        if isinstance(v, str):
            dake = self._kotoba(v, lambda: self._kore(x) and ima() == saki, lambda: "".join(y[1] for y in self._erabi("enter submit")[1][-1:]))
        self._kimeru(lambda: self._kore(x), lambda: self._kore(x) and ima() == saki and dake(), key="enter")

    def _kore(self, x: dict[str, Any]) -> bool:
        u, l = self._erabi("enter submit")
        return bool(l) and tsumeru(x["question"])[-30:] in tsumeru(u) and len(l) == len(x["options"]) + 1 and narabi(x, [y[1] for y in l])

    def _hiraku(self, x: dict[str, Any]) -> bool:
        self._uchi1(self.HIRAKU)
        t = k = time.time()
        while time.time() - t < OSOI and time.time() - k < 5:      # 作業中なら開く。番が終わっていれば開かない
            if self._kore(x):
                return True
            if self.ugoiteru():
                k = time.time()
            time.sleep(.15)
        return False

    def kaeru(self, mo: str, na: str, ef: str) -> str:
        self._meirei("/model")
        try:
            if not matsu(lambda: self._dai("Select Model"), 20):
                raise Kotowari("セッションで、モデルの一覧が開かなかった")
            self._erabu("Select Model", na)
            if not matsu(lambda: self._dai("Reasoning"), 12):
                if self._dai("Select Model"):    # 一覧が描き直されて、Enter が抜けた
                    self._erabu("Select Model", na)
                if not matsu(lambda: self._dai("Reasoning"), 12):
                    raise Kotowari("セッションで、effort の一覧が開かなかった")
            e = EFNA.get(ef or "", "")
            if e and not any(self._na(y[1]) == e for y in self._dai("Reasoning")):      # Max と Ultra は「More」の先
                self._erabu("Reasoning", "More reasoning")
                if not matsu(lambda: any(self._na(y[1]) == e for y in self._dai("")), 12):
                    raise Kotowari(f"{na} では、effort の {ef} を選べない")
            self._erabu("", e or "(current)")
            r = matsu(lambda: next((x.w.strip(" •") for x in reversed(self.gamen()) if "Model changed to" in x.w or "Model set to" in x.w), ""), 20)
            if self.ran() is None or not r:
                raise Kotowari("切り替わったかを確かめられなかった", "", True)
            return str(r)
        except (Kotowari, RuntimeError):
            self.tojiru(lambda: self._dai(""))
            raise

    @staticmethod
    def _na(w: str) -> str:
        return re.split(r"\s{2,}|\s*[(…]", w)[0].strip()

    def _dai(self, dai: str) -> list[tuple[bool, str]]:
        """題に dai の字がある一覧の行。下の案内は、選んでいる行によって変わる"""
        u, l = self._erabi("esc back")
        return l if dai in u else []

    def _erabu(self, dai: str, na: str) -> None:
        """一覧で na の行へ動いて Enter。長い一覧は下へ送りながら探す"""
        for _ in range(30):
            l = self._dai(dai)
            s = next((i for i, y in enumerate(l) if self._na(y[1]) == na or na == "(current)" and "(current)" in y[1]), -1)
            i = next((i for i, y in enumerate(l) if y[0]), -1)
            if s >= 0 and s == i:
                self._uchi1("", lambda ko=l[i][1]: any(y[0] and y[1] == ko for y in self._dai(dai)), "enter")
                return
            if i < 0:
                break
            if not self.susumu("up" if 0 <= s < i else "down", lambda: next((y[1] for y in self._dai(dai) if y[0]), "")):
                break
        raise Kotowari(f"ターミナルの一覧に {na} が無い")


# ---------- Grok ----------
class Grok(Seki):
    ai = "Grok"
    TOMERU = "ctrl-c"
    UGOKU, SHITA = "Ctrl+c:cancel", 4
    USU = USUI | 2                               # 次の候補 (Tab で入る前の文の頭) は、斜体で欄の中に出る
    GYOU = re.compile(r"^\s*│?\s*(\d|z)\s+([(\[])(.)[)\]]\s*(.*?)\s*│?\s*$")      # 長い答えを打つと、囲みの線も質問の文も画面の外に出る

    def hari(self, bun: str) -> str:
        return "\x1b\r".join(super(Grok, self).hari(x) if x else "" for x in bun.split("\n"))      # 貼り付けた改行は消えるので、行ごとに貼って、間に改行のキーを入れる

    def annai(self, l: list[list[Any]]) -> None:
        """コマンドのあとに出る、続きの書き方の案内 (「<model> [effort]」など)。カーソルから右にあって、打った字と色が違う。カーソルの左に打った字が無ければ、何も外さない"""
        i, j = self.kasoru
        if not 0 <= i < len(l) or not any(y[0] < j and y[2].strip(" │>❯") for y in l[i]):
            return
        iro = next((y[3] for y in l[i] if y[2] == " " and y[0] < j), None)      # 囲みの線のすぐ右の空白は、打った字と同じ色
        for n in range(i, len(l)):
            if l[n] and l[n][0][2].lstrip().startswith("└") or len(l[n]) > 1 and l[n][1][2].startswith("└"):
                break
            for y in l[n]:
                if (n > i or y[0] >= j) and y[3] != iro and y[2].strip(" │") and len(y) > 5:
                    y[5] |= USUI

    def _hako(self, g: list[Gyou]) -> str | None:
        k = [x.koi for x in g]
        z = next((i for i in range(len(k) - 1, -1, -1) if k[i].lstrip().startswith("└─")), None)
        a = next((i for i in range((z or 0) - 1, -1, -1) if k[i].lstrip().startswith("┌─")), None) if z else None
        if a is None or not re.match(r"^\s*│\s*[>❯]", k[a + 1]):
            return None
        l = [re.sub(r"\s*[\u2580-\u259f]?\s*│\s*$", "", re.sub(r"^\s*│\s?", "", x)) for x in k[a + 1:z]]      # 右の端は、送りの目盛り
        return "\n".join(l).lstrip()[1:].strip()

    def okuru(self, bun: str) -> None:
        if not tsumeru(bun):                     # この席の画面には、絵文字が出ない
            raise Kotowari("絵文字だけの文は、Grok のセッションに入ったかを確かめられない。言葉を足すと送れる")
        super().okuru(bun)

    def _toi(self) -> tuple[str, dict[str, tuple[bool, str]]]:
        g = [x.w for x in self.gamen()]
        n = [i for i, x in enumerate(g) if self.GYOU.match(x)]
        if not n:
            return "", {}
        return "\n".join(x.strip(" │") for x in g[max(0, n[0] - 6):n[0]]), {m[1]: (m[3] not in " ○", m[4]) for i in n if (m := self.GYOU.match(g[i]))}

    def _aru(self, w: str) -> bool:
        return any(w in x.w for x in shita(self.gamen(), 8))

    def _ikutsu(self) -> bool:
        """いくつでも選べる質問。印が ( ) でなく [ ] で、数字を押しただけでは答えにならない"""
        return any(m[2] == "[" for x in self.gamen() if (m := self.GYOU.match(x.w)))

    def _aita(self) -> bool:
        """言葉で答える欄が開いている。長い文を打つと、選択肢の行は畳まれる"""
        return self._aru("Esc:back")

    def _kaita(self) -> str:
        """言葉で答える行に書いてある字。書きかけは、欄を閉じても残っている"""
        w = self._toi()[1].get("z", (False, ""))[1]
        return re.sub(r"^[>❯]\s*", "", w) if w[:1] in (">", "❯") else ""

    def _junbi(self, kore: Callable[[], bool]) -> None:
        """選択肢の行を選んでいる様子にそろえる。言葉で答える行にいると z も数字も文の字になり、会話の方を見ていると、キーが質問に届かない"""
        annai = lambda: [x.w for x in shita(self.gamen(), 8) if ":" in x.w]      # noqa: E731
        for _ in range(6):
            key = next((k for w, k in (("Tab:question", "tab"), ("Esc:back", "esc"), ("Enter:edit", "up")) if self._aru(w)), "")
            if not key:
                return
            mae = annai()
            self._uchi1("", kore, key)
            if not matsu(lambda mae=mae: annai() != mae, 12):
                break
        raise Kotowari("セッションの質問を選べなかった")

    def _kore(self, x: dict[str, Any]) -> bool:
        u, l = self._toi()
        return bool(l) and tsumeru(x["question"])[-24:] in tsumeru(u) and (self._aita() or narabi(x, [y[1] for i, y in l.items() if i != "z"]))

    def kotaeru(self, q: list[dict[str, Any]], k: dict[int, list[int] | str], owatta: bool) -> None:
        for n, x in enumerate(q):
            if not self._deru(lambda x=x: self._kore(x), lambda: self._toi()[1]):
                raise Kotowari("セッションの質問が、画面で見た物と違う", "", n > 0)
            v = k[n]
            kore = lambda x=x: self._kore(x)      # noqa: E731
            if self._kaita():
                raise Kotowari(KAKIKAKE)
            self._junbi(kore)
            if isinstance(v, str):
                self._uchi1("z", kore)
                aita = lambda kore=kore: self._aita() and kore()      # noqa: E731
                if not matsu(aita, 12, .05):      # 欄が開く前に打つと、文の中の数字が答えになる
                    raise Kotowari("セッションの質問で、言葉で答える欄が開かなかった")
                dake = self._kotoba(v, aita, self._kaita, self._aita)
                self._kimeru(kore, lambda dake=dake: self._aita() and dake(), key="enter")
            elif x.get("multiSelect") or self._ikutsu():
                for i in v:
                    if not self._toi()[1].get(str(i), (False, ""))[0]:
                        self._uchi1(str(i), kore)
                        if not matsu(lambda i=i: self._toi()[1].get(str(i), (False, ""))[0], 12):
                            raise Kotowari("セッションの質問で、選んだ印が付かなかった")
                self._kimeru(kore, lambda v=v: kore() and {int(k) for k, y in self._toi()[1].items() if k != "z" and y[0]} == set(v), key="enter")
            else:
                self._kimeru(kore, kore, str(v[0]))      # 数字を押すと、すぐ答えになる

    def kaeru(self, mo: str, na: str, ef: str) -> str:
        self._meirei(f"/model {mo}{' ' + ef if ef else ''}")
        if not matsu(lambda: any(f"{na} ({ef})" in x.w if ef else na in x.w for x in shita(self.gamen(), 8)), 20):
            raise Kotowari("切り替わったかを確かめられなかった", "", True)
        return f"{na} {ef}".strip()


# ---------- agy ----------
class Agy(Seki):
    ai = "agy"
    UGOKU, SHITA = "esc to cancel", 4
    GYOU = re.compile(r"^\s*(>)?\s*(\d+)\.\s+(?:\[(.)\]\s+)?(.*)$")
    AN = re.compile(r"^(?:Auto mode|Plan mode|Ask before|\w+ mode):")      # 欄に出る案内。色では見分けられない
    ANKETO = re.compile(r"\[1\] Good\s+\[2\] Fine\s+\[3\] Bad\s+\[0\] Skip")      # 使い心地を聞くアンケート。空の欄の代わりに出る。字を打つと消えて、その字は欄に入る
    KOUHO = re.compile(r"\benter Select · tab Complete\b")      # 「/」を打つと欄の下に出る、候補の一覧の案内。選んでいる候補の行も「>」で始まる
    HIRAKI = re.compile(r"\benter \S+.* · esc \S|\besc (?:Close|Go)\b|^\s*Keyboard: ")      # 質問や一覧が開いているときの、下の案内。その間に打った字は、どこにも入らない
    OKURU = ("\x1bm", "")                        # Alt+M。作業中でも手が空いていても、すぐ渡る。agy の質問には番号が付かず、押す前に開いたと気付けないが、このキーは質問が開いていると何も起こさない (Enter は答えになる)

    def hirai(self) -> bool:
        return any(self.HIRAKI.search(x.w) for x in shita(self.gamen(), 5))

    def _hako(self, g: list[Gyou]) -> str | None:
        if any(self.ANKETO.search(x.w) for x in shita(g, 6)):
            return ""
        n = None if any(self.HIRAKI.search(x.w) for x in shita(g, 5)) else kakomi(g, ">")
        ato = g[n[1] + 1:] if n else []
        if not n or any(x.w.startswith(">") for x in ato) and not any(self.KOUHO.search(x.w) for x in ato):      # 会話の中の、発言ごとの区切り線
            return None
        self.hako = n[0] + 1
        return "\n".join(x.koi for x in g[n[0] + 1:n[1]]).lstrip()[1:].strip()

    def annaika(self, r: str) -> bool:
        return bool(self.AN.match(r)) or self.kasoru == (self.hako, 2)

    def utsu(self, w: str, mae: str = "") -> None:
        """長い文を一度に貼り付けると、混んでいるときに、文の続きが頭より前に入ることがある。欄には終わりの数行しか見えず、送る前には気付けない"""
        self.kizamu(w, mae, self.hari)

    def _toi(self) -> tuple[str, list[tuple[bool, str, str]]]:
        g = [x.w for x in self.gamen()]
        a = next((i for i in range(len(g) - 1, -1, -1) if re.match(r"\s*Question \d+/\d+:", g[i])), None)
        if a is None:
            return "", []
        n = [i for i in range(a, len(g)) if self.GYOU.match(g[i])]
        return "\n".join(g[a:n[0]]) if n else "", [(bool(m[1]), m[3] or "", m[4].strip()) for i in n if (m := self.GYOU.match(g[i]))]

    def _kore(self, x: dict[str, Any]) -> bool:
        u, l = self._toi()
        return bool(l) and tsumeru(x["question"])[-24:] in tsumeru(u) and narabi(x, [y[2] for y in l])

    def _kaita(self) -> str | None:
        """言葉で答える欄に打ってある字。欄が開いていなければ None"""
        g = [x.w for x in self.gamen()]
        a = next((i for i in range(len(g) - 1, -1, -1) if g[i].strip() == "Your answer:"), None)
        z = next((i for i in range(a or 0, len(g)) if "enter Submit" in g[i]), None)
        return "".join(g[a + 1:z]).strip() if a is not None and z else None

    def kotaeru(self, q: list[dict[str, Any]], k: dict[int, list[int] | str], owatta: bool) -> None:
        ima = lambda: next((i for i, y in enumerate(self._toi()[1]) if y[0]), -1)      # noqa: E731
        for n, x in enumerate(q):
            if not self._deru(lambda x=x: self._kore(x), lambda: self._toi()[1]):
                raise Kotowari("セッションの質問が、画面で見た物と違う", "", n > 0)
            v = k[n]
            kore = lambda x=x: self._kore(x)      # noqa: E731
            if (kaki := self._kaita()) is not None:      # 言葉で答える欄が、開いたままになっている
                if kaki:
                    raise Kotowari(KAKIKAKE)
                self._uchi1("", lambda: self._kaita() == "", "esc")
                matsu(lambda: self._kaita() is None, 12)
            if isinstance(v, str):
                saki = len(self._toi()[1]) - 1
                self.ugokasu(ima, saki)
                self._uchi1("", lambda saki=saki: kore() and ima() == saki, "enter")
                if not matsu(lambda: self._kaita() is not None, 12):
                    raise Kotowari("セッションの質問で、言葉で答える欄が開かなかった")
                if self._kaita():                # 前に書いて閉じた字
                    raise Kotowari(KAKIKAKE)
                yoi = self._kotoba(v, lambda: self._kaita() is not None, lambda: self._kaita() or "")
            elif x.get("multiSelect"):
                for i in v:
                    self.ugokasu(ima, i - 1)
                    if self._toi()[1][i - 1][1] not in ("x", "X", "✓", "✔"):
                        self._uchi1("", lambda i=i: kore() and ima() == i - 1, "space")
                        if not matsu(lambda i=i: self._toi()[1][i - 1][1].strip(), 12):
                            raise Kotowari("セッションの質問で、選んだ印が付かなかった")
                yoi = lambda v=v: kore() and {i + 1 for i, y in enumerate(self._toi()[1]) if y[1].strip()} == set(v)      # noqa: E731
            else:
                self.ugokasu(ima, v[0] - 1)
                yoi = lambda v=v: kore() and ima() == v[0] - 1      # noqa: E731
            self._kimeru(kore, yoi, key="enter")

    def _ichiran(self) -> tuple[list[tuple[bool, str]], list[str]]:
        g = [x.w for x in self.gamen()]
        a = next((i for i in range(len(g) - 1, -1, -1) if g[i].strip() == "Switch Model"), None)
        if a is None:
            return [], []
        z = next((i for i in range(a, len(g)) if re.match(r"\s*(?:Effort\s|▸ )", g[i])), len(g))
        return [(x.lstrip().startswith(">"), re.sub(r"\s*\(current\)|^\s*>?\s*", "", x).strip()) for x in g[a + 3:z] if x.strip() and "──" not in x], g[z:z + 3]

    def _efu(self) -> str:
        """effort の目盛りで、いま選んでいる名前"""
        t = self._ichiran()[1]
        i = t[0].find("◉") if t else -1
        l = [(m.start() + len(m[0]) / 2, m[0]) for m in re.finditer(r"\S+", t[1])] if len(t) > 1 else []
        return min(l, key=lambda x: abs(x[0] - i))[1] if i >= 0 and l else ""

    def kaeru(self, mo: str, na: str, ef: str) -> str:
        self._meirei("/model")
        try:
            if not matsu(lambda: len(self._ichiran()[0]) > 2, 20):
                raise Kotowari("セッションで、モデルの一覧が開かなかった")
            n, _, plan = na.partition(" (")
            for _ in range(24):
                l = self._ichiran()[0]
                i = next((i for i, y in enumerate(l) if y[0]), -1)
                s = next((i for i, y in enumerate(l) if y[1] == n), -1)
                if i < 0:
                    raise Kotowari("ターミナルの一覧を読み取れなかった")
                if i == s:
                    break
                if not self.susumu("up" if 0 <= s < i else "down", lambda: next((y[1] for y in self._ichiran()[0] if y[0]), "")):
                    raise Kotowari(f"ターミナルの一覧に {na} が無い")
            else:
                raise Kotowari(f"ターミナルの一覧に {na} が無い")
            if n == "Orchestrator":              # 考える役のモデルを左右で選ぶ
                p = f"[Gemini {plan.rstrip(')') or 'Carbon'}]"
                yaku = lambda: " ".join(self._ichiran()[1])      # noqa: E731
                for x in ("left", "right"):
                    for _ in range(8):
                        if p in yaku() or not self.susumu(x, yaku, 5):
                            break
                if p not in yaku():
                    raise Kotowari(f"ターミナルの一覧に {na} が無い")
            else:
                for _ in range(8):
                    e = self._efu()
                    if not ef or not e or e == ef:
                        break
                    j = list(EFNA)
                    if not self.susumu("right" if j.index(ef) > j.index(e) else "left", self._efu):
                        break
                if ef and self._efu() != ef:
                    raise Kotowari(f"{na} では、effort の {ef} を選べない")
            self._uchi1("", lambda: any(y[0] and y[1] == n for y in self._ichiran()[0]) and (n == "Orchestrator" or not ef or self._efu() == ef), "enter")
            if not matsu(lambda: self.ran() is not None, 20):
                raise Kotowari("切り替わったかを確かめられなかった", "", True)
            return next((x.w.strip() for x in reversed(self.gamen()) if x.w.strip()), "")
        except (Kotowari, RuntimeError):
            self.tojiru(lambda: self._ichiran()[0])
            raise


TE: dict[str, type[Seki]] = {"Claude": Claude, "Codex": Codex, "Grok": Grok, "agy": Agy}

from kinou import cc_okuri  # noqa: E402,F401  Claude の定義後に登録する
