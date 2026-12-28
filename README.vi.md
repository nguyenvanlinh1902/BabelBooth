# Hearover

Dịch cabin 29 thứ tiếng, ghép cặp tuỳ ý, cho mọi thứ đang phát trên máy tính: mở YouTube, Zoom hay phim, Hearover tự hạ nhỏ tiếng gốc, đọc bản dịch đè lên và hiện phụ đề song ngữ ở góc màn hình.

Miễn phí, chạy hoàn toàn trên máy, không cần API key. Âm thanh không gửi đi đâu, thống kê sử dụng của các thư viện đi kèm cũng được tắt. Mạng chỉ cần khi tải tiếng.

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
| Tải về lần đầu | App khoảng 0,15 GB, rồi 0,9–1 GB cho tiếng Anh với tiếng Việt hoặc Tây Ban Nha | App, rồi khoảng 1,6 GB cho tiếng Việt và Anh |

Máy 8 GB RAM có thể đủ nhưng chưa thử; nên có 16 GB.

## Cài đặt

Tải ở trang [Releases](https://github.com/nguyenvanlinh1902/Hearover/releases), không phải cài thêm gì khác.

- **Windows:** mở `Hearover-setup.exe`. Máy tự cài rồi mở app luôn, không hỏi gì.
- **Mac:** mở `Hearover.dmg`, kéo app vào Applications rồi mở. Khi macOS hỏi quyền ghi âm thanh hệ thống, bấm **Cho phép**.

Lần đầu mở, chọn tiếng của bạn và tiếng cần dịch, rồi bấm **Tải rồi dùng luôn**.

Bộ cài chưa được ký số nên hệ thống cảnh báo một lần. Trên Windows bấm **More info → Run anyway**. Trên Mac vào **Cài đặt hệ thống → Quyền riêng tư & Bảo mật**, bấm **Vẫn mở**.

Muốn tự build thì cần [uv](https://docs.astral.sh/uv/). Trên Mac có Command Line Tools: chạy `./macos/setup-ai.sh` một lần rồi `./macos/build.sh`; `./macos/package.sh` tạo file .dmg. Trên Windows, `packaging/windows.ps1` tạo bộ cài.

## App iPhone (bản thử)

Mở `ios/Hearover.xcodeproj` bằng Xcode, chọn tài khoản của bạn ở mục Signing rồi chạy trên máy có iOS 18 trở lên. Hai người nói vào một máy, app dịch và đọc ra loa hoặc tai nghe. Trước khi build, chạy `ios/get-models.sh` một lần. Tiếng Việt nghe ngay trên máy. Anh, Trung, Nhật, Hàn, Thái cũng nghe không cần mạng, sau khi app tự tải gói 120–240 MB qua Wi-Fi. Các tiếng khác thì tiếng nói được gửi tới Apple, trừ khi iOS có sẵn bộ nghe trên máy. Mới thử trên máy ảo, chưa thử trên iPhone thật. Bản TestFlight đang được chuẩn bị ([hướng dẫn](docs/testflight.md)). [Quyền riêng tư](docs/privacy.md) · [Giấy phép](docs/licences-iphone.md)

## Bản ghi

Chữ gốc hiện ngay khi đang nói. Mọi câu đã dịch được lưu trên máy ở mục **Bản ghi**: tìm lại, xuất ra .txt hoặc .srt, hoặc xoá.

## Các thứ tiếng

Bạn chọn tiếng của mình và tiếng cần dịch, cặp nào cũng được: Việt ⇄ Thái, Anh ⇄ Tây Ban Nha, Pháp ⇄ Nhật. Đổi tiếng thì bấm vào "Anh ⇄ Việt" trên khung phụ đề. Muốn có thêm tiếng thì mở **Ngôn ngữ**, tiếng đầu nặng hơn vì các tiếng sau dùng chung giọng đọc và bộ nghe. Tiếng đã cài dùng không cần mạng, không dùng nữa thì gỡ cho nhẹ máy. Ai đang nói tiếng gì thì app tự nhận.

| Tiếng | Nghe | Đọc thành tiếng |
|---|---|---|
| Anh, Việt | Có | Có |
| Pháp, Đức, Tây Ban Nha, Ý, Bồ Đào Nha, Hà Lan, Nga, Ukraina, Ba Lan, Séc, Slovak, Hungary, Romania, Bulgaria, Croatia, Thụy Điển, Đan Mạch, Phần Lan, Estonia | Có | Có |
| Nhật, Hàn | Có | Có |
| Trung (phổ thông), Thái | Có | Có |
| Hy Lạp, Latvia, Slovenia, Litva | Thử nghiệm: một phần ba tới một nửa số từ nghe sai trong bài thử nhỏ, Litva chưa thử | Thử nghiệm |

Trong bài thử đó, Thụy Điển, Đan Mạch, Estonia, Romania, Hungary nghe sai khoảng một phần tư tới một phần ba số từ; Nga, Đức, Pháp, Tây Ban Nha, Ý, Trung, Thái tốt hơn hẳn (1–11%).

Đem bộ nghe thử lại thì giọng đọc của app rõ ngang người thật đọc cùng câu. Riêng tiếng Phần Lan kém hơn: sai 14% số từ so với 2%, thử trên bốn câu.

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

Mã nguồn: MIT. Thư viện nằm trong bộ cài: [docs/licences-desktop.md](docs/licences-desktop.md). Các model được tải riêng từ Hugging Face hoặc [bản phát hành gói ngôn ngữ](https://github.com/nguyenvanlinh1902/Hearover/releases/tag/languages-1) của dự án, và có giấy phép riêng:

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
| [MeloTTS](https://github.com/myshell-ai/MeloTTS) | Giọng Trung | MIT |
| [MakHam](https://huggingface.co/pythainlp/MakHamTTS) của PyThaiNLP, kèm [FastThaiG2P](https://github.com/awslabs/FastThaiG2P) | Giọng Thái | Apache-2.0 |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | Giọng cho các tiếng khác | OpenRAIL |
| [DPDFNet](https://github.com/ceva-ip/DPDFNet) của Ceva | Lọc tạp âm | Apache-2.0 |
| [Whisper tiny](https://huggingface.co/Systran/faster-whisper-tiny) | Nhận ra tiếng thứ ba | MIT |
