//! GoalDesk のアプリ。ウィンドウを 1 つ持ち、この PC で動く GoalDesk のサーバーの画面を映す。
//!
//! サーバーと Python は、アプリに入れてある。動いていなければ起動し、止まっていたら起動し直す。ウィンドウを閉じても、サーバーと AI のセッションは動き続ける (iPhone からも使えるように)。
//!
//! GoalDesk.exe [--port 8997] [--kidou kidou.py の場所] [--python python の場所] [--deta 設定の置き場] [--ura] [--tomeru [--damaru]] [--url アドレス] [goaldesk:会話の番号]
//!   --kidou アプリに入れてある物の代わりに、このサーバーを動かす (開発用)。設定の置き場の settei.json に書いてもよい
//!   --ura   サーバーが動いているかだけを確かめ、動いていなければ起動して終わる。ウィンドウは出さない (PC を起動したとき用)
//!   --tomeru   ウィンドウを閉じ、アプリに入れてあるサーバーを止めて終わる。止められなければ、終了コードが 1 になる (インストーラー用)。--damaru を付けると、理由の知らせを画面に出さない
//!   --url   ほかの PC で動いている GoalDesk を映す。サーバーは起動しない (MacBook から、事務所の PC の GoalDesk を使うとき用)
//!   goaldesk:1a2b3c4d   「要確認」のその会話を開く。Windows の通知 (tsuchi.py) を押したときに、この引数で呼ばれる。もう開いていれば、そのウィンドウで開く
#![windows_subsystem = "windows"]

mod mado;
mod os;
mod saba;

use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant};

use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::window::{Window, WindowBuilder};
use wry::{NewWindowResponse, WebContext, WebView, WebViewBuilder};

use saba::Yousu;

const HAJIME: &str = include_str!("hajime.html"); // 起動中の画面

enum Jitai {
    Dai(String),       // 画面の題が変わった (「答え待ち 3 件・GoalDesk」)
    Tsunagatta,        // サーバーが応答した
    Dame(String),      // サーバーを起動できない。その理由
    Menyuu(String),    // メニューの項目が押された (Mac)
    Kaiwa(u32),        // 通知が押された。開く会話の番号
    Mihari,            // 3 秒ごと
    Yominaosu,         // 画面のプロセスが落ちた
    Hirakinaosu,       // WebView2 の本体が落ちた。アプリごと開き直す
    Owari,             // 閉じる前にすることが済んだ
}

/// ms ミリ秒あとに終わる
fn owaru(p: EventLoopProxy<Jitai>, ms: u64) {
    thread::spawn(move || {
        thread::sleep(Duration::from_millis(ms));
        let _ = p.send_event(Jitai::Owari);
    });
}

/// 会話 k を開いた画面の、アドレスの # から後ろ。0 なら、いつもの画面
fn kaiwa(k: u32) -> String {
    if k == 0 { String::new() } else { format!("#ban/s-{k:08x}") }
}

/// 閉じ始める。画面は、閉じるとき (pagehide) に、取り消しを待っている頼みをすぐに送り、書きかけを控える。急に終わると pagehide は起きないので、こちらから知らせ、済むのを待ってから終わる
fn tojiru(w: &Window, web: &WebView, p: &EventLoopProxy<Jitai>) {
    w.set_visible(false);
    let _ = web.set_visible(false);
    let q = p.clone();
    let _ = web.evaluate_script_with_callback("dispatchEvent(new Event('pagehide'))", move |_| owaru(q.clone(), 500));
    owaru(p.clone(), 5000); // 画面が応えないとき
}

