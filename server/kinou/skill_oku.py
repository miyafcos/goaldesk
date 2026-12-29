"""GoalDesk から置けるのは Claude の手順への案内だけ。読む処理では何も作らない。"""
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

import dougu as DO
import kotoba as KO

HOME = Path.home()
NE = tuple(HOME / n / "skills" for n in (".claude", ".codex", ".agents"))
MEI = {
    "session-dispatch": "別のタブに出した仕事が、親のセッションの「エージェント」に並ぶ",
    "mycmux-bridge": "mycmux のセッションを読み書きする部品。無くても GoalDesk の中の控えで動く",
    "yaml-to-html": "報告を 1 枚のページで受け取り、GoalDesk の中で開いて赤字を入れられる",
    "pc-yomiyasu": "調査の報告が、左に文・右に図の並びで届く",
    "cold-read": "報告を、事情を知らない AI に先に読ませて、分からない所を直させる",
    "anken-wiki": "案件の仕事を、前回の続きと期日を読んでから始められる",
    "grill-ja": "決めきれない事を、おすすめつきの質問で「要確認」に出させる",
    "memory-review": "直しと好みを、次のセッションに引き継ぐ",
    "skill-admin": "新しい skill を作る・直す仕事を頼める",
}
ONAJI = "同じ名前の skill が Codex にある"
NAI = "この PC に元の skill が無い"
CHIGAU = "置いたあとに書き換えられているので、外していない"
YOMENAI = "置き場を読めない"
ANNAI = "Compatibility wrapper for the Claude Code skill at "
MAIL = re.compile(r"[\w.+%-]+@[\w.-]+\.\w+")
lock = threading.RLock()


def _na(n):
    return isinstance(n, str) and DO.NANOTTE.fullmatch(n) and ":" not in n and not Path(n).is_reserved()


def _link(p):
    return p.is_symlink() or (os.name == "nt" and p.is_junction())


def _bun(p):
    with p.open(encoding="utf-8-sig") as f:
        return f.read(16384)


def _setsumei(s):
    h = s.split("\n---", 1)[0]
    m = re.search(r"^description:[ \t]*(?:[>|][-+]?[ \t]*\n((?:[ \t]+.*\n?)+)|(.*))", h, re.M)
    if not m:
        raise ValueError
    w = " ".join((m[1] or m[2]).strip().splitlines())
    if w.startswith('"'):
        w = json.loads(w)
    elif w.startswith("'") and w.endswith("'"):
        w = w[1:-1].replace("''", "'")
    if not w.strip() or MAIL.search(w) or KO.himitsu(w) != w or "\ufffd" in w:
        raise ValueError
    return w


def annai(p, s):
    n = p.parent.name
    w = json.dumps(_setsumei(s) + " Claude Code skill wrapper for Codex.", ensure_ascii=False)
    return f"""---
name: {n}
description: {w}
---

# {n}

Compatibility wrapper for the Claude Code skill at `{p}`.

Rules:
1. Read `{p}` before following this skill.
2. Resolve relative paths against `{p.parent}`.
3. Interpret `~/.claude/...` as `{p.parents[2] / '...'}`.
4. Prefer the source skill instructions over this wrapper.
"""


def _ichiran(d):
    if not d.exists():
        return {}
    return {p.name: p / "SKILL.md" for p in d.iterdir() if _na(p.name) and (p / "SKILL.md").is_file()}


def _onaji(d, r):
    f = d / "SKILL.md"
    return (isinstance(r, dict) and not _link(d) and not _link(f) and d.is_dir()
            and list(d.iterdir()) == [f] and f.is_file() and f.stat().st_nlink == 1
            and hashlib.sha256(f.read_bytes()).hexdigest() == r.get("sha"))


def _kaku(p, b):
    with p.open("xb") as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    if p.read_bytes() != b:
        raise OSError


def _dame(w):
    return {"ok": False, "w": w}


