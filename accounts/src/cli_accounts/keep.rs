//! GoalDesk: ログインを失わないための確かめ。mycmux から写したコード (mod.rs・api.rs・claude.rs・commands/usage.rs) が、1〜数行で呼ぶ。
//!
//! 更新用トークンは 1 回しか使えない。控えの無いログインを上書きしても、使い終わったトークンを控えに残しても、ログインし直しになる。

use std::{collections::BTreeMap, fs, path::{Path, PathBuf}};

use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};

use super::{
    atomic::write_atomic, claude, claude_snapshot_names, codex, grok, json_splice, mutation_guard, paths_for, read_single_file_login, registry,
    save_captured_account, snapshot::{self, StoredSnapshot}, token_owner::OwnerLookup, UnverifiedPolicy,
    CliAccountProfile, CliLiveLogin, CliProvider, ERR_ACCOUNTS_UNAVAILABLE, ERR_BACKUP_FAILED, ERR_CODEX_IDENTITY_UNREADABLE,
    ERR_GROK_IDENTITY_UNREADABLE, ERR_LIVE_LOGIN_UNAVAILABLE, ERR_PROFILE_NOT_FOUND, ERR_REGISTRY_SAVE_FAILED,
};
use crate::usage::credentials;

// 切り替えを断る理由。使用中のログインを控えられないまま上書きすると、そのログインは無くなる
/// 持ち主を確かめられず、どの控えにも同じ物が無い
pub(crate) const ERR_LIVE_LOGIN_UNSAVED: &str = "cli_account.error.live_login_unsaved";
/// 登録していないアカウントの物
pub(crate) const ERR_LIVE_LOGIN_UNREGISTERED: &str = "cli_account.error.live_login_unregistered";
/// アカウントの名前が無い (Codex の API キーなど)
pub(crate) const ERR_LIVE_LOGIN_NAMELESS: &str = "cli_account.error.live_login_nameless";
/// 一覧にあるアカウントと同じ会社の、別の人の物
pub(crate) const ERR_SAME_WORKSPACE: &str = "cli_account.error.codex_same_workspace";

// ---------- 切り替えの前: 使用中のログインを上書きしてよいか ----------

/// 控えてから替えるログインがあるか。控えられないログインが入っているときは、切り替えを止める
pub(super) fn has_login_to_file(
    base: &Path, live: &CliLiveLogin, copy: Option<&StoredSnapshot>, claude_paths: &claude::ClaudePaths,
) -> Result<bool, String> {
    let named = live.present && live.identity_key.is_some();
    if live.provider == CliProvider::Claude {
        if let Some(error) = &live.error {
            return Err(error.clone());
        }
        return match claude::read_credentials_status(claude_paths) {
            claude::CredentialsRead::LoggedOut => Ok(false), // 名前だけが残っている。控える物も、失う物も無い
            claude::CredentialsRead::Unavailable => Err(ERR_LIVE_LOGIN_UNAVAILABLE.to_string()),
            claude::CredentialsRead::Found(_) if named => Ok(true),
            claude::CredentialsRead::Found(text) => match claude_token(&text) {
                Some(token) if !is_spare(base, &token) => Err(ERR_LIVE_LOGIN_UNSAVED.to_string()),
                _ => Ok(false),
            },
        };
    }
    match live.error.as_deref() {
        // 一瞬読めなかっただけかもしれない
        Some(error) if [ERR_CODEX_IDENTITY_UNREADABLE, ERR_GROK_IDENTITY_UNREADABLE].contains(&error) => Err(error.to_string()),
        _ if named => Ok(true),
        _ if copy.is_some_and(holds_secret) => Err(ERR_LIVE_LOGIN_NAMELESS.to_string()),
        _ => Ok(false),
    }
}

/// Codex のアカウントの番号は、人ではなく会社 (ワークスペース) の物。番号が同じでも、メールアドレスが違えば別の人
fn is_other_mail(saved: Option<&str>, now: Option<&str>) -> bool {
    matches!((saved, now), (Some(saved), Some(now)) if !saved.eq_ignore_ascii_case(now))
}

/// 控えを new で書き換えてよいか。別の人の物なら断る。書き換えると、前の人のログインが無くなる
pub(super) fn same_person(base: &Path, id: &str, new: &StoredSnapshot) -> Result<(), String> {
    let (Ok(StoredSnapshot::Codex(saved)), StoredSnapshot::Codex(new)) = (snapshot::load(base, id), new) else { return Ok(()) };
    let mail = |text: &str| codex::identity_from_text(text).email;
    if is_other_mail(mail(&saved.auth_text).as_deref(), mail(&new.auth_text).as_deref()) {
        return Err(ERR_SAME_WORKSPACE.to_string());
    }
    Ok(())
}

