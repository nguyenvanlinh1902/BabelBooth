#!/bin/bash
# Tải bộ nghe tiếng Việt (77 MB, Apache 2.0) và chép danh mục gói vào ios/models, để Xcode đóng vào app. Chạy một lần trước khi build.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p models/vi
source=https://huggingface.co/csukuangfj/sherpa-onnx-zipformer-vi-int8-2025-04-20/resolve/b2745a435379992ad3f299635468db0c34918e1e
while read -r sum name file; do
  [[ -f models/vi/$name ]] && echo "$sum  models/vi/$name" | shasum -a 256 -c --status && continue
  echo "Downloading ${name}…"
  curl -fL --retry 3 -sS -o "models/vi/$name.partial" "$source/$file"
  echo "$sum  models/vi/$name.partial" | shasum -a 256 -c --status || { echo "$name: wrong checksum"; exit 1; }
  mv "models/vi/$name.partial" "models/vi/$name"
done <<'FILES'
b3abdef7a660fea7faf5e076b3c7613b0fc98406707103784d018189bb522124 encoder.onnx encoder-epoch-12-avg-8.int8.onnx
d1d27cca84c824a8acf5ce6edf0f2c0880cfe295d2e69b95134de1707e1d9998 decoder.onnx decoder-epoch-12-avg-8.onnx
38ec49e1c18e4feb0cad4de13e25c83a866cf56f4a66f22e8ff579d591a69a46 joiner.onnx joiner-epoch-12-avg-8.int8.onnx
f536d03c2e95ebd2930cf0abec88e823bd17d3c1933da7ae6a82db3b80605e15 tokens.txt tokens.txt
FILES
echo "Done. Open BabelBooth.xcodeproj."
