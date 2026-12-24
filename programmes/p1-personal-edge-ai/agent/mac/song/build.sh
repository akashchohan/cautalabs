#!/usr/bin/env bash
# Build "Cauta Song", the small app that gives Cauta's ears the sound of the music on this Mac (song.swift).
# macOS forgets the permission when the app changes, so it is built only when its source is new.
set -euo pipefail
cd "$(dirname "$0")"
app="/Applications/Cauta Song.app"
now=$(shasum < song.swift | cut -d' ' -f1)
if [ "$(cat "$app/Contents/Resources/source" 2>/dev/null)" = "$now" ]; then echo "Cauta Song is up to date."; exit; fi
new=$(mktemp -d)
trap 'rm -rf "$new"' EXIT
mkdir -p "$new/Contents/MacOS" "$new/Contents/Resources"
# Without a target the compiler may build for a newer macOS than this one, and macOS then hides the app.
swiftc -O -swift-version 5 -target "$(uname -m)-apple-macosx15.0" -o "$new/Contents/MacOS/CautaSong" song.swift
echo "$now" > "$new/Contents/Resources/source"
cat > "$new/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.cauta.song</string>
  <key>CFBundleName</key><string>Cauta Song</string>
  <key>CFBundleExecutable</key><string>CautaSong</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSUIElement</key><true/>
  <key>NSAudioCaptureUsageDescription</key><string>So Cauta can hear you while music plays: it takes the song out of its microphone. Nothing is recorded.</string>
</dict></plist>
PLIST
chmod 755 "$new"
codesign --force --sign - --identifier com.cauta.song "$new"
mkdir -p "$app"
rsync -a --delete "$new/" "$app/"
# Without this, System Settings does not know the app and cannot list it.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app"
# Forget what was said about the version before: it no longer fits, and would hide the new question.
tccutil reset AudioCapture com.cauta.song > /dev/null 2>&1 || true
echo "Built $app. macOS asks once, the first time that music plays."
