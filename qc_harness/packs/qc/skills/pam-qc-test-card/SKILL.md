---
name: pam-qc-test-card
description: Quy trình "check card rồi test" một ticket từ đầu đến cuối, 8 bước không rút gọn — đọc ticket (cả lịch sử trạng thái), kiểm đúng trạng thái chờ QC, ghi câu hỏi khi thiếu AC rồi làm tiếp phần không bị chặn, chuyển sang đang test, kiểm môi trường trước, tra hạng rủi ro RR, review nhánh, khám phá có charter (RR1/RR2), phân tích ảnh hưởng dữ liệu + thiết kế case, vòng reviewer mù, chạy trên môi trường test đã khai đúng tầng (API/UI/iOS/Android/mini app) với ảnh bằng chứng thật, hồi quy theo vùng, cổng bằng chứng, chuyển trạng thái + comment ngắn theo mẫu, cập nhật tiến độ. Có chế độ hotfix hai pha. Dùng khi user nói "check card", "test card", "test ticket", "/test-card" kèm mã ticket. English - end-to-end "test this ticket" workflow for any tracker (Jira, Linear, GitHub Issues, Azure Boards); env check first, risk-ranked depth, regression by touched zone, evidence gate before verdict, hotfix two-phase mode; triggers on "test card", "test ticket", "check ticket" plus an issue key.
---

# /test-card &lt;KEY&gt;

Chạy đúng 8 bước dưới. Không rút gọn, không đảo thứ tự, không thay bước 6 bằng đọc code.
Mở task bằng skill `pam-harness` trước:
`pam task open --project <ID> --goal '<mục tiêu kèm KEY>' --type FEATURE_TEST --rationale '<vì sao>' [--input feature=<mã tính năng trong sổ rủi ro>]`
(retest bug thì `--type BUG_RETEST --input bug_key=<KEY>`; hotfix thêm `--input hotfix_phase=A`), rồi đóng từng
bước bằng `pam task step` theo `next_step` — các phase bắt buộc chỉ thật sự chặn khi được đóng bằng lệnh.

**Tracker là adapter, quy trình thì không đổi.** Đọc file cấu hình tracker của deployment
(`<deployment>/config/tracker-workflow.md`, mẫu ở [references/tracker-workflow.example.md](references/tracker-workflow.example.md)):
tool nào để đọc, tool nào để ghi, status nào là "chờ QC", transition nào là PASS/FAIL, có dry-run
không, đính kèm file bằng cách nào, comment viết Markdown hay wiki markup. Thiếu file đó ⇒ hỏi user
một lần rồi ghi lại, không đoán. Chỉ ghi tracker qua đúng adapter đã khai; adapter trả lỗi thì báo
nguyên văn, không lách sang tool hay API khác.

**DRY-RUN:** user nói "chỉ đọc" / "dry-run" / "xem trước" ⇒ làm bước 1, 2, 3, 5 và *soạn* nội dung
6, 7; không ghi gì lên tracker (tool ghi chỉ gọi ở chế độ dry-run nếu adapter có), không chạy test ghi
dữ liệu (khám phá ở 5.3 chỉ thao tác đọc). Báo rõ "DRY-RUN, chưa ghi gì".

Thư mục `references/` cạnh file này giữ mẫu và ví dụ dài. Luật bắt buộc, cổng chặn và checklist nằm
ở file này; mỗi chỗ tách có dòng trỏ — **đọc file đó khi tới bước ấy**. Giao việc cho subagent thì
phong bì phải trỏ cả `references/`.

---

## 1. Đọc ticket — đủ 6 thứ

| Cần | Vì sao |
|---|---|
| Mô tả + acceptance criteria | nguồn expected |
| Toàn bộ comment | quyết định đã chốt thường nằm ở đây, không ở mô tả |
| Ticket liên kết (parent, sub-task, link) | phạm vi thật + bug cũ cùng vùng |
| Attachment — **tải về đọc**, đừng chỉ đọc tên | spec/ảnh thiết kế thường nằm trong file |
| **Lịch sử trạng thái** (changelog) | card bị trả dev mấy lần, vòng trước fail ở đâu, có phải mình đã test; mốc giờ vào dev / sang QC dùng ở 5.2 và 7a |
| Assignee, reporter, người chuyển sang QC, worklog | để gán lại đúng người ở bước 7 |

**Ghi ra đĩa, đọc bằng bản tóm lược.** Lưu dữ liệu ticket thô vào thư mục làm việc của card
(`<thư mục dự án>/work/<KEY>/qc/raw/`) và dựng một bản digest gồm **toàn văn mọi comment**, mọi link
(loại, mã, tiêu đề, trạng thái), parent/sub-task, **toàn bộ** lịch sử trạng thái, worklog, trường tuỳ
biến có giá trị. Dữ liệu tải về bị cắt (thiếu comment, thiếu changelog) ⇒ tải lại, không đọc tiếp.
**Attachment chưa mở nội dung thì chặn bước 3** — đánh dấu từng file là đã đọc chỉ sau khi đã mở nó.

Xác định dự án từ prefix mã ticket theo bảng trong cấu hình deployment, rồi đọc **luật riêng của dự
án (AGENTS/CLAUDE của dự án — đọc TRƯỚC khi ghi file nào)**, README và file tiến độ của đúng dự án đó.
Một phiên một dự án. Tiến độ local lệch comment trên tracker ⇒ tracker là nguồn mới hơn, và nêu chỗ
lệch cho user.

## 2. Kiểm trạng thái có đúng là chờ QC

Chỉ các status khai là "chờ QC" trong cấu hình tracker (thường là `QC TO DO` / `Ready for QA`).

- Đang test ⇒ xem changelog: do chính mình chuyển ở phiên trước ⇒ tiếp tục. Người khác đang test ⇒ **báo user, dừng**.
- Dev chưa xong, giai đoạn BA, hoặc đã qua QC ⇒ **báo user, không test**.

Báo thì nói rõ: trạng thái hiện tại, ai chuyển lần cuối, vì sao chưa test được.

## 3. Requirement mơ hồ hoặc thiếu AC ⇒ ghi câu hỏi, làm tiếp phần không bị chặn

Ghi câu hỏi vào sổ câu hỏi của dự án (`<thư mục dự án>/questions.md`) khi gặp bất kỳ dấu hiệu:

- không có AC, hoặc AC chỉ là một câu mô tả chung;
- từ không đo được: "hiển thị đúng", "hoạt động bình thường", "nhanh", "hợp lý";
- có ngưỡng/biên nhưng không có con số (số lượng, tiền, ngày, độ dài);
- AC mâu thuẫn với comment hoặc với ticket liên kết;
- không rõ áp cho vai nào / chi nhánh nào / kho nào;
- hành vi đang bàn có thể là **đã chốt** chứ không phải bug (đọc comment + file tiến độ để kiểm);
- AC hiểu được hai cách (hiểu hẹp ⇒ PASS, hiểu rộng ⇒ FAIL).

Mỗi câu hỏi là **một dòng rời, đánh số**: loại, mức CAO/VỪA/THẤP, "nếu A thì expected là…, nếu B
thì…", **đề xuất mặc định** kèm lý do, "nếu dùng mặc định thì case nào đổi", case bị chặn. Trước khi
hỏi, rà quyết định đã chốt, run cũ và hành vi hệ thống — chỉ hỏi câu thật sự cần.

