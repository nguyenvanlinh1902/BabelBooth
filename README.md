# TA-TV

Dịch cabin Anh ⇄ Việt cho mọi thứ đang phát trên máy tính: mở YouTube, Zoom hay phim, TA-TV tự hạ nhỏ tiếng gốc, đọc bản dịch đè lên và hiện phụ đề song ngữ ở góc màn hình.

Miễn phí, chạy hoàn toàn trên máy, không cần API key. Âm thanh không gửi đi đâu, thống kê sử dụng của các thư viện đi kèm cũng được tắt. Mạng chỉ cần khi cài đặt.

*Live English ⇄ Vietnamese voice-over and bilingual captions for anything playing on your computer. Free, fully local, no API key.*

## Tình trạng

| | macOS | Windows |
|---|---|---|
| Mức độ | Dùng được hằng ngày | **Thử nghiệm**, mới kiểm tra tự động trên Windows của GitHub với card âm thanh ảo, rất cần người dùng thử |
| Yêu cầu | Chip Apple (M1 trở lên), macOS 15 | 64-bit, Windows 10 bản 2004 trở lên |
| Nghe tiếng của máy | Có | Có |
| Nghe micro | Có | Chưa |
| Chạy model nghe bằng | GPU | CPU |
| RAM | Khoảng 1,7–2,5 GB | Khoảng 2,5 GB |
| Tải về lần đầu | Khoảng 6 GB | Khoảng 3 GB |

Nên có 16 GB RAM.

## Cài trên macOS

Cần [uv](https://docs.astral.sh/uv/) và Command Line Tools (`xcode-select --install`), không cần Xcode.

```bash
git clone https://github.com/nguyenvanlinh1902/TA-TV.git
cd TA-TV
./macos/setup-ai.sh     # tải model, chỉ một lần
./macos/build.sh
open macos/build/TA-TV.app
```

Lần đầu mở, macOS hỏi quyền ghi âm thanh hệ thống: bấm **Cho phép**.

## Cài trên Windows

1. Tải file zip ở trang [Releases](https://github.com/nguyenvanlinh1902/TA-TV/releases) và giải nén.
2. Bấm đúp `windows\setup.bat`, đợi tải model.
3. Bấm đúp `windows\TA-TV.bat`.

File chưa được ký số nên SmartScreen có thể cảnh báo.

## Cách hoạt động

```
Tiếng của máy ──► nghe (Parakeet Anh + Việt) ──► dịch (envit5) ──► đọc (VieNeu-TTS / Kokoro) ──► loa
      │                                             │
      └── hạ nhỏ khi đang đọc                       └──► phụ đề song ngữ
```

- `core/`: phần AI dùng chung, chạy thành tiến trình riêng.
- `macos/`: app SwiftUI, lấy tiếng máy bằng Core Audio process tap.
- `windows/`: app Qt, lấy tiếng máy bằng WASAPI process loopback.

Vì sao làm vậy và còn thiếu gì: [docs/giai-phap.md](docs/giai-phap.md), [docs/kano.md](docs/kano.md).

## Hạn chế đã biết

- Trễ vài giây so với người nói, vì phải nghe đủ ý mới dịch được.
- Câu tiếng Việt chen từ tiếng Anh ("deploy", "app") hay bị nghe sai.
- Giọng đọc không bắt chước cảm xúc hay giọng của người trong video.

## Giấy phép

Mã nguồn: MIT. Các model được tải riêng từ Hugging Face và có giấy phép riêng:

| Model | Việc | Giấy phép |
|---|---|---|
| [Parakeet TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | Nghe tiếng Anh | CC-BY-4.0 |
| [Parakeet CTC 0.6b Vietnamese](https://huggingface.co/nvidia/parakeet-ctc-0.6b-Vietnamese) | Nghe tiếng Việt | NVIDIA Open Model License |
| [envit5-translation](https://huggingface.co/VietAI/envit5-translation) | Dịch | OpenRAIL |
| [VieNeu-TTS v3 Turbo](https://github.com/pnnbao97/VieNeu-TTS) | Giọng Việt | Apache-2.0 |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) | Giọng Anh | Apache-2.0 |
| [Whisper tiny](https://huggingface.co/Systran/faster-whisper-tiny) | Nhận ra tiếng thứ ba | MIT |
