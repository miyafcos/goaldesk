"""mycmux の外のターミナル (Windows Terminal・Warp・コンソールなど) で動いている CLI の画面を読み、字を打つ。Windows だけ。

1 つのプロセスは 1 度に 1 つのコンソールにしかつなげないので、soto.py が別のプロセスとして起動し、頼まれるたびにつないで、すぐ離れる。
標準入力に JSON を 1 行ずつ受け、JSON を 1 行ずつ返す。
  {"k": "basho", "pid": 番号}                             映しているターミナルのプログラム名と、ウィンドウの名前
  {"k": "yomu", "pid": 番号}                              画面の字とカーソルの位置と、CLI がまだ受け取っていない打鍵の数。"font": 1 を付けると、先にフォントを直す
  {"k": "font", "pid": 番号}                              フォントを直す (hosoku)。jimae.py が起動した、見えないコンソールだけに使う
  {"k": "utsu", "pid": 番号, "w": 文, "key": キーの名前}    字とキーを打つ
  {"k": "ookisa", "pid": 番号, "haba": 列, "takasa": 行}    ターミナルの大きさを変える。jimae.py が起動した、見えないコンソールだけに使う
どれにも "t" (umare の答え) を付けると、番号が使い回されていないかを確かめる。utsu に "gyou"・"kasoru" (入力欄の行とカーソル) を付けると、そこから変わっていれば打たない
"""
from __future__ import annotations

import ctypes as C
import json
import re
import sys
import time
from collections.abc import Callable
from ctypes import wintypes as W
from typing import Any

FONT = "Consolas"                                # どの Windows にも入っている
KAWATTA = "KAWATTA"                              # 相手が、見ていた物と違うので、何も打っていない
KEY = {"enter": (0x0D, "\r"), "esc": (0x1B, "\x1b"), "up": (0x26, "\0"), "down": (0x28, "\0"), "left": (0x25, "\0"), "right": (0x27, "\0"), "tab": (0x09, "\t"), "space": (0x20, " "), "backspace": (0x08, "\x7f"), "end": (0x23, "\0")}


class Kagi(C.Structure):
    _fields_ = [("osu", W.BOOL), ("n", W.WORD), ("vk", W.WORD), ("sc", W.WORD), ("ji", W.WCHAR), ("st", W.DWORD)]


class Font(C.Structure):
    _fields_ = [("cb", W.ULONG), ("n", W.DWORD), ("ookisa", W._COORD), ("shurui", W.UINT), ("omosa", W.UINT), ("na", W.WCHAR * 32)]


class Nyuu(C.Structure):
    _fields_ = [("ru", W.WORD), ("k", Kagi)]


class Gamen(C.Structure):
    _fields_ = [("ookisa", W._COORD), ("kasoru", W._COORD), ("iro", W.WORD), ("mado", W.SMALL_RECT), ("saidai", W._COORD)]


def tsunagu(k: C.WinDLL, pid: int) -> None:
    k.CreateFileW.restype = W.HANDLE
    k.GetConsoleWindow.restype = W.HWND
    k.FreeConsole()
    if not k.AttachConsole(pid):
        raise OSError(f"AttachConsole {C.get_last_error()}")
    k.SetConsoleCtrlHandler(None, True)              # 相手のコンソールの Ctrl+C を、自分が受けて止まらないように


def hiraku(k: C.WinDLL, na: str) -> W.HANDLE:
    h = k.CreateFileW(na, 0xC0000000, 3, None, 3, 0, None)
    if h in (None, W.HANDLE(-1).value):
        raise OSError(f"{na} {C.get_last_error()}")
    return W.HANDLE(h)


def basho(k: C.WinDLL) -> dict[str, object]:
    """コンソールの見えないウィンドウから、それを映しているターミナルをたどる"""
    u = C.WinDLL("user32", use_last_error=True)
    u.GetAncestor.restype = W.HWND
    h = k.GetConsoleWindow()
    ne = u.GetAncestor(W.HWND(h), 3) if h else None     # GA_ROOTOWNER
    pid, na = W.DWORD(), C.create_unicode_buffer(300)
    if ne:
        u.GetWindowThreadProcessId(W.HWND(ne), C.byref(pid))
        u.GetWindowTextW(W.HWND(ne), na, 300)
    exe, n = C.create_unicode_buffer(1000), W.DWORD(1000)
    k.OpenProcess.restype = W.HANDLE
    p = k.OpenProcess(0x1000, False, pid.value) if pid.value else None
    if p:
        k.QueryFullProcessImageNameW(W.HANDLE(p), 0, exe, C.byref(n))
        k.CloseHandle(W.HANDLE(p))
    ti = C.create_unicode_buffer(600)
    k.GetConsoleTitleW(ti, 600)
    return {"exe": exe.value.replace("\\", "/").rsplit("/", 1)[-1], "pid": pid.value, "mado": na.value, "mieru": bool(ne and u.IsWindowVisible(W.HWND(ne))), "dai": ti.value}


