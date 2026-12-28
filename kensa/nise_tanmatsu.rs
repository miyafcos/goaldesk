// 検査用の偽のターミナル。名前を alacritty.exe (Windows) か kitty (Mac) にして使う。引数のプログラムを動かし、それが終わっても自分は残る (シェルに戻った所)。
// 終わり方を、環境変数 NISE_TANMATSU のファイルに書く。
use std::{env, fs, process::Command, thread, time::Duration};

fn main() {
    let a: Vec<_> = env::args_os().skip(1).collect();
    let r = Command::new(&a[0]).args(&a[1..]).status();
    let f = env::var("NISE_TANMATSU").expect("NISE_TANMATSU が無い");
    fs::write(f, format!("{r:?}")).expect("書けない");
    loop {
        thread::sleep(Duration::from_secs(60));
    }
}
