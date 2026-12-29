//! GoalDesk: Mac の Keychain に、Claude のログインを書く。
//!
//! mycmux の書き方 (`security add-generic-password … -w` に標準入力から渡す) は、値を 128 文字で切り、それでも成功と答える
//! (2026-12-29 に Mac mini で、使い捨てのキーチェーンとダミーの値で確かめた。454 文字が 128 文字になった)。
//! 16 進で渡す `-X` は切れない。書いたあとに読み戻し、渡した物と同じでなければ、前の値に戻す。

use std::fmt::Write as _;

/// `security -i` に 1 行で渡す長さの上限。4,096 バイトを超えると、途中で切れる
const LINE_LIMIT: usize = 4_000;

/// Keychain に入れる字。1 行の JSON で、ASCII だけにする。ほかの字が入っていると、security は読むときに 16 進で返す
fn one_line(text: &str) -> Option<String> {
    let value: serde_json::Value = serde_json::from_str(text).ok()?;
    let mut line = String::new();
    for letter in serde_json::to_string(&value).ok()?.chars() {
        if letter.is_ascii() {
            line.push(letter);
        } else {
            for unit in letter.encode_utf16(&mut [0; 2]) {
                write!(line, "\\u{unit:04x}").ok()?;
            }
        }
    }
    Some(line)
}

/// security が 16 進で返した値を、元の字に戻す
pub(super) fn decode(text: &str) -> String {
    if !text.starts_with('{') {
        if let Some(text) = hex::decode(text).ok().and_then(|bytes| String::from_utf8(bytes).ok()) {
            return text;
        }
    }
    text.to_string()
}

/// `security -i` に渡す 1 行。長すぎるか、名前に引用符があるときは None
fn command_line(account: &str, service: &str, value: &str) -> Option<String> {
    let line = format!("add-generic-password -U -a \"{account}\" -s \"{service}\" -X \"{}\"\n", hex::encode(value));
    (line.len() < LINE_LIMIT && !account.contains(['"', '\\', '\n']) && !service.contains(['"', '\\', '\n'])).then_some(line)
}

#[cfg(target_os = "macos")]
mod mac {
    use std::io::Write;
    use std::path::PathBuf;
    use std::process::{Command, Stdio};

    use super::super::claude::{read_credentials_status, remove_keychain_credentials, ClaudePaths, CredentialStore, CredentialsRead};
    use super::super::{ERR_RESTORE_FAILED, ERR_SNAPSHOT_INVALID};

    /// 項目の「アカウント」。Claude Code と同じ名前にしないと、同じサービス名の項目が 2 つできる
    fn account() -> Option<String> {
        std::env::var("USER").ok().filter(|name| !name.is_empty()).or_else(|| {
            let output = Command::new("/usr/bin/id").arg("-un").output().ok()?;
            Some(String::from_utf8(output.stdout).ok()?.trim().to_string()).filter(|name| !name.is_empty())
        })
    }

    fn put(account: &str, service: &str, value: &str) -> Option<()> {
        let mut security = Command::new("/usr/bin/security");
        security.stdout(Stdio::null()).stderr(Stdio::null());
        let Some(line) = super::command_line(account, service, value) else {
            // 標準入力の 1 行に入らない長さ。動いている一瞬だけ、同じ利用者のほかのプロセスから引数が見える
            security.args(["add-generic-password", "-U", "-a", account, "-s", service, "-X", &hex::encode(value)]);
            return security.stdin(Stdio::null()).status().ok()?.success().then_some(());
        };
        let mut child = security.arg("-i").stdin(Stdio::piped()).spawn().ok()?;
        let sent = child.stdin.take()?.write_all(line.as_bytes());
        (child.wait().ok()?.success() && sent.is_ok()).then_some(())
    }