**Không dừng cả card**: làm tiếp mọi bước không phụ thuộc câu trả lời (đọc code, bản đồ ảnh hưởng,
case của phần đã rõ, chạy case không bị chặn). Case phụ thuộc câu trả lời ⇒ `BLOCKED:BA`. "Đề xuất mặc
định" **không bao giờ** là oracle — case viết theo nó chỉ là `TENTATIVE`. Còn câu hỏi mức CAO/VỪA
chưa đóng (chưa trả lời, hoặc đã trả lời mà chưa áp vào case) ⇒ card **không PASS** (bảng 6b: DỞ).
Không tự chọn một cách hiểu rồi kết luận; không log bug cho hành vi chưa rõ là sai.

*Chế độ team (skill `pam-qc-lead`):* comment câu hỏi lên ticket, test phần đã rõ, case phụ thuộc
câu hỏi đánh `BLOCKED` kèm "chờ ai trả lời".

## 4. Chuyển ticket sang "đang test"

Dùng transition "bắt đầu test" của cấu hình tracker. Có dry-run thì chạy dry-run trước, đọc thay
đổi, rồi chạy thật cùng tham số; xong **đọc lại** ticket xác nhận status đích. Tool trả lỗi ⇒ báo
nguyên văn cho user, dừng; không lách qua tool hay API khác.

## 5. Chuẩn bị: môi trường, rủi ro, code, ảnh hưởng, case

Thứ tự trong bước 5, không đảo, không bỏ bước:

| # | Việc | Khi nào |
|---|---|---|
| 5.0 | **Kiểm môi trường** — hỏng ⇒ `BLOCKED:ENV`, không khám phá, không chạy case | luôn luôn, trước 5.3; kiểm lại trước bước 6 nếu đã quá 2 giờ |
| 5.1 | Tra hạng RR của tính năng | luôn luôn |
| 5.2 | Review code nhánh (chỉ đọc) | dự án có repo source |
| 5.3 | Khám phá có charter | tính năng `RR1` / `RR2` |
| 5.4 | Phân tích ảnh hưởng theo dữ liệu (`pam-qc-data-impact`) | luôn luôn |
| 5.5 | Tra automation có sẵn | dự án có chỉ mục automation |
| 5.6 | Viết case (`pam-qc-test-planning`) | luôn luôn |
| 5.7 | Gọi đội + vòng reviewer mù — **xong mới được sang bước 6** | `RR1`; `RR2` khi mức `FULL` |
| 5.8 | **Chế độ HOTFIX** — pha A trọng tâm, mở rộng ở pha B sau Production | card hotfix |
| 5.9 | **Đăng checklist trọng tâm cho dev tự test trước** (≤ 10 dòng) | luôn luôn, ngay sau 5.6; hotfix: ngay khi card vào dev |

Bước 3 không đổi: requirement mơ hồ thì **ghi câu hỏi rồi làm tiếp phần không bị chặn**, kể cả khi
đã gọi đội; case chờ câu hỏi không được chạy bằng đề xuất mặc định.

### 5.0. Kiểm môi trường trước khi chạy bất cứ thứ gì

Lý do: môi trường hỏng mà vẫn chạy ⇒ card bị ghi FAIL dù chưa vào tới nội dung card, tốn công, team
phải đọc comment dài vô ích.

1. Host của môi trường test (lấy từ cấu hình deployment) trả lời được.
2. Đăng nhập được bằng tài khoản test của vai cần dùng.
3. Một API **đọc** của đúng module card trả dữ liệu (không 5xx, không rỗng bất thường), và bản build
   đang chạy khớp nhánh của card (5.2).

Một trong ba hỏng ⇒ **`BLOCKED:ENV`, dừng phần cần môi trường**:
- Không khám phá, không chạy case, **không transition FAIL**. Vẫn làm phần không cần môi trường (đọc
  ticket, review nhánh, thiết kế case).
- Tracker: **một** comment ≤ 5 dòng — môi trường nào, hỏng gì (host + mã lỗi), lúc mấy giờ, 1 ảnh, chờ
  ai. Không bảng case, không kể lể. Card giữ nguyên trạng thái; log thời gian phần đã làm nếu adapter có.
- Thẻ kết quả: `BLOCKED`, "Cần bạn: báo người phụ trách môi trường <env> hỏng".
- Nhiều card cùng môi trường (`pam-qc-lead`): kiểm **một lần cho cả đợt**; hỏng ⇒ dừng mọi card dùng
  môi trường đó, **một** tin báo chung, không comment lặp từng card trừ dòng ngắn "chờ môi trường".

**Môi trường sập giữa lúc chạy:** 2 case liên tiếp lỗi hạ tầng (5xx, timeout, mất đăng nhập hàng loạt,
lỗi không thuộc chức năng card) ⇒ dừng, chạy lại 5.0. Vẫn hỏng ⇒ case còn lại `BLOCKED:ENV`, case vừa
lỗi ghi `INFRA_ERROR` (không phải FAIL); kết quả card `BLOCKED`. Sống lại ⇒ chạy lại 2 case đó trước.

### 5.1. Tra hạng RR

Hạng `RR1`–`RR4` lấy từ sổ rủi ro của dự án (`<thư mục dự án>/knowledge/risk-register.md`; code trả hạng
khi mở task thì dùng hạng đó). **Không tự khai.** Tính năng chưa có trong sổ, hoặc dự án chưa có sổ ⇒
`RR1`, và ghi đề xuất bổ sung sổ vào "Cần bạn". Chỉ user duyệt/hạ hạng. Hạng quyết định: có khám phá
trước không (5.3), sàn số case và ma trận chiều (5.6), mức `LIGHT`/`FULL`, thứ tự chạy ở bước 6.

### 5.2. Review code nhánh — bắt buộc khi dự án có repo source

Dự án khai repo source ⇒ đọc nhánh của ticket **trước** data-impact: chỉ `git fetch` + đọc ref, **không**
checkout/pull/merge/commit/push, không sửa source, không build, không comment PR. Truy vết AC ↔ code,
soát logic, vết tồn đọng, nơi gọi/đọc ngoài diff. Kết quả đưa vào data-impact (điểm tiêu thụ) và 5.6.

- **Bảng nơi gọi phần đã sửa trên nhánh của TỪNG môi trường** (nhánh test và nhánh production có thể
  khác nhau). Mỗi nơi gọi ≥ 1 case hoặc lý do loại. Nơi gọi chỉ có ở một môi trường ⇒ câu hỏi cho dev
  + case `BLOCKED` ghi "không kiểm được ở môi trường test".
- **Quét MỌI repo của dự án** (BE, FE, app), không chỉ repo có nhánh mang mã ticket: trên từng repo,
  bảng nơi gọi **và** danh sách commit trong khung giờ card ở dev
  (`git -C <repo> log --remotes --no-merges --since="<vào dev>" --until="<sang chờ QC>" --format='%h %ci %an %s' --shortstat`,
  hai mốc lấy ở changelog). Mỗi repo một dòng: `<repo>: không có commit trong khung giờ` hoặc
  `<repo>: <sha7> <nội dung> → nơi gọi / case`. Repo chưa có dòng ⇒ 5.2 chưa xong. Commit trong khung
  giờ không thuộc diff của ticket ⇒ ngoài phạm vi (case hồi quy + câu hỏi dev), không bỏ qua.
- AC không thấy code ⇒ **tra các repo còn lại** (grep tên hàm/field/endpoint + log khung giờ) trước khi
  kết luận. Tra hết vẫn không thấy ⇒ câu hỏi cho dev ("AC<n> làm ở đâu?"); chưa tra hết thì chỉ được ghi
  là câu hỏi, không ghi "dev chưa làm".
