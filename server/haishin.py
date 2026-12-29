"""本物の席とつないだ画面を配るサーバー。この PC の中 (127.0.0.1) だけで待ち、ほかの端末へは tailscale が取り次ぐ。

haishin.py [--port 8997] [--okuranai [--okiba 保存先]]     --okuranai は、席へ何も送らない検査用
画面を開くと合い言葉が埋まり、送る・止めるの頼みは合い言葉が付いた物だけを受ける。
"""
from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import http.client
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import bunrui as BU
import dougu as DO
import hensei as HE
import ki_yomu as KY
import kinou_tsunagu as KT
import kidou
import kishu as KS
import ko_yomu as KD
import kotoba as KO
import kura as KU
import mitodoke as MI
import moderu as MO
import mono_e as ME
import mycmux_yomu as MY
import noko as NO
import naosu as NA
import office as OC
import ryou as RY                                 # kinou/ にある。kinou_tsunagu が、読む場所を足したあとで読む
import tanomi_ban as TB
import todokeru as TO
import tsuchi as TS
import ugoku_seki as US
import zentei as ZE
from okuri_kiroku import matteiru
from okuri_moto import HIRAITA_T

HERE = Path(__file__).resolve().parent
JS = ["dodai.js", "orime.js", "hon.js", "shounin.js", "gamen.js", "fv.js", "office.js", "roku.js", "ki.js", "ugoki.js", "kabe.js", "yoko.js", "kaiwa.js", "kako.js", "goru.js", "okuru.js", "tenpu.js", "akaji.js", "hensei.js", "dougu.js", "osu.js", "settei.js", "settei_ai.js", "settei_skill.js", "ko.js", "seiri.js", "seirian.js", "task.js", "bokan.js", "gorumen.js", "tsukue.js", "taskosu.js", "gosei.js", "hajime.js"]
HOST = {"127.0.0.1", "localhost"}                # ほかに、この PC の Tailscale の名前
MADO = {KS.HONBAN: 8447, KS.KENSA: 8448}                   # tailscale が受けるポート。HTML の置き場 (443) と分けて、そこにある HTML のスクリプトが、この画面を操作できないようにする
DOWNLOAD = Path.home() / "Downloads"               # 裁定シートの「保存」の置き場 (ブラウザで開いたときと同じ)
AIKOTOBA = secrets.token_urlsafe(24)
TSUKAIKATA = HERE.parents[1] / "GoalDesk_使い方_4版.html"      # 使い方のページ。tsukaikata/tsukaikata4.py が作る。無い PC では、リンクを出さない
BOT = 0                                          # bot を動かすサーバー (bot/bot_sv.py) のポート。0 なら、bot の画面は開くが何も出ない
BOOT = secrets.token_hex(4)                       # サーバーを起動し直すと変わる。開いている画面は、それを見て読み直す
SOBA = ME.GAZOU | ME.DOUGA | ME.OTO | {".svg", ".css", ".js", ".mjs", ".woff", ".woff2", ".ttf", ".otf", ".json", ".html", ".htm", ".pdf"}   # HTML の隣から読んでよい物
CSP = "sandbox allow-scripts allow-popups allow-forms allow-modals allow-downloads; default-src 'self' https: data: blob: 'unsafe-inline' 'unsafe-eval'; connect-src 'none'; form-action 'none'"
GB = US.Genba.__new__(US.Genba)
KI: KY.Ki
TD: TO.Todokeru
KN: KT.Kinou
TC: TS.Tsuchi | None = None                       # PC の通知。本番の Windows だけ
TAME: dict[str, tuple[int, bytes]] = {}
TAME_R: dict[str, tuple[int, bytes]] = {}
BAN = TB.Uketsuke()                              # 受けた頼みの番号と、その結果
FUSAGARI = 13                                    # 同じポートのサーバーがもう動いているときの終了コード


def honnin() -> str:
    """この PC の Tailscale の持ち主。ほかの端末からは、同じ人のログインでだけ開ける"""
    return KS.tailscale()[1]


def jibun(h: str) -> bool:
    """この PC の Tailscale の名前か。Tailscale に聞けなければ TORENAI のどれかを出す"""
    return h.endswith(".ts.net") and h == KS.tailscale()[0]


def kumikomu(b: bytes) -> bytes:
    """HTML の成果物に、答えを預かる処理 (頭) と、赤字と保存を外側へ渡す処理 (末尾) を足す"""
    a, z = (b"<script>" + (HERE / n).read_bytes() + b"</script>" for n in ("tana.js", "aka.js"))
    m = re.search(rb"<head(?:\s[^>]*)?>", b[:20000], re.I) or re.search(rb"<!doctype[^>]*>", b[:2000], re.I)
    i = m.end() if m else 0
    return b[:i] + a + b[i:] + b"\n" + z


