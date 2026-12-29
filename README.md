# GoalDesk

AI に任せた仕事を 1 つの画面で見て、返事を書けるデスクトップアプリ。Claude Code・claude-codex・Codex・Grok・Antigravity (agy) のセッションを扱う。Windows と Mac (Apple Silicon・macOS 14.4 以降) で動く。mycmux は要らない。

- セッションを始める・返事を書く・質問に答える・止める・閉じる。画面を閉じても、サーバーが落ちても、セッションは動き続ける
- ふつうのターミナルや mycmux で動いているセッションも一覧に出し、ボタンで GoalDesk に移す。会話は続きから動く
- アカウントの手動・自動切り替え、利用枠と残りの確認、リセット券、ログインの追加
- セッションの中の AI が、別のセッションを始めて結果を待つ (`server/goaldesk_seki.py`)
- 手が空いて 1 時間たった Claude のプロセスを止めてメモリを空ける。返事を書くと、同じ会話の続きから動く
- iPhone やほかの PC のブラウザで、同じ画面を開く (Tailscale)

## 上限で自動切り替え

「設定」→「アカウントと枠」で、Claude・Codex・Grok の使いたいサービスの「上限で自動切り替え」を押し、候補を選んでオンにする。初期設定はオフ。mycmux に登録したアカウントは、そのまま一覧に出る。無いアカウントは「追加」から登録する。Gemini はモデル別の枠を確認できる。

mycmux が動いている間は、同じログインを 2 つのアプリが更新しないように、使用中のアカウントの枠だけを出す。一覧と切り替えは、mycmux を閉じて 1 分ほどで使えるようになる。

GoalDesk のサーバーが動いている間は、設定画面を閉じても約3分ごとに枠を確認する。週または5時間の枠が上限に達したら、同じサービスで残りに余裕がある候補に切り替える。Codex は使用率90%での切り替えも選べる。有料残高があるアカウントと、残高を確認できないアカウントは自動切り替え先にしない。

新しい会話から切り替え先を使う。実行中の会話は元のアカウントを使い続ける場合がある。自動でメッセージを送り直したり、リセット券を使ったりはしない。候補や条件を変えるには「候補」を押す。停止するときは同じスイッチをオフにする。

## 入れる

Python は入れなくてよい (アプリに入れてある)。`claude`・`codex` などの CLI はアプリに入っていないので、使う物をその PC に入れておく。`~/.local/bin` と PATH から探す。

### Windows

インストーラーはまだ配っていない。下の「ビルド」で作る。

1. `GoalDesk-<版>-setup.exe` を実行する。管理者の権限は要らない
2. 署名していないので「Windows によって PC が保護されました」と出る。「詳細情報」→「実行」で進む

画面の表示に Microsoft Edge WebView2 ランタイムを使う。Windows 11 には初めから入っている。

### Mac

はじめて使う人向けの説明は <https://miyafcos.github.io/goaldesk/> (`docs/index.html`) にある。

