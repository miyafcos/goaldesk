//! mycmux の試用プロファイルの代わり。GoalDesk に試用プロファイルは無く、置き場は起動の引数で決まる

use std::path::PathBuf;
use std::sync::OnceLock;

static OWN: OnceLock<PathBuf> = OnceLock::new();

/// GoalDesk の置き場。記録を書く
pub fn set_runtime_dir(dir: PathBuf) {
    let _ = OWN.set(dir);
}

pub fn runtime_dir() -> Result<PathBuf, String> {
    OWN.get().cloned().ok_or_else(|| "the data directory is not set".to_string())
}

pub fn app_data_dir_from(dir: PathBuf) -> PathBuf {
    dir
}

/// 検査用ビルドでは、この PC の agy のログインに触らない。cargo test でここを通るのは、偽の agy を渡すテストだけ
pub fn blocks_real_gemini() -> bool {
    cfg!(feature = "kensa")
}
