//! 部品の記録。GoalDesk の置き場の logs/accounts.log に 1 行ずつ足す。トークンは書かない (呼ぶ側が、状態の番号と登録の番号だけを渡す)

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;
use std::sync::Mutex;

const MAX_LOG_BYTES: u64 = 1024 * 1024;
static WRITE_LOCK: Mutex<()> = Mutex::new(());

pub fn log(line: &str) {
    crate::usage::logging::private_log(crate::usage::logging::Sink::Diagnostic, format_args!("{line}"), || {
        if cfg!(test) {
            return; // 失敗をわざと起こす検査が多い
        }
        if let Ok(dir) = crate::test_profile::runtime_dir() {
            let _guard = WRITE_LOCK.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
            let _ = append(&dir, line);
        }
    });
}

pub fn warn(module: &str, message: &str) {
    log(&format!("[{module}] {message}"));
}

fn append(dir: &Path, line: &str) -> std::io::Result<()> {
    let dir = dir.join("logs");
    fs::create_dir_all(&dir)?;
    let path = dir.join("accounts.log");
    if fs::metadata(&path).is_ok_and(|meta| meta.len() > MAX_LOG_BYTES) {
        fs::rename(&path, dir.join("accounts.log.1"))?;
    }
    let line = line.replace(['\r', '\n'], " ");
    writeln!(OpenOptions::new().create(true).append(true).open(path)?, "{} {line}", chrono::Local::now().format("%Y-%m-%d %H:%M:%S%.3f"))
}

/// 写した検査が呼ぶ。検査の間は記録を書かないので、フォルダは使わない
#[cfg(test)]
pub async fn with_test_dir<T>(_dir: std::path::PathBuf, work: impl std::future::Future<Output = T>) -> T {
    work.await
}

/// 標準エラーと記録の両方に書く
#[macro_export]
macro_rules! diag_warn {
    ($module:expr, $($arg:tt)*) => {{
        let message = format!($($arg)*);
        $crate::usage::logging::stderr(format_args!("[{}] {}", $module, message));
        $crate::diag::warn($module, &message);
    }};
}
