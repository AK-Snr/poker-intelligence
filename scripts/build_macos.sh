#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
uv sync --frozen --group packaging
npm --prefix frontend run build
uv run --frozen --group packaging pyinstaller --noconfirm --clean --onedir --name PokerServer --distpath build/macos/server --workpath build/macos/work --specpath build/macos --paths . --add-data "$(pwd)/frontend/dist:frontend/dist" --collect-all pokerkit --collect-all treys --add-data "$(pwd)/artifacts/reports:research/reports" --add-data "$(pwd)/artifacts/models/holdem-cfr.json:research/models" --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.protocols.websockets.auto --hidden-import uvicorn.lifespan.on packaging/server.py > /tmp/poker-pyinstaller.log 2>&1
app='build/macos/Poker Intelligence.app'
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
rm -rf "$app/Contents/Resources/PokerServer"
cp -R build/macos/server/PokerServer "$app/Contents/Resources/"
swiftc -parse-as-library -swift-version 5 -target arm64-apple-macos14.0 -O -framework SwiftUI -framework WebKit packaging/macos/PokerIntelligence.swift -o "$app/Contents/MacOS/PokerIntelligence"
swift packaging/macos/Icon.swift build/macos/Poker.iconset
iconutil -c icns build/macos/Poker.iconset -o "$app/Contents/Resources/Poker.icns"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict><key>CFBundleIconFile</key><string>Poker.icns</string><key>CFBundleExecutable</key><string>PokerIntelligence</string><key>CFBundleIdentifier</key><string>local.pokerintelligence.desk</string><key>CFBundleName</key><string>Poker Intelligence</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>0.3.0</string><key>CFBundleVersion</key><string>3</string><key>LSMinimumSystemVersion</key><string>14.0</string><key>NSHighResolutionCapable</key><true/><key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict></dict></plist>
PLIST
codesign --force --deep --sign - "$app" > /tmp/poker-codesign.log 2>&1
codesign --verify --deep --strict "$app"
hdiutil create -volname 'Poker Intelligence' -srcfolder "$app" -ov -format UDZO 'build/macos/Poker-Intelligence-arm64.dmg' > /tmp/poker-dmg.log 2>&1
printf 'Built %s\n' "$app"
