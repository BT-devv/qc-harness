---
name: pam-qc-execution
description: Kiểm runtime preflight, drift và execution evidence cho QC; chạy theo thứ tự rủi ro RR, ghi kết quả theo tầng (PASS@/FAIL@), chạy hồi quy theo vùng trước khi PASS; dùng khi chạy hoặc resume test, luôn phân biệt fixture validation và app execution.
---

# QC execution

Đọc [`EVIDENCE_AND_PROVENANCE.md`](../pam-harness/references/EVIDENCE_AND_PROVENANCE.md). Không chạy product execution chỉ để demo pipeline; demo framework dùng mock/offline/synthetic.

Mỗi session cần preflight mới: base URL, verified DEV/STG, tenant/branch/build/role/flags, API/schema/UI controls/selectors, connection/access/fixture/integration sandbox/outage, changed requirements, timestamp/source. Unknown → INSUFFICIENT_EVIDENCE. PROD/unknown target cấm dynamic; preflight không tự tạo business data.

So baseline fingerprint → MATCH/DRIFT_DETECTED/INSUFFICIENT_EVIDENCE. Drift ảnh hưởng oracle/scope/script → STALE/BLOCKED quay source/plan/case review; không đổi expected theo actual hoặc chữa selector làm đổi nghiệp vụ. Resume không reuse evidence phiên cũ để kết luận phiên mới.

Live actions chạy qua `python3 -m qc_harness.execution request …` (gate → `ActionPolicy` → runner Playwright/HTTP). QC thông thường (UI/API/E2E/regression/retest, CRUD trên dữ liệu test, screenshot/log/evidence) trên DEV/STG đã owner xác nhận trong `config/qa-safety-policy.yaml` chạy ngay, **không hỏi lại quyền, không cần ApprovalGrant**. Chỉ khi ActionPolicy trả `NEEDS_APPROVAL` (DB/CLI trực tiếp, `MUTATES_SHARED_STATE`) mới cần grant; PROD/host lạ/`DESTRUCTIVE` luôn bị chặn. Khai báo `--side-effects` đúng thực tế. Run evidence giữ IDs/session/build/case revision/data/action/expected/actual/hash/cleanup. PASS cần execution thật trên target + approved observable oracle + đủ evidence; lỗi infra → INFRA_ERROR. Không tự sửa product. Jira/Chat/Drive writes cần approval riêng.


## Thực thi theo dữ liệu

Phương pháp: [pam-qc-execution/references/data-driven-execution.md](references/data-driven-execution.md).

Vòng chạy: snapshot trước → thao tác → snapshot sau → **diff tại từng điểm tiêu thụ** → kiểm
invariant. Phạm vi là **danh sách điểm tiêu thụ trong `impact-analysis.md` của chính task này**,
không quét toàn hệ thống. Mức `LIGHT` snapshot tối thiểu ở nơi thao tác; mức `FULL` diff đầy đủ mọi
điểm tiêu thụ cộng mọi invariant liên quan. Mức đến từ bước `data_impact_analysis`, không tự chọn.

Invariant kiểm **bằng số và ghi phép tính** vào kết quả (`36.000 + 24.000 = 60.000 ✓`), không ghi
"khớp". Điểm đã kiểm mà không đổi cũng phải ghi là không đổi — khác với không kiểm.

Bắt request/response cho mỗi thao tác chính: nó phân biệt **API trả sai** với **API đúng mà UI hiển
thị sai**. Ghi kèm **phạm vi đã đo** (endpoint, kênh, loại đối tượng, tầng API hay UI); thiếu phạm
vi thì kết luận bị đọc thành luật chung và sai mức độ.

Kết quả đo ghi ngược vào `<thư mục dự án>/knowledge/data-flow-map.md` **dạng đề xuất**: thêm mã
bằng chứng mới, thêm dòng `[observed]`, nâng `[assumed]` đã kiểm được. **Không sửa, không xoá, không
đổi nhãn dòng `[confirmed]`/`[doc]`** — quan sát mâu thuẫn với chúng thì ghi vào mục **Mâu thuẫn**
kèm trạng thái (`ứng viên bug` / `cần BA chốt`), để người duyệt quyết.

Phát hiện xếp vào **bốn loại**, hợp đồng code ở `qc_harness.qc_team.conclusions.Classified`:
**BUG** (lệch nguồn có thẩm quyền → ticket) · **CONFLICT** (các nguồn mâu thuẫn nhau, **≥2 nguồn** →
câu hỏi BA/PO **và** mục Mâu thuẫn của map) · **GAP** (không nguồn nào nói, hoặc đọc được nhiều cách
→ câu hỏi BA/PO) · **UX** (đúng logic nhưng khó dùng → báo cáo cải tiến, **không log bug**).

