# Evidence và provenance

## Source register

SourceRef bắt buộc giữ kind, project, path/URI, line/page, version/hash, observed_at, authority, confidence và scope/approval status. `rule_ids` ràng buộc source với rule cụ thể; duplicate ID, conflicting active rules và superseded oracle bị chặn. Approval metadata trong synthetic fixture là precondition của test, không phải quyết định PO hay grant được phát hành. Requirement là mong muốn/contract; code/log/UI/API là implementation observation. Testcase cũ không override requirement. Không paste secret, raw private DM hoặc database payload vào artifacts.

Nhãn: VERIFIED_FACT, REPORTED_FACT, INFERENCE, HYPOTHESIS, UNKNOWN, CONFLICT, OUTDATED. VERIFIED_FACT luôn có scope và thời điểm; các nhãn khác không tự trở thành oracle confirmed.

Knowledge adapter hiện tại đọc MD/TXT; PDF/DOCX/XLSX/CSV chưa được parser đọc thì ghi UNSUPPORTED/NOT_READ. Tồn tại file không chứng minh đã đọc nội dung. Không mở rộng context.json hoặc nguồn quyền chỉ để làm demo.

## Run evidence

Mỗi run giữ run_id, session_id, task_id, timezone/timestamp, project/env/tenant/build/role/flags, scoped testcase + revision, data reference, action log, expected/actual, evidence reference và hash, reviewer/status, cleanup notes. Fingerprint không chứng minh environment được phép; authorization là điều kiện độc lập.

Status: PASS, FAIL, BLOCKED, NOT_RUN, INCONCLUSIVE, NOT_APPLICABLE, INFRA_ERROR. Empty evidence, thiếu run/build binding, stale session, chưa thực thi hoặc oracle chưa duyệt phải chặn PASS. Screenshot UI render/API 200 chỉ có ý nghĩa nếu đúng assertion cần chứng minh.

| Loại báo cáo | Chứng minh | Không suy ra |
|---|---|---|
| STATIC_ANALYSIS | Code/doc review trong scope | Runtime correctness |
| TEST_DESIGN | Cases/RTM/review | Đã chạy test |
| AUTOMATION_CODE_VALIDATION | Lint/unit/mock/fixture | App DEV/STG PASS |
| APPLICATION_EXECUTION | Exact target + oracle + actual/evidence | Full release approval ngoài scope |
| JIRA_READBACK | Issue fields tại lúc đọc | Tự tạo/sửa/transition |
| DRIVE_READBACK | Remote file/owner/parent/content đã đọc lại | Hermes ingest |

Legacy loopback engine kết quả xanh được adapter phân loại AUTOMATION_CODE_VALIDATION. Simulated reviewer/approval trong fixture không bao giờ được dùng làm authorization thật. No evidence on legacy PASS không đáp ứng V3 application evidence contract.

## Audit và resume

Append-only versioned artifacts giữ checksum, ownership và history; không overwrite để sửa lịch sử. Reviewer kiểm file/hash gốc, source conflicts, false coverage, privacy và missing gates. Handoff gồm WHAT_DONE, WHAT_NOT_DONE, DECISIONS, OPEN_QUESTIONS, EVIDENCE, RISK, NEXT_ACTIONS, HANDOFF_SOURCE_HASH, REVALIDATE_ON_NEXT_SESSION. Session mới luôn cần preflight mới; build/flags/API/selectors khác phải reconcile trước khi kết luận.

## Semantic receipts và trust boundary

Structural `validate` không cấp receipt. Workflow cần receipt đúng stage/task/artifact hash; result receipt chỉ tạo sau khi kiểm case/source review, session/preflight, target category, observed action và proof hash. Coverage mặc định loại mọi Result chưa có receipt. Cả FAIL/INCONCLUSIVE có executed=true cũng phải đủ proof; OFFLINE không thành application execution.

Các contract/receipt là guard trong chương trình Python tin cậy, không phải xác thực danh tính reviewer hay sandbox chống code tùy ý trong cùng process. Live action vẫn cần cryptographic ApprovalGrant qua policy hiện có; không nhận chuỗi approval tự khai. Local callback phải hợp tác với capability checks/cancellation. Memory promotion tự động và auth reviewer ngoài process chưa triển khai.

Storage serialize trước khi publish, fsync file tạm rồi link exclusive; serialization lỗi không để revision final dở dang. Không overwrite history; hardlinks cần filesystem hỗ trợ. Crash trước publish có thể để file `.revision-*` mồ côi: ghi nhận để review, không xóa backup/history tự động. Hash chain phát hiện thay đổi revision trước; đây không phải immutable external audit service.
