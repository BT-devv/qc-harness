---
name: pam-qc-evidence-review
description: Phản biện độc lập claim QC, evidence/hash và coverage nhằm chặn false PASS, stale proof và suy luận mock thành live.
---

# Independent evidence review

Đọc artifact/evidence gốc với source/hash/run/session/build/case revision; dùng validator `qc_harness/qc_team/evidence.py`. Review quan trọng P0/P1/money/permission/inventory/release phải độc lập tác giả; đổi role label không tạo independence.

Tìm cách bác bỏ claim: missing evidence, stale source, fake approval/readback, weak oracle, API 200/UI render thay business assertion, actual-only expected, static case counted executed, scope creep và leak. Root cause chỉ từ UI/API là hypothesis trừ khi có thêm bằng chứng.

Báo riêng STATIC_ANALYSIS, TEST_DESIGN, AUTOMATION_CODE_VALIDATION, APPLICATION_EXECUTION, JIRA_READBACK, DRIVE_READBACK. Offline 100% xanh không đổi application NOT_RUN hay release approval. Coverage phải có mẫu số và RTM; không hardcode 100%.

Lưu counterevidence/findings, downgraded claims và verdict NEEDS_REVISION/INSUFFICIENT_EVIDENCE khi cần. Contradictory worker outputs giữ cả hai, NEEDS_RECONCILIATION. Fixture reviewer chỉ là test data, không là signoff thật.


## Reviewer gate trước execution (bước `case_review`)

Vai khác với phần trên: ở đây **chưa chạy gì**, reviewer soát **độ phủ của bộ case so với impact
analysis**, không soát evidence. Định nghĩa vai đầy đủ:
[pam-qc-evidence-review/references/impact-coverage-reviewer.md](references/impact-coverage-reviewer.md).

Bước `case_review` trong `PLAYBOOKS` của **FEATURE_TEST** và **REGRESSION_TEST**, điều kiện
`impact_full=True` — fact này do **code** đặt từ mức đã tính ở `data_impact_analysis`, không nhận
khai từ host. Nên: **mức `FULL` thì bắt buộc, mức `LIGHT` thì `SKIPPED`** và người viết tự self-check.

Ba câu reviewer phải trả lời: điểm tiêu thụ nào chưa có case · ô nào trong ma trận chưa có case hoặc
câu hỏi · invariant nào chưa được kiểm bằng số.

Fact phải khai khi đóng bước — thiếu là bị từ chối:

| Fact | Nội dung |
|---|---|
| `reviewer_id` | ai review; **phải khác** `case_author` — đổi nhãn vai không tạo độc lập, và code kiểm |
| `review_verdict` | `ACCEPT` hoặc `NEEDS_REVISION` |
| `reviewed` | đã đọc những gì (ticket, impact-analysis.md, map, bộ case) |
| `gaps` | thiếu sót cụ thể; rỗng được khi `ACCEPT`, **bắt buộc có** khi `NEEDS_REVISION` |
| `reviewer_invocation` | **bằng chứng reviewer đã chạy trong context riêng**: id lần gọi subagent, đường dẫn transcript, hay mã run. Phải tra lại được — `'subagent'`, `'đã gọi'`, `'agent'` bị từ chối |

`reviewer_invocation` là chỗ chứng minh **review thật sự chạy ở nơi khác**, không phải cùng một
context đổi nhãn vai. Code kiểm nó có trỏ tới đâu được không, không kiểm nội dung bên trong — nhưng
một id tra lại được là thứ không thể bịa mà không bị phát hiện khi ai đó mở ra xem.

**Tối đa một vòng trả lại.** `NEEDS_REVISION` lần đầu mở lại `test_design`. Lần hai thì thiếu sót
vào `report()['case_review']['unresolved_gaps']` và task **đi tiếp** — reviewer không chặn QC mãi.
Số vòng ở `run_log()['review_returns']`.

Không tính là thiếu: case `BLOCKED` vì câu hỏi mở chưa có trả lời (đúng cách làm, miễn là chỉ chặn
case phụ thuộc nó), và điểm tiêu thụ được bỏ **có lý do viết ra**.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
