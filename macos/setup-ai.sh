#!/bin/bash
# Cài bộ nghe tiếng Anh (Parakeet v3, CC-BY-4.0), tiếng Việt (Zipformer, Apache 2.0),
# bộ dịch Anh ↔ Việt (Firefox Translations, MPL 2.0), giọng Việt (VieNeu-TTS v3 Turbo, Apache 2.0),
# giọng Anh (Phonon, Apache 2.0) và bộ lọc tạp âm (DPDFNet, Apache 2.0).
# Miễn phí, chạy offline trên máy. Chỉ cần chạy một lần.
# Gỡ: xoá thư mục "~/Library/Application Support/BabelBooth/voice".
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is required: brew install uv"; exit 1; }

DEST="$HOME/Library/Application Support/BabelBooth/voice"
mkdir -p "$DEST"
[[ -x "$DEST/.venv/bin/python" ]] || uv venv -q --python 3.12 "$DEST/.venv"
uv pip install -q --python "$DEST/.venv/bin/python" --overrides ../core/unused.txt "vieneu==3.9.1" "ctranslate2==4.9.4" \
    "faster-whisper==1.2.1" "parakeet-mlx==0.8.2" "mlx==0.33.0" "ptts==0.10.1" "sherpa-onnx==2.0.4" "onnx-asr==0.13.0" "fxtranslate==0.5.0" "certifi==2026.11.20"

echo "Downloading models (about 4 GB, first time only)…"
HF_HOME="$DEST/models" HF_HUB_DISABLE_TELEMETRY=1 "$DEST/.venv/bin/python" -I ../core/ai_helper.py --download
echo "Done. Reopen BabelBooth."