- Code chưa merge vào nhánh của môi trường test ⇒ **báo user trước bước 6**: test lúc này là test code cũ.
- Không có source / không tìm thấy nhánh ⇒ ghi một dòng vào test plan, ghi câu hỏi ("nhánh/PR ở đâu?"),
  đi tiếp black-box, không đoán nhánh — **nhưng tính năng `RR1`/`RR2` chưa có bảng nơi gọi thì kết quả
  card tối đa DỞ** (6c.1).
- Phát hiện từ code là **giả thuyết**: chỉ thành bug khi tái hiện được ở bước 6. Không log bug chỉ vì đọc code.

### 5.3. Khám phá có charter — tính năng RR1/RR2

Chạy **trước khi viết case**: charter có mục tiêu, phạm vi, thời lượng; chạy trên môi trường test
bằng đúng công cụ của tầng (bảng 6a); đầu ra là ghi chú khám phá có mã `OB-` (phần tử quan sát) và
`EV-` (bằng chứng), làm đầu vào của 5.4 và 5.6. Nghi vấn lỗi khi khám phá chưa phải bug: tái hiện ở
bước 6 mới log. `RR3`/`RR4` bỏ qua. Môi trường hỏng ⇒ theo 5.0. Thiếu tài khoản ⇒ ghi lý do, đi tiếp,
nêu trong thẻ kết quả.

### 5.4. Phân tích ảnh hưởng theo dữ liệu

**Bắt buộc:** skill `pam-qc-data-impact` ⇒ `<thư mục dự án>/work/<KEY>/qc/impact-analysis.md` (một đường
dẫn chuẩn, nguyên văn, không nén). Đây là chỗ hay sót case nhất: thực thể dữ liệu bị chạm, điểm tiêu
thụ (màn khác, báo cáo, export, ví, công nợ, thông báo, hệ thống ngoài), invariant. Kèm danh sách
**vùng hồi quy** mà card chạm (sổ `<thư mục dự án>/knowledge/regression-zones.md` nếu có) — gồm vùng
của **mọi tính năng tiêu thụ** cùng thực thể / cấu hình / hàm đã sửa, không chỉ tính năng của card.
Danh sách này dùng lại ở 6c.

### 5.5. Tra automation có sẵn TRƯỚC khi viết case mới

Dự án có chỉ mục automation (script, suite, bản ghi luồng) ⇒ lọc theo màn hình và ticket của card.
Script đã chạy được và phủ đúng luồng ⇒ **chạy lại qua gate thực thi**, không viết lại; chỉ viết case
cho phần chưa phủ. Script chỉ để tham khảo (chưa chạy được) ⇒ chỉ làm mồi, **không** là bằng chứng đã
chạy. Ghi vào test plan **một dòng**: đã tra gì, dùng lại gì, viết mới gì; chạy xong cập nhật lần chạy
cuối trong chỉ mục.

### 5.6. Viết case

Theo skill `pam-qc-test-planning`, và thêm:

- **Sàn số điều kiện test mỗi AC theo hạng:** RR1 ≥ 6 · RR2 ≥ 4 · RR3/RR4 ≥ 2. Bảng truy vết AC (mỗi AC
  ≥1 case dương + ≥1 case âm).
- Kỹ thuật có chủ đích (EP, BVA, decision table, state transition, error guessing…), **cộng bốn nhóm
  hay bị bỏ trống**: kẻ gian (tiêu hai lần, phát lại request, sửa giá/ID ở client), sự cố tích hợp/mạng
  (đứt giữa luồng, timeout, retry), thời gian (múi giờ, qua ngày/tháng, hết hạn), dữ liệu cũ/di trú.
  Mỗi case ghi **kỹ thuật nào sinh ra nó**.
- Đọc bug cũ cùng vùng; priority theo rủi ro; self-review trước khi giao; happy path ≤ 50%.
- Tính năng `RR1`/`RR2`: ma trận tính năng × các chiều kiểm thử (mô hình rủi ro và độ sâu của deployment, nếu có).
- Mỗi case khai **tầng bắt buộc** (`API` · `UI` · `IOS` · `ANDROID` · `MINIAPP`) và nhãn chiều.
- Mỗi case **chạy được**: tiền điều kiện có con số, bước đánh số, expected là con số kèm phép tính,
  danh sách "đọc lại ở đâu", đối chứng dương cho case âm. Case tiền/điểm/tồn có ít nhất một bộ số
  **không chia hết** (để lộ lỗi làm tròn).
- Card chạm **cấu hình/dữ liệu dùng chung** ⇒ liệt kê mọi bên đọc/ghi, kiểm **cả hai chiều** (A đè B
  và B đè A), mỗi chiều là điều kiện PASS/FAIL; dữ liệu chọn để lỗi lộ ra, không chọn tiện tay.
- Chỗ thiếu tài liệu ⇒ đề xuất có mã, case theo đề xuất mang `TENTATIVE`, không dừng cả bộ để chờ.
- Test plan mở đầu bằng mục **"Rủi ro và thứ tự chạy"** (P1 RR1 → P1 RR2 → P2 → P3; phần rủi ro thấp
  chưa chạy liệt kê rõ).

Case nhóm kẻ gian chỉ vai chuyên trách chạy; phiên không gọi được vai đó ⇒ case giữ `NOT_RUN`, ghi vào
"Chưa xét" của test plan và thẻ kết quả; không tự chạy thay.

Bug đã đóng trong cùng vùng code ⇒ đưa kịch bản vào đợt chạy này
([hồi quy theo vùng chạm](../pam-qc-test-planning/references/regression-by-touched-area.md), chi tiết 6c).

**Lưu ở đâu: theo luật của chính dự án** (đọc README/AGENTS của dự án trước khi tạo file; dự án có thể
giới hạn số file mỗi feature, bắt buộc cột automation, bắt trỏ file test data chung). Case cùng chủ đề
thì bổ sung vào file đã có. Không rõ ⇒ ghi câu hỏi, đừng tự tạo thư mục mới ở gốc dự án.

### 5.7. Gọi đội — RR1, và RR2 mức FULL

Một mình người viết case sót lớn (reviewer suy diễn mù thường tìm ra phần lớn điều bộ case đầu bỏ
sót: đồng thời, thời gian, số lẻ, nơi gọi của hàm đã sửa). Nên ở `RR1` (và `RR2` khi `FULL`):

- Gọi đội theo bảng hạng RR × vai của deployment (skill `pam-qc-lead`); mỗi vai nhận một phong bì
  (đường dẫn yêu cầu/đặc tả, skill của vai, bảng rule kèm nguồn, bản đồ dữ liệu, sổ vùng hồi quy; mỗi
  vai ghi một file).
- **Vòng reviewer mù bắt buộc trước khi chạy:** `impact-coverage-reviewer` lượt 1 suy diễn mù **song
  song** với người viết case; lượt 2 so bản mù với bộ case, trả lại **tối đa một vòng**. Reviewer chưa
  kết luận ⇒ **không** sang bước 6. Lượt 2 vẫn thiếu ⇒ ghi thiếu sót vào test plan, đi tiếp.
- Đóng bước `case_review` của `pam task` bằng kết luận của reviewer.
- Phiên không gọi được subagent ⇒ không tự coi là đã review: ghi "chưa có vòng reviewer mù — <lý do>"
  vào test plan và "Cần bạn", dừng trước bước 6.

