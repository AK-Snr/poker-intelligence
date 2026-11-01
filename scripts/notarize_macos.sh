#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
: "${POKER_CODESIGN_IDENTITY:?Set a Developer ID Application signing identity}"
: "${POKER_NOTARY_PROFILE:?Set the existing notarytool keychain profile name}"
case "$POKER_CODESIGN_IDENTITY" in
  'Developer ID Application:'*) ;;
  *) echo 'Notarized distribution requires a Developer ID Application identity.'; exit 1 ;;
esac
app='build/macos/Poker Intelligence.app'
codesign --force --deep --options runtime --timestamp --sign "$POKER_CODESIGN_IDENTITY" "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --sequesterRsrc --keepParent "$app" build/macos/Poker-Intelligence-notary.zip
xcrun notarytool submit build/macos/Poker-Intelligence-notary.zip --keychain-profile "$POKER_NOTARY_PROFILE" --wait
xcrun stapler staple "$app"
xcrun stapler validate "$app"
hdiutil create -volname 'Poker Intelligence' -srcfolder "$app" -ov -format UDZO build/macos/Poker-Intelligence-arm64.dmg
printf 'Signed, notarized and stapled app and disk image are ready.\n'