def hozon(n: str, w: str, mane: bool = False) -> dict[str, Any]:
    """裁定シートの「保存」。同じ名前があれば番号を付け、今ある物は上書きしない"""
    p = Path(re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", n).strip(" ."))
    if p.suffix.lower() not in {".json", ".txt", ".csv", ".tsv", ".md"} or len(p.name) > 160:
        raise ValueError("保存できない名前")
    o = next(x for x in (DOWNLOAD / p.name, *(DOWNLOAD / f"{p.stem} ({i}){p.suffix}" for i in range(1, 1000))) if not x.exists())
    if not mane:
        with open(o, "x", encoding="utf-8", newline="") as f:
            f.write(w)
    return {"ok": True, "n": o.name, "p": o.as_posix()}


# 「開く」で、いつものソフトに渡してよい種類。開くと動き出す物 (.py・.js・.bat・.lnk など) は入れない。fv.js の HIRAKU と同じ物にする
HIRAKU = {".html", ".htm", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".md", ".txt", ".log", ".json", ".mp4", ".mov", ".m4v", ".webm", ".mp3", ".wav", ".m4a"}


def hiraku(k: str) -> dict[str, Any]:
    """Office のほかの成果物を、この PC のいつものソフトで開く"""
    p = Path(KO.FAIRU.get(k, ""))
    if not p.is_file():
        return {"ok": False, "w": "このファイルは、もう無い"}
    if p.suffix.lower() not in HIRAKU:
        return {"ok": False, "w": "この種類のファイルは、ここからは開けない"}
    if not TD.okuranai:
        try:
            KS.hiraku(p)
        except (OSError, subprocess.SubprocessError) as e:
            print("開けない", p.suffix, type(e).__name__, flush=True)
            return {"ok": False, "w": "開けなかった。この種類を開くソフトが決まっていないかもしれない"}
    return {"ok": True}


def naosu(na: str, k: str, o: dict[str, Any]) -> dict[str, Any] | None:
    """Word・Excel・PowerPoint のファイルを直す・1 つ戻す・そのソフトで開く"""
    p = Path(KO.FAIRU.get(k, ""))
    if p.suffix.lower() not in OC.KATA or not p.is_file():
        return {"ok": False, "w": "このファイルは、もう無い"}
    if TD.okuranai and not p.is_relative_to(HERE / "data"):
        return {"ok": False, "w": "いまは確かめ用の画面なので、本物のファイルは直さない"}
    t, l = (float(o["t"]), [[*(str(y) for y in x[:4]), *(float(y) for y in x[4:5])] for x in o["l"]]) if na == "naosu" else (0, [])
    try:
        kyou = NA.soto(p)
        if na == "hiraku":
            if not OC.OF.tojimasu(OC.KATA[p.suffix.lower()]):
                return {"ok": False, "w": "同じソフトで紙面を作っている途中。終わってから、もう一度押す"}
            if not TD.okuranai:
                KS.hiraku(p)
            return {"ok": True, "kyou": int(kyou)}
        r = NA.naosu(p, t, l) if na == "naosu" else NA.modosu(p, *([float(o["nt"])] if o.get("nt") else []))
    except NA.Dame as e:
        return {"ok": False, "w": str(e)}
    except Exception as e:                      # noqa: BLE001  書くのは最後の 1 回の置き換えだけなので、途中で止まれば元のまま
        print("直せない", p.name, type(e).__name__, str(e)[:200], flush=True)
        return {"ok": False, "w": "保存できなかった。元のファイルは変えていない", "aya": type(e).__name__}
    return {"ok": True, "k": KO.fid(str(r.p)) if kyou else k, "t": r.t, "p": r.p.as_posix(), "utsushi": int(kyou), "dame": r.dame, "fuki": r.fuki, "nt": r.nt}


def js(o: Any) -> bytes:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode()


def dougu() -> dict[str, Any]:
    return {**DO.ichiran(GB.z), "hen": HE.ichiran()}


def dgmoto() -> str:
    """skill の一覧を、ページに初めから入れておく。押してから取りに行くと、PC が混んでいるときに何秒も待つ"""
    try:
        return "window.DGMOTO=" + js(dougu()).decode().replace("<", "\\u003c") + ";\n"
    except Exception as e:                       # noqa: BLE001  一覧が無くても、画面は開く。押したときに取りに行く
        print("skill の一覧をページに入れられない", type(e).__name__, e, flush=True)
        return ""


def bot_ga() -> tuple[str, str]:
    """bot の画面の JS と CSS。土台を先に、操作の登録を最後に読む"""
    d = HERE / "bot" / "ga"
    j = sorted((p for p in d.glob("bot_*.js")), key=lambda p: (p.name == "bot_osu.js", p.name != "bot_dodai.js", p.name))
    c = sorted(d.glob("*.css"), key=lambda p: (p.name != "bot.css", p.name))
    return "\n;\n".join(p.read_text(encoding="utf-8") for p in j), "\n".join(p.read_text(encoding="utf-8") for p in c)


def page(ip: bool = False, mac: bool = False, hoka: bool = False) -> bytes:
    """画面 1 枚。iPhone 版は、共通のコードに iPhone だけの並べ方を足す"""
    def r(n: str) -> str:
        return (HERE / n).read_text(encoding="utf-8")
    l = [*JS[:-1], *(["iphone3.js", "goruhyou.js"] if ip else ["goruhyou.js", "gorupc.js"] if (HERE / "gorupc.js").exists() else []), "henji.js", JS[-1]]
    bj, bc = bot_ga()
    h = r("iphone.html" if ip else "pc.html").replace("__CSS__", r("iphone.css" if ip else "pc.css") + "\n" + r("totonoe.css") + "\n" + r("task.css") + "\n" + r("ko.css") + "\n" + ("" if ip else r("henji.css") + "\n") + bc + "\n" + r("settei.css")).replace("__JS__", "window.IE=" + js(Path.home().as_posix()).decode().replace("<", "\\u003c") + ";\n" + dgmoto() + "\n".join(r(n) for n in l) + "\n;" + bj + "\n;" + ("BZ.start();" if BOT else "BZ.S.offline = BZ.S.nashi = true;")).replace("__AIKOTOBA__", AIKOTOBA)
    h = h.replace("<body", '<body data-hoka="1"', 1) if hoka else h
    if not TSUKAIKATA.is_file():
        h = h.replace("</head>", '<style>li:has(>a[href="/tsukaikata"]){display:none}</style></head>', 1)
    return (h.replace("Ctrl+", "⌘+") if mac else h).encode()


def zenbu_kaiwa() -> bytes:
    """会話の一覧 (返事の全文は抜く)。変わっていない会話は、前に作った字を使い回す"""
    with GB.jou:
        l = list(GB.z)
        for i in l:
            v = GB.kver.get(i, 0)
            if TAME.get(i, (-1, b""))[0] != v:
                TAME[i] = (v, js(GB.kaiwa(i)))
        return b"[" + b",".join(TAME[i][1] for i in l) + b"]"


def zenbu_rep(k: str = "") -> bytes:
    """返事の全文。k (会話の番号をコンマでつないだ物) があれば、その分だけ"""
    with GB.jou:
        l = [i for i in dict.fromkeys(k.split(",")) if i in GB.z] if k else list(GB.z)
        so = {s.id: KN.soto.gb for s in list(getattr(KN.soto.gb, "seki", {}).values()) if s.id in KN.soto.gb.z}      # GoalDesk が起動して開いている会話。本体の方は、最大 1 分遅れている
        for i in l:
            # claude-codex は一言を最終報告と差し替えると、件数が同じまま本文だけ変わる。
            g = so.get(i, GB)
            n = g.kver.get(i, 0) if g.z[i].get("ai") == US.AS.CC else len(g.z[i]["rep"])
            if TAME_R.get(i, (-1, b""))[0] != n:
                TAME_R[i] = (n, js(i) + b":" + js(g.z[i]["rep"]))
        return b"{" + b",".join(TAME_R[i][1] for i in l) + b"}"


def kaiwa_ima(i: str) -> MI.Kaiwa:
    """会話 i の、いまの様子"""
    s = TD._seki(i) or KN.soto.kore(i)
    k, hiraita = s.k if s else None, HIRAITA_T.get(str(s.g.get("session_id") or ""), 0.0) if s else 0.0
    l = [z for z in (GB.z.get(i), getattr(KN.soto.gb, "z", {}).get(i)) if z] or [(s.kari if s else {}) or {}]      # 同じ会話を mycmux と外のターミナルの両方で開いたことがあると、どちらのまとめにも、もう一方で言った言葉が無い
    say = sorted({(y[0], y[1]): y for z in l for y in list(z.get("say") or [])}.values(), key=lambda y: y[0]) if len(l) > 1 else list(l[0].get("say") or [])
    say = [[*y, w] if (w := KU.NAMA.get((str(l[0].get("id") or ""), y[0], y[1]))) else y for y in say]      # 長い物には、全文を付ける
    return MI.Kaiwa(say, (not k.owatta if k else False) if s else None, bool(GB.b and GB.cli) or not GB.iru(), bool(k and k.tometa), k.saigo if k else 0.0, max((x[0] for z in l for x in list(z.get("rep") or [])[-5:] if len(x) < 3), default=-1e18), hoka=KU.HOKA.get(str(l[0].get("id") or ""), ()),
                    retsu=lambda w: matteiru(k.path, k.path.stat().st_size, w, hiraita * 1000) if s and k and US.AS.claude_gata(s.ai) else 0, hiraita=hiraita)


def hajimatta(pty: str, t: float) -> bool:
    """時刻 t に頼んで開いたセッション pty で、会話が始まったか。閉じた物も、もう待たない"""
    s = next((s for g in (GB, KN.soto.gb) for s in list(getattr(g, "seki", {}).values()) if s.g["session_id"] == pty), None)
    return pty in GB.tojita or pty in getattr(KN.soto.gb, "tojita", ()) or bool(s and s.k and s.k.saigo > t - 5) or any(h.get("p") == pty and (GB.z.get(i) or {}).get("rep") for i, h in list(GB.tanomi.items()))


def ji(o: Any) -> Any:
    """半分に切れた絵文字を、字にできる字に置き換える。1 つでも残ると、ファイルにも画面にも書けない"""
    if isinstance(o, str):
        return o.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return {ji(k): ji(v) for k, v in o.items()} if isinstance(o, dict) else [ji(x) for x in o] if isinstance(o, list) else o


HK = MI.Hikae(None, kaiwa_ima, hajimatta)        # 送った文の控え


BUHIN = re.compile(r"/(?:_?scripts?|skills)/.+\.(?:pdf|html?|xls[xm]?|doc[xm]?|ppt[xm]?|png|jpe?g|webp|svg)$", re.I)


def hajime() -> bytes:
    with GB.jou:
        v = GB.ver
        k = zenbu_kaiwa()
    a = {"v": v, "now": time.time(), "base": KU.BASE, "ki": KI.yomu(), "an": {i: n for i, n, _ in BU.kimari()}, "mane": int(TD.okuranai), "e": ME.EDGE.n, "erabu": MO.ichiran(),
         "bu": [i for i, p in list(KO.FAIRU.items()) if BUHIN.search(p)]}      # 数えている間に、席の見回りが 1 件足すことがある
    return js(a)[:-1] + b',"kaiwa":' + k + b"}"


class Sv(ThreadingHTTPServer):
    request_queue_size = 256                     # 絵を一度に何十枚も取りに来る
    daemon_threads = True
    allow_reuse_address = KS.MAC                 # Windows では、これを許すと同じポートに 2 つのサーバーが立ち、1 回の頼みが 2 回動くことがある

    def server_bind(self) -> None:
        KS.hitori_port(self.socket)
        super().server_bind()

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):      # 画面を閉じると、つないだままの接続が切れる。失敗ではないので、記録に書かない
            super().handle_error(request, client_address)


