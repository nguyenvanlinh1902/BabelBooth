# Model dấu câu tiếng Việt

Bộ nghe tiếng Việt viết ra chữ trơn. Model này thêm dấu phẩy, chấm, hỏi và chữ hoa. File dùng trong app là `core/vi_punctuation.bin` (3 MB), chạy bằng `core/punctuate.py` trên máy tính và `ios/BabelBooth/Punctuator.swift` trên iPhone.

Cấu tạo: bảng 16.000 từ và 6 lớp tích chập, 2,8 triệu tham số, nén int8.

## Train lại

Cần máy Mac chip Apple, `pip install mlx numpy`, khoảng 20 phút.

```bash
cd training/punctuation && mkdir data
curl -o data/sub.gz  https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/mono/vi.txt.gz
curl -o data/wiki.gz https://object.pouta.csc.fi/OPUS-wikimedia/v20230407/mono/vi.txt.gz
python prep.py && python train.py 6000
python export.py net.safetensors ../../core/vi_punctuation.bin
```

## Dữ liệu

- OpenSubtitles v2018 (từ http://www.opensubtitles.org/), 4,7 triệu câu
- Wikimedia v20230407, 0,5 triệu câu

Cả hai lấy qua [OPUS](https://opus.nlpl.eu) (J. Tiedemann, 2012, *Parallel Data, Tools and Interfaces in OPUS*). Repo không chứa dữ liệu này. Phụ đề phim có thể còn bản quyền của người dịch; ai cần nguồn chắc chắn hơn thì train lại chỉ với Wikimedia.
