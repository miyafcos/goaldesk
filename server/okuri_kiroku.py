"""送った文と答えが、Claude の会話の記録に残ったかを見る"""
from __future__ import annotations

import functools
import json
import time
from pathlib import Path
from typing import Any

import kotoba as KO
import kura as KU
from mitodoke import onaji
from okuri_ji import tsumeru
from yomu import epoch


# 列に入って、まだ渡っていない文を探すのは、記録の終わりから何バイトまでか。記録は 1 GB を超えることがあり、頭から読むと、1 通送るたびに 6〜20 秒かかる。
# 12/28 に測った 1,685 通では、列に入ってから渡るまでに増えた記録は、最大 2.6 MB
SAKANOBORU = 16_000_000


def _bun(o: dict[str, Any]) -> tuple[str, list[str]]:
    """記録の 1 行の種類と、そこにある本人の言葉"""
    y = str(o.get("operation") if o.get("type") == "queue-operation" else o.get("type"))
    c = o.get("content") if y in ("enqueue", "remove") else (o.get("message") or {}).get("content") if y == "user" else (o.get("attachment") or {}).get("prompt") if y == "attachment" else None
    return y, [KO.moto(x) for x in ([c] if isinstance(c, str) else [z.get("text") or "" for z in c or [] if isinstance(z, dict)])]


@functools.lru_cache(maxsize=64)                 # 記録は後ろに足されるだけなので、同じ位置までの答えは変わらない
def matteiru(p: Path, off: int, bun: str, u: float) -> int:
    """記録 p の off バイト目までに、文 bun が列に入って、まだ渡っていない回数。u = いまのターミナルを開いた時刻 (ミリ秒)。その前に列に入った分は、開き直されたときに消えている"""
    w, n, i = tsumeru(bun), 0, max(0, off - SAKANOBORU)
    with open(p, "rb") as f:
        f.seek(i)
        i += len(f.readline()) if i else 0       # 行の途中から始まる
        for ln in f:
            i += len(ln)
            if i > off:
                break
            if b'"operation":"' not in ln and (b'"type":"user"' not in ln or b'"tool_result"' in ln):
                continue
            try:
                o = json.loads(ln)
            except ValueError:
                continue
            y, l = _bun(o)
            if not any(tsumeru(x) == w for x in l):
                continue
            if y == "enqueue":
                n += not (t := o.get("timestamp")) or epoch(t) * 1000 >= u
            else:                                # 作業の区切りで渡った (remove)・番が終わって渡った (user)
                n = max(0, n - 1)
    return n


def nokotta(p: Path, off: int, bun: str, nanashi: bool = False, mae: int = 0, watatta: bool = False) -> int:
    """記録 p の off バイト目から先に、文 bun が残った回数。Claude Code 2.1.358 の残り方:
    - 作業中に送った文は、列に入った行 (enqueue) と、渡った行 (user か queued_command) の 2 つが残る。合わせて 1 回と数える
    - 列に入った行は、本人の UserPromptSubmit の hook が終わってから書かれる
    - 番が始まってすぐに送った文は、列に入った行に本文が無い。nanashi なら、その行も 1 回と数える
    mae = 送る前から列にあった、同じ文の数 (matteiru)。先に渡るのは、そちら。watatta = 列に入っただけの分を数えない (ターミナルが開き直されると、列は消える)"""
    w, n, mada, na = tsumeru(bun), 0, mae, 0     # mada = 列に入って、まだ渡っていない回数。na = 本文の無い行
    with open(p, "rb") as f:
        f.seek(off)
        for ln in f:
            try:
                o = json.loads(ln)
            except ValueError:                   # 書いている途中の行
                continue
            y, l = _bun(o)
            na += y == "enqueue" and not any(l)
            if y == "remove" or not any(tsumeru(x) == w for x in l):
                continue
            if y == "enqueue":
                n, mada = n + 1, mada + 1
            elif mada:
                mada -= 1
            elif y == "user" or na:              # 本文の無い行で列に入った文が、渡った
                n, na = n + 1, max(0, na - 1)
    return n - (min(n, mada) if watatta else 0) + (na if nanashi else 0)


