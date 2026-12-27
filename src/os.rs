//! OS ごとに違う所。
use std::env;
use std::path::PathBuf;
use std::process::Command;

use tao::window::WindowBuilder;
use wry::{WebView, WebViewBuilder};

pub fn ie() -> PathBuf {
    PathBuf::from(env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).unwrap_or_default())
}

#[cfg(windows)]
mod naka {
    use super::*;
    use std::os::windows::process::CommandExt;
    use std::thread::sleep;
    use std::time::Duration;

    use tao::platform::windows::WindowBuilderExtWindows;
    use webview2_com::Microsoft::Web::WebView2::Win32::{COREWEBVIEW2_PROCESS_FAILED_KIND, COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED, COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED};
    use webview2_com::ProcessFailedEventHandler;
    use windows::core::{w, HSTRING, PCWSTR};
    use windows::Win32::Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS};
    use windows::Win32::System::Threading::CreateMutexW;
    use windows::Win32::UI::Shell::ShellExecuteW;
    use windows::Win32::UI::WindowsAndMessaging::{FindWindowW, IsIconic, MessageBoxW, SetForegroundWindow, ShowWindow, MB_ICONERROR, SW_RESTORE, SW_SHOW, SW_SHOWNORMAL};
    use wry::{MemoryUsageLevel, WebViewBuilderExtWindows, WebViewExtWindows};

    pub fn deta() -> PathBuf {
        PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("GoalDesk")
    }

    pub fn python() -> PathBuf {
        PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("Programs/Python/Python312/python.exe")
    }

    /// 同じアプリがもう開いていれば、そのウィンドウを前に出す
    /// matsu = 前のアプリが終わるのを待ってから開く
    pub fn mou_hiraiteru(kurasu: &str, matsu: bool) -> bool {
        let na = HSTRING::from(kurasu);
        for _ in 0..60 {
            unsafe {
                // 取れた物は閉じない。プロセスが終わるまで持っておくと、2 つ目が見つけられる
                let Ok(m) = CreateMutexW(None, false, PCWSTR(na.as_ptr())) else { return false };
                if GetLastError() != ERROR_ALREADY_EXISTS {
                    return false;
                }
                let _ = CloseHandle(m);
                if let (false, Ok(h)) = (matsu, FindWindowW(PCWSTR(na.as_ptr()), None)) {
                    let _ = ShowWindow(h, if IsIconic(h).as_bool() { SW_RESTORE } else { SW_SHOW });
                    let _ = SetForegroundWindow(h);
                    sleep(Duration::from_millis(600));
                    if FindWindowW(PCWSTR(na.as_ptr()), None).is_ok() {
                        return true;
                    } // 閉じている途中だった。終わるのを待って、自分で開く
                }
            }
            sleep(Duration::from_millis(250)); // 1 つ目が、まだウィンドウを作っているか、終わる途中
        }
        true
    }

    pub fn mado_no_shurui(b: WindowBuilder, kurasu: &str) -> WindowBuilder {
        let i = |n| <tao::window::Icon as tao::platform::windows::IconExtWindows>::from_resource(32512, Some(tao::dpi::PhysicalSize::new(n, n))).ok();
        b.with_window_classname(kurasu).with_window_icon(i(32)).with_taskbar_icon(i(256))
    }

    /// 使わない Edge の機能を切る。1 行目は wry の既定と同じ
    pub fn hikisuu(b: WebViewBuilder) -> WebViewBuilder {
        b.with_additional_browser_args("--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection,Translate,msEdgeTranslate,OptimizationHints --disable-background-networking --disable-component-update --disable-sync --autoplay-policy=no-user-gesture-required")
    }

    /// 最小化している間は描かない。使っていないメモリも返させる
    pub fn yasumu(v: &WebView, m: bool) {
        let _ = v.set_visible(!m);
        let _ = v.set_memory_usage_level(if m { MemoryUsageLevel::Low } else { MemoryUsageLevel::Normal });
    }

    pub fn kakudai(v: &WebView) -> f64 {
        let mut z = 1.0;
        unsafe {
            let _ = v.controller().ZoomFactor(&mut z);
        }
        z
    }

    /// 画面を描くプロセスが落ちたら知らせる。f(true) = WebView2 の本体ごと落ちた
    pub fn ochitara(v: &WebView, f: impl Fn(bool) + 'static) {
        let h = ProcessFailedEventHandler::create(Box::new(move |_, a| {
            let mut k = COREWEBVIEW2_PROCESS_FAILED_KIND::default();
            if let Some(a) = a {
                unsafe { a.ProcessFailedKind(&mut k)? };
            }
            if k == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED || k == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED {
                f(k == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED);
            }
            Ok(())
        }));
        let mut t = 0;
        unsafe {
            let _ = v.webview().add_ProcessFailed(&h, &mut t);
        }
    }

    /// いつものブラウザで開く
    pub fn hiraku(u: &str) {
        if let Some(f) = env::var_os("GOALDESK_KENSA") { // 検査。開かずに、アドレスを書き残す
            let _ = std::fs::OpenOptions::new().create(true).append(true).open(f).map(|mut f| std::io::Write::write_all(&mut f, format!("{u}\n").as_bytes()));
        } else if ["http://", "https://", "mailto:"].iter().any(|x| u.starts_with(x)) {
            unsafe {
                ShellExecuteW(None, w!("open"), &HSTRING::from(u), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL);
            }
        }
    }

    pub fn mado_nashi(c: &mut Command) -> &mut Command {
        c.creation_flags(0x0800_0000) // CREATE_NO_WINDOW
    }

    /// ウィンドウを出せなかった理由を伝える
    pub fn shiraseru(r: &str) {
        unsafe {
            MessageBoxW(None, &HSTRING::from(r), w!("GoalDesk"), MB_ICONERROR);
        }
    }
}

