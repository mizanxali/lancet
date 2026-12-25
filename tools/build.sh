#!/bin/sh
# Builds the command as build/lancet and the app as build/Lancet.app.
set -eu
cd "$(dirname "$0")/.."
app=build/Lancet.app/Contents
mkdir -p "$app/MacOS"

blood build lancet.main -o build/lancet
blood build gui.main -o "$app/MacOS/Lancet"

cat > "$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Lancet</string>
  <key>CFBundleDisplayName</key><string>Lancet</string>
  <key>CFBundleIdentifier</key><string>local.lancet</string>
  <key>CFBundleExecutable</key><string>Lancet</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST

# Signed for this Mac only, under a fixed name, so the Keychain can tell what is asking.
codesign --force --sign - --identifier local.lancet build/Lancet.app
codesign --force --sign - --identifier local.lancet build/lancet
echo "built build/lancet and build/Lancet.app"
