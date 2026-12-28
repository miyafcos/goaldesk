//! OS ごとに違う所。
use std::env;
use std::path::PathBuf;
use std::process::Command;

use tao::event_loop::{EventLoop, EventLoopBuilder};
use tao::window::{Window, WindowBuilder};
use wry::{WebView, WebViewBuilder};

#[cfg(windows)]
mod naka {
    use super::*;
    use std::os::windows::process::CommandExt;
    use std::thread::sleep;
    use std::time::Duration;

    use tao::platform::windows::{EventLoopBuilderExtWindows, WindowBuilderExtWindows, WindowExtWindows};
    use webview2_com::Microsoft::Web::WebView2::Win32::{COREWEBVIEW2_PROCESS_FAILED_KIND, COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED, COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED};
    use webview2_com::ProcessFailedEventHandler;
    use windows::core::{w, HSTRING, PCWSTR};
    use windows::Win32::Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS, HWND, LPARAM, POINT, RECT, WPARAM};
    use windows::Win32::Graphics::Gdi::ClientToScreen;
    use windows::Win32::System::Threading::CreateMutexW;
    use windows::Win32::UI::Shell::ShellExecuteW;
    use windows::Win32::UI::WindowsAndMessaging::{
        FindWindowW, GetAncestor, GetClientRect, IsIconic, MessageBoxW, PostMessageW, RegisterWindowMessageW, SetForegroundWindow, ShowWindow, WindowFromPoint, GA_ROOT, MB_ICONERROR, MSG, SW_RESTORE, SW_SHOW, SW_SHOWNORMAL, WM_CLOSE,
    };
    use wry::{MemoryUsageLevel, WebViewBuilderExtWindows, WebViewExtWindows};

    pub const PORT: u16 = 8997;
    pub const PYTHON: &str = "python/python.exe"; // アプリに入れてある Python

    /// アプリに入れてある物 (server・python) の置き場。GoalDesk.exe と同じフォルダ
    pub fn naka() -> PathBuf {
        env::current_exe().ok().and_then(|p| Some(p.parent()?.to_path_buf())).unwrap_or_default()
    }

    /// アカウントの切り替えをする部品
    pub fn akaunto() -> Option<PathBuf> {
        Some(naka().join("goaldesk-accounts.exe"))
    }

    pub fn deta() -> PathBuf {
        PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("GoalDesk")
    }

    pub fn soe() -> PathBuf {
        PathBuf::new()
    }

    pub fn python() -> PathBuf {
        PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("Programs/Python/Python312/python.exe")
    }

    /// 開く会話の番号を、もう開いているアプリに渡すメッセージ
    fn kaiwa_no() -> u32 {
        unsafe { RegisterWindowMessageW(w!("GoalDesk-kaiwa")) }
    }

    /// あとから起動した GoalDesk.exe から、開く会話の番号を受け取る
    pub fn uketoru<T>(b: &mut EventLoopBuilder<T>, f: impl Fn(u32) + 'static) {
        let n = kaiwa_no();
        b.with_msg_hook(move |m| {
            let m = unsafe { &*(m as *const MSG) };
            if m.message == n {
                f(m.wParam.0 as u32);
            }
            m.message == n
        });
    }

    /// 同じアプリがもう開いていれば、そのウィンドウを前に出す。kaiwa があれば、その会話を開かせる
    /// matsu = 前のアプリが終わるのを待ってから開く
    pub fn mou_hiraiteru(kurasu: &str, matsu: bool, kaiwa: u32) -> bool {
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
                    if kaiwa != 0 {
                        let _ = PostMessageW(Some(h), kaiwa_no(), WPARAM(kaiwa as usize), LPARAM(0));
                    }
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

    /// 開いているウィンドウを閉じて、そのプロセスが終わるのを待つ。閉じていれば true
    pub fn tojisaseru(kurasu: &str) -> bool {
        let na = HSTRING::from(kurasu);
        for i in 0..80 {
            unsafe {
                let Ok(m) = CreateMutexW(None, false, PCWSTR(na.as_ptr())) else { return false };
                let iru = GetLastError() == ERROR_ALREADY_EXISTS;
                let _ = CloseHandle(m);
                if !iru {
                    return true;
                }
                if let (0, Ok(h)) = (i % 20, FindWindowW(PCWSTR(na.as_ptr()), None)) {
                    let _ = PostMessageW(Some(h), WM_CLOSE, WPARAM(0), LPARAM(0));
                }
            }
            sleep(Duration::from_millis(250));
        }
        false
    }

    pub fn mado_no_shurui(b: WindowBuilder, kurasu: &str) -> WindowBuilder {
        let i = |n| <tao::window::Icon as tao::platform::windows::IconExtWindows>::from_resource(32512, Some(tao::dpi::PhysicalSize::new(n, n))).ok();
        b.with_window_classname(kurasu).with_window_icon(i(32)).with_taskbar_icon(i(256))
    }

    /// 使わない Edge の機能を切る。1 行目は wry の既定と同じ。
    /// optimize-for-size は、画面の使い終わった部品を、早めに片付けさせる。無いと、使っている量の数倍まで溜める (同じ画面で 191 MB → 118 MB・CPU は同じ・2026-12-28 に 10 分測った)
    pub fn hikisuu(b: WebViewBuilder, _: impl Fn() + 'static) -> WebViewBuilder {
        b.with_additional_browser_args("--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection,Translate,msEdgeTranslate,OptimizationHints --disable-background-networking --disable-component-update --disable-sync --autoplay-policy=no-user-gesture-required --js-flags=--optimize-for-size")
    }

    /// 最小化している間は描かない。使っていないメモリも返させる
    pub fn yasumu(v: &WebView, m: bool) {
        let _ = v.set_visible(!m);
        let _ = v.set_memory_usage_level(if m { MemoryUsageLevel::Low } else { MemoryUsageLevel::Normal });
    }

    /// ほかのウィンドウに全部隠れているか。中の 8×6 の点が、どれもほかのウィンドウの物なら、隠れている
    pub fn kakureta(w: &Window) -> bool {
        let (h, mut r) = (HWND(w.hwnd() as _), RECT::default());
        unsafe {
            GetClientRect(h, &mut r).is_ok()
                && (0..48).all(|i| {
                    let mut p = POINT { x: r.right * (2 * (i % 8) + 1) / 16, y: r.bottom * (2 * (i / 8) + 1) / 12 };
                    let _ = ClientToScreen(h, &mut p);
                    GetAncestor(WindowFromPoint(p), GA_ROOT) != h
                })
        }
    }

    /// いまの拡大の倍率。画面の中のキー操作で変わる
    pub fn kakudai(v: &WebView) -> Option<f64> {
        let mut z = 1.0;
        unsafe { v.controller().ZoomFactor(&mut z).ok()? };
        Some(z)
    }

    pub fn menyuu(_: impl Fn(&str) + Send + Sync + 'static) {} // Windows は、コピーや拡大のキーを WebView2 が受ける

    pub fn junbi<T>(_: &mut EventLoop<T>) {}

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

    pub fn burauza(u: &str) {
        unsafe {
            ShellExecuteW(None, w!("open"), &HSTRING::from(u), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL);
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
    use muda::accelerator::{Accelerator, Code, Modifiers};
    use muda::{Menu, MenuEvent, MenuItem, PredefinedMenuItem as Kimari, Submenu};
    use tao::platform::macos::{EventLoopExtMacOS, WindowBuilderExtMacOS};
    use wry::WebViewBuilderExtDarwin;

    pub const PORT: u16 = 8987; // Mac の GoalDesk のサーバーのポート (kishu.py と同じ)
    pub const PYTHON: &str = "python/bin/python3.12"; // アプリに入れてある Python

    pub fn deta() -> PathBuf {
        PathBuf::from(env::var_os("HOME").unwrap_or_default()).join("Library/Application Support/GoalDesk")
    }

    /// アプリに入れてある物 (server・python) の置き場。.app の中の Resources
    pub fn naka() -> PathBuf {
        env::current_exe().ok().and_then(|p| Some(p.parent()?.parent()?.join("Resources"))).unwrap_or_default()
    }

    /// アカウントの切り替えをする部品
    pub fn akaunto() -> Option<PathBuf> {
        Some(env::current_exe().ok()?.with_file_name("goaldesk-accounts"))
    }

    /// .app に入れてある settei.json。本人の settei.json が無いときに使う
    pub fn soe() -> PathBuf {
        naka().join("settei.json")
    }

    pub fn python() -> PathBuf {
        ["/opt/homebrew/bin/python3.12", "/usr/local/bin/python3.12", "/usr/bin/python3"].iter().map(PathBuf::from).find(|p| p.is_file()).unwrap_or_default()
    }

    pub fn mou_hiraiteru(_: &str, _: bool, _: u32) -> bool {
        false // Mac は、アプリを 2 回開いても 1 つしか起動しない
    }

    pub fn tojisaseru(_: &str) -> bool {
        true // Mac では、開いているアプリは Finder が上書きさせない
    }

    pub fn uketoru<T>(_: &mut EventLoopBuilder<T>, _: impl Fn(u32) + 'static) {} // 通知は、Windows だけ

    pub fn mado_no_shurui(b: WindowBuilder, _: &str) -> WindowBuilder {
        b.with_automatic_window_tabbing(false) // 使わないタブの項目を、メニューに出さない
    }

    /// 起動したときに、ほかのアプリの前へ自分から出ない。人が開いたときは、OS が前に出す
    pub fn junbi<T>(el: &mut EventLoop<T>) {
        el.set_activate_ignoring_other_apps(false);
    }

    /// ochita = 画面を描くプロセスが落ちたら呼ぶ物
    pub fn hikisuu(b: WebViewBuilder, ochita: impl Fn() + 'static) -> WebViewBuilder {
        b.with_back_forward_navigation_gestures(true).with_on_web_content_process_terminate_handler(ochita)
    }

    pub fn yasumu(_: &WebView, _: bool) {}

    pub fn kakureta(_: &Window) -> bool {
        false // 通知は、Windows だけ
    }

    pub fn kakudai(_: &WebView) -> Option<f64> {
        None // 倍率は、メニューから変えたときに、呼ぶ側が控える
    }

    pub fn ochitara(_: &WebView, _: impl Fn(bool) + 'static) {} // hikisuu で受ける

    /// メニュー。Mac は、これが無いと ⌘C・⌘V・⌘Q が使えない。返した物を捨てるとメニューも消えるので、持っておく。f には、押された項目の名前を渡す
    pub fn menyuu(f: impl Fn(&str) + Send + Sync + 'static) -> Option<Menu> {
        let k = |id: &str, w: &str, c| MenuItem::with_id(id, w, true, Some(Accelerator::new(Some(Modifiers::META), c)));
        let sen = Kimari::separator;
        let m = Menu::new();
        m.append_items(&[
            &Submenu::with_items("GoalDesk", true, &[&Kimari::about(Some("GoalDesk について"), None), &sen(), &Kimari::hide(Some("GoalDesk を隠す")), &Kimari::hide_others(Some("ほかを隠す")), &Kimari::show_all(Some("すべてを表示")), &sen(), &k("owari", "GoalDesk を終了", Code::KeyQ)]).ok()?,
            &Submenu::with_items("編集", true, &[&Kimari::undo(Some("取り消す")), &Kimari::redo(Some("やり直す")), &sen(), &Kimari::cut(Some("カット")), &Kimari::copy(Some("コピー")), &Kimari::paste(Some("ペースト")), &Kimari::select_all(Some("すべてを選択"))]).ok()?,
            &Submenu::with_items("表示", true, &[&k("yomu", "読み込み直す", Code::KeyR), &sen(), &k("moto", "実際のサイズ", Code::Digit0), &k("ookiku", "拡大", Code::Equal), &k("chiisaku", "縮小", Code::Minus), &sen(), &Kimari::fullscreen(Some("フルスクリーンにする"))]).ok()?,
            &Submenu::with_items("ウィンドウ", true, &[&Kimari::minimize(Some("しまう")), &Kimari::close_window(Some("閉じる"))]).ok()?,
        ])
        .ok()?;
        m.init_for_nsapp();
        MenuEvent::set_event_handler(Some(move |e: MenuEvent| f(e.id().as_ref())));
        Some(m)
    }

    pub fn burauza(u: &str) {
        let _ = Command::new("/usr/bin/open").arg(u).spawn();
    }

    pub fn mado_nashi(c: &mut Command) -> &mut Command {
        c
    }

    pub fn shiraseru(r: &str) {
        let _ = Command::new("/usr/bin/osascript").args(["-e", "on run a", "-e", "display alert \"GoalDesk\" message (item 1 of a)", "-e", "end run", r]).status();
    }
}

pub use naka::*;

/// いつものブラウザで開く
pub fn hiraku(u: &str) {
    if let Some(f) = env::var_os("GOALDESK_KENSA") { // 検査。開かずに、アドレスを書き残す
        let _ = std::fs::OpenOptions::new().create(true).append(true).open(f).map(|mut f| std::io::Write::write_all(&mut f, format!("{u}\n").as_bytes()));
    } else if ["http://", "https://", "mailto:"].iter().any(|x| u.starts_with(x)) {
        burauza(u);
    }
}

/// 自分をもう 1 つ開く。新しい方は、いまのプロセスが終わるのを待ってから始める
pub fn hirakinaosu() {
    if let Ok(e) = env::current_exe() {
        let _ = Command::new(e).arg("--matsu").args(env::args().skip(1).filter(|x| x != "--matsu")).spawn(); // 先に書く。goaldesk: から後ろは読まれない
    }
}
