# Thêm hoặc sửa một ngôn ngữ

Mọi thứ về ngôn ngữ nằm trong [`core/languages.json`](../core/languages.json). App macOS, app Windows và lõi AI đều đọc từ đó, nên thêm một tiếng dùng model đã hỗ trợ **không cần sửa code**. Cấu trúc được mô tả và kiểm tra bằng [`core/languages.schema.json`](../core/languages.schema.json); VS Code tự gợi ý theo file này.

## Cấu trúc

Hai tiếng bất kỳ ghép được thành cặp, vì mọi tiếng đều dịch qua tiếng Anh.

- `languages`: các tiếng chọn được, theo đúng thứ tự trong menu.
- `components`: các gói tải về, kèm địa chỉ, cỡ file và sha256. Nhiều tiếng dùng chung một gói được: khi gỡ, gói chỉ bị xoá nếu không còn tiếng nào cần.
- `families`: các tiếng mà model nhận ngôn ngữ hay lẫn với nhau.

```json
"th": {
  "name": {"en": "Thai", "vi": "Tiếng Thái"},
  "spaces": false,
  "speech": {"engine": "zipformer", "component": "thai", "vietnamese_threshold": 0.4},
  "translation": {"engine": "firefox", "component": "th"},
  "voice": {"engine": "makham"}
}
```

| Trường | Ý nghĩa |
|---|---|
| `spaces` | `false` nếu chữ viết liền không có khoảng trắng. Mặc định `true` |
| `experimental` | `true` thì app ghi "thử nghiệm" cạnh tên |
| `speech.engine` | `parakeet` (các tiếng châu Âu, dùng chung một model), `sensevoice`, `zipformer` |
| `speech.vietnamese_threshold` | Khi ghép với tiếng Việt: Whisper cho tiếng Việt từ mức này thì coi là tiếng Việt. Không dùng với `parakeet` |
| `translation` | Gói dịch hai chiều với tiếng Anh |
| `voice` | `supertonic` (tiếng Anh: `phonon`, tiếng Việt: `vieneu`, tiếng Trung: `melo`, tiếng Thái: `makham`), hoặc `null`: macOS dùng giọng của hệ thống, Windows chỉ hiện chữ |

## Các bước

1. Đóng gói model dịch của Firefox thành `<mã>.tar.xz`, bên trong có `to-en/` và `from-en/`, mỗi thư mục gồm `model` và `vocab` (hoặc `srcvocab` và `trgvocab`). Đăng lên một GitHub Release.
2. Thêm gói vào `components` với cỡ file và sha256 (`shasum -a 256 <file>`).
3. Thêm tiếng vào `languages`.
4. Chạy `python tests/test_languages.py` (cần `jsonschema` và `certifi`).
5. Với tiếng dùng `parakeet`, thêm các từ hay gặp vào `core/which.py` để app phân biệt được với các tiếng châu Âu khác.
6. Nghe thử vài câu thật xen với tiếng Anh trước khi phát hành. Nghe sai từ khoảng một phần ba số từ thì đặt `experimental`.

Chỉ khi dùng một loại model mới thì mới phải sửa code: thêm nó vào `core/speech.py` hoặc `core/ai_helper.py` và vào danh sách `engine` trong schema.
