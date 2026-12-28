//! Native command entry -> real file-backed rows, owner/usage/refresh HTTP
//! failures -> physical OAuth/diagnostic files and OS stderr. No CAPTURE hook.
use super::*;
use crate::usage::logging::ApiUsageCommand;
use chrono::DateTime;
use std::{fs, path::Path, process::Command, sync::atomic::Ordering};

const NO_GEMINI: Option<GeminiRequest<'static, oauth_gemini::Antigravity>> = None;

const MARKERS: &[&str] = &[
    "PRIVATE-upstream-body", "PRIVATE-refresh-body", "PRIVATE-refresh-code",
    "PRIVATE-diagnostic-header", "PRIVATE-profile", "OWNER-A1", "OWNER-B2",
    "PRIVATE-owner@example.invalid", "PRIVATE-label", "PRIVATE-request-id",
    "synthetic-private-access", "synthetic-private-refresh",
];

fn fixture(base: &Path, endpoint: String, tag: &str) -> (UsageApp, String) {
    fs::create_dir_all(base).unwrap();
    let profile_id = format!("claude-PRIVATE-profile-{tag}");
    let token = format!("synthetic-private-access-{tag}");
    let credentials_text = serde_json::json!({"claudeAiOauth": {
        "accessToken": token, "refreshToken": "synthetic-private-refresh",
        "expiresAt": 4102444800000_i64, "refreshTokenExpiresAt": 4102444800000_i64,
    }}).to_string();
    let oauth_account_text = serde_json::json!({"accountUuid":"OWNER-A1",
        "emailAddress":"PRIVATE-owner@example.invalid"}).to_string();
    fs::create_dir_all(base.join("cli_account_snapshots")).unwrap();
    fs::write(base.join("cli_account_snapshots").join(format!("{profile_id}.json")),
        serde_json::json!({"version":1, "provider":"claude", "captured_at":"now",
            "credentials_text":credentials_text, "oauth_account_text":oauth_account_text}).to_string()).unwrap();
    let profile = CliAccountProfile {
        id: profile_id.clone(), provider: CliProvider::Claude, label:"PRIVATE-label".into(),
        email:Some("PRIVATE-owner@example.invalid".into()), identity_key:"OWNER-A1".into(),
        plan:None, org_name:None, captured_at:"now".into(), last_switched_at:None,
        needs_relogin:false, refresh_rejected_at:None, foreign_token_owner:None,
    };
    fs::write(base.join("cli_accounts.json"), serde_json::json!({"version":1,
        "profiles":[profile], "active":{}}).to_string()).unwrap();
    // Explicit file stores only. No Keychain, real CLI paths, or real app data.
    let app = UsageApp::Test(TestUsageApp {
        base: base.to_path_buf(), endpoint,
        claude: ClaudePaths { store: claude::CredentialStore::File,
            credentials: base.join("absent-live-credentials.json"), claude_json: base.join("absent-live-claude.json") },
        codex: CodexPaths { auth: base.join("absent-codex-auth.json") },
        grok: GrokPaths { auth: base.join("absent-grok-auth.json"), lock: base.join("grok-auth.lock") },
        grok_notice: None,
    });
    (app, profile_id)
}

#[derive(Default)]
struct GeminiFixture {
    reads: std::sync::atomic::AtomicUsize,
    posts: std::sync::atomic::AtomicUsize,
    stalled: bool,
    expiry: Option<DateTime<Utc>>,
    clock: Mutex<Option<DateTime<Utc>>>,
    started: tokio::sync::Notify,
}

impl GeminiFixture {
    fn request(&self) -> Option<GeminiRequest<'_, Self>> {
        Some(GeminiRequest { source: self, after_switch: false })
    }

    fn calls(&self) -> (usize, usize) {
        (self.reads.load(Ordering::Relaxed), self.posts.load(Ordering::Relaxed))
    }
}

