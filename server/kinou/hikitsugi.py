"""移すセッションの起動の引数を、引き継ぐ物・捨ててよい物・どちらでもない物に分ける (hikkoshi.py の部品)。

続きを開くときに付け直すのは、権限の引数 (jimae.KENGEN) と --append-system-prompt だけ。ほかの引数は、移すと落ちる。
落ちても困らないと分かっている物だけを SUTERU に並べ、どちらにも無い物が 1 つでも付いていれば、移さずに名前を出す。
困る引数の方を並べると、並べ忘れた物と、CLI があとから足した物が、何も言わずに落ちる (agy --sandbox・claude --bare など)。
"""
from __future__ import annotations

from pathlib import Path

import ai_shurui as AS
import jimae as JM

# = は、次の字を値に取る物。値を省ける物 (--resume など) と、いくつも取る物 (--add-dir など) には付けない。その値は - で始まらないので、頼みの文と同じに読み飛ばす
SUTERU = {
    "claude": "--model= --fallback-model= --effort= --resume -r --continue -c --session-id= --fork-session --name= -n= --verbose --debug -d --debug-file= --ide --add-dir --allowedTools --allowed-tools",
    "codex": "--model= -m= --no-alt-screen --cd= -C= --add-dir= --image -i --last --all --include-non-interactive",
    "grok": "--model= -m= --reasoning-effort= --effort= --resume -r --continue -c --session-id= --no-alt-screen --cwd= --debug",
    "agy": "--model= --conversation= --continue -c --prompt-interactive= -i= --add-dir= --log-file=",
}
SUTERU[AS.CC] = SUTERU["claude"]
NAKAMI = {"claude": {"--settings"}, AS.CC: {"--settings"}, "codex": {"-c", "--config", "--enable", "--disable", "-p", "--profile"}}      # 値を見て決める物
CODEX_C = {"model", "model_reasoning_effort", "check_for_update_on_startup", "features.fast_mode", "fast_mode"}      # Codex の設定のうち、捨ててよい物。モデルは会話の記録から取る。残りは、mycmux が自分のために付ける物
MYCMUX_C = "shell_environment_policy.set.MYCMUX_"      # 同じ。Codex の中で動くコマンドに、mycmux のタブの番号を渡す
CC_IRO = "blue-icon.settings.json"               # claude-codex が、起動するたびに自分で付ける、画面の色の設定


def tsugenai(ai: str, l: list[str]) -> str:
    """起動の引数 l のうち、引き継がず、捨ててよいとも分かっていない物の名前。無ければ空"""
    shitteru, n = {*JM.KENGEN[ai].split(), *SUTERU[ai].split(), "--append-system-prompt="}, 1
    while n < len(l) and l[n] != "--":
        x, n = l[n], n + 1
        if x[:1] != "-" or x == "-":             # 頼みの文・値・サブコマンド
            continue
        na, aru, v = x.partition("=")
        if x[1] != "-" and len(x) > 2:           # 間を空けない形 (-sread-only・-cweb_search=disabled)
            na, aru, v = x[:2], "=", x[2:].removeprefix("=")
        miru = na in NAKAMI.get(ai, ())
        if miru or na + "=" in shitteru:
            if not aru:
                v, n = "".join(l[n:n + 1]), n + 1
        elif na not in shitteru:
            return na
        if miru and (w := _nakami(ai, na, v)):
            return w
    return ""


def _nakami(ai: str, na: str, v: str) -> str:
    """値を見て決める引数 na。引き継げなければ、その名前"""
    if na == "--settings":
        p = Path(v)
        return "" if ".mycmux" in p.parts or ai == AS.CC and p.name == CC_IRO else na      # mycmux が自分のために付けた物は、要らない
    s = v.partition("=")[0].strip()
    return "" if na not in ("-p", "--profile") and (s in CODEX_C or s.startswith(MYCMUX_C)) else f"{na} {s}"
