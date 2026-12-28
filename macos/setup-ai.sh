#!/bin/bash
# Chỉ dành cho người tự build từ mã nguồn: tạo môi trường Python cho app ở "~/Library/Application Support/BabelBooth/voice".
# File .dmg đã có sẵn phần này. Model của từng tiếng do app tự tải.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is required: brew install uv"; exit 1; }

DEST="$HOME/Library/Application Support/BabelBooth/voice"
mkdir -p "$DEST"
[[ -x "$DEST/.venv/bin/python" ]] || uv venv -q --python 3.12 "$DEST/.venv"
uv pip install -q --python "$DEST/.venv/bin/python" --overrides ../core/unused.txt -r requirements.txt
echo "Done. Reopen BabelBooth and choose your languages."
