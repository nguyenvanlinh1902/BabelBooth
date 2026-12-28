# Giải pháp

## Bài toán

Nghe tiếng đang phát trên máy, dịch và đọc đè lên khi người nói vẫn đang nói, chạy offline trên máy cá nhân.

## Các quyết định chính

| Vấn đề | Cách làm | Lý do |
|---|---|---|
| Lấy tiếng của máy | macOS: process tap. Windows: process loopback | Loại được giọng của chính app, không cần cài driver âm thanh ảo |
| Phân biệt tiếng nước ngoài / Việt | Hai model cùng nghe, tin model tự tin hơn | Đúng cả với câu dưới 1 giây, nơi model nhận ngôn ngữ riêng hay đoán sai |
| Độ trễ | Cắt theo vế câu (dấu phẩy, từ nối, chỗ ngắt), tạo sẵn giọng câu sau | Đợi hết câu dài thì trễ trên 10 giây |
| Bị tụt lại | Đọc nhanh dần (macOS), quá xa thì bỏ câu cũ | Giống phiên dịch cabin; chữ vẫn còn trong phụ đề |
| Ngữ điệu | Giữ dấu câu gốc, đọc gần tốc độ tự nhiên | Model dịch hay đổi dấu phẩy thành dấu chấm, làm giọng hạ xuống sai chỗ |

## Tối ưu RAM

Đo từng phần riêng lẻ trên Mac mini M4, macOS 15.5:

| Phần | Trước | Sau | Cách làm |
|---|---|---|---|
| Phần nghe | 2.624 MB | 617 MB khi một thứ tiếng, 1.040 MB khi hai | Nén 4-bit; model của tiếng không ai nói thì không nằm trong RAM |
| Giọng Việt | 1.287 MB | 214 MB | Bản int8, đọc thẳng trọng số từ file thay vì để ONNX chép thêm bản riêng |
| Giọng Anh | 504 MB | khoảng 180 MB | Đổi từ Kokoro sang Phonon 31M 8-bit; chỉ nạp khi cần, 2 phút không dùng thì nhả |
| Dịch Anh ⇄ Việt | 368 MB | khoảng 70 MB | Đổi từ envit5 sang model của Firefox |
| Lọc ồn | 35 MB | 0 khi yên tĩnh | Chỉ nạp khi thật sự ồn |

Cả bộ AI:

| Lúc | RAM |
|---|---|
| Bản đầu tiên, dịch hai chiều | 4.787 MB |
| Dịch Anh → Việt | 1.023 MB (bản 0.4.0: 1.762) |
| Dịch cả hai chiều | 1.511 MB (bản 0.4.0: 1.869) |
| Quay lại chỉ tiếng Anh sau hơn 30 giây | 1.198 MB |

Bản 0.8.0 so với ngay trước khi đổi bộ dịch, cùng một kịch bản và có cả giọng đọc đang nạp:

| Lúc | Trước | 0.8.0 | 0.9.0 | Thêm bộ nghe Anh nhẹ |
|---|---|---|---|---|
| Vừa mở, chưa nghe | 550 MB | 260 MB | 273 MB | 275 MB |
| Dịch Anh → Việt | 1.163 MB | 896 MB | 869 MB | 578 MB |
| Dịch cả hai chiều | 1.714 MB | 1.401 MB | 1.066 MB | 762 MB |

- Tắt dịch quá 1 phút thì model nghe được nhả khỏi RAM; bật lại mất dưới 1 giây trên Mac.
- Model tiếng kia chỉ được nạp khi model đang chạy không chắc và Whisper tiny thấy có từ 10% khả năng là tiếng đó. Thử với 50 đoạn giọng thật: lúc đang nghe tiếng Anh, bắt được 22/25 đoạn tiếng Việt dài 1,5 giây, 24/25 đoạn 3 giây, 25/25 đoạn 6 giây, không lần nào nạp thừa. Trong 5 phút tiếng Anh và tiếng Việt xen kẽ, số chữ sai ngang bản cũ và không có câu nào bị nhận nhầm tiếng.
- Trên Mac, Parakeet 600M được tải ở dạng đã nén (371 MB thay vì 2,4 GB), đặt ở trang phát hành `languages-1`, nạp mất 0,1–0,3 giây.
- Bộ đệm GPU của MLX phải đặt giới hạn. Để mặc định, nó từng phình tới 8,4 GB.
- Tỉ lệ chữ sai trên 25 câu FLEURS mỗi tiếng, tính cả chỗ chỉ khác cách viết số: Anh 7,8%, Việt 8,4%. Chưa so với bản không nén.

