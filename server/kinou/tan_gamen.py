"""CLI の出力 (エスケープシーケンス) から、ターミナルの画面を組み立てる。字とカーソルだけを持ち、色は捨てる。

Gamen(列, 行).kuwaeru(出力) → CLI からの問い合わせへの答え。ターミナルとして CLI に返す
Gamen.l() → 行ごとの字。Gamen.y・Gamen.x → カーソル
"""
from __future__ import annotations

import codecs
import re
import unicodedata

KUGIRI = re.compile(
    r"\x1b\[(?P<mae>[<-?]*)(?P<su>[0-9;:]*)(?P<naka>[ -/]*)(?P<csi>[@-~])"
    r"|\x1b\](?P<osc>[^\x07\x1b]*)(?:\x07|\x1b\\)"
    r"|\x1b[PX^_].*?\x1b\\"
    r"|\x1b(?P<moji>[ -/]+)(?P<moji2>[0-~])"
    r"|\x1b(?P<esc>[0-OQ-WYZ\\`-~])"
    r"|(?P<sei>[\x00-\x1a\x1c-\x1f\x7f])"
    r"|(?P<ji>[^\x00-\x1f\x7f]+)", re.S)
TOCHUU = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|[ -/]*|[\]PX^_].*)?", re.S)      # 続きが次の出力で届く、書きかけのシーケンス
KEISEN = dict(zip("`afgjklmnopqrstuvwxyz{|}~", "◆▒°±┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·"))      # ESC ( 0 の罫線


def haba(c: str) -> int:
    """字の幅。0 = 前の字に重なる"""
    if c < "\u0300":
        return 1
    if unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in "WF" else 1


