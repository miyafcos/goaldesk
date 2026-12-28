"""設定から外へ頼む口。読み取り専用・本番・検査の返事の選択は起動時に固定する。"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import akaunto_buhin as AB
import kishu
import soto
import waku_jibun as WJ

_KIRIKAE = "account.switch"
_KEN = "account.use_reset_ticket"
_CODEX_KEN = "account/rateLimitResetCredit/consume"
_LOGIN, _NOZOKU, _NAMAE = "account.login_begin", "account.remove", "account.rename"
MYCMUX, BUHIN = 1, 2      # アカウントの一覧と切り替えを扱う相手。iru() の答えと、画面に渡す "mycmux" の値。0 は、使用中の 1 件だけ
_JOU = threading.Lock()


class KakenaiError(RuntimeError):
    """本物に渡す条件がそろっていない。"""


class InaiError(ConnectionError):
    def __init__(self) -> None:
        super().__init__("mycmux が動いていない")


def _cli():
    # 一覧と送信で使う同名の CLI と混ぜない。足りないときも他の版で代用しない。
    try:
        from mycmux_kuchi import mycmux_agent_cli
        p = Path(__file__).parent / "mycmux_kuchi/mycmux_agent_cli.py"
        if not p.is_file() or Path(mycmux_agent_cli.__file__).resolve() != p.resolve():
            raise InaiError()
        return mycmux_agent_cli
    except (ImportError, OSError, SyntaxError):
        raise InaiError() from None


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

    def tomeru(self) -> None:
        """サーバーが終わるとき"""

    def _kaku(self, kyoka: Any, cmd: str, args: dict) -> dict:
        raise KakenaiError("検査用なので、切り替えていない")

    def kirikaeru(self, kyoka: Any, provider: str, profile_id: str) -> dict:
        return self._kaku(kyoka, _KIRIKAE, dict(provider=provider, profile_id=profile_id))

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
    def __init__(self) -> None:
        self._mishiri = False

    def iru(self) -> int:
        try:
            return MYCMUX if not self._mishiri and _cli() is not None and soto.mycmux_iru() else 0
        except InaiError:
            return 0

    def haitteru(self, ai: str) -> bool:
        return WJ.kikeru(ai)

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
        if cmd != "account.usage":
            if type(self) is not Honmono or cmd not in (_KIRIKAE, _KEN, _NOZOKU, _NAMAE):
                raise KakenaiError("検査用なので、切り替えていない")
            _tsukau(kyoka)
        return self._okuru(cmd, args)

    def _okuru(self, cmd: str, args: dict) -> dict:
        try:
            r = _cli().send_request(cmd, args)
        except InaiError:
            raise
        except (RuntimeError, OSError) as e:
            w = str(e).lower()
            if any(x in w for x in ("unknown command", "unknown socket command", "unsupported command", "unknown cmd")):
                self._mishiri = True
                raise InaiError() from None
            if "timed out" in w or "timeout" in w:
                raise TimeoutError("mycmux の返事が間に合わない") from None
            raise ConnectionError("mycmux から結果を受け取れなかった") from None
        if not isinstance(r, dict):
            raise ValueError("mycmux の返事を読み取れない")
        return r

    def waku(self, provider: str) -> dict:
        return self._account("account.usage", {"provider": provider})

    def codex_yomu(self) -> dict:
        with WJ.app_server() as kiku:
            r = kiku(2, "account/rateLimits/read")
            a = kiku(3, "account/read", refreshToken=False).get("account") or {}
            return {**r, "account": a, "name": a.get("name") or a.get("email", ""),
                    "credits": (r.get("rateLimits") or {}).get("credits")}

    def cli_waku(self, ai: str) -> WJ.Gyou | None:
        if not WJ.kikeru(ai):
            return None
        with WJ.DOUJI:
            return WJ.KIKU[ai][1]()


class Honmono(Yomu):
    """本番。mycmux が動いていれば mycmux に、動いていなければ GoalDesk のアカウントの部品に頼む"""
    def __init__(self, b: AB.Buhin | None = None) -> None:
        super().__init__()
        self.b = b or AB.Buhin()

    def iru(self) -> int:
        if super().iru():
            self.b.tomeru()                       # 同じログインのトークンを、2 つのプログラムで更新しない
            return MYCMUX
        return BUHIN if self.b.iru() else 0

    def kyouyuu(self) -> bool:
        return self.b.kyouyuu

    def tomeru(self) -> None:
        self.b.tomeru()

    def _okuru(self, cmd: str, args: dict) -> dict:
        if soto.mycmux_iru():
            return super()._okuru(cmd, args)
        try:
            return self.b.tanomu(cmd, args)
        except (AB.Okurenai, RuntimeError) as e:
            if isinstance(e, RuntimeError) and str(e) != AB.MYCMUX_IRU:
                raise
            if cmd == "account.usage":
                raise InaiError() from None
            raise KakenaiError("いまは切り替えられない。枠を更新してから、もう一度押す") from None

    def login(self, kyoka: Any, ai: str, provider: str = "", profile_id: str = "") -> dict:
        """provider があれば、使用中のログインを残したまま足す (profile_id があれば、そのアカウントでログインし直す)。無ければ、使用中のログインを替える"""
        _tsukau(kyoka)
        import login_gamen as LG
        if not provider:
            return {"cli": LG.Cli(ai)}
        o = self.b.tanomu(_LOGIN, {"provider": provider, **({"profile_id": profile_id} if profile_id else {})}, 30)
        return {"cli": LG.Tsuika(ai, self.b, o)}

    def _kaku(self, kyoka: Any, cmd: str, args: dict) -> dict:
        if cmd == _CODEX_KEN:
            _tsukau(kyoka)
            with WJ.app_server() as kiku:
                return kiku(2, _CODEX_KEN, **args)
        if cmd in (_KIRIKAE, _KEN) or cmd in (_NOZOKU, _NAMAE) and self.iru() == BUHIN:      # 外すのと名前は、mycmux の API には無い
            return self._account(cmd, args, kyoka)
        raise KakenaiError("頼みの名前を確認できない")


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
        return self._henji("codex_ken" if cmd == _CODEX_KEN else cmd, args)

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
        threading.Thread(target=k.b.mawaru, args=(soto.mycmux_iru,), daemon=True).start()
        return k
    return Yomu()
