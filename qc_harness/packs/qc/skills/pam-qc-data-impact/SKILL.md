---
name: pam-qc-data-impact
description: Phase bắt buộc trước khi viết test case hoặc verify bug — xác định thực thể dữ liệu bị chạm, tra data flow map, ma trận Thao tác × Tài nguyên, invariant, câu hỏi mở; mức LIGHT/FULL do code chọn.
---

# Data impact analysis

Phương pháp đầy đủ: [pam-qc-data-impact/references/method.md](references/method.md).
File này chỉ nêu phần gắn với code.

## Hợp đồng code

Bước `data_impact_analysis` nằm trong `PLAYBOOKS` của `qc_harness/qc_team/routing.py` cho **FEATURE_TEST**,
**BUG_RETEST** và **REGRESSION_TEST**. Bước **không có điều kiện** — `next_step()` luôn đi qua nó,
không thể bỏ. Với BUG_RETEST nó đứng **trước** `authorize_execution`, nên không chạy lại bug trước
khi trả lời năm câu; `assess_regression_risk` ở cuối vẫn giữ để đối chiếu.

Mức sâu do `routing.impact_depth()` tính, **không phải model tự chọn**, theo đúng thứ tự này:

| Ưu tiên | Nguồn | Kết quả |
|---|---|---|
| 1 | fact khai thẳng: `high_risk`, `value_entities`, `risk_domains` ∩ `gates.VALUE_DOMAINS` | `FULL` |
| 2 | **cột "Giá trị?" của `<thư mục dự án>/knowledge/data-flow-map.md`**, tra theo mã `E-xx` lấy từ `data_entities` | có ⇒ `FULL`; mọi thực thể bị chạm đều **không** ⇒ `LIGHT` và dừng |
| 3 | từ khoá: `CORE_VALUE_WORDS` (chung, trong code) + `value_words` của `<thư mục dự án>/knowledge/impact-config.yml` | khớp ⇒ `FULL` |
| — | không tín hiệu nào | `LIGHT` |

Map là đường chính, từ khoá là dự phòng cho dự án **chưa có map** hoặc map **chưa có thực thể đó**.
Ô "Giá trị?" đọc không ra tính là **có**; root dự án không giải được thì bỏ qua bước 2 mà không lỗi.
Tín hiệu không rõ ⇒ nghiêng `FULL`.

**Quy tắc khớp từ khoá:** từ **≥2 âm tiết** khớp sau khi bỏ dấu, nên "ví xu" và "vi xu" như nhau. Từ **một âm tiết có dấu** phải khớp **đúng dấu** — bỏ dấu thì "tiền" trúng cả "tiến độ" và "tiện ích". Áp cho **cả** bộ chung trong code **và** `value_words` của dự án.

`CORE_VALUE_WORDS` chỉ giữ từ gắn với tiền/giá trị (14 từ). Đã bỏ 2026-11-05: `permission`/`quyền`
(quyền truy cập không phải giá trị — task thật về quyền vẫn `FULL` qua `risk_domains`), `điểm` (bỏ
dấu thành `diem`, trúng cả "địa điểm", "quan điểm", "điểm tiêu thụ"), `discount`/`chiết khấu` (gần
như mọi feature thương mại đều có; map trả lời chính xác hơn).

**Map thắng từ khoá.** Một từ trong `impact-config.yml` không nâng được mức nếu map đã trả lời
"không" cho thực thể bị chạm — đó là chủ ý, nhưng nhớ khi thêm từ mà mức không đổi.

Đọc mức **và lý do** ở hàng `data_impact_analysis` của `run.plan()`: khoá `impact_depth`,
`impact_reason`, `requires`.

## Fact phải khai khi đóng bước

`complete('data_impact_analysis', {...})` bị từ chối nếu thiếu. Cả hai mức:

| Fact | Nội dung |
|---|---|
| `evidence_checked` | **từng nguồn đã tra kèm kết quả của nguồn đó** — xem dưới |
| `data_entities` | các thực thể bị chạm, theo mã trong data flow map |
| `consumption_points` | điểm tiêu thụ bị ảnh hưởng |
| `impact_report` | đường dẫn `<thư mục dự án>/reports/<TICKET>-impact-analysis.md` |

Thêm khi `FULL`:

| Fact | Nội dung |
|---|---|
| `operation_matrix` | ma trận Thao tác × Tài nguyên; mỗi ô nói phân bổ / hoàn / làm tròn |
| `invariants` | invariant phải giữ, dạng so sánh được bằng số |
| `open_questions` | câu hỏi cho BA/PO; để rỗng được, nhưng phải khai khoá |

### `evidence_checked` — hình dạng bắt buộc

Dict `{nguồn: kết quả}`, hoặc list các cặp `(nguồn, kết quả)` / dict `{source, result}`:

