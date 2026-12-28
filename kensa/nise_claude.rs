// 検査用の偽の Claude Code の入口。プロセスの名前を claude にするための、小さい実行ファイル。中身は nise_claude.py
// Windows: rustc -O nise_claude.rs -o claude.exe     Mac: rustc -O nise_claude.rs -o claude
use std::{env, process};

fn main() {
    let sh = |k: &str| env::var(k).unwrap_or_else(|_| panic!("{k} が無い"));
    let r = process::Command::new(sh("NISE_PY"))
        .args(["-X", "utf8", &sh("NISE_CLAUDE")])
        .args(env::args_os().skip(1))
        .env("NISE_PID", process::id().to_string())
        .status()
        .expect("Python を起動できない");
    process::exit(r.code().unwrap_or(1));
}