class Gamen:
    def __init__(self, retsu: int, gyou: int) -> None:
        self.retsu, self.gyou = retsu, gyou
        self.yomi = codecs.getincrementaldecoder("utf-8")("replace")
        self.nokori = ""
        self.shoki()

    def shoki(self) -> None:
        self.m = [self._kara() for _ in range(self.gyou)]      # マス。全角の 2 マス目は ""
        self.ura: list[list[str]] | None = None      # 別画面 (?1049) の間、元の画面
        self.y = self.x = 0
        self.oru = False                             # 右端まで書いた。次の字で折り返す
        self.ue, self.shita = 0, self.gyou - 1       # スクロールする範囲
        self.tameta: tuple[int, int, bool] = (0, 0, False)
        self.tameta2: tuple[int, int, bool] = (0, 0, False)
        self.app = self.sounyuu = self.genten = False      # 矢印キーの種類 (?1)・挿入 (4)・範囲の中の位置 (?6)
        self.orikaesu = True
        self.kei, self.g = [False, False], 0         # G0・G1 が罫線か
        self.mae = " "
        self.tab = set(range(8, self.retsu, 8))

    def _kara(self) -> list[str]:
        return [" "] * self.retsu

    def l(self) -> list[str]:
        return ["".join(g).rstrip() for g in self.m]

    # ---------- 出力を読む ----------
    def kuwaeru(self, b: bytes) -> bytes:
        w, i, r = self.nokori + self.yomi.decode(b), 0, ""
        self.nokori = ""
        while i < len(w):
            m = KUGIRI.match(w, i)
            if not m:
                if TOCHUU.fullmatch(w, i) and len(w) - i < 1 << 20:
                    self.nokori = w[i:]
                    break
                i += 1                               # 読めない ESC。1 字だけ捨てる
                continue
            i = m.end()
            if m["ji"]:
                self._kaku(m["ji"])
            elif m["sei"]:
                self._sei(m["sei"])
            elif m["csi"]:
                r += self._csi(m["mae"], m["su"], m["naka"], m["csi"])
            elif m["osc"] is not None:
                if m["osc"] in ("10;?", "11;?"):     # 字と背景の色。暗い背景と答える
                    r += f"\x1b]{m['osc'][:2]};rgb:{'ffff/ffff/ffff' if m['osc'][1] == '0' else '0000/0000/0000'}\x1b\\"
            elif m["moji"]:
                if m["moji"] in "()":
                    self.kei["()".index(m["moji"])] = m["moji2"] == "0"
            elif m["esc"]:
                self._esc(m["esc"])
        return r.encode()

    def _kaku(self, w: str) -> None:
        for c in w:
            if self.kei[self.g]:
                c = KEISEN.get(c, c)
            n = haba(c)
            if not n:
                x = self.x if self.oru else self.x - 1
                x -= x > 0 and self.m[self.y][x] == ""
                if x >= 0:
                    self.m[self.y][x] += c
                continue
            if self.oru or n == 2 and self.x == self.retsu - 1:
                if self.orikaesu:
                    self.x = 0
                    self._shita()
                elif n == 2:
                    continue
                self.oru = False
            g = self.m[self.y]
            if self.sounyuu:
                self._okuru(g, self.x, n)
            self._wakeru(g, self.x)
            self._wakeru(g, self.x + n)
            g[self.x:self.x + n] = [c, ""][:n]
            self.mae = c
            self.x += n
            if self.x >= self.retsu:
                self.x, self.oru = self.retsu - 1, True

    def _wakeru(self, g: list[str], x: int) -> None:
        """全角の字の 2 マス目から書くときは、1 マス目も消す"""
        if 0 < x < self.retsu and g[x] == "":
            g[x - 1] = g[x] = " "

    def _okuru(self, g: list[str], x: int, n: int) -> None:
        """x から右を n マス送る。負なら詰める"""
        self._wakeru(g, x)
        if n > 0:
            g[x:x] = [" "] * n
            if g[self.retsu] == "":
                g[self.retsu - 1] = " "
            del g[self.retsu:]
        else:
            self._wakeru(g, min(self.retsu, x - n))
            del g[x:x - n]
            g += [" "] * (self.retsu - len(g))

    def _sei(self, c: str) -> None:
        if c == "\r":
            self.x, self.oru = 0, False
        elif c in "\n\x0b\x0c":
            self._shita()
        elif c == "\b":
            self.x, self.oru = max(0, self.x - 1), False
        elif c == "\t":
            self.x = min((t for t in self.tab if t > self.x), default=self.retsu - 1)
        elif c in "\x0e\x0f":
            self.g = int(c == "\x0e")

    def _shita(self) -> None:
        self.oru = False
        if self.y == self.shita:
            self._suberu(1)
        elif self.y < self.gyou - 1:
            self.y += 1

    def _suberu(self, n: int, ue: int | None = None) -> None:
        """範囲の中を n 行上へ送る。負なら下へ"""
        ue = self.ue if ue is None else ue
        n = max(-(self.shita - ue + 1), min(self.shita - ue + 1, n))
        for _ in range(abs(n)):
            self.m.insert(self.shita if n > 0 else ue, self.m.pop(ue if n > 0 else self.shita))
            self.m[self.shita if n > 0 else ue] = self._kara()

    def _esc(self, c: str) -> None:
        if c == "7":
            self.tameta = (self.y, self.x, self.oru)
        elif c == "8":
            self.y, self.x, self.oru = self.tameta
        elif c in "DE":
            self.x = 0 if c == "E" else self.x
            self._shita()
        elif c == "M":
            self.oru = False
            if self.y == self.ue:
                self._suberu(-1)
            elif self.y:
                self.y -= 1
        elif c == "H":
            self.tab.add(self.x)
        elif c == "c":
            self.shoki()

    def _kesu(self, y: int, a: int, b: int) -> None:
        """y 行の a から b の手前まで"""
        g = self.m[y]
        self._wakeru(g, a)
        self._wakeru(g, b)
        g[a:b] = [" "] * (b - a)

    def _iku(self, y: int, x: int) -> None:
        self.y, self.x, self.oru = max(0, min(self.gyou - 1, y)), max(0, min(self.retsu - 1, x)), False

    def _csi(self, mae: str, su: str, naka: str, c: str) -> str:
        l = [int(x.split(":")[0] or 0) for x in su.split(";")] if su else [0]
        n, k = max(1, l[0]), l[0]
        if naka == "$" and c == "p":                 # この設定に対応しているか。していないと答える
            return f"\x1b[{mae}{k};0$y"
        if naka or mae and c not in "hlcnqJK":
            return ""
        if c in "hl" and mae in ("", "?"):
            for x in l:
                self._settei(mae, x, c == "h")
        elif c == "c":
            return {"": "\x1b[?1;2c", ">": "\x1b[>0;0;0c"}.get(mae, "")
        elif c == "q":
            return "\x1bP>|GoalDesk\x1b\\" if mae == ">" else ""
        elif c == "n":
            return "\x1b[0n" if k == 5 else f"\x1b[{mae}{self.y + 1};{self.x + 1}R" if k == 6 else ""
        elif c in "AF":
            self._iku(max(self.ue if self.y >= self.ue else 0, self.y - n), 0 if c == "F" else self.x)
        elif c in "BEe":
            self._iku(min(self.shita if self.y <= self.shita else self.gyou, self.y + n), 0 if c == "E" else self.x)
        elif c in "Ca":
            self._iku(self.y, self.x + n)
        elif c == "D":
            self._iku(self.y, self.x - n)
        elif c in "G`":
            self._iku(self.y, n - 1)
        elif c == "d":
            self._iku(n - 1 + (self.ue if self.genten else 0), self.x)
        elif c in "Hf":
            self._iku(n - 1 + (self.ue if self.genten else 0), (l[1] if len(l) > 1 else 1) - 1)
        elif c == "J":
            for y in {0: range(self.y + 1, self.gyou), 1: range(self.y), 2: range(self.gyou)}.get(k, range(0)):
                self.m[y] = self._kara()
            if k in (0, 1):
                self._csi("", str(k), "", "K")
        elif c == "K":
            self._kesu(self.y, 0 if k else self.x, self.x + 1 if k == 1 else self.retsu)
        elif c == "X":
            self._kesu(self.y, self.x, min(self.retsu, self.x + n))
        elif c in "@P":
            self._okuru(self.m[self.y], self.x, min(n, self.retsu - self.x) * (1 if c == "@" else -1))
        elif c in "LM" and self.ue <= self.y <= self.shita:
            self._suberu(-n if c == "L" else n, self.y)
            self.x, self.oru = 0, False
        elif c in "ST":
            self._suberu(n if c == "S" else -n)
        elif c == "b":
            self._kaku(self.mae * min(n, self.retsu * self.gyou))
        elif c in "IZ":
            for _ in range(min(n, self.retsu)):
                self.x = min((t for t in self.tab if t > self.x), default=self.retsu - 1) if c == "I" else max((t for t in self.tab if t < self.x), default=0)
        elif c == "r":
            a, b = n - 1, min(self.gyou, l[1] if len(l) > 1 and l[1] else self.gyou) - 1
            if a < b:
                self.ue, self.shita = a, b
                self._iku(a if self.genten else 0, 0)
        elif c == "s":
            self._esc("7")
        elif c == "u":
            self._esc("8")
        elif c == "g":
            self.tab = set() if k == 3 else self.tab - {self.x}
        return ""

    def _settei(self, mae: str, k: int, on: bool) -> None:
        if not mae:
            self.sounyuu = on if k == 4 else self.sounyuu
        elif k == 1:
            self.app = on
        elif k == 6:
            self.genten = on
            self._iku(self.ue if on else 0, 0)
        elif k == 7:
            self.orikaesu = on
        elif k in (47, 1047, 1049) and on != (self.ura is not None):
            if on:
                self.tameta2 = (self.y, self.x, self.oru)
                self.ura, self.m = self.m, [self._kara() for _ in range(self.gyou)]
            elif self.ura is not None:
                self.m, self.ura = self.ura, None
                if k == 1049:
                    self.y, self.x, self.oru = self.tameta2
