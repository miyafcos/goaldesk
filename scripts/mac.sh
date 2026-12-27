#!/bin/bash
# Mac 版をビルドして、dist/GoalDesk.app を作る。Apple Silicon 用。
#   scripts/mac.sh                              この Mac の GoalDesk を映す
#   URL=https://…:8447/ scripts/mac.sh          ほかの PC の GoalDesk を映す (アドレスを .app に入れる)
set -euo pipefail
cd "$(dirname "$0")/.."
cargo build --release ${OFFLINE:+--offline}
A=dist/GoalDesk.app/Contents
mkdir -p "$A/MacOS" "$A/Resources"
cp target/release/GoalDesk "$A/MacOS/GoalDesk"
I=$(mktemp -d)/GoalDesk.iconset
mkdir "$I"
for n in 16 32 128 256 512; do
  m=icon/GoalDesk_1024.png
  [ "$n" -le 32 ] && m=icon/GoalDesk_small_512.png
  sips -z "$n" "$n" "$m" --out "$I/icon_${n}x${n}.png" >/dev/null
  sips -z $((n * 2)) $((n * 2)) "$m" --out "$I/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$I" -o "$A/Resources/GoalDesk.icns"
if [ -n "${URL:-}" ]; then
  printf '{"url": "%s"}\n' "$URL" >"$A/Resources/settei.json"
fi
cat >"$A/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>local.goaldesk</string>
  <key>CFBundleName</key><string>GoalDesk</string>
  <key>CFBundleExecutable</key><string>GoalDesk</string>
  <key>CFBundleIconFile</key><string>GoalDesk</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>CFBundleDevelopmentRegion</key><string>ja</string>
  <key>CFBundleLocalizations</key><array><string>ja</string></array>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
P
codesign --force -s - dist/GoalDesk.app
echo "できた $PWD/dist/GoalDesk.app"
