---
name: pam-qc-test-planning
description: Thiết kế plan, GWT cases và RTM có oracle nguồn theo hạng rủi ro RR của tính năng (tra từ sổ rủi ro dự án), 12 kỹ thuật (gồm kẻ gian, sự cố tích hợp, thời gian, dữ liệu cũ), ma trận tính năng × 14 chiều cho RR1/RR2, tầng bắt buộc và nhãn chiều trên từng case, case chạy được (dữ liệu có con số, expected kèm phép tính, đọc lại ở đâu, đối chứng dương), cấu hình/dữ liệu dùng chung kiểm mọi bên đọc × cả hai chiều, và review độc lập trước execution. Bắt buộc bảng truy vết AC, bảng truy vết phần tử quan sát, đề xuất cho chỗ thiếu tài liệu, case âm, và self-review có đếm (bằng script khi deployment có) trước khi giao.
---

# Test planning

> Thư mục `references/` cạnh file này giữ ví dụ và mẫu đã tách. Lõi ở đây giữ mọi luật BẮT BUỘC, cổng chặn, checklist và "Lỗi đã từng mắc". Mỗi chỗ tách có dòng trỏ tới file; **ĐỌC file đó khi tới bước ấy**. Phong bì giao vai phải trỏ cả `references/`.

Đọc [`WORKFLOW_AND_GATES.md`](../pam-harness/references/WORKFLOW_AND_GATES.md); dùng models/gates thực thi. Plan giữ objective, test basis+version, include/exclude, layers, strategy/roles, environment/fixture/data, dependency, risk/priority, stop-resume, reporting và approval state.

Case giữ stable ID/revision, requirement/AC link, title, preconditions, role, test data, steps, expected+oracle cite, layer/env, priority/dependencies, **kỹ thuật sinh ra case**, **tầng bắt buộc**, **nhãn chiều**, NOT_RUN và evidence placeholder. Case có một primary concern. Rule chưa chốt giữ BLOCKED/TENTATIVE theo BẮT BUỘC 7, không làm expected theo intuition.

Coverage công bố numerator/denominator+RTM theo confirmed conditions/design/automation/executed/passed. Tạo case không phải executed hoặc PASS; mock xanh chỉ automation code validation. Exploratory dùng charter bounded thay vì đòi full AC.

Định nghĩa dùng chung — đọc khi cần, không chép lại:

