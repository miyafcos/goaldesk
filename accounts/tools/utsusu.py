"""mycmux のアカウントのコードを src/ へ写し、mycmux に頼る所だけを直す。

    python -X utf8 tools/utsusu.py <mycmux のリポジトリ>          # 書かずに、直す所が全部見つかるかを確かめる
    python -X utf8 tools/utsusu.py <mycmux のリポジトリ> --kaku   # 書く。写したファイルへの手直しは消える

写す元は、下の BAN の commit の中身 (git show)。作業ツリーには触らない。
直す所が 1 つでも見つからなければ、何も書かずに止まる。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

MOTO = Path(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
BAN = "4f4fd5b42"                                               # mycmux 0.91.5
SAKI = Path(__file__).resolve().parent.parent / "src"

CA = ("mod", "api", "atomic", "claude", "codex", "fake_cli_tests", "gemini", "gemini_tests", "grok", "json_splice",
      "launch_tokens", "launch_tokens_tests", "live_sync", "login_watch", "registry", "snapshot", "staging", "tests", "token_owner")
US = ("mod", "credentials", "grok_keepalive", "logging", "oauth_claude", "oauth_codex", "oauth_gemini", "oauth_gemini_tests",
      "oauth_grok", "refresh", "reset_tickets", "subscription", "util")


def git(*a: str) -> bytes:
    return subprocess.run(["git", "-C", str(MOTO), *a], check=True, capture_output=True).stdout


def toru(p: str) -> str:
    return git("show", f"{BAN}:src-tauri/src/{p}").decode("utf-8").replace("\r\n", "\n")


def ichiran() -> list[str]:
    l = [f"cli_accounts/{n}.rs" for n in CA] + [f"usage/{n}.rs" for n in US]
    l += ["commands/usage.rs", "commands/usage_privacy_tests.rs", "util/atomic_write.rs", "util/atomic_write/windows.rs", "util/process.rs"]
    for d in ("cli_accounts/fixtures", "usage/grok_keepalive", "usage/testdata"):
        ato = git("ls-tree", "-r", "--name-only", BAN, f"src-tauri/src/{d}").decode("utf-8").split("\n")
        l += [x.removeprefix("src-tauri/src/") for x in ato if x]
    return l


def nuku_fn(w: str, na: str) -> str:
    """関数 na を、上に付いた属性と説明ごと取り除く"""
    m = re.search(rf"(?m)^(?:[ \t]*(?:#\[[^\n]*\]|///[^\n]*)\n)*[ \t]*(?:pub(?:\([a-z]+\))? )?(?:async )?fn {na}\b", w)
    if not m:
        raise KeyError(na)
    i = w.index("{", w.index(")", m.end()))
    fukasa, j = 0, i
    while True:
        c = w[j]
        fukasa += (c == "{") - (c == "}")
        j += 1
        if fukasa == 0:
            break
    return w[:m.start()] + w[j:].lstrip("\n")


# (ファイル, 元の字, 直した字, 当たる数)。None = いくつでもよいが 1 つ以上
KAERU: list[tuple[str, str, str, int | None]] = [
    # タブごとのアカウントは mycmux のタブの機能なので持たない
    ("cli_accounts/mod.rs", "pub(crate) mod setup_token;\npub(crate) mod tab_evidence;\n", "", 1),
    # 昔の版の後始末は、mycmux がもう済ませている
    ("usage/mod.rs", "pub mod legacy;\n", "", 1),
    ("cli_accounts/codex.rs", "use std::{env, fs,", "use std::{fs,", 1),
    ("cli_accounts/grok.rs", "use std::{env, fs,", "use std::{fs,", 1),
    ("usage/oauth_codex.rs", "use std::{env, fs,", "use std::{fs,", 1),
    # 通信先。検査用ビルドだけ 127.0.0.1 へ向ける
    ("cli_accounts/token_owner.rs", '"https://api.anthropic.com/api/oauth/profile"', 'crate::net_url!("api.anthropic.com", "/api/oauth/profile")', 1),
    ("cli_accounts/token_owner.rs", '"https://api.anthropic.com/api/oauth/org"', 'crate::net_url!("api.anthropic.com", "/api/oauth/org")', 1),
    ("usage/oauth_claude.rs", '"https://api.anthropic.com/api/oauth/usage?cedar_ember=1&skip_spend=1"', 'crate::net_url!("api.anthropic.com", "/api/oauth/usage?cedar_ember=1&skip_spend=1")', 1),
    ("usage/oauth_codex.rs", '"https://chatgpt.com/backend-api/wham/usage".to_string()', 'crate::net_url!("chatgpt.com", "/backend-api/wham/usage").to_string()', 2),
    ("usage/oauth_codex.rs", '"https://chatgpt.com/api/codex/usage".to_string()', 'crate::net_url!("chatgpt.com", "/api/codex/usage").to_string()', 1),
    ("usage/oauth_gemini.rs", '"https://daily-cloudcode-pa.googleapis.com"', 'crate::net_url!("daily-cloudcode-pa.googleapis.com", "")', 1),
    ("usage/oauth_grok.rs", '"https://cli-chat-proxy.grok.com/v1/billing?format=credits"', 'crate::net_url!("cli-chat-proxy.grok.com", "/v1/billing?format=credits")', 1),
    ("usage/refresh.rs", '"https://platform.claude.com/v1/oauth/token"', 'crate::net_url!("platform.claude.com", "/v1/oauth/token")', 1),
    ("usage/refresh.rs", '"https://auth.openai.com/oauth/token"', 'crate::net_url!("auth.openai.com", "/oauth/token")', 1),
    ("usage/refresh.rs", '"https://auth.x.ai/oauth2/token"', 'crate::net_url!("auth.x.ai", "/oauth2/token")', 1),
    ("commands/usage.rs", 'claude_base: "https://api.anthropic.com",', 'claude_base: crate::net_url!("api.anthropic.com", ""),', 1),
    ("commands/usage.rs", '"https://chatgpt.com/backend-api/wham/usage".into()', 'crate::net_url!("chatgpt.com", "/backend-api/wham/usage").into()', 1),
    # ホームフォルダ。検査用ビルドは、引数で渡したフォルダだけを見る
    ("cli_accounts/codex.rs", 'env::var("CODEX_HOME")', 'crate::homes::env_home("CODEX_HOME")', 1),
    ("cli_accounts/grok.rs", 'env::var("GROK_HOME")', 'crate::homes::env_home("GROK_HOME")', 1),
    ("usage/oauth_codex.rs", 'env::var("CODEX_HOME")', 'crate::homes::env_home("CODEX_HOME")', 2),
    # Mac の Claude のログインは Keychain にある。検査用ビルドは、本物の Keychain を見ずにファイルを使う
    ("cli_accounts/claude.rs", 'store: if cfg!(target_os = "macos") {', 'store: if cfg!(all(target_os = "macos", not(feature = "kensa"))) {', 1),
    ("cli_accounts/staging.rs", 'let store = if cfg!(target_os = "macos") {', 'let store = if cfg!(all(target_os = "macos", not(feature = "kensa"))) {', 1),
    # mycmux が動いている間は、裏の見直しを休む
    ("cli_accounts/live_sync.rs", "            thread::sleep(POLL_INTERVAL);\n            let now = Instant::now();\n",
     "            thread::sleep(POLL_INTERVAL);\n            if !crate::gate::open() { continue; }\n            let now = Instant::now();\n", 1),
    ("usage/grok_keepalive.rs", "            interval.tick().await;\n            if let Ok(_guard)",
     "            interval.tick().await;\n            if !crate::gate::open() { continue; }\n            if let Ok(_guard)", 1),
    # 終わる前に、書いている途中の処理を待つため
    ("usage/grok_keepalive.rs", "static GROK_REFRESH_LOCK:", "pub(crate) static GROK_REFRESH_LOCK:", 1),
    ("cli_accounts/mod.rs", "\nfn mutation_guard()", "\npub(crate) fn mutation_guard()", 1),
    # Claude・Codex・Grok の枠だけを聞く入口
    ("commands/usage.rs", "struct GeminiRequest<'a, S> {", """/// GoalDesk: Claude・Codex・Grok の枠。Gemini は答えが遅いので、別に聞く