fn main() {
    let h = saba::Hikisuu::yomu();
    if h.ura {
        std::process::exit(saba::okosu(&h).is_err() as i32);
    }
    let kurasu = format!("GoalDesk-{}", if h.hoka { h.url.clone() } else { h.port.to_string() });
    if h.tomeru {
        let r = saba::tomeru(&h, &kurasu);
        if let (Err(e), false) = (&r, h.damaru) {
            os::shiraseru(e);
        }
        std::process::exit(r.is_err() as i32);
    }
    if os::mou_hiraiteru(&kurasu, h.matsu, h.kaiwa) {
        return;
    }
    let (mut eb, watasu) = (EventLoopBuilder::<Jitai>::with_user_event(), Rc::new(RefCell::new(None::<EventLoopProxy<Jitai>>)));
    let watasu2 = watasu.clone();
    os::uketoru(&mut eb, move |k| {
        if let Some(p) = &*watasu2.borrow() {
            let _ = p.send_event(Jitai::Kaiwa(k));
        }
    });
    let mut el = eb.build();
    *watasu.borrow_mut() = Some(el.create_proxy());
    os::junbi(&mut el);
    let oboe = h.deta.join("mado.json");
    let mut basho = mado::Basho::yomu(&oboe);
    let w = basho.ireru(WindowBuilder::new().with_title("GoalDesk").with_visible(false), &el);
    let Ok(w) = os::mado_no_shurui(w, &kurasu).build(&el) else { return os::shiraseru("ウィンドウを作れない") };

    let url = h.url.clone();
    let ugoku = !h.furui() && h.miru() == Yousu::Iru;
    let (tx, rx) = mpsc::channel::<()>(); // 「もう一度起動する」を押した
    let (p1, p2, p3, p4, p5, p6, p7) = (el.create_proxy(), el.create_proxy(), el.create_proxy(), el.create_proxy(), el.create_proxy(), el.create_proxy(), el.create_proxy());
    let (jibun, jibun2) = (url.clone(), url.clone());
    let deta = Arc::new(AtomicBool::new(ugoku)); // サーバーの画面を出したか。出したあとは、「戻る」で起動中の画面に戻さない
    let deta1 = deta.clone();
    let mut ctx = WebContext::new(Some(h.deta.join("WebView2")));
    let b = WebViewBuilder::new_with_web_context(&mut ctx)
        .with_hotkeys_zoom(true)
        .with_clipboard(true)
        .with_ipc_handler(move |_| {
            let _ = tx.send(());
        })
        .with_document_title_changed_handler(move |t| {
            let _ = p1.send_event(Jitai::Dai(t));
        })
        // このアプリのサーバーのほかは、いつものブラウザで開く
        .with_navigation_handler(move |u| {
            let kidouchuu = u.starts_with("about:") || u.starts_with("data:");
            let naka = u.starts_with(&jibun) || kidouchuu && !deta1.load(Relaxed);
            if !naka && !kidouchuu {
                os::hiraku(&u);
            }
            naka
        })
        // 「使い方」や成果物の「別のタブで開く」も、いつものブラウザで開く
        .with_new_window_req_handler(move |u, _| {
            os::hiraku(&if u.starts_with('/') { format!("{}{}", jibun2.trim_end_matches('/'), u) } else { u });
            NewWindowResponse::Deny
        });
    let ochita = move || {
        let _ = p5.send_event(Jitai::Yominaosu);
    };
    let web = match os::hikisuu(if ugoku { b.with_url(url.clone() + &kaiwa(h.kaiwa)) } else { b.with_html(HAJIME) }, ochita).build(&w) {
        Ok(v) => v,
        Err(e) => return os::shiraseru(&format!("画面を作れない: {e}{}", if cfg!(windows) { "\n\nMicrosoft Edge WebView2 ランタイムが入っていない PC では、それを入れると開ける" } else { "" })),
    };
    if basho.kakudai != 1.0 {
        let _ = web.zoom(basho.kakudai);
    }
    os::ochitara(&web, move |hontai| {
        let _ = p3.send_event(if hontai { Jitai::Hirakinaosu } else { Jitai::Yominaosu });
    });
    let _menyuu = os::menyuu(move |k| {
        let _ = p6.send_event(Jitai::Menyuu(k.into()));
    });
    w.set_visible(true);
    if cfg!(windows) {
        w.set_focus(); // Mac は、OS が前に出す
    }

    // サーバーの番。動いていなければ起動し、起動できなければ理由を画面に出す。画面を開いたあとに止まったら、少し待って (入れ直しの途中かもしれない) から起動し直す
    let hb = h.clone();
    thread::spawn(move || {
        let (mut ochita, mut kai, mut mae): (Option<Instant>, u32, bool) = (None, 0, ugoku);
        if hb.furui() { // 初めて開いたか、アプリが新しくなった。前の版のサーバーが動いていても、入れ直す
            if let Err(e) = saba::okosu(&hb) {
                let _ = p2.send_event(Jitai::Dame(e));
                (ochita, kai) = (Some(Instant::now()), 1);
            }
        }
        loop {
            let y = hb.miru();
            if y == Yousu::Iru {
                if !mae || ochita.is_some() {
                    let _ = p2.send_event(Jitai::Tsunagatta);
                }
                (ochita, kai, mae) = (None, 0, true);
            } else {
                let t = *ochita.get_or_insert_with(Instant::now);
                let hajime = !mae && kai == 0; // このアプリを開いたばかり
                let matsu = if hajime { 0 } else { [20, 60, 180, 300][kai.min(3) as usize] + if y == Yousu::Omoi { 90 } else { 0 } };
                let osareta = rx.try_recv().is_ok();
                if osareta || hajime || (t.elapsed() > Duration::from_secs(matsu) && !hb.tomete_aru()) {
                    kai += 1;
                    if let Err(e) = saba::okosu(&hb) {
                        let _ = p2.send_event(Jitai::Dame(e));
                    }
                    ochita = Some(Instant::now());
                    continue;
                }
            }
            let _ = p2.send_event(Jitai::Mihari);
            thread::sleep(Duration::from_secs(if mae { 3 } else { 1 }));
        }
    });

    let (mut hirakeru, mut chiisai, mut kakureta, mut saki) = (!ugoku, false, false, h.kaiwa); // hirakeru = 起動中の画面を出している。saki = サーバーにつながったら開く会話
    el.run(move |e, _, cf| {
        *cf = ControlFlow::Wait;
        match e {
            Event::UserEvent(Jitai::Dai(t)) => w.set_title(if t.is_empty() || t.starts_with("data:") { "GoalDesk" } else { &t }),
            Event::UserEvent(Jitai::Tsunagatta) if hirakeru => {
                hirakeru = false;
                deta.store(true, Relaxed);
                let _ = web.load_url(&(url.clone() + &kaiwa(saki)));
            }
            // サーバーが止まっている間に読み込み直すと、つながらないという Edge の画面になり、サーバーが戻ってもそのまま残る
            Event::UserEvent(Jitai::Tsunagatta) => {
                let p = p7.clone();
                let _ = web.evaluate_script_with_callback("location.protocol", move |r| {
                    if !r.contains("http") {
                        let _ = p.send_event(Jitai::Yominaosu);
                    }
                });
            }
            Event::UserEvent(Jitai::Kaiwa(k)) if hirakeru => saki = k,
            Event::UserEvent(Jitai::Kaiwa(k)) => {
                let _ = web.evaluate_script(&format!("location.hash = '{}'", kaiwa(k)));
            }
            // ほかのウィンドウに全部隠れている間は、画面に知らせる。知らせないと、画面が「見えている」と答えるので、質問が来ても通知が出ない。読み込み直すと消えるので、隠れている間は毎回渡す
            Event::UserEvent(Jitai::Mihari) if !hirakeru => {
                let k = !chiisai && os::kakureta(&w);
                if k || kakureta {
                    kakureta = k;
                    let _ = web.evaluate_script(&format!("window.KAKURE = {k}"));
                }
            }
            Event::UserEvent(Jitai::Dame(r)) if hirakeru => {
                let _ = web.evaluate_script(&format!("dame({}, {})", serde_json::Value::from(r), !h.hoka));
            }
            Event::UserEvent(Jitai::Yominaosu) => {
                let _ = web.load_url(&url);
            }
            Event::UserEvent(Jitai::Hirakinaosu) => {
                basho.nokosu(&oboe);
                os::hirakinaosu();
                *cf = ControlFlow::Exit;
            }
            Event::UserEvent(Jitai::Owari) => {
                if w.is_visible() { // 閉じたすぐあとに、また開いた
                    w.set_visible(true); // ほかのプロセスが出した (os::mou_hiraiteru) ことを、tao は知らない。知らせないと、次に隠せない
                    let _ = web.set_visible(true);
                } else {
                    *cf = ControlFlow::Exit;
                }
            }
            Event::UserEvent(Jitai::Menyuu(k)) => match k.as_str() {
                "owari" => {
                    basho.nokosu(&oboe);
                    tojiru(&w, &web, &p4);
                }
                "yomu" if !hirakeru => {
                    let _ = web.reload();
                }
                "yomu" => {}
                _ => {
                    basho.kakudai = if k == "moto" { 1.0 } else { (basho.kakudai * if k == "ookiku" { 1.1 } else { 1.0 / 1.1 }).clamp(0.5, 3.0) };
                    let _ = web.zoom(basho.kakudai);
                }
            },
            Event::Reopen { .. } => { // Mac で、Dock のアイコンを押した
                w.set_minimized(false);
                w.set_focus();
            }
            Event::WindowEvent { event, .. } => match event {
                WindowEvent::CloseRequested => {
                    basho.kakudai = os::kakudai(&web).unwrap_or(basho.kakudai);
                    basho.nokosu(&oboe);
                    tojiru(&w, &web, &p4);
                }
                WindowEvent::Resized(_) | WindowEvent::Moved(_) | WindowEvent::Focused(_) => {
                    let m = w.is_minimized();
                    if m != chiisai {
                        chiisai = m;
                        os::yasumu(&web, m);
                    }
                    if !m {
                        basho.miru(&w);
                    }
                    if matches!(event, WindowEvent::Focused(false)) { // 急に落ちても、次に開いたときに同じ位置に戻るように
                        basho.kakudai = os::kakudai(&web).unwrap_or(basho.kakudai);
                        basho.nokosu(&oboe);
                    }
                }
                _ => {}
            },
            _ => {}
        }
    });
}