### Windows

RAM riêng của từng phần, đo trên máy ảo Windows 4 nhân: nghe tiếng Anh 758 MB, nghe tiếng Việt 729 MB, dịch 351 MB, giọng Anh cũ (Kokoro) 619 MB, giọng Việt 1.257 → 282 MB. Tổng cả bộ khi dịch hai chiều, đo với giọng Anh cũ: 2.507 MB.

Bản 0.5.0 trên cùng loại máy ảo: 1.377 MB khi nghe tiếng Anh, 2.152 MB sau khi có cả hai thứ tiếng. Với bộ nghe tiếng Việt mới: 1.084 MB và 1.402 MB. Thêm bộ nghe tiếng Anh nhẹ, lúc yên tĩnh: 566 MB và 879 MB.

- Giọng Việt giữ bản đầy đủ, vì tác giả cảnh báo bản int8 có thể méo tiếng trên CPU đời cũ. Đọc trọng số từ file làm giọng chậm hơn khoảng 27%, vẫn nhanh hơn lúc phát.
- Cột "Commit size" trong Task Manager có thể tới vài GB trên CPU Intel. Đó là phần thư viện tính toán đặt trước, không phải RAM đang dùng.

## Dịch Anh ⇄ Việt: vì sao đổi sang Firefox

| | envit5 | Firefox |
|---|---|---|
| chrF, Anh → Việt (120 câu FLEURS) | 58,9 | 60,6 |
| chrF, Việt → Anh (120 câu FLEURS) | 61,1 | 59,8 |
| RAM cả tiến trình khi chỉ dịch | 361 MB | 75 MB |
| Thời gian mỗi câu (trung vị) | 267 ms | 11 ms |
| Tải về | 280 MB | 37 MB |

Điểm ngang nhau. Đọc bằng mắt 32 câu đời thường thì envit5 tự nhiên hơn một chút ở chiều Việt → Anh (ví dụ "Bên mình chốt deadline thứ sáu nhé" Firefox dịch sai), còn chiều Anh → Việt thì ngang hoặc Firefox hơn. Đổi vì chiều Anh → Việt là chiều dùng nhiều nhất và phần nhẹ đi rất lớn.

## Nghe tiếng Việt: vì sao đổi sang Zipformer

| | Parakeet CTC Vietnamese | Zipformer + model dấu câu |
|---|---|---|
| Chữ sai, 25 câu FLEURS nghe riêng | 10,9% | 8,4% |
| Chữ sai khi nghe liên tục, Anh và Việt xen kẽ | 15,5% | 11,5% |
| Đoạn bị nhận nhầm sang tiếng Anh trong bài đó | 0 | 1 |
| chrF dịch Việt → Anh từ tiếng nói, 25 câu | 50,9 | 51,0 |
| RAM cả bộ khi dịch hai chiều (Mac) | 1.401 MB | 1.066 MB |
| Tải về lúc cài (Mac) | 2,4 GB | 77 MB |

Zipformer viết ra chữ trơn. Không dấu câu, không chữ hoa thì bản dịch chỉ được 48,2 điểm, nên phải tự train một model 3 MB thêm dấu câu ([training/punctuation](../training/punctuation)), mất chưa tới 1 ms mỗi câu. Điểm dịch chỉ ngang bộ cũ; phần được là nhẹ hơn và ít sai chữ hơn. Với đúng chữ của người nói thì được 58,9, nên vẫn còn chỗ để cải thiện.

