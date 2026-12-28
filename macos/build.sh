#!/bin/bash
# Build Hearover.app vào thư mục build/. Chỉ cần Command Line Tools, không cần Xcode.
# Gọi swiftc trực tiếp vì SwiftPM của Command Line Tools trên máy này không link được manifest.
set -euo pipefail
cd "$(dirname "$0")"

APP="build/Hearover.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"

# Command Line Tools cũ để sót module.modulemap trùng với bridging.modulemap ("redefinition of
# module 'SwiftBridging'"). Che file thừa bằng overlay để khỏi phải sudo xoá.
FLAGS=()
SWIFT_INC="/Library/Developer/CommandLineTools/usr/include/swift"
if [[ -f "$SWIFT_INC/module.modulemap" && -f "$SWIFT_INC/bridging.modulemap" ]]; then
    : > build/empty.modulemap
    cat > build/vfs.yaml <<YAML
{ "version": 0, "case-sensitive": "false", "roots": [
  { "type": "directory", "name": "$SWIFT_INC",
    "contents": [ { "type": "file", "name": "module.modulemap", "external-contents": "$PWD/build/empty.modulemap" } ] } ] }
YAML
    FLAGS=(-vfsoverlay build/vfs.yaml)
fi

swiftc -O -swift-version 5 -parse-as-library \
    -target arm64-apple-macosx15.0 \
    ${FLAGS[@]+"${FLAGS[@]}"} \
    Sources/*.swift \
    -o "$APP/Contents/MacOS/Hearover"
cp Info.plist "$APP/Contents/Info.plist"
mkdir -p "$APP/Contents/Resources"
cp -R ../core/thai "$APP/Contents/Resources/"
rm -rf "$APP/Contents/Resources/thai/__pycache__"
cp ../core/*.py ../core/languages.json ../core/vi_punctuation.bin "$APP/Contents/Resources/"
cp -R vi.lproj "$APP/Contents/Resources/"
cp ../packaging/icon.icns "$APP/Contents/Resources/"
# Ghim designated requirement theo bundle id để macOS không hỏi lại quyền sau mỗi lần build.
codesign --force --sign - -r='designated => identifier "com.linhnv.tatv"' "$APP"

echo "Done: $APP"
