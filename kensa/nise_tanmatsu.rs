// 検査用の偽のターミナル。名前を alacritty.exe (Windows) か kitty (Mac) にして使う。引数のプログラムを動かし、それが終わっても自分は残る (シェルに戻った所)。
// 終わり方を、環境変数 NISE_TANMATSU のファイルに書く。
// Windows では、Windows Terminal や Alacritty と同じく、擬似コンソール (ConPTY) の中で動かす。NISE_FURUI があれば、昔からのコンソールの中で動かす。
use std::{env, ffi::OsString, fs, process::Command, thread, time::Duration};

fn furui(a: &[OsString]) -> String {
    format!("{:?}", Command::new(&a[0]).args(&a[1..]).status())
}

#[cfg(not(windows))]
fn atarashii(a: &[OsString]) -> String {
    furui(a)
}

#[cfg(windows)]
fn atarashii(a: &[OsString]) -> String {
    use std::{ffi::c_void, iter::once, mem, os::windows::ffi::OsStrExt, ptr};
    type H = *mut c_void;
    #[repr(C)]
    struct Hajime {
        cb: u32,
        na: [*mut u16; 3],
        ookisa: [u32; 7],
        flags: u32,
        show: u16,
        cb2: u16,
        yobi: *mut u8,
        io: [H; 3],
        zokusei: *mut c_void,
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn CreatePipe(yomu: *mut H, kaku: *mut H, sa: *const c_void, n: u32) -> i32;
        fn CreatePseudoConsole(ookisa: u32, i: H, o: H, flags: u32, pc: *mut H) -> i32;
        fn InitializeProcThreadAttributeList(l: *mut c_void, n: u32, flags: u32, ookisa: *mut usize) -> i32;
        fn UpdateProcThreadAttribute(l: *mut c_void, flags: u32, na: usize, v: *const c_void, n: usize, mae: *mut c_void, nn: *mut usize) -> i32;
        fn CreateProcessW(exe: *const u16, gyou: *mut u16, pa: *const c_void, ta: *const c_void, hikitsugi: i32, flags: u32, env: *const c_void, cwd: *const u16, si: *const Hajime, pi: *mut [usize; 3]) -> i32;
        fn WaitForSingleObject(h: H, ms: u32) -> u32;
        fn GetExitCodeProcess(h: H, code: *mut u32) -> i32;
        fn ReadFile(h: H, b: *mut u8, n: u32, yonda: *mut u32, o: *mut c_void) -> i32;
        fn WriteFile(h: H, b: *const u8, n: u32, kaita: *mut u32, o: *mut c_void) -> i32;
    }
    let gyou: Vec<u16> = a.iter().map(|x| format!("\"{}\"", x.to_str().expect("字が読めない"))).collect::<Vec<_>>().join(" ").encode_utf16().chain(once(0)).collect();
    let exe: Vec<u16> = a[0].encode_wide().chain(once(0)).collect();
    let (mut i_yomu, mut i_kaku, mut o_yomu, mut o_kaku, mut pc) = (ptr::null_mut(), ptr::null_mut(), ptr::null_mut(), ptr::null_mut(), ptr::null_mut());
    env::set_var("TERM", "xterm-256color");      // 今のターミナルはどれも、TERM か WT_SESSION を付ける
    unsafe {
        assert!(CreatePipe(&mut i_yomu, &mut i_kaku, ptr::null(), 0) != 0 && CreatePipe(&mut o_yomu, &mut o_kaku, ptr::null(), 0) != 0);
        assert!(CreatePseudoConsole(30 << 16 | 120, i_yomu, o_kaku, 0, &mut pc) >= 0, "擬似コンソールを作れない");
        let mut n = 0;
        InitializeProcThreadAttributeList(ptr::null_mut(), 1, 0, &mut n);
        let mut l = vec![0u8; n];
        let zokusei = l.as_mut_ptr() as *mut c_void;
        assert!(InitializeProcThreadAttributeList(zokusei, 1, 0, &mut n) != 0);
        assert!(UpdateProcThreadAttribute(zokusei, 0, 0x20016, pc, mem::size_of::<H>(), ptr::null_mut(), ptr::null_mut()) != 0);      // PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE
        let mut si: Hajime = mem::zeroed();
        si.cb = mem::size_of::<Hajime>() as u32;
        si.flags = 0x100;                        // STARTF_USESTDHANDLES。自分の標準入出力を渡さない
        si.zokusei = zokusei;
        let (mut pi, mut gyou) = ([0usize; 3], gyou);
        assert!(CreateProcessW(exe.as_ptr(), gyou.as_mut_ptr(), ptr::null(), ptr::null(), 0, 0x80000, ptr::null(), ptr::null(), &si, &mut pi) != 0, "起動できない");      // EXTENDED_STARTUPINFO_PRESENT
        let (yomu, kaku) = (o_yomu as usize, i_kaku as usize);
        thread::spawn(move || {
            let (mut b, mut n) = ([0u8; 65536], 0u32);
            while ReadFile(yomu as H, b.as_mut_ptr(), b.len() as u32, &mut n, ptr::null_mut()) != 0 {
                if b[..n as usize].windows(3).any(|w| w == b"\x1b[c") {      // ターミナルの種類を聞かれたら答える
                    let w = b"\x1b[?61;4;6;7;14;21;22;23;24;28;32;42c";
                    WriteFile(kaku as H, w.as_ptr(), w.len() as u32, &mut n, ptr::null_mut());
                }
            }
        });
        let mut code = 0;
        WaitForSingleObject(pi[0] as H, u32::MAX);
        GetExitCodeProcess(pi[0] as H, &mut code);
        format!("Ok(ExitStatus(ExitStatus({code})))")
    }
}

fn main() {
    let a: Vec<_> = env::args_os().skip(1).collect();
    let r = if env::var_os("NISE_FURUI").is_some() { furui(&a) } else { atarashii(&a) };
    let f = env::var("NISE_TANMATSU").expect("NISE_TANMATSU が無い");
    fs::write(f, r).expect("書けない");
    loop {
        thread::sleep(Duration::from_secs(60));
    }
}