impl oauth_gemini::Source for GeminiFixture {
    fn now(&self) -> DateTime<Utc> {
        self.clock.lock().unwrap().unwrap_or_else(Utc::now)
    }

    fn credentials(&self) -> Result<oauth_gemini::Credentials, oauth_gemini::UsageError> {
        self.reads.fetch_add(1, Ordering::Relaxed);
        let expiry = self.expiry.map(|at| at.to_rfc3339())
            .unwrap_or_else(|| "2099-01-01T00:00:00Z".into());
        oauth_gemini::parse_credentials(&serde_json::to_vec(&serde_json::json!({
            "token":{"access_token":"fixture-only","expiry":expiry},
            "id_token_email":"gemini@example.test"
        })).unwrap())
    }

    async fn post(&self, method: &'static str, _: &str, _: serde_json::Value)
        -> Result<serde_json::Value, oauth_gemini::UsageError>
    {
        self.posts.fetch_add(1, Ordering::Relaxed);
        self.started.notify_one();
        if self.stalled { std::future::pending::<()>().await; }
        Ok(if method == "loadCodeAssist" { serde_json::json!({}) }
            else { serde_json::json!({"models":{"gemini-4-pro":{"quotaInfo":{"remainingFraction":0.5}}}}) })
    }
}

fn empty_inventory(base: &Path) -> UsageApp {
    let (app, _) = fixture(base, String::new(), "gemini");
    fs::write(base.join("cli_accounts.json"), r#"{"version":1,"profiles":[],"active":{}}"#).unwrap();
    app
}

#[tokio::test]
async fn gemini_expiry_is_checked_after_the_inventory_finishes() {
    let mut results = Vec::new();
    for cache_only in [false, true] {
        let base = tempfile::tempdir().unwrap();
        let state = UsageState::new();
        let before_expiry = DateTime::from_timestamp(946_684_800, 0).unwrap();
        let expiry = before_expiry + chrono::TimeDelta::seconds(1);
        let source = GeminiFixture {
            expiry: Some(expiry),
            clock: Mutex::new(Some(before_expiry)),
            ..GeminiFixture::default()
        };
        let command = cache_only.then_some(ApiUsageCommand::Switch);
        if cache_only {
            get_account_usage_command(empty_inventory(base.path()), &state, None, None,
                source.request()).await.unwrap();
        }
        // The inventory waits on this lock while Gemini completes independently.
        let hold_inventory = state.deferred_priority.lock().await;
        let report = get_account_usage_command(empty_inventory(base.path()), &state, None,
            command, source.request());
        tokio::pin!(report);
        tokio::select! {
            biased;
            _ = &mut report => panic!("the inventory should still be held"),
            _ = std::future::ready(()) => {}
        }
        let (live_revision, live_row) = state.gemini_usage.snapshot().unwrap().report_at(before_expiry);
        assert_eq!(live_row.fetched_at, before_expiry.to_rfc3339());
        assert!(!live_row.model_windows.is_empty(), "cache_only={cache_only}");
        assert_eq!(source.calls(), (1, 2));
        *source.clock.lock().unwrap() = Some(expiry);
        drop(hold_inventory);
        let mut report = report.await.unwrap();
        assert_eq!(source.calls(), (1, 2), "expiry at report time must not read or post again");
        assert_eq!(report.generated_at, expiry.to_rfc3339());
        if cache_only {
            assert!(report.accounts.iter().all(|row| row.provider != UsageProvider::Gemini));
            assert_eq!(report.gemini_revision, None);
            let failed = get_account_usage_command(empty_inventory(base.path()), &state, Some(true),
                None, source.request()).await.unwrap();
            let gemini = failed.accounts.last().unwrap();
            assert_eq!(gemini.error_code.as_deref(), Some("usage.error.gemini_expired"));
            assert_eq!(source.calls(), (2, 2));
        } else {
            let row = report.accounts.pop().unwrap();
            assert_eq!(report.gemini_revision, Some(live_revision + 1));
            assert_eq!(row.fetched_at, report.generated_at);
            results.push((cache_only, row));
        }
    }
    for (cache_only, row) in results {
        assert_eq!(row.error_code.as_deref(), Some("usage.error.gemini_expired"), "cache_only={cache_only}");
        assert_eq!(row.email.as_deref(), Some("gemini@example.test"));
        assert!(row.model_windows.is_empty());
    }
}

#[tokio::test]
async fn gemini_switch_uses_only_the_cache_even_while_a_poll_waits_for_http() {
    let base = tempfile::tempdir().unwrap();
    let state = UsageState::new();
    let slow = GeminiFixture { stalled: true, ..GeminiFixture::default() };
    let poll = get_account_usage_command(empty_inventory(base.path()), &state, None, None, slow.request());
    tokio::pin!(poll);
    tokio::select! {
        _ = &mut poll => panic!("poll must be waiting for the fixture HTTP response"),
        _ = slow.started.notified() => {}
    }
    let source = GeminiFixture::default();
    for command in [None, Some(ApiUsageCommand::Switch)] {
        let request = GeminiRequest { source: &source, after_switch: command.is_none() };
        let switched = tokio::time::timeout(std::time::Duration::from_millis(500),
            get_account_usage_command(empty_inventory(base.path()), &state, None,
                command, Some(request))).await.unwrap().unwrap();
        assert!(switched.accounts.iter().all(|row| row.provider != UsageProvider::Gemini));
    }
    assert_eq!(source.calls(), (0, 0));

    let state = UsageState::new();
    let report = get_account_usage_command(empty_inventory(base.path()), &state, None, None, source.request()).await.unwrap();
    let switched = get_account_usage_command(empty_inventory(base.path()), &state, None,
        Some(ApiUsageCommand::Switch), slow.request()).await.unwrap();
    assert_eq!(switched.accounts.last().unwrap().email, report.accounts.last().unwrap().email);
    assert_eq!(slow.calls(), (1, 1));
}

#[tokio::test]
async fn gemini_is_available_when_other_account_inventory_cannot_be_read() {
    let base = tempfile::tempdir().unwrap();
    let app = empty_inventory(base.path());
    fs::write(base.path().join("cli_accounts.json"), "broken inventory").unwrap();
    let state = UsageState::new();
    let source = GeminiFixture::default();
    let report = get_account_usage_command(app, &state, None, None, source.request()).await.unwrap();
    let row = report.accounts.iter().find(|row| row.provider == UsageProvider::Gemini).unwrap();
    assert_eq!(row.state, UsageRowState::Ok);
    assert_eq!(row.email.as_deref(), Some("gemini@example.test"));
    assert_eq!(report.inventory_error.as_deref(), Some("cli_account.error.accounts_unavailable"));
    let api = get_account_usage_command(empty_inventory(base.path()), &state, None,
        Some(ApiUsageCommand::Usage), source.request());
    assert_eq!(source.calls(), (1, 2));
    // The inventory API still errors on an unreadable inventory without touching Gemini.
    fs::write(base.path().join("cli_accounts.json"), "broken inventory").unwrap();
    assert_eq!(api.await.unwrap_err(), "cli_account.error.accounts_unavailable");
    assert_eq!(source.calls(), (1, 2));
}

fn owner(account: &str) -> String {
    serde_json::json!({"account":{"uuid":account, "email":"PRIVATE-owner@example.invalid"},
        "organization":{"uuid":"org-a"}}).to_string()
}

fn physical_logs(root: &Path) -> String {
    fn collect(dir: &Path, out: &mut String) {
        for entry in fs::read_dir(dir).unwrap() {
            let path = entry.unwrap().path();
            if path.is_dir() { collect(&path, out); }
            else if path.file_name().unwrap() == "oauth.log" || path.file_name().unwrap() == "diag.log" {
                out.push_str(&fs::read_to_string(path).unwrap());
            }
        }
    }
    let mut out = String::new(); collect(root, &mut out); out
}

async fn run_ineligible_api_then_pc(root: &Path) {
    let mut mismatches = Vec::new();
    for reason in ["surface", "cli_version"] {
        let body = serde_json::json!({"cedar_ember": {"eligible":false,
            "ineligible_reason":reason, "grants":[]}}).to_string();
        let (endpoint, received) = reset_tickets::fake_http_sequence(vec![
            (200, owner("OWNER-A1")), (200, body.clone()),
            (200, body.clone()), (200, body),
        ]).await;
        let base = root.join(reason);
        let (app, id) = fixture(&base, endpoint.clone(), reason);
        let state = UsageState::new();
        let report = get_account_usage_command(app, &state, Some(false),
            Some(ApiUsageCommand::Usage), NO_GEMINI).await.unwrap();
        assert_eq!(report.accounts.len(), 1);
        assert_eq!(report.accounts[0].state, UsageRowState::Ok);
        assert!(!report.accounts[0].reset_tickets.as_ref().unwrap().usable_now);
        assert!(physical_logs(&base).is_empty(), "API emitted a private diagnostic");
        // Same process and state, but force fresh usage requests. A cached
        // PC poll would not reach the once-only diagnostic and hide this defect.
        for _ in 0..2 {
            stale_reset_usage(&state, &id).await;
            let (app, _) = fixture(&base, endpoint.clone(), reason);
            let report = get_account_usage_command(app, &state, Some(false), None, NO_GEMINI).await.unwrap();
            assert_eq!(report.accounts[0].state, UsageRowState::Ok);
            let logs = physical_logs(&base);
            let count = logs.matches("claude_reset_ticket_ineligible").count();
            if count != 1 || !logs.contains(&format!("reason={reason}")) {
                mismatches.push((reason, count));
            }
        }
        assert_eq!(received.await.unwrap().len(), 4);
    }
    assert!(mismatches.is_empty(), "PC diagnostic lost or repeated (reason / count): {mismatches:?}");
}

#[test]
fn api_ineligible_usage_preserves_pc_once_only_diagnostic_in_same_process() {
    const CHILD: &str = "MYCMUX_ACCOUNT_INELIGIBLE_TEST_CHILD";
    const ROOT: &str = "MYCMUX_ACCOUNT_INELIGIBLE_TEST_ROOT";
    if std::env::var_os(CHILD).is_some() {
        let root = std::path::PathBuf::from(std::env::var_os(ROOT).unwrap());
        let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
        runtime.block_on(crate::diag::with_test_dir(root.join("diagnostics"),
            run_ineligible_api_then_pc(&root)));
        return;
    }
    // A fresh process isolates SEEN without any reset hook or manual scope.
    let dir = tempfile::tempdir().unwrap();
    let output = Command::new(std::env::current_exe().unwrap())
        .args(["api_ineligible_usage_preserves_pc_once_only_diagnostic_in_same_process",
            "--nocapture", "--test-threads=1"])
        .env(CHILD, "1").env(ROOT, dir.path()).output().unwrap();
    assert!(output.status.success(), "child failed: {}{}",
        String::from_utf8_lossy(&output.stdout), String::from_utf8_lossy(&output.stderr));
    let logs = physical_logs(dir.path());
    assert_eq!(logs.matches("claude_reset_ticket_ineligible").count(), 2);
    for reason in ["surface", "cli_version"] {
        assert_eq!(logs.matches(&format!("reason={reason}")).count(), 1);
    }
    for marker in MARKERS {
        assert!(!logs.contains(marker));
        assert!(!String::from_utf8_lossy(&output.stdout).contains(marker));
        assert!(!String::from_utf8_lossy(&output.stderr).contains(marker));
    }
}
