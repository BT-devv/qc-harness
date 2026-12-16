---
name: pam-qc-exploration
description: Phiên khám phá có charter (mục tiêu rủi ro, phạm vi, thời lượng, heuristics) trên DEV/STG bằng trình duyệt test, iOS Simulator hoặc Android Emulator; ghi chú khám phá có mã phần tử quan sát OB- và bằng chứng EV- để người viết case dùng được mà không cần tự mở hệ thống; phát hiện quay về kiểm kê tính năng, sổ rủi ro và thành case. Bắt buộc trước khi viết case cho tính năng RR1/RR2; dùng khi user nói "khám phá", "explore", "đi thử tính năng", "recon". English - chartered, time-boxed exploratory session producing reusable observation notes (OB-/EV- ids).
---

# Khám phá có charter

Khám phá **không** phải bấm thử cho có. Một phiên có charter, có giới hạn thời gian, và để lại ghi chú
mà người khác dùng được: người viết case (`pam-qc-test-planning`) lập danh sách phần tử quan sát từ
đó, người phân tích ảnh hưởng (`pam-qc-data-impact`) lấy điểm tiêu thụ từ đó.

Kỹ thuật tham khảo: skill `exploratory-testing` (SBTM, heuristics) nếu có. Hạng RR và 14 chiều test:
`pam-qc-risk-model` ([references/risk-model.md](../pam-qc-risk-model/references/risk-model.md)).

## Khi nào bắt buộc

| Tình huống | Khám phá |
|---|---|
| Tính năng `RR1` / `RR2` (hạng tra từ sổ rủi ro), trước khi viết case | **bắt buộc**, một phiên trở lên |
| Dự án mới, kiểm kê tính năng chưa có | bắt buộc, mỗi khu vực một charter |
| Bug khó tái hiện, hành vi lạ thấy khi test | nên, charter hẹp quanh hành vi đó |
| `RR3` / `RR4` | không bắt buộc |

## BẮT BUỘC 1 — Charter trước khi mở hệ thống

Viết charter **trước** khi bấm cái đầu tiên. Không có charter ⇒ không phải phiên khám phá.

```
### CH-01 Khám phá đổi điểm lấy voucher
- Mục tiêu: tìm cách điểm hoặc voucher bị trừ / cộng sai khi đổi, huỷ, đổi lại
- Phạm vi: màn Đổi quà, Ví điểm, Lịch sử điểm; vai Hội viên, vai Quản trị · Ngoài: thanh toán
- Tầng / công cụ: UI qua trình duyệt test · ANDROID qua emulator (chạy tay, có người xem)
- Môi trường: STG — host đã khai trong README dự án
- Thời lượng: 45 phút (dừng khi hết giờ, kể cả đang dở)
- Heuristics: CRUD trên từng thực thể · biên số dư · lặp và huỷ giữa chừng · đổi vai · thời gian
  (hạn voucher) · mất mạng giữa lúc ghi
- Nguồn đã đọc trước: ticket, tài liệu, bản đồ dữ liệu, bug cũ cùng vùng
```

- **Mục tiêu** là một câu hỏi về rủi ro, không phải "kiểm tra màn X".
- **Phạm vi** ghi cả phần **ngoài** phạm vi.
- **Thời lượng** cố định (30–90 phút). Hết giờ thì dừng, ghi phần chưa đi vào "Chưa đi".
- **Heuristics** chọn từ 14 chiều test và danh mục tình huống kẻ gian / sự cố. Thao tác kiểu kẻ gian
  chỉ ở mức **quan sát bề mặt** (có ô nào, có mã nào lộ ra); tấn công thật là việc của vai riêng,
  có phạm vi được duyệt.

## BẮT BUỘC 2 — Môi trường và an toàn

- **Chỉ DEV/STG**, chỉ host đã khai ở README dự án. Host Production hoặc host lạ ⇒ dừng, báo user;
  không lách bằng công cụ khác.
- Web có đăng nhập ⇒ trình duyệt test của deployment; agent tự đăng nhập bằng **tên biến** tài khoản
  test do launcher nạp. Không nhờ user đăng nhập hộ; không gõ giá trị secret; không đọc ô mật khẩu,
  cookie, token.
- App iOS ⇒ iOS Simulator. App Android, mini app ⇒ Android Emulator + `adb`/Appium. Đường chạy theo
  bảng nền tảng × đường chạy trong README dự án.
- **Máy ảo chưa có lớp chặn Production ở mạng ⇒ chỉ khám phá tay, có người xem**; không chạy script
  tự động trên máy ảo. App trỏ host Production ⇒ dừng.
- Dữ liệu tạo ra trên STG để nguyên, không đề xuất dọn. Tài khoản và khách test dùng chung thì giữ chỗ
  trước trên bảng việc (nếu có), để không giẫm phiên khác.
- Không thao tác ghi trên Production dưới mọi hình thức.

## BẮT BUỘC 3 — Ghi chú khám phá dùng được

