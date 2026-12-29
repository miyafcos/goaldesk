//! GoalDesk のサーバー (Python) が動いているかを見て、動いていなければ kidou.py で起動する。
//!
//! サーバーのコードは、アプリに入れてある (server/)。初めて開いたときと、アプリが新しくなったときに、設定の置き場の server/ に広げて、そこで動かす。
//! 会話やゴールのデータは、広げた先の data/ にできる。広げ直しても、data/ には触らない。
use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream, ToSocketAddrs};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread::sleep;
use std::time::{Duration, Instant};

use serde_json::Value;

use crate::os;

const ICHIRAN: &str = "_ichiran.json"; // server/ にあるファイルの一覧と、中身から作った番号。scripts/server_utsusu.py が書く

#[derive(Clone)]
pub struct Hikisuu {
    pub port: u16,
    pub url: String, // 映すアドレス。終わりは /
    pub hoka: bool,  // ほかの PC の GoalDesk を映す。サーバーは起動しない
    pub kidou: PathBuf,
    pub python: PathBuf,
    pub deta: PathBuf,
    pub ura: bool,
    pub matsu: bool,
    pub tomeru: bool,
    pub damaru: bool,
    pub kaiwa: u32, // 開く会話の番号。0 なら、いつもの画面
    moto: Option<PathBuf>, // アプリに入れてあるサーバーのコード。kidou や url の指定があれば使わない
}

impl Hikisuu {
    /// 決める順は、起動の引数、設定の置き場の settei.json (kidou・python・url・port)、アプリに入れてある物。port は検査用 (サーバーは、決まったポートのときだけ bot も動かす)
    pub fn yomu() -> Self {
        let (mut m, mut l, mut kaiwa, mut a) = (std::collections::HashMap::new(), Vec::new(), 0, env::args().skip(1));
        while let Some(k) = a.next() {
            match k.as_str() {
                "--ura" | "--matsu" | "--tomeru" | "--damaru" => l.push(k),
                "--port" | "--kidou" | "--python" | "--deta" | "--url" => {
                    m.insert(k[2..].to_string(), a.next().unwrap_or_default());
                }
                k => {
                    if let Some(x) = k.strip_prefix("goaldesk:") {
                        kaiwa = u32::from_str_radix(x.trim_matches('/'), 16).unwrap_or(0);
                        break; // リンクの中に引用符があると、後ろに別の引数を付けて呼べる。ここから後ろは読まない
                    }
                }
            }
        }
        let aru = |k: &str| l.iter().any(|x| x == k);
        let deta = m.get("deta").map(PathBuf::from).unwrap_or_else(os::deta);
        let _ = fs::create_dir_all(&deta);
        let s: Value = [deta.join("settei.json"), os::soe()].iter().find_map(|p| serde_json::from_slice(&fs::read(p).ok()?).ok()).unwrap_or_default();
        let toru = |k: &str| m.get(k).cloned().or_else(|| s[k].as_str().map(String::from)).filter(|x| !x.is_empty());
        let port = m.get("port").and_then(|x| x.parse().ok()).or_else(|| s["port"].as_u64().and_then(|x| u16::try_from(x).ok())).unwrap_or(os::PORT);
        let hoka = toru("url").map(|u| format!("{}/", u.trim_end_matches('/')));
        let (kidou, naka) = (toru("kidou").map(PathBuf::from), os::naka());
        let moto = Some(naka.join("server")).filter(|d| kidou.is_none() && hoka.is_none() && d.join(ICHIRAN).is_file());
        let python = toru("python").map(PathBuf::from).or_else(|| Some(naka.join(os::PYTHON)).filter(|p| p.is_file())).unwrap_or_else(os::python);
        Hikisuu {
            port,
            hoka: hoka.is_some(),
            url: hoka.unwrap_or_else(|| format!("http://127.0.0.1:{port}/")),
            kidou: kidou.unwrap_or_else(|| deta.join("server").join("kidou.py")),
            python,
            deta,
            ura: aru("--ura"),
            matsu: aru("--matsu"),
            tomeru: aru("--tomeru"),
            damaru: aru("--damaru"),
            kaiwa,
            moto,
        }
    }

    /// サーバーの様子。ほかの PC の物は、つながるかだけを見る
    pub fn miru(&self) -> Yousu {
        if !self.hoka {
            return miru(self.port);
        }
        let l = self.saki().and_then(|s| s.to_socket_addrs().ok());
        if l.is_some_and(|mut l| l.any(|a| TcpStream::connect_timeout(&a, Duration::from_secs(3)).is_ok())) { Yousu::Iru } else { Yousu::Inai }
    }

    /// url の、相手の名前とポート
    fn saki(&self) -> Option<(String, u16)> {
        let (shurui, x) = self.url.split_once("://")?;
        let x = x.split('/').next()?;
        let (na, port) = x.rsplit_once(':').unwrap_or((x, if shurui == "https" { "443" } else { "80" }));
        Some((na.into(), port.parse().ok()?))
    }

