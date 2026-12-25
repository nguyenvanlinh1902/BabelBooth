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
| Giọng Anh | 504 MB | khoảng 180 MB | Đổi từ Kokoro sang Phonon 31M 8-bit; chỉ nạp khi cần, 2 phút không dùng thì nhả |
| Dịch | 368 MB | 368 MB | Đã là int8 |

Cả bộ AI:

| Lúc | RAM |
|---|---|
| Bản đầu tiên, dịch hai chiều | 4.787 MB |
| Dịch Anh → Việt | 1.762 MB |
| Dịch cả hai chiều | 1.869 MB |
| App thật khi dùng, lúc cao | khoảng 2.500 MB |

- Tắt dịch quá 1 phút thì model nghe được nhả khỏi RAM; bật lại mất khoảng 3 giây.
- Bộ đệm GPU của MLX phải đặt giới hạn. Để mặc định, nó từng phình tới 8,4 GB.
- Trên vài đoạn mẫu, bản nén nghe ra đúng chữ như bản gốc. Chưa đánh giá trên bộ dữ liệu lớn.

### Windows

RAM riêng của từng phần, đo trên máy ảo Windows 4 nhân: nghe tiếng Anh 758 MB, nghe tiếng Việt 729 MB, dịch 351 MB, giọng Anh cũ (Kokoro) 619 MB, giọng Việt 1.257 → 282 MB. Tổng cả bộ khi dịch hai chiều, đo với giọng Anh cũ: 2.507 MB.

- Giọng Việt giữ bản đầy đủ, vì tác giả cảnh báo bản int8 có thể méo tiếng trên CPU đời cũ. Đọc trọng số từ file làm giọng chậm hơn khoảng 27%, vẫn nhanh hơn lúc phát.
- Cột "Commit size" trong Task Manager có thể tới vài GB trên CPU Intel. Đó là phần thư viện tính toán đặt trước, không phải RAM đang dùng.

## Giọng Anh: vì sao dùng Phonon

Đo trên Mac mini M4, cùng 3 đoạn văn:

| | Supertonic 3 (bản 0.3) | Phonon 31M |
|---|---|---|
| Bắt đầu ra tiếng | 1,0–1,2 giây | 0,01–0,02 giây; câu đầu tiên 0,16 giây vì phải nạp model |
| RAM | 287 MB | 181 MB |
| Tải về | 145 MB | khoảng 70 MB |
| Giấy phép | OpenRAIL-M | Apache 2.0 |

- Phonon phát dần trong lúc còn đang tạo, nên không phải đợi hết câu.
- 8 giọng: 6 trong số 19 giọng Anh đã thử đọc đúng hết 79 từ, Maeve và Edwin sai 1 từ, chọn thêm để có giọng nữ và nam kiểu Anh. Chấm bằng máy nghe lại.
- Cắt khoảng lặng hơn nửa giây model để ở cuối câu.
- Số vẫn do app đổi thành chữ trước khi đọc: bộ có sẵn của Phonon đọc "$1" thành "1 dollars".
- Phonon chỉ đọc tiếng Anh. Các bản tiếng khác cấm dùng thương mại, nên khi thêm ngôn ngữ phải chọn model khác, ví dụ Supertonic 3.

## Chạy không cần mạng

Chỉ cần mạng lúc cài để tải model. Đã chặn toàn bộ mạng của tiến trình AI trên Mac rồi cho nghe, dịch và đọc cả hai chiều: chạy bình thường.
