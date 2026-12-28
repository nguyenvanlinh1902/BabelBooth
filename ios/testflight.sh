#!/bin/bash
# Đóng gói app iPhone rồi gửi lên TestFlight. GitHub chạy file này (.github/workflows/testflight.yml).
# Thiếu khoá Apple thì chỉ đóng gói thử, không gửi.
set -euo pipefail
cd "$(dirname "$0")"
out=build/testflight
archive=$out/BabelBooth.xcarchive
rm -rf "$out"; mkdir -p "$out"

# Chưa ký ở bước này: Apple ký lúc export, nên không cần chứng chỉ dev hay iPhone đã đăng ký.
xcodebuild archive -project BabelBooth.xcodeproj -scheme BabelBooth -configuration Release -destination "generic/platform=iOS" \
  -archivePath "$archive" CURRENT_PROJECT_VERSION="${BUILD_NUMBER:-1}" CODE_SIGNING_ALLOWED=NO | grep -E "error|warning: [^M]|ARCHIVE"

app=$archive/Products/Applications/BabelBooth.app
for file in PrivacyInfo.xcprivacy models/vi/encoder.onnx languages.json; do
  [[ -e $app/$file || -e $app/$(basename "$file") ]] || { echo "::error::$file is missing from the app"; exit 1; }
done
for key in CFBundleShortVersionString CFBundleVersion MinimumOSVersion DTSDKName ITSAppUsesNonExemptEncryption; do
  echo "$key: $(plutil -extract $key raw "$app/Info.plist")"
done
du -sh "$app"

if [[ -z ${ASC_KEY_P8:-} || -z ${ASC_KEY_ID:-} || -z ${ASC_ISSUER_ID:-} || -z ${APPLE_TEAM_ID:-} ]]; then
  echo "::notice::Packaged without errors. Not sent to TestFlight: the Apple keys are not set (see docs/testflight.md)."
  exit 0
fi

# altool tự tìm khoá trong thư mục này.
keys=$HOME/.appstoreconnect/private_keys
key=$keys/AuthKey_$ASC_KEY_ID.p8
mkdir -p "$keys"; trap 'rm -f "$key"' EXIT
(umask 077; printf '%s\n' "$ASC_KEY_P8" > "$key")

cat > "$out/export.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>method</key><string>app-store-connect</string>
  <key>destination</key><string>export</string>
  <key>signingStyle</key><string>automatic</string>
  <key>teamID</key><string>$APPLE_TEAM_ID</string>
  <key>manageAppVersionAndBuildNumber</key><false/>
</dict></plist>
PLIST
xcodebuild -exportArchive -archivePath "$archive" -exportPath "$out" -exportOptionsPlist "$out/export.plist" \
  -allowProvisioningUpdates -authenticationKeyPath "$key" -authenticationKeyID "$ASC_KEY_ID" -authenticationKeyIssuerID "$ASC_ISSUER_ID"
xcrun altool --upload-app --type ios --file "$out/BabelBooth.ipa" --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
echo "::notice::Sent build ${BUILD_NUMBER:-1} to TestFlight. Apple usually needs a while to process it."
