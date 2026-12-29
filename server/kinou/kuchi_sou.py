"""設定から外へ頼む口。読み取り専用・本番・検査の返事の選択は起動時に固定する。"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import akaunto_buhin as AB
import kishu
import waku_jibun as WJ

_KIRIKAE = "account.switch"
_KEN = "account.use_reset_ticket"
_CODEX_KEN = "codex_ken"     # 旧版の検査用データでだけ使う
_LOGIN, _NOZOKU, _NAMAE = "account.login_begin", "account.remove", "account.rename"
IMA_DAME = "いまは切り替えられない。枠を更新してから、もう一度押す"
MYCMUX, BUHIN = 1, 2      # 1 は旧版の控えと検査用データの識別にだけ使う。本番では専用部品の 2 または未接続の 0。
_JOU = threading.Lock()


class KakenaiError(RuntimeError):
    """本物に渡す条件がそろっていない。"""


class InaiError(ConnectionError):
    def __init__(self, riyuu: str = "") -> None:
        super().__init__(riyuu or "アカウントの一覧を取得できない")


# 従来の画面検査が send_request に呼び出し検知用の関数を置く。通信手段は持たない。
_kensa = SimpleNamespace()


def _cli() -> SimpleNamespace:
    return _kensa


def _tsukau(kyoka: Any) -> None:
    """kirikae が未使用の印を引いた時にだけ作る Kyoka。通信に失敗しても再利用しない。"""
    k = sys.modules.get("kirikae")
    with _JOU:
        if type(kyoka) is not getattr(k, "Kyoka", None) or getattr(kyoka, "tsukatta", None) is not False:
            raise KakenaiError("確認画面からもう一度押す")
        kyoka.tsukatta = True


class Kuchi:
    bairitsu = 1.0

    def waku(self, provider: str) -> dict:
        raise NotImplementedError

    def waku_jidou(self, provider: str) -> dict:
        """切り替え直前に使う。検査の返事は waku と同じ並びから順に取る。"""
        return self.waku(provider)

    def codex_yomu(self) -> dict:
        raise NotImplementedError

    def cli_waku(self, ai: str) -> WJ.Gyou | None:
        raise NotImplementedError

    def claude_na(self) -> str:
        return ""

    def iru(self) -> int:
        raise NotImplementedError

    def haitteru(self, ai: str) -> bool:
        """この PC に CLI が入っていて、ログインしたことがあるか"""
        return True

    def kyouyuu(self) -> bool:
        """mycmux の登録をそのまま使っているか"""
        return False

    def naze(self) -> str:
        """アカウントの一覧を出せない理由。画面に出す文。分からなければ空"""
        return ""

    def tomeru(self) -> None:
        """サーバーが終わるとき"""

    def _kaku(self, kyoka: Any, cmd: str, args: dict) -> dict:
        raise KakenaiError("検査用なので、切り替えていない")

    def kirikaeru(self, kyoka: Any, provider: str, profile_id: str, hajimete: bool = False) -> dict:
        """hajimete = 使用中のログインが無いときだけ替える。あるかは、部品が書く直前に確かめる"""
        return self._kaku(kyoka, _KIRIKAE, dict(provider=provider, profile_id=profile_id, **({"only_if_signed_out": True} if hajimete else {})))

    def ken(self, kyoka: Any, provider: str, profile_id: str, rid: str, mail: str) -> dict:
        return self._kaku(kyoka, _KEN, dict(provider=provider, profile_id=profile_id,
                                            request_id=rid, expected_email=mail))

    def codex_ken(self, kyoka: Any, rid: str) -> dict:
        return self._kaku(kyoka, _CODEX_KEN, dict(idempotencyKey=rid))

    def nozoku(self, kyoka: Any, profile_id: str) -> dict:
        return self._kaku(kyoka, _NOZOKU, dict(profile_id=profile_id))

    def namae(self, kyoka: Any, profile_id: str, na: str) -> dict:
        return self._kaku(kyoka, _NAMAE, dict(profile_id=profile_id, label=na))

    def login(self, kyoka: Any, ai: str, provider: str = "", profile_id: str = "") -> dict:
        raise KakenaiError("検査用なので、切り替えていない")


class Yomu(Kuchi):
    """検査用。枠を読むだけでも裏でログインの更新が起こるので、部品と CLI は起動しない。"""
    def iru(self) -> int:
        return 0

    def haitteru(self, ai: str) -> bool:
        return False

    def _account(self, cmd: str, args: dict, kyoka: Any = None) -> dict:
        if cmd == "account.usage":
            raise InaiError()
        raise KakenaiError("検査用なので、切り替えていない")

    def waku(self, provider: str) -> dict:
        return self._account("account.usage", {"provider": provider})

    def codex_yomu(self) -> dict:
        raise InaiError()

    def cli_waku(self, ai: str) -> WJ.Gyou | None:
        return None


class Honmono(Yomu):
    """登録簿の操作は GoalDesk の部品だけに頼む。枠の更新と切り替えの排他も部品が行う。
    部品に頼めない間 (mycmux が動いている・部品が無い) も、使用中のアカウントの枠だけは公式の CLI から読む。Codex の枠を確かめられないと、有料クレジットを守るために送信が止まる"""
    def __init__(self, b: AB.Buhin | None = None) -> None:
        self.b = b or AB.Buhin()

    def iru(self) -> int:
        return BUHIN if self.b.iru() else 0

    def haitteru(self, ai: str) -> bool:
        return WJ.kikeru(ai)

    def kyouyuu(self) -> bool:
        return self.b.kyouyuu

    def naze(self) -> str:
        return self.b.naze()

    def tomeru(self) -> None:
        self.b.tomeru()

    def cli_waku(self, ai: str) -> WJ.Gyou | None:
        if not WJ.kikeru(ai) or time.time() < WJ.DAME.get(ai, 0):      # ログインが切れている CLI は、起動するたびにブラウザを開くことがある
            return None
        with WJ.DOUJI:
            return WJ.KIKU[ai][1]()

    def claude_na(self) -> str:
        # 状態の答えの名前だけを使う。本人の認証ファイルには触れない。
        try:
            jm = WJ.JM
            r = subprocess.run([jm.doko("claude"), "auth", "status"], cwd=jm.HOME,
                               env=jm.kankyou({}), creationflags=WJ.MIENAI, timeout=5,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            o = json.loads(r.stdout) if r.returncode == 0 else {}
            return str(o.get("email") or "") if isinstance(o, dict) else ""
        except (OSError, TypeError, ValueError, subprocess.TimeoutExpired):
            return ""

    def _account(self, cmd: str, args: dict, kyoka: Any = None) -> dict:
        yomu = cmd in ("account.usage", "account.list")
        if type(self) is not Honmono:
            raise KakenaiError("検査用なので、切り替えていない")
        if not yomu:
            if cmd not in (_KIRIKAE, _KEN, _NOZOKU, _NAMAE, _LOGIN):
                raise KakenaiError("この操作にはアカウントの登録が必要")
            _tsukau(kyoka)
        try:
            if cmd == _LOGIN:
                return self.b.tanomu(cmd, args, 30)
            return self.b.tanomu(cmd, args)
        except (AB.Okurenai, RuntimeError) as e:
            if isinstance(e, RuntimeError) and str(e) != AB.MYCMUX_IRU:
                raise
            if yomu:
                raise InaiError(self.naze()) from None
            raise KakenaiError(self.naze() or IMA_DAME) from None

    def waku_jidou(self, provider: str) -> dict:
        # 部品が再取得しても、取得元の制限中は控えが返る。時刻と状態は呼び出し側でも調べる。
        return self._account("account.usage", {"provider": provider, "refresh": True})

    def codex_yomu(self) -> dict:
        """使用中のアカウントの枠と、有料クレジットの残高。部品に頼めない間も読む"""
        with WJ.app_server() as kiku:
            r = kiku(2, "account/rateLimits/read")
            a = kiku(3, "account/read", refreshToken=False).get("account") or {}
            return {**r, "account": a, "name": a.get("name") or a.get("email", ""),
                    "credits": (r.get("rateLimits") or {}).get("credits")}

    def login(self, kyoka: Any, ai: str, provider: str = "", profile_id: str = "") -> dict:
        """登録と再ログインは、部品が用意する専用フォルダだけで行う。"""
        import login_gamen as LG
        if not provider or ai not in LG.MEIREI or provider != LG.MEIREI[ai][0]:
            raise KakenaiError("追加するアカウントを選び直す")
        o = self._account(_LOGIN, {"provider": provider, **({"profile_id": profile_id} if profile_id else {})}, kyoka)
        return {"cli": LG.Tsuika(ai, self.b, o)}

    def _kaku(self, kyoka: Any, cmd: str, args: dict) -> dict:
        if cmd not in (_KIRIKAE, _KEN, _NOZOKU, _NAMAE):
            raise KakenaiError("この操作にはアカウントの登録が必要")
        return self._account(cmd, args, kyoka)


class Nise(Kuchi):
    def __init__(self, d: Path) -> None:
        self.d = d
        self.bairitsu = float(os.environ.get("GOALDESK_JIKAN", "1"))
        self._jou = threading.Lock()
        self._jun: dict[tuple[str, str], tuple[list, int]] = {}

    def _henji(self, cmd: str, args: dict, k: str = "") -> Any:
        with self._jou:
            o = json.loads((self.d / "kaeri.json").read_text(encoding="utf-8"))
            a = {n: v for n, v in args.items() if n != "expected_email"}
            for n, v in a.items():
                if isinstance(v, str) and "@" in v:
                    a[n] = hashlib.sha256(v.encode()).hexdigest()[:10]
            with (self.d / "yobareta.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"cmd": cmd, "args": a}, ensure_ascii=True) + "\n")
            r = o[cmd]
            if k:
                r = r[k]
            # CLI の 1 行は [5 時間, 週, 戻る時刻]。返事の並びとは区別する。
            gyou = cmd == "cli_waku" and isinstance(r, list) and len(r) == 3 and all(
                x is None or isinstance(x, int) for x in r)
            if isinstance(r, list) and not gyou:
                if not r:
                    raise ValueError("偽の返事が空の並び")
                mae, i = self._jun.get((cmd, k), ([], 0))
                if r != mae:
                    i = 0
                self._jun[cmd, k] = r, min(i + 1, len(r) - 1)
                r = r[i]
            else:
                self._jun.pop((cmd, k), None)
        if isinstance(r, dict):
            if byou := r.get("matsu"):
                time.sleep(byou * self.bairitsu)
            if aya := r.get("aya"):
                raise RuntimeError(aya)
            return {n: x for n, x in r.items() if n != "matsu"}
        return r

    def claude_na(self) -> str:
        try:
            return self._henji("claude_na", {}) or ""
        except KeyError:
            return ""

    def iru(self) -> int:
        return int(self._henji("iru", {}) or 0)

    def waku(self, provider: str) -> dict:
        return self._henji("account.usage", {"provider": provider}, provider)

    def codex_yomu(self) -> dict:
        return self._henji("codex_yomu", {})

    def cli_waku(self, ai: str) -> WJ.Gyou | None:
        r = self._henji("cli_waku", {"ai": ai}, ai)
        return tuple(r) if r else None

    def _kaku(self, kyoka: Any, cmd: str, args: dict) -> dict:
        _tsukau(kyoka)
        return self._henji(cmd, args)

    def login(self, kyoka: Any, ai: str, provider: str = "", profile_id: str = "") -> dict:
        _tsukau(kyoka)
        return self._henji("login", {"ai": ai, **({"provider": provider, "profile_id": profile_id} if provider else {})})


def tsukuru(port: int, okuranai: bool) -> Kuchi:
    d = os.environ.get("GOALDESK_NISE_KUCHI")
    if d is not None:
        if port == kishu.HONBAN or not d.strip():
            raise ValueError("偽の口の指定を使えない")
        return Nise(Path(d))
    if port == kishu.HONBAN and not okuranai:
        k = Honmono()
        threading.Thread(target=k.b.mawaru, daemon=True).start()
        return k
    return Yomu()
