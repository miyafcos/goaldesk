//! ログイン情報を読む場所と、通信先。
//!
//! ふつうのビルドは、本物のホームフォルダと本物のサービスだけを使う。検査用ビルド (feature "kensa") と cargo test は逆に、偽の物しか使えない。
//! 引数で選べるようにすると、検査のつもりで本物を書き換える事故が起きるので、ビルドで分けてある。

use std::env::VarError;
use std::path::PathBuf;
#[cfg(feature = "kensa")]
use std::sync::OnceLock;

#[cfg(feature = "kensa")]
static HOME: OnceLock<PathBuf> = OnceLock::new();

/// 検査用ビルドが使う、偽のホームフォルダ
#[cfg(feature = "kensa")]
pub fn set(dir: PathBuf) {
    HOME.set(dir).expect("the home was set twice");
}

pub fn home_dir() -> Option<PathBuf> {
    #[cfg(test)]
    return Some(std::env::temp_dir().join("goaldesk-accounts-no-home"));
    #[cfg(all(not(test), feature = "kensa"))]
    return HOME.get().cloned();
    #[cfg(all(not(test), not(feature = "kensa")))]
    dirs::home_dir()
}

/// CODEX_HOME と GROK_HOME。検査では、親のプロセスから渡っていても見ない
pub fn env_home(name: &str) -> Result<String, VarError> {
    if cfg!(any(test, feature = "kensa")) {
        return Err(VarError::NotPresent);
    }
    std::env::var(name)
}

#[cfg(not(feature = "kensa"))]
#[macro_export]
macro_rules! net_url {
    ($host:literal, $path:literal) => {
        concat!("https://", $host, $path)
    };
}

/// 検査用ビルドの通信先。ポートは検査のスクリプト (kensa/nise_saba.py) と同じ
#[cfg(feature = "kensa")]
#[macro_export]
macro_rules! net_url {
    ($host:literal, $path:literal) => {
        concat!("http://127.0.0.1:18990/", $host, $path)
    };
}
