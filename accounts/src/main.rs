//! GoalDesk のアカウントの部品。AI の CLI (Claude・Codex・Grok) のログインを登録し、切り替え、枠とリセット券を扱う。
//!
//! GoalDesk のサーバーが起動し、標準入力に 1 行 1 件の JSON で頼み、標準出力の 1 行 1 件の JSON で返す。
//!   頼み {"id": 1, "cmd": "account.usage", "args": {"provider": "claude"}}
//!   返事 {"id": 1, "ok": true, "result": {…}} か {"id": 1, "ok": false, "error": "cli_account.error.…"}
//!   知らせ {"event": "ready", "payload": {…}}
//! 標準入力が閉じたら、いまの 1 件を済ませてから終わる。トークンの更新の途中で切ると、新しいトークンを控えられず、ログインし直しになる。
//!
//! goaldesk-accounts --own <GoalDesk の置き場> [--shared <mycmux の置き場>] [--copy]
//!   --copy = mycmux の置き場の控えを GoalDesk の置き場に取って、すぐ終わる。mycmux の側は読むだけなので、mycmux が動いている間も使える
//!
//! cli_accounts・usage・commands/usage.rs・util は、mycmux 0.91.5 (commit 4f4fd5b42) から写した。写した後に直した所は README.md に書いてある。
#![allow(dead_code)] // 写したコードには、mycmux の画面だけが使う関数がある

mod cli_accounts;
mod commands;
mod diag;
mod gate;
mod homes;
mod store;
mod test_profile;
mod usage;
mod util;

use std::io::{BufRead, Write};
use std::path::PathBuf;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{async_runtime, Manager};

use commands::usage::renewal;

/// 途中の仕事を待つ長さ
const FINISH: Duration = Duration::from_secs(60);
const DAY: Duration = Duration::from_secs(86_400);
const MIRROR_INTERVAL: Duration = Duration::from_secs(60);
const WATCH_INTERVAL: Duration = Duration::from_secs(5);

fn say(line: Value) {
    let mut out = std::io::stdout().lock();
    let _ = writeln!(out, "{line}").and_then(|_| out.flush());
}

fn event(name: &str, payload: Value) {
    say(json!({ "event": name, "payload": payload }));
}

struct Args {
    own: PathBuf,
    shared: Option<PathBuf>,
    copy: bool,
}

fn args() -> Result<Args, String> {
    let (mut own, mut shared, mut copy) = (None, None, false);
    let mut list = std::env::args_os().skip(1);
    while let Some(name) = list.next() {
        if name == "--copy" {
            copy = true;
            continue;
        }
        let value = list.next().map(PathBuf::from).ok_or("a value is missing")?;
        match name.to_str() {
            Some("--own") => own = Some(value),
            Some("--shared") => shared = Some(value),
            #[cfg(feature = "kensa")]
            Some("--home") => homes::set(value),
            _ => return Err(format!("unknown option {}", name.to_string_lossy())),
        }
    }
    #[cfg(feature = "kensa")]
    if homes::home_dir().is_none() {
        return Err("--home is required in a test build".into());
    }
    Ok(Args { own: own.ok_or("--own is required")?, shared, copy })
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--version") {
        println!("goaldesk-accounts {}{}", env!("CARGO_PKG_VERSION"), if cfg!(feature = "kensa") { " (kensa)" } else { "" });
        return;
    }
    if let Err(error) = run() {
        event("failed", json!({ "error": error }));
        std::process::exit(1);
    }
}