    /// 「kidou.py --tomeru」で、わざと止めてあるか。止めてある間は、勝手に起動し直さない
    pub fn tomete_aru(&self) -> bool {
        self.kidou.with_file_name("data").join(format!("tometa_{}", self.port)).exists()
    }

    /// アプリに入れてあるサーバーのコードを、まだ広げていないか、アプリが新しくなって広げ直すか
    pub fn furui(&self) -> bool {
        self.moto.as_ref().is_some_and(|m| fs::read(m.join(ICHIRAN)).ok() != fs::read(self.kidou.with_file_name(ICHIRAN)).ok())
    }

    fn bot(&self) -> PathBuf {
        self.kidou.with_file_name("bot").join("bot_kidou.py")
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

/// サーバーを起動して、応答するまで待つ。もう動いていれば、何もしない。アプリが新しくなっていれば、動いている物を入れ直す
pub fn okosu(h: &Hikisuu) -> Result<(), String> {
    let _ = fs::write(kiroku(h), "");
    let mut y = h.miru();
    if h.furui() {
        if h.kidou.is_file() {
            let _ = hitotsu(h, &h.bot(), &["--tomeru", "--koko"]); // bot が仕事をしていれば、止まらない。次に起動したときに新しくなる
            if matches!(y, Yousu::Iru | Yousu::Omoi) {
                hitotsu(h, &h.kidou, &["--tomeru", "--koko", "--port", &h.port.to_string()])?;
                y = h.miru();
            }
        }
        // まだ動いているのは、ほかの場所から起動した GoalDesk。止めずに、それを映す
        if y != Yousu::Iru {
            let (moto, saki) = (h.moto.as_deref().unwrap_or(Path::new("")), h.kidou.parent().unwrap_or(Path::new("")));
            hirogeru(moto, saki).map_err(|e| format!("GoalDesk のプログラムを {} に置けなかった: {e}", saki.display()))?;
        }
    }
    match y {
        Yousu::Iru => return Ok(()),
        _ if h.hoka => return Err(format!("{} の GoalDesk につながらない。その PC が動いているかと、Tailscale がつながっているかを確かめる。つながると、自動で開く", h.saki().unwrap_or_default().0)),
        Yousu::Betsu => return Err(format!("ポート {} を、ほかのプログラムが使っている", h.port)),
        _ => {}
    }
    for (p, na) in [(&h.python, "Python"), (&h.kidou, "GoalDesk のプログラム")] {
        if !p.is_file() {
            return Err(format!("{na} が見つからない: {}", p.display()));
        }
    }
    // --iru は、動いていなければ起動するだけの引数。まだこれを知らない kidou.py は 2 で終わる。引数なしだと、動いている物も入れ直すので、動いていないときだけにする
    let port = h.port.to_string();
    let c = match hitotsu(h, &h.kidou, &["--iru", "--port", &port])? {
        2 if y == Yousu::Inai => hitotsu(h, &h.kidou, &["--port", &port])?,
        c => c,
    };
    if c == 0 || miru(h.port) == Yousu::Iru {
        Ok(())
    } else {
        Err(format!("サーバーが起動しなかった。記録は {}", kiroku(h).display()))
    }
}

/// ウィンドウを閉じ、アプリに入れてあるサーバーが動いていれば止める。インストーラーが、上書きと削除の前に呼ぶ。AI のセッションは止めない。
/// 止められなければ、先に止めた bot を戻して、理由を kidou.log にも書く
pub fn tomeru(h: &Hikisuu, kurasu: &str) -> Result<(), String> {
    let _ = fs::write(kiroku(h), "");
    // 指定した場所のサーバーは、アプリを入れ替えても変わらないので、止めない。Python が無いのは、前に入れる途中で止まったとき。止める手段が無いので、先へ進ませる
    let naka = h.moto.is_some() && h.kidou.is_file() && h.python.is_file();
    if naka && hitotsu(h, &h.bot(), &["--tomeru", "--koko"])? != 0 {
        return Err("bot が仕事をしている。終わってから、もう一度する".into());
    }
    let r = (|| {
        if !os::tojisaseru(kurasu) {
            return Err("GoalDesk のウィンドウが閉じない".into()); // 閉じるときに、書きかけをサーバーに渡す。サーバーより先に閉じる
        }
        if naka && matches!(h.miru(), Yousu::Iru | Yousu::Omoi) && hitotsu(h, &h.kidou, &["--tomeru", "--koko", "--port", &h.port.to_string()])? != 0 {
            return Err(format!("サーバーが止まらない。記録は {}", kiroku(h).display()));
        }
        Ok(())
    })();
    if let (true, Err(e)) = (naka, &r) {
        let _ = hitotsu(h, &h.bot(), &[]);
        if let Ok(mut f) = fs::OpenOptions::new().append(true).open(kiroku(h)) {
            let _ = writeln!(f, "{e}");
        }
    }
    r
}

/// アプリに入れてあるサーバーのコードを、書き込める場所に広げる。一覧は最後に書く。途中で止まっても、次に開いたときに初めからやり直す
fn hirogeru(moto: &Path, saki: &Path) -> std::io::Result<()> {
    let ichiran = |d: &Path| -> Vec<String> {
        let o: Value = fs::read(d.join(ICHIRAN)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        o["f"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).filter(|x| Path::new(x).components().all(|c| matches!(c, Component::Normal(_)))).map(String::from).collect()
    };
    let oku = |f: &str| -> std::io::Result<()> {
        let p = saki.join(f);
        fs::create_dir_all(p.parent().unwrap_or(saki))?;
        let t = p.with_extension("atarashii");
        fs::write(&t, fs::read(moto.join(f))?)?; // 時刻も新しくなる。Python が、前の .pyc を使わない
        for _ in 0..20 {
            if fs::rename(&t, &p).is_ok() {
                return Ok(());
            }
            sleep(Duration::from_millis(100)); // ウイルス対策ソフトが、書いたばかりのファイルを見ている
        }
        fs::rename(&t, &p)
    };
    let (mae, ima) = (ichiran(saki), ichiran(moto));
    ima.iter().try_for_each(|f| oku(f))?;
    for f in mae.iter().filter(|f| !ima.contains(f)) {
        let _ = fs::remove_file(saki.join(f)); // 前の版にだけあった物
    }
    oku(ICHIRAN)
}

fn kiroku(h: &Hikisuu) -> PathBuf {
    h.deta.join("kidou.log")
}

/// Python のファイルを 1 回動かして、終了コードを返す
fn hitotsu(h: &Hikisuu, py: &Path, a: &[&str]) -> Result<i32, String> {
    let e = |x: std::io::Error| format!("サーバーを起動できなかった: {x}");
    let f = fs::OpenOptions::new().create(true).append(true).open(kiroku(h)).map_err(e)?;
    let mut c = Command::new(&h.python);
    c.args(["-X", "utf8"]).arg(py).args(a).stdin(Stdio::null()).stdout(f.try_clone().map_err(e)?).stderr(f);
    if let Some(p) = os::akaunto().filter(|p| p.is_file()) {
        c.env("GOALDESK_AKAUNTO", p); // アカウントの切り替えをする部品 (accounts/) の場所
    }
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
        sleep(Duration::from_millis(200));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn kaku(d: &Path, l: &[(&str, &str)], han: &str) {
        for (f, w) in l {
            fs::create_dir_all(d.join(f).parent().unwrap()).unwrap();
            fs::write(d.join(f), w).unwrap();
        }
        let f: Vec<&str> = l.iter().map(|x| x.0).collect();
        fs::write(d.join(ICHIRAN), serde_json::json!({ "han": han, "f": f }).to_string()).unwrap();
    }

    /// 新しい版に広げ直すと、前の版にだけあった物は消え、データは残る
    #[test]
    fn hirogenaosu() {
        let d = env::temp_dir().join(format!("goaldesk-hirogeru-{}", std::process::id()));
        let (moto, saki) = (d.join("moto"), d.join("saki"));
        kaku(&moto, &[("kidou.py", "1"), ("furui.js", "a"), ("kinou/a.py", "1")], "1");
        hirogeru(&moto, &saki).unwrap();
        fs::create_dir_all(saki.join("data")).unwrap();
        fs::write(saki.join("data/ki.json"), "{}").unwrap();
        fs::remove_file(moto.join("furui.js")).unwrap();
        kaku(&moto, &[("kidou.py", "2"), ("kinou/a.py", "1"), ("kinou/b.py", "2")], "2");
        hirogeru(&moto, &saki).unwrap();
        assert_eq!(fs::read_to_string(saki.join("kidou.py")).unwrap(), "2");
        assert!(saki.join("kinou/b.py").is_file() && saki.join("data/ki.json").is_file() && !saki.join("furui.js").exists());
        assert_eq!(fs::read(moto.join(ICHIRAN)).unwrap(), fs::read(saki.join(ICHIRAN)).unwrap());
        fs::remove_dir_all(&d).unwrap();
    }

    /// 一覧に、外のフォルダを指す名前があっても、書かない・消さない
    #[test]
    fn soto_wa_sawaranai() {
        let d = env::temp_dir().join(format!("goaldesk-soto-{}", std::process::id()));
        let (moto, saki) = (d.join("moto"), d.join("saki"));
        kaku(&moto, &[("a.py", "1")], "1");
        fs::create_dir_all(&saki).unwrap();
        fs::write(d.join("soto.txt"), "x").unwrap();
        fs::write(saki.join(ICHIRAN), r#"{"han": "0", "f": ["../soto.txt", "a.py"]}"#).unwrap();
        hirogeru(&moto, &saki).unwrap();
        assert!(d.join("soto.txt").is_file() && saki.join("a.py").is_file());
        fs::remove_dir_all(&d).unwrap();
    }
}
