"""claude-codex の対話画面。会話の形式は Claude と共通。"""
import re

import moderu as MO
import okuri
from kinou import ai_shurui as AS


class ClaudeCodex(okuri.Claude):
    """候補は一覧の表示名かモデル名で識別する。確定は元の手順の s。"""

    ai = AS.CC

    @staticmethod
    def _kono(na: str) -> re.Pattern[str]:
        mo = next((m for m, label in MO.CC_MO.items() if label == na), "")
        names = "|".join(re.escape(n) for n in (na, mo) if n)
        return re.compile(rf"^(?!Default)(?:.*\s)?(?:{names})(?=\s|$)", re.I)


okuri.TE[AS.CC] = ClaudeCodex