/// 番号の同じアカウント profile を、「使用中」と出してよいか
pub(super) fn same_mail(profile: &CliAccountProfile, live: &CliLiveLogin) -> bool {
    live.provider != CliProvider::Codex || !is_other_mail(profile.email.as_deref(), live.email.as_deref())
}

/// 使用中のログインが、まだ一覧に無いアカウントの物だった (ターミナルでログインしたばかり)。その場で一覧に入れて、番号を返す。入れられなければ、切り替えを断る
pub(super) fn register_live(
    base: &Path, file: &mut registry::CliAccountsFile, live: CliLiveLogin, copy: StoredSnapshot, lookup: OwnerLookup,
) -> Result<String, String> {
    let profile = save_captured_account(base, copy, live, None, lookup, UnverifiedPolicy::Refuse)
        .map_err(|error| if [ERR_REGISTRY_SAVE_FAILED, ERR_SAME_WORKSPACE].contains(&error.as_str()) { error } else { ERR_LIVE_LOGIN_UNREGISTERED.to_string() })?;
    let id = profile.id.clone();
    registry::upsert_by_identity_key(file, profile);
    Ok(id)
}

/// 登録簿を書けなかった。いま作った控えは、一覧に無くて使う手段が無いので消す。一覧にあるアカウントの控えは残す
pub(super) fn not_listed(base: &Path, id: &str) -> String {
    if registry::load(base).is_ok_and(|file| file.profiles.iter().all(|profile| profile.id != id)) {
        let _ = snapshot::remove(base, id);
    }
    ERR_REGISTRY_SAVE_FAILED.to_string()
}

/// 持ち主の控えに入れられなかった Claude のログインを、上書きしてよいか。よければ、画面に出す知らせを返す。
/// named = 持ち主を確かめられず、名前だけが分かっているアカウント
pub(super) fn unfiled(
    base: &Path, live: &StoredSnapshot, named: Option<&CliAccountProfile>, refusal: &str, warning: &str,
) -> Result<Option<String>, String> {
    let StoredSnapshot::Claude(stored) = live else { return Ok(None) };
    let Some(token) = claude_token(&stored.credentials_text) else {
        return Ok(Some(warning.to_string())); // 期限が過ぎている。失う物は無い
    };
    // 名前だけが合っていて、中身は別の人の物のことがある。画面でログインし直す前の物だと分かるときだけ、新しい控えの方を残す
    let renewed = |profile| snapshot::saved_login_is_newer(base, profile, live, &[]) && continues_replaced(base, profile, &stored.credentials_text);
    if is_spare(base, &token) || named.is_some_and(renewed) {
        return Ok(None);
    }
    Err(refusal.to_string())
}

/// まだ使えるかもしれないトークン。無いか、期限が過ぎていれば None。期限の書いていない物は、使えると見る (上書きしない側に倒す)
fn claude_token(text: &str) -> Option<String> {
    let (token, end) = claude_login(text)?;
    end.is_none_or(|end| end > Utc::now().timestamp_millis()).then_some(token)
}

/// 更新用トークンと、ログインが切れる時刻。更新用が無ければ、アクセス用の物
fn claude_login(text: &str) -> Option<(String, Option<i64>)> {
    let value: Value = serde_json::from_str(text).ok()?;
    let login = value.get("claudeAiOauth")?;
    let field = |name: &str| login.get(name).and_then(Value::as_str).filter(|token| !token.trim().is_empty());
    let (token, end) = match field("refreshToken") {
        Some(token) => (token, "refreshTokenExpiresAt"),
        None => (field("accessToken")?, "expiresAt"),
    };
    Some((token.to_string(), login.get(end).and_then(Value::as_i64)))
}

/// 控えのファイルを全部読んだ物。読めない物は Err
fn all_kept(base: &Path) -> Option<impl Iterator<Item = Result<StoredSnapshot, String>> + '_> {
    let files = fs::read_dir(snapshot::snapshot_dir(base)).ok()?;
    Some(files.flatten().filter_map(|file| Some(file.path().file_stem()?.to_str()?.to_owned())).map(|id| snapshot::load(base, &id)))
}

/// 上書きしても失わないログインか。一覧にあるアカウントの控えに同じ物があるか、画面でログインし直したときに、そのアカウントの新しい物に置き換えてある。
/// 一覧に無い控えは、画面から使う手段が無いので数えない
fn is_spare(base: &Path, token: &str) -> bool {
    let Ok(file) = registry::load(base) else { return false };
    let replaced = replaced_logins(base).1;
    file.profiles.iter().any(|profile| match snapshot::load(base, &profile.id) {
        Ok(StoredSnapshot::Claude(saved)) => claude_token(&saved.credentials_text).as_deref() == Some(token)
            || replaced.get(&profile.id).is_some_and(|old| old.iter().any(|old| old.token == fingerprint(token))),
        _ => false,
    })
}

