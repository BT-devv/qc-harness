---
name: pam-qc-requirement-gate
description: Đối soát As-Is/To-Be và source authority cho QC; dùng khi expected chưa rõ, CR mới, user correction hoặc nguồn xung đột.
---

# Requirement readiness

Đọc [`WORKFLOW_AND_GATES.md`](../pam-harness/references/WORKFLOW_AND_GATES.md) và [`EVIDENCE_AND_PROVENANCE.md`](../pam-harness/references/EVIDENCE_AND_PROVENANCE.md). Giữ rule_id, as_is, to_be, source_refs, conflict, oracle_status, last_verified_at; mỗi source có project/scope, path+line/page, hash/version, observed_at, authority và approval evidence.

Requirement/PO decision/CR là contract mong muốn; code/log/UI/API chỉ là implementation. Không dùng testcase cũ, mtime hoặc tên FINAL/RELEASE để tự chọn oracle. CR mới phải đúng scope và có hiệu lực; chưa đủ thì lưu CONFLICT/UNKNOWN và xin đúng quyết định còn thiếu.

Dùng VERIFIED_FACT, REPORTED_FACT, INFERENCE, HYPOTHESIS, UNKNOWN, CONFLICT, OUTDATED với scope/time cụ thể. Kiểm contradiction, missing premise, invalid inference, state/invariant và alternative explanation. Tách FACT/INTERPRETATION/HYPOTHESIS/OPEN_QUESTION trong decision ledger; không cần ghi chain-of-thought.

User correction nói đã tạo issue phải trigger đối soát history/Jira read-only khi có quyền; không tin text cũ để đề xuất duplicate. Rule chưa chốt rounding/quota/permission chỉ thành clarification; không tạo formal expected giả. MD/TXT supported không có nghĩa PDF/Excel/Word/CSV đã đọc.


## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
