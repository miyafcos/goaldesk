//! GoalDesk のアプリ。ウィンドウを 1 つ持ち、この PC で動く GoalDesk のサーバーの画面を映す。
//!
//! サーバーが動いていなければ起動し、止まっていたら起動し直す。ウィンドウを閉じても、サーバーと AI のセッションは動き続ける (iPhone からも使えるように)。
//!
//! GoalDesk.exe [--port 8997] [--kidou kidou.py の場所] [--python python の場所] [--deta 設定の置き場] [--ura]
//!   --ura   サーバーが動いているかだけを確かめ、動いていなければ起動して終わる。ウィンドウは出さない (PC を起動したとき用)
#![windows_subsystem = "windows"]

mod mado;
mod os;
mod saba;

use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::WindowBuilder;
use wry::{NewWindowResponse, WebContext, WebViewBuilder};

use saba::Yousu;

const HAJIME: &str = include_str!("hajime.html"); // 起動中の画面

enum Jitai {
    Dai(String),       // 画面の題が変わった (「答え待ち 3 件・GoalDesk」)
    Tsunagatta,        // サーバーが応答した
    Dame(String),      // サーバーを起動できない。その理由
    Yominaosu,         // 画面のプロセスが落ちた
    Hirakinaosu,       // WebView2 の本体が落ちた。アプリごと開き直す
}

fn main() {
    let h = saba::Hikisuu::yomu();
    if h.ura {
        std::process::exit(saba::okosu(&h).is_err() as i32);
    }
    let kurasu = format!("GoalDesk-{}", h.port);
    if os::mou_hiraiteru(&kurasu, h.matsu) {
        return;
    }
    let el = EventLoopBuilder::<Jitai>::with_user_event().build();
    let oboe = h.deta.join("mado.json");
    let mut basho = mado::Basho::yomu(&oboe);
    let w = basho.ireru(WindowBuilder::new().with_title("GoalDesk").with_visible(false), &el);
    let Ok(w) = os::mado_no_shurui(w, &kurasu).build(&el) else { return os::shiraseru("ウィンドウを作れない") };

    let url = format!("http://127.0.0.1:{}/", h.port);
    let ugoku = saba::miru(h.port) == Yousu::Iru;
    let (tx, rx) = mpsc::channel::<()>(); // 「もう一度起動する」を押した
    let (p1, p2, p3) = (el.create_proxy(), el.create_proxy(), el.create_proxy());
    let (jibun, jibun2) = (url.clone(), url.clone());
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
            let naka = u.starts_with(&jibun) || u.starts_with("about:") || u.starts_with("data:");
            if !naka {
                os::hiraku(&u);
            }
            naka
        })
        // 「使い方」や成果物の「別のタブで開く」も、いつものブラウザで開く
        .with_new_window_req_handler(move |u, _| {
            os::hiraku(&if u.starts_with('/') { format!("{}{}", jibun2.trim_end_matches('/'), u) } else { u });
            NewWindowResponse::Deny
        });
    let web = match os::hikisuu(if ugoku { b.with_url(&url) } else { b.with_html(HAJIME) }).build(&w) {
        Ok(v) => v,
        Err(e) => return os::shiraseru(&format!("画面を作れない: {e}")),
    };
    if basho.kakudai != 1.0 {
        let _ = web.zoom(basho.kakudai);
    }
    os::ochitara(&web, move |hontai| {
        let _ = p3.send_event(if hontai { Jitai::Hirakinaosu } else { Jitai::Yominaosu });
    });
    w.set_visible(true);
    w.set_focus();

    // サーバーの番。動いていなければ起動し、起動できなければ理由を画面に出す。画面を開いたあとに止まったら、少し待って (入れ直しの途中かもしれない) から起動し直す
    let hb = h.clone();
    thread::spawn(move || {
        let (mut ochita, mut kai, mut mae): (Option<Instant>, u32, bool) = (None, 0, ugoku);
        loop {
            let y = saba::miru(hb.port);
            if y == Yousu::Iru {
                if !mae {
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
            thread::sleep(Duration::from_secs(if mae { 3 } else { 1 }));
        }
    });

    let (mut hirakeru, mut chiisai) = (!ugoku, false); // hirakeru = 起動中の画面を出している
    el.run(move |e, _, cf| {
        *cf = ControlFlow::Wait;
        match e {
            Event::UserEvent(Jitai::Dai(t)) => w.set_title(if t.is_empty() || t.starts_with("data:") { "GoalDesk" } else { &t }),
            Event::UserEvent(Jitai::Tsunagatta) if hirakeru => {
                hirakeru = false;
                let _ = web.load_url(&url);
            }
            Event::UserEvent(Jitai::Dame(r)) if hirakeru => {
                let _ = web.evaluate_script(&format!("dame({})", serde_json::Value::from(r)));
            }
            Event::UserEvent(Jitai::Yominaosu) => {
                let _ = web.load_url(&url);
            }
            Event::UserEvent(Jitai::Hirakinaosu) => {
                basho.nokosu(&oboe);
                os::hirakinaosu();
                *cf = ControlFlow::Exit;
            }
            Event::WindowEvent { event, .. } => match event {
                WindowEvent::CloseRequested => {
                    basho.kakudai = os::kakudai(&web);
                    basho.nokosu(&oboe);
                    *cf = ControlFlow::Exit;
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
                }
                _ => {}
            },
            _ => {}
        }
    });
}
