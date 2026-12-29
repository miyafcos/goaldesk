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
    # ---- ここから、ログインを失わないための直し。中身は cli_accounts/keep.rs・cli_accounts/keychain.rs・commands/usage/renewal.rs ----
    ("cli_accounts/mod.rs", "mod registry;\nmod snapshot;\n", "pub(crate) mod keep;\nmod keychain;\nmod registry;\nmod snapshot;\n", 1),
    # 控えられないログインが使用中なら、上書きせずに切り替えを断る
    ("cli_accounts/mod.rs", "    if live.present {\n        let current = match single_file_copy {\n",
     "    if keep::has_login_to_file(base, &live, single_file_copy.as_ref(), claude_paths)? {\n        let current = match single_file_copy {\n", 1),
    ("cli_accounts/mod.rs", """                        Err(_) => warnings.push(WARN_LIVE_TOKEN_NOT_SAVED.to_string()),
                    }
                }
                ClaudeLiveFiling::ForeignUnregistered(_) => {
                    warnings.push(WARN_LIVE_TOKEN_FOREIGN_UNREGISTERED.to_string());
                }
                ClaudeLiveFiling::Unverified => warnings.push(WARN_LIVE_TOKEN_NOT_SAVED.to_string()),
""", """                        Err(_) => warnings.extend(keep::unfiled(base, &current, None, ERR_REGISTRY_SAVE_FAILED, WARN_LIVE_TOKEN_NOT_SAVED)?),
                    }
                }
                ClaudeLiveFiling::ForeignUnregistered(_) => {
                    warnings.extend(keep::unfiled(base, &current, None, keep::ERR_LIVE_LOGIN_UNREGISTERED, WARN_LIVE_TOKEN_FOREIGN_UNREGISTERED)?);
                }
                ClaudeLiveFiling::Unverified => {
                    let named = file.profiles.iter().find(|profile| profile.provider == provider && profile.identity_key == identity);
                    warnings.extend(keep::unfiled(base, &current, named, keep::ERR_LIVE_LOGIN_UNSAVED, WARN_LIVE_TOKEN_NOT_SAVED)?);
                }
""", 1),
    # まだ一覧に無いアカウントのログイン (ターミナルでログインしたばかり) は、その場で一覧に入れてから替える。mycmux は別の控えに入れて、画面から戻せる。GoalDesk に、戻す画面は無い
    ("cli_accounts/mod.rs", """                        snapshot::save_orphan(base, provider, &current)
                            .map_err(|_| ERR_REGISTRY_SAVE_FAILED.to_string())?;
                        warnings.push(WARN_UNREGISTERED_LIVE_LOGIN_SAVED.to_string());
""", """                        wrote_back_to = Some(keep::register_live(base, &mut file, live.clone(), current.clone(), lookup)?);
""", 1),
    ("cli_accounts/tests.rs", """        assert!(result.warnings.contains(&WARN_UNREGISTERED_LIVE_LOGIN_SAVED.to_string()));
""", """        let saved = registry::load(dir.path()).unwrap();
        let other = saved.profiles.iter().find(|profile| profile.identity_key == "codex-account-b").unwrap();
        assert_eq!(result.wrote_back_to.as_deref(), Some(other.id.as_str()));
        assert!(result.warnings.is_empty() && snapshot::load(dir.path(), &other.id).is_ok());
""", 1),
    ("cli_accounts/tests.rs", "fn switch_writes_orphan_snapshot_for_unregistered_live_login() {", "fn switch_registers_an_unlisted_live_login_first() {", 1),
    ("cli_accounts/tests.rs", """    switch_account(d.path(), &cp, &xp, CliProvider::Claude, &target.id, &fixture_owner).unwrap();
    assert!(fs::read_dir(d.path().join("cli_account_snapshots"))
        .unwrap()
        .flatten()
        .any(|e| e
            .file_name()
            .to_string_lossy()
            .starts_with("unregistered-claude-")));
""", """    let result = switch_account(d.path(), &cp, &xp, CliProvider::Claude, &target.id, &fixture_owner).unwrap();
    let saved = registry::load(d.path()).unwrap();
    let other = saved.profiles.iter().find(|profile| profile.identity_key == "other").unwrap();
    assert_eq!(result.wrote_back_to.as_deref(), Some(other.id.as_str()));
    assert!(result.warnings.is_empty());
    let snapshot::StoredSnapshot::Claude(copy) = snapshot::load(d.path(), &other.id).unwrap() else { panic!("not a claude login") };
    assert!(copy.credentials_text.contains("synthetic-access-other"));
""", 1),
    # Codex の番号は会社の物。同じ会社の別の人のログインでは、控えを書き換えない・「使用中」と出さない
    ("cli_accounts/mod.rs", ".find(|profile| profile.provider == live.provider && profile.identity_key == key)",
     ".find(|profile| profile.provider == live.provider && profile.identity_key == key && keep::same_mail(profile, &live))", 1),
    ("cli_accounts/mod.rs", "                        // A login renewed for the account in use waits in its saved copy for\n",
     "                        keep::same_person(base, &profile.id, &current)?;\n"
     "                        // A login renewed for the account in use waits in its saved copy for\n", 1),
    ("cli_accounts/live_sync.rs", "    // The first tick after a start sees every file as changed, a renewed login's\n",
     "    if let Err(error) = super::keep::same_person(base, &profile_id, &stored) {\n        return SyncOutcome::Failed(error);\n    }\n"
     "    // The first tick after a start sees every file as changed, a renewed login's\n", 1),
    # 画面でログインし直したときに、置き換える前のログインの印を残す。登録簿を書けなければ、いま作った控えを残さない
    ("cli_accounts/mod.rs", """    snapshot::save(base, &id, &stored).map_err(|_| ERR_REGISTRY_SAVE_FAILED.to_string())?;
    registry::upsert_by_identity_key(&mut file, profile.clone());
    registry::save(base, &file).map_err(|_| ERR_REGISTRY_SAVE_FAILED.to_string())?;
""", """    keep::same_person(base, &id, &stored)?;
    keep::remember_replaced(base, &id, &stored);
    snapshot::save(base, &id, &stored).map_err(|_| ERR_REGISTRY_SAVE_FAILED.to_string())?;
    registry::upsert_by_identity_key(&mut file, profile.clone());
    registry::save(base, &file).map_err(|_| keep::not_listed(base, &id))?;
""", 1),
    # claude をまだ 1 度も動かしていない PC には、~/.claude.json が無い
    ("cli_accounts/claude.rs", """    let live =
        fs::read_to_string(&paths.claude_json).map_err(|_| ERR_RESTORE_FAILED.to_string())?;
""", """    let live = match fs::read_to_string(&paths.claude_json) {
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => "{}".to_string(),
        read => read.map_err(|_| ERR_RESTORE_FAILED.to_string())?,
    };
""", 1),
    ("cli_accounts/tests.rs", "    for verified in [true, false] {\n        let c = OwnerCase::new();\n        let before",
     "    for verified in [true] {\n        let c = OwnerCase::new();\n        let before", 1),
    # Mac では、切り替える前の控えに Keychain の中身も入れる
    ("cli_accounts/mod.rs", """grok_paths))
        .map_err(|_| ERR_BACKUP_FAILED.to_string())?;
""", """grok_paths))
        .map_err(|_| ERR_BACKUP_FAILED.to_string())?;
    keep::back_up_keychain(&backup, provider, claude_paths)?;
""", 1),
    # 使用中のアカウントでログインし直した物が控えにあれば、「もう使用中」と答えずに替える
    ("cli_accounts/api.rs", "        && live_credentials_healthy(provider, &target.identity_key, codex_paths, grok_paths) {\n        return Err(ALREADY_ACTIVE.into());",
     "        && live_credentials_healthy(provider, &target.identity_key, codex_paths, grok_paths)\n"
     "        && !keep::renewal_is_waiting(base, &target, claude_paths, codex_paths, grok_paths) {\n        return Err(ALREADY_ACTIVE.into());", 1),
    # MCP とプラグインのログインを残す。.claude.json は、動いている claude も書くので、書く直前に読み直す
    ("cli_accounts/claude.rs", """    write_credentials(paths, &snapshot.credentials_text, &mut writer)
        .map_err(|_| ERR_RESTORE_FAILED.to_string())?;
""", """    let credentials = super::keep::with_shared_members(&snapshot.credentials_text, original_credentials.as_deref());
    write_credentials(paths, &credentials, &mut writer)
        .map_err(|_| ERR_RESTORE_FAILED.to_string())?;
    let replaced = fs::read_to_string(&paths.claude_json).ok()
        .and_then(|live| replace_top_level_member(&live, "oauthAccount", &snapshot.oauth_account_text).ok())
        .unwrap_or(replaced);
""", 1),
    # Keychain に、128 文字を超えるログインを切らずに書く
    ("cli_accounts/claude.rs", "CredentialStore::Keychain { service } => write_keychain_credentials(service, text),",
     "CredentialStore::Keychain { service } => super::keychain::write(service, text),", 1),
    ("cli_accounts/claude.rs", "let text = String::from_utf8_lossy(&output.stdout).trim().to_string();",
     "let text = super::keychain::decode(String::from_utf8_lossy(&output.stdout).trim());", 1),
    # 仕事の途中で mycmux が起動したら、書く前に止まる
    ("cli_accounts/login_watch.rs", """                let base = base.to_path_buf();
                let dir = watch.dir.clone();
                let provider = watch.provider;
                let label = watch.label.clone();
""", """                if !crate::gate::open() {
                    staging::cleanup_staging(&watch.dir);
                    emit_failed(app, &watch.login_id, crate::commands::accounts::ERR_MYCMUX_RUNNING);
                    return;
                }
                let base = base.to_path_buf();
                let dir = watch.dir.clone();
                let provider = watch.provider;
                let label = watch.label.clone();
""", 1),
    ("commands/usage.rs", "    for index in processing_order(&rows, &priority) {\n",
     "    for index in processing_order(&rows, &priority) {\n        if !crate::gate::open() { return Err(crate::commands::accounts::ERR_MYCMUX_RUNNING.into()); }\n", 1),
    # トークンの更新は 1 本ずつ。頼む前に控えを読み直し、返ってきた物は書けるまで持っておく
    ("commands/usage.rs", "/// Ceiling on outbound requests per poll,", "pub(crate) mod renewal;\n\n/// Ceiling on outbound requests per poll,", 1),
    ("commands/usage.rs", """    tokens: &credentials::ClaudeTokens,
    cooldown_key: &str,
    fetch_count: &mut usize,
) -> Result<String, FetchResult> {
""", """    tokens: &credentials::ClaudeTokens,
    cooldown_key: &str,
    fetch_count: &mut usize,
) -> Result<String, FetchResult> {
    let _turn = state.refresh_lock.lock().await;
    let tokens = &match renewal::claude(base, row, tokens).await? {
        renewal::Next::Use(token) => return Ok(token),
        renewal::Next::Renew(tokens) => tokens,
    };
""", 1),
    ("commands/usage.rs", """    tokens: &credentials::CodexTokens,
    old_refresh_token: &str,
    cooldown_key: &str,
    fetch_count: &mut usize,
) -> Result<String, FetchResult> {
""", """    tokens: &credentials::CodexTokens,
    old_refresh_token: &str,
    cooldown_key: &str,
    fetch_count: &mut usize,
) -> Result<String, FetchResult> {
    let _turn = state.refresh_lock.lock().await;
    let tokens = &match renewal::codex(base, row, tokens).await? {
        renewal::Next::Use(token) => return Ok(token),
        renewal::Next::Renew(tokens) => tokens,
    };
    let old_refresh_token = tokens.refresh_token.as_deref().unwrap_or(old_refresh_token);
""", 1),
    ("commands/usage.rs", "    let refreshed = match app.refresh_claude(state, &tokens.refresh_token).await {\n        Ok(value) => value,\n"
     "        Err(error) => return Err(refresh_failure(app, state, row, cooldown_key, error).await),\n",
     "    if !crate::gate::open() { return Err(renewal::unavailable(row)); }\n"
     "    let refreshed = match app.refresh_claude(state, &tokens.refresh_token).await {\n        Ok(value) => value,\n"
     "        Err(error) => return Err(refresh_failure(app, state, row, cooldown_key, &tokens.refresh_token, error).await),\n", 1),
    ("commands/usage.rs", "    let refreshed = match refresh::refresh_codex(&state.http, old_refresh_token).await {\n        Ok(value) => value,\n"
     "        Err(error) => return Err(refresh_failure(app, state, row, cooldown_key, error).await),\n",
     "    if !crate::gate::open() { return Err(renewal::unavailable(row)); }\n"
     "    let refreshed = match refresh::refresh_codex(&state.http, old_refresh_token).await {\n        Ok(value) => value,\n"
     "        Err(error) => return Err(refresh_failure(app, state, row, cooldown_key, old_refresh_token, error).await),\n", 1),
    ("commands/usage.rs", "    row: &PlannedRow,\n    cooldown_key: &str,\n    error: refresh::RefreshError,\n",
     "    row: &PlannedRow,\n    cooldown_key: &str,\n    sent: &str,\n    error: refresh::RefreshError,\n", 1),
    # 断られている間に控えが新しいログインに替わっていたら、「ログイン切れ」にしない
    ("commands/usage.rs", "            remember_refresh_rejection(app, row).await;\n",
     "            if !renewal::remember_rejection(app, row, sent).await {\n"
     "                return FetchResult { usage: profile_usage(row, UsageRowState::Error, Some(ERROR_SNAPSHOT_CONFLICT), None) };\n            }\n", 1),
    ("commands/usage.rs", """    F: FnOnce(&str) -> Result<String, String> + Send + 'static,
{
    let base = base.to_path_buf();
    let profile_id = row.profile_id.clone();
    let provider = row.provider;
    let expected = expected_refresh_token.to_string();
    match tokio::task::spawn_blocking(move || {
        crate::cli_accounts::update_snapshot_tokens(
            &base,
            &profile_id,
            provider,
            &expected,
            rewrite,
        )
    })
    .await
    {
        Ok(Ok(SnapshotUpdate::Applied)) => SnapshotWrite::Applied,
        Ok(Ok(SnapshotUpdate::Conflict)) => SnapshotWrite::Conflict,
        Ok(Ok(SnapshotUpdate::NotFound)) | Ok(Err(_)) | Err(_) => SnapshotWrite::Unavailable,
    }
""", """    F: Fn(&str) -> Result<String, String> + Send + Sync + 'static,
{
    match renewal::write(base, row, expected_refresh_token, rewrite).await {
        Ok(SnapshotUpdate::Applied) => SnapshotWrite::Applied,
        Ok(SnapshotUpdate::Conflict) => SnapshotWrite::Conflict,
        Ok(SnapshotUpdate::NotFound) | Err(_) => SnapshotWrite::Unavailable,
    }
""", 1),
]

