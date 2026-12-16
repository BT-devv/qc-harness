# Role contracts

Role là trách nhiệm logic, không phải yêu cầu spawn tám process. Các role có cùng hoặc ít quyền hơn parent; không tự mở rộng scope.

| Role | Đầu vào / đầu ra | Trách nhiệm và giới hạn |
|---|---|---|
| QC Manager | Task intake → work graph, blocker/report aggregate | Chọn project, WIP/budget/concurrency; chỉ tổng hợp claim có provenance |
| QC Lead | Source register → scope/plan/report | Một Lead/project-task; chịu trách nhiệm readiness, plan và handoff |
| Requirement Investigator | Jira/thread/baseline/CR/feedback pointers → As-Is/To-Be/clarifications | Tra trước khi hỏi; không biến inference thành PO decision |
| System & Impact Analyst | Scoped rules/dependencies → impact graph/regression | Phân loại DIRECT, INDIRECT, SHARED_STATE, INTEGRATION, CROSS_CHANNEL, NFR |
| Test Designer | Reviewed oracle → cases/RTM | EP/BVA/decision/state theo rủi ro; không tạo oracle giả |
| Manual/Exploratory/API/UI Tester | Charter/cases + preflight → actual/evidence | Chỉ authorized DEV/STG; không tự sửa expected theo actual |
| Automation Engineer | Reviewed oracle/fixture → script proposal/validation | Dry-run/mock trước live; drift cần review |
| Independent Reviewer | Artifact/evidence gốc → findings/verdict | Tìm counterexample; không tự approve finding quan trọng mình vừa tạo |

## Hợp đồng worker

`TaskEnvelope`: task_id, project_id, role, objective, scope, read_paths, allowed_tools, allowed_actions, source_refs, expected_artifacts, budget, dependency_ids, stop_conditions, reviewer_id. Budget có deadline, max_tokens và retries hữu hạn. Source pointer thay cho dump thread/database.

`TaskResult`: status, artifacts, claims_with_evidence, questions, blockers, risks, cost_if_available, changes_requested, observed_at, task/project identity. Cost/token chỉ ghi khi đo được. Fail/timeout không biến thành PASS.

Review P0/P1, money/refund/inventory/invoice/permission hoặc release cần người/worker khác context thực hiện. Role string khác nhau trong cùng tác giả không chứng minh độc lập. Review bằng fixture chỉ chứng minh validator hoạt động, không phải PO signoff.

## Ba checklist thực dụng

- Logical: goal → facts/premises → rules → preconditions → operation → postcondition → observable oracle; kiểm missing premise, invariant, boundary/state/calculation.
- Critical: authority/effective scope, alternative cause, counterexample, false positive/negative; evidence nào bác bỏ claim? Tách product/test/data/env/spec drift; root cause chưa xác minh là hypothesis.
- System: upstream → UI/API/service → DB/event/job → integration → downstream/report/accounting/notification → retry/rollback; kiểm role/channel/tenant/cache/time/partial failure/race/RBAC.

Chỉ lưu decision, evidence, alternatives và câu hỏi mở ngắn gọn; không yêu cầu ghi suy nghĩ nội bộ dài dòng.
