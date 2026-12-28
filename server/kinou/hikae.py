"""起動したセッション (data/jimae.json) と、休んでいるセッション (data/neru.json) の控え。失うと、セッションが画面の一覧から消える。

読めないとき    前に読んだ物のまま使う。まだ 1 回も読めていない間は、上書きしない
壊れているとき  <名前>.kowareta_<日時>.json に名前を変えて残し、持っている物を書く
書けないとき    持っている物を使い続けて、次に読むときに書き直す。起動や休ませる操作を、失敗にしない
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

JOU = threading.RLock()                          # 2 つの控えを続けて書き換えることが多いので、鍵は 1 つ


class Hikae(dict[Any, dict[str, Any]]):
    """控え 1 つ。basho() = ファイル、kagi = JSON のキーから番号に戻す関数、yomudake() = 検査用のサーバーなら真 (本番と同じファイルを使うので、書かない)。
    ponytail: 書くサーバーは 1 つだけの前提。2 つにするなら、書く前に読み直して合わせる"""

    def __init__(self, basho: Callable[[], Path], kagi: Callable[[str], Any], yomudake: Callable[[], bool]) -> None:
        super().__init__()
        self.basho, self.kagi, self.yomudake = basho, kagi, yomudake
        self.mita = -1                           # 読んだか書いたときの、ファイルの時刻。まだ 1 回も読めていなければ -1
        self.mada = False                        # まだファイルに書けていない変更がある

    def yominaosu(self) -> None:
        """ほかのサーバーが書き換えていれば、読み直す"""
        with JOU:
            if self.mada:                        # ファイルの方が古い
                self.nokosu()
            else:
                self._yomu()

    def nokosu(self) -> None:
        if self.yomudake():
            return
        with JOU:
            mae, self.mada = self.mada, True
            if self.mita < 0 and not self._yomu():
                return
            p = self.basho()
            t = p.with_suffix(".tmp")
            try:
                with open(t, "w", encoding="utf-8") as f:
                    json.dump(self, f, ensure_ascii=False, indent=1)
                    f.flush()
                    os.fsync(f.fileno())         # 途中で電源が落ちても、前の物か新しい物のどちらかが残る
                n = t.stat().st_mtime_ns
                for i in range(8):
                    try:
                        os.replace(t, p)
                        break
                    except PermissionError:      # ほかのプログラムが、ちょうど読んでいる
                        if i == 7:
                            raise
                        time.sleep(.1)
            except OSError as e:
                if not mae:
                    print(time.strftime("%m/%d %H:%M:%S"), "控えを書けなかった。次に書き直す", p.name, repr(e), flush=True)
                return
            self.mita, self.mada = n, False

    def _yomu(self) -> bool:
        """変わっていれば読む。読めなければ False"""
        p = self.basho()
        try:
            t = p.stat().st_mtime_ns
            if t == self.mita:
                return True
            x = {self.kagi(k): dict(v) for k, v in json.loads(p.read_text(encoding="utf-8")).items()}
        except FileNotFoundError:                # まだ無い
            self.mita = max(self.mita, 0)
            return True
        except OSError:                          # ほかのプログラムが、ちょうどつかんでいる
            return False
        except (ValueError, AttributeError, TypeError):
            return self._kowareta(p)
        if self.mita < 0:                        # 読めるようになる前に足した物
            x.update(self)
        elif self.yomudake():                    # 検査用のサーバーが、usage を聞くために起動した物。ファイルには無いが、終わらせるまで要る
            x.update({k: v for k, v in self.items() if v.get("ura") and k not in x})
        for k in [k for k in self if k not in x]:      # 空にしてから入れ直さない。その間に見たスレッドが、動いているセッションを「無い」と読む
            del self[k]
        self.update(x)
        self.mita = t
        return True

    def _kowareta(self, p: Path) -> bool:
        """中身が壊れている。上書きせずに、別の名前で残す"""
        if self.yomudake():
            return False
        q = p.with_name(f"{p.stem}.kowareta_{time.strftime('%m%d%H%M%S')}{p.suffix}")
        try:
            os.replace(p, q)
        except OSError:
            return False
        print(time.strftime("%m/%d %H:%M:%S"), "控えが壊れていたので、名前を変えて残した", q, flush=True)
        self.mita = 0
        if self:
            self.nokosu()
        return True