```python
evidence_checked={'reports/run_2026-11-04_split.md': 'tìm thấy D16/D17 PASS',
                  'logs/2026-11-04_split.md': 'không có gì về sửa giảm nhiều lần',
                  'TestCase/<module>/test_cases.md': 'TC-SPLIT-003/004 vẫn NOT_RUN',
                  'memory:project': 'hai endpoint sửa đơn hành xử khác nhau'}
```

Bị từ chối: chuỗi trần (`'checked'`, `'done'`, `''`), list chỉ có đường dẫn mà không có kết quả,
dict rỗng, nguồn rỗng, nguồn không tìm lại được (`'tôi đã xem qua'`), kết quả rỗng, và kết quả chỉ
khẳng định đã tra (`'yes'`, `'ok'`, `'đã tra'`, `'xong'`). **"Không có gì" là kết quả hợp lệ** —
"đã tra" thì không, vì nó không nói tìm thấy gì.

Nguồn phải tìm lại được: có `/`, hoặc đuôi `.md`/`.json`/`.xlsx`/`.csv`, hoặc mã ticket dạng
`ABC-123`, hoặc `memory:…`.

Lý do siết: Ca 01 trong `pam-qc-test-planning/references/missed-case-postmortem.md` — một bước được đánh "đã
tra" trong khi hai thao tác đã đo nằm sẵn trong `reports/` và `logs/` mà không ai đọc.

Fact là **khai báo của host**, không phải bằng chứng. Code kiểm **đã khai hay chưa** và **có cụ thể
đủ để kiểm lại hay không**, không kiểm nội dung đúng sai — nội dung do reviewer gate và
`pam-qc-evidence-review` soát.

## BẮT BUỘC — cấu hình / dữ liệu dùng chung: mọi bên đọc × cả hai chiều

Áp khi thực thể hoặc cấu hình bị chạm có **từ hai bên trở lên** (màn, luồng, bộ dữ liệu, job, repo) cùng đọc hoặc cùng
ghi — ở cả `LIGHT` lẫn `FULL`. Người làm phân tích ảnh hưởng ghi vào `impact_report` một mục **"Bên đọc/ghi dùng chung"**:

1. **Bảng bên đọc/ghi:** `thực thể/cấu hình (E-xx) | bên | đọc hay ghi | màn / endpoint / job / repo | nguồn tra`. Nguồn
   tra bắt buộc: data-flow map, bảng nơi gọi phần đã sửa trên mọi nhánh môi trường và **mọi repo** của dự án (từ bước
   review nhánh, nếu dự án có source), ghi chú khám phá. Mỗi bên có tên trong fact `consumption_points`; bên ở repo khác
   (FE/BE/app) cũng có dòng.
2. **Hai dòng cho mỗi cặp (A, B):** `A sửa → B đọc: <B thấy gì>` và `B sửa → A đọc: <A thấy gì>`. Chiều chưa trả lời được
   ⇒ đưa vào `open_questions`; không để trống, không ghi "chưa xét".
3. **Kiểu dữ liệu để lộ lỗi:** liệt kê các kiểu cấu hình (đủ · thiếu phần tử mà bên kia có · rỗng · một phần tử · biên
   đầu/cuối) và ghi **kiểu nào có sẵn trên môi trường test, kiểu nào phải tự dựng**. Chỉ có một kiểu có sẵn ⇒ ghi
   `cần dựng: <kiểu>` cho bước thiết kế case; không dùng bộ có sẵn thay cho ma trận.

Thiếu mục này ⇒ `impact_report` chưa đạt, và `impact-coverage-reviewer` ghi vào `gaps`. Cách viết case:
`pam-qc-test-planning` BẮT BUỘC 11. Không có cấu hình dùng chung ⇒ ghi một dòng
`dùng chung: không — <vì sao chỉ một bên đọc/ghi>` trong report.

## Quan hệ với các skill khác

- `pam-qc-system-impact` vẫn giữ, chạy khi `high_risk`: nó phân tích theo **module/dependency**, bước
  này phân tích theo **thực thể dữ liệu**. Hai góc khác nhau, không thay thế nhau.
- `pam-qc-test-planning` BẮT BUỘC 2 #8: "chức năng kề" = **các điểm tiêu thụ** mà bước này liệt kê.
- Map của dự án ở `<thư mục dự án>/knowledge/data-flow-map.md`, mẫu ở
  `pam-qc-data-impact/references/data-flow-map-template.md`. Từ khoá riêng của dự án ở
  `<thư mục dự án>/knowledge/impact-config.yml`.
- **Muốn bước này chính xác thì giữ map đầy đủ**, không nhồi từ khoá: cột "Giá trị?" được code đọc
  trước, từ khoá chỉ chạy khi map chưa trả lời được.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
