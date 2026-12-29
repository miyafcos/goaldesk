//! GoalDesk: 控えのトークンを更新するときの、前と後の確かめ。mycmux から写した commands/usage.rs が呼ぶ。
//!
//! 更新用トークンは 1 回しか使えない。2 回送るか、返ってきたトークンを控え損ねると、そのアカウントはログインし直しになる。
//! - 更新は 1 本ずつ (UsageState の refresh_lock)。順番が来たら控えを読み直し、待つ間に新しくなっていれば、それを使う
//! - 控えのファイルを書けないうちは、更新を頼まない
//! - 頼んだあとに書けなくなったら、新しいトークンを持ったまま、書けるまでやり直す。mycmux の置き場が消えたら、GoalDesk の控えの方に書く
//! - 書くときは、GoalDesk の控えにも、すぐに書く。次の 1 件の途中で mycmux の置き場が消えても、残る

use std::{collections::BTreeMap, path::Path, sync::{Arc, MutexGuard}, time::Duration};

use super::*;
use crate::cli_accounts::keep;

type Rewrite = Arc<dyn Fn(&str) -> Result<String, String> + Send + Sync>;

/// まだ控えに書けていない、新しいトークン。sent = 更新のときに送った (もう使えない) 更新用トークン
#[derive(Clone)]
struct Renewed {
    provider: CliProvider,
    sent: String,
    rewrite: Rewrite,
}

static WAITING: Mutex<BTreeMap<String, Renewed>> = Mutex::new(BTreeMap::new());

/// 書けなかったときに、次に試すまでの間。合わせて 10 秒ほど
const RETRY_MS: [u64; 6] = [200, 500, 1_000, 2_000, 3_000, 3_000];

fn waiting() -> MutexGuard<'static, BTreeMap<String, Renewed>> {
    WAITING.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

/// 書けずに持っているトークンがあれば、控えに書く。無ければ Ok(None)。Err は、書けずに持ったまま
fn put(base: &Path, id: &str) -> Result<Option<SnapshotUpdate>, String> {
    let Some(renewed) = waiting().get(id).cloned() else { return Ok(None) };
    let update = |base: &Path| crate::cli_accounts::update_snapshot_tokens(base, id, renewed.provider, &renewed.sent, |text| (renewed.rewrite)(text));
    let done = update(base);
    // mycmux の置き場は、いつ消えるか分からない。GoalDesk の控えにも、すぐに書く
    let copied = crate::store::copy_of(base).is_some_and(|own| matches!(update(&own), Ok(SnapshotUpdate::Applied)));
    let done = done?;
    if matches!(done, SnapshotUpdate::NotFound) && !copied && !keep::is_unregistered(base, id) {
        return Err("the saved login is gone".into()); // 置き場ごと消えたところ。登録を外したのではないので、捨てない
    }
    let mut held = waiting();
    if held.get(id).is_some_and(|now| now.sent == renewed.sent) {
        held.remove(id);
    }
    Ok(Some(done))
}

/// 書けずに持っているトークンを全部書く。まだ書けない数を返す
pub(crate) fn flush(base: &Path) -> usize {
    let ids: Vec<String> = waiting().keys().cloned().collect();
    ids.iter().filter(|id| put(base, id).is_err()).count()
}

/// 新しいトークンを、まだ控えに書けていないか
pub(crate) fn is_waiting(id: &str) -> bool {
    waiting().contains_key(id)
}

/// 返ってきたトークンを控えに書く。書けなければ、少しずつ間を空けてやり直し、それでもだめなら持っておく
pub(super) async fn write(
    base: &Path, row: &PlannedRow, sent: &str, rewrite: impl Fn(&str) -> Result<String, String> + Send + Sync + 'static,
) -> Result<SnapshotUpdate, String> {
    let id = &row.profile_id;
    waiting().insert(id.clone(), Renewed { provider: row.provider, sent: sent.to_string(), rewrite: Arc::new(rewrite) });
    let mut pauses = RETRY_MS.iter();
    loop {
        let (dir, name) = (base.to_path_buf(), id.clone());
        let done = tokio::task::spawn_blocking(move || put(&dir, &name)).await.unwrap_or_else(|error| Err(error.to_string()));
        match (done, pauses.next()) {
            (Ok(done), _) => return Ok(done.unwrap_or(SnapshotUpdate::Applied)), // None = 裏の見直しが、先に書いた
            (Err(error), None) => {
                crate::diag_warn!("accounts", "holding the renewed tokens of {id}: {error}");
                return Err(error);
            }
            (Err(_), Some(pause)) => tokio::time::sleep(Duration::from_millis(*pause)).await,
        }
    }
}