### 5.8. Chế độ HOTFIX — trọng tâm trước, mở rộng sau Production

Áp cho card hotfix (nhãn/tiêu đề có `hotfix`, nằm trong nhóm vận hành/hotfix, hoặc user/PIC nói
hotfix). Card hotfix **đi trước** mọi card khác trong hàng.

- Mở task với `--input hotfix_phase=A` (thêm `--input hotfix_critical=true` khi bug chặn bán hàng/vận
  hành, sai tiền, mất dữ liệu).
- **Pha A (trước Production)** — case trọng tâm ≤ 10: bước tái hiện bug · luồng chính qua chỗ sửa ·
  1–2 nơi gọi trực tiếp (5.2) · bug cũ cùng hàm. Thay thế trong pha A:
  - 5.3 khám phá ⇒ bỏ (vẫn làm 5.0).
  - 5.7 đội + reviewer mù đầy đủ ⇒ **soát nhanh** bằng 1 subagent khác model, chỉ đọc bộ case + mô tả bug
    + diff, trả lời "thiếu luồng chính / nơi gọi trực tiếp nào?" (vẫn đóng `case_review` như thường).
  - 6c hồi quy ⇒ chỉ vùng chạm trực tiếp phần đã sửa.
  - Bug mức nặng nhất ⇒ **chạy tay trên UI** luồng chính (≥ 1 case `PASS@UI`).
- PASS pha A: comment ghi rõ "Phạm vi: pha A — trọng tâm trước Production; phần mở rộng theo dõi tại
  <KEY>". Trước khi đóng phải có việc pha B (sub-task/testing task trên tracker, hoặc dòng "Hotfix chờ
  pha B" trong file tiến độ) — ghi mã/dòng đó vào fact `hotfix_followup`.
- **Pha B (sau khi lên Production)** — task mới `hotfix_phase=B`: case biên, vai khác, dữ liệu ít gặp,
  hồi quy đủ vùng, vòng reviewer đầy đủ theo hạng RR. Lỗi tìm thấy ⇒ bug mới liên kết card hotfix,
  không mở lại card.
- Thẻ kết quả: `PASS` kèm "pha A; pha B: <KEY/dòng>".

### 5.9. Checklist trọng tâm — để dev đi trước một vòng

Mục đích: dev tự chạy một vòng trước khi chuyển QC (hoặc trong lúc QC chạy), QC chạy vòng 2 để kiểm
chứng — bắt lỗi sớm, ít vòng trả về.

- Ngay sau 5.6 (card hotfix: ngay khi card vào dev, dựng từ mô tả bug + phần trọng tâm pha A), đăng
  **một** comment (dry-run trước), gắn dev đang làm card:
  ```
  Checklist trọng tâm — nhờ dev tự chạy trước 1 vòng
  1. <thao tác> ⇒ <kỳ vọng> (môi trường, vai)
  …  (≤ 10 dòng, chữ người dùng, chỉ case P1 / luồng chính / chỗ sửa)
  Chạy xong nhờ dev reply "đã chạy: n/m đạt" + ảnh dòng lỗi nếu có. QC sẽ chạy vòng 2 và mở rộng.
  ```
- Không đăng expected còn `TENTATIVE`/`BLOCKED:BA` như thể đã chốt — ghi "(chờ chốt câu hỏi <n>)".
- Dev đã reply ⇒ ghi vào test plan "dev đã chạy n/m"; kết quả của dev **không** thay case của QC (QC
  khác người viết code), nhưng dòng dev báo lỗi ⇒ chạy case đó trước.
- Card đã ở chờ QC khi nhận ⇒ vẫn đăng (dev tham khảo cho lần sửa sau), không chờ dev trả lời mới test.

## 6. Thực thi trên môi trường test đã khai, bằng chứng thật

**Chỉ môi trường test đã khai trong cấu hình deployment / README dự án — STG khi dự án có STG, DEV khi
chỉ có DEV.** Host chưa khai ⇒ coi như Production, không ghi, ghi câu hỏi xin phân loại. Production
không chạy case, không ghi. Điều gì quan sát được ở Production (nếu deployment cho đọc) mang nhãn
`[observed-PROD]` và **không bao giờ** là oracle, căn cứ PASS hay REPRODUCED (build có thể khác). Chạy
qua cổng `python3 -m qc_harness.execution request …` (skill `pam-qc-execution`) để gate chặn host lạ.

**Thứ tự chạy theo rủi ro:** `P1` của tính năng `RR1` trước, rồi `P1` của `RR2`, rồi `P2`, `P3` — đúng
mục "Rủi ro và thứ tự chạy" của test plan. Hết thời gian giữa chừng thì phần chưa chạy là phần rủi ro
thấp, và được liệt kê "chưa chạy", không im lặng.

**Nhật ký chạy và nạp lại phiên:** mỗi bước chạy tay ghi một dòng (bước, loại setup/đọc/case/ghi/hồi
quy/verdict, kết quả, đường dẫn bằng chứng trong `work/<KEY>/`, build). Bước **ghi dữ liệu** (tạo đơn,
thanh toán, cộng ví…) phải khai điều đã ghi và **không bao giờ tự chạy lại** khi nạp lại phiên. Khi nạp
lại, chỉ bước setup/đọc không ghi, có bằng chứng, cùng build, còn mới (< 24 giờ) được bỏ qua — case và
hồi quy 6c luôn chạy lại lúc chốt verdict. Ghi handoff ở các mốc: sau đọc ticket · sau impact map · sau
review case · sau mỗi lô chạy · trước verdict (skill `pam-qc-handoff`). Phiên đã nhận handoff không làm
reviewer của chính card đó.

### 6a. Chạy đúng tầng đã khai

Mỗi case chạy ở **tầng bắt buộc** người viết case đã khai. Không đổi tầng để case chạy được.

| Tầng | Chạy bằng | Lưu ý |
|---|---|---|
| `API` | HTTP client qua gate thực thi, khai đúng host được phép | lỗi mạng sandbox ⇒ khai host rồi chạy lại, **không** báo "không test được" |
| `UI` — test tay, khám phá | trình duyệt test có đăng nhập | agent tự đăng nhập bằng **tên biến** tài khoản test (dưới), không nhờ user |
| `UI` — suite tự động | runner của dự án (vd. Playwright), gom cả đợt thành 1 lệnh | sandbox chặn trình duyệt ⇒ chạy ở terminal được phép |
| `IOS` | iOS Simulator | chỉ máy ảo; máy thật do user làm |
| `ANDROID` | Android Emulator + `adb` (+ Appium) | |
| `MINIAPP` | theo đường chạy của dự án (thường Appium trên emulator) | |

**Đăng nhập trình duyệt test:** gõ **đúng tên biến** tài khoản test vào ô nhập, công cụ thay giá trị
thật lúc chạy; giá trị không vào context. Không gõ giá trị secret, không chạy script trong trang để đọc
ô mật khẩu / cookie / token. Thiếu tên biến cho vai cần ⇒ "Cần bạn" (thiếu tài khoản), không xin user
đăng nhập hộ.

**App và mini app — luật an toàn:**
- Đường chạy (bản build nào, lấy ở đâu, máy ảo nào, giới hạn gì) đọc ở bảng nền tảng × đường chạy trong
  README dự án. Không có bảng ⇒ ghi câu hỏi, không đoán bản build.