## Nghe tiếng Anh: hai bộ, tự đổi theo độ ồn

25 câu FLEURS nghe riêng từng câu, có bộ lọc ồn, số và chữ số coi như nhau:

| | Yên tĩnh | Ồn 10 dB | Ồn 5 dB | Ồn 0 dB | RAM tiến trình |
|---|---|---|---|---|---|
| Parakeet 600M, nén 4-bit | 4,5% | 5,2% | 6,9% | 10,1% | 606 MB |
| Parakeet Redux, trọng số -1/0/1 | 5,6% | 8,0% | 10,4% | 16,2% | 436 MB |
| Parakeet 110M, int8 | 5,6% | 7,8% | 11,7% | 19,4% | 248 MB |

Lúc yên tĩnh app dùng bản 110M; khi bộ đo độ ồn báo ồn thì đổi sang bản 600M, hết ồn thì đổi lại. Nghe liên tục Anh và Việt xen kẽ, tiếng Anh sai 7,4% (chỉ dùng 600M: 6,4%), khi ồn 5 dB thì 10,6% (9,6%). Lúc ồn thì RAM như bản 0.9.0. Bản 110M còn phân biệt Anh với Việt rõ hơn: nghe tiếng Việt nó chỉ tự tin dưới 0,78, nghe tiếng Anh từ 3 giây trở lên hầu hết trên 0,82.

Redux bị loại vì nặng hơn bản 110M mà không nghe tốt hơn.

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
- Phonon chỉ đọc tiếng Anh. Các bản tiếng khác cấm dùng thương mại, nên các tiếng khác đọc bằng Supertonic 3.

## Đa ngôn ngữ

Mỗi lúc chỉ dịch giữa tiếng Việt và **một** tiếng nước ngoài. Nhận ra một trong hai tiếng dễ và đúng hơn nhiều so với một trong 28, và RAM chỉ phải giữ đồ của một tiếng.

| Việc | Cách làm | Lý do |
|---|---|---|
| Nghe tiếng châu Âu | Dùng luôn model đang nghe tiếng Anh | Không tốn thêm RAM |
| Nghe Trung, Nhật, Hàn | SenseVoice bản 2024-07-17 | Bản 2025-09-09 thiên về tiếng Quảng Đông, nghe sai |
| Nghe Thái | Zipformer | Nhẹ, giấy phép thoáng |
| Dịch | Bắc cầu qua tiếng Anh bằng model của Firefox | 14–36 MB mỗi chiều, 30–80 ms mỗi câu. Model dịch thẳng sang tiếng Việt nặng gấp nhiều lần hoặc cấm dùng thương mại |
| Biết ai đang nói tiếng gì | Châu Âu: tin model tự tin hơn. Châu Á: Whisper | SenseVoice không cho biết nó tự tin tới đâu. Whisper nhỏ hay nghe tiếng Việt thành tiếng châu Á nên ngưỡng nghiêng về tiếng Việt |

Thử hội thoại xen kẽ với tiếng Việt, 5 câu FLEURS mỗi tiếng, nên con số chỉ để so tương đối. Tỉ lệ nghe sai (Trung, Nhật, Hàn, Thái tính theo chữ): Ý 1%, Nga 3%, Ukraina 4%, Đức 4%, Tây Ban Nha 5%, Trung 5%, Hà Lan 5%, Bồ Đào Nha 6%, Pháp 7%, Hàn 9%, Slovak 9%, Phần Lan 10%, Thái 11%, Nhật 12%, Ba Lan 14%, Croatia 15%, Séc 18%, Bulgaria 20%, Hungary 23%, Romania 24%, Estonia 24%, Đan Mạch 29%, Thụy Điển 33%, Slovenia 34%, Latvia 40%, Hy Lạp 49%.

Chưa thêm được: Indonesia, Hindi, Mã Lai (chưa có model nghe đủ nhẹ và đủ tốt), Khmer và Lào (Firefox chưa có model dịch).

## Lọc tạp âm

