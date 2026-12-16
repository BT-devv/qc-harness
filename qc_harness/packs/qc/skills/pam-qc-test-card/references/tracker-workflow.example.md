# Cấu hình tracker cho /test-card — MẪU

Copy sang `<deployment>/config/tracker-workflow.md` và sửa cho đúng tracker của bạn. Skill
`pam-qc-test-card` đọc file này ở bước 1, 2, 4, 6, 7. Không ghi token hay mật khẩu vào đây.

## Tool

| Việc | Tool / lệnh | Ghi chú |
|---|---|---|
| Đọc ticket (mô tả, comment, link, attachment, changelog) | `<tool đọc, vd. jira_get_issue / gh issue view / linear issue get>` | lấy cả changelog |
| Tìm ticket | `<tool search>` | |
| Tải attachment | `<tool tải file>` | |
| Comment | `<tool comment>` | Markdown hay wiki markup? |
| Đính kèm file | `<tool hoặc lệnh upload>` | giới hạn số file / dung lượng |
| Chuyển trạng thái | `<tool transition>` | chọn theo **tên status đích**, không theo id (id có thể đổi nghĩa theo loại issue) |
| Tạo bug / bug con | `<tool tạo issue>` | |
| Log thời gian (worklog) | `<tool log work>` / không có | chỉ ghi số đo thật, định dạng thời lượng tracker nhận |
| Truy vấn card rời "đang test" trong N ngày | `<câu truy vấn>` | dùng cho cổng hồi quy chéo card (6c.2) |
| Dry-run | có / không | có thì luôn chạy dry-run trước |

Link upload tạm thời (nếu cách đính kèm cấp link dùng một lần) là secret: không ghi vào log, report, comment.

## Prefix → dự án

| Prefix | Dự án (thư mục) |
|---|---|
| `SHOP` | `projects/shop` |

## Status

| Nhóm | Status |
|---|---|
| Chờ QC (được test) | `QC TO DO`, `Ready for QA` |
| Đang test | `Test In Progress` |
| Dev chưa xong | `To Do`, `In Progress`, `Pending` |
| Giai đoạn BA (chưa tới QC) | `Open`, `Analyzing` |
| Đã qua QC | `Done`, `In Review` |

## Transition

| Ý định | Từ → đến | Ai được gán sau đó |
|---|---|---|
| Bắt đầu test | Chờ QC → Đang test | QC |
| PASS | Đang test → `<status sau PASS>` | `<theo luồng dự án>` |
| FAIL | Đang test → `<status trả dev>` | dev đã fix |

Status nào là "đường một chiều" (không quay lại được) thì ghi ở đây để agent không chuyển vòng.

## Định dạng comment

Markdown / wiki markup. Bẫy định dạng đã gặp (vd. `{tên}` thành macro, `_` thành in nghiêng): …
