#!/bin/bash
# Chụp ảnh cho App Store bằng máy ảo: hai cỡ iPhone, tiếng Anh và tiếng Việt. Ảnh nằm ở ios/build/screenshots.
set -euo pipefail
cd "$(dirname "$0")"
xcodebuild -project BabelBooth.xcodeproj -scheme BabelBooth -configuration Debug -destination "generic/platform=iOS Simulator" -derivedDataPath build \
  ONLY_ACTIVE_ARCH=NO ARCHS="$(uname -m)" CODE_SIGNING_ALLOWED=NO build | grep -E "error|warning: [^M]|BUILD"
app=build/Build/Products/Debug-iphonesimulator/BabelBooth.app
for size in "Pro" "Pro Max"; do
  phone=$(xcrun simctl list devices available -j | jq -r --arg size "$size" '[.devices | to_entries[] | select(.key | contains("iOS-26")) | .value[] | select(.name | test("^iPhone 17 " + $size + "$"))][0].udid')
  xcrun simctl boot "$phone"; xcrun simctl bootstatus "$phone" -b | tail -1
  xcrun simctl status_bar "$phone" override --time 9:41 --batteryState charged --batteryLevel 100 --cellularBars 4 --wifiBars 3
  xcrun simctl install "$phone" "$app"
  for lang in vi en; do
    folder="build/screenshots/$lang/iPhone 17 $size"; mkdir -p "$folder"
    for screen in talk listen transcripts languages; do
      xcrun simctl launch --terminate-running-process "$phone" com.linhnv.babelbooth -interface $lang -screen $screen
      sleep "${WAIT:-12}"
      xcrun simctl io "$phone" screenshot "$folder/$screen.png"
    done
  done
  xcrun simctl shutdown "$phone"
done
