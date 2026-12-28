//! mycmux が動いている間は、アカウントのファイルを書かない。
//! 同じログインのトークンを 2 つのプログラムが更新すると、片方の控えが使えなくなり、ログインし直すことになる。

/// 書いてよいか
pub fn open() -> bool {
    !other_app_running()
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
