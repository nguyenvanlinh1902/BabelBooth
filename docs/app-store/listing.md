# Nội dung điền trong App Store Connect

Chép từng ô sang trang của Apple. `tests/test_listing.py` kiểm tra giới hạn độ dài.

## English (U.S.)

### Name
BabelBooth: Voice Translator

### Subtitle
Vietnamese both ways, aloud

### Promotional Text
Put the phone between two people. Each one speaks their own language, and hears and reads the other's. No account, no ads.

### Keywords
vietnamese,interpreter,travel,conversation,offline,captions,subtitle,thai,japanese,korean,vietnam

### Description
Put your iPhone between two people. One speaks Vietnamese, the other their own language. BabelBooth works out who is speaking, shows the translation and reads it aloud.

TALK
The top half of the screen is turned around, so the person facing you reads their own language without moving the phone. No earphones needed.

LISTEN
For a tour guide, a lesson or an announcement: follow along with captions in both languages, and in your earphones if you like.

WORKS OFFLINE
Vietnamese is recognised on your iPhone. English, Chinese, Japanese, Korean and Thai work offline too, after the app has fetched a language pack (120–240 MB, Wi-Fi only). Translation uses the languages you have downloaded to iOS. Other languages may need the internet for listening.

FILTERS OUT NOISE
Horns, engines and music are told apart from voices automatically.

TRANSCRIPTS
Conversations are saved as text on your iPhone. Search them, or delete them at any time.

PRIVATE
No account, no ads, no analytics, and no server of ours. For some languages, iOS sends speech to Apple to turn it into text; it asks you first.

Translations can be wrong. Do not rely on them for medical, legal or emergency matters.

### What to Test
Thank you for trying BabelBooth. It has not been used much on real iPhones yet, so these matter most:
1. Talk: put the phone between two people and speak in turn. Does it pick the right language? Is the voice loud enough?
2. Listen: play a video on another device and read along.
3. Try it on a noisy street, and with aeroplane mode on once the pack has downloaded.
4. Does the phone get hot, or does the app close by itself?
Please include your iPhone model and the language you used.

### Review Notes
No account is needed. The app translates between Vietnamese and one other language.

To test: open the app, tap "English" on the left to open Languages, tap English and accept the iOS prompt to download the translation languages. Close the sheet, tap the round microphone button and allow the microphone. Say a sentence in English: the Vietnamese translation appears and is read aloud. A Vietnamese sentence is translated into English in the same way. If nobody can speak Vietnamese, play a Vietnamese video on another device.

Background audio is used so that translation continues while the screen is locked or the user is in another app. The user starts it with the button and iOS shows the microphone indicator throughout.

The app downloads speech recognition model data (not executable code) from Hugging Face and GitHub over Wi-Fi. Speech recognition uses Apple's Speech framework or models that run on the device. We operate no server and receive no user data.

## Vietnamese

### Name
BabelBooth: Phiên dịch nói

### Subtitle
Dịch hai chiều và đọc to

### Promotional Text
Đặt điện thoại giữa hai người, ai cũng nói tiếng của mình. App tự nhận ra tiếng, hiện chữ và đọc bản dịch. Không cần tài khoản, không quảng cáo.

### Keywords
dịch,tiếng anh,du lịch,phiên dịch,giao tiếp,phụ đề,tiếng nhật,tiếng hàn

### Description
Đặt iPhone giữa hai người. Một người nói tiếng Việt, người kia nói tiếng của họ. BabelBooth tự nhận ra ai đang nói tiếng gì, hiện bản dịch và đọc thành tiếng.

TRÒ CHUYỆN
Nửa trên màn hình quay về phía người đối diện, nên họ đọc được tiếng của mình mà không phải xoay máy. Không cần tai nghe.

NGHE
Khi nghe hướng dẫn viên, bài giảng hay thông báo: phụ đề hai thứ tiếng, muốn thì nghe bản dịch qua tai nghe.

DÙNG ĐƯỢC KHI KHÔNG CÓ MẠNG
Tiếng Việt được nghe ngay trên máy. Anh, Trung, Nhật, Hàn, Thái cũng vậy sau khi app tải gói nghe (120–240 MB, chỉ tải qua Wi-Fi). Phần dịch dùng ngôn ngữ bạn đã tải về iOS. Các tiếng khác có thể cần mạng để nghe.

LỌC TẠP ÂM
Tự phân biệt tiếng người với còi xe, máy nổ và nhạc.

BẢN GHI
Cuộc nói chuyện được lưu thành chữ trên iPhone. Tìm lại hoặc xoá lúc nào cũng được.

RIÊNG TƯ
Không tài khoản, không quảng cáo, không thống kê, không có máy chủ của chúng tôi. Với vài tiếng, iOS gửi tiếng nói tới Apple để chuyển thành chữ và sẽ hỏi bạn trước.

Bản dịch có thể sai. Đừng dựa vào nó cho việc y tế, pháp lý hay khẩn cấp.

### What to Test
Cảm ơn bạn đã thử BabelBooth. App chưa được dùng nhiều trên iPhone thật, nên cần nhất là:
1. Trò chuyện: đặt máy giữa hai người, nói lần lượt. App có nhận đúng tiếng không, giọng đọc có đủ to không?
2. Nghe: mở video trên máy khác rồi đọc phụ đề.
3. Thử ngoài đường ồn, và thử bật chế độ máy bay sau khi gói đã tải xong.
4. Máy có nóng không, app có tự thoát không?
Khi góp ý, ghi giúp đời iPhone và tiếng bạn dùng.

## Các mục chọn

| Mục | Chọn |
|---|---|
| Bundle ID | `com.linhnv.babelbooth` |
| SKU | `babelbooth` |
| Primary language | English (U.S.) |
| Category | Travel, phụ: Productivity |
| Price | Free |
| Privacy Policy URL | https://github.com/nguyenvanlinh1902/BabelBooth/blob/main/docs/privacy.md |
| Support URL | https://github.com/nguyenvanlinh1902/BabelBooth/issues |
| App Privacy | **Data Not Collected**. Chúng ta không nhận dữ liệu nào, và [Apple không bắt khai phần do chính Apple thu thập](https://developer.apple.com/app-store/app-privacy-details/). |
| Encryption | Đã khai sẵn trong app, Apple không hỏi nữa |
| Age rating | Trả lời "None" / "No" cho mọi câu |
| Third-party content | Yes, có quyền dùng (xem [giấy phép](../licences-iphone.md)) |