pub async fn cli_usage(
    app: tauri::AppHandle, state: tauri::State<'_, UsageState>, refresh_metadata: bool,
) -> Result<AccountUsageReport, String> {
    get_account_usage_command(UsageApp::Native(app), &state, Some(refresh_metadata), None,
        None::<GeminiRequest<'_, oauth_gemini::Antigravity>>).await
}

struct GeminiRequest<'a, S> {""", 1),
    # 会話ごとの usage の記録は mycmux のタブの機能
    ("commands/usage.rs", """    let started = std::time::Instant::now();
    let report = get_account_usage_command(UsageApp::Native(app.clone()), &state, refresh_metadata, api_command,
        Some(GeminiRequest {
            source: &oauth_gemini::Antigravity,
            after_switch: after_switch == Some(true),
        })).await?;
    if report.inventory_error.is_none() {
        crate::resume_state::usage::observe(app.state::<crate::AppState>().session_state_store.clone(), &report.accounts, started);
    }
    Ok(report)
""", """    get_account_usage_command(UsageApp::Native(app), &state, refresh_metadata, api_command,
        Some(GeminiRequest {
            source: &oauth_gemini::Antigravity,
            after_switch: after_switch == Some(true),
        })).await
""", 1),
]

NUKU = [("commands/usage.rs", "check_summary_quota"),
        ("cli_accounts/launch_tokens_tests.rs", None),          # tab_evidence を使う検査 1 つ。名前は中身から探す
        # mycmux の API のログと試用プロファイルを見る検査。どちらも GoalDesk に無い
        ("commands/usage_privacy_tests.rs", "api_entry_failure_paths_reach_physical_logs_only_for_pc"),
        ("commands/usage_privacy_tests.rs", "run_failures"),
        ("commands/usage_privacy_tests.rs", "socket_result"),
        ("commands/usage_privacy_tests.rs", "gemini_profile_gate_uses_initialized_profile_at_the_command")]