fn run() -> Result<(), String> {
    let args = args()?;
    std::fs::create_dir_all(&args.own).map_err(|error| error.to_string())?;
    test_profile::set_runtime_dir(args.own.clone());
    // 2 つ同時に動かない。書く相手が同じなので、片方の更新が失われる
    let lock = std::fs::File::create(args.own.join("accounts.lock")).map_err(|error| error.to_string())?;
    if lock.try_lock().is_err() {
        return if args.copy { Ok(()) } else { Err("goaldesk.error.already_running".into()) };
    }
    if args.copy {
        return store::Store::open(args.own, args.shared)?.mirror().map(|_| ());
    }
    if !gate::open() {
        return Err(commands::accounts::ERR_MYCMUX_RUNNING.into());
    }
    let store = store::Store::open(args.own, args.shared)?;
    let base = store.base().to_path_buf();
    store::set_current(&store);
    if store.shared() {
        gate::watch(base.join(store::REGISTRY));
    }
    if let Err(error) = cli_accounts::rescue_rejected_snapshots(&base) {
        diag_warn!("accounts", "failed to rescue rejected snapshots: {error}");
    }
    cli_accounts::staging::sweep_stale_staging(&base, DAY);
    mirror(&store);

    let app = tauri::Builder::new(base.clone())
        .manage(usage::UsageState::new())
        .manage(cli_accounts::login_watch::LoginRegistry::default())
        .build(event);
    #[cfg(all(windows, not(test)))]
    if usage::grok_keepalive::enabled_for_environment(&std::env::vars_os().collect::<Vec<_>>()) {
        usage::grok_keepalive::start(base.clone());
    }
    cli_accounts::live_sync::start_live_sync(base.clone(), |id| event("registered", json!({ "profile_id": id })));
    let (home, copy) = (app.clone(), store.clone());
    std::thread::spawn(move || {
        let mut last = Instant::now();
        loop {
            std::thread::sleep(WATCH_INTERVAL);
            if gate::gone() {
                leave(&home, &copy);
            }
            if last.elapsed() >= MIRROR_INTERVAL {
                if gate::open() {
                    renewal::flush(copy.base());
                }
                mirror(&copy); // mycmux の置き場は読むだけなので、mycmux が動いている間も続ける。--copy は、この部品が動いている間は何もしない
                last = Instant::now();
            }
        }
    });
    event("ready", json!({ "version": env!("CARGO_PKG_VERSION"), "shared": store.shared() }));

    let mut jobs = Vec::new();
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { break };
        jobs.retain(|job: &async_runtime::JoinHandle<()>| !job.is_finished());
        let Ok(ask) = serde_json::from_str::<Value>(&line) else { continue };
        let (app, copy) = (app.clone(), store.clone());
        jobs.push(async_runtime::spawn(async move {
            let command = ask["cmd"].as_str().unwrap_or_default();
            let answer = commands::accounts::answer(&app, command, &ask["args"]).await;
            if !matches!(command, "account.list" | "account.login_begin" | "account.login_cancel") {
                let removed = ask["args"]["profile_id"].as_str().filter(|_| command == "account.remove" && answer.is_ok()).map(str::to_string);
                let _ = async_runtime::spawn_blocking(move || {
                    if let Some(Err(error)) = removed.map(|id| copy.forget(&id)) {
                        diag_warn!("accounts", "failed to forget a removed account: {error}");
                    }
                    mirror(&copy);
                }).await;
            }
            say(match answer {
                Ok(result) => json!({ "id": ask["id"], "ok": true, "result": result }),
                Err(error) => json!({ "id": ask["id"], "ok": false, "error": error }),
            });
        }));
    }
    gate::close();
    async_runtime::block_on(async {
        let _ = tokio::time::timeout(FINISH, async {
            for job in jobs {
                let _ = job.await;
            }
            #[cfg(all(windows, not(test)))]
            let _idle = usage::grok_keepalive::GROK_REFRESH_LOCK.lock().await;
            while renewal::flush(&base) > 0 {
                tokio::time::sleep(Duration::from_millis(500)).await;
            }
        }).await;
    });
    if renewal::flush(&base) > 0 {
        renewal::flush(store.own());
    }
    mirror(&store);
    let _guard = cli_accounts::mutation_guard(); // 裏の見直しが書いている途中なら、書き終わるまで待つ
    drop(lock);
    std::process::exit(0)
}

/// 使っていた mycmux の置き場が消えた。もう何も書かずに終わる。GoalDesk が起動し直すと、控えの方で動く
fn leave(app: &tauri::AppHandle, store: &store::Store) -> ! {
    gate::close();
    let state = app.state::<usage::UsageState>();
    let _idle = async_runtime::block_on(async {
        tokio::time::timeout(FINISH, async {
            #[cfg(all(windows, not(test)))]
            let grok = usage::grok_keepalive::GROK_REFRESH_LOCK.lock().await;
            #[cfg(not(all(windows, not(test))))]
            let grok = ();
            (state.refresh_lock.lock().await, grok)
        }).await
    });
    renewal::flush(store.own()); // 返ってきたばかりのトークンは、控えの方に書く
    let _guard = cli_accounts::mutation_guard();
    event("gone", json!({}));
    std::process::exit(0)
}

fn mirror(store: &store::Store) {
    let _guard = cli_accounts::mutation_guard();
    if let Err(error) = store.mirror() {
        diag_warn!("accounts", "failed to copy the accounts: {error}");
    }
}
