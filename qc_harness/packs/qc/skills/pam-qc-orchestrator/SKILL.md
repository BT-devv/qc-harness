---
name: pam-qc-orchestrator
description: Điều phối nhiều QC workstream bằng project isolation, bounded budgets, artifact ownership và fan-in có provenance; dùng khi task có các nhánh độc lập đáng để delegate.
---

# QC orchestration

Đọc [`ROLE_CONTRACTS.md`](../pam-harness/references/ROLE_CONTRACTS.md) và API `qc_harness/qc_team/delegation.py` trong package `qc_harness`. FAST dùng một agent; STANDARD một Lead + specialist/reviewer khi cần; DEEP lập work graph; EXECUTION serialize shared state.

Tạo một TaskEnvelope/worker với task/project/role/objective/scope, read_paths, allowed_tools/actions, source_refs, expected_artifacts, deadline/token/retry budget, dependencies, stop_conditions, reviewer. Context tối thiểu, không dump DB/thread hoặc memory project khác. Worker không có quyền rộng hơn parent.

Chỉ fan-out independent read/analysis, default 2–3 worker tối đa. Lock cùng artifact mutable, tenant/payment/inventory resource; một Lead và một writer/artifact. Không lặp phân tích của worker trong manager.

Fan-in TaskResult cùng source/time/provenance; giữ cả output mâu thuẫn ở NEEDS_RECONCILIATION. Cost/token chỉ khi đo được. Timeout/failure có bounded retry/cancel, không rewrite history. Local Python threads không phải native model agents; native runtime thiếu thì ghi SEQUENTIAL_LOCAL và chạy thật tuần tự. Không tuyên bố runtime integration chưa chạy.


## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
