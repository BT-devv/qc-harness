---
name: pam-qc-handoff
description: Bàn giao và resume QC bằng versioned artifacts, provenance và revalidation; dùng khi kết thúc phiên hoặc tiếp tục task cũ.
---

# QC handoff

Đọc [`EVIDENCE_AND_PROVENANCE.md`](../pam-harness/references/EVIDENCE_AND_PROVENANCE.md); dùng storage/resume validator trong `qc_harness.qc_team`. Giữ append-only revision và source hash; không rewrite history/feedback/db/checkpoint.

Handoff: WHAT_DONE, WHAT_NOT_DONE, DECISIONS, OPEN_QUESTIONS, EVIDENCE, RISK, NEXT_ACTIONS, HANDOFF_SOURCE_HASH, REVALIDATE_ON_NEXT_SESSION. Ghi chính xác command/test kết quả thực chạy, NOT_RUN/BLOCKED và runtime limits; không cộng design/mock/app khác loại.

Resume từ artifact và hashes, revalidate stale source/approvals/env/build/role/flags/API/selectors; cần session preflight/evidence mới trước conclusion. Promote stable knowledge phải review, không tự chuyển observation thành rule.

Sau handoff, câu trả lời cuối cho user là thẻ kết quả ngắn (dự án · KEY — verdict, kết quả một câu, case, bug, tracker, việc cần user, chi tiết) theo `pam-qc-lead` mục "thẻ kết quả"; trường "Chi tiết" trỏ tới file handoff.

Yêu cầu nâng cấp hiện tại chỉ local; không Drive upload hay sửa PROJECT_CONTEXT của sáu source projects. Sync trong tương lai chỉ khi task/approval cho phép, kiểm company owner/parent/content readback và registry theo policy. Upload thành công không chứng minh remote readback hay Hermes ingest. Không xóa bản gốc hoặc mở public sharing.


## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
