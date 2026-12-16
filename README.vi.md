# qc-harness

[English](README.md) · **Tiếng Việt**

Harness cho agent làm QC. Claude Code, Codex, Gemini/Antigravity (hoặc bất kỳ agent nào chạy được lệnh shell)
dùng chung một hợp đồng cho mỗi task QC: mở task, nhận plan đã route sẵn các skill, chạy từng bước qua gate an
toàn, đóng task kèm bằng chứng, rồi biến bài học đã duyệt thành tri thức cho task sau.

Persona mặc định của agent là **Pam**, một QC member trong team. Skill có tên `pam-*`.

Dành cho **QC làm một mình** cùng lúc nhiều dự án, và **team nhỏ** muốn agent lo phần QC lặp lại trong khi
người vẫn nắm quyền kiểm soát.

## Vì sao cần

Bảo agent "test ticket này" chạy được cho tới khi có chuyện: lỡ test lên Production, báo PASS mà không có bằng
chứng, quên bài học tuần trước, hoặc lẫn hai dự án với nhau. qc-harness đưa các luật đó vào code thay vì để trong
prompt:

| Vấn đề | Harness làm gì |
|---|---|
| Agent đụng Production | Execution gate deny-by-default; host lạ hoặc Production bị chặn, lỗi thì đóng |
| Báo PASS không có bằng chứng | Task chỉ đóng được khi có evidence gắn với task; kiểm tra offline không bao giờ được báo là app PASS |
| Secret lọt vào log, git, chat | Security gate quét trước mọi commit, sync, export; secret nằm ngoài workspace |
| Lẫn context giữa dự án | Mỗi dự án cách ly; tri thức gắn theo dự án, không chảy sang dự án khác |
| Bài học bị mất | Bài học từ task đã đóng thành *candidate*; chỉ người duyệt mới promote được |
| Mỗi agent một thói quen | Một CLI chung (`pam task open/step/close`) và một bộ skill cho mọi host |

## Bắt đầu nhanh

Cần Python 3.9+. Không có dependency ngoài.

```sh
git clone <repo này> qc-harness && cd qc-harness
python3 -m venv .venv && . .venv/bin/activate && python -m pip install --upgrade pip
pip install -e .

# tạo deployment (deny-by-default) cho dự án của bạn
mkdir -p ~/qc-work/projects/shop
qc-harness --home ~/qc-work init --workspace-id myteam --display-name "My Team" \
  --project SHOP=projects/shop --reviewer you --workspace-root ~/qc-work \
  --env SHOP:STG=api.shop.stg.mycompany.io --prod-pattern '\.mycompany\.com$'

qc-harness --home ~/qc-work doctor          # mọi mục phải OK
qc-harness --home ~/qc-work task open --project SHOP --goal "retest SHOP-12 đăng nhập sai mật khẩu" \
  --type BUG_RETEST --input bug_key=SHOP-12
```

Muốn xem trước toàn bộ luồng trên app giả: `python3 examples/demo/run_demo.py` (10 phút, chỉ dùng `127.0.0.1`).

`task open` trả JSON gồm loại task đã route (test tính năng, retest bug, regression, triage…), plan các bước
và skill cho từng bước. Agent làm theo plan đó.

Cài skill vào agent:

```sh
qc-harness --home ~/qc-work host install --host claude-code --target /đường/dẫn/repo --dry-run
# host: claude-code (.claude/skills + .claude/agents), codex / generic (.agents/skills + .agents/roles), hermes
```

Skill được cài **vào repo đích**. Mở agent ngay trong folder `qc-harness` sẽ không thấy skill QC nào.
Hướng dẫn đủ cho từng agent: [SETUP.md](SETUP.md).

## Skill có sẵn (pack `qc`)

| Skill | Dùng khi |
|---|---|
| `pam-qc-test-card` | "test card / check ticket <KEY>" — 8 bước, ảnh bằng chứng, cập nhật tracker |
| `pam-qc-lead` | nhiều ticket, chạy theo team — lập kế hoạch, giao subagent, xác minh |
| `pam-qc-reporting` | mọi comment/bug/report — mẫu, khối báo lỗi, mục Ảnh hưởng, ảnh khoanh đỏ |
| `pam-qc-data-impact` | phase bắt buộc trước khi viết case / verify bug |
| `pam-qc-test-planning`, `pam-qc-execution`, `pam-qc-evidence-review` | thiết kế case, chạy theo dữ liệu, phản biện bằng chứng |
| `pam-tracker-reconciliation`, `pam-thread-investigator` | đối soát tracker, dựng lại bối cảnh hội thoại |
| `qc`, `pam-harness`, `pam-qc-intake`, `pam-qc-requirement-gate`, `pam-qc-system-impact`, `pam-qc-impact`, `pam-qc-orchestrator`, `pam-qc-handoff`, `pam-project-context` | điều phối và các bước còn lại của plan |

Subagent: `test-designer`, `impact-coverage-reviewer`, `qc-reporter`, `tc-maintainer`.
Tri thức chung cài sẵn: 27 bài học đã khái quát (`qc_harness/packs/qc/knowledge.jsonl`).

Đặt `QC_HARNESS_HOME=~/qc-work` một lần là bỏ được `--home`. `pam` là alias của `qc-harness`.

## Khái niệm

- **Deployment**: một folder (`QC_HARNESS_HOME`) chứa config, dự án và trạng thái runtime (`.pam/`) của bạn.
  Dữ liệu của bạn nằm ở đó, không bao giờ nằm trong repo này.
- **Pack**: bộ skill kèm luật route và tri thức dùng chung được. Hiện có `qc`; `ba` đang ở giai đoạn đầu.
- **Task**: `open` → `step` → `close`. Mỗi bước đều được ghi lại; đóng task cần evidence và kết luận.
- **Tri thức & kinh nghiệm**: bài học bắt đầu là candidate, cần người duyệt để promote. Chỉ mục đã promote
  mới tới được task sau.
- **Gate**: execution, security, egress là code, không phải lời dặn trong prompt. Lỗi thì đóng.

Tài liệu phương pháp (data flow map, impact analysis, chạy theo dữ liệu, postmortem sót case, hồi quy theo vùng chạm) nằm trong `references/` của từng skill.

## Tích hợp (tùy chọn)

Core chạy được không cần tích hợp nào. Adapter tùy chọn: Jira, Google Chat, Google Drive. Mỗi adapter cần
secret trong secret store của owner (`~/.qc-harness-secrets/`, quyền 700) và bị chặn cho tới khi cấu hình.

## Test

```sh
python3 -m pytest -q tests        # hoặc: python3 scripts/run-offline-tests.py
python3 -m qc_harness.security.leak .   # kiểm repo không chứa dữ liệu riêng trước khi chia sẻ
```

Bộ test chạy offline, cô lập. Test ghi `needs a live deployment` sẽ được skip.

## Trạng thái

0.3.0, tách ra từ một QC agent dùng hằng ngày trên dự án thật. Dữ liệu công ty đã được bỏ và thay bằng profile
demo giả (Acme, dự án ALPHA/KAPPA/GAMMA/DELTA); test `test_no_private_data` và hook commit canh việc đó.
Xem [ROADMAP.md](ROADMAP.md).

## License

[MIT](LICENSE)
