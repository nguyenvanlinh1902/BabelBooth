# Giải pháp

## Bài toán

Nghe tiếng đang phát trên máy, dịch và đọc đè lên khi người nói vẫn đang nói, chạy offline trên máy cá nhân.

## Các quyết định chính

| Vấn đề | Cách làm | Lý do |
|---|---|---|
| Lấy tiếng của máy | macOS: process tap. Windows: process loopback | Loại được giọng của chính app, không cần cài driver âm thanh ảo |
| Phân biệt Anh / Việt | Hai model cùng nghe, tin model tự tin hơn | Đúng cả với câu dưới 1 giây, nơi model nhận ngôn ngữ riêng hay đoán sai |
| Độ trễ | Cắt theo vế câu (dấu phẩy, từ nối, chỗ ngắt), tạo sẵn giọng câu sau | Đợi hết câu dài thì trễ trên 10 giây |
| Bị tụt lại | Đọc nhanh dần (macOS), quá xa thì bỏ câu cũ | Giống phiên dịch cabin; chữ vẫn còn trong phụ đề |
| Ngữ điệu | Giữ dấu câu gốc, đọc gần tốc độ tự nhiên | Model dịch hay đổi dấu phẩy thành dấu chấm, làm giọng hạ xuống sai chỗ |

## Tối ưu RAM

Đo từng phần riêng lẻ trên Mac mini M4, macOS 15.5:

| Phần | Trước | Sau | Cách làm |
|---|---|---|---|
| Hai model nghe | 2.624 MB | 1.157 MB | Nén 4-bit khi nạp; nghe cũng nhanh hơn |
| Giọng Việt | 1.287 MB | 214 MB | Bản int8, đọc thẳng trọng số từ file thay vì để ONNX chép thêm bản riêng |
| Giọng Anh | 504 MB | khoảng 290 MB | Đổi từ Kokoro sang Supertonic 3 int8; chỉ nạp khi cần, 2 phút không dùng thì nhả |
| Dịch | 368 MB | 368 MB | Đã là int8 |

Cả bộ AI:

| Lúc | RAM |
|---|---|
| Bản đầu tiên, dịch hai chiều | 4.787 MB |
| Dịch Anh → Việt | 1.762 MB |
| Dịch cả hai chiều | 1.958 MB |
| App thật khi dùng, lúc cao | khoảng 2.500 MB |

- Tắt dịch quá 1 phút thì model nghe được nhả khỏi RAM; bật lại mất khoảng 3 giây.
- Bộ đệm GPU của MLX phải đặt giới hạn. Để mặc định, nó từng phình tới 8,4 GB.
- Trên vài đoạn mẫu, bản nén nghe ra đúng chữ như bản gốc. Chưa đánh giá trên bộ dữ liệu lớn.

### Windows

RAM riêng của từng phần, đo trên máy ảo Windows 4 nhân: nghe tiếng Anh 758 MB, nghe tiếng Việt 729 MB, dịch 351 MB, giọng Anh cũ (Kokoro) 619 MB, giọng Việt 1.257 → 282 MB. Tổng cả bộ khi dịch hai chiều, đo với giọng Anh cũ: 2.507 MB.

- Giọng Việt giữ bản đầy đủ, vì tác giả cảnh báo bản int8 có thể méo tiếng trên CPU đời cũ. Đọc trọng số từ file làm giọng chậm hơn khoảng 27%, vẫn nhanh hơn lúc phát.
- Cột "Commit size" trong Task Manager có thể tới vài GB trên CPU Intel. Đó là phần thư viện tính toán đặt trước, không phải RAM đang dùng.

## Giọng Anh: vì sao dùng Supertonic 3

So với Kokoro: RAM ít hơn khoảng 220 MB, tải về 145 MB thay vì 768 MB, và cùng model đọc được 31 thứ tiếng nên dùng tiếp được khi thêm ngôn ngữ.

- Đọc ở tốc độ 1,05. Thử 16 câu ngắn (76 từ): ở tốc độ này sai 2–4 từ tuỳ giọng, ngang Kokoro (3 từ). Từ tốc độ 1,25 thì sai 4–8 từ vì model bỏ sót chữ.
- Cắt khoảng lặng model chèn quanh mỗi câu, có khi hơn 1 giây.
- Số được đổi thành chữ trước khi đọc.
- Giọng Việt vẫn là VieNeu: ra tiếng sau 0,1 giây, so với 0,65 giây của Supertonic.
