# Workflow và quality gates

Luồng mục tiêu: NEW → DISCOVERY → SOURCE_RECONCILIATION → RUNTIME_RECON (khi cần/được phép) → CLARIFICATION → SCOPE_READY → IMPACT_ANALYZED → PLAN_REVIEWED → CASES_REVIEWED → EXECUTION_READY → RUNNING → RESULT_REVIEW → REPORTED → HANDOFF.

Nhánh: BLOCKED, PARTIALLY_READY, AWAITING_APPROVAL, STALE, NEEDS_RECONCILIATION, CANCELLED. Transition/gate code tại `qc_harness/qc_team/workflow.py` và `gates.py` là hợp đồng thực thi; không đổi state chỉ bằng sửa Markdown.

| Gate | Điều kiện / output | Khi chưa đủ |
|---|---|---|
| A — intake/readiness | Project, goal, in/out scope, actor/channel, environment intent, oracle hoặc exploratory charter, constraints/dependencies; discovery trước câu hỏi | Clarification BLOCKING / NON_BLOCKING / CAN_BE_RESOLVED_BY_DISCOVERY; scope con rõ được đi tiếp |
| B — source reconciliation | Rule As-Is/To-Be, source locator/hash, authority, effective scope, approval và conflict | UNKNOWN/CONFLICT/OUTDATED không thành expected confirmed |
| C — scope/impact | Risk, modules/edges có reason/source/confidence, exclusions/dependencies | Money/permission/inventory/invoice cần cross-module + reconciliation/rollback constraints |
| D — plan/cases | Test basis/version, objective/layers/fixture/data/risk/priority/stop-resume, linked AC/oracle/revision, review | Case mới là NOT_RUN; duplicate/unsupported expected cần sửa |
| E — preflight | Mỗi session: URL/env/tenant/build/role/flags/API/selectors/connection/fixture/integration/requirements với timestamp/source | MATCH / DRIFT_DETECTED / INSUFFICIENT_EVIDENCE; drift ảnh hưởng case → STALE/BLOCKED quay B–D |
| F — execution/evidence | Actual và action log trên target, case revision/oracle, run/session/build-bound evidence, checksum, cleanup | PASS chỉ nếu assertion kiểm được và đủ evidence; lỗi hạ tầng → INFRA_ERROR |
| G — review/handoff | Independent evidence review, counterevidence, exact scope/limitations, versioned handoff | Không tự nâng claim hoặc che phần NOT_RUN |

Exploratory không cần full AC; cần bounded charter, authorized DEV/STG, quan sát, risk và side-effect limit. Quan sát As-Is không tự định nghĩa To-Be. TEST_DESIGN_ONLY không cần live environment readiness để thiết kế, nhưng không được tạo application PASS.

Nguồn mới chỉ được ưu tiên khi đúng scope và có authority/approval/effective evidence; không dùng mtime, tên FINAL, RELEASE hoặc code/UI hiện tại để tự quyết expected. User correction làm trigger đối soát, không chứng minh Jira live status.

Coverage báo riêng numerator/denominator và traceability: confirmed AC design, automated, executed, passed; không cộng static analysis, design, script validation, app execution, Jira/Drive readback thành một số.

TEST_DESIGN_ONLY có nhánh CASES_REVIEWED → RESULT_REVIEW với result receipt NOT_RUN; không cần chạy runtime để bàn giao thiết kế. `revalidate_cases` trả các case revision STALE/BLOCKED khi fingerprint đổi, giữ nguyên expected/oracle. `risk_domains` khai báo MONEY/REFUND/INVENTORY/LOYALTY/INVOICE/PERMISSION; keyword tiếng Việt/Anh là lớp bổ sung, không thay impact analysis của Lead.