| Thứ | File |
|---|---|
| Hạng RR của tính năng | sổ rủi ro của dự án `<thư mục dự án>/knowledge/risk-register.md`; sàn độ sâu ở BẮT BUỘC 0 |
| 14 chiều, nhãn chiều, nhãn tầng, `PASS@`/`FAIL@` | BẮT BUỘC 8 và 9 dưới đây |
| Lý do `BLOCKED:` | `BLOCKED:BA` (chờ câu hỏi nghiệp vụ) · `BLOCKED:ENV` (môi trường) · `BLOCKED:DATA` (không dựng được dữ liệu) |
| Tình huống kẻ gian và sự cố (nguồn cho #9–#12) | danh mục kẻ gian/sự cố của deployment, nếu có |
| Vùng hồi quy | [regression-by-touched-area](references/regression-by-touched-area.md); sổ `<thư mục dự án>/knowledge/regression-zones.md` |

Skill có **12 mục BẮT BUỘC (0–11)**. Thứ tự làm: 0 → 3 → 6 → 1, 2 → 8 → 11 → 9 → 4 → 7 → 10 → 5.

---

## BẮT BUỘC 0 — Hạng rủi ro RR và sàn độ sâu

Hạng `RR1`–`RR4` của tính năng **tra từ sổ rủi ro của dự án**
`<thư mục dự án>/knowledge/risk-register.md`. Không tự khai, không tự chấm lại trong lúc viết case.

- Code đã trả hạng (khi mở task) ⇒ dùng đúng hạng đó.
- Tính năng **chưa có trong sổ**, hoặc dự án **chưa có sổ** ⇒ coi là `RR1`, và ghi một dòng đề xuất
  bổ sung sổ (owner duyệt). Không hạ hạng vì "trông có vẻ nhỏ".
- Thấy hạng trong sổ có vẻ sai ⇒ vẫn dùng hạng trong sổ, ghi đề xuất chấm lại vào phần giao việc.

Ghi hạng ở đầu file case, mỗi tính năng một dòng, đúng dạng (script đọc dòng này):

```
Hạng RR: RR1 — nguồn: risk-register.md, dòng "Đổi điểm lấy voucher"
```

File có nhiều tính năng ⇒ đặt dòng `Hạng RR:` ngay dưới heading của từng tính năng; mọi dòng bảng truy
vết AC phía sau dùng hạng gần nhất phía trên.

**Sàn số điều kiện test trên mỗi AC/rule** (một điều kiện = một case có một mục đích):

| Hạng | Điều kiện test / AC tối thiểu | Ma trận 14 chiều (BẮT BUỘC 8) | Mức task |
|---|---|---|---|
| RR1 | ≥ 6 | bắt buộc | `FULL` |
| RR2 | ≥ 4 | bắt buộc | `FULL` |
| RR3 | ≥ 2 | không; đi 12 kỹ thuật ở BẮT BUỘC 2 | `LIGHT` (giữ `FULL` nếu code đã tính `FULL`) |
| RR4 | ≥ 2 | không; đi 12 kỹ thuật ở BẮT BUỘC 2 | `LIGHT` (giữ `FULL` nếu code đã tính `FULL`) |

Sàn 2 của RR3/RR4 **chính là** luật ≥1 dương + ≥1 âm của BẮT BUỘC 1 — không hạng nào nới luật đó.
Dòng nào của bảng truy vết mang mã AC hoặc mã rule (`AC-…`, `BR-…`, `NFR-…`) đều được đếm theo sàn
này. Cùng một mã nằm ở nhiều bảng truy vết (rule dùng chung hai tính năng) ⇒ case của mọi dòng được
gộp trước khi đếm.

**Miễn có lý do.** Bảng truy vết có thể kèm một cột `Sàn` (hoặc `Miễn`, `Ghi chú sàn`) cho dòng **không
phải rule chính** của tính năng đang viết case. Ô dùng đúng một trong bốn dạng, lý do cụ thể:

| Dạng ô | Dùng khi | Miễn |
|---|---|---|
| `trích — <thuộc tính năng / nguồn nào>` | rule của tính năng khác, chỉ được trích để đối chiếu | sàn và luật dương + âm |
| `chờ — <mã câu hỏi / xung đột>` | rule đang chờ trả lời (`DX-`, `Q-`, `CF-`…) | sàn và luật dương + âm |
| `dưới sàn — <lý do>` | rule hai nhánh, quyết định, invariant không có đủ điều kiện khác nhau | sàn |
| `sàn không đạt: <lý do>` | biết thiếu, đã nêu ở "Chưa xét và lý do" | sàn |

- Lý do rỗng hoặc chung chung (`ok`, `không cần`, `n/a`…) ⇒ không được miễn.
- **Không dùng miễn để né sàn của rule chính.** Rule chính của tính năng phải đạt sàn bằng case. Mã
  `DEC-`, `INV-` không tự được miễn theo tiền tố — phải có ô `Sàn`.
- Mọi dòng miễn được liệt kê (bằng script hoặc đếm tay) ở mục "Miễn có lý do (n)"; reviewer soát từng dòng (mục Review độc lập). Tính năng `RR1`/`RR2` phải có ít nhất một case `P1` (BẮT BUỘC 4).

`RR1`/`RR2`: trước khi viết case phải có **ghi chú khám phá có charter** (session khám phá có phạm vi, mục tiêu, thời lượng).
Ghi chú đó là nguồn của bảng phần tử quan sát (BẮT BUỘC 6). Không có môi trường để khám phá ⇒ ghi
`khám phá: chưa chạy — <lý do>` trong phần giao việc.

## BẮT BUỘC 1 — Bảng truy vết AC

Mỗi acceptance criteria phải có **≥1 case dương và ≥1 case âm**. Không có bảng này thì bộ test
chưa giao được.

| AC | Case dương | Case âm | Kỹ thuật đã dùng |
|---|---|---|---|
| AC-1 | TC-01 | TC-02, TC-03 | EP, BVA |
| AC-2 | TC-04 | TC-05 | decision table |

Cột đầu nhận mã AC hoặc mã rule: `AC-1`, `AC-CMS-12`, `BR-01`, `BR-CHK-07`, `NFR-3`, hoặc có tiền tố
tính năng (`voucher-AC-03`). Bảng rule không tách cột dương/âm (vd. `| BR | #TC | Test case |`) vẫn đọc
được, nhưng khi đó script không biết case nào âm ⇒ bộ mới phải có hai cột "Case dương" / "Case âm".

AC nào chỉ có case dương → **thiếu**, phải bù. AC nào không map được case nào → lập đề xuất theo
BẮT BUỘC 7; không lập nổi thì ghi `BLOCKED: <câu hỏi cho PO>`. Cả hai đường đều **không bịa expected**.

Số mã case khác nhau trên một dòng phải đạt sàn của hạng (BẮT BUỘC 0). `DX`/`BLOCKED` thay được case
cho luật dương/âm nhưng **không** được đếm vào sàn.

AC chỉ là **mẫu số thứ nhất**. Phủ 100% AC chưa nói gì về phần hệ thống mà AC không nhắc — đó là
việc của BẮT BUỘC 6 và BẮT BUỘC 8.

## BẮT BUỘC 2 — Áp dụng có chủ đích 12 kỹ thuật

Với mỗi feature, đi hết danh sách này và ghi rõ **áp dụng** hay **không áp dụng vì sao**. Không
được im lặng bỏ qua. Cột "Nhãn chiều" là nhãn mà case sinh từ kỹ thuật đó mang (BẮT BUỘC 9).

| # | Kỹ thuật | Nhãn chiều | Khi nào bắt buộc | Case tối thiểu |
|---|---|---|---|---|
| 1 | Phân vùng tương đương (EP) | `NEG` (vùng sai), `HAPPY`/`ALT` (vùng đúng) | input có miền giá trị | 1 case/vùng hợp lệ + 1/vùng không hợp lệ |
| 2 | Giá trị biên (BVA) | `BVA` | có ngưỡng, số lượng, tiền, ngày | min−1, min, max, max+1; tiền/regulated dùng 3-value và **biên phải có nguồn**, không bịa threshold |
| 3 | Bảng quyết định | theo chiều của tổ hợp | từ 2 điều kiện trở lên kết hợp | đủ tổ hợp có nghĩa, không chỉ tổ hợp "all true" |
| 4 | Chuyển trạng thái | `STATE` | đối tượng có trạng thái (đơn, phiếu, ticket) | mọi chuyển **hợp lệ** + ít nhất 2 chuyển **bị cấm** |
| 5 | Phân quyền / vai trò | `ROLE` | có role, scope, chi nhánh, kho | mỗi role: thấy được gì + **bị chặn gì**; thêm case role thấp thử truy cập trực tiếp URL/API |
| 6 | Dữ liệu sai | `NEG` | mọi form, mọi import | sai định dạng, rỗng, trùng, vượt độ dài, ký tự đặc biệt, Unicode/dấu |
| 7 | Đồng thời / lặp lại | `CONC` | có ghi dữ liệu | submit 2 lần, 2 phiên cùng sửa 1 record, F5 giữa luồng, idempotency |
| 8 | Ảnh hưởng chức năng liên quan (regression) | `E2E` | luôn luôn | **"Chức năng kề" = các điểm tiêu thụ** mà `pam-qc-data-impact` liệt kê ra từ data flow map, không phải cảm nhận. Tối thiểu 2 case, và **mọi** điểm tiêu thụ phải có case hoặc một lý do viết ra |
| 9 | Kẻ gian / lạm dụng | `ABUSE` | có thực thể mang giá trị (tiền, điểm/xu, voucher, tồn, công nợ, quyền), mã bí mật (OTP, mã giới thiệu, mã voucher), ngưỡng hoặc hạn mức | mỗi tình huống **áp được** trong danh mục kẻ gian ⇒ 1 case; tình huống không áp ghi lý do. Chỉ vai `abuse-tester` thiết kế bước tấn công và chạy (xem dưới) |
| 10 | Sự cố tích hợp / mạng | `INTEG` | có bên thứ ba, webhook, thanh toán, đồng bộ app ↔ server, nhiều hệ thống | mỗi điểm tích hợp ≥ 2: mất mạng hoặc tắt app giữa luồng ghi; bên thứ ba trả chậm / trả sai / trả hai lần. Oracle là trạng thái đọc lại sau sự cố |
| 11 | Thời gian | `TIME` | có hạn dùng, lịch, kỳ, cooldown, giờ mở/đóng, múi giờ | mỗi mốc thời gian có nguồn: ngay trước / đúng / ngay sau; qua nửa đêm, cuối tháng, cuối năm; giờ thiết bị khác giờ server |
| 12 | Dữ liệu cũ / di trú | `LEGACY` | đổi cấu trúc dữ liệu, rule mới áp lên bản ghi đã có, deploy giữa luồng | bản ghi tạo **trước** thay đổi: đọc, sửa, huỷ; bản ghi đang dở luồng lúc deploy. Hỏi "bản ghi cũ tự đúng lại hay cần dev xử lý" |

Kỹ thuật nào không áp dụng thì ghi một dòng lý do, ví dụ `#7 không áp dụng: màn chỉ đọc`.

**Nơi gọi phần đã sửa (#8, bắt buộc khi task có diff).** Liệt kê **mọi nơi gọi** hàm/đoạn đã sửa trên nhánh của
**TỪNG môi trường** — nhánh test và nhánh production có thể khác nhau. Tự đếm bằng `git grep` trên từng nhánh (hoặc
lấy bảng "Nơi gọi phần đã sửa theo môi trường" của report review nhánh); không chép số nơi gọi từ mô tả
của dev hay của vai khác.

Bảng nơi gọi có 4 cột: *Nơi gọi* · *Nhánh test* (có/không) · *Nhánh production* (có/không) · *Case / lý do loại*. Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md) mục "#8".

- Mỗi nơi gọi **≥ 1 case** hoặc **lý do loại** đọc được.
- Nơi gọi chỉ có ở một môi trường ⇒ câu hỏi cho dev + case `BLOCKED:ENV` ghi rõ "không kiểm được ở môi trường test";
  nêu trong "5 rủi ro lớn nhất" nếu đường đó chạm giá trị.
- Không có diff (dự án không có repo source) ⇒ ghi `nơi gọi: không có source` trong phần giao việc.

**Nguồn tình huống cho #9–#12** là danh mục kẻ gian và sự cố của deployment (không có ⇒ dùng cột "Khi nào bắt buộc"
ở trên làm danh mục và ghi lại các tình huống đã xét). Đi hết danh mục, đừng nghĩ từ đầu: tình huống nào áp được thì thành case, không áp thì một dòng lý do.

