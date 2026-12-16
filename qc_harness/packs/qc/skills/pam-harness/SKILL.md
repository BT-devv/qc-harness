---
name: pam-harness
description: Hợp đồng làm việc với Pam cho mọi agent host; mở task, truy xuất kinh nghiệm đã kiểm chứng, đóng task có evidence và nêu bài học. Dùng ở đầu và cuối mỗi task QC/BA.
---

# Pam harness

Luồng: Task → Context → Knowledge/Experience Retrieval → Planning → Skills/Workflow → Tools → Execution → Verification → Evidence → Learning.

## Mở task

`pam task open --project <ID> --goal '<mục tiêu>' --host <tên host> --actor <host>:<định danh phiên> [--type <TYPE> --rationale '<lý do>']`

`--actor` là tác giả của mọi bài học trong task; hai phiên khác nhau phải khác định danh, vì người review không được trùng tác giả.

Đọc từ kết quả: `routing`, `plan`, `next_step`, `context.memory`, `context.documents`, `policy`, `valid_outcomes`. Status BLOCKED nghĩa là thiếu thông tin: hỏi lại, không đoán project. `context.chat` khác FRESH thì nói rõ dữ liệu Chat có thể cũ.

## Dùng tri thức

- `context.memory.items`: guidance đã được người duyệt, luôn `usable_as_test_oracle=false`. Đọc nguồn trích dẫn trước khi áp dụng.
- `withheld`: mục bị giữ lại kèm lý do (SOURCE_CHANGED, CONFLICTED, OUTDATED…). Không dùng lại chúng.
- `context.documents`: con trỏ tới tài liệu nguồn. Expected behaviour chỉ lấy từ nguồn có thẩm quyền, không từ memory.
- Cần thêm: `pam memory search --project <ID> --query '<từ khóa>'`.

## Chạy test

Chỉ qua `python3 -m qc_harness.execution request …`. PROD luôn bị cấm; host lạ bị chặn. Lệnh gọi trực tiếp không được gate bảo vệ, không báo là đã được bảo vệ.

## Bàn giao giữa các agent

`handoff` trong kết quả `task open` cho biết trạng thái: `CREATED` (task mới), `RESUMED` (tiếp tục task đã có, đọc `next_actions` và `open_questions`) hoặc `NOT_ENABLED` (project chưa bật task state, bỏ qua mục này).

- Xem lại: `pam task show <TASK_ID>`. Trường `drift` khác rỗng nghĩa là sổ task và handoff đang lệch.
- Ghi tiến độ: `python3 -m qc_harness.state update <PROJECT> <TASK_ID> --expected-version <N> --agent <host>:<định danh phiên> --complete '…' --next '…'`. Gặp `VERSION_CONFLICT` thì đọc lại rồi áp dụng lại, không ép ghi.
- Task kết thúc bằng `pam task close`, không đặt `DONE` qua `qc_harness.state`.
- `pam task reconcile` báo chỗ lệch, không tự sửa. Việc chạy lại `open` hoặc `close` với cùng task sẽ hoàn tất phần còn dở.

## Đóng task

`pam task close <TASK_ID> --outcome <OUTCOME> --evidence run:<RUN_ID> [--evidence <file>] [--lessons lessons.json] [--use <ENTRY>=HELPED|MISLEADING]`

- PASS/FAIL cần run thật của đúng task. Run bị thiếu hoặc của task khác thì kết luận bị từ chối.
- Đánh dấu `--use` cho guidance đã áp dụng, nhất là khi nó gây hiểu sai (MISLEADING).

## Bài học

Không phải task nào cũng có bài học. Chỉ nêu điều một người khác cần biết để làm tốt hơn lần sau, có bằng chứng. `lessons.json` là danh sách:

```json
[{"layer": "EXPERIENCE", "kind": "ROOT_CAUSE", "title": "…", "claim": "…", "root_cause": "…", "resolution": "…",
  "applies_when": "…", "avoid_when": "…", "epistemic": "OBSERVATION"}]
```

- `epistemic`: OBSERVATION (đã thấy trong evidence) hoặc HYPOTHESIS (suy luận). Không được tự ghi VERIFIED.
- `kind`: TASK_APPROACH, DEFECT_PATTERN, ROOT_CAUSE, SOLUTION, FAILED_APPROACH, EDGE_CASE, PROCESS_LESSON, TOOL_LESSON, ANTI_PATTERN; hoặc layer KNOWLEDGE với BUSINESS_RULE, SYSTEM_RELATION, TEST_RULE, TECHNIQUE, PATTERN, CONSTRAINT.
- Không đưa secret, dữ liệu khách hàng vào lesson. Credential bị từ chối; dữ liệu cá nhân chỉ ở trong project.

## Review

Agent khác tác giả có thể chạy `pam memory validate <ENTRY> --reviewer <id>`. `pam memory approve` chỉ dành cho người duyệt tại terminal; agent không tự chạy và không giả lập terminal để vượt qua. Tranh chấp một mục: `pam memory challenge <ENTRY> --actor <id> --reason '…'`.
