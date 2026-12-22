#!/usr/bin/env bash
# Build "Cauta Hands", the small app that sees this Mac's screen and moves the cursor.
# macOS forgets the two permissions when the app changes, so it is built only when its source is new.
set -euo pipefail
cd "$(dirname "$0")"
app="/Applications/Cauta Hands.app"
# The ring beside the cursor is a program of its own: it needs no permission, so it may change at any time.
ring="$HOME/Library/Application Support/Cauta/pointer"
if [ ! -x "$ring" ] || [ pointer.swift -nt "$ring" ]; then
  mkdir -p "$(dirname "$ring")"
  swiftc -O -swift-version 5 -target "$(uname -m)-apple-macosx15.0" -o "$ring" pointer.swift
  echo "Built the ring beside the cursor."
fi
now=$(shasum < hands.swift | cut -d' ' -f1)
if [ "$(cat "$app/Contents/Resources/source" 2>/dev/null)" = "$now" ]; then echo "Cauta Hands is up to date."; exit; fi
new=$(mktemp -d)
trap 'rm -rf "$new"' EXIT
mkdir -p "$new/Contents/MacOS" "$new/Contents/Resources"
# Without a target the compiler may build for a newer macOS than this one, and macOS then hides the app.
swiftc -O -swift-version 5 -target "$(uname -m)-apple-macosx15.0" -o "$new/Contents/MacOS/CautaHands" hands.swift
echo "$now" > "$new/Contents/Resources/source"
cat > "$new/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.cauta.hands</string>
  <key>CFBundleName</key><string>Cauta Hands</string>
  <key>CFBundleExecutable</key><string>CautaHands</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSUIElement</key><true/>
</dict></plist>
PLIST
chmod 755 "$new"
codesign --force --sign - --identifier com.cauta.hands "$new"
mkdir -p "$app"
rsync -a --delete "$new/" "$app/"
# Without this, System Settings does not know the app and cannot list it.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app"
# Forget what was said about the version before: it no longer fits, and would hide the new question.
for permission in Accessibility ScreenCapture; do tccutil reset "$permission" com.cauta.hands > /dev/null 2>&1 || true; done
echo "Built $app. Now switch it on in System Settings, Privacy & Security, under Accessibility and Screen Recording."