def umare(pid: int) -> int:
    """プロセスが始まった時刻。番号は使い回されるので、同じ物かをこれで見分ける。もう無ければ 0"""
    k = C.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = W.HANDLE
    p = k.OpenProcess(0x1000, False, pid)
    if not p:
        return 0
    t = [W.FILETIME() for _ in range(4)]
    ok = k.GetProcessTimes(W.HANDLE(p), *map(C.byref, t))
    k.CloseHandle(W.HANDLE(p))
    return t[0].dwHighDateTime << 32 | t[0].dwLowDateTime if ok else 0


def ran_naka(l: list[str], y: int) -> bool:
    """行 y が、上下を線で囲んだ入力欄の中か。欄は「❯」で始まり、続きの行は字下げされる。確認の選択肢には、下の線が無い"""
    sen = re.compile(r"\s*[─━]{20,}")
    ue = next((i for i in range(min(y, len(l)) - 1, -1, -1) if sen.match(l[i])), None)
    shita = next((i for i in range(y + 1, len(l)) if sen.match(l[i])), None)
    return ue is not None and shita is not None and bool(re.match(r"\s*[❯›>]", l[ue + 1])) and all(not w.strip() or w.startswith("  ") for w in l[ue + 2:shita])


def onaji(miru: Callable[[], dict[str, Any]], o: dict[str, Any]) -> bool:
    """入力欄の行とカーソルが、頼んだ側の見ていた物と同じか。描いている途中のことがあるので、少しの間は見直す"""
    for _ in range(8):
        g = miru()
        y, x = g["kasoru"]
        y0, x0 = o["kasoru"]
        # 会話が増えて、欄ごと上下にずれるのはよい。番号つきの行は、入力欄の中の箇条書きでなければ、行の位置まで見る (別の確認が、違う高さに同じ字で開く)
        if x == x0 and (g["l"][y] if 0 <= y < len(g["l"]) else "") == o["gyou"] and (y == y0 or re.match(r"\s*[❯›>](?!\s*\d[.)])", str(o["gyou"])) or ran_naka(g["l"], y)):
            return True
        time.sleep(.06)
    return False


def hosoku(k: C.WinDLL) -> dict[str, object]:
    """「●」「↑」「…」を 1 桁で描くフォントにする。日本語の Windows のコンソールは、初めのフォント (ＭＳ ゴシック) だと 2 桁を使う。CLI は 1 桁として列を決めて描くので、あとの字が重なって消える。
    CLI が別画面 (ESC[?1049h) に切り替えると、初めのフォントに戻る。文字コードが Shift_JIS の間は、替えても黙って無視される。だから、起動のすぐあと (soto.py の hosoku) と、画面を読むたびに見る。
    もう描いた字の幅は変わらない"""
    h, f = hiraku(k, "CONOUT$"), Font(C.sizeof(Font))
    if k.GetCurrentConsoleFontEx(h, False, C.byref(f)) and f.na != FONT:
        k.SetCurrentConsoleFontEx(h, False, C.byref(Font(C.sizeof(Font), 0, W._COORD(0, 16), 54, 400, FONT)))
    k.CloseHandle(h)
    return {}


def gyou(k: C.WinDLL, h: W.HANDLE, g: Gamen) -> list[str]:
    """ウィンドウに映っている行。全部を 1 回で読む。1 行ずつ読むと、読んでいる間に CLI が描き直したときに、前の画面と後の画面が混ざる"""
    haba, takasa = g.ookisa.X, g.mado.Bottom - g.mado.Top + 1
    b = (C.c_uint32 * (haba * takasa))()         # CHAR_INFO。下の 16 ビットが字、上の 16 ビットが色と印
    if not k.ReadConsoleOutputW(h, b, W._COORD(haba, takasa), W._COORD(0, 0), C.byref(W.SMALL_RECT(0, g.mado.Top, haba - 1, g.mado.Bottom))):
        raise OSError(f"ReadConsoleOutputW {C.get_last_error()}")
    r = []
    for y in range(takasa):
        w = "".join(chr(z & 0xFFFF) for z in b[y * haba:(y + 1) * haba] if not z & 0x02000000)      # 全角の字は、右半分のマスにも同じ字が入っている
        r.append(re.sub("[\ud800-\udfff\ufffd]+", "🔲", w.replace("\0", "")).rstrip())      # 絵文字は、コンソールからは読めない字で返る
    return r


