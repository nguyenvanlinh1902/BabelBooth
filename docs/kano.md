# Phân tích Kano

Xếp loại dưới đây dựa trên phản hồi khi dùng thật trong lúc làm và phán đoán, **chưa phải khảo sát**. Có người dùng rồi thì nên hỏi lại bằng cặp câu hỏi Kano ("có thì sao / không có thì sao").

✅ đã có · 🟡 có nhưng chưa đủ · ❌ thiếu

## Phải có: thiếu là bỏ app

| Tính năng | macOS | Windows |
|---|---|---|
| Tự dịch tiếng đang phát, không cần micro | ✅ | 🟡 đạt với card âm thanh ảo, chưa thử loa thật |
| Phân biệt đúng Anh / Việt | ✅ | ✅ cùng lõi |
| Không tự nghe lại giọng của mình | ✅ | 🟡 đạt với card âm thanh ảo, chưa thử loa thật |
| Tắt là trả lại âm lượng như cũ | ✅ | 🟡 đạt với card âm thanh ảo, chưa thử loa thật |
| Không làm máy ì | ✅ từ 4,8 GB còn 0,6–0,8 GB khi dịch với tiếng Anh ở nơi yên tĩnh | 🟡 RAM khoảng 0,6–1,5 GB, chưa thử trên máy yếu |
| Cài đặt không cần gõ lệnh | ❌ | 🟡 bấm đúp file .bat |
| Giao diện đúng ngôn ngữ của người dùng | ✅ Anh, Việt | ✅ Anh, Việt |
| Nghe được khi có còi xe, tiếng đường phố | 🟡 giảm lỗi rõ, chưa xử lý được nhiều người nói cùng lúc | 🟡 cùng lõi |
| Không bị hệ điều hành cảnh báo khi mở | ❌ chưa ký số | ❌ chưa ký số |

## Càng tốt càng thích

| Tính năng | Hiện tại | Hướng tới |
|---|---|---|
| Độ trễ | Khoảng 5–7 giây khi nói liên tục | Dưới 4 giây |
| Chất lượng dịch | Ổn với câu thường, yếu với từ kỹ thuật | Model dịch hiểu ngữ cảnh câu trước |
| Nghe câu Việt chen tiếng Anh | Yếu | Danh sách từ riêng của người dùng |
| Ngữ điệu giọng đọc | Theo dấu câu | Theo cảm xúc người nói |
| Số ngôn ngữ | 29 | 10 trở lên |
| Chữ hiện ngay khi đang nói | Có, chữ gốc hiện trước bản dịch | Bản dịch cũng hiện dần |
| Lưu lại phụ đề (.srt, .txt) | Có, tìm lại và xuất file được | Có |
| Dung lượng tải | ✅ khoảng 1,5 GB trên Mac, nhờ phát hành sẵn model đã nén | 2,5 GB trên Windows, có thể giảm tiếp |

## Có thì bất ngờ thích

| Tính năng | Trạng thái |
|---|---|
| Phụ đề song ngữ nổi, khớp với câu đang đọc | ✅ |
| Chạy offline, miễn phí, riêng tư | ✅ |
| Mỗi người nói một giọng (nam / nữ) | ❌ |
| Bấm vào từ trong phụ đề để tra nghĩa | ❌ |

## Không quan trọng

- Có tới 25 giọng Việt: đa số chỉ cần một giọng nam và một giọng nữ hay.

## Dễ gây khó chịu

- Đọc đè cả nhạc có lời, thông báo, video người dùng vốn đã hiểu. Nên cho chọn chỉ dịch một app (ví dụ Chrome).
- Tự chạy ngay khi mở app: cần có lựa chọn tắt.

## So với các dự án cùng loại

Theo trang giới thiệu của họ, tháng 12/2026. "Không nêu" nghĩa là trang không nói tới.

| | BabelBooth | [my-translator](https://github.com/phuc-nt/my-translator) | [live-translator](https://github.com/umutcetinkaya/live-translator) | [LiveTranslate](https://github.com/TheDeathDragon/LiveTranslate) |
|---|---|---|---|---|
| Hệ điều hành | macOS, Windows | macOS, Windows | macOS | Windows |
| Chạy hoàn toàn trên máy | ✅ | Thử nghiệm, chỉ chip Apple | ✅ | ✅ |
| Đọc bản dịch bằng giọng nói | ✅ trên máy | Mặc định qua mạng | ✅ | Không nêu |
| Số ngôn ngữ nguồn | **29**, luôn có một đầu là tiếng Việt | 70+ qua dịch vụ trả phí, 4 khi chạy trên máy | 14 | Khoảng 100 với Whisper |
| Bộ cài | ❌ | ✅ | ✅ đã ký số | ✅ đã ký số |
| Lưu bản ghi | ✅ TXT, SRT | ✅ .md | Không nêu | ✅ TXT, SRT, CSV |
| Từ riêng của người dùng | ❌ | ✅ | Không nêu | Không nêu |

**Điểm khác biệt nên giữ:** phiên dịch bằng giọng nói cả hai chiều, giọng Việt tự nhiên, chạy hoàn toàn trên máy ở cả macOS và Windows.

**Đang thua:** bộ cài, từ riêng của người dùng. Người dùng my-translator cũng hay phàn nàn về bản ghi thiếu câu, không xem lại được cả buổi, và muốn chỉnh âm lượng theo từng app.

## Thứ tự nên làm

1. **Có người thử bản Windows trên máy thật.** Vẫn là rủi ro lớn nhất.
2. **Bộ cài bấm là chạy, có ký số.** Đây là rào cản lớn nhất với người mới. Windows có thể xin ký miễn phí qua chương trình cho mã nguồn mở của SignPath, phải được duyệt. macOS cần tài khoản Apple Developer trả phí.
3. **App iPhone**: đã có bản thử trong `ios/`, nghe được không cần mạng với 6 thứ tiếng, cần chạy trên máy thật.
4. **Chọn app cần dịch**: chưa thấy dự án nào ở trên nêu, có thể thành điểm mạnh.
5. **Từ riêng của người dùng**, để tên riêng và từ kỹ thuật không bị dịch sai.
6. **Giảm dung lượng tải trên Windows**, đang khoảng 2,5 GB.
7. Chuyển ghi chú trong mã nguồn sang tiếng Anh để người nước ngoài đóng góp được.
