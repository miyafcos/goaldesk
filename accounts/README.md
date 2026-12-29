# goaldesk-accounts

GoalDesk のアカウントの部品。Claude Code・Codex・Grok のログインを登録し、切り替え、使用量 (枠) とリセット券を扱う。GoalDesk のサーバーが子プロセスとして起動し、標準入出力の JSON でやり取りする。書式は `src/main.rs` の先頭にある。

## 由来とライセンス

`src/cli_accounts/`・`src/usage/`・`src/commands/usage.rs`・`src/commands/usage_privacy_tests.rs`・`src/util/atomic_write*`・`src/util/process.rs` は、[mycmux](https://github.com/miyafcos/mycmux-team) 0.91.5 (commit `4f4fd5b42`) の `src-tauri/src/` から写した。mycmux は GPL-3.0 なので、このフォルダも GPL-3.0 で扱う (`LICENSE`)。GoalDesk のほかのプログラムとは、別のプロセスとして JSON でやり取りするだけで、リンクはしていない。

写したファイルを手で直さない。`tools/utsusu.py` が、写す・直すを 1 回で行う。mycmux 側の修正を取り込むときも、これを流し直す。直した所は、そのファイルの `KAERU` (置き換え) と `NUKU` (取り除いたテスト) に、理由つきで書いてある。

自分で書いた物: `src/main.rs`・`src/store.rs`・`src/commands/accounts.rs`・`src/cli_accounts/account_homes.rs`・`src/gate.rs`・`src/homes.rs`・`src/diag.rs`・`src/test_profile.rs`・`src/util/mod.rs`・`src/util/task.rs`・`tauri-shim/` (写したコードが使う `tauri` の名前だけを、ウィンドウなしで用意した物)。

## 置き場

- mycmux に登録済みのアカウントがある PC では、mycmux の置き場 (`--shared`) をそのまま使う。ログインし直しは要らず、mycmux に戻しても続きから使える。使っている間は GoalDesk の置き場 (`--own`) へ控えを取り、mycmux の置き場が無くなったら控えの方だけを使う (`src/store.rs`)
- mycmux が動いている間は、この部品は何も書かない (`src/gate.rs`)。同じログインのトークンを 2 つのプログラムが更新すると、片方の控えが使えなくなる

## ビルドとテスト

```
cargo build --release
cargo test                                                          # 写したコードのテストと、置き場のテスト
cargo build --features kensa --target-dir target/kensa              # 検査用ビルド
python -X utf8 kensa/tooshi.py                                      # 偽のアカウントと偽のサーバーで、通しで動かす
```

検査用ビルドは、`--home` で渡した偽のホームフォルダと `127.0.0.1:18990` だけを使い、本物のログイン・Keychain・サービスには触れない。ふつうのビルドは逆に、偽の物を渡す引数を持たない。