#[cfg(target_os = "macos")]
mod naka {
    use super::*;

    pub fn deta() -> PathBuf {
        ie().join("Library/Application Support/GoalDesk")
    }

    pub fn python() -> PathBuf {
        ["/opt/homebrew/bin/python3.12", "/usr/local/bin/python3.12", "/usr/bin/python3"].iter().map(PathBuf::from).find(|p| p.is_file()).unwrap_or_default()
    }

    pub fn mou_hiraiteru(_: &str, _: bool) -> bool {
        false // Mac は、アプリを 2 回開いても 1 つしか起動しない
    }

    pub fn mado_no_shurui(b: WindowBuilder, _: &str) -> WindowBuilder {
        b
    }

    pub fn hikisuu(b: WebViewBuilder) -> WebViewBuilder {
        b
    }

    pub fn yasumu(_: &WebView, _: bool) {}

    pub fn kakudai(_: &WebView) -> f64 {
        1.0
    }

    pub fn ochitara(_: &WebView, _: impl Fn(bool) + 'static) {}

    pub fn hiraku(u: &str) {
        if ["http://", "https://", "mailto:"].iter().any(|x| u.starts_with(x)) {
            let _ = Command::new("/usr/bin/open").arg(u).spawn();
        }
    }

    pub fn mado_nashi(c: &mut Command) -> &mut Command {
        c
    }

    pub fn shiraseru(r: &str) {
        let _ = Command::new("/usr/bin/osascript").args(["-e", "on run a", "-e", "display alert \"GoalDesk\" message (item 1 of a)", "-e", "end run", r]).status();
    }
}

pub use naka::*;

/// 自分をもう 1 つ開く。新しい方は、いまのプロセスが終わるのを待ってから始める
pub fn hirakinaosu() {
    if let Ok(e) = env::current_exe() {
        let _ = Command::new(e).args(env::args().skip(1).filter(|x| x != "--matsu")).arg("--matsu").spawn();
    }
}
