//! 登録したアカウントの置き場。
//!
//! mycmux に登録済みのアカウントがあれば、その置き場をそのまま使う。ログインし直さずに引き継げて、mycmux に戻しても続きから使える。
//! 使っている間は GoalDesk の置き場へ控えを取り、mycmux の置き場が無くなったら、控えた方だけを使う。
//! mycmux をデータごと消しても控えが残るように、控えを消すのは、登録を外したアカウントの分だけにする。

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use serde_json::Value;

use crate::util::atomic_write::AtomicWrite;

pub const REGISTRY: &str = "cli_accounts.json";
const GEMINI: &str = "gemini_accounts.json";
const FILES: [&str; 3] = ["cli_account_launch_tokens.json", GEMINI, REGISTRY]; // 登録簿は最後。控えの無いアカウントが載るのを防ぐ
const DIRS: [&str; 2] = ["cli_account_snapshots", "gemini_account_snapshots"];
const MARK: &str = "goaldesk_store.json"; // これがあれば、GoalDesk の置き場だけを使う

static CURRENT: OnceLock<Store> = OnceLock::new();

/// この部品が使っている置き場
pub fn set_current(store: &Store) {
    let _ = CURRENT.set(store.clone());
}

/// base が mycmux の置き場なら、その控えがある GoalDesk の置き場
pub fn copy_of(base: &Path) -> Option<PathBuf> {
    CURRENT.get().filter(|store| store.shared() && store.base() == base).map(|store| store.own().to_path_buf())
}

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
            Some(other) if !own.join(MARK).exists() && !ids(&other, REGISTRY)?.unwrap_or_default().is_empty() => Some(other),
            _ => None,
        };
        Ok(Self { base: shared.unwrap_or_else(|| own.clone()), own })
    }

    pub fn base(&self) -> &Path {
        &self.base
    }

    /// GoalDesk の置き場
    pub fn own(&self) -> &Path {
        &self.own
    }

    /// mycmux の置き場を使っているか
    pub fn shared(&self) -> bool {
        self.base != self.own
    }

    /// 控えを今の中身に合わせる。書いた数と消した数の合計を返す
    pub fn mirror(&self) -> Result<usize, String> {
        if !self.shared() {
            if !self.own.join(MARK).exists() && !ids(&self.own, REGISTRY)?.unwrap_or_default().is_empty() {
                write(&self.own.join(MARK), br#"{"version":1}"#)?;
            }
            return Ok(0);
        }
        // 登録簿を読めない間、無いとき、控えと合うアカウントが 1 つも無いとき (別の物に替わった) は、控えに触らない
        let Some(mut registered) = ids(&self.base, REGISTRY)? else { return Ok(0) };
        let copied = ids(&self.own, REGISTRY).ok().flatten().unwrap_or_default();
        if !copied.is_empty() && !copied.iter().any(|id| registered.contains(id)) {
            return Ok(0);
        }
        registered.extend(ids(&self.base, GEMINI)?.unwrap_or_default());
        let mut changed = 0;
        for name in DIRS {
            let (from, to) = (self.base.join(name), self.own.join(name));
            let Some(names) = json_names(&from) else { continue };
            for file in &names {
                changed += copy(&from.join(file), &to.join(file))? as usize;
            }
            // 登録を外したアカウントのログインを、控えに残さない
            for file in json_names(&to).unwrap_or_default() {
                let listed = Path::new(&file).file_stem().and_then(|id| id.to_str()).is_some_and(|id| registered.iter().any(|known| known == id));
                if !listed && !names.contains(&file) && !from.join(&file).exists() {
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

    /// 登録を外したアカウントを、控えからも消す。最後の 1 つを外したときは、mirror では消えない
    pub fn forget(&self, id: &str) -> Result<(), String> {
        let path = self.own.join(REGISTRY);
        let Some(mut list) = registry(&path)?.filter(|_| self.shared()) else { return Ok(()) };
        if let Some(profiles) = list.get_mut("profiles").and_then(Value::as_array_mut) {
            profiles.retain(|profile| profile["id"] != id);
        }
        write(&path, list.to_string().as_bytes())?;
        match fs::remove_file(self.own.join(DIRS[0]).join(format!("{id}.json"))) {
            Err(error) if error.kind() != std::io::ErrorKind::NotFound => Err(format!("cannot remove a copy: {error}")),
            _ => Ok(()),
        }
    }
}

/// 登録簿の中身。ファイルが無ければ None
fn registry(path: &Path) -> Result<Option<Value>, String> {
    match fs::read_to_string(path) {
        Ok(text) => serde_json::from_str(&text).map(Some).map_err(|error| format!("cannot parse the account list: {error}")),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(format!("cannot read the account list: {error}")),
    }
}

/// 登録してあるアカウントの番号。登録簿が無ければ None
fn ids(dir: &Path, name: &str) -> Result<Option<Vec<String>>, String> {
    let Some(list) = registry(&dir.join(name))? else { return Ok(None) };
    let profiles = list.get("profiles").and_then(Value::as_array).map(Vec::as_slice).unwrap_or_default();
    Ok(Some(profiles.iter().filter_map(|profile| profile["id"].as_str().map(str::to_string)).collect()))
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
    // 電源が落ちて中身が失われた物などで、良い控えを失わない
    if serde_json::from_slice::<serde::de::IgnoredAny>(&bytes).is_err() {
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
            fs::write(dir.join(DIRS[0]).join(format!("{id}.json")), format!("\"login of {id}\"")).unwrap();
        }
        let list: Vec<_> = ids.iter().map(|id| serde_json::json!({ "id": id })).collect();
        fs::write(dir.join(REGISTRY), serde_json::json!({ "profiles": list }).to_string()).unwrap();
    }

    fn login(dir: &Path, id: &str) -> Option<String> {
        fs::read_to_string(dir.join(DIRS[0]).join(format!("{id}.json"))).ok().map(|text| text.trim_matches('"').to_string())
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
        fs::write(other.join(DIRS[0]).join("claude-a.json"), "\"renewed\"").unwrap();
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
    fn the_last_removed_account_leaves_no_login_in_the_copy() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        accounts(&other, &["claude-a"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        store.mirror().unwrap();
        fs::remove_file(other.join(DIRS[0]).join("claude-a.json")).unwrap();
        accounts(&other, &[]);
        store.forget("claude-a").unwrap();
        store.mirror().unwrap();
        assert_eq!((login(&own, "claude-a"), ids(&own, REGISTRY)), (None, Ok(Some(Vec::new()))));
    }

    #[test]
    fn deleting_the_mycmux_data_does_not_touch_the_copy() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        let kept = || (login(&own, "claude-a").is_some(), login(&own, "claude-b").is_some(), ids(&own, REGISTRY).unwrap().unwrap().len());
        accounts(&other, &["claude-a", "claude-b"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        store.mirror().unwrap();
        fs::remove_file(other.join(DIRS[0]).join("claude-a.json")).unwrap(); // 消している途中
        store.mirror().unwrap();
        assert_eq!(kept(), (true, true, 2));
        fs::remove_dir_all(&other).unwrap();
        assert_eq!((store.mirror(), kept(), other.exists()), (Ok(0), (true, true, 2), false));
        accounts(&other, &["claude-c"]); // 入れ直した mycmux で、別のアカウントを登録した
        assert_eq!((store.mirror(), kept()), (Ok(0), (true, true, 2)));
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
    fn a_broken_login_does_not_replace_the_good_copy() {
        let dir = tempfile::tempdir().unwrap();
        let (own, other) = (dir.path().join("goaldesk"), dir.path().join("mycmux"));
        accounts(&other, &["claude-a", "claude-b"]);
        let store = Store::open(own.clone(), Some(other.clone())).unwrap();
        store.mirror().unwrap();
        for broken in ["", "\"login of", "\0\0\0\0"] {
            fs::write(other.join(DIRS[0]).join("claude-a.json"), broken).unwrap();
            fs::write(other.join(DIRS[0]).join("claude-b.json"), format!("\"renewed {}\"", broken.len())).unwrap();
            assert_eq!(store.mirror(), Ok(1));
            assert_eq!((login(&own, "claude-a"), login(&own, "claude-b")), (Some("login of claude-a".into()), Some(format!("renewed {}", broken.len()))));
        }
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