// ---------- 画面でログインし直したとき ----------

/// 画面でログインし直す前の、そのアカウントのログイン。次に切り替えるまで、使用中のファイルに残っている
#[derive(Clone, Serialize, Deserialize)]
struct Replaced {
    /// 更新用トークンの SHA-256
    token: String,
    /// ログインが切れる時刻
    end: Option<i64>,
}

/// トークンを更新しても、ログインが切れる時刻は変わらない。CLI が計算した分の、わずかなずれだけがある (snapshot.rs と同じ幅)
const SAME_LOGIN_END: i64 = 10 * 60 * 1000;

fn replaced_logins(base: &Path) -> (PathBuf, BTreeMap<String, Vec<Replaced>>) {
    let path = crate::test_profile::runtime_dir().unwrap_or_else(|_| base.to_path_buf()).join("replaced_logins.json");
    let logins = fs::read(&path).ok().and_then(|bytes| serde_json::from_slice(&bytes).ok()).unwrap_or_default();
    (path, logins)
}

fn fingerprint(token: &str) -> String {
    hex::encode(Sha256::digest(token.as_bytes()))
}

/// 控えの Claude のログインを、別のログインで置き換える前に呼ぶ。印を書けなくても、あとの切り替えが理由を出して断るだけなので、ここでは止めない
pub(super) fn remember_replaced(base: &Path, id: &str, new: &StoredSnapshot) {
    let (Ok(StoredSnapshot::Claude(old)), StoredSnapshot::Claude(new)) = (snapshot::load(base, id), new) else { return };
    let Some((token, end)) = claude_login(&old.credentials_text) else { return };
    if claude_login(&new.credentials_text).is_some_and(|(new, _)| new == token) {
        return;
    }
    let (path, mut logins) = replaced_logins(base);
    let list = logins.entry(id.to_string()).or_default();
    list.push(Replaced { token: fingerprint(&token), end });
    list.drain(..list.len().saturating_sub(5));
    if let Ok(text) = serde_json::to_string(&logins) {
        let _ = write_atomic(&path, text.as_bytes());
    }
}

/// 使用中のログイン live は、画面でログインし直す前のこのアカウントの物を、CLI が更新した物か。切れる時刻が同じなら、そう見る。
/// 続けて登録したアカウントどうしも、切れる時刻が近い。ほかのアカウントの物かもしれないときは false (上書きしない側に倒す)
fn continues_replaced(base: &Path, profile: &CliAccountProfile, live: &str) -> bool {
    let Some((_, end)) = claude_login(live) else { return false };
    let old = replaced_logins(base).1.remove(&profile.id).unwrap_or_default();
    let same = |other: Option<i64>| matches!((other, end), (Some(other), Some(end)) if other.abs_diff(end) <= SAME_LOGIN_END as u64);
    old.iter().any(|old| same(old.end)) && all_kept(base).is_some_and(|mut all| all.all(|saved| match saved {
        Ok(StoredSnapshot::Claude(saved)) if !claude_snapshot_names(&saved, &profile.identity_key) => {
            claude_login(&saved.credentials_text).is_some_and(|(_, other)| other.is_some() && !same(other))
        }
        saved => saved.is_ok(),
    }))
}

/// トークンか API キーが入っているか
fn holds_secret(copy: &StoredSnapshot) -> bool {
    fn search(value: &Value) -> bool {
        const NAMES: [&str; 6] = ["OPENAI_API_KEY", "access_token", "refresh_token", "id_token", "key", "api_key"];
        match value {
            Value::Object(members) => members.iter().any(|(name, value)| match value {
                Value::String(text) => NAMES.contains(&name.as_str()) && !text.trim().is_empty(),
                other => search(other),
            }),
            _ => false,
        }
    }
    let text = match copy {
        StoredSnapshot::Claude(copy) => &copy.credentials_text,
        StoredSnapshot::Codex(copy) => &copy.auth_text,
        StoredSnapshot::Grok(copy) => &copy.grok_auth_text,
    };
    serde_json::from_str(text).is_ok_and(|value| search(&value))
}

/// 画面でログインし直した物が、控えで待っているか。使用中のログインが使えそうに見えても、新しい方に替える。別の人の物なら、切り替えの中で断る
pub(super) fn renewal_is_waiting(
    base: &Path, target: &CliAccountProfile, claude_paths: &claude::ClaudePaths, codex_paths: &codex::CodexPaths, grok_paths: &grok::GrokPaths,
) -> bool {
    let live = match read_single_file_login(target.provider, codex_paths, Some(grok_paths)) {
        Some((_, copy)) => copy,
        None => claude::capture(claude_paths).ok().map(|(copy, _)| StoredSnapshot::Claude(copy)),
    };
    let files = paths_for(target.provider, claude_paths, codex_paths, Some(grok_paths));
    live.is_some_and(|live| same_person(base, &target.id, &live).is_err() || snapshot::saved_login_is_newer(base, target, &live, &files))
}

