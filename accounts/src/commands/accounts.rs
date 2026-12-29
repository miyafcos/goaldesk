//! GoalDesk からの頼みを受ける所。頼みの名前と返事の項目は、mycmux の API (account.usage・account.switch・account.use_reset_ticket) と同じにしてある。
//! 同じにしておくと、GoalDesk の画面は、mycmux に頼むときも、この部品に頼むときも、変えずに済む。

use std::sync::{atomic::AtomicBool, Arc};
use std::time::{Duration, Instant};

use serde_json::{json, Map, Value};
use tauri::{AppHandle, Manager};
use uuid::Uuid;

use crate::cli_accounts::{
    self, account_homes, claude, login_watch,
    login_watch::{LoginMode, LoginRegistry, LoginWatch, PendingLogin},
    staging, token_owner, CliProvider,
};
use super::usage::renewal;
use crate::usage::{reset_tickets::ResetTicketOutcomeKind, UsageState};
use crate::util::task::run_blocking;

pub const ERR_MYCMUX_RUNNING: &str = "goaldesk.error.mycmux_running";
const ERR_UNKNOWN: &str = "unknown command";
const ERR_EXPIRED: &str = "cli_account.error.switch_expired";
/// 切り替えようとした時に、どれかのログインを更新していて、待っても終わらなかった
const ERR_REFRESHING: &str = "cli_account.error.login_refreshing";
/// 使用中のログインが無いときだけ、と頼まれたのに、あった (読めないときも、あると見なす)
const ERR_SIGNED_IN: &str = "cli_account.error.already_signed_in";

/// 切り替えの順番を待つ長さ
const WAIT: Duration = Duration::from_secs(12);
/// 頼まれてからこれだけ過ぎたら、切り替えない。画面は 35 秒で失敗と出すので、そのあとに切り替わると、表示と食い違う
const TOO_LATE: Duration = Duration::from_secs(28);

/// 登録と使用中のログインを替える頼みは、1 つずつ順に進める
static CHANGES: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
/// Claude・Codex・Grok の枠も 1 つずつ取る。画面は AI ごとに同時に頼むが、1 回で 3 つとも取るので、待った方は取れたばかりの物で済む
static READING: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

pub async fn answer(app: &AppHandle, command: &str, args: &Value) -> Result<Value, String> {
    if !crate::gate::open() {
        return Err(ERR_MYCMUX_RUNNING.into());
    }
    match command {
        "account.usage" => usage(app, args).await,
        "account.switch" => switch(app, args).await,
        "account.use_reset_ticket" => use_reset_ticket(app, args).await,
        "account.list" => list(app).await,
        "account.login_begin" => login_begin(app, args).await,
        "account.login_cancel" => login_cancel(app, args),
        "account.remove" => remove(app, args).await,
        "account.rename" => rename(app, args).await,
        _ => Err(ERR_UNKNOWN.into()),
    }
}

fn data_dir(app: &AppHandle) -> Result<std::path::PathBuf, String> {
    app.path().app_data_dir()
}

fn invalid(command: &str) -> String {
    format!("{command}.invalid_args")
}

fn provider(args: &Value, command: &str) -> Result<CliProvider, String> {
    serde_json::from_value(args.get("provider").cloned().unwrap_or(Value::Null)).map_err(|_| invalid(command))
}

fn text<'a>(args: &'a Value, name: &str, command: &str) -> Result<&'a str, String> {
    args.get(name).and_then(Value::as_str).map(str::trim).filter(|text| !text.is_empty()).ok_or_else(|| invalid(command))
}

fn optional<'a>(args: &'a Value, name: &str, command: &str) -> Result<Option<&'a str>, String> {
    match args.get(name) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(text)) => Ok(Some(text)),
        Some(_) => Err(invalid(command)),
    }
}

fn wire<T: serde::Serialize>(value: T) -> Result<Value, String> {
    serde_json::to_value(value).map_err(|error| error.to_string())
}

// ---------- 枠 ----------

async fn usage(app: &AppHandle, args: &Value) -> Result<Value, String> {
    const COMMAND: &str = "account.usage";
    let wanted = optional(args, "provider", COMMAND)?;
    let fresh = args.get("refresh").and_then(Value::as_bool).unwrap_or(false);
    let report = match wanted {
        Some("gemini") => super::usage::get_account_usage(app.clone(), app.state(), Some(fresh), None, None, Some(true)).await?,
        None | Some("claude" | "codex" | "grok") => {
            let _turn = READING.lock().await;
            super::usage::cli_usage(app.clone(), app.state(), fresh).await?
        }
        Some(_) => return Err(invalid(COMMAND)),
    };
    if !crate::gate::open() {
        return Err(ERR_MYCMUX_RUNNING.into()); // 途中で mycmux が起動した。取り残しがある
    }
    let mut report = wire(report)?;
    if let (Some(wanted), Some(rows)) = (wanted, report.get_mut("accounts").and_then(Value::as_array_mut)) {
        rows.retain(|row| row["provider"] == wanted);
    }
    Ok(report)
}

