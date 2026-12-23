#!/bin/bash
# Look inside the app on the real iPhone: phone/probe.sh [seconds] [talk]. "talk" opens the microphone by itself.
# Prints what the microphone, the line to the Pi and the screen do. Afterwards run install.sh for the normal app.
set -euo pipefail
cd "$(dirname "$0")"
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
built=$HOME/Library/Caches/Cauta/probe app=$HOME/Library/Caches/Cauta/probe/Build/Products/Release-iphoneos/Cauta.app
xcodebuild -project Cauta.xcodeproj -scheme Cauta -configuration Release -destination generic/platform=iOS -derivedDataPath "$built" -allowProvisioningUpdates SWIFT_ACTIVE_COMPILATION_CONDITIONS=PROBE -quiet build 2>&1 | grep "error:" | grep -v "exit code 0" || true
phone=$(xcrun devicectl list devices 2>/dev/null | grep -v simulated | grep -oE '[0-9A-F]{8}-[0-9A-F]{16}' | head -1)
xcrun devicectl device install app --device "$phone" "$app" >/dev/null
environment='{}'; [ "${2:-}" = talk ] && environment='{"TALK":"1"}'
xcrun devicectl device process launch --device "$phone" --terminate-existing --environment-variables "$environment" --console com.cautalabs.cauta & run=$!
sleep "${1:-25}"; kill "$run" 2>/dev/null || true
