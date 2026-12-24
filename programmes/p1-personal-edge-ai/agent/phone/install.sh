#!/bin/bash
# Build Cauta and put it on your iPhone, by cable or over the same Wi-Fi. With a free Apple account an installation
# lasts 7 days; run this again before that and nothing on the phone is lost.
# First time: Xcode > Settings > Accounts, your team number in phone/Local.xcconfig, Developer Mode on the iPhone.
set -euo pipefail
cd "$(dirname "$0")"
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
grep -q '^DEVELOPMENT_TEAM *= *[A-Z0-9]' Local.xcconfig 2>/dev/null || { echo "Write your team number into phone/Local.xcconfig: DEVELOPMENT_TEAM = ..."; exit 1; }
list=$(mktemp); built=$HOME/Library/Caches/Cauta/phone
trap 'rm -f "$list"' EXIT
xcrun devicectl list devices --json-output "$list" >/dev/null
phone=$(python3 -c '
import json, sys
found = [d["identifier"] for d in json.load(open(sys.argv[1]))["result"]["devices"]
         if d.get("hardwareProperties", {}).get("deviceType") == "iPhone" and d.get("connectionProperties", {}).get("tunnelState") != "unavailable"]
print(found[0] if found else "")' "$list")
[ -n "$phone" ] || { echo "No iPhone found. Connect it by cable, unlock it and tap Trust."; exit 1; }
echo "1. Building"
xcodebuild -project Cauta.xcodeproj -scheme Cauta -configuration Release -destination generic/platform=iOS -derivedDataPath "$built" -allowProvisioningUpdates -quiet build
echo "2. Installing on the iPhone"
xcrun devicectl device install app --device "$phone" "$built/Build/Products/Release-iphoneos/Cauta.app" >/dev/null
ends=$(security cms -D -i "$built/Build/Products/Release-iphoneos/Cauta.app/embedded.mobileprovision" 2>/dev/null | plutil -extract ExpirationDate raw - || true)
echo "Done. It works until ${ends:-seven days after the last new certificate}."
