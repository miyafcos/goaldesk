//! いま、アカウントのファイルを書いてよいか。
//!
//! mycmux が動いている間は書かない。同じログインのトークンを 2 つのプログラムが更新すると、片方の控えが使えなくなり、ログインし直すことになる。
//! 終わる途中と、使っていた mycmux の置き場が消えたときも、次の仕事を始めない。

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;
use std::time::Duration;

static CLOSING: AtomicBool = AtomicBool::new(false);
static SHARED: OnceLock<PathBuf> = OnceLock::new();

/// 書いてよいか。長い仕事は、1 件ごとに確かめる
pub fn open() -> bool {
    !CLOSING.load(Ordering::Relaxed) && !gone() && !other_app_running()
}

/// 終わる。途中の仕事は、いまの 1 件を済ませたところで止まる
pub fn close() {
    CLOSING.store(true, Ordering::Relaxed);
}

/// mycmux の置き場を使うときに、その登録簿を渡す
pub fn watch(registry: PathBuf) {
    let _ = SHARED.set(registry);
}

/// 使っていた置き場が消えたか。登録簿を入れ替える一瞬だけ見えないことがあるので、間を置いて 2 回見る
pub fn gone() -> bool {
    let missing = || SHARED.get().is_some_and(|registry| matches!(registry.try_exists(), Ok(false)));
    missing() && {
        std::thread::sleep(Duration::from_millis(100));
        missing()
    }
}

#[cfg(any(test, feature = "kensa"))]
fn other_app_running() -> bool {
    crate::homes::home_dir().is_some_and(|home| home.join("mycmux_ga_ugoiteiru").exists())
}

#[cfg(all(windows, not(test), not(feature = "kensa")))]
fn other_app_running() -> bool {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W, TH32CS_SNAPPROCESS,
    };
    // 見られなかったときは、動いていると見なす (書かない側に倒す)
    let Ok(list) = (unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) }) else { return true };
    let mut entry = PROCESSENTRY32W { dwSize: std::mem::size_of::<PROCESSENTRY32W>() as u32, ..Default::default() };
    let mut found = false;
    let mut more = unsafe { Process32FirstW(list, &mut entry) }.is_ok();
    while more && !found {
        let end = entry.szExeFile.iter().position(|unit| *unit == 0).unwrap_or(entry.szExeFile.len());
        found = String::from_utf16_lossy(&entry.szExeFile[..end]).eq_ignore_ascii_case("mycmux.exe");
        more = unsafe { Process32NextW(list, &mut entry) }.is_ok();
    }
    let _ = unsafe { CloseHandle(list) };
    found
}

#[cfg(all(not(windows), not(test), not(feature = "kensa")))]
fn other_app_running() -> bool {
    std::process::Command::new("/usr/bin/pgrep")
        .args(["-x", "mycmux"])
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map_or(true, |status| status.code() != Some(1)) // 1 = 見つからない。ほかは、動いていると見なす
}