    pub(crate) fn write(service: &str, text: &str) -> Result<(), String> {
        let next = super::one_line(text).ok_or_else(|| ERR_SNAPSHOT_INVALID.to_string())?;
        let account = account().ok_or_else(|| ERR_RESTORE_FAILED.to_string())?;
        let paths = ClaudePaths { credentials: PathBuf::new(), claude_json: PathBuf::new(), store: CredentialStore::Keychain { service: service.to_string() } };
        let before = read_credentials_status(&paths);
        if put(&account, service, &next).is_some() && read_credentials_status(&paths) == CredentialsRead::Found(next) {
            return Ok(());
        }
        match before {
            CredentialsRead::Found(before) => drop(super::one_line(&before).and_then(|before| put(&account, service, &before))),
            CredentialsRead::LoggedOut => remove_keychain_credentials(service),
            CredentialsRead::Unavailable => {}
        }
        Err(ERR_RESTORE_FAILED.to_string())
    }
}

#[cfg(target_os = "macos")]
pub(super) use mac::write;

#[cfg(not(target_os = "macos"))]
pub(super) fn write(_service: &str, _text: &str) -> Result<(), String> {
    Err(super::ERR_RESTORE_FAILED.to_string()) // Mac のほかには、この置き場が無い
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_value_is_one_ascii_line_that_means_the_same() {
        let text = "{\n  \"claudeAiOauth\": {\"accessToken\": \"a\"},\n  \"mcpOAuth\": {\"資料|𝄞\": \"\\n\"}\n}";
        let line = one_line(text).unwrap();
        assert!(line.is_ascii() && !line.contains('\n'));
        let same = |text: &str| serde_json::from_str::<serde_json::Value>(text).unwrap();
        assert_eq!(same(&line), same(text));
        assert_eq!(one_line("not json"), None);
    }

    #[test]
    fn a_value_shown_in_hex_is_read_back() {
        let text = "{\"名前\":1}";
        assert_eq!(decode(&hex::encode(text)), text);
        assert_eq!(decode("{\"a\":1}"), "{\"a\":1}");
        assert_eq!(decode("not hex"), "not hex");
    }

    #[test]
    fn a_long_value_or_a_quoted_name_does_not_go_through_the_command_line() {
        let line = command_line("kari", "Claude Code-credentials", "{}").unwrap();
        assert_eq!(line, "add-generic-password -U -a \"kari\" -s \"Claude Code-credentials\" -X \"7b7d\"\n");
        assert!(command_line("kari", "s", &"x".repeat(1_900)).is_some());
        assert_eq!(command_line("kari", "s", &"x".repeat(2_000)), None);
        assert_eq!(command_line("ka\"ri", "s", "{}"), None);
    }

    /// 本物の Keychain に書かないように、使い捨てのキーチェーンを既定にした偽の HOME (kensa/keychain.py) の中でだけ動く
    #[cfg(target_os = "macos")]
    #[test]
    fn a_real_keychain_keeps_every_letter() {
        if std::env::var("GOALDESK_KENSA_KEYCHAIN").is_err() {
            return;
        }
        use super::super::claude::{read_credentials_status, remove_keychain_credentials, ClaudePaths, CredentialStore, CredentialsRead};
        let service = "goaldesk kensa-credentials";
        let paths = ClaudePaths { credentials: Default::default(), claude_json: Default::default(), store: CredentialStore::Keychain { service: service.into() } };
        for length in [50, 129, 400, 1_800, 1_880, 2_000, 9_000] {
            let text = serde_json::json!({ "claudeAiOauth": { "accessToken": "x".repeat(length) }, "mcpOAuth": { "資料": 1 } }).to_string();
            write(service, &text).unwrap();
            assert_eq!(read_credentials_status(&paths), CredentialsRead::Found(one_line(&text).unwrap()), "{length}");
            println!("{} 文字を書いて読み戻した", text.len());
        }
        remove_keychain_credentials(service);
        assert_eq!(read_credentials_status(&paths), CredentialsRead::LoggedOut);
    }
}
