---
name: pam-tracker-reconciliation
description: Đối soát một việc/lỗi được nêu (từ chat, email, bug retest) với issue thật trên tracker — trích mã issue, tra đúng issue, tìm trùng, đọc trạng thái, chặn tạo ticket trùng; mặc định chỉ đọc. Dùng ở bước load_bug_context / load_issue_report và trước khi tạo bất kỳ ticket mới nào. English - reconcile a reported work item or defect against the tracker (Jira, Linear, GitHub Issues) before creating anything.
---

# Đối soát tracker

## Luật an toàn

1. **Chỉ đọc mặc định.** Tạo/sửa ticket cần đúng quy trình ghi của deployment (và duyệt nếu là ticket mới).
2. **Không bao giờ nói "chưa có ticket" khi chưa tra được.** Tracker không truy cập được ⇒ `NOT_VERIFIED`.
3. **Truy nguồn:** mỗi kết luận trích nguồn (tin nhắn / comment nào, mã issue nào).

## Đầu vào

- `candidate`: việc/lỗi cần đối soát (tóm tắt, nguồn, người báo).
- `project_id`: dự án canonical — prefix tracker lấy từ cấu hình deployment, không đoán.
- `extracted_keys`: mã issue trích được (regex `\b[A-Z][A-Z0-9]{1,9}-\d+\b` và URL issue của tracker).

## Đầu ra — một trong 9 trạng thái

| Trạng thái | Nghĩa |
|---|---|
| `NEW_TASK` | đã tra đủ, không có issue nào khớp ⇒ được soạn ticket mới |
| `EXISTING_ISSUE` | có issue đang mở phủ đúng việc |
| `UPDATE_REQUIRED` | có issue, nhưng nguồn mới bổ sung phạm vi/bằng chứng ⇒ thêm comment |
| `FOLLOW_UP` | issue đang bị chặn / chờ người khác |
| `CLARIFICATION_REQUIRED` | mơ hồ, không khớp chắc chắn được |
| `INFORMATION_ONLY` | trao đổi không cần ticket |
| `COMPLETED` | issue đã Done/Closed |
| `NOT_RELEVANT` | không thuộc backlog dự án |
| `NOT_VERIFIED` | không truy cập được tracker |

Kèm: `matched_issues` (key, tóm tắt, status, assignee, độ giống), `duplicate_risk` (0–1),
`recommended_action` (link issue có sẵn | thêm comment | soạn ticket mới | không làm gì).

## Các bước

1. **Trích mã** từ nguồn và cả thread xung quanh (skill `pam-thread-investigator` nếu nguồn là chat).
2. **Tra đúng mã** đã trích; so chủ đề của việc với tiêu đề + mô tả issue.
3. **Không có mã ⇒ tìm theo nội dung** trong issue đang mở của dự án: từ khoá chính, màn hình,
   endpoint, mã đối tượng; xếp theo độ giống.
4. **So phạm vi và trạng thái:** cùng phạm vi hay yêu cầu mới; status hiện tại; lịch sử trạng thái.
5. **Kết luận** một trạng thái ở bảng trên; nêu rõ đã tra những gì.

## Ví dụ

- Tin nhắn chứa hai link issue ⇒ trích cả hai, tra cả hai ⇒ `EXISTING_ISSUE`; **không** tạo ticket mới.
- "Sửa trạng thái sản phẩm ở chi nhánh, bạn A đang xin card" ⇒ **sai** nếu tạo ticket ngay; đúng là tìm
  issue cùng chủ đề trước, rồi soạn nháp chờ duyệt.

## Checklist

- [ ] Không có lệnh ghi nào
- [ ] Mã trích được đều đã tra
- [ ] Tracker không truy cập được ⇒ `NOT_VERIFIED`, không phải `NEW_TASK`
- [ ] Ứng viên trùng có điểm giống + lý do