// ---------- 切り替え ----------

async fn prewarm(app: &AppHandle, token: &str) {
    let state = app.state::<UsageState>();
    let _ = tokio::time::timeout(Duration::from_secs(6), token_owner::claude_token_owner(&state.http, token)).await;
}

/// 使用中のトークンの持ち主を先に確かめておく。切り替えの中では、確かめた結果だけを使う
async fn prewarm_claude(app: &AppHandle, base: &std::path::Path, profile_id: Option<&str>) {
    let live = claude::ClaudePaths::resolve().ok()
        .and_then(|paths| claude::read_credentials(&paths))
        .and_then(|text| token_owner::claude_access_token(&text));
    if let Some(token) = live {
        prewarm(app, &token).await;
    }
    if let Some(token) = profile_id.and_then(|id| cli_accounts::claude_snapshot_access_token(base, id)) {
        prewarm(app, &token).await;
    }
}

async fn switch(app: &AppHandle, args: &Value) -> Result<Value, String> {
    const COMMAND: &str = "account.switch";
    let provider = provider(args, COMMAND)?;
    let id = text(args, "profile_id", COMMAND)?.to_owned();
    // アカウントを足したあと、使用中の物がまだ無ければ、そのまま使い始める。その判断は、書く直前にここでする
    let first = args.get("only_if_signed_out").and_then(Value::as_bool).unwrap_or(false);
    let outcome = switch_inner(app, provider, &id, first).await;
    if outcome.as_ref().is_err_and(|error| error == ERR_MYCMUX_RUNNING) {
        return Err(ERR_MYCMUX_RUNNING.into());
    }
    // 返事に書く「いまのアカウント」は、切り替えの結果からでなく、読み直した物から取る
    let now = data_dir(app).and_then(|base| cli_accounts::list_resolved(&base)).and_then(wire).unwrap_or(Value::Null);
    let live = now["live"].as_array().and_then(|rows| rows.iter().find(|row| row["provider"] == json!(provider)));
    let known = live.is_some_and(|row| row["error"].is_null());
    let (status, code) = match &outcome {
        Ok(_) => ("switched", Value::Null),
        Err(code) => match code.strip_prefix("cli_account.api.core_error:") {
            Some(code) => ("failed", json!(code)),
            None if code == cli_accounts::api::ALREADY_ACTIVE => ("already_active", Value::Null),
            None => ("rejected", json!(code)),
        },
    };
    let done = outcome.ok();
    if let Some(done) = &done {
        crate::diag::log(&format!("[accounts] switched to {} warnings={:?}", done.profile.id, done.warnings));
    } else if !code.is_null() {
        crate::diag::log(&format!("[accounts] switch to {id} {status}: {code}"));
    }
    Ok(json!({
        "provider": provider,
        "profile_id": id,
        "status": status,
        "applied": done.is_some(),
        "active_profile_id": live.filter(|_| known).map_or(Value::Null, |row| row["matched_profile_id"].clone()),
        "active_known": known,
        "intended_active_profile_id": now["active"][wire(provider)?.as_str().unwrap_or_default()].clone(),
        "wrote_back_to": done.as_ref().and_then(|done| done.wrote_back_to.clone()),
        "warnings": done.map(|done| done.warnings).unwrap_or_default(),
        "error_code": code,
    }))
}