Lưu `<thư mục dự án>/reports/<KEY hoặc tên việc>-exploration-<YYYYMMDD>.md`. Người viết case đọc file
này **thay cho** việc tự mở hệ thống, nên mọi thứ họ cần phải nằm trong đó.

```
## CH-01 — ghi chú
Thời gian thật: 14:05–14:52 (47 phút) · build/phiên bản: <commit | build id | ngày deploy> · vai: Hội viên, Quản trị

### Phần tử quan sát
| Mã | Phần tử | Loại | Thấy ở | Ghi chú |
|---|---|---|---|---|
| OB-1 | Nút "Đổi ngay" trên thẻ quà | thao tác | EV-01 | bấm liên tục 2 lần mở 2 hộp xác nhận |
| OB-2 | Ô số lượng quà | ô nhập | EV-02 | nhận số âm ở client, server trả lỗi chung |
| OB-3 | Màn Lịch sử điểm | điểm tiêu thụ | EV-03 | hiện dòng trừ điểm ngay sau khi đổi |

### Bằng chứng
| Mã | File | Chứng minh gì |
|---|---|---|
| EV-01 | `CH-01_EV-01_double-confirm.png` | hai hộp xác nhận cùng mở |
| EV-02 | `CH-01_EV-02_qty-negative.json` | request số lượng -1, response 400 không nói field |

### Nghi vấn lỗi
- NV-1: đổi 2 lần liên tiếp có thể trừ điểm hai lần [observed EV-01] — chưa tái hiện, cần case CONC/ABUSE

### Câu hỏi / chỗ tài liệu không nói
- Huỷ quà đã đổi có hoàn điểm không — không thấy nút huỷ ở vai Hội viên [observed EV-04]

### Chưa đi
- Vai Thu ngân — hết giờ · ANDROID — máy ảo chưa cài bản build
```

- Mỗi phần tử có **mã `OB-`**, mỗi bằng chứng có **mã `EV-`**; mã giữ nguyên khi chuyển sang bộ case.
  Loại phần tử: màn, thao tác, ô nhập, trạng thái, thông báo, API, điểm tiêu thụ.
- Mọi điều ghi lại mang nhãn nguồn `[observed EV-xx]`. Quan sát là **bằng chứng**, không phải
  expected: điều hệ thống đang làm có thể chính là bug.
- Bằng chứng là file thật (ảnh, JSON request/response, log). Bắt request/response cho thao tác ghi để
  phân biệt API sai với UI hiển thị sai.
- `NV-` (nghi vấn lỗi) là **ứng viên BUG chưa tái hiện**, không phải loại phát hiện riêng. Tái hiện có
  ảnh khoanh lỗi ở bước thực thi thì thành BUG; không tái hiện được thì ghi là chưa xác nhận. Chỗ tài
  liệu không nói hoặc mâu thuẫn thì ghi ở mục câu hỏi (GAP/CONFLICT), không ghi thành `NV-`.
- Ghi chú không chứa giá trị tài khoản, token, link upload hay dữ liệu cá nhân của khách.

## BẮT BUỘC 4 — Phát hiện quay về sổ và thành case

Kết thúc phiên, mỗi phát hiện đi tới đúng một chỗ:

| Phát hiện | Đi tới |
|---|---|
| Màn / thao tác / vai / trạng thái / kênh chưa có trong kiểm kê | thêm dòng **đề xuất** vào kiểm kê tính năng của dự án |
| Tính năng chưa có trong sổ rủi ro | đề xuất cho `pam-qc-risk-model` (tạm coi `RR1`) |
| Điểm tiêu thụ mới | thêm vào bản đồ dữ liệu dạng đề xuất (`pam-qc-data-impact`) |
| Phần tử quan sát trong phạm vi task | danh sách phần tử quan sát của bộ case (`pam-qc-test-planning`) → case, câu hỏi, hoặc `OUT:` kèm lý do |
| Nghi vấn lỗi | case đối chứng (`TENTATIVE` nếu chưa có oracle có thẩm quyền) |
| Chỗ tài liệu không nói | đề xuất câu hỏi cho BA, kèm đề xuất mặc định (không phải oracle) |

Phần giao việc của phiên:

```
Khám phá CH-01: 47/45 phút · 12 OB · 9 EV · 2 nghi vấn lỗi · 3 câu hỏi
Đã đưa về: kiểm kê +3 dòng đề xuất · sổ rủi ro +1 đề xuất · bảng phần tử quan sát 12/12
Chưa đi: vai Thu ngân (hết giờ), ANDROID (thiếu bản build)
```

## Không làm

- Không viết case thay người viết case, không kết luận PASS/FAIL trong phiên khám phá.
- Không log bug từ phiên khám phá khi chưa tái hiện.
- Không kéo dài phiên quá thời lượng để "đi cho hết"; mở charter mới.
- Không nhờ user đăng nhập, không mở Production.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
