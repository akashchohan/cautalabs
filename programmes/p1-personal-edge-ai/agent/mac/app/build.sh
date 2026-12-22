#!/usr/bin/env bash
# Build Cauta.app and pack it into dist/Cauta.dmg. Nothing is installed: you drag the app into Applications yourself.
#   ./build.sh          the app and the .dmg
#   ./build.sh app      only the app
set -euo pipefail
cd "$(dirname "$0")"
agent="$(cd ../.. && pwd)"
dist="$agent/dist"
version="$(date +%Y.%m.%d)"
new="$(mktemp -d)"
trap 'rm -rf "$new"' EXIT
app="$new/Cauta.app"
inside="$app/Contents/Resources/cauta"
mkdir -p "$app/Contents/MacOS" "$inside/mac" "$inside/jetson" "$inside/bin" "$dist"

swiftc -O -swift-version 5 -parse-as-library -target "$(uname -m)-apple-macosx15.0" -o "$app/Contents/MacOS/Cauta" ./*.swift

# The programs it runs. No keys, no passwords, no recordings: only code and the sounds.
rsync -a --exclude __pycache__ --include '*.py' --include '*.sh' --include pyproject.toml --include uv.lock --include 'sounds/' --include 'sounds/**' --exclude '*' "$agent/mac/" "$inside/mac/"
rsync -a "$agent/jetson/ears.py" "$agent/jetson/get-models.sh" "$inside/jetson/"
cp -L "$(command -v uv)" "$inside/bin/uv"
# Cauta Hands is copied as it is. A new build would lose the two permissions you gave it.
ditto "/Applications/Cauta Hands.app" "$inside/Cauta Hands.app"
cp "$HOME/Library/Application Support/Cauta/pointer" "$inside/pointer"

icons="$new/Cauta.iconset"
mkdir "$icons"
for size in 16 32 128 256 512; do
  sips -z $size $size "$agent/core/web/icon.png" --out "$icons/icon_${size}x${size}.png" > /dev/null
  [ $size -lt 512 ] && sips -z $((size * 2)) $((size * 2)) "$agent/core/web/icon.png" --out "$icons/icon_${size}x${size}@2x.png" > /dev/null
done
iconutil -c icns "$icons" -o "$app/Contents/Resources/Cauta.icns"

cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.cauta.app</string>
  <key>CFBundleName</key><string>Cauta</string>
  <key>CFBundleDisplayName</key><string>Cauta</string>
  <key>CFBundleExecutable</key><string>Cauta</string>
  <key>CFBundleIconFile</key><string>Cauta</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$(date +%Y%m%d%H%M)</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSMultipleInstancesProhibited</key><true/>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSMicrophoneUsageDescription</key><string>So Cauta hears you. Your voice is turned into text on this Mac.</string>
  <key>NSAppleEventsUsageDescription</key><string>So Cauta can open, switch and close tabs and windows when you ask.</string>
</dict></plist>
PLIST
plutil -lint -s "$app/Contents/Info.plist"
codesign --force --sign - --identifier com.cauta.app "$app"
codesign --verify --strict "$app"

rm -rf "$dist/Cauta.app"
ditto "$app" "$dist/Cauta.app"
echo "Built dist/Cauta.app ($(du -sh "$dist/Cauta.app" | cut -f1 | tr -d ' '))"
[ "${1:-}" = app ] && exit

stage="$new/stage"
mkdir "$stage"
ditto "$app" "$stage/Cauta.app"
ln -s /Applications "$stage/Applications"
rm -f "$dist/Cauta.dmg"
hdiutil create -quiet -volname Cauta -srcfolder "$stage" -format ULFO "$dist/Cauta.dmg"
hdiutil verify -quiet "$dist/Cauta.dmg"
echo "Built dist/Cauta.dmg ($(du -sh "$dist/Cauta.dmg" | cut -f1 | tr -d ' '))"