def yomu(k: C.WinDLL) -> dict[str, object]:
    h, r, mae = hiraku(k, "CONOUT$"), list[str](), None
    for _ in range(6):                           # 字を読む前と後で、カーソルの位置が同じになるまで
        g = Gamen()
        if not k.GetConsoleScreenBufferInfo(h, C.byref(g)):
            raise OSError(f"GetConsoleScreenBufferInfo {C.get_last_error()}")
        ima = (g.ookisa.X, g.mado.Top, g.mado.Bottom, g.kasoru.X, g.kasoru.Y)
        if ima == mae:
            break
        mae, r = ima, gyou(k, h, g)
    k.CloseHandle(h)
    h, n = hiraku(k, "CONIN$"), W.DWORD()
    k.GetNumberOfConsoleInputEvents(h, C.byref(n))
    k.CloseHandle(h)
    return {"l": r, "retsu": g.ookisa.X, "kasoru": [g.kasoru.Y - g.mado.Top, g.kasoru.X], "nokori": n.value}      # nokori = 打ったのに、まだ CLI が受け取っていない分


def utsu(k: C.WinDLL, o: dict[str, object]) -> dict[str, object]:
    h, l = hiraku(k, "CONIN$"), list[Nyuu]()

    def tasu(vk: int, ji: str) -> None:
        for osu in (1, 0):
            l.append(Nyuu(1, Kagi(osu, 1, vk, 0, ji, 0)))
    w = str(o.get("w") or "")
    for c in w:
        for i in range(0, len(b := c.encode("utf-16-le", "surrogatepass")), 2):      # 4 バイトの字は、2 つに分けて渡す
            tasu(0, chr(int.from_bytes(b[i:i + 2], "little")))
    if o.get("key"):
        tasu(*KEY[str(o["key"])])
    n = W.DWORD()
    for i in range(0, len(l), 400):
        a = (Nyuu * len(l[i:i + 400]))(*l[i:i + 400])
        if not k.WriteConsoleInputW(h, a, len(a), C.byref(n)) or n.value != len(a):
            raise OSError(f"WriteConsoleInputW {C.get_last_error()} {n.value}/{len(a)}")
    k.CloseHandle(h)
    return {"n": len(l)}


def ookisa(k: C.WinDLL, o: dict[str, Any]) -> dict[str, object]:
    """画面の大きさと文字コードを決める。映しているウィンドウより小さい控えは作れないので、いったんウィンドウを縮めてから広げる"""
    h, ha, ta = hiraku(k, "CONOUT$"), int(o["haba"]), int(o["takasa"])
    k.SetConsoleOutputCP(65001)                      # 日本語の Windows は初めが Shift_JIS で、UTF-8 で書く CLI の字が化ける
    k.SetConsoleCP(65001)
    k.SetConsoleWindowInfo(h, True, C.byref(W.SMALL_RECT(0, 0, 0, 0)))
    ok = k.SetConsoleScreenBufferSize(h, W._COORD(ha, ta)) and k.SetConsoleWindowInfo(h, True, C.byref(W.SMALL_RECT(0, 0, ha - 1, ta - 1)))
    if not ok:
        raise OSError(f"SetConsoleWindowInfo {C.get_last_error()}")
    k.CloseHandle(h)
    return {}


def main() -> int:
    k = C.WinDLL("kernel32", use_last_error=True)
    for ln in sys.stdin.buffer:
        try:
            o = json.loads(ln)
            if o.get("t") and umare(int(o["pid"])) != o["t"]:
                raise ValueError(f"{KAWATTA} プロセス")
            tsunagu(k, int(o["pid"]))
            if o["k"] == "utsu" and "gyou" in o and not onaji(lambda: yomu(k), o):
                raise ValueError(f"{KAWATTA} 入力欄")
            if o.get("font"):
                hosoku(k)
            r = {"ok": True, **({"utsu": utsu, "ookisa": ookisa}[o["k"]](k, o) if o["k"] in ("utsu", "ookisa") else {"basho": basho, "yomu": yomu, "font": hosoku}[o["k"]](k))}
        except (OSError, KeyError, ValueError) as e:
            r = {"ok": False, "w": f"{type(e).__name__} {e}"}
        k.FreeConsole()
        sys.stdout.buffer.write(json.dumps(r, ensure_ascii=False).encode() + b"\n")
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
