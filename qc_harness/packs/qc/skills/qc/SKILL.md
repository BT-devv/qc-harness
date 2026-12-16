---
name: qc
description: Điều phối công việc QC theo loại nhiệm vụ (feature test, bug retest, issue triage, system discovery, regression, smoke, điều tra chung); ghi routing có cấu trúc, chỉ chạy bước cần thiết, phân biệt requirement đã xác minh với hành vi quan sát.
---

# QC

Mở, **đóng từng bước** và đóng task theo skill `pam-harness` (`pam task open`, **`pam task step`**, `pam task close`). `pam task step` là bắt buộc: `close` từ chối verdict khi `data_impact_analysis` chưa đóng, hoặc mức `FULL` mà `case_review` chưa đóng — gate chỉ chạy khi có ai gọi đóng bước. Chỉ cần xem plan thì dùng `python3 -m qc_harness.qc_team route --project <ID> --task-id <KEY> --goal '<mục tiêu>' --type <TYPE> --rationale '<lý do>'` (ghi routing, không chạy gì).

Không ép mọi task qua đủ các bước; làm theo `next_step` và skill của từng bước trong plan, bỏ bước có state SKIPPED.

Phân loại intent thành FEATURE_TEST, BUG_RETEST, ISSUE_TRIAGE, SYSTEM_DISCOVERY, REGRESSION_TEST, SMOKE_TEST hoặc GENERAL_QC_INVESTIGATION. Mơ hồ thì làm bước READ_ONLY trước, chỉ hỏi khi tới `clarify_task` hoặc thiếu thông tin chặn (project). Đề xuất của model không phải transition; bước EXECUTION chỉ qua gate `qc_harness.execution`. Bằng chứng mới mâu thuẫn thì đánh giá lại, không giữ kết luận cũ. Lệnh shell/browser/tracker gọi trực tiếp không được code gate bảo vệ — không báo là đã được bảo vệ.

Kết luận dùng outcome của contract: retest FIXED/STILL_FAILING/NOT_REPRODUCIBLE/…; triage CONFIRMED_BUG/…/INSUFFICIENT_EVIDENCE; không có NOT_A_BUG. Báo cáo tách workflow status, test execution, conclusion, evidence quality và câu hỏi mở.

Một ticket "test/check card" ⇒ `pam-qc-test-card` (8 bước). Nhiều ticket hoặc chạy theo team ⇒ `pam-qc-lead`. Mọi comment/bug/report ⇒ mẫu của `pam-qc-reporting`. Lỗi được báo mà chưa rõ có ticket chưa ⇒ `pam-tracker-reconciliation`; bối cảnh nằm trong chat ⇒ `pam-thread-investigator`. Item lấy từ chat chỉ là giả thuyết, không phải requirement đã duyệt; mâu thuẫn với tài liệu/ticket thì giữ expected theo tài liệu.

Skill theo bước: intake mơ hồ → `pam-qc-intake`; oracle thiếu/xung đột → `pam-qc-requirement-gate`; **dữ liệu bị chạm (bắt buộc, trước test design và trước retest) → `pam-qc-data-impact`**; rủi ro liên module → `pam-qc-system-impact`; plan/case → `pam-qc-test-planning`; runtime → `pam-qc-execution`; evidence → `pam-qc-evidence-review`; resume/kết thúc → `pam-qc-handoff`.

**Quét mẫu anh em khi điều tra / log bug.** Ở dự án có source code, không dừng ở đúng màn/luồng người dùng vừa hỏi. Khoanh vùng được nguyên nhân trong source (FE/BE) ⇒ bắt buộc grep toàn repo tìm màn, modal, service, endpoint dùng chung mẫu logic hoặc chạm cùng thực thể dữ liệu, kiểm dữ liệu thật của các luồng anh em trên môi trường test, rồi ghi gộp vào ticket ngay từ lần đầu (chi tiết: `pam-qc-data-impact/references/method.md` mục "Quét mẫu code anh em" và `pam-qc-test-planning/references/missed-case-postmortem.md` Ca 07).

Không tự sửa requirement hay source code của project. Gate và evidence quyết định readiness; số case hoặc mock pass không chứng minh app PASS. PROD bị cấm. Ghi ra tracker/chat/cloud hay deploy theo quy trình ghi của deployment (dry-run trước, đọc lại sau).

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