pub(super) fn unavailable(row: &PlannedRow) -> FetchResult {
    FetchResult { usage: profile_usage(row, UsageRowState::Error, Some(ERROR_SNAPSHOT_UNAVAILABLE), None) }
}

/// 順番が来たときに、することの残り
pub(super) enum Next<T> {
    /// 待つ間に控えが新しくなった。そのアクセス用トークンを使う
    Use(String),
    /// 更新する。中身は、控えから読み直した物
    Renew(T),
}

/// 更新を頼んでよいかを確かめて、控えの今の中身を返す
async fn reread(base: &Path, row: &PlannedRow) -> Result<String, FetchResult> {
    let (dir, id, provider) = (base.to_path_buf(), row.profile_id.clone(), row.provider);
    let text = tokio::task::spawn_blocking(move || {
        put(&dir, &id)?; // まだ書けない間は、控えの更新用トークンは使い終わった物
        if !crate::gate::open() || !keep::can_rewrite(&dir, &id) {
            return Err(ERROR_SNAPSHOT_UNAVAILABLE.to_string());
        }
        snapshot_text(&dir, &id, provider)
    });
    text.await.ok().and_then(Result::ok).ok_or_else(|| unavailable(row))
}

fn next<T>(row: &PlannedRow, access_token: &str, expires: (Option<i64>, Option<i64>), tokens: T) -> Result<Next<T>, FetchResult> {
    match credentials::plan_token_source(false, expires.0, expires.1, Utc::now().timestamp_millis()) {
        credentials::TokenPlan::UseLive | credentials::TokenPlan::UseSnapshot => Ok(Next::Use(access_token.to_string())),
        credentials::TokenPlan::RefreshSnapshot => Ok(Next::Renew(tokens)),
        credentials::TokenPlan::WaitForCli | credentials::TokenPlan::NeedsRelogin => {
            Err(FetchResult { usage: profile_usage(row, UsageRowState::NeedsRelogin, Some(ERROR_NEEDS_RELOGIN), None) })
        }
    }
}

/// seen = 順番を待つ前に読んだトークン
pub(super) async fn claude(
    base: &Path, row: &PlannedRow, seen: &credentials::ClaudeTokens,
) -> Result<Next<credentials::ClaudeTokens>, FetchResult> {
    let now = credentials::claude_tokens(&reread(base, row).await?).map_err(|_| unavailable(row))?;
    if now.refresh_token == seen.refresh_token && now.access_token == seen.access_token {
        return Ok(Next::Renew(now));
    }
    let (token, expires) = (now.access_token.clone(), (Some(now.expires_at_ms), now.refresh_expires_at_ms));
    next(row, &token, expires, now)
}

pub(super) async fn codex(
    base: &Path, row: &PlannedRow, seen: &credentials::CodexTokens,
) -> Result<Next<credentials::CodexTokens>, FetchResult> {
    let now = credentials::codex_tokens(&reread(base, row).await?).map_err(|_| unavailable(row))?;
    if now.refresh_token == seen.refresh_token && now.access_token == seen.access_token {
        return Ok(Next::Renew(now));
    }
    let (token, expires) = (now.access_token.clone(), (now.access_expires_at_ms, None));
    next(row, &token, expires, now)
}

/// 更新が断られたことを控える。断られている間に、控えが新しいログインに替わっていたら、何も書かずに false
pub(super) async fn remember_rejection(app: &UsageApp, row: &PlannedRow, sent: &str) -> bool {
    let record = "get_account_usage_refresh_record";
    let Ok(base) = app.data_dir() else {
        app.log(record, &format!("profile={} app_data_dir_unavailable", row.profile_id));
        return true;
    };
    let (id, sent) = (row.profile_id.clone(), sent.to_string());
    let result = tokio::task::spawn_blocking(move || keep::record_refresh_rejection_of(&base, &id, &sent, Utc::now().to_rfc3339()));
    result.await.unwrap_or_else(|error| Err(error.to_string())).unwrap_or_else(|error| {
        app.log(record, &format!("profile={} {error}", row.profile_id));
        true
    })
}