- **Chưa có lớp chặn Production ở mạng của máy ảo ⇒ chỉ chạy tay, có người xem.** Không chạy script tự
  động trên simulator/emulator khi chưa có lớp chặn. Thấy host Production hoặc host lạ trong app ⇒ dừng,
  báo user.
- App có cả iOS và Android ⇒ mỗi nền tảng một kết quả; `PASS@IOS` không nói gì về Android.

### 6b. Kết quả theo tầng → kết quả card

Mỗi case ghi `PASS@<tầng>` hoặc `FAIL@<tầng>` (nhãn tầng theo bảng 6a). Kết quả card:

| Tình huống | Kết quả card | Tracker |
|---|---|---|
| Mọi case `PASS@` **đúng tầng đã khai** và hồi quy 6c không FAIL | PASS | transition PASS |
| Có case FAIL ở bất kỳ tầng nào | FAIL — không được PASS | theo bảng bước 7 |
| Case khai UI mới có `PASS@API` | **DỞ** | card ở lại "đang test", log thời gian; thẻ kết quả liệt kê case UI còn nợ |
| Còn câu hỏi CAO/VỪA chưa đóng gắn card | **DỞ** | như trên; liệt kê câu hỏi còn mở và case `BLOCKED:BA` |
| Tầng không chạy được vì **giới hạn đã khai** trong README dự án và user đã duyệt | PASS kèm "chưa kiểm ở tầng X — giới hạn đã khai" | transition PASS |

Giới hạn chưa khai trong README thì **không** dùng dòng cuối — đó là DỞ.

### 6c. Hồi quy theo vùng

Trước khi PASS, chạy hồi quy cho **vùng** card chạm (sổ vùng của dự án; nguyên tắc ở
[regression-by-touched-area](../pam-qc-test-planning/references/regression-by-touched-area.md)).
**Vùng của card = vùng của tính năng của card + vùng của mọi tính năng khác tiêu thụ cùng thực thể /
cấu hình / hàm mà bản sửa đụng.** Card sau sửa cùng luồng mà chỉ retest theo câu chữ của chính nó là
cách bug đã đóng tái phát.

**6c.1 — Lập bảng "Vùng chạm"** (sau 5.2 và 5.4, trước khi chạy hồi quy; ghi vào test plan). Mẫu:
[references/regression-touch-table.md](references/regression-touch-table.md).

- **Ba nguồn, dùng đủ cả ba:** (a) bảng nơi gọi ở 5.2 — mọi nhánh môi trường, mọi repo; (b) điểm tiêu
  thụ và thực thể dữ liệu của impact analysis 5.4; (c) cột màn/endpoint của sổ vùng. Có mặt ở một nguồn
  là đủ để một bên tiêu thụ vào bảng.
- Bên tiêu thụ chưa có dòng trong sổ vùng ⇒ dựng từ bug đã đóng của tính năng đó, ghi "chưa có sổ vùng".
- **Bug của bên tiêu thụ chỉ vào danh sách chạy lại khi kịch bản của nó đi qua phần đã sửa** (gọi hàm
  đó, đọc/ghi field/cấu hình đó, đọc đầu ra của nó). Cùng màn mà không đi qua ⇒ không vào; ghi
  `đã loại: <mã bug> — <lý do>`.
- Không có bảng nơi gọi **và** không có data-flow map ⇒ ghi `bên tiêu thụ: chưa xác định — thiếu
  <nguồn>`, hỏi dev "ngoài <tính năng>, còn nơi nào đọc/ghi <hàm/cấu hình>?". `RR1`/`RR2` ⇒ card tối
  đa **DỞ**.

**6c.2 — Cổng hồi quy chéo card: card khác đã PASS trong 30 ngày.** *Tập chạm* của một card = hàm /
endpoint / field / cấu hình / chuyển trạng thái trong diff và impact analysis của nó.

1. Lấy danh sách card đã PASS trong 30 ngày (file tiến độ + log của dự án, và truy vấn tracker các card
   rời trạng thái "đang test" trong 30 ngày, loại card kết luận cuối là FAIL).
2. Lấy tập chạm của từng card đó từ impact analysis, report review nhánh, phần hồi quy trong kết quả
   PASS; thiếu cả ba ⇒ `git log --all --grep=<KEY>` trên mọi repo (chỉ đọc).
3. **Giao** với tập chạm của card đang test: cùng hàm/endpoint/field trong bảng nơi gọi; cùng thực thể
   trong data-flow map; cùng vùng trong sổ vùng.
4. Giao khác rỗng ⇒ đưa **các case đã PASS của card kia chạm phần giao** (P1 trước) vào 6c và chạy lại
   trên build hiện tại. Giao rỗng ⇒ ghi `<KEY>: không giao — <đã so gì>`. Không còn case ⇒ `N/A` và đề
   xuất `tc-maintainer` dựng lại.

**Chạy hồi quy:**
- Chạy lại **mọi test tự động** của bug đã đóng trong vùng (cả vùng bên tiêu thụ) và của case chéo card.
- Test tay: tối đa **10** bug/case cho toàn bộ vùng; xếp theo mức nặng → nằm trên đường code bản sửa
  → ngày đóng gần nhất. Mỗi bên tiêu thụ và mỗi card có giao khác rỗng được giữ **một suất** trước khi
  xếp phần còn lại. Số còn lại liệt kê "chưa chạy".
- Bug cũ không dựng lại được dữ liệu ⇒ `N/A: <lý do>`, không bịa kết quả.
- Oracle là trạng thái đọc lại, không phải thông báo thành công.

Hồi quy FAIL ⇒ card FAIL như lỗi thường. Kết quả vào dòng "Hồi quy" của comment bước 7.

### 6d. Bằng chứng

Bằng chứng **là file**, không phải câu kể trong chat — luật đầy đủ ở skill `pam-qc-reporting`:

- **Chính:** ảnh chụp màn hình chứng minh kết quả, **khoanh đỏ chỗ lỗi + nhãn nền vàng ghi lỗi gì và
  số đúng phải là bao nhiêu**; chỗ đúng để đối chứng khoanh xanh. Lỗi chỉ thấy ở API ⇒ chụp màn UI đang
  hiển thị đúng dữ liệu sai đó. Mỗi case FAIL ≥ 1 ảnh, tên ảnh nói được nội dung (và tầng khi card nhiều
  tầng): `<KEY>_<case>_<tầng>_<điều thấy>.png`. Ảnh máy ảo không có DOM để vẽ ⇒ khoanh trên file ảnh.
  Ảnh trơn không khoanh = chưa đạt.
- **Phụ:** request/response JSON, output reporter — phụ lục, không thay ảnh.
- **Không bao giờ** ghi đường dẫn máy local làm bằng chứng trên tracker: người đọc không mở được máy
  của bạn. Đường dẫn local chỉ dùng trong file tiến độ, log, report nội bộ.

Đính kèm ảnh lên **chính ticket** trước khi Pass/Fail, bằng cách đính kèm khai trong cấu hình tracker.
Link upload tạm thời (nếu adapter cấp) là **secret**: không ghi vào report, log, handoff, comment; không
dùng lại. Phiên không có cách đính kèm ⇒ **chưa ghi comment kết quả**; báo user danh sách ảnh (tên ảnh
+ chứng minh gì), soạn sẵn comment.

Không chạy được phần nào thì nói rõ phần đó và lý do kỹ thuật cụ thể, rồi vẫn làm hết phần chạy được.
"Tầng API pass" không phải kết luận cho case UI — theo 6b đó là DỞ.