async fn switch_inner(app: &AppHandle, provider: CliProvider, id: &str, first: bool) -> Result<cli_accounts::CliSwitchResult, String> {
    let _activity = cli_accounts::api::switch_activity(provider, true)?;
    let start = tokio::time::Instant::now();
    let Ok(_turn) = tokio::time::timeout_at(start + WAIT, CHANGES.lock()).await else {
        return Err(ERR_EXPIRED.into());
    };
    // 更新の途中に替えると、使い終わった更新用トークンが使用中に入る
    let state = app.state::<UsageState>();
    let Ok(_renewal) = tokio::time::timeout_at(start + WAIT, state.refresh_lock.lock()).await else {
        return Err(ERR_REFRESHING.into());
    };
    let base = data_dir(app)?;
    let work = base.clone();
    run_blocking("token flush", move || Ok(renewal::flush(&work))).await?;
    if renewal::is_waiting(id) {
        return Err(format!("cli_account.api.core_error:{}", cli_accounts::ERR_SNAPSHOT_UNAVAILABLE));
    }
    cli_accounts::api::preflight_target(&base, provider, id)?;
    if provider == CliProvider::Claude {
        prewarm_claude(app, &base, Some(id)).await;
    }
    if start.elapsed() > TOO_LATE {
        return Err(ERR_EXPIRED.into());
    }
    if !crate::gate::open() {
        return Err(ERR_MYCMUX_RUNNING.into());
    }
    let id = id.to_owned();
    run_blocking("account switch", move || {
        // 名前の無いログイン (API キー) は、控えられない物として、このあとの切り替えが理由を出して断る
        let nobody = |login: &cli_accounts::CliLiveLogin| {
            login.provider != provider || (login.error.is_none() && (!login.present || login.identity_key.is_none()))
        };
        if first && !cli_accounts::list_resolved(&base)?.live.iter().all(nobody) {
            return Err(ERR_SIGNED_IN.into());
        }
        cli_accounts::api::switch_resolved(&base, provider, &id)
    }).await
}

// ---------- リセット券 ----------

async fn use_reset_ticket(app: &AppHandle, args: &Value) -> Result<Value, String> {
    const COMMAND: &str = "account.use_reset_ticket";
    let provider = provider(args, COMMAND)?;
    let id = text(args, "profile_id", COMMAND)?.to_owned();
    // 番号は頼む側が付ける。同じ番号でもう一度頼まれても、2 枚目は使わない
    let request = text(args, "request_id", COMMAND)?.to_owned();
    let mail = optional(args, "expected_email", COMMAND)?.map(str::to_owned);
    let mut reply = Map::from_iter([
        ("provider".into(), json!(provider)), ("profile_id".into(), json!(id)),
        ("status".into(), json!("failed")), ("outcome".into(), Value::Null),
        ("resets_left".into(), Value::Null), ("expires_at".into(), Value::Null),
        ("tickets_known".into(), json!(false)), ("weekly_resets_at".into(), Value::Null),
        ("retry_of_unconfirmed".into(), json!(false)), ("error_code".into(), Value::Null),
    ]);
    let outcome = super::usage::use_reset_ticket(app.clone(), app.state(), id.clone(), request, mail.clone(), Some(true), Some(provider)).await;
    let outcome = match outcome {
        Ok(outcome) => outcome,
        Err(error) => {
            let (status, code) = match error.as_str() {
                "reset_ticket.error.profile_not_found" => ("rejected", error.as_str()),
                "Reset tickets are not supported for Grok" => ("not_usable", "reset_ticket.error.unsupported_provider"),
                "Invalid request id" => ("rejected", "reset_ticket.error.invalid_request_id"),
                _ => ("failed", "reset_ticket.error.use_failed"),
            };
            reply.insert("status".into(), json!(status));
            reply.insert("error_code".into(), json!(code));
            return Ok(Value::Object(reply));
        }
    };
    let kind = outcome.kind;
    let status = match kind {
        ResetTicketOutcomeKind::Reset | ResetTicketOutcomeKind::AlreadyUsed => "used",
        ResetTicketOutcomeKind::Unconfirmed => "unconfirmed",
        ResetTicketOutcomeKind::NoTicket => "no_ticket",
        ResetTicketOutcomeKind::Busy => "rejected",
        _ => "not_usable",
    };
    let outcome = wire(outcome)?;
    reply.insert("status".into(), json!(status));
    reply.insert("outcome".into(), outcome["kind"].clone());
    reply.insert("weekly_resets_at".into(), outcome["weekly_resets_at"].clone());
    reply.insert("retry_of_unconfirmed".into(), json!(outcome["retry_of_unconfirmed"] == true));
    reply.insert("resets_left".into(), match &outcome["resets_left"] {
        Value::Null if kind == ResetTicketOutcomeKind::NoTicket => json!(0),
        left => left.clone(),
    });
    if kind == ResetTicketOutcomeKind::Busy {
        reply.insert("error_code".into(), json!("reset_ticket.error.busy"));
        return Ok(Value::Object(reply));
    }
    // 残りの枚数。ほかのアカウントの数を混ぜないように、番号とメールアドレスの両方が合う行だけを見る
    let report = super::usage::cli_usage(app.clone(), app.state(), false).await.and_then(wire).unwrap_or(Value::Null);
    let row = report["accounts"].as_array().and_then(|rows| rows.iter().find(|row| {
        row["provider"] == json!(provider) && row["profile_id"] == json!(id) && row["registered"] == true
            && row["state"] == "ok" && row["needs_relogin"] != true
            && mail.as_deref().is_none_or(|mail| row["email"].as_str().is_some_and(|found| found.eq_ignore_ascii_case(mail)))
    }));
    if let Some(tickets) = row.map(|row| &row["reset_tickets"]).filter(|tickets| tickets["available"].is_u64()) {
        if reply["resets_left"].is_null() {
            reply.insert("resets_left".into(), tickets["available"].clone());
        }
        reply.insert("expires_at".into(), tickets["expires_at"].clone());
        reply.insert("tickets_known".into(), json!(true));
    }
    Ok(Value::Object(reply))
}