**Kẻ gian (#9) — phân vai:** người viết case xét danh mục và tạo case `ABUSE` ở dạng mục tiêu + oracle
(vd. "dùng một voucher hai lần không được trừ hai lần; oracle: số lượt còn lại đọc lại"). **Chỉ vai
`abuse-tester` viết bước tấn công chi tiết và chạy phần này**; reviewer không đóng vai kẻ gian. Phiên
không gọi được `abuse-tester` ⇒ case `ABUSE` giữ `NOT_RUN` và ghi vào mục "Chưa xét và lý do" của phần
giao việc — không tự chạy thay, không xoá case.

Bảng quyết định (#3) là cách sinh case, dùng được trong mọi chiều. `UX`, `NFR` không có kỹ thuật riêng:
xét theo [checklist ui-ux-review](references/ui-ux-review.md) và yêu cầu phi chức năng của dự án.

## BẮT BUỘC 3 — Đọc bug cũ trước khi thiết kế

Trước khi viết case, đọc lịch sử lỗi của dự án để biết vùng nào hay vỡ:

1. Tracker: tool tìm kiếm của tracker adapter, ví dụ truy vấn kiểu
   `project = <KEY> AND issuetype in (Bug, "Bug stand-alone") AND <module/label liên quan>`
2. Workspace: `<thư mục dự án>/bugs/` và `<thư mục dự án>/TestCase/` (các dự án cũ dùng
   `TestCase/`; `_template` dùng `bugs/ testcases/ reports/`)
3. Sổ vùng hồi quy `<thư mục dự án>/knowledge/regression-zones.md` (khi đã có): bug đã đóng trong
   vùng mà tính năng chạm tới.

Mỗi vùng đã từng có ≥2 bug → **thêm case riêng cho vùng đó**, ghi rõ `nguồn: <mã bug cũ>`. Lỗi
lọt lại là lỗi nặng nhất của QC; vùng đã vỡ một lần thì vỡ lại được.

## BẮT BUỘC 4 — Ưu tiên theo rủi ro

Mỗi case có `priority` đặt theo **rủi ro nghiệp vụ**, không theo thứ tự viết:

| Mức | Nghĩa |
|---|---|
| P1 | Tiền, tồn kho, công nợ, quyền truy cập, mất/sai dữ liệu không hồi được |
| P2 | Nghiệp vụ chính sai nhưng phát hiện được và sửa được |
| P3 | Hiển thị, UX, trường hợp hiếm |

Feature chạm tiền hoặc tồn kho mà **không có case P1** → thiết kế sai, làm lại. Tính năng `RR1`/`RR2`
mà không có case P1 → cũng làm lại.

`P1–P3` gán cho **case**; `RR1–RR4` gán cho **tính năng**. Không dùng thang này thay thang kia. Thứ tự
chạy: hạng RR trước, rồi P trong cùng hạng (mục "Rủi ro và thứ tự chạy" ở phần giao việc).

## BẮT BUỘC 5 — Self-review trước khi giao

Tự chạy checklist này; **fail bất kỳ dòng nào thì tự làm lại**, không giao rồi chờ user phát hiện:

- [ ] Có dòng `Hạng RR:` cho mọi tính năng, lấy từ sổ rủi ro (tính năng chưa có trong sổ ⇒ `RR1`)
- [ ] Mọi AC có ≥1 case dương **và** ≥1 case âm
- [ ] Mọi AC đạt sàn điều kiện test của hạng (RR1 ≥ 6 · RR2 ≥ 4 · RR3/RR4 ≥ 2), trừ dòng có ô `Sàn` miễn
      đúng một trong bốn dạng — và không dòng miễn nào là rule chính của tính năng
- [ ] Tính năng `RR1`/`RR2` có ma trận tính năng × 14 chiều, **không ô nào trống** (BẮT BUỘC 8)
- [ ] Tính năng `RR1`/`RR2` có ghi chú khám phá có charter, hoặc đã ghi vì sao chưa chạy
- [ ] Case happy path **≤ 50%** tổng số case
- [ ] Có case biên ở mọi ngưỡng/số lượng/tiền/ngày
- [ ] Có case âm ở mọi input nhận dữ liệu
- [ ] Đã đi hết 12 kỹ thuật, kỹ thuật bỏ qua đều có lý do viết ra
- [ ] Đã đi hết danh mục kẻ gian và sự cố cho #9–#12; tình huống không áp có lý do
- [ ] Case `ABUSE` để vai `abuse-tester` chạy; không vai nào khác chạy thay
- [ ] Đã đọc bug cũ, vùng hay lỗi có case riêng ghi `nguồn:`
- [ ] Có case P1 nếu feature chạm tiền/tồn/quyền, hoặc tính năng là `RR1`/`RR2`
- [ ] Có ≥2 case regression ở chức năng kề, và **mọi điểm tiêu thụ** trong impact analysis đều có case hoặc lý do bỏ
- [ ] Có diff ⇒ bảng nơi gọi phần đã sửa trên nhánh **từng môi trường**, đếm bằng lệnh; mỗi nơi gọi có case hoặc lý do
      loại; nơi gọi chỉ có ở một môi trường ⇒ câu hỏi dev + case `BLOCKED:ENV` (BẮT BUỘC 2, #8)
- [ ] Tính năng tính tiền/điểm/xu/tồn có ít nhất một bộ số **không chia hết** (và dòng khác giá trị khi phân bổ theo
      tỷ trọng); expected nói rõ làm tròn và phần dư (BẮT BUỘC 10)
- [ ] Mỗi case ghi **kỹ thuật nào sinh ra nó**, **tầng bắt buộc** và **nhãn chiều** (BẮT BUỘC 9)
- [ ] Không case nào khai tầng `API` khi hành vi có mặt trên giao diện
- [ ] Không case nào có expected kiểu "hiển thị đúng" mà không nói đúng là gì
- [ ] Mọi case đạt BẮT BUỘC 10: tiền điều kiện có con số, bước đánh số một thao tác, expected là con số
      kèm phép tính, danh sách "đọc lại ở đâu", luật bảo toàn (khi chạm tiền/điểm/tồn), đối chứng dương
      cho case âm, oracle là trạng thái đọc lại
- [ ] Card chạm cấu hình/dữ liệu dùng chung ⇒ có bảng bên đọc/ghi; mỗi cặp (A, B) có case **cả hai chiều**, chiều nào
      cũng mang kết quả PASS/FAIL (không chỉ `TENTATIVE`); mỗi dòng dữ liệu ghi `kiểu` và có đủ kiểu thiếu phần tử /
      rỗng / biên — hoặc dòng `#11 không áp dụng: <lý do>` (BẮT BUỘC 11)
- [ ] Mọi case gắn `AUTO` / `CANDIDATE` / `MANUAL` có lý do, không gắn đồng loạt một giá trị
- [ ] Đã tự thử 5 case ngẫu nhiên (≥2 chạm tiền/điểm/tồn) theo câu hỏi ở BẮT BUỘC 10; ghi 5 mã vào phần
      giao việc
- [ ] Rule chưa chốt đánh `BLOCKED`/`TENTATIVE`, không bịa
- [ ] Mọi phần tử quan sát trong phạm vi có case, đề xuất `DX`, hoặc `OUT:` kèm lý do (BẮT BUỘC 6)
- [ ] Mọi chỗ thiếu tài liệu có `DX` hoặc `BLOCKED` kèm câu hỏi; không expected nào đứng trên
      `[observed]`/`[code]`/`[assumed]` mà case không mang `TENTATIVE` (BẮT BUỘC 7)
- [ ] Mọi `[observed]` mâu thuẫn tài liệu/invariant hoặc vô lý nghiệp vụ đã được nêu là nghi vấn lỗi,
      không nằm trong expected của case nào
- [ ] Phần giao việc mở đầu bằng "Rủi ro và thứ tự chạy"
- [ ] Kiểm truy vết sạch **ở mức `--strict`**, hoặc ghi rõ từng cảnh báo còn lại và lý do; ghi
      `đếm tay` nếu deployment không có script

Đếm tỉ lệ happy path và báo con số trong phần giao việc, ví dụ
`24 case: 9 dương (37%), 11 âm, 4 biên`.

**Đếm bằng script, đừng đếm bằng mắt** — model tự đếm hay sót và hay tự tin quá mức. Deployment có
script truy vết (đọc file plan + file case, cờ `--strict`) thì chạy nó; không có thì đếm tay theo đúng
các mục dưới và ghi `đếm tay` vào Coverage.

Phải báo: AC thiếu case dương hoặc case âm, phần tử quan sát chưa xử lý, case không được bảng truy
vết nào nhắc tới, bảng truy vết trỏ tới case không tồn tại, expected đứng trên nhãn không dùng được,
và số `DX` đang chờ duyệt. Case không được bảng nào nhắc có hai khả năng: thừa, hoặc **mẫu số đang
thiếu một dòng** — khả năng sau hay gặp hơn; bổ sung dòng rồi kiểm lại.

Ở mức `--strict` (hoặc khi đếm tay) các mục sau là **lỗi**, không phải cảnh báo: ô trống trong ma trận,
tính năng thiếu chiều; tính năng `RR1`/`RR2` không có ma trận; case thiếu nhãn tầng hoặc nhãn chiều;
AC/rule dưới sàn điều kiện test của hạng đã khai. In số case theo chiều và theo hạng — chép vào dòng
Coverage.

Soát **bộ case cũ** và viết **case bổ sung** bằng cùng cách đếm, nhưng tách phần mới khỏi phần cũ:
đừng đưa file cũ vào làm đối tượng chính chỉ để trích case cũ — mọi lỗi của bộ cũ sẽ bị tính cho bộ mới.
Kết quả soát bộ cũ là báo cáo độ phủ, không phải lý do nới luật cho bộ mới: case viết mới vẫn phải qua
mức `--strict`.

## BẮT BUỘC 6 — Mẫu số thứ hai: phần tử quan sát được

Dự án thiếu tài liệu thì phần lớn hành vi không nằm trong AC nào. Mẫu số thứ hai là **những gì hệ
thống thật sự có** trong phạm vi task: mỗi màn hình, nút/thao tác, ô nhập, trạng thái, thông báo,
API thấy được ở runtime recon, ở evidence cũ (Bước 0 của `pam-qc-data-impact`), hay ở ghi chú khám
phá được giao kèm.

Bảng có 4 cột: *Phần tử* (`OB-n`) · *Thấy ở đâu* (`[observed EV-nn]`) · *Gắn với* (AC hoặc "không AC nào") · *Case / xử lý*. Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md) mục "BẮT BUỘC 6".

- **Không dòng nào được trống cột cuối.** Mỗi phần tử kết thúc ở một trong ba chỗ: case, đề xuất
  `DX` (BẮT BUỘC 7), hoặc `OUT: <lý do đọc được>`.
- Phần tử không gắn được AC nào là một `GAP` tài liệu ⇒ đi BẮT BUỘC 7.
- Phần tử **đọc** dữ liệu mà task ghi ra là một điểm tiêu thụ. Chưa có trong data flow map thì thêm
  vào map trước, rồi nó đi theo kỹ thuật #8.
- Ghi chú khám phá dùng mã `OB-`/`EV-` thì giữ nguyên mã đó, không đánh số lại.
- `TEST_DESIGN_ONLY` không có môi trường ⇒ lập bảng từ evidence cũ và tài liệu giao diện. Không có
  nguồn nào thì ghi `mẫu số quan sát: không có nguồn` trong phần giao việc — đó là giới hạn phải nói
  ra, không phải lý do bỏ bảng.

## BẮT BUỘC 7 — Thiếu tài liệu: lập đề xuất, không dừng và không bịa

Gặp chỗ tài liệu không nói (AC thiếu, ô ma trận trống, phần tử `GAP` ở BẮT BUỘC 6) có ba cách làm
sai: dừng cả bộ để chờ trả lời, tự chọn một expected rồi im lặng, hoặc lấy `[observed]` làm
expected. Cách đúng là lập một **đề xuất** để người có quyền duyệt một lần là xong:

Mỗi `DX-nn` có đúng các dòng: *Thiếu* · *Bằng chứng* (`[observed]`/`[doc]`) · *Đề xuất* · *Phương án khác* · *Sai thì mất gì* · *Mức* (THẤP/VỪA/CAO) · *Trạng thái* (CHỜ DUYỆT + case đang giữ `TENTATIVE`). Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md) mục "BẮT BUỘC 7".

Mức quyết định ai chốt:

| Mức | Là gì | Xử lý |
|---|---|---|
| THẤP | validation, thông báo, định dạng thông thường; sai thì thấy ngay và sửa rẻ | Pam tự chốt theo thông lệ và **không hỏi**; liệt kê ở mục "Pam tự chốt" khi giao để người đọc phản đối được |
| VỪA | nghiệp vụ chính nhưng không chạm giá trị | gom chung với mức CAO thành **một lượt hỏi duy nhất** |
| CAO | chạm thực thể mang giá trị (tiền, xu/điểm, voucher, tồn kho, công nợ, quyền) hoặc dữ liệu không hồi được | cần người duyệt; kèm câu hỏi soạn sẵn cho BA/PO dạng "nếu A thì expected…, nếu B thì…" |

Luật trạng thái:

- **Có đề xuất ⇒ case viết theo đề xuất, trạng thái `TENTATIVE`, oracle ghi `[assumed] DX-xx`.** Case
  vẫn chạy được ở execution. Kết quả lệch đề xuất **không phải bug**: ghi "cần xác nhận nghiệp vụ
  DX-xx". Chỉ expected đứng trên nguồn dùng được mới kết luận được là bug: `[confirmed …]` (kể cả `[confirmed
  DEC-xx]`), `[doc]` có phê duyệt, `[bugfix <mã bug>]`, `[derived từ <mã nguồn>: <phép suy>]`. `[derived]`
  thiếu mã nguồn hoặc phép suy coi như `[assumed]`.
- **Không lập nổi đề xuất** (không có bằng chứng nào nghiêng về bên nào) ⇒ `BLOCKED: <câu hỏi>` như
  cũ. `BLOCKED` là ngoại lệ, không phải mặc định.
- **Được duyệt** ⇒ ghi một mã `CF-xx` vào sổ xác nhận (**ai** duyệt, **ở đâu**), đổi oracle thành
  `[confirmed CF-xx]`, bỏ `TENTATIVE`, và ghi rule vào knowledge của dự án để lần sau không hỏi lại.
  Người duyệt là QC chứ không phải BA/PO thì `CF` ghi đúng như vậy; với mức CAO, câu hỏi cho BA/PO
  **vẫn mở** ở dạng NON_BLOCKING.
- **Bị bác, hoặc có nguồn mới nói khác** ⇒ tìm mọi case mang mã `DX-xx` đó rồi sửa cả cụm; đừng sửa
  lẻ từng case theo trí nhớ.
- **Không có ai để hỏi** (chạy tự hành, `TEST_DESIGN_ONLY`) ⇒ giữ `CHỜ DUYỆT` và **đi tiếp**. Danh
  sách chờ duyệt nằm ở phần giao việc.

**Quan sát là bằng chứng cho đề xuất, không phải đáp án.** Lấy "hệ thống đang làm vậy" làm expected
thì bug có sẵn biến thành kết quả mong đợi và không bao giờ bị bắt nữa. Coi một `[observed]` là
**nghi vấn lỗi** khi nó:

- mâu thuẫn với một `[doc]`/`[confirmed]`, hoặc với một invariant của thực thể bị chạm;
- không nhất quán với tính năng tương tự trong cùng dự án;
- vô lý về nghiệp vụ: số âm, trừ hai lần, mất dữ liệu, vượt quyền.

Khi đó đề xuất nghiêng về phía **ngược** với hành vi hiện tại, case là case đối chứng, và nghi vấn
được nêu riêng trong phần giao việc.

## BẮT BUỘC 8 — Ma trận tính năng × 14 chiều (RR1/RR2)

Tính năng `RR1`/`RR2` phải xét **đủ 14 chiều**. Mỗi ô kết thúc ở **một case** (mã TC), **một đề xuất**
`DX`/`BLOCKED: <câu hỏi>`, hoặc `không áp dụng: <lý do>`. Ô trống = chưa xét = bộ test chưa giao được.
`RR3`/`RR4` không cần ma trận; đi 12 kỹ thuật ở BẮT BUỘC 2.

Dòng là chiều, cột là tính năng; nhãn chiều viết đúng chữ hoa để script đọc được:

Ma trận: dòng là 14 chiều (HAPPY, ALT, NEG, BVA, STATE, ROLE, CONC, E2E, ABUSE, INTEG, TIME, LEGACY, UX, NFR), cột là tính năng kèm hạng; mỗi ô là mã TC, `DX-nn`/`BLOCKED: <câu hỏi>` hoặc `không áp dụng: <lý do>`. Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md) mục "BẮT BUỘC 8".

Nhiều tính năng không vừa một bảng ⇒ **tách bảng ngang** (mã `F-xx` ở tên cột; không có mã thì tên cột phải giống hệt) hoặc **bảng dọc** `Mã tính năng | Chiều | Case / lý do`; script gộp cả hai qua nhiều bảng, nhiều file. Mỗi tính năng phải đủ 14 chiều tính gộp mọi bảng; script báo chiều thiếu theo từng tính năng. Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md).

- Một case có thể nằm ở nhiều ô nếu nó thật sự phủ cả hai chiều; đừng đếm một case cho năm chiều để
  ma trận trông đầy.
- `không áp dụng` phải có lý do đọc được và kiểm được ("không gọi bên ngoài", không phải "không cần").
- Nghĩa từng chiều: `HAPPY` luồng chính · `ALT` luồng phụ hợp lệ · `NEG` dữ liệu/thao tác sai · `BVA` biên ·
  `STATE` chuyển trạng thái · `ROLE` phân quyền · `CONC` đồng thời/lặp · `E2E` điểm tiêu thụ/luồng nối ·
  `ABUSE` kẻ gian · `INTEG` sự cố tích hợp/mạng · `TIME` thời gian · `LEGACY` dữ liệu cũ/di trú · `UX` dùng
  được · `NFR` phi chức năng.

## BẮT BUỘC 9 — Mỗi case khai tầng bắt buộc và nhãn chiều

Mỗi case khai hai trường, viết theo một trong hai dạng mà script đọc được:

```
### TC-12 Dùng một voucher hai lần
- Tầng: UI
- Chiều: ABUSE
```

hoặc trong bảng case có **cột tên `Tầng` và cột tên `Chiều`** (`| TC | Tiêu đề | Tầng | Chiều | … |`).
Nhãn chỉ được đọc từ hai chỗ đó: chữ `BVA` ở cột Kỹ thuật **không** phải nhãn chiều. Mã AC/rule cũng
chỉ được đọc từ ô đầu dòng của bảng truy vết hoặc cột ánh xạ (`Maps to`, `AC`, `BR`, `Rule`…) của bảng
case — dòng tiêu đề nhóm trong bảng case và heading không được tính là AC.

- **Tầng bắt buộc** là tầng mà case **phải** PASS thì mới tính là PASS: `API` · `UI` (web) · `IOS` ·
  `ANDROID` · `MINIAPP`. **Mặc định `UI`**; chỉ khai `API` khi hành vi không có mặt trên giao diện (vd.
  vai thấp gọi thẳng endpoint). App có cả hai nền tảng ⇒ khai cả `IOS, ANDROID`: mỗi nền tảng một kết
  quả riêng, `PASS@IOS` không nói gì về Android.
- Tầng không chạy được vì giới hạn đã khai trong README dự án ⇒ vẫn khai tầng thật; phần thực thi ghi
  "chưa kiểm ở tầng X — giới hạn đã khai". Không hạ tầng xuống `API` để case chạy được.
- **Nhãn chiều**: một hoặc vài nhãn trong 14 nhãn ở BẮT BUỘC 8 (`HAPPY` `ALT` `NEG` `BVA` `STATE`
  `ROLE` `CONC` `E2E` `ABUSE` `INTEG` `TIME` `LEGACY` `UX` `NFR`). Áp cho mọi hạng, kể cả `RR3`/`RR4`.
- Kết quả thực thi ghi theo tầng: `PASS@<tầng>` / `FAIL@<tầng>` (`pam-qc-execution` mục "Kết quả theo
  tầng"). Case khai `UI` mới có `PASS@API` là **chưa PASS**.

## BẮT BUỘC 10 — Case phải chạy được

Đủ nhãn, đủ truy vết mà case vẫn **mỏng** ("Bước: gửi callback 2 lần. Expected: một phiếu thu, không nhân
đôi"; tiền điều kiện "đơn đã huỷ") là case chưa đạt: người chưa biết dự án không chạy nổi, và hai người
chạy sẽ kiểm hai thứ khác nhau. **Không tăng số case để bù — làm sâu từng case.**

Mỗi case (trừ `ABUSE`, xem dưới) đạt đủ bảy điểm:

| # | Điểm | Đạt | Chưa đạt |
|---|---|---|---|
| 1 | **Tiền điều kiện là trạng thái dữ liệu có con số** — vai, chi nhánh/kho, trạng thái bản ghi, số dư/tồn/công nợ | "Vai Thu ngân, CN A; ví điểm 100.000; đơn 250.000 đã thanh toán đủ" | "Đơn đã huỷ" |
| 2 | **Bước đánh số, mỗi bước một thao tác** — màn/endpoint nào, bấm/gọi gì, nhập giá trị gì; bước dựng dữ liệu tách khỏi bước kiểm | "3. Màn Chi tiết đơn → bấm Huỷ → chọn lý do 'Khách đổi ý' → Xác nhận" | "Huỷ đơn rồi kiểm tra" |
| 3 | **Expected là giá trị tính được từ dữ liệu của case, kèm phép tính** | "điểm hoàn = 30.000 × 100.000 / 250.000 = 12.000; ví sau = 100.000 + 12.000 = 112.000" | "tính đúng", "không nhân đôi", "hiển thị đúng" |
| 4 | **"Đọc lại ở đâu"** — nơi thao tác + mọi điểm tiêu thụ trong bản đồ dữ liệu, mỗi điểm một dòng `màn/endpoint → trường → giá trị`; điểm đáng lẽ không đổi ghi "không đổi" | "Lịch sử ví → dòng hoàn → +12.000 · Báo cáo điểm ngày → tổng hoàn → +12.000 · Công nợ khách → không đổi" | "kiểm tra các màn liên quan" |
| 5 | **Luật bảo toàn bằng đẳng thức** khi chạm tiền/điểm/tồn | "Σ phân bổ = tổng đơn; số dư sau ≥ 0" | "dữ liệu nhất quán" |
| 6 | **Case âm có đối chứng dương** cùng dữ liệu (trỏ mã case dương, hoặc bước đối chứng ngay trong case) — để phân biệt "hệ thống chặn đúng" với "phép thử sai" | "Đối chứng: TC-12 cùng dữ liệu, số lượng 1 ⇒ lưu được" | case âm đứng một mình |
| 7 | **Oracle là trạng thái đọc lại**, không phải thông báo hay mã thành công | "mở lại đơn: trạng thái Đã huỷ; GET ví: 112.000" | "hiện toast Thành công", "trả 200" |

- Dữ liệu dùng chung: trỏ đúng mục của file dữ liệu test của dự án; con số riêng của case ghi ngay trong
  case. Không ghi số điện thoại, email, mật khẩu.
- Chưa có nguồn cho công thức ⇒ ghi cả hai phương án trong `DX`, case để `TENTATIVE` — **không bỏ trống
  con số** (BẮT BUỘC 7).
- **Số không chia hết — bắt buộc cho tính năng tính tiền/điểm/xu/tồn.** Dữ liệu của bộ case có **ít nhất một bộ số
  không chia hết** để lộ lỗi làm tròn, và khi rule phân bổ theo tỷ trọng thì các dòng **khác giá trị** (dòng bằng
  nhau không phân biệt được "theo tỷ trọng" với "chia đều"). Ví dụ: phiếu 3 dòng 100.000 / 100.000 / 100.000, phân bổ
  10.000 ⇒ mỗi dòng 3.333,33; làm tròn từng dòng cho 3.333 × 3 = 9.999 ≠ 10.000 ⇒ expected phải nói **1 đơn vị dư đi
  về dòng nào, theo rule nào**; thêm bộ 70.000 / 50.000 / 30.000 phân bổ 10.000 ⇒ 4.666,67 / 3.333,33 / 2.000.
  Expected ghi cả giá trị trước làm tròn, giá trị sau làm tròn và đẳng thức Σ phần = tổng. Chưa có rule làm tròn ⇒
  `DX` + `TENTATIVE`, không chọn bừa. Cả bộ chia hết ⇒ ghi lý do vào "Chưa xét và lý do" (reviewer coi là thiếu sót
  nếu lý do không đứng).
- **Case `ABUSE`**: vẫn là mục tiêu + oracle (bước tấn công do `abuse-tester` viết khi chạy), nhưng oracle
  phải đạt điểm 3, 4, 5 và có trạng thái dữ liệu ban đầu có con số cùng đối chứng dương: con số nào ở
  đâu chứng minh lỗ hổng có hay không.

Mọi case thêm ba điểm:

- **Tự động hoá**: `AUTO` (đã có spec — ghi đường dẫn), `CANDIDATE` (nên tự động hoá — nêu tầng), hoặc
  `MANUAL` (nêu vì sao phải làm tay). Không gắn đồng loạt một giá trị. Nên `CANDIDATE` tầng API: callback/
  webhook lặp, đồng thời, biên tính tiền, hồi quy của bug đã đóng ở tính năng hạng cao.
- **Một case một mục đích**: case gộp nhiều giá trị (âm, lẻ, vượt trần) tách thành các dòng dữ liệu, mỗi
  dòng một expected riêng.
- **Tầng** theo BẮT BUỘC 9: hành vi người dùng thấy và thao tác được là `UI`/`IOS`/`ANDROID`, kể cả khi
  dữ liệu được dựng bằng API.

Viết case mà thấy tài liệu mâu thuẫn hoặc case cũ có vẻ lỗi thời ⇒ ghi vào mục "Mâu thuẫn và case cũ
cần xem lại" của phần giao việc; không tự sửa case cũ.

**Tự thử trước khi giao:** lấy ngẫu nhiên 5 case (ít nhất 2 case chạm tiền/điểm/tồn) và trả lời: *một
người chưa biết dự án, chỉ cầm case này và quyền vào môi trường test, có dựng được dữ liệu, làm được từng
bước, và biết chính xác con số nào ở màn nào là đúng không?* Một câu "không" ⇒ sửa **cả bộ** theo cùng
lỗi, không chỉ 5 case. Ghi 5 mã đã thử vào phần giao việc.

Script truy vết có một **kiểm thô** cho điểm 3: cảnh báo case của tính năng `RR1`/`RR2` mang chiều `BVA`,
`E2E`, `CONC` hoặc `INTEG` mà expected không có chữ số nào. Không có cảnh báo không có nghĩa case đạt —
script không đọc được nghĩa của con số.

## BẮT BUỘC 11 — Cấu hình / dữ liệu dùng chung: mọi bên đọc × cả hai chiều

Áp khi card (hoặc diff) **thêm, sửa, xoá hoặc đổi cách đọc** một cấu hình, bảng danh mục hay dữ liệu mà **từ hai màn /
luồng / bộ / repo trở lên cùng đọc hoặc cùng ghi** — ví dụ một danh sách mốc ghi chung cho hai loại đơn; một bảng giá
dùng cho bán lẻ và đặt trước; một cờ bật tính năng đọc ở app và ở quản trị. Không áp ⇒ ghi một dòng
`#11 không áp dụng: <vì sao chỉ có một bên đọc/ghi>` vào phần giao việc (reviewer soát dòng này).

