# Đưa app iPhone lên TestFlight

Phần code, đóng gói, ảnh và nội dung đã có sẵn. Còn những bước chỉ chủ tài khoản Apple làm được.

## 1. Chờ Apple duyệt tài khoản

Vào [developer.apple.com/account](https://developer.apple.com/account), đăng nhập đúng Apple Account đã đăng ký.

- Thấy mục **Membership details** có **Team ID**: đã xong, làm bước 2.
- Vẫn báo đang chờ: đã trả tiền quá 24 giờ mà chưa có email xác nhận thì [liên hệ Apple](https://developer.apple.com/contact/), gửi kèm **Enrollment ID**.

Hay bị chậm vì tên đăng ký không phải tên thật trên giấy tờ, hoặc trả bằng thẻ của người khác ([Apple](https://developer.apple.com/support/enrollment/)). Đăng ký cá nhân thì **tên thật hiện công khai** là người bán trên App Store.

## 2. Tạo app

1. [Certificates, Identifiers & Profiles → Identifiers](https://developer.apple.com/account/resources/identifiers/list) → **+** → App IDs → App. Bundle ID chọn **Explicit**: `com.linhnv.babelbooth`. Không cần tích thêm mục nào.
2. [App Store Connect → Apps](https://appstoreconnect.apple.com/apps) → **+** → New App. Điền theo [app-store/listing.md](app-store/listing.md). Nếu tên đã có người dùng thì đổi phần sau dấu hai chấm.

## 3. Tạo khoá cho GitHub

App Store Connect → Users and Access → Integrations → App Store Connect API → **Team Keys** → **+**. Quyền chọn **Admin**: quyền thấp hơn [hay bị lỗi khi ký](https://developer.apple.com/forums/thread/698117). File `.p8` chỉ tải được một lần.

Vào [Settings → Secrets → Actions](https://github.com/nguyenvanlinh1902/BabelBooth/settings/secrets/actions) của repo, tạo 4 secret:

| Tên | Giá trị |
|---|---|
| `ASC_KEY_ID` | Key ID |
| `ASC_ISSUER_ID` | Issuer ID, ở đầu trang Team Keys |
| `ASC_KEY_P8` | Toàn bộ nội dung file `.p8`, kể cả dòng BEGIN và END |
| `APPLE_TEAM_ID` | Team ID ở trang Membership details |

Khoá này có toàn quyền với tài khoản Apple. Đừng gửi cho ai, đừng dán vào chat hay commit. Lỡ lộ thì bấm Revoke ở trang Team Keys.

## 4. Gửi bản đầu tiên

[Actions → testflight](https://github.com/nguyenvanlinh1902/BabelBooth/actions/workflows/testflight.yml) → **Run workflow**. Chạy xong, đợi Apple xử lý rồi bản mới hiện ở tab TestFlight. Từ lần sau chỉ cần bấm lại nút này, số build tự tăng.

## 5. Mời người thử

- **Bạn và người trong nhóm** (Internal Testing, tối đa 100 người): cài được ngay, không cần Apple duyệt.
- **Người ngoài** (External Testing, tối đa 10.000 người): bản đầu phải qua Apple duyệt. Điền "What to Test" và "Review Notes" từ listing.md, rồi bật **Public Link** để gửi cho mọi người.

Mỗi bản dùng được 90 ngày ([Apple](https://developer.apple.com/help/app-store-connect/test-a-beta-version/testflight-overview/)). Máy người thử cần iOS 18 trở lên và app TestFlight.