class Uke(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "makaseta"

    def log_message(self, *a: Any) -> None:
        pass

    # ---------- 返す ----------
    def dasu(self, b: bytes, ty: str = "application/json; charset=utf-8", st: int = 200, tame: int = 0, **h: str) -> None:
        soto = "X-Forwarded-For" in self.headers
        if soto and len(b) > 1400 and "gzip" in (self.headers.get("Accept-Encoding") or "") and re.match(r"text|application/json", ty):
            b, h = gzip.compress(b, 4), {**h, "Content-Encoding": "gzip"}
        self.send_response(st)
        self.send_header("Content-Type", ty)
        if st != 304:
            self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", f"private, max-age={tame}" if tame else "private, no-cache" if "ETag" in h else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in h.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def dame(self, st: int = 404, w: str = "") -> None:
        self.dasu(js({"ok": False, "w": w}), st=st)

    def monban(self, fairu: bool = False) -> bool:
        """よそのページからの頼みを断る。ファイルの中から読む絵や字は、番号を知っている物だけなので通す"""
        if self.command in ("GET", "HEAD") and (self.headers.get("Content-Length", "0") != "0" or self.headers.get("Transfer-Encoding")):
            self.close_connection = True         # 読まない本文を、次の頼みとして読まない
        h, _, po = (self.headers.get("Host") or "").lower().partition(":")
        try:
            if h not in HOST and not jibun(h):
                self.dame(403, "このアドレスからは開けない")
                return False
            hito = honnin() if "X-Forwarded-For" in self.headers or h not in ("127.0.0.1", "localhost") else None      # Tailscale を通って来た物は、持ち主だけ
        except KS.TORENAI:                       # サーバーを起動したすぐあとで、まだ Tailscale に聞けていない。画面は、503 なら少し待って頼み直す
            self.dame(503, "Tailscale から返事が無い。少し待って開き直してほしい")
            return False
        m = MADO.get(self.server.server_address[1])      # type: ignore[index]
        if h.endswith(".ts.net") and m and po != str(m):
            if self.command == "GET" and urlsplit(self.path).path in ("", "/"):      # 前のアドレス
                self.dasu(b"", "text/plain", 302, Location=f"https://{h}:{m}/{'?' + q if (q := urlsplit(self.path).query) else ''}")
            else:
                self.dame(403, "この画面のアドレスが変わった。開き直してほしい")
            return False
        if hito is not None and (self.headers.get("Tailscale-User-Login") or "").lower() != hito:      # 名前は Tailscale が付ける
            self.dame(403, "この端末からは開けない")
            return False
        if not fairu and self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none") and self.headers.get("Sec-Fetch-Mode") != "navigate":
            self.dame(403, "よそのページからは読めない")
            return False
        return True

    def hoka(self) -> bool:
        """別の PC や iPhone で開いているか。この PC のファイルを、この PC の Word などで開くボタンを出すかを決める"""
        try:
            return (x := self.headers.get("X-Forwarded-For") or "") != "" and x not in KS.tailscale()[2]
        except KS.TORENAI:
            return True

    def bot(self, b: bytes | None = None) -> None:
        """bot の画面の頼みを、bot を動かすサーバーに渡す。端末と合い言葉は、ここまでに確かめてある"""
        c = http.client.HTTPConnection("127.0.0.1", BOT, timeout=60)
        try:
            if not BOT:
                raise ConnectionRefusedError
            c.request(self.command, self.path, b, {"X-Aikotoba": AIKOTOBA})
            with c.getresponse() as r:
                st, d, ty = r.status, r.read(), r.headers["Content-Type"]
        except (OSError, http.client.HTTPException) as e:      # つながらなかったのなら、頼みは届いていない
            return self.dasu(js({"ok": False, "w": "bot のサーバーにつながらない", **({"wakaranai": 1} if b is not None and not isinstance(e, ConnectionRefusedError) else {})}), st=502)
        finally:
            c.close()
        self.dasu(d, ty, st, tame=86400 if st == 200 and self.path.startswith("/bot_kao/") else 0)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        u = urlsplit(self.path)
        p, q = unquote(u.path), {k: v[0] for k, v in parse_qs(u.query).items()}
        if p == "/api/settei/skill" and "iPhone" in (self.headers.get("User-Agent") or ""):
            q["tan"] = "iPhone"
        if not self.monban(p.startswith("/f/")):
            return
        try:
            self.michi(p, q, u.query)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:                  # noqa: BLE001
            print("返せなかった", p[:80], type(e).__name__, e, flush=True)
            try:
                self.dame(500, "読めなかった")
            except OSError:
                pass

    @staticmethod
    def hiraiteru() -> list[tuple[str, str]]:
        """開いている会話の (AI, 記録のファイル)。外のターミナルの会話も入る"""
        return [(k[2], str(k[1])) for g in (GB, KN.soto.gb) for s in list(g.seki.values()) if (k := KD.kaiwa(s.id)) and k[1]]

    def michi(self, p: str, q: dict[str, str], u: str = "") -> None:
        moto = p.startswith("/moto/api/")            # 決めた分を重ねる前のデータ。kinou/ が、このサーバーの中から読む
        if moto:
            p = p[5:]
        if p in ("", "/"):
            # 同じアドレスで、iPhone には iPhone 版を出す。PC で iPhone 版を見るときは ?ip、逆は ?pc
            e, ua = u.split("&"), self.headers.get("User-Agent") or ""
            self.dasu(page("ip" in e or ("pc" not in e and "iPhone" in ua), "Macintosh" in ua, self.hoka()), "text/html; charset=utf-8", Content_Security_Policy="default-src 'self' 'unsafe-inline' data: blob:; frame-src 'self' blob:; form-action 'self'; frame-ancestors 'none'")
        elif p in ("/icon.svg", "/icon-180.png", "/favicon.ico"):    # タブとホーム画面のアイコン。元の絵は makaseta-ios の scripts/icon.png
            self.dasu((HERE / p[1:]).read_bytes(), {"svg": "image/svg+xml", "ico": "image/x-icon"}.get(p[-3:], "image/png"), tame=86400)
        elif p == "/tsukaikata":
            f = TSUKAIKATA
            self.dasu(f.read_bytes(), "text/html; charset=utf-8", Content_Security_Policy="default-src 'self' 'unsafe-inline' data:; frame-ancestors 'none'") if f.is_file() else self.dame(404, "使い方のページが見つからない")
        elif p == "/api/ima":
            mi = [] if moto else HK.ima()            # 席の様子より先に取る。あとに取ると、文が控えからも会話からも消える一瞬がある
            r = GB.ima(int(q.get("v") or 0))
            if moto:
                return self.dasu(js({**r, "boot": BOOT}))
            KN.ima(r, int(q.get("s") or 0), int(q.get("t") or 0))
            if TC and q.get("mie"):              # PC の画面が見えている
                TC.mieta = time.time()
            r["mi"] = mi
            n = int(q.get("e") or 0)
            if ME.EDGE.n > n:
                r["e"], r["dekita"] = ME.EDGE.n, [k for i, k in list(ME.EDGE.dekita) if i > n]
            r["boot"] = BOOT
            r["mt"] = {}                             # 開いているファイルが、書き換わっていないか。X: と G: は、聞くだけで取りに行くことがあるので見ない
            for k in (q.get("m") or "").split(",")[:3]:
                with contextlib.suppress(OSError):   # 保存の途中では、名前が一瞬空く
                    if k in KO.FAIRU and not KS.kyouyuu(Path(KO.FAIRU[k])):
                        r["mt"][k] = Path(KO.FAIRU[k]).stat().st_mtime
            self.dasu(js(r))
        elif p == "/api/kekka":                      # 送った頼みの結果。返事が途中で切れたときに、画面と bot (bot/sv/bot_tsunagi.py) が聞き直す。aru = 聞かれる前に受けていた
            ban = (q.get("ban") or "")[:64]
            aru = ban in BAN.d or HK.tochuu(ban)
            r = self.mitodoketa(ban, BAN.kekka(ban, float(q.get("t") or 0))) if ban else None
            self.dasu(js({"aru": int(aru), "r": None if HK.tochuu(ban) else r}))      # 送り直した先が、まだ途中のこともある
        elif p == "/api/hajime":
            self.dasu(hajime() if moto else KN.hajime())
        elif p == "/api/nagare":
            self.dasu(js({**KN.soto.gb.nagare(), **GB.nagare()}))
        elif p == "/api/rep":
            b = zenbu_rep(q.get("k") or "")
            if not q.get("k"):
                return self.dasu(b)
            tag = f'"{hashlib.blake2b(b, digest_size=12).hexdigest()}"'      # 中身が前と同じなら、本文を送らない (遅い回線の iPhone のため)
            nashi = self.headers.get("If-None-Match") == tag
            self.dasu(b"" if nashi else b, st=304 if nashi else 200, ETag=tag)
        elif m := re.fullmatch(r"/api/mono/([0-9a-f]{10})", p):
            if m[1] not in KO.FAIRU:
                return self.dame()
            if "moto" in q:                          # 手元のコピーの、元のファイルが書き換わったか
                return self.dasu(js({"moto": int(NA.moto_kawatta(Path(KO.FAIRU[m[1]])))}))
            if "matsu" in q:                         # Word などが紙面を組み終わるまで待つ
                OC.matsu(m[1], 25)
            self.dasu(js(ME.kuwashiku(m[1], "saki" in q, "kami" in q)))
        elif m := re.fullmatch(r"/t/([0-9a-f]{10})\.jpg", p):
            o = ME.chiisai(m[1])
            self.dasu(o.read_bytes(), "image/jpeg", tame=3600) if o else self.dame(404, "まだ")
        elif m := re.fullmatch(r"/T/([0-9a-f]{10})\.jpg", p):
            o = ME.ookii(m[1])
            self.dasu(o.read_bytes(), "image/jpeg", tame=60) if o else self.dame(404, "まだ")
        elif m := re.fullmatch(r"/g/(\w+)\.jpg", p):
            b = KY.gazou().get(m[1])
            self.dasu(b, "image/jpeg", tame=86400) if b else self.dame()
        elif m := re.fullmatch(r"/p/([0-9a-f]{10})/(\d+)\.jpg", p):
            o = ME.peeji(m[1], int(m[2]), haba=2800 if q.get("w") == "2800" else 1400) if m[1] in KO.FAIRU else None
            self.dasu(o.read_bytes(), "image/jpeg", tame=3600) if o else self.dame()
        elif p == "/api/ko":                         # セッションが動かした子の一覧と、子 1 つの会話
            r = KD.hitori(q.get("s") or "", q["i"], int(q.get("n") or 0)) if q.get("i") else KD.kotaeru(q.get("s") or "", q.get("v") or "")
            self.dasu(js(r)) if r else self.dame(404, "この記録は見つからない")
        elif p == "/api/ryou":                       # 開いている会話の、CTX と総額
            k = KD.kaiwa(q.get("s") or "")
            r = RY.ima(k[2], str(k[1])) if k and k[1] else None
            self.dasu(js(r)) if r else self.dame(404, "この会話の、使った量は分からない")
        elif p == "/api/dougu":
            self.dasu(js(dougu()))
        elif p == "/api/waku":
            self.dasu(js(KN.waku_ima()))
        elif p == "/api/zentei":
            self.dasu(js(ZE.zentei([z for i in dict.fromkeys((q.get("k") or "").split(",")) if (z := KD.hiraki_matome(i) or next((s.kari for g in (GB, KN.soto.gb) for s in list(g.seki.values()) if s.id == i and s.kari), None))])))
        elif p == "/api/gamen":
            r = (not moto and KN.gamen(q.get("s") or "")) or TD.gamen(q.get("s") or "")
            self.dasu(js(r)) if r else self.dame(404, "このセッションは、もう開いていない")
        elif m := re.fullmatch(r"/e/([0-9a-f]{8})/(\d+)\.jpg", p):
            self.seki_e(m[1], int(m[2]))
        elif m := re.fullmatch(r"/f/([0-9a-f]{10})/(.*)", p):
            self.fairu(m[1], m[2], "aka" in q)
        elif p.startswith(("/api/bot", "/bot_kao/")) and not moto:
            self.bot()
        elif x := KN.yomu(p, q):
            self.dasu(*x)
        else:
            self.dame()

    def seki_e(self, i: str, at: int) -> None:
        """席が開いた画像。会話の記録の中から取り出す"""
        k, x = next(((s.k, y) for g in (GB, KN.soto.gb) for s in list(g.seki.values()) if s.id == i and s.k for y in list(s.k.te) if y.e and y.e[0] == at), (None, None))
        b = k.gazou(x) if k and x else None
        self.dasu(ME.seki_e(b), "image/jpeg", tame=86400) if b else self.dame()

    def fairu(self, k: str, na: str, aka: bool = False) -> None:
        """実物のファイル。HTML の隣にある絵や字も出す。親より上と、見せない場所は出さない"""
        if k not in KO.FAIRU:
            return self.dame()
        moto = Path(KO.FAIRU[k])
        p = moto if na in ("", moto.name) else (moto.parent / na)
        if p != moto:
            p = p.resolve()
            if not p.is_relative_to(moto.parent.resolve()) or p.suffix.lower() not in SOBA or KO.DAME_BASHO.search(str(p)) or moto.suffix.lower() not in (".html", ".htm"):
                return self.dame()
        if not p.is_file():
            return self.dame()
        s = p.suffix.lower()
        ty = {".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}.get(s) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        aka = aka and p == moto and s in (".html", ".htm")
        # 変わっていないファイルは、開き直しても読み直さない (遅い回線の iPhone のため)
        tag = f'"{p.stat().st_mtime_ns:x}-{p.stat().st_size:x}{f"-{max((HERE / x).stat().st_mtime_ns for x in ('aka.js', 'tana.js')):x}" if aka else ""}"'
        h = {"ETag": tag, **({"Content_Security_Policy": CSP} if s in (".html", ".htm", ".svg") else {})}
        if self.headers.get("If-None-Match") == tag:
            return self.dasu(b"", ty, 304, **h)
        n, m = p.stat().st_size, re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if m and (m[1] or m[2]):
            a = int(m[1]) if m[1] else max(0, n - int(m[2]))
            b = min(n - 1, int(m[2]) if m[1] and m[2] else n - 1, a + 8_000_000)
            if a >= n:
                return self.dame(416)
            with open(p, "rb") as f:
                f.seek(a)
                return self.dasu(f.read(b - a + 1), ty, 206, Content_Range=f"bytes {a}-{b}/{n}", Accept_Ranges="bytes", **h)
        if aka:
            return self.dasu(kumikomu(p.read_bytes()), ty, **h)
        if n > 300_000_000:
            return self.dame(413, "大きすぎる")
        self.dasu(p.read_bytes(), ty, Accept_Ranges="bytes", **h)

    # ---------- 送る ----------
    def do_POST(self) -> None:
        w, p = self.headers.get("Content-Length") or "", urlsplit(self.path).path
        if not w.isdecimal() or not 0 < int(w) <= (25_000_000 if p == "/api/gazou" else 3_000_000) or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self.dame(413, "長すぎる")
        b = self.rfile.read(int(w))
        if not self.monban():
            return
        if p == "/api/ai":                       # セッションの中の AI が打つコマンド。合い言葉の代わりに、起動するときに渡した値を見る
            if not KN.ai.dare(self.headers.get("X-Seki") or ""):
                return self.dame(403, "GoalDesk が起動したセッションの中からだけ使える")
        elif not secrets.compare_digest(self.headers.get("X-Aikotoba") or "", AIKOTOBA):
            return self.dame(403, "画面を開き直してほしい")
        if p == "/api/bot":
            try:
                return self.bot(b)
            except OSError:                      # 返事の途中で切れた。画面は、同じ番号で聞き直す
                self.close_connection = True
                return
        if p == "/api/gazou":                    # 貼った画像。中身だけが届く
            return self.dasu(js(KN.gazou(b)))
        try:
            o = json.loads(b)
        except ValueError:
            o = None
        if not isinstance(o, dict):
            return self.dame(400, "頼みの形が違う")
        if p == "/api/ai":
            o["oya"] = self.headers.get("X-Seki")
        if p.startswith("/api/settei/"):
            if not o.get("ban"):
                return self.dame(400, "頼みの番号が無い")
            o["tan"] = "iPhone" if "iPhone" in (self.headers.get("User-Agent") or "") else "PC"
        r = self.ichido(p, o)
        try:
            self.dasu(js(r)) if r else self.dame()
        except OSError:                          # 返事の途中で切れた。画面は、同じ番号で頼み直す
            self.close_connection = True

    def ichido(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        """同じ番号 (ban) の頼みは 1 回だけ動かし、2 回目からは 1 回目の結果を返す。画面は、返事が来なければ、同じ番号で頼み直す。
        uketenai = まだ受けていないか、終わっていない。画面は、少し待って、同じ番号で頼み直す"""
        o = ji(o)
        ban = str(o.get("ban") or "")[:64]
        itsu = o.get("itsu")                      # 画面で押した時刻
        y, hajimete = BAN.ukeru(ban, float(itsu) if isinstance(itsu, (int, float)) else 0.0)
        if not y:
            return {"ok": False, "uketenai": 1, "w": "サーバーを入れ直しているところ。少し待ってから、もう一度押す"}
        if not hajimete:
            return self.mitodoketa(ban, y.r) if y.sumi.wait(240) else {"ok": False, "wakaranai": 1, "uketenai": 1, "w": "まだ終わっていない"}
        r: dict[str, Any] | None = {"ok": False, "wakaranai": 1, "w": "サーバーの処理が途中で止まった"}
        t, keika = time.time(), ""
        MY.TOMARI.uketa = t
        try:
            r = self.uketoru(p, o)
            keika = str(r.pop("keika", "")) if r else ""
        except Exception:                        # noqa: BLE001  席に渡したあとの失敗もあるので、送れなかったとは言い切らない
            traceback.print_exc()
        BAN.sumu(ban, y, r)
        if r and p.startswith("/api/settei/"):
            print(p, r.get("ok"), r.get("k"), flush=True)
        elif r and "yonda" not in p and p not in ("/api/seiri", "/api/seirian", "/api/bunkatsu"):      # 届いたかどうかだけを残す。書いた言葉は残さない
            print(time.strftime("%m/%d %H:%M:%S"), p, o.get("s") or r.get("id") or "", r.get("ok"), TB.riyuu(r), r.get("aya") or "", f"({keika or f'{time.time() - t:.1f} 秒'})", flush=True)
        return r

    @staticmethod
    def mitodoketa(ban: str, r: dict[str, Any] | None) -> dict[str, Any] | None:
        """頼み ban の結果 r を、送った文の控えで新しくする。サーバーが途中で止まった物でも、会話の記録に出ていれば届いている。ほかの端末で送り直した・消した物もある"""
        y = None if r and r.get("ok") else HK.kekka(ban)
        return y if y and (not r or y["ok"] or y.get("keshita")) else r

    def uketoru(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        s = str(o.get("s") or "")
        if p == "/api/settei/tomeru":
            return KN.settei.tomeru(self.uketoru)
        if p == "/api/mitodoke":                 # 届かなかった文を、会話から消す
            return HK.kesu(str(o["ban0"]))
        if p == "/api/tomeru":
            r = {"ok": True, "w": "止めた"} if HK.yameru(s) else self.suru(p, o)
            if r and r.get("ok") and r["w"] == "止めた":      # 「ちょうど終わった所だった」なら、列の文は、このあと読まれる
                HK.tometa(s, str(o.get("modosu") or ""), str(r.get("modoshi") or ""))
            return r
        if p == "/api/arau" and o.get("modosu") and (r := self.suru(p, o)):      # 止めたら欄に戻っていた文を、消した
            if r.get("ok"):
                HK.tometa(s, str(o["modosu"]), "")
            return r
        if p not in ("/api/okuru", "/api/tanomu"):
            return self.suru(p, o)
        ban, mata = str(o.get("ban") or "")[:64], str(o.get("mata") or "")
        if ban and (r := HK.kekka(ban)):         # サーバーが起動し直したあとに、同じ番号がもう一度届いた
            return r
        if mata:                                 # 届かなかった文を、もう一度送る
            x = HK.miru(mata)
            if not x:
                r = HK.kekka(mata)
                return r if r and r["ok"] else {"ok": False, "w": MI.MOU, "yame": 1}
            p, o = x[0], {**x[1], **{k: o[k] for k in ("ban", *(["tsu"] if x[0] == "/api/okuru" else [])) if k in o}}
            if s and p == "/api/okuru" and not TD._seki(s) and not KN.soto.kore(s) and s in GB.z:      # そのあとで閉じていれば、会話を開き直して渡す
                p, o = "/api/tanomu", {"ban": o.get("ban"), "w": o["w"], "waza": o.get("waza") or "", "hen": o.get("hen"), "tsuzuki": s, "n": str(GB.z[s].get("t") or "")}
        moto = dict(o)
        try:
            w = hensei(o) if o.get("hen") else ""
        except Exception as e:                   # noqa: BLE001  まだ何も渡していない。控えに残すために、断られたのと同じに扱う
            traceback.print_exc()
            w = f"編成のファイルを作れなかったので、送らなかった ({type(e).__name__})"
        return HK.todokeru(p, moto, (lambda: {"ok": False, "w": w}) if w else (lambda: self.suru(p, o)), BAN.owari, mata)      # 編成で断られた文も、控えに残す

    def suru(self, p: str, o: dict[str, Any]) -> dict[str, Any] | None:
        if (r := KN.ukeru(p, o)) is not None:
            return r
        s = str(o.get("s") or "")
        if p == "/api/hensei":
            return HE.nokosu(str(o.get("i")), o.get("h"))
        if s and p not in ("/api/yonda", "/api/nazukeru") and TD.futatsu(s):
            return {"ok": False, "w": TO.FUTATSU}
        if p == "/api/okuru" and s in GB.nemu and not TD._seki(s):      # 休止した席。ふだんは KN が済ませる
            return KN.dare(s).tanomu(str(o["w"]), na=str((GB.z.get(s) or {}).get("t") or ""), tsuzuki=s, waza=str(o.get("waza") or ""))
        if p == "/api/okuru":
            return TD.okuru(s, str(o["w"]), str(o.get("waza") or ""))
        if p == "/api/kotaeru":
            return TD.kotaeru(s, str(o["toi"]), o["k"])
        if p == "/api/tomeru":
            return TD.tomeru(s, str(o.get("modosuw") or ""))
        if p == "/api/yonda":
            GB.yomi(s, float(o["at"]))
            return {"ok": True}
        if p == "/api/hozon":
            return hozon(str(o["n"]), str(o["w"]), TD.okuranai)
        if p == "/api/tanomu":
            tsuke = o.get("_tsuke") or o.setdefault("_tsuke", KN.tsuke_mae(o))      # セッションが開くのを待つ間に、付けるタスクを選び始める。自動でやり直しても、AI に聞くのは 1 回だけ
            r = KN.dare(str(o.get("tsuzuki") or "")).tanomu(str(o["w"]), str(o.get("g") or ""), str(o.get("n") or ""), str(o.get("ai") or "Claude"), str(o.get("mo") or ""), str(o.get("ef") or ""), str(o.get("tsuzuki") or ""), str(o.get("waza") or ""), str(o.get("gna") or ""), o.get("hen"))
            tsuke(r)
            return r
        if p == "/api/meirei":
            return TD.meirei(s, str(o["w"]))
        if p == "/api/nazukeru":
            return TD.nazukeru(s, str(o["n"]))
        if p == "/api/tojiru":
            return TD.tojiru(s)
        if p == "/api/hiraku" and Path(KO.FAIRU.get(str(o["k"]), "")).suffix.lower() not in OC.KATA:
            return hiraku(str(o["k"]))
        if p in ("/api/naosu", "/api/modosu", "/api/hiraku"):
            return naosu(p[5:], str(o["k"]), o)
        if p == "/api/kaeru":
            return TD.kaeru(s, str(o["mo"]), str(o.get("ef") or ""))
        if p == "/api/kagi":
            r = TD.kagi(s, str(o["k"]), str(o["mi"]), str(o.get("mo") or ""))
            KN.oshita(s, r)
            return r
        if p == "/api/arau":
            return TD.arau(s, str(o["mi"]))
        return None


def hensei(o: dict[str, Any]) -> str:
    """編成の付いた頼みを、担当と進め方のファイルを読ませる文に替える。渡せないときは、その理由。
    新しいセッションには、控えに残す文と分けて渡す (o["hen"] = (ファイルを読ませる文, mycmux の引数))"""
    i = str(o.get("s") or o.get("tsuzuki") or "")
    x = (KN.soto.kore(i) or TD._seki(i)) if i else None
    ai = x.ai if x else (GB.z.get(i) or {}).get("ai") or "Claude" if i else str(o.get("ai") or "Claude")
    if ai != "Claude":
        return f"編成は Claude のセッションが進める。{ai} のセッションには渡せない"
    try:
        h = HE.tadasu(o["hen"])
    except ValueError as e:
        return str(e)
    if (HE.tsukau(h, "Codex") or any(US.AS.codex_waku(a[0], a[1]) for a in HE.tsukau(h, US.AS.CC))) and not TD.okuranai and (w := KN.codex_dame()):
        return w + "、この編成は始めていない。編成から Codex と claude-codex を外すと始められる"
    if not str(o.get("w") or "").strip() and not o.get("waza"):
        return "頼む文が空"
    w = HE.kaku(h)[1]
    if i:
        o["w"] = f"{o['w']}\n\n{w}".strip()
        del o["hen"]
    else:
        o["hen"] = (w, HE.hiku(h))
    return ""


def mihari(sv: Sv, f: Path) -> None:
    """kidou.py が印 f を置いたら、新しい頼みを断り、席に送っている途中の物と保存の途中の物を終えてから止まる"""
    while not f.exists():
        time.sleep(.3)
    with BAN.jou:
        BAN.owari.set()
    for _ in range(100):                         # 受け取った返事。印を置いた側がまだ閉じていないと、一瞬は消せない
        with contextlib.suppress(PermissionError):
            f.unlink(missing_ok=True)
            break
        time.sleep(.05)
    t = time.time()
    while BAN.tochuu and time.time() - t < 480:     # mycmux が応えない間の 1 通は、7 分近くかかることがある (todokeru.MATSU)
        time.sleep(.1)
    time.sleep(.3)                               # 終わった頼みの返事を返し切る
    sv.shutdown()


def main() -> None:
    global KI, TD, KN, HK, TC, BOT
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=KS.HONBAN)
    a.add_argument("--okuranai", action="store_true")
    a.add_argument("--okiba", type=Path)
    a.add_argument("--bot", type=int)           # bot を動かすサーバーのポート。書かなければ、本番だけが 8975 につなぐ
    x = a.parse_args()
    if x.okiba is not None and not x.okuranai:
        a.error("--okiba は --okuranai と一緒に指定する")
    if x.port == KS.HONBAN and "GOALDESK_NISE_KUCHI" in os.environ:
        a.error("本番では偽の口を指定できない")
    DO.okiba(x.okiba)
    BOT = x.bot if x.bot is not None else 8975 if x.port == KS.HONBAN and not x.okuranai else 0
    sys.stdout.reconfigure(encoding="utf-8")    # type: ignore[union-attr]
    t = time.time()
    if x.okuranai:
        d = (x.okiba or HERE / "data" / "tameshi_of") / "claude-codex"
        for a in (US.AS, KT.SO.AS):
            a.NE[a.CC] = d
    MO.cc_yomu(US.AS.NE[US.AS.CC])
    GB.__init__()                               # type: ignore[misc]
    GB.yomudake = x.okuranai
    if x.okuranai:                              # 検査用: 直してよいコピーに番号を付ける
        for f in (HERE / "data" / "tameshi_of").glob("*.*"):
            KO.fid(str(f))
    KI, TD = KY.Ki(GB), TO.Todokeru(GB, x.okuranai)
    KN = KT.Kinou(x.port, x.okuranai, x.port == KS.HONBAN, hajime, TD, okiba=x.okiba)
    GB.noko = NO.Noko(GB, KN.soto.gb)
    KD.tsunagu(GB, KN.soto, not x.okuranai, not x.okuranai and x.port == KS.HONBAN or bool(os.environ.get("GOALDESK_KO_KIKU")))
    HK = MI.Hikae(None if x.okuranai else KU.DATA / "mitodoke.json", kaiwa_ima, hajimatta)
    while True:
        try:
            sv = Sv(("127.0.0.1", x.port), Uke)
            break
        except OSError as e:                    # 前のサーバーが終わったすぐあとは、少しの間つかめない
            if time.time() - t > 30:
                print("ポートをつかめない", x.port, e, flush=True)
                sys.exit(FUSAGARI)
            time.sleep(.5)
    BAN.hiraku((x.okiba or HERE / "data") / f"tanomi_ban_{x.port}.jsonl")
    GB.ichiran()
    GB.mawasu()
    KN.soto.junbi()
    if x.port == KS.HONBAN and not x.okuranai:
        KN.settei.jidou.hajimeru(GB.tomare)
    ME.EDGE.start()
    OC.OF.start()
    th = threading.Thread(target=GB.mawaru, daemon=True)
    th.start()
    if x.port == KS.HONBAN and not x.okuranai or os.environ.get("GOALDESK_RYOU"):      # 検査用のサーバーは、記録を読む負荷を重ねないように、書いたときだけ
        threading.Thread(target=RY.mawaru, args=(Uke.hiraiteru, GB.tomare), daemon=True).start()
    if x.port == KS.HONBAN and not x.okuranai and not KS.MAC:
        TC = TS.Tsuchi(GB, KN.soto.gb, lambda: kidou.adoresu(x.port))
        TC.start()
    (f := HERE / "data" / f"tomaru_{x.port}").unlink(missing_ok=True)
    threading.Thread(target=mihari, args=(sv, f), daemon=True).start()
    print(f"http://127.0.0.1:{x.port}/  会話 {len(GB.z)}・席 {len(GB.seki) + len(KN.soto.gb.seki)}・{time.time() - t:.1f}秒", flush=True)
    try:
        sv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        GB.tomare.set()
        KN.kuchi.tomeru()
        OC.OF.tojimasu(byou=45)                 # 立てた Word・Excel・PowerPoint を残さない。紙面を作っている途中なら、終わるのを待つ
        th.join(20)


if __name__ == "__main__":
    main()