Người viết case làm 5 việc, **trước** khi viết case của card (cùng lúc với bảng điểm tiêu thụ của `pam-qc-data-impact`):

1. **Bảng bên đọc/ghi.** Mỗi dòng một bên: `bên | đọc hay ghi | màn / endpoint / job / repo | nguồn`. Nguồn bắt buộc:
   báo cáo `pam-qc-data-impact`, bảng nơi gọi trên mọi nhánh môi trường và **mọi repo** của dự án (report review nhánh),
   ghi chú khám phá. Bên nào không điền được nguồn ⇒ câu hỏi cho dev, không để ô trống.
2. **Cả hai chiều cho mỗi cặp (A, B).** Ít nhất một case `A sửa → B đọc` **và** một case `B sửa → A đọc`. Mỗi chiều là
   điều kiện PASS/FAIL của card: **cấm** ghi chiều còn lại `TENTATIVE`, "chưa xét" hay "giống chiều kia" để cho qua.
   Chưa lập nổi expected cho một chiều ⇒ `DX` theo BẮT BUỘC 7, chiều đó nằm trong "Cần duyệt" của phần giao việc, và
   khi chạy chiều chưa có kết quả thì card là **DỞ**, không PASS.
3. **Ma trận dữ liệu do người viết chọn để lộ lỗi** — không lấy dữ liệu có sẵn đầu tiên trên môi trường test, không lấy
   giá trị mặc định. Mỗi cặp có ít nhất một dòng dữ liệu cho **từng kiểu** sau (kiểu nào không dựng được ⇒ `BLOCKED:DATA`
   kèm lý do, không bỏ): (a) đầy đủ phần tử; (b) **thiếu một phần tử mà bên kia có** (vd. mốc 100 có ở bộ A, không có ở
   bộ B); (c) rỗng; (d) chỉ một phần tử; (e) biên đầu/cuối (vd. bắt đầu từ mốc cao nhất, hoặc chỉ có mốc thấp nhất);
   (f) khi kết quả là số: bộ **không chia hết** (BẮT BUỘC 10). Mỗi dòng dữ liệu của case ghi tên `kiểu` (a–f) để
   reviewer đối chiếu. Bộ chỉ có dữ liệu "may mắn" — nơi bên kia chắc chắn đủ — không được tính là đã kiểm.
