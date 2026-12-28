# BabelBooth

Dịch cabin giữa tiếng Việt và 28 thứ tiếng cho mọi thứ đang phát trên máy tính: mở YouTube, Zoom hay phim, BabelBooth tự hạ nhỏ tiếng gốc, đọc bản dịch đè lên và hiện phụ đề song ngữ ở góc màn hình.

Miễn phí, chạy hoàn toàn trên máy, không cần API key. Âm thanh không gửi đi đâu, thống kê sử dụng của các thư viện đi kèm cũng được tắt. Mạng chỉ cần khi cài đặt và khi tải thêm tiếng mới.

[English](README.md)

## Tình trạng

| | macOS | Windows |
|---|---|---|
| Mức độ | Dùng được hằng ngày | **Thử nghiệm**, mới kiểm tra tự động trên Windows của GitHub với card âm thanh ảo, rất cần người dùng thử |
| Yêu cầu | Chip Apple (M1 trở lên), macOS 15 | 64-bit, Windows 10 bản 2004 trở lên |
| Nghe tiếng của máy | Có | Có |
| Nghe micro | Có | Chưa |
| Chạy model nghe bằng | GPU | CPU |
| RAM | Khoảng 0,6–1,2 GB | Khoảng 0,6–1,5 GB |
| Tải về lần đầu | Khoảng 1,5 GB | Khoảng 2,5 GB |

Máy 8 GB RAM có thể đủ nhưng chưa thử; nên có 16 GB.

## Cài trên macOS