NUKU = [("commands/usage.rs", "check_summary_quota"),
        ("cli_accounts/launch_tokens_tests.rs", None),          # tab_evidence を使う検査 1 つ。名前は中身から探す
        # mycmux の API のログと試用プロファイルを見る検査。どちらも GoalDesk に無い
        ("commands/usage_privacy_tests.rs", "api_entry_failure_paths_reach_physical_logs_only_for_pc"),
        ("commands/usage_privacy_tests.rs", "run_failures"),
        ("commands/usage_privacy_tests.rs", "socket_result"),
        ("commands/usage_privacy_tests.rs", "gemini_profile_gate_uses_initialized_profile_at_the_command"),
        # keep.rs の版に替えた関数と、控えられないログインを上書きするのを正しいとしているテスト
        ("commands/usage.rs", "remember_refresh_rejection"),
        ("cli_accounts/tests.rs", "switch_unverified_skips_writeback_and_keeps_backup"),
        ("cli_accounts/tests.rs", "switch_foreign_unregistered_or_missing_owner_snapshot_keeps_named_copy")]

# 定義だけを取り除く関数と、その数。呼ぶ所は KAERU で直してある
TEIGI = [("cli_accounts/claude.rs", "write_keychain_credentials", 2)]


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
    for f, na, n in TEIGI:
        for _ in range(n):
            d[f] = nuku_fn(d[f], na)
        if re.search(rf"\b{na}\b", d[f]):
            dame.append(f"{f}: 関数 {na} がまだ残っている")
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
