---
name: pam-qc-system-impact
description: Phân tích dependency, shared state và risk-based regression cho thay đổi QC; dùng khi feature có tác động qua module, role, channel hoặc integration.
---

# System impact

Đọc [`ROLE_CONTRACTS.md`](../pam-harness/references/ROLE_CONTRACTS.md); lưu IMPACT_GRAPH theo `qc_harness.qc_team` contract. Mỗi node/edge giữ node_id/module, edge_type, reason, source_ref, confidence, risk, verification_status; không biến graph inferred thành verified implementation.

Trace upstream trigger → UI/API/service → DB/state/event/job → integration → downstream/report/accounting/notification → rollback/retry. Kiểm actor/role/channel/tenant/branch/data owner, timing/cache/eventual consistency, partial failure/duplicate/race, RBAC và NFR.

Phân loại DIRECT/INDIRECT/SHARED_STATE/INTEGRATION/CROSS_CHANNEL/NFR. Money/refund/inventory/loyalty/invoice/permission cần cross-module, data reconciliation và rollback constraints. Chọn targeted regression theo scope/risk/budget; full regression cần scope tương ứng.

Ghi assumption và unanswered dependency riêng, source authority/scope trước confidence. Không áp rule của dự án này sang dự án khác. Edge chưa xác minh là proposal cần review.


## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