4. **Chạy lại luồng nghiệp vụ dùng cấu hình** sau khi đổi, ở **mỗi** bên đọc: dựng giao dịch/đơn thật đi đúng đường người
   dùng, đọc kết quả tính ra (số tặng, giá, tồn…). Chỉ so API cấu hình giữa hai bên không đủ.
5. **Bằng chứng đúng loại đối tượng của case.** Case của bộ B mà bằng chứng là đối tượng thuộc bộ A thì case đó **chưa
   chạy**. Khi chạy, đếm mọi dòng lệch quy tắc trong evidence chỉ đọc (vd. bộ B không có mốc mà bộ A có) và giải thích
   từng dòng trước khi PASS; dòng lệch không giải thích được là nghi vấn lỗi, không phải nhiễu.

Bảng bên đọc/ghi 5 cột: *Bên* · *Đọc/ghi* · *Nơi* · *Nguồn* · *Chiều → case* (kèm kiểu dữ liệu a–f). Chi tiết: [mau-bang-va-vi-du.md](references/mau-bang-va-vi-du.md) mục "BẮT BUỘC 11".

Tối thiểu 2 case cho mỗi cặp; reviewer coi cặp thiếu một chiều hoặc chỉ có một kiểu dữ liệu là thiếu sót nặng
(`impact-coverage-reviewer`, câu thứ tư).