CONFLICT/GAP có format cố định sáu mục, trường **Đề xuất để trống** — code từ chối bản ghi điền nó,
vì quyết định luật nghiệp vụ là việc của BA/PO. UX bắt buộc **ảnh màn hình** + mức ưu tiên
`CAO`/`TRUNG`/`THAP`. Câu hỏi chưa có trả lời chỉ chặn **case đã khai trong `blocks_cases`**; case
khác chạy bình thường (`conclusions.blocked_cases`).

Output: `<thư mục dự án>/reports/<TICKET>-findings.md` với ba mục CONFLICT · GAP · UX.
Test màn hình thì chạy kèm [checklist ui-ux-review](../pam-qc-test-planning/references/ui-ux-review.md)
(mức `LIGHT` chỉ các mục liên quan màn đang test).

Guard host bị cấm phải còn nguyên và còn chạy ở cả ba tầng — xem
[pam-qc-execution/references/forbidden-host-network-guard.md](references/forbidden-host-network-guard.md).
Không nới guard để một lần chạy đi qua.

## Thứ tự chạy theo rủi ro

Chạy theo mục "Rủi ro và thứ tự chạy" của test plan: case `P1` của tính năng `RR1` → `P1` của `RR2` →
`P2` → `P3`. Hạng `RR` lấy từ sổ rủi ro của dự án (`<thư mục dự án>/knowledge/risk-register.md`),
không tự chấm; tính năng chưa có trong sổ coi là `RR1`. Dừng giữa chừng ⇒ phần chưa chạy phải là phần
rủi ro thấp, và được liệt kê `NOT_RUN` kèm lý do (`BLOCKED:<lý do>`, vd. `BLOCKED:ENV`, `BLOCKED:DATA`,
`BLOCKED:BA`), không gộp vào "đã phủ".

## Kết quả theo tầng

Mỗi case có **tầng bắt buộc** do người viết case khai (`API` · `UI` · `IOS` · `ANDROID` · `MINIAPP`).
Ghi kết quả đúng một dạng: `PASS@<tầng>` / `FAIL@<tầng>`.

- Case khai `UI` mới có `PASS@API` là **chưa PASS** — task ở trạng thái DỞ, liệt kê case UI còn nợ.
- App có cả iOS và Android ⇒ mỗi nền tảng một kết quả; `PASS@IOS` không nói gì về Android.
- Tầng không chạy được vì giới hạn **đã khai trong README dự án và owner đã duyệt** ⇒ ghi "chưa kiểm ở
  tầng X — giới hạn đã khai". Giới hạn chưa khai thì là DỞ, không phải PASS.
- Công cụ theo tầng: trình duyệt test cho web, test runner cho suite, iOS Simulator, Android Emulator +
  `adb`/Appium; cách ghi kết quả lên ticket theo skill `pam-qc-test-card` bước 6–7. Máy ảo chưa có lớp
  chặn Production ⇒ chỉ chạy tay có người xem.

## Hồi quy theo vùng

Sau khi chạy case của task và **trước khi** kết luận PASS: chạy hồi quy cho vùng mà task chạm (vùng =
một màn, một endpoint hoặc một chuyển trạng thái của tính năng của task **và của mọi tính năng tiêu thụ
cùng thực thể / cấu hình / hàm đã sửa**; sổ `<thư mục dự án>/knowledge/regression-zones.md`; nguyên tắc
[regression-by-touched-area](../pam-qc-test-planning/references/regression-by-touched-area.md)).

1. Mọi test **tự động** của bug đã đóng trong vùng: chạy hết.
2. Test tay: tối đa 10 bug gần nhất hoặc nặng nhất; còn lại liệt kê "chưa chạy".
3. Không dựng lại được dữ liệu ⇒ `N/A: <lý do>`; không bịa kết quả.
4. Oracle là trạng thái đọc lại của bản ghi chính và bản ghi sinh kèm; có một ca đối chứng PASS.
5. Ghi kết quả hồi quy vào fact khi đóng bước bằng `pam task step` (danh sách kết quả, hoặc
   `N/A: <lý do>`). Bước hồi quy chỉ chạy sau khi thực thi đã được cho phép; `FEATURE_TEST` chỉ chạy
   khi có yêu cầu thực thi.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