// ---------- 登録 ----------

async fn list(app: &AppHandle) -> Result<Value, String> {
    let base = data_dir(app)?;
    run_blocking("account list", move || cli_accounts::list_resolved(&base).and_then(wire)).await
}

async fn remove(app: &AppHandle, args: &Value) -> Result<Value, String> {
    let id = text(args, "profile_id", "account.remove")?.to_owned();
    let _turn = CHANGES.lock().await;
    let base = data_dir(app)?;
    run_blocking("account remove", move || cli_accounts::remove_resolved(&base, &id)).await?;
    Ok(json!({}))
}

async fn rename(app: &AppHandle, args: &Value) -> Result<Value, String> {
    let id = text(args, "profile_id", "account.rename")?.to_owned();
    let label = text(args, "label", "account.rename")?.to_owned();
    let _turn = CHANGES.lock().await;
    let base = data_dir(app)?;
    run_blocking("account rename", move || cli_accounts::rename_resolved(&base, &id, label).and_then(wire)).await
}

// ---------- ログインの追加とログインし直し ----------

/// 使用中のログインを残したまま、別のフォルダで CLI にログインさせる。どのコマンドを、どの環境で起動するかを返す。
/// 終わったかは 1 秒ごとに見ていて、終わると登録して、出来事 (mycmux://cli-login-completed など) で知らせる
async fn login_begin(app: &AppHandle, args: &Value) -> Result<Value, String> {
    const COMMAND: &str = "account.login_begin";
    let provider = provider(args, COMMAND)?;
    let again = optional(args, "profile_id", COMMAND)?.map(str::to_owned);
    // 終わったログインとやめたログインは、次の見直し (1 秒後) で一覧から消える。続けて押されても断らないように、そこまで待つ
    for _ in 0..20 {
        if !app.state::<LoginRegistry>().list().iter().any(|login| login.provider == provider) {
            break;
        }
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
    let base = data_dir(app)?;
    let work = base.clone();
    let (mode, dir) = run_blocking("login staging", move || {
        let mode = match again {
            None => LoginMode::New,
            Some(id) => LoginMode::Reauth { expected_identity_key: cli_accounts::profile_identity_key(&work, provider, &id)? },
        };
        let dir = staging::create_staging_dir(&work)?;
        if provider == CliProvider::Claude {
            if let Ok(live) = claude::ClaudePaths::resolve() {
                staging::seed_claude_staging(&dir, &live); // 初めての画面を飛ばすだけ。失敗しても、押す回数が増えるだけ
            }
        }
        Ok((mode, dir))
    }).await?;
    let login_id = Uuid::new_v4().simple().to_string();
    let cancel = Arc::new(AtomicBool::new(false));
    let claimed = app.state::<LoginRegistry>().try_insert(PendingLogin {
        login_id: login_id.clone(), provider, dir: dir.clone(), mode: mode.clone(), started_at: Instant::now(), cancel: cancel.clone(),
    });
    if !claimed {
        staging::cleanup_staging(&dir);
        return Err(cli_accounts::ERR_LOGIN_ALREADY_RUNNING.into());
    }
    login_watch::spawn(app.clone(), base, LoginWatch { login_id: login_id.clone(), provider, dir: dir.clone(), mode, label: None, cancel });
    let (command, mut args, key) = staging::login_command(provider);
    if provider == CliProvider::Claude {
        // mycmux は、画面つきの claude を開いて、その中でログインさせる。GoalDesk は、ログインだけをして閉じるコマンドを使う
        args = vec!["auth".into(), "login".into()];
    }
    Ok(json!({
        "login_id": login_id, "provider": provider, "command": command, "args": args,
        "env": { key: dir.display().to_string() },
        "unset": account_homes::LOGIN_UNSET,
    }))
}

fn login_cancel(app: &AppHandle, args: &Value) -> Result<Value, String> {
    let id = text(args, "login_id", "account.login_cancel")?;
    if app.state::<LoginRegistry>().request_cancel(id) { Ok(json!({})) } else { Err(cli_accounts::ERR_LOGIN_SESSION_NOT_FOUND.into()) }
}