## Phần giao việc

Mở đầu bằng **"Rủi ro và thứ tự chạy"**, rồi dòng đếm case ở BẮT BUỘC 5, rồi các mục còn lại — để
người phụ trách đọc trong một phút:

Phần giao việc mở đầu bằng **"Rủi ro và thứ tự chạy"** gồm: *Tính năng chạm* (kèm hạng RR) · *5 rủi ro lớn nhất* (mỗi rủi ro nêu chiều và trỏ case chặn nó) · *Chạy trước* (P1 RR1 → P1 RR2 → P2 → P3) · *Bỏ / để sau và vì sao*. Rồi `Coverage:` (AC đủ dương + âm và đạt sàn hạng; ma trận chiều theo hạng; case theo chiều và tầng; phần tử quan sát; điểm tiêu thụ; `TENTATIVE`/`BLOCKED`; kiểm truy vết `--strict` hoặc `đếm tay`), rồi: *Cần duyệt* · *Pam tự chốt* · *Đã tự thử chạy được (5 mã)* · *Cấu hình dùng chung* · *Mâu thuẫn và case cũ cần xem lại* · *Nghi vấn lỗi thấy khi khám phá* · *Đề xuất cho sổ rủi ro* · *Chưa xét và lý do*. Chi tiết: [mau-phan-giao-viec.md](references/mau-phan-giao-viec.md) — ĐỌC khi viết phần giao việc.