Bộ lọc DPDFNet-8 (15 MB) chỉ nạp và bật khi tiếng nền gần to bằng tiếng nói, và tự tắt khi yên. Nó làm trễ 40 ms và tốn khoảng một phần tư một nhân CPU trong lúc bật.

Tỉ lệ nghe sai khi trộn tạp âm vào 14 đoạn giọng thật, không lọc → có lọc:

| Tạp âm | Tiếng Anh | Tiếng Việt |
|---|---|---|
| Yên tĩnh | 8% → 8% | 10% → 10% |
| Còi xe to bằng tiếng nói | 14% → 12% | 21% → 13% |
| Đường phố, nhỏ hơn tiếng nói 10 dB | 8% → 7% | 22% → 14% |
| Đường phố, nhỏ hơn tiếng nói 5 dB | 12% → 10% | 28% → 19% |
| Đường phố to bằng tiếng nói | 20% → 18% | 67% → 29% |

- Lọc thường trực làm tiếng sạch nghe kém đi, nên phải đo tiếng nền rồi mới bật.
- Chưa xử lý được nhiều người nói cùng lúc: vẫn sai khoảng 50–70%, vì bộ lọc giữ lại mọi giọng người.
- Mọi thứ tự chạy, không có nút bật tắt. Vì vậy không dùng Voice Isolation của Apple: hệ điều hành bắt người dùng tự chọn, app không bật hộ được. Trên iPhone, app dùng khử ồn có sẵn trong voice processing.
- Đã thử thêm GTCRN và DPDFNet-2: nhẹ hơn nhưng kém hơn.

## App iPhone (bản thử)

Mã nguồn ở `ios/`, cần Xcode và iOS 18. Dịch và đọc dùng đồ có sẵn của Apple; phần nghe chạy trên máy:

| Việc | Cách làm | Cần mạng |
|---|---|---|
| Nghe tiếng Việt | Zipformer (77 MB) nằm sẵn trong app | Không |
| Nghe tiếng nước ngoài | Bộ nghe trên máy của iOS nếu có. Không có thì Anh, Trung, Nhật, Hàn dùng SenseVoice (240 MB), Thái dùng Zipformer (122 MB), app tự tải khi có Wi-Fi | Chỉ lúc tải |
| Nghe các tiếng còn lại | Speech của Apple | Có, trừ khi iOS có sẵn bộ nghe trên máy |
| Dịch | Translation của Apple | Chỉ khi tải gói tiếng |
| Đọc | Giọng của hệ thống | Không |
| Bỏ qua tạp âm | SoundAnalysis: không có giọng người thì không nghe | Không |

Bộ nghe tiếng Việt này nghe sai 8,4% trên 25 câu FLEURS, và giờ máy tính cũng dùng nó. Biết ai đang nói tiếng gì bằng độ tự tin của nó: trên 0,74 là tiếng Việt. Với câu đầy đủ thì sai 0–1 trên 50 câu, với đoạn 1,5 giây thì khoảng 4–9 trên 50. Con số đo từ âm thanh thu sạch.

RAM đo trên Mac với đúng code của iPhone: chỉ tiếng Việt khoảng 150 MB lúc nạp, tới 500 MB khi nghe câu dài; Anh và Việt đều nghe trên máy thì 0,7–0,9 GB. iPhone báo thiếu bộ nhớ thì app trả RAM ngay.

Đã thử Zipformer 8 thứ tiếng (PengChengStarling): bỏ, vì nghe tiếng Anh sai 23%.

Mới build và mở từng màn hình trên máy ảo, chưa chạy trên iPhone thật.

iOS không cho app nghe tiếng của app khác như trên máy tính, nên bản iPhone nghe qua micro.

## Chạy không cần mạng

Phần này nói về bản máy tính. Chỉ cần mạng lúc cài và lúc tải thêm tiếng mới. Đã chặn toàn bộ mạng của tiến trình AI trên Mac rồi cho nghe, dịch và đọc cả hai chiều: chạy bình thường.