### 6e. Điều tra trước khi log bug (QC không sửa code)

1. **Tái hiện tối thiểu.** Giảm bước, dữ liệu, vai tới mức ít nhất còn tái hiện; ghi mỗi lần thử.
   Chưa tái hiện được hai lần liên tiếp ⇒ chưa phải bug (`NOT_REPRODUCIBLE`), ghi điều đã thử.
2. **Tách triệu chứng khỏi điều kiện gây ra.** Đổi **một** yếu tố mỗi lần (vai, loại dữ liệu, thứ tự,
   môi trường, build); ghi bảng "yếu tố → có lỗi / không".
3. **Định vị bằng đọc, không bằng đoán.** Có repo ⇒ ghi `nghi ngờ tại <path>:<hàm>, commit <sha7>` kèm vì
   sao. Đây là giả thuyết: không viết "lỗi do X" khi chỉ đọc code. Ghi cả điều đã loại.
4. **Kiểm chủ đích của dev — trước khi log.** Hành vi tái hiện được nhưng **không có AC/spec đã duyệt
   nói rõ là sai** ⇒ chưa phải bug. Tra dấu hiệu cố ý (nhánh code riêng, comment, commit/PR message, cờ
   cấu hình, unit test, quyết định cũ). Có dấu hiệu cố ý, hoặc không hiểu được logic ⇒ ghi câu hỏi A/B
   ("cố ý hay lỗi?") + nhắn dev phụ trách ≤ 5 dòng kèm link card; case `BLOCKED:DEV-CONFIRM`; **không**
   log bug, **không** FAIL vì case đó. Dev trả lời "cố ý" ⇒ ghi vào quyết định/knowledge dự án, case đổi
   expected (nguồn: dev xác nhận); nếu hành vi đó trái nghiệp vụ thì đó là câu hỏi cho PO, vẫn không
   phải bug.
5. **Lỗi UI có lối vượt sẵn thì không log bug.** Trước khi log lỗi bị che / cắt / tràn / không vừa màn,
   thử tính năng **có sẵn trên màn**: cuộn, thu nhỏ/phóng to khung xem, thu gọn cột lọc, ẩn/hiện cột.
   Người dùng vẫn xem/thao tác được ⇒ không phải bug, ghi vào report mục "góp ý UX (không log)". Vẫn log
   khi: không có lối vượt, lối vượt không ai nhìn thấy và làm **mất hẳn** thao tác chính (nút Lưu/Thanh
   toán bị che), hoặc lệch design đính kèm card.

Không đề xuất cách sửa như kết luận; muốn gợi ý thì ghi "gợi ý (chưa kiểm chứng)". Ba lần đổi giả
thuyết vẫn chưa định vị ⇒ log bug với **triệu chứng + yếu tố đã loại**, không bịa nguyên nhân. Lỗi giống
nhau nhiều nơi ⇒ nêu quy mô (n nơi đã thử).

### 6z. Cổng bằng chứng — ngay trước transition PASS/FAIL và trước thẻ kết quả

Mỗi dòng trả lời bằng **tên file hoặc mã run**, không bằng trí nhớ. Thiếu dòng nào thì chưa ghi PASS hay FAIL:

1. Kết luận nói về **bản build nào** (sha/ngày deploy) và **môi trường nào** (không phải Production)?
2. Mỗi case mang kết luận có ảnh khoanh + nhãn hoặc request/response **đã đính kèm ticket**?
3. Mỗi case đã **đọc lại trạng thái thật** (GET lại, mở lại bản ghi), không dựa vào toast / mã 200 / chữ "thành công"?
4. Case "không có / rỗng / không đổi" có **đối chứng dương** (cùng phép đo thấy được ca đúng)? Không ⇒ `BLOCKED`, không FAIL.
5. Nhãn tầng khớp thứ đã chạy: `PASS@API` không viết thành PASS chung; case UI mới chạy API ⇒ DỞ.
6. Hồi quy 6c đã chạy lại **lúc chốt verdict**; phần chưa chạy ghi **n/m**.
7. Còn câu hỏi nghiệp vụ CAO/VỪA mở gắn card? Có ⇒ không PASS.
8. Expected của mọi case có số đều có **nguồn** (không từ handoff của dev, không từ quan sát Production, không từ "đề xuất mặc định")?
9. Các con số trong thẻ/comment (đã chạy, pass, fail) **trùng** số trong file kết quả vừa đọc lại?
10. Mọi FAIL đã **vào tới nội dung card** — không phải lỗi đăng nhập, 5xx chung, timeout, chưa deploy? Không ⇒ `BLOCKED:ENV` / `INFRA_ERROR`, **không** FAIL.
11. Câu kết luận có chữ "chắc", "có lẽ", "should", "ổn" mà không kèm bằng chứng? Có ⇒ sửa câu hoặc làm thêm.

## 7. Chuyển trạng thái theo kết quả + comment theo mẫu

| Kết quả | Làm gì |
|---|---|
| PASS | transition PASS + comment kết quả (kèm thời gian làm nếu adapter có) |
| Lỗi tìm thấy khi đang test story (trong phạm vi) | mỗi lỗi một bug con (sub-task) dưới ticket, ticket vẫn "đang test" — mặc định khi đang test |
| FAIL, trả dev | transition FAIL + comment ngắn, mỗi lỗi một dòng + mã bug con |
| Dừng giữa chừng / BLOCKED / DỞ | không transition; log thời gian đã làm (nếu adapter có), không log lại khi Pass/Fail sau |
| Lỗi ngoài phạm vi card | bug riêng, link tới card — làm theo bảng quyết định của deployment (mặc định: soạn sẵn rồi hỏi user trước khi tạo) |

- Mỗi lệnh ghi: dry-run (nếu tracker có) → chạy thật cùng tham số → **đọc lại** ticket (status đích + comment).
- Transition chọn theo **tên status đích** trong cấu hình tracker, không theo id.
- Transition không quay lui được ⇒ chuyển nhầm thì báo user, **không** tự chữa bằng chuyển vòng.
- **Đổi trạng thái ⇒ gán lại người nhận**: FAIL ⇒ dev đã fix (người log work / người chuyển sang QC,
  đọc ở changelog + worklog bước 1). Không gán được ⇒ báo user ngay tên người cần gán, ghi vào tiến độ.
- Thời gian làm: chỉ ghi số **đo thật** (nhật ký chạy, trừ lúc chờ user, làm tròn lên 5 phút), không ghi
  đôi. Không tự điền estimate, ngày, assignee user chưa nói.

**Luật viết** (chi tiết ở skill `pam-qc-reporting`): kết luận đời thường lên đầu (người lạ đọc 30 giây
hiểu ai, làm gì, thấy gì, đúng phải là gì); chữ trên màn hình, không tên field/biến/file — chi tiết kỹ
thuật dồn xuống khối *Thông tin cho dev* ở cuối; mã nội bộ kèm chữ giải nghĩa; câu ≤ 25 từ; không kể quá
trình điều tra. **Bug và comment FAIL qua một lượt "đọc lạnh"** (subagent chỉ thấy bản nháp, kiểm hiểu
được không) trước khi ghi. Viết đúng định dạng comment của tracker (Markdown hay wiki markup — xem cấu
hình); nhãn nguồn dạng ngoặc vuông (`[doc]`, `[observed]`) viết thành chữ.