1. [GoalDesk-mac.zip](https://github.com/miyafcos/goaldesk/releases/latest/download/GoalDesk-mac.zip) を広げて、`GoalDesk.app` を「アプリケーション」フォルダに置く
2. 開く。Developer ID で署名し、Apple の公証を通してある

自分でビルドした `.app` をほかの Mac で開くと止められる。「システム設定」→「プライバシーとセキュリティ」→「このまま開く」で進む。

PC の通知は Windows だけに出る。

### ふつうのターミナルのセッション

| ターミナル | GoalDesk からできること |
|---|---|
| Windows Terminal・VS Code・Alacritty など | 返事を書く、質問に答える、GoalDesk に移す |
| Windows の昔からのコンソール (`conhost.exe` のウィンドウ) | 短い返事を書く、GoalDesk に移す。長い文と質問の答えは送らずに断ることがあるので、先に移す |
| Mac のターミナル | GoalDesk に移す。返事を書くと、会話ごと GoalDesk に移る |

Claude Code 2.1.358 は、開いた質問を会話の記録に書かず、答えたあとに書くことがある。その質問には、選択肢のボタンが出ない。会話を開くとターミナルの画面と番号のボタンが出るので、そこで選ぶ。

### あれば使う物

無くても GoalDesk は動く。その表示だけが出ない。

| 使う物 | 何に使うか |
|---|---|
| Microsoft Edge (Windows)・Google Chrome (Mac) | 成果物の縮小画像 |
| Microsoft Office (Windows) | Word と PowerPoint の紙面の表示 |
| ffmpeg | 動画の縮小画像 |
| Tailscale | iPhone やほかの PC から開く |

## データの置き場

| | Windows | Mac |
|---|---|---|
| アプリ | `%LOCALAPPDATA%\Programs\GoalDesk\` | `GoalDesk.app` |
| ゴール・設定・ログ | `%LOCALAPPDATA%\GoalDesk\` | `~/Library/Application Support/GoalDesk/` |

会話の記録は、各 CLI のフォルダ (`~/.claude/projects/` など) にそのまま残る。アプリを入れ直しても、アンインストールしても、データと会話は消えない。

## ほかの端末から使う

サーバーは `127.0.0.1` だけで待ち受ける (Windows は 8997、Mac は 8987)。ほかの端末からは、Tailscale を通して開く。開けるのは、その PC と同じ Tailscale のログインの端末だけ。

```
tailscale serve --bg --https=8447 http://127.0.0.1:8997      # Mac では 8987
```

このあと `https://<PC の Tailscale の名前>:8447/` を開く。

Mac のアプリに、ほかの PC の GoalDesk を映すこともできる。設定の置き場に `settei.json` を作り、`{"url": "https://<PC の Tailscale の名前>:8447/"}` と書く。書かなければ、その Mac の中のセッションを出す。

## フォルダ構成

| フォルダ | 中身 |
|---|---|
| `src/` | アプリ本体 (Rust。wry と tao)。ウィンドウを出し、サーバーを起動する。止まっていたら起動し直す。引数は `src/main.rs` の先頭 |
| `server/` | サーバー (Python 3.12) と画面 (JavaScript・CSS)。**ここは直接直さない** |
| `accounts/` | アカウントの部品 (Rust)。別のプロセスとして動く。`accounts/README.md` |
| `scripts/` | ビルドとインストーラー、`server/` を作るスクリプト、GitHub に上げる前の検査 |
| `kensa/` | 偽の Claude とまっさらな PC で、通しで動かす検査 |

### サーバーを直すとき

`server/` は、開発フォルダから `scripts/server_utsusu.py` で作る。開発フォルダの方を直して、流し直す。名前・アドレス・API キーが残っていれば、何も書かずに止まる。人や会社の名前の一覧は、開発フォルダの `buhin/github/` にある (このリポジトリには入れない)。

```
python -X utf8 scripts/server_utsusu.py <開発フォルダ>
```

アプリは `server/_ichiran.json` の番号で新しくなったことを見分け、次に開いたときにサーバーを入れ替える。

開発フォルダのサーバーを、ビルドせずにアプリで開くには、設定の置き場の `settei.json` に `{"kidou": "<kidou.py の場所>", "python": "<Python の場所>"}` と書く。

## ビルド

Rust (stable) と Python 3.12 が要る。Python には `scripts/requirements.txt` のパッケージを入れておく。

```
python -X utf8 scripts/win.py                                  # Windows。NSIS 3 も要る。dekita/GoalDesk-<版>-setup.exe ができる
PYTHON=<python3.12 の場所> scripts/mac.sh                       # Mac。dekita/GoalDesk.app と dekita/GoalDesk-<版>-mac.zip ができる
scripts/mac_haifu.sh                                           # Mac。配る zip を作る (Developer ID の署名と公証)。使い方はファイルの先頭
cargo test                                                     # アプリ本体
cd accounts && cargo test                                      # アカウントの部品。通しの検査は accounts/README.md
```

## 検査

偽のホームフォルダを一時フォルダに作り、偽の Claude を動かす。本物の会話の記録・ログイン・動いている GoalDesk は使わない。引数と、先に済ませておくビルドは、各ファイルの先頭にある。

```
python -X utf8 kensa/kensa_massara.py      # CLI も記録も無い PC で起動して、画面を開く
python -X utf8 kensa/kensa_ai.py           # セッションを始める。その中の AI が、別のセッションを始めて結果を待つ
python -X utf8 kensa/kensa_hoka.py         # ふつうのターミナルのセッションを移す
python -X utf8 kensa/kensa_ochiru.py       # PC が落ちたときのように全部を強制終了し、起動し直して続きから動かす
python -X utf8 kensa/kensa_honmono.py      # 本物の Claude Code (一時フォルダへのコピー) を、偽の API につないで動かす。Windows だけ
python -X utf8 kensa/kensa_app_win.py      # Windows のインストーラーで、入れる・開く・新しくする・外す
python -X utf8 kensa/kensa_app_mac.py      # GoalDesk.app を、開く・新しくする・止める
```

GitHub に上げる前に、上げる commit に名前・場所・アドレス・API キーが無いかを調べる。1 つでもあれば上げない。

```
python -X utf8 scripts/konnyuu.py <開発フォルダ> origin/master..master
```

## ライセンス

- GoalDesk は AGPL-3.0 (`LICENSE`)。PDF の表示に使う PyMuPDF が AGPL-3.0 なので、それに合わせた
- `accounts/` は mycmux から取り込んだコードを含むので GPL-3.0 (`accounts/LICENSE`)。別のプログラムとして動く
- アプリに入れた Rust の部品のライセンスは、`GoalDesk.app/Contents/Resources/LICENSE-buhin.txt` にまとめてある (`scripts/raisensu.py` が作る)。Python のパッケージの物は、それぞれの `*.dist-info` にある。入れた版は `scripts/requirements.txt` のとおりで、ソースは PyPI にある
- bot のペットの絵 (`server/bot/ga/pets`) は [legeling/awesome-codex-pet](https://github.com/legeling/awesome-codex-pet) の物で、MIT か CC BY 4.0。作者とライセンスは `server/bot/ga/bot_pet_catalog.js` に書いてある。先頭の最大 6 コマを取り出し、余白と大きさを変えてある
- 絵文字の一覧 (`server/bot/ga/emoji.json`) の日本語の読みは [Unicode CLDR](https://github.com/unicode-org/cldr) の物で、Unicode License v3 (`LICENSE-unicode.txt`)
- Windows のアプリには、ビルドした PC のユーザー名がフォルダの場所として残る。ほかの人に配る前に消す。Mac のアプリには残らない (`scripts/mac.sh` が調べて、残っていれば止まる)