def naosu(d: dict[str, str]) -> list[str]:
    dame = []
    for f, a, b, n in KAERU:
        k = d[f].count(a)
        if k == 0 or (n is not None and k != n):
            dame.append(f"{f}: {k} か所 (決めた数 {n}): {a[:60]!r}")
            continue
        d[f] = d[f].replace(a, b)
    for f, na in NUKU:
        if na is None:
            m = re.search(r"tab_evidence", d[f])
            na = re.findall(r"(?m)^(?:async )?fn (\w+)", d[f][:m.start()])[-1]
        try:
            d[f] = nuku_fn(d[f], na)
            while m := re.search(rf"\b{na}\(", d[f]):          # それを呼ぶ検査も
                d[f] = nuku_fn(d[f], re.findall(r"(?m)^[ \t]*(?:async )?fn (\w+)", d[f][:m.start()])[-1])
        except KeyError:
            dame.append(f"{f}: 関数 {na} が無い")
    for f in d:
        if f.endswith(".rs"):
            d[f] = re.sub(r"(?m)^[ \t]*#\[tauri::command(?:\(async\))?\]\n", "", d[f])
            d[f] = d[f].replace("dirs::home_dir()", "crate::homes::home_dir()")
    noko = [f"{f}: {w}" for f in d if f.endswith(".rs") for w in ("tab_evidence", "resume_state", "crate::ai::", "crate::AppState", 'env::var("CODEX_HOME")', 'env::var("GROK_HOME")') if w in d[f]]
    return dame + ["残っている: " + x for x in noko]


def main() -> int:
    d = {f: toru(f) for f in ichiran()}
    dame = naosu(d)
    for x in dame:
        print("NG", x)
    print(f"写す物 {len(d)} 本・{sum(w.count(chr(10)) for w in d.values())} 行・直す所の失敗 {len(dame)}")
    if dame or "--kaku" not in sys.argv:
        return int(bool(dame))
    for f, w in d.items():
        p = SAKI / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(w.encode("utf-8"))
    print("書いた:", SAKI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