def mada(p: Path) -> list[str]:
    """記録 p の終わりにある、まだ返事の無い本人の言葉 (古い順)。前に戻された言葉は、親の番号のつながりから外れているので入らない"""
    l, saigo = dict[str, tuple[str, bool, list[str]]](), ""      # 番号 → (親の番号, 返事か, 本人の言葉)
    with open(p, "rb") as f:
        f.seek(max(0, p.stat().st_size - SAKANOBORU))
        for ln in f:
            try:
                o = json.loads(ln)
            except ValueError:                   # 途中から始まる行と、書いている途中の行
                continue
            u, y = str(o.get("uuid") or ""), o.get("type")
            if not u or o.get("isSidechain"):
                continue
            c = (o.get("message") or {}).get("content")
            k = {z.get("type") for z in c if isinstance(z, dict)} if isinstance(c, list) else set()
            w = [x for x in _bun(o)[1] if x.strip() and not x.lstrip().startswith("<")] if y == "user" and not o.get("isMeta") else []
            henji = y == "assistant" and k != {"thinking"} or "tool_result" in k or bool(w) and w[0].startswith("[Request interrupted")
            l[u] = str(o.get("parentUuid") or ""), henji, w
            saigo = u if w and not henji else saigo
    r: list[str] = []
    while (x := l.pop(saigo, None)) and not x[1]:
        r, saigo = [*x[2], *r], x[0]
    return r


def modotta(p: Path, ran: str, saigo: str, mienai: bool) -> list[str]:
    """止めたあとの欄の字 ran が、会話から外れて戻った文なら、その文 (古い順)。返事の字が出る前に止めると、Claude Code は、まだ返事の無い文を全部、改行でつないで欄に戻す (2.1.358)。
    saigo = 画面が知っている最後の言葉。mienai = 欄の字が縮められていて、見比べられない"""
    w, l = tsumeru(ran), mada(p)
    return next((x for x in (l, [saigo]) if w in tsumeru("".join(x))), l if mienai or "[Pastedtext" in w else [])


def kaeta(p: Path, off: int, na: str) -> bool:
    """記録 p の off バイト目から先に、モデルを na に替えた結果がある。待っていた文があると、替えた直後に次の番が始まり、結果の文は画面の上へ流れて見つからない (2.1.358)"""
    with open(p, "rb") as f:
        f.seek(off)
        return f"<local-command-stdout>Set model to `{na}".encode() in f.read()


def nokori(l: list[str], bun: str) -> str:
    """戻った文 l のうち、bun (押した端末が、自分で書く欄に戻す文) のほか"""
    n = tsumeru(bun)
    i = next((i for i in range(len(l) - 1, -1, -1) if n and n in tsumeru(l[i])), len(l))
    return "\n".join(l[:i] + l[i + 1:])


def deta(z: dict[str, Any] | None, bun: str, kara: float) -> int:
    """時刻 kara から先に、会話 z の記録に出た、文 bun と同じ言葉の数。Codex・Grok・agy 用 (列で待っている文は、記録に残らない)。say の時刻は 0.1 分ごと"""
    return sum(y[0] >= KU.mi(kara) - .1 and onaji(bun, y[1]) for y in ((z or {}).get("say") or [])[-20:])


def gyou_wo_matsu(p: Path, off: int, moji: list[str], byou: float = 12) -> bytes:
    """記録 p の off バイト目から先に、moji が全部入った行が出るまで待って、その行を返す"""
    h, t = [json.dumps(w, ensure_ascii=False)[1:-1].encode() for w in moji], time.time()
    while time.time() - t < byou:
        with open(p, "rb") as f:
            f.seek(off)
            for ln in f:
                if all(x in ln for x in h):
                    return ln
        time.sleep(.4)
    return b""
