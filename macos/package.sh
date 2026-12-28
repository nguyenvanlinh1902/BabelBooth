#!/bin/bash
# Đóng gói build/BabelBooth.dmg: app kèm sẵn Python và thư viện, người dùng chỉ kéo vào Applications.
# Model của từng tiếng do app tự tải ở lần mở đầu. Cần uv.
set -euo pipefail
cd "$(dirname "$0")"
./build.sh
APP="build/BabelBooth.app"
PYTHON="$APP/Contents/Resources/python"
uv run -q --no-project --python 3.12 ../packaging/bundle_python.py "$PYTHON" requirements.txt
cp ../LICENSE ../docs/licences-desktop.md ../packaging/GPL-3.0.txt "$APP/Contents/Resources/"

# Chưa có Developer ID nên ký tạm; macOS chip Apple không chạy file không có chữ ký.
find "$PYTHON" -type f \( -name "*.so" -o -name "*.dylib" -o -path "*/bin/python3*" \) -print0 | xargs -0 codesign --force --sign - 2>/dev/null
codesign --force --sign - -r='designated => identifier "com.linhnv.tatv"' "$APP"
codesign --verify --deep --strict "$APP"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -cR "$APP" "$STAGE/" 2>/dev/null || cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f build/BabelBooth.dmg
hdiutil create -quiet -volname BabelBooth -srcfolder "$STAGE" -format ULMO build/BabelBooth.dmg
du -h build/BabelBooth.dmg