"5 rủi ro lớn nhất" là rủi ro **của hệ thống khi tính năng sai**, mỗi rủi ro trỏ tới case chặn nó.
Không đủ 5 thì ghi số thật và vì sao. "Bỏ" là quyết định có lý do, không phải chỗ để giấu phần chưa làm.

## Review độc lập

Reviewer tìm: missing negative/boundary, duplicate, stale oracle, inconsistent expected, case đa
mục đích, case thiếu pre-condition hoặc test data, priority sai so với rủi ro, **ô ma trận trống hoặc
"không áp dụng" thiếu lý do, AC dưới sàn của hạng, tầng khai sai** (khai `API` cho hành vi có trên giao
diện), **case thiếu nhãn chiều**.

Soát theo impact analysis đã có `impact-coverage-reviewer`. Ở mức `FULL`, reviewer làm thêm hai việc
mà người viết không tự làm được, vì người viết chỉ nhìn thấy cái mình đã nghĩ tới:

1. **Suy diễn mù.** Chỉ nhận ticket, evidence và ghi chú khám phá, **không** nhận bộ case và bảng
   truy vết. Tự liệt kê những điều cần kiểm theo 14 chiều. Điều chỉ có ở bản của reviewer là lỗ hổng
   của bản chính.
2. **Giả lập lỗi.** Nhận bộ case, nghĩ ra 8–10 cách dev có thể làm sai mà vẫn giống thật: quên một
   nhánh, sai dấu so sánh ở biên, quên cập nhật một điểm tiêu thụ, không chặn submit hai lần, không
   xử lý bên thứ ba trả hai lần, so ngày theo giờ thiết bị thay vì giờ server. Với mỗi lỗi: case nào sẽ
   FAIL? Không case nào FAIL ⇒ thiếu case.