/// Mac の Claude のログインは Keychain にあり、ファイルの控えに入らない。同じフォルダに、同じ名前で置く
pub(super) fn back_up_keychain(dir: &Path, provider: CliProvider, paths: &claude::ClaudePaths) -> Result<(), String> {
    if provider != CliProvider::Claude || paths.store == claude::CredentialStore::File {
        return Ok(());
    }
    match claude::read_credentials(paths) {
        Some(text) => write_atomic(&dir.join(".credentials.json"), text.as_bytes()).map_err(|_| ERR_BACKUP_FAILED.to_string()),
        None => Ok(()),
    }
}

// ---------- 切り替えの書き込み: アカウントに付かない物を残す ----------

/// MCP の接続とプラグインのログイン。アカウントの物ではないので、切り替えても使用中の物を残す
fn is_shared(name: &str) -> bool {
    name.starts_with("mcp") || name == "pluginSecrets"
}

/// 控えのログイン saved に、使用中のファイル live の MCP とプラグインのログインを重ねた物。
/// 同じ接続先なら使用中の側を採る (控えの方は、更新用トークンを使い終わっている)。片方にしか無い接続先は残す
pub(super) fn with_shared_members(saved: &str, live: Option<&str>) -> String {
    let members = |text: &str| serde_json::from_str::<Map<String, Value>>(text).ok();
    let (Some(old), Some(now)) = (members(saved), live.and_then(members)) else { return saved.to_string() };
    let mut text = saved.to_string();
    for (name, value) in now.into_iter().filter(|(name, _)| is_shared(name)) {
        let merged = match (old.get(&name), value) {
            (Some(Value::Object(old)), Value::Object(now)) => Value::Object(old.clone().into_iter().chain(now).collect()),
            (_, value) => value,
        };
        if old.get(&name) != Some(&merged) {
            match json_splice::replace_top_level_member(&text, &name, &merged.to_string()) {
                Ok(next) => text = next,
                Err(_) => return saved.to_string(),
            }
        }
    }
    text
}

// ---------- トークンの更新 ----------

/// 控えのファイルを、いま書き直せるか。書けないときに更新を頼むと、返ってきたトークンを控えられない
pub(crate) fn can_rewrite(base: &Path, id: &str) -> bool {
    let Ok(_guard) = mutation_guard() else { return false };
    if snapshot::validate_snapshot_id(id).is_err() {
        return false;
    }
    let path = snapshot::snapshot_dir(base).join(format!("{id}.json"));
    fs::read(&path).is_ok_and(|bytes| write_atomic(&path, &bytes).is_ok())
}

/// 登録を外したアカウントか。登録簿が無いか読めないときは、外したとは言えないので false
pub(crate) fn is_unregistered(base: &Path, id: &str) -> bool {
    registry::path(base).is_file() && registry::load(base).is_ok_and(|file| file.profiles.iter().all(|profile| profile.id != id))
}

/// 断られた更新用トークンが、まだ控えにあるときだけ「ログイン切れ」の印を付ける。その間に控えが新しくなっていれば、付けずに false
pub(crate) fn record_refresh_rejection_of(base: &Path, id: &str, sent: &str, rejected_at: String) -> Result<bool, String> {
    let _guard = mutation_guard()?;
    let saved = snapshot::load(base, id).ok().and_then(|saved| match saved {
        StoredSnapshot::Claude(saved) => credentials::claude_tokens(&saved.credentials_text).ok().map(|tokens| tokens.refresh_token),
        StoredSnapshot::Codex(saved) => credentials::codex_tokens(&saved.auth_text).ok().and_then(|tokens| tokens.refresh_token),
        StoredSnapshot::Grok(saved) => credentials::grok_tokens(&saved.grok_auth_text).ok().map(|tokens| tokens.refresh_token),
    });
    if saved.is_some_and(|saved| saved != sent) {
        return Ok(false);
    }
    let mut file = registry::load(base).map_err(|_| ERR_ACCOUNTS_UNAVAILABLE.to_string())?;
    let profile = file.profiles.iter_mut().find(|profile| profile.id == id).ok_or_else(|| ERR_PROFILE_NOT_FOUND.to_string())?;
    profile.refresh_rejected_at = Some(rejected_at);
    registry::save(base, &file).map_err(|_| ERR_REGISTRY_SAVE_FAILED.to_string())?;
    Ok(true)
}
