#!/bin/bash
# Mac 版をビルドして、dekita/GoalDesk.app と dekita/GoalDesk-<版>-mac.zip を作る。Apple Silicon 用。
#   PYTHON=… scripts/mac.sh                     この Mac だけで動く GoalDesk。サーバーと Python を入れる
#   URL=https://…:8447/ scripts/mac.sh          ほかの PC の GoalDesk を映すだけの GoalDesk。アドレスを .app に入れ、サーバーと Python は入れない
#
# 要る物: Rust (stable)、Python 3.12 (uv python install 3.12 で入る python-build-standalone。Homebrew の Python は、ほかの Mac へ持っていけない)、scripts/requirements.txt のパッケージ。
#   PYTHON   Python 3.12 の場所。例 ~/.local/share/uv/python/cpython-3.12-macos-aarch64-none/bin/python3.12
#   SITE     パッケージの場所 (空白で区切る)。省くと、その Python の site-packages
#   OFFLINE=1   手元にあるクレートだけでビルドする
set -euo pipefail
cd "$(dirname "$0")/.."
# 実行ファイルに残る場所から、ビルドした人のフォルダ名を消す。あとに書いた方が先に当たる
export RUSTFLAGS="--remap-path-prefix=$HOME=home --remap-path-prefix=$PWD=goaldesk" MACOSX_DEPLOYMENT_TARGET=14.4
HAN=$(sed -n 's/^version = "\(.*\)"$/\1/p' Cargo.toml | head -1)
cargo build --release ${OFFLINE:+--offline}
D=dekita/GoalDesk.app
if [ -e "$D" ]; then
  mkdir -p dekita/_mae
  mv "$D" "dekita/_mae/GoalDesk_$(date +%y%m%d%H%M%S).app"
fi
A=$D/Contents
mkdir -p "$A/MacOS" "$A/Resources"
cp target/release/GoalDesk "$A/MacOS/GoalDesk"
if [ -n "${URL:-}" ]; then
  printf '{"url": "%s"}\n' "$URL" >"$A/Resources/settei.json"
  NA=utsusu
else
  (cd accounts && cargo build --release ${OFFLINE:+--offline})
  cp accounts/target/release/goaldesk-accounts "$A/MacOS/goaldesk-accounts"
  cp LICENSE "$A/Resources/LICENSE.txt"
  cp accounts/LICENSE "$A/Resources/LICENSE-accounts.txt"
  python3 scripts/raisensu.py "$A/Resources/LICENSE-buhin.txt" ${OFFLINE:+--offline}
  cp -R server "$A/Resources/server"
  if [ ! -x dekita/mac/python/bin/python3.12 ]; then
    # shellcheck disable=SC2086
    "${PYTHON:?Python 3.12 の場所を PYTHON に書く}" -X utf8 scripts/python_kumu.py dekita/mac/python ${SITE:+--site $SITE}
  fi
  cp -R dekita/mac/python "$A/Resources/python"
  NA=mac
fi
I=$(mktemp -d)/GoalDesk.iconset
mkdir "$I"
for n in 16 32 128 256 512; do
  m=icon/GoalDesk_1024.png
  [ "$n" -le 32 ] && m=icon/GoalDesk_small_512.png
  sips -z "$n" "$n" "$m" --out "$I/icon_${n}x${n}.png" >/dev/null
  sips -z $((n * 2)) $((n * 2)) "$m" --out "$I/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$I" -o "$A/Resources/GoalDesk.icns"
cat >"$A/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>io.github.miyafcos.goaldesk</string>
  <key>CFBundleName</key><string>GoalDesk</string>
  <key>CFBundleExecutable</key><string>GoalDesk</string>
  <key>CFBundleIconFile</key><string>GoalDesk</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$HAN</string>
  <key>CFBundleVersion</key><string>$HAN</string>
  <key>CFBundleDevelopmentRegion</key><string>ja</string>
  <key>CFBundleLocalizations</key><array><string>ja</string></array>
  <key>LSMinimumSystemVersion</key><string>14.4</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
P
NOKORI=$(grep -rlF "$HOME" "$D" || true)
if [ -n "$NOKORI" ]; then
  printf 'ビルドした人のフォルダ名が残っている\n%s\n' "$NOKORI" >&2
  exit 1
fi
[ -e "$A/MacOS/goaldesk-accounts" ] && codesign --force -s - "$A/MacOS/goaldesk-accounts"
codesign --force -s - "$D"
codesign --verify --strict "$D"
ditto -c -k --keepParent "$D" "dekita/GoalDesk-$HAN-$NA.zip"
echo "できた $PWD/$D  $PWD/dekita/GoalDesk-$HAN-$NA.zip  $(du -sm "$D" | cut -f1) MB"
