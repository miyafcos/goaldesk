#!/bin/bash
# scripts/mac.sh で作った dekita/GoalDesk.app に、Developer ID の署名と Apple の公証を付けて、配る zip を作る。元の .app は変えない。
#   scripts/mac_haifu.sh junbi     コピーを作り、中の実行ファイル全部に hardened runtime を付けて、署名の用意をする
#   scripts/mac_haifu.sh shomei    署名する。Xcode に入れてある Apple ID を使うので、SSH からではなく、ログインした画面の中のターミナルで動かす
#   scripts/mac_haifu.sh koushou   公証に出し、結果を .app に付けて、dekita/haifu/GoalDesk-mac.zip を作る。Apple のサーバーへ .app を送る
#
# 要る物: Xcode、Apple Developer Program。
#   TEAM         チームの ID
#   KAGI KAGI_ID HAKKOU   公証に使う App Store Connect の API キー (.p8 の場所・キーの ID・発行者の ID)
set -euo pipefail
cd "$(dirname "$0")/.."
H=$PWD/dekita/haifu
A=$H/GoalDesk.app
E=$H/export/GoalDesk.app

# .app の中の実行ファイルとライブラリ
macho() { find "$1" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0 | while IFS= read -r -d '' f; do if file -b "$f" | grep -q Mach-O; then printf '%s\n' "$f"; fi; done; }

junbi() {
  : "${TEAM:?チームの ID を TEAM に書く}"
  if [ -e "$H" ]; then mkdir -p dekita/_mae && mv "$H" "dekita/_mae/haifu_$(date +%y%m%d%H%M%S)"; fi
  mkdir -p "$H/GoalDesk.xcarchive/Products/Applications"
  ditto dekita/GoalDesk.app "$A"
  # node (成果物の縮小画像を作る部品) は、動きながら機械語を作るので、その許可が要る
  plutil -create xml1 "$H/node.plist"
  plutil -insert 'com\.apple\.security\.cs\.allow-jit' -bool true "$H/node.plist"
  plutil -insert 'com\.apple\.security\.cs\.allow-unsigned-executable-memory' -bool true "$H/node.plist"
  macho "$A" | while IFS= read -r f; do
    case "$f" in
      */Contents/MacOS/GoalDesk) ;;
      */driver/node) codesign --force --options runtime --entitlements "$H/node.plist" -s - "$f" 2>/dev/null ;;
      *) codesign --force --options runtime -s - "$f" 2>/dev/null ;;
    esac
  done
  codesign --force --options runtime -s - "$A"
  codesign --verify --strict --deep "$A"
  ditto "$A" "$H/GoalDesk.xcarchive/Products/Applications/GoalDesk.app"
  python3 - "$A/Contents/Info.plist" "$H" "$TEAM" <<'PY'
import datetime, plistlib, sys
info, saki, team = sys.argv[1:]
i = plistlib.load(open(info, "rb"))
plistlib.dump({"ApplicationProperties": {"ApplicationPath": "Applications/GoalDesk.app", "Architectures": ["arm64"], "SigningIdentity": "", "Team": team,
                                         **{k: i[k] for k in ("CFBundleIdentifier", "CFBundleShortVersionString", "CFBundleVersion")}},
               "ArchiveVersion": 2, "CreationDate": datetime.datetime.now(), "Name": "GoalDesk", "SchemeName": "GoalDesk"}, open(f"{saki}/GoalDesk.xcarchive/Info.plist", "wb"))
plistlib.dump({"method": "developer-id", "teamID": team, "signingStyle": "automatic", "destination": "export"}, open(f"{saki}/export.plist", "wb"))
PY
  echo "用意できた。実行ファイル $(macho "$A" | wc -l | tr -d ' ') 個"
}

shomei() {
  xcodebuild -exportArchive -archivePath "$H/GoalDesk.xcarchive" -exportPath "$H/export" -exportOptionsPlist "$H/export.plist" -allowProvisioningUpdates
}

# 中の全部に、Developer ID の署名と hardened runtime が付いているか。1 つでも欠けると、公証に落ちる
shiraberu() {
  local n=0 dame=0 d
  while IFS= read -r f; do
    d=$(codesign -dvv "$f" 2>&1)
    n=$((n + 1))
    if ! grep -q '^Authority=Developer ID Application' <<<"$d" || ! grep -q 'flags=0x[0-9a-f]*(.*runtime' <<<"$d" || ! grep -q '^Timestamp=' <<<"$d"; then
      dame=$((dame + 1))
      echo "署名が足りない: ${f#"$E"/Contents/}"
    fi
  done < <(macho "$E")
  echo "実行ファイル $n 個・署名が足りない物 $dame 個"
  [ "$n" -gt 0 ] && [ "$dame" = 0 ]
  codesign --verify --strict --deep "$E"
}

koushou() {
  shiraberu
  ditto -c -k --keepParent "$E" "$H/koushou.zip"
  xcrun notarytool submit "$H/koushou.zip" --key "${KAGI:?}" --key-id "${KAGI_ID:?}" --issuer "${HAKKOU:?}" --wait --timeout 30m --output-format json >"$H/koushou.json"
  python3 -c 'import json, sys; r = json.load(open(sys.argv[1])); print("公証:", r.get("status"), r.get("id")); sys.exit(r.get("status") != "Accepted")' "$H/koushou.json"
  xcrun stapler staple -q "$E"
  xcrun stapler validate -q "$E"
  spctl --assess --type execute -vv "$E"
  ditto -c -k --keepParent "$E" "$H/GoalDesk-mac.zip"
  shasum -a 256 "$H/GoalDesk-mac.zip"
}

case "${1:-}" in
  junbi | shomei | shiraberu | koushou) "$1" ;;
  *) sed -n '2,5p' "$0" >&2; exit 2 ;;
esac