**Ngân sách độ dài:** comment PASS ≤ 15 dòng, FAIL ≤ 10, BLOCKED vì môi trường ≤ 5. Bảng case trong
comment chỉ case trọng tâm ≤ 8 dòng, **một cột kết quả mỗi tầng**; bảng đầy đủ, bảng hồi quy, cột
`TENTATIVE` / `BLOCKED (chờ ai)` nằm trong file đính kèm `<KEY>-ket-qua.md`. Mẫu:
[references/comment-templates.md](references/comment-templates.md).

**PASS thêm dòng "Hồi quy"** (1–2 dòng): n/m bug cũ/case chạy lại đạt · vùng · bên tiêu thụ đã xét (hoặc
`chưa xác định — <thiếu gì>`) · card khác chạm cùng hàm/luồng trong 30 ngày (mã card hoặc `không có —
đã tra <nguồn>`) · chưa chạy (n — lý do | không). Thiếu dòng này ⇒ comment PASS chưa đạt.

**FAIL:** mỗi lỗi trong phạm vi card là một bug con theo mẫu bug log; comment FAIL chỉ ghi mỗi lỗi một
dòng bằng chữ người dùng + mã bug con, không chép lại bước tái hiện. Không tạo được bug con ⇒ đặt
nguyên khối bug log vào comment. Mẫu bug log theo thứ tự đọc của người nhận:

- **Tiêu đề** `[<Màn>] <làm gì> thì <thấy gì sai>` ≤ 90 ký tự — không tên field, không nguyên nhân.
- **Tóm tắt** 2–3 câu: ai / màn nào / làm gì ⇒ thấy gì ⇒ đúng ra phải thế nào ⇒ hậu quả; rồi môi trường + mức độ.
- **Cách tái hiện**: cần có (dữ liệu, vai), bước đánh số mỗi bước một thao tác UI; bảng **Thực tế /
  Mong đợi** so cùng điểm, mong đợi kèm nguồn; ảnh khoanh **đính kèm trên chính issue**; tần suất n/m.
- **Ảnh hưởng** bằng chữ nghiệp vụ (ai bị, dữ liệu đã sai chưa, bản ghi cũ, chỗ khác có thể dính — đã/chưa kiểm).
- **Đề xuất kiểm tra sau fix.**
- **Thông tin cho dev** (cuối): request/response, sai từ điểm nào, nghi ngờ tại `<path>:<hàm>`, commit
  `<sha7>`, nguồn gốc lỗi (mã RC + chữ), đối chứng, phạm vi đã đo.

Trước khi tạo bug: tra tracker các card gần đây cùng triệu chứng — trùng thì bổ sung vào card có sẵn +
comment, không tạo mới. Thiếu một phần, hoặc chưa qua lượt đọc lạnh, thì chưa ghi. Sau khi ghi: đọc lại
bản lưu thô, vỡ định dạng thì sửa ngay.

### 7a. Nguyên nhân gốc: code đè hay test thiếu (FAIL, bug tái phát, retest lần ≥ 2)

Dự án có repo source ⇒ **trước khi** ghi comment FAIL hoặc log bug, truy vết bằng git chỉ đọc (cách làm:
[references/root-cause-trace.md](references/root-cause-trace.md)):

- Tìm commit của fix bị nghi mất (bug tái phát ⇒ mã bug cũ; retest FAIL ⇒ chính card), rồi các commit
  sau giờ QC PASS cũ chạm cùng file/hàm. Không có commit mang mã ticket ⇒ lọc theo tác giả + khung giờ
  card ở dev, đọc diff.
- Ghi vào phần **Nguyên nhân** theo mã: `RC-1 code đè · RC-2 hồi quy do card khác · RC-3 test thiếu ·
  RC-4 thiếu hồi quy · RC-5 fix chưa lên môi trường · RC-6 requirement đổi · RC-7 dữ liệu/môi trường`.
- Đính kèm ảnh timeline cùng ảnh bằng chứng UI (timeline **không thay** ảnh màn hình lỗi). Trên tracker
  chỉ ghi sha7 + đường dẫn trong repo + PR, không đường dẫn máy local.
- Commit đè **không mang mã ticket** ⇒ chưa biết đè nhầm hay cố ý: ghi "nghi ngờ code đè tại `<sha7>`",
  đưa câu hỏi cho dev vào "Cần bạn" — không khẳng định, không nêu tên dev khi user chưa duyệt.
- Không có repo / không xác định được ⇒ ghi "chưa truy được nguyên nhân gốc (lý do)" — không đoán RC.

### 7b. Khi dev bác bug hoặc nói "không phải lỗi" / "không tái hiện được"

1. Không đồng ý xã giao, không phản bác xã giao: **tái hiện lại ngay**, đúng bước và dữ liệu trong báo
   cáo, trên **bản build dev nói tới**.
2. Ba khả năng:
   - **Tái hiện được:** trả lời kèm ảnh/request mới + số lần + build; không tranh luận nguyên nhân.
   - **Không tái hiện được:** nêu đúng khác biệt (build, dữ liệu, vai, thứ tự), đổi một yếu tố mỗi lần.
     Vẫn không được ⇒ `NOT_REPRODUCIBLE` kèm điều đã thử; **không** tự đóng bug.
   - **Dev trích luật/spec:** kiểm trích dẫn (mã + câu trong tài liệu đã duyệt). Đúng ⇒ cập nhật báo cáo.
     Không có nguồn hoặc hai bên hiểu khác ⇒ câu hỏi nghiệp vụ, không tự quyết.
   - Dev bác vì có lối vượt UI sẵn (6e.5) và đúng vậy ⇒ đồng ý, huỷ bug theo luồng tracker.
3. Không sửa expected để khớp lời dev. Không đóng bug vì dev đã "giải thích".
4. Mọi phản hồi nêu **bằng chứng mới**, không nhắc lại câu cũ.
5. Bug bị bác đúng (hành vi đúng thiết kế, có lối vượt) ⇒ ghi vào sổ chất lượng của deployment làm bài học.

## 8. Cập nhật tiến độ, log và thẻ kết quả

- File tiến độ của dự án: trạng thái card, việc tiếp theo, vướng mắc (gồm việc pha B của hotfix).
- Log: một dòng — ngày, mã card, kết quả, nơi lưu bằng chứng, thời gian đã log lên tracker.
- `pam task close <TASK_ID> --outcome <…> --evidence run:<RUN_ID>`; bài học mới đưa vào `--lessons`.
  Outcome của FEATURE_TEST: `PASSED_WITH_EVIDENCE` / `FAILED_WITH_EVIDENCE` (cần run qua gate + đã đóng
  `data_impact_analysis`, và `case_review` khi mức FULL), `DESIGN_ONLY_NOT_RUN`, `BLOCKED`, `INCONCLUSIVE`.
  BUG_RETEST: `FIXED` / `STILL_FAILING` / `NOT_REPRODUCIBLE` / `BLOCKED` / `INCONCLUSIVE`.
- **Thẻ kết quả** — câu trả lời cuối cho user **chỉ là thẻ**, ≤ 10 dòng, không tường thuật lại các bước:
  `<DỰ ÁN> · <KEY> — <PASS|FAIL|BLOCKED|XONG|DỞ>` + Kết quả · Case (pass/tổng) · Bug · Tracker · Cần bạn
  (0–3 việc user phải làm/quyết: gán lại card, ảnh chưa đính kèm, n câu hỏi ở `questions.md`; không có thì
  `không`) · Chi tiết (đường dẫn report). Chạy cổng 6z trước khi viết thẻ.

## Checklist trước khi báo xong