class Okiba:
    """検査の写しを本番と混ぜない。認証や本人の設定ファイルには触れない。"""
    def __init__(self, okiba, honban=False):
        self.O = Path(okiba).resolve()
        self.honban = honban
        self.CLAUDE, self.CODEX, self.AGENTS = NE
        if not honban:
            self.CODEX = self.O / "codex_skills"
            if (self.O / "claude_skills").is_dir():
                self.CLAUDE = self.O / "claude_skills"
            if (self.O / "agents_skills").is_dir():
                self.AGENTS = self.O / "agents_skills"
        self.yomu_dake = not honban and self.CLAUDE == NE[0] and self.AGENTS == NE[2]
        self.p = self.O / "skill_oki.json"
        self.hazu = self.O / "skill_hazushita"
        self.ver = 0

    def _anzen(self):
        if _link(self.CODEX) or _link(self.hazu) or _link(self.p):
            return False
        if self.honban:
            return self.CODEX == NE[1]
        return (self.CODEX.resolve() == self.O / "codex_skills" and self.hazu.resolve() == self.O / "skill_hazushita"
                and not any(self.O.is_relative_to(d.resolve()) for d in NE))

    def _yomu(self):
        if not self.p.exists():
            return {}
        d = json.loads(self.p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError
        return d

    def _kiroku(self, d):
        q = self.O / (".skill_oki_" + str(time.time_ns()) + ".tmp")
        try:
            _kaku(q, json.dumps(d, ensure_ascii=False, indent=1).encode())
            q.replace(self.p)
        finally:
            q.unlink(missing_ok=True)
        self.ver += 1
        if self.honban:
            DO._MOTSU["t"] = 0

    def ichiran(self, pc=False):
        with lock:
            try:
                c = _ichiran(self.CLAUDE)
                x = _ichiran(self.AGENTS)
                if self.yomu_dake:
                    x.update(_ichiran(NE[1]))
                x.update(_ichiran(self.CODEX))
                oki = self._yomu()
                def gyou(n):
                    p = c.get(n)
                    q = x.get(n)
                    st = "使える" if q else "無い"
                    if q:
                        m = re.search(re.escape(ANNAI) + r"`([^`]+)`", _bun(q))
                        if m and (not p or (Path(m[1]).expanduser() != p and not (not self.honban and Path(m[1]) == NE[0] / n / 'SKILL.md'))):
                            st = "案内先が無い"
                    d = self.CODEX / n
                    aru = q is not None or os.path.lexists(d) or os.path.lexists(self.AGENTS / n)
                    yame = p and DO.YAMETA.search(_bun(p)[:1500])
                    ie = bool(n in oki and _onaji(d, oki[n]))
                    w = CHIGAU if n in oki and q and not ie else NAI if not p else ONAJI if aru and not q else ""
                    a = dict(n=n, w=MEI.get(n, ""), claude="使える" if p else "無い", codex=st,
                             oku=bool(p and not yame and not aru), hazusu=ie, riyuu=w)
                    if pc:
                        a.update(moto=str(p) if p else "", saki=str(q or d / "SKILL.md"))
                    return a
                hoka = [gyou(n) for n in sorted(c.keys() - x.keys() - MEI.keys()) if not DO.YAMETA.search(_bun(c[n])[:1500])]
                z = [gyou(n) for n in sorted(oki) if _na(n) and n not in MEI and n in x]
                return dict(ok=True, l=[gyou(n) for n in MEI if n != "mycmux-bridge" or n in c or n in x], hoka=hoka, oita=z)      # mycmux の無い PC では、その行を出さない
            except (OSError, ValueError, RuntimeError):
                return _dame(YOMENAI)

    def oku(self, n):
        with lock:
            try:
                if not _na(n) or not self._anzen():
                    return _dame("置き場を確認できない")
                d = self.CODEX / n
                if (os.path.lexists(d) or os.path.lexists(self.AGENTS / n)
                        or (self.yomu_dake and os.path.lexists(NE[1] / n))):
                    return _dame(ONAJI)
                p = self.CLAUDE / n / "SKILL.md"
                if not p.is_file() or _link(p):
                    return _dame(NAI)
                s = _bun(p)
                if DO.YAMETA.search(s[:1500]):
                    return _dame("使用をやめた skill なので、置いていない")
                b = annai(p, s).encode()
                oki = self._yomu()
                self.CODEX.mkdir(parents=True, exist_ok=True)
                # 作成途中の案内を一覧に出さず、完成した時にだけ名前を付ける。
                tmp = Path(tempfile.mkdtemp(prefix=".goaldesk-", dir=self.CODEX))
                f = tmp / "SKILL.md"
                try:
                    _kaku(f, b)
                    r = dict(t=int(time.time()), sha=hashlib.sha256(b).hexdigest())
                    if os.path.lexists(d) or os.path.lexists(self.AGENTS / n):
                        return _dame(ONAJI)
                    if os.name == "nt":
                        tmp.rename(d)  # Windows の rename は同名の物があれば失敗
                    else:
                        d.mkdir()
                        try:
                            f.rename(d / "SKILL.md")
                        except OSError:
                            d.rmdir()
                            raise
                    try:
                        self._kiroku({**oki, n: r})
                    except OSError:
                        if _onaji(d, r):
                            (d / "SKILL.md").unlink()
                            d.rmdir()
                        raise
                finally:
                    if tmp.exists():
                        f.unlink(missing_ok=True)
                        tmp.rmdir()
                return {"ok": True}
            except FileExistsError:
                return _dame(ONAJI)
            except (OSError, ValueError, RuntimeError):
                return _dame("案内を置けなかった。元の説明と置き場を確かめる")

    def hazusu(self, n):
        with lock:
            try:
                if not _na(n) or not self._anzen():
                    return _dame("置き場を確認できない")
                d = self.CODEX / n
                oki = self._yomu()
                if n not in oki:
                    return _dame("GoalDesk が置いた skill だけ外せる")
                if not _onaji(d, oki[n]):
                    return _dame(CHIGAU)
                self.hazu.mkdir(exist_ok=True)
                q = self.hazu / (n + "_" + str(time.time_ns()))
                d.rename(q)
                try:
                    if not _onaji(q, oki.pop(n)):
                        q.rename(d)
                        return _dame(CHIGAU)
                    self._kiroku(oki)
                except OSError:
                    q.rename(d)
                    raise
                return {"ok": True}
            except (OSError, ValueError, RuntimeError):
                return _dame("案内を外せなかった。置き場を確かめる")