Cần [uv](https://docs.astral.sh/uv/) và Command Line Tools (`xcode-select --install`), không cần Xcode.

```bash
git clone https://github.com/nguyenvanlinh1902/BabelBooth.git
cd BabelBooth
./macos/setup-ai.sh     # tải model, chỉ một lần
./macos/build.sh
open macos/build/BabelBooth.app
```

Lần đầu mở, macOS hỏi quyền ghi âm thanh hệ thống: bấm **Cho phép**.

## Cài trên Windows

1. Tải file zip ở trang [Releases](https://github.com/nguyenvanlinh1902/BabelBooth/releases) và giải nén.
2. Bấm đúp `windows\setup.bat`, đợi tải model.
3. Bấm đúp `windows\BabelBooth.bat`.

File chưa được ký số nên SmartScreen có thể cảnh báo.

## App iPhone (bản thử)

Mở `ios/BabelBooth.xcodeproj` bằng Xcode, chọn tài khoản của bạn ở mục Signing rồi chạy trên máy có iOS 18 trở lên. Hai người nói vào một máy, app dịch và đọc ra loa hoặc tai nghe. Trước khi build, chạy `ios/get-models.sh` một lần. Tiếng Việt nghe ngay trên máy. Anh, Trung, Nhật, Hàn, Thái cũng nghe không cần mạng, sau khi app tự tải gói 120–240 MB qua Wi-Fi. Các tiếng khác thì tiếng nói được gửi tới Apple, trừ khi iOS có sẵn bộ nghe trên máy. Mới thử trên máy ảo, chưa thử trên iPhone thật. Bản TestFlight đang được chuẩn bị ([hướng dẫn](docs/testflight.md)). [Quyền riêng tư](docs/privacy.md) · [Giấy phép](docs/licences-iphone.md)

## Bản ghi

Chữ gốc hiện ngay khi đang nói. Mọi câu đã dịch được lưu trên máy ở mục **Bản ghi**: tìm lại, xuất ra .txt hoặc .srt, hoặc xoá.

## Các thứ tiếng

Bạn chọn một tiếng để dịch qua lại với tiếng Việt (bấm vào "Anh ⇄ Việt" trên khung phụ đề, hoặc trong menu). Muốn có thêm tiếng thì mở **Ngôn ngữ**, mỗi tiếng 25–450 MB, tiếng đầu nặng hơn vì các tiếng sau dùng chung giọng đọc và bộ nghe. Tiếng đã cài dùng không cần mạng, không dùng nữa thì gỡ cho nhẹ máy. Ai đang nói tiếng gì thì app tự nhận.

| Tiếng | Nghe | Đọc thành tiếng |
|---|---|---|
| Anh | Có | Có |
| Pháp, Đức, Tây Ban Nha, Ý, Bồ Đào Nha, Hà Lan, Nga, Ukraina, Ba Lan, Séc, Slovak, Hungary, Romania, Bulgaria, Croatia, Thụy Điển, Đan Mạch, Phần Lan, Estonia | Có | Có |
| Nhật, Hàn | Có | Có |
| Trung (phổ thông), Thái | Có | macOS: giọng của hệ thống. Windows: mới chỉ hiện chữ |
| Hy Lạp, Latvia, Slovenia, Litva | Thử nghiệm: một phần ba tới một nửa số từ nghe sai trong bài thử nhỏ, Litva chưa thử | Thử nghiệm |

Trong bài thử đó, Thụy Điển, Đan Mạch, Estonia, Romania, Hungary nghe sai khoảng một phần tư tới một phần ba số từ; Nga, Đức, Pháp, Tây Ban Nha, Ý, Trung, Thái tốt hơn hẳn (1–11%).

Muốn đóng góp thêm một tiếng cho dự án thì sửa một file JSON: [docs/languages.md](docs/languages.md).

Ngoài tiếng Anh, các tiếng khác đều dịch bắc cầu qua tiếng Anh nên kém hơn dịch thẳng. Câu ngắn khi đi du lịch dịch ổn; câu dài, văn vẻ thì kém hơn, và Nhật, Hàn, Thái yếu hơn các tiếng châu Âu.

## Cách hoạt động

```
Tiếng của máy ──► nghe (Parakeet, SenseVoice…) ──► dịch (Firefox) ──► đọc (VieNeu, Phonon, Supertonic) ──► loa
      │                                             │
      └── hạ nhỏ khi đang đọc                       └──► phụ đề song ngữ
```

- `core/`: phần AI dùng chung, chạy thành tiến trình riêng.
- `macos/`: app SwiftUI, lấy tiếng máy bằng Core Audio process tap.
- `windows/`: app Qt, lấy tiếng máy bằng WASAPI process loopback.

Vì sao làm vậy và còn thiếu gì: [docs/giai-phap.md](docs/giai-phap.md), [docs/kano.md](docs/kano.md).

## Hạn chế đã biết

- Có bộ lọc còi xe và tiếng đường phố, nhưng nhiều người nói cùng lúc thì vẫn hay nghe sai.
- Trễ vài giây so với người nói, vì phải nghe đủ ý mới dịch được.
- Câu tiếng Việt chen từ tiếng Anh ("deploy", "app") hay bị nghe sai.
- Giọng đọc không bắt chước cảm xúc hay giọng của người trong video.

## Giấy phép

Mã nguồn: MIT. Các model được tải riêng từ Hugging Face hoặc [bản phát hành gói ngôn ngữ](https://github.com/nguyenvanlinh1902/BabelBooth/releases/tag/languages-1) của dự án, và có giấy phép riêng:

| Model | Việc | Giấy phép |
|---|---|---|
| [Parakeet TDT-CTC 110M](https://huggingface.co/nvidia/parakeet-tdt_ctc-110m) | Nghe tiếng Anh khi yên tĩnh | CC-BY-4.0 |
| [Parakeet TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | Nghe các tiếng châu Âu, và tiếng Anh khi ồn | CC-BY-4.0 |
| [VieNeu-TTS v3 Turbo](https://github.com/pnnbao97/VieNeu-TTS) | Giọng Việt | Apache-2.0 |
| [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en) | Giọng Anh | Apache-2.0 |
| [Firefox Translations](https://github.com/mozilla/translations) | Dịch | MPL-2.0 |
| [SenseVoice Small](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) của FunASR | Nghe tiếng Trung, Nhật, Hàn | [FunASR Model License](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE) |
| [Zipformer Thai](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/zipformer-transducer-models.html) | Nghe tiếng Thái | Apache-2.0 |
| [Zipformer Việt](https://huggingface.co/zzasdf/viet_iter3_pseudo_label) | Nghe tiếng Việt | Apache-2.0 |
| [Model dấu câu](training/punctuation) | Dấu câu và chữ hoa tiếng Việt, tự train cho app bằng chữ từ [OpenSubtitles](https://www.opensubtitles.org) và Wikimedia, lấy qua [OPUS](https://opus.nlpl.eu) | Code MIT, dữ liệu xem trang của nó |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | Giọng cho các tiếng khác | OpenRAIL |
| [DPDFNet](https://github.com/ceva-ip/DPDFNet) của Ceva | Lọc tạp âm | Apache-2.0 |
| [Whisper tiny](https://huggingface.co/Systran/faster-whisper-tiny) | Nhận ra tiếng thứ ba | MIT |