- [ ] Đọc đủ 6 thứ ở bước 1, có changelog; dữ liệu ticket không bị cắt; mọi attachment đã mở
- [ ] Trạng thái đúng chờ QC (hoặc đã báo user và dừng)
- [ ] Requirement mơ hồ đã ghi câu hỏi (kèm đề xuất mặc định); phần không bị chặn vẫn làm; không dùng đề xuất làm oracle
- [ ] Đã chuyển sang "đang test" trước khi chạy
- [ ] Đã kiểm môi trường (5.0) trước khi chạy; không FAIL nào do môi trường
- [ ] Đã tra hạng RR từ sổ rủi ro (không có ⇒ `RR1` + đề xuất bổ sung sổ)
- [ ] Có repo ⇒ đã review nhánh chỉ đọc: bảng nơi gọi theo từng môi trường, **mọi** repo một dòng, AC không thấy code đã tra repo còn lại; code chưa lên môi trường test đã báo
- [ ] `RR1`/`RR2` ⇒ khám phá có charter trước khi viết case (hoặc ghi lý do)
- [ ] Impact analysis có trước test case; case đạt sàn theo hạng, có bốn nhóm kẻ gian/tích hợp/thời gian/dữ liệu cũ, mỗi case có tầng + chạy được; happy path ≤ 50%
- [ ] Cấu hình/dữ liệu dùng chung ⇒ đã kiểm cả hai chiều
- [ ] `RR1` (và `RR2` mức `FULL`) ⇒ reviewer mù kết luận **trước** bước 6
- [ ] Đã đăng checklist trọng tâm cho dev (5.9)
- [ ] Card hotfix ⇒ đi theo 5.8, có việc pha B trong `hotfix_followup`
- [ ] Test plan mở đầu bằng "Rủi ro và thứ tự chạy"; đã chạy theo thứ tự đó
- [ ] Chỉ chạy trên môi trường test đã khai, qua gate; máy ảo chưa có lớp chặn Production ⇒ chỉ chạy tay có người xem
- [ ] Mỗi case chạy đúng tầng đã khai; kết quả ghi `PASS@<tầng>`/`FAIL@<tầng>`; case UI mới `PASS@API` ⇒ DỞ
- [ ] PASS ⇒ đã chạy hồi quy theo vùng gồm **bên tiêu thụ** (6c.1) và card khác PASS 30 ngày (6c.2); comment có dòng "Hồi quy"
- [ ] Hành vi lạ không có nguồn đã duyệt nói sai ⇒ đã hỏi dev (`BLOCKED:DEV-CONFIRM`), không log bug
- [ ] Lỗi che/cắt/tràn đã thử lối vượt sẵn trên màn trước khi log
- [ ] Ảnh đã khoanh + nhãn, đã đính kèm lên ticket trước Pass/Fail
- [ ] Đã qua cổng bằng chứng 6z
- [ ] Comment không có đường dẫn máy local; trong ngân sách: PASS ≤ 15 dòng, FAIL ≤ 10, BLOCKED môi trường ≤ 5
- [ ] Bug đủ mẫu (tiêu đề ≤ 90 ký tự, tóm tắt đời thường, tái hiện, thực tế/mong đợi, ảnh trên chính issue, ảnh hưởng, đề xuất sau fix, khối dev); đã qua lượt đọc lạnh; đã tra trùng
- [ ] FAIL / bug tái phát ở dự án có repo ⇒ đã truy nguyên nhân gốc, ghi mã RC
- [ ] Đổi trạng thái ⇒ assignee đúng; thời gian ghi là số đo thật, không ghi đôi
- [ ] Đã cập nhật tiến độ + log, đã đóng task, trả lời bằng thẻ kết quả

## Lỗi đã từng mắc — đừng lặp lại

1. **Tự đặt luật** ("QC không tự đổi trạng thái") rồi ghi vào comment. Chỉ làm theo luật có nguồn.
2. **Coi test được tầng API là đủ**, tuyên bố case UI "không chạy được" mà chưa thử đường chạy UI; hoặc ghi "chỉ tầng API" rồi vẫn PASS.
3. **Giao kết quả trong chat**, tracker làm sau ⇒ card PASS không có comment, không có ảnh.
4. **Kết luận "không test được" quá sớm** khi một nửa đã xác minh xong.
5. **Không đọc lịch sử trạng thái** ⇒ test cả card đã xong hoặc không thuộc phạm vi.
6. **Log bug cho hành vi đã chốt** vì không đọc comment; hoặc cho hành vi dev cố ý làm mà không hỏi trước.
7. **Thấy lỗi mạng của sandbox rồi bỏ cuộc** thay vì khai đúng host được phép và chạy lại.
8. **Ghi đường dẫn file local làm bằng chứng** trong comment — người đọc không mở được.
9. **Tự điền estimate / thời gian** khi user chưa nói.
10. **Nhờ user đăng nhập hộ** dù đã có tài khoản test trong kho.
11. **Retest đúng câu chữ card, không chạy lại bug cũ cùng vùng** ⇒ bug đã đóng tái phát. Hồi quy theo vùng là bắt buộc.
12. **Bỏ trống nhóm kẻ gian, sự cố tích hợp, thời gian, dữ liệu cũ** — bug nặng nhất hay nằm ở đó.
13. **Chỉ đếm nơi gọi trên một nhánh** — nhánh production có nơi gọi mà nhánh test không có.
14. **Fixture toàn số chia hết** — không lộ được lỗi làm tròn.
15. **Sửa cấu hình dùng chung mà chỉ kiểm một chiều**, dữ liệu chọn tiện tay nên lỗi không hiện ⇒ tái phát nhiều lần.
16. **Card sau sửa cùng luồng mà không chạy lại hồi quy của card trước** ⇒ từng card PASS đúng câu chữ, bug cũ vẫn tái phát (6c.2).
17. **Thiếu đối chứng dương mà vẫn FAIL**: fixture bị xoá, API trả 200 rỗng cho đối tượng đã mất ⇒ "0 dòng" bị đọc là "hệ thống không ghi". Đối chứng dương cũng rỗng/lỗi ⇒ `BLOCKED:DATA`/`BLOCKED:ENV`; kiểm fixture còn sống trước khi kết luận.
18. **Đường API ≠ đường người dùng**: dựng fixture qua API nhận cả thứ UI không cho nhập rồi kết luận về luồng người dùng. Dựng qua đường người dùng thật; dựng bằng API thì ghi rõ, case khai UI vẫn DỞ.
19. **Kết luận PASS khi evidence còn FAIL/BLOCKED** — đếm từng verdict trong file kết quả trước khi viết kết luận.
20. **AC hiểu được hai cách mà chọn thầm một** — liệt kê cả hai cách hiểu kèm hệ quả, hỏi, vẫn chạy phần không phụ thuộc.
21. **Chạy khi môi trường đã hỏng** ⇒ card bị FAIL oan, comment dài vô ích. Kiểm môi trường trước (5.0).
22. **Report đúng nhưng không ai hiểu**: tiêu đề nhồi tag và tên field, chi tiết code trộn vào phần thực tế, mã nội bộ không giải nghĩa, ảnh nằm ở card khác, comment quá dài. Tóm tắt đời thường lên đầu, kỹ thuật dồn cuối, giữ ngân sách độ dài.
23. **Log bug UI bị che/tràn khi màn đã có lối vượt** (cuộn, thu nhỏ) ⇒ dev bác. Thử lối vượt trước.
