//! 登録したアカウントの置き場。
//!
//! mycmux に登録済みのアカウントがあれば、その置き場をそのまま使う。ログインし直さずに引き継げて、mycmux に戻しても続きから使える。
//! 使っている間は GoalDesk の置き場へ控えを取り、mycmux の置き場が無くなったら、控えた方だけを使う。

use std::fs;
use std::path::{Path, PathBuf};

use crate::util::atomic_write::AtomicWrite;

const REGISTRY: &str = "cli_accounts.json";
const FILES: [&str; 3] = ["cli_account_launch_tokens.json", "gemini_accounts.json", REGISTRY]; // 登録簿は最後。控えの無いアカウントが載るのを防ぐ
const DIRS: [&str; 2] = ["cli_account_snapshots", "gemini_account_snapshots"];
const MARK: &str = "goaldesk_store.json"; // これがあれば、GoalDesk の置き場だけを使う

#[derive(Clone)]
pub struct Store {
    base: PathBuf,
    own: PathBuf,
}

impl Store {
    pub fn open(own: PathBuf, other: Option<PathBuf>) -> Result<Self, String> {
        fs::create_dir_all(&own).map_err(|error| format!("cannot create the data directory: {error}"))?;
        // mycmux の登録簿があるのに読めないときは、止まる。控えに切り替えると、古いログインで動き始める
        let shared = match other {
            Some(other) if !own.join(MARK).exists() && count(&other)? > 0 => Some(other),
            _ => None,
        };
        Ok(Self { base: shared.unwrap_or_else(|| own.clone()), own })
    }

    pub fn base(&self) -> &Path {
        &self.base
    }

    /// mycmux の置き場を使っているか
    pub fn shared(&self) -> bool {
        self.base != self.own
    }

    /// 控えを今の中身に合わせる。書いた数と消した数の合計を返す
    pub fn mirror(&self) -> Result<usize, String> {
        if !self.shared() {
            if !self.own.join(MARK).exists() && count(&self.own)? > 0 {
                write(&self.own.join(MARK), br#"{"version":1}"#)?;
            }
            return Ok(0);
        }
        count(&self.base)?; // 登録簿を読めない間は、控えに触らない
        let mut changed = 0;
        for name in DIRS {
            let (from, to) = (self.base.join(name), self.own.join(name));
            let Some(names) = json_names(&from) else { continue };
            for file in &names {
                changed += copy(&from.join(file), &to.join(file))? as usize;
            }
            // 登録を外したアカウントのログインを、控えに残さない
            for file in json_names(&to).unwrap_or_default() {
                if !names.contains(&file) && !from.join(&file).exists() {
                    fs::remove_file(to.join(&file)).map_err(|error| format!("cannot remove a copy: {error}"))?;
                    changed += 1;
                }
            }
        }
        for name in FILES {
            if self.base.join(name).is_file() {
                changed += copy(&self.base.join(name), &self.own.join(name))? as usize;
            }
        }
        Ok(changed)
    }
}

/// 登録してあるアカウントの数。登録簿が無ければ 0
fn count(dir: &Path) -> Result<usize, String> {
    let path = dir.join(REGISTRY);
    let text = match fs::read_to_string(path) {
        Ok(text) => text,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(0),
        Err(error) => return Err(format!("cannot read the account list: {error}")),
    };
    let value: serde_json::Value = serde_json::from_str(&text).map_err(|error| format!("cannot parse the account list: {error}"))?;
    Ok(value.get("profiles").and_then(serde_json::Value::as_array).map_or(0, Vec::len))
}

fn json_names(dir: &Path) -> Option<Vec<std::ffi::OsString>> {
    let mut names = Vec::new();
    for entry in fs::read_dir(dir).ok()? {
        let entry = entry.ok()?;
        if entry.path().extension().is_some_and(|ext| ext == "json") && entry.path().is_file() {
            names.push(entry.file_name());
        }
    }
    Some(names)
}

fn copy(from: &Path, to: &Path) -> Result<bool, String> {
    let bytes = fs::read(from).map_err(|error| format!("cannot read an account file: {error}"))?;
    if fs::read(to).is_ok_and(|old| old == bytes) {
        return Ok(false);
    }
    write(to, &bytes).map(|_| true)
}

fn write(path: &Path, bytes: &[u8]) -> Result<(), String> {
    AtomicWrite::new("copy", "cannot replace a copy").create_parents().write_bytes(path, bytes)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn accounts(dir: &Path, ids: &[&str]) {
        fs::create_dir_all(dir.join(DIRS[0])).unwrap();
        for id in ids {
            fs::write(dir.join(DIRS[0]).join(format!("{id}.json")), format!("login of {id}")).unwrap();
        }
        let list: Vec<_> = ids.iter().map(|id| serde_json::json!({ "id": id })).collect();
        fs::write(dir.join(REGISTRY), serde_json::json!({ "profiles": list }).to_string()).unwrap();
    }

    fn login(dir: &Path, id: &str) -> Option<String> {
        fs::read_to_string(dir.join(DIRS[0]).join(format!("{id}.json"))).ok()
    }

    #[test]
    fn uses_the_mycmux_accounts_and_keeps_a_copy_that_works_after_mycmux_is_gone() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        accounts(&other, &["claude-a", "claude-b"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        assert!(store.shared() && store.base() == other);
        assert_eq!(store.mirror(), Ok(3));
        assert_eq!(store.mirror(), Ok(0));
        fs::write(other.join(DIRS[0]).join("claude-a.json"), "renewed").unwrap();
        assert_eq!(store.mirror(), Ok(1));

        fs::remove_dir_all(&other).unwrap();
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        assert!(!store.shared());
        assert_eq!((login(store.base(), "claude-a"), login(store.base(), "claude-b")), (Some("renewed".into()), Some("login of claude-b".into())));
        store.mirror().unwrap();

        // あとから mycmux を入れ直しても、GoalDesk の登録は消えたように見えない
        accounts(&other, &["claude-c"]);
        assert!(!Store::open(own, Some(other)).unwrap().shared());
    }

    #[test]
    fn a_removed_account_leaves_no_login_in_the_copy() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        accounts(&other, &["claude-a", "claude-b"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        store.mirror().unwrap();
        fs::remove_file(other.join(DIRS[0]).join("claude-b.json")).unwrap();
        accounts(&other, &["claude-a"]);
        store.mirror().unwrap();
        assert_eq!((login(&own, "claude-a").is_some(), login(&own, "claude-b")), (true, None));
    }

    #[test]
    fn an_unreadable_list_stops_instead_of_falling_back_to_old_logins() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        accounts(&own, &["claude-a"]);
        accounts(&other, &["claude-a"]);
        fs::write(other.join(REGISTRY), "{ broken").unwrap();
        assert!(Store::open(own.clone(), Some(other.clone())).is_err());
        assert!(!own.join(MARK).exists());
        accounts(&other, &["claude-a"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        store.mirror().unwrap();
        fs::write(other.join(REGISTRY), "{ broken").unwrap();
        assert!(store.mirror().is_err());
        assert!(login(&own, "claude-a").is_some());
    }

    #[test]
    fn a_pc_without_mycmux_uses_its_own_directory() {
        let dir = tempfile::tempdir().unwrap();
        let own = dir.path().join("goaldesk");
        let store = Store::open(own.clone(), None).unwrap();
        assert_eq!((store.shared(), store.mirror()), (false, Ok(0)));
        assert!(!own.join(MARK).exists());
        accounts(&own, &["claude-a"]);
        store.mirror().unwrap();
        assert!(own.join(MARK).exists());
    }
}