**Tự đếm lại nơi gọi và soát số lẻ.** Reviewer tự chạy `git grep` phần đã sửa trên nhánh từng môi trường và so với
bảng nơi gọi của người viết (thiếu một nơi gọi = thiếu sót nặng); kiểm bộ dữ liệu có số không chia hết chưa.

**Câu hỏi cố định về cấu hình dùng chung** (`impact-coverage-reviewer`, câu thứ tư): bên nào đọc/ghi, mỗi cặp có case cả hai
chiều chưa, dữ liệu có đủ kiểu thiếu phần tử / rỗng / biên chưa, dòng `#11 không áp dụng` có đứng được không (BẮT BUỘC 11).

**Soát từng dòng "Miễn có lý do".** Mỗi dòng trong danh sách miễn: rule đó có thật sự không phải
rule chính không, nguồn trích có đúng không, mã câu hỏi có đang mở không. Miễn sai ⇒ thiếu sót, trả lại.

**Reviewer không đóng vai kẻ gian.** Phần `ABUSE` chỉ vai `abuse-tester` thiết kế bước tấn công và
chạy; reviewer chỉ soát xem ma trận đã có ô `ABUSE` và danh mục đã được đi hết chưa.

Reviewer dùng model **khác** người viết khi có; chỉ còn một model thì vẫn review bằng context mù và
ghi rõ "review cùng model" trong báo cáo.

**Lấy mẫu "chạy được".** Reviewer chọn ngẫu nhiên 5 case (ít nhất 2 chạm tiền/điểm/tồn, khác 5 case
người viết đã tự thử) và đọc như một người chưa biết dự án: dựng được dữ liệu không, làm được từng bước
không, biết chính xác con số nào ở màn nào là đúng không (BẮT BUỘC 10). Một câu "không" là thiếu sót
của cả bộ, ghi kèm loại lỗi để người viết sửa đồng loạt.

Vẫn theo luật **một vòng trả lại**: lần hai thì thiếu sót ghi vào báo cáo và task đi tiếp. Mức
`LIGHT`: người viết tự làm việc 2 với 3–5 lỗi, không cần reviewer.

**`RR1` (và `RR2` mức `FULL`): vòng reviewer mù là bắt buộc, không tuỳ chọn.** Lượt 1 suy diễn mù chạy **song song**
với người viết; lượt 2 so và trả lại tối đa một vòng; bộ case **không được chạy** trước khi reviewer kết luận. Vai
nào gọi, thứ tự lượt: bảng hạng RR × vai trong cấu hình đội của deployment (skill `pam-qc-lead`).

## Lỗi đã từng mắc — khi thiết kế case

Bài học tổng quát. Mỗi mục là luật kiểm được, không phải lời khuyên:

1. **Cấu hình dùng chung chỉ kiểm một chiều, dữ liệu tiện tay.** Bản sửa chặn A đè B; QC chỉ kiểm B, chiều A ghi
   `TENTATIVE`, chọn nhóm dữ liệu có sẵn nên lỗi không hiện ⇒ cùng gốc lọt nhiều lần. Luật: BẮT BUỘC 11.
2. **Case âm đứng một mình / không có đối chứng dương.** "0 dòng" hay "404" có thể do fixture đã bị xoá, không do hệ thống.
   Luật: mỗi case âm kèm đối chứng dương cùng hạ tầng (BẮT BUỘC 10, điểm 6) **và** ghi trong case: *đối chứng dương cũng
   rỗng/lỗi ⇒ kết quả `BLOCKED:DATA`, không FAIL*. Bước đầu của case đọc dữ liệu cũ: kiểm đối tượng còn tồn tại.
3. **Dựng fixture qua đường API mà người dùng thật không có.** API nhận cả thứ giao diện không cho nhập; kết luận về luồng
   người dùng dựa trên đó là sai phạm vi. Luật: bước dựng dữ liệu của case khai tầng `UI` đi đúng đường người dùng
   (đúng vai, đúng ứng dụng); dựng bằng đường API riêng thì ghi `fixture qua API` trong tiền điều kiện và case giữ tầng `UI`.
4. **Card sau sửa cùng luồng mà bộ case không có case của card trước.** Khi `pam-qc-data-impact` hoặc bảng nơi gọi cho thấy
   card khác đã PASS trong 30 ngày chạm cùng hàm/luồng, case của card đó phải có mặt trong bộ (hồi quy theo vùng —
   [regression-by-touched-area](references/regression-by-touched-area.md)), không viết lại từ đầu và không bỏ.
5. **AC hiểu được hai cách mà chọn thầm một.** Ghi `DX` với cả hai cách hiểu và hệ quả (BẮT BUỘC 7); expected không được
   dựa vào cách hiểu chưa được duyệt.
6. **Kết luận PASS khi evidence còn FAIL/BLOCKED:** thuộc bước chạy — xem "Lỗi đã từng mắc" của `pam-qc-test-card`.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
