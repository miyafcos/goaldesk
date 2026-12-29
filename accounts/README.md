# goaldesk-accounts

GoalDesk のアカウントの部品。Claude Code・Codex・Grok のログインを登録し、切り替え、使用量 (枠) とリセット券を扱う。GoalDesk のサーバーが子プロセスとして起動し、標準入出力の JSON でやり取りする。書式は `src/main.rs` の先頭にある。

## 由来とライセンス

`src/cli_accounts/`・`src/usage/`・`src/commands/usage.rs`・`src/commands/usage_privacy_tests.rs`・`src/util/atomic_write*`・`src/util/process.rs` は、[mycmux](https://github.com/miyafcos/mycmux-team) 0.91.5 (commit `4f4fd5b42`) の `src-tauri/src/` から写した。mycmux は GPL-3.0 なので、このフォルダも GPL-3.0 で扱う (`LICENSE`)。GoalDesk のほかのプログラムとは、別のプロセスとして JSON でやり取りするだけで、リンクはしていない。

写したファイルを手で直さない。`tools/utsusu.py` が、写す・直すを 1 回で行う。mycmux 側の修正を取り込むときも、これを流し直す。直した所は、そのファイルの `KAERU` (置き換え) と `NUKU` (取り除いたテスト) に、理由つきで書いてある。

自分で書いた物: `src/main.rs`・`src/store.rs`・`src/commands/accounts.rs`・`src/commands/usage/renewal.rs`・`src/cli_accounts/account_homes.rs`・`src/cli_accounts/keep.rs`・`src/cli_accounts/keychain.rs`・`src/gate.rs`・`src/homes.rs`・`src/diag.rs`・`src/test_profile.rs`・`src/util/mod.rs`・`src/util/task.rs`・`tauri-shim/` (写したコードが使う `tauri` の名前だけを、ウィンドウなしで用意した物)。

## 置き場

- GoalDesk のサーバーは `goaldesk-accounts --own <GoalDesk の置き場> --shared <mycmux の置き場>` で起動する。mycmux の登録簿にアカウントがあれば、その置き場をそのまま使う。ログインし直しは要らず、mycmux に戻しても続きから使える。使っている間は GoalDesk の置き場へ控えを取り、mycmux の置き場が無くなったら控えの方だけを使う (`src/store.rs`)。mycmux を使ったことの無い PC では、初めから GoalDesk の置き場だけを使う
- mycmux が動いている間は、この部品は mycmux の置き場にも、使用中のログインにも書かない (`src/gate.rs`)。同じログインのトークンを 2 つのプログラムが更新すると、片方の控えが使えなくなる。途中で mycmux が起動したら、更新用トークンを使う直前で止まり、頼みは `goaldesk.error.mycmux_running` で断る。GoalDesk の置き場への控えだけは、60 秒ごとに取り続ける
- 引数に `--copy` を付けると、mycmux の置き場を読んで GoalDesk の置き場へ控えを取るだけで終わる。mycmux が先に動いていて部品を起動できない間は、サーバーが 5 分ごとに呼ぶ
- mycmux の置き場が、使っている途中で消えたら、部品は `{"event": "gone"}` を出して終わる。サーバーが起動し直すと、控えの方で始まる

残っている不具合: 更新したトークンを mycmux の側の控えにだけ書けないまま部品を閉じると、次に控えを取るとき、GoalDesk の側の新しい控えが古い物に戻る。そのアカウントはログインし直しになる。

## 上限で自動切り替え

- 枠を見て候補を選ぶのは、サーバーの `kinou/jidou_kirikae.py`。オンにしたサービスだけを約 3 分ごとに見る。切り替える直前に、使用中のアカウント・枠・候補を確かめ直す。手動と自動は同じ処理で切り替え、結果が分からない頼みは送り直さない
- 一覧を取れない間 (mycmux が動いている間など) は保留にする
- Codex の有料クレジットの残高は、公式の CLI からも読む。残高がある、または確かめられないアカウントには、自動で切り替えない

## ログインを失わないための決まり

更新用トークンは 1 回使うと無効になる。使ったあとの新しいトークンを書けなかったり、控えの無いログインを上書きしたりすると、ログインし直しになる。mycmux から写したコードには、それが起きる所があったので、次のように直した。

- 更新は 1 本ずつ。始める前に、控えを読み直す (`src/commands/usage.rs`)
- 更新で受け取ったトークンを書けなければ、書けるまで覚えておき、60 秒ごとに書き直す。覚えている間は、次の更新も切り替えもしない。終わるように言われても、書けるまで最長 60 秒待つ (`src/commands/usage/renewal.rs`)
- 更新で受け取ったトークンは、mycmux の置き場を使っている間も、GoalDesk の置き場の控えに、その場で書く。更新の途中で mycmux の置き場が消えても残る (`src/commands/usage/renewal.rs`・`src/store.rs`)
- 控えを取るとき、壊れたファイル (JSON として読めない物) では上書きしない (`src/store.rs`)
- 使用中のログインが、まだ一覧に無いアカウントの物 (ターミナルでログインしたばかり) なら、一覧に入れてから切り替える。一覧に書けなければ、作りかけの控えを消して断る。控えがあるとみなすのは、一覧に載っているアカウントの物だけ (`src/cli_accounts/keep.rs`)
- 同じ会社の ChatGPT を 2 人で使うと、Codex のアカウントの番号は 2 人とも同じになる。番号が同じでメールアドレスが違うログインは別の人とみなし、前の人の控えを書き換えずに断る (`src/cli_accounts/keep.rs`)
- 使用中のログインを一覧に入れられない・控えに書けない・だれの物か分からないときは、切り替えを断る。名前と中身が違うことがあるので、名前の人の控えの方が新しくても、画面でログインし直す前の物だと分かるときのほかは断る。その印 (更新用トークンの SHA-256 と、ログインが切れる時刻) は、GoalDesk の置き場の `replaced_logins.json` に残す (`src/cli_accounts/keep.rs`)
- 切り替えるときは、使用中の `.credentials.json` にある MCP サーバーとプラグインのログインを引き継ぐ。どちらにもあれば使用中の方、片方にしか無ければある方を残す (`src/cli_accounts/keep.rs`)
- Mac の Keychain へは、切れない書き方で書き、読み戻して同じかを確かめる。違えば、前の値に戻す (`src/cli_accounts/keychain.rs`)

## ビルドとテスト

```
cargo build --release
cargo test                                                          # 写したコードのテストと、置き場のテスト
cargo build --features kensa --target-dir target/kensa              # 検査用ビルド
python -X utf8 kensa/tooshi.py                                      # 偽のアカウントと偽のサーバーで、通しで動かす。ログインを失わないかの場面は kensa/nakusanai.py
python3 -X utf8 kensa/keychain.py                                   # Mac だけ。使い捨てのキーチェーンに書いて読み戻す
```

検査用ビルドは、`--home` で渡した偽のホームフォルダと `127.0.0.1:18990` だけを使い、本物のログイン・Keychain・サービスには触れない。ふつうのビルドは逆に、偽の物を渡す引数を持たない。
