//! GoalDesk のサーバー (Python) が動いているかを見て、動いていなければ kidou.py で起動する。
use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use crate::os;

const KIDOU: &str = "_work/成果物の木_画面案_261224/_scripts/v4/kidou.py"; // ホームからの場所。変えるときは settei.json か --kidou

#[derive(Clone)]
pub struct Hikisuu {
    pub port: u16,
    pub kidou: PathBuf,
    pub python: PathBuf,
    pub deta: PathBuf,
    pub ura: bool,
    pub matsu: bool,
}

impl Hikisuu {
    /// 決める順は、起動の引数、設定の置き場の settei.json (kidou・python)、決まった場所
    pub fn yomu() -> Self {
        let (mut m, mut ura, mut matsu, mut a) = (std::collections::HashMap::new(), false, false, env::args().skip(1));
        while let Some(k) = a.next() {
            match k.as_str() {
                "--ura" => ura = true,
                "--matsu" => matsu = true,
                "--port" | "--kidou" | "--python" | "--deta" => {
                    m.insert(k[2..].to_string(), a.next().unwrap_or_default());
                }
                _ => {}
            }
        }
        let deta = m.get("deta").map(PathBuf::from).unwrap_or_else(os::deta);
        let _ = fs::create_dir_all(&deta);
        let s: serde_json::Value = fs::read(deta.join("settei.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        let toru = |k: &str, kitei: PathBuf| m.get(k).cloned().or_else(|| s[k].as_str().map(String::from)).map(PathBuf::from).unwrap_or(kitei);
        Hikisuu { port: m.get("port").and_then(|x| x.parse().ok()).unwrap_or(8997), kidou: toru("kidou", os::ie().join(KIDOU)), python: toru("python", os::python()), deta, ura, matsu }
    }

    /// 「kidou.py --tomeru」で、わざと止めてあるか。止めてある間は、勝手に起動し直さない
    pub fn tomete_aru(&self) -> bool {
        self.kidou.with_file_name("data").join(format!("tometa_{}", self.port)).exists()
    }
}

#[derive(Clone, Copy, PartialEq)]
pub enum Yousu {
    Iru,   // 応答した
    Omoi,  // つながるが、応答が遅い。PC が混んでいるか、固まっている
    Inai,  // 動いていない
    Betsu, // 同じポートを、ほかのプログラムが使っている
}

pub fn miru(port: u16) -> Yousu {
    let Ok(mut s) = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], port)), Duration::from_millis(1500)) else { return Yousu::Inai };
    let _ = s.set_read_timeout(Some(Duration::from_secs(6)));
    let _ = s.set_write_timeout(Some(Duration::from_secs(2)));
    let mut b = Vec::new();
    if write!(s, "HEAD /icon.svg HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").is_ok() {
        let _ = s.take(4000).read_to_end(&mut b);
    }
    match String::from_utf8_lossy(&b) {
        t if t.is_empty() => Yousu::Omoi,
        t if t.contains("Server: makaseta") => Yousu::Iru,
        _ => Yousu::Betsu,
    }
}

/// サーバーを起動して、応答するまで待つ。もう動いていれば、何もしない
pub fn okosu(h: &Hikisuu) -> Result<(), String> {
    let y = miru(h.port);
    match y {
        Yousu::Iru => return Ok(()),
        Yousu::Betsu => return Err(format!("ポート {} を、ほかのプログラムが使っている", h.port)),
        _ => {}
    }
    for (p, na) in [(&h.python, "Python"), (&h.kidou, "GoalDesk のプログラム")] {
        if !p.is_file() {
            return Err(format!("{na} が見つからない: {}", p.display()));
        }
    }
    let kiroku = h.deta.join("kidou.log");
    // --iru は、動いていなければ起動するだけの引数。まだこれを知らない kidou.py は 2 で終わる。引数なしだと、動いている物も入れ直すので、動いていないときだけにする
    let c = match hitotsu(h, &["--iru"])? {
        2 if y == Yousu::Inai => hitotsu(h, &[])?,
        c => c,
    };
    if c == 0 || miru(h.port) == Yousu::Iru {
        Ok(())
    } else {
        Err(format!("サーバーが起動しなかった。記録は {}", kiroku.display()))
    }
}

/// kidou.py を 1 回動かして、終了コードを返す
fn hitotsu(h: &Hikisuu, a: &[&str]) -> Result<i32, String> {
    let e = |x: std::io::Error| format!("サーバーを起動できなかった: {x}");
    let f = fs::File::create(h.deta.join("kidou.log")).map_err(e)?;
    let mut c = Command::new(&h.python);
    c.args(["-X", "utf8"]).arg(&h.kidou).args(a).arg("--port").arg(h.port.to_string()).stdin(Stdio::null()).stdout(f.try_clone().map_err(e)?).stderr(f);
    let mut p = os::mado_nashi(&mut c).spawn().map_err(e)?;
    let t = Instant::now();
    loop {
        if let Some(x) = p.try_wait().map_err(e)? {
            return Ok(x.code().unwrap_or(1));
        }
        if t.elapsed() > Duration::from_secs(600) {
            let _ = p.kill();
            return Err("サーバーの起動が終わらない".into());
        }
        std::thread::sleep(Duration::from_millis(200));
    }
}
