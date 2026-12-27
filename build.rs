fn main() {
    println!("cargo:rerun-if-changed=icon/goaldesk.ico");
    println!("cargo:rerun-if-changed=src/hajime.html");
    #[cfg(windows)]
    {
        let mut r = tauri_winres::WindowsResource::new();
        r.set_icon("icon/goaldesk.ico");
        r.set("ProductName", "GoalDesk");
        r.set("FileDescription", "GoalDesk");
        r.compile().expect("アイコンを埋め込めない");
    }
}
