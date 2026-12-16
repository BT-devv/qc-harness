# Phân tích ảnh hưởng theo dữ liệu

**Phase bắt buộc.** Chạy **trước** khi viết test case, và **trước** khi verify một bug. Không phải
bước tuỳ chọn khi "thấy có vẻ rủi ro" — vì chính lúc không thấy rủi ro mới là lúc sót case.

Lý do tồn tại: đọc nội dung ticket chỉ cho biết **một màn hình** thay đổi. Dữ liệu mà màn hình đó
ghi ra còn được đọc ở nhiều nơi khác. Case sót gần như luôn nằm ở những nơi khác đó.

## Hai mức, do code chọn

| Mức | Làm gì | Khi nào |
|---|---|---|
| `LIGHT` | Tra map, liệt kê thực thể bị chạm + điểm tiêu thụ của chúng. Vài dòng. | task thường |
| `FULL` | Thêm ma trận Thao tác × Tài nguyên, invariant, câu hỏi mở. | task rủi ro cao **hoặc** chạm thực thể mang giá trị: tiền, xu/điểm, voucher, tồn kho, công nợ, quyền |

**Không tự chọn mức.** Mức do code tính và trả về ở bước tương ứng trong plan, kèm **lý do**.

Thứ tự quyết định — **map của dự án trả lời trước, từ khoá chỉ là dự phòng**:

1. **Fact khai thẳng** — rủi ro cao, thực thể mang giá trị, nhóm rủi ro đã khai. Thắng mọi thứ khác.
2. **Cột "Giá trị?" của data flow map**, tra theo mã thực thể `E-xx` trong `data_entities`. Đây là
   đường chính: map là thứ QC tự xây và tự biết dữ liệu nào mang tiền, xu, tồn kho, quyền. Map nói
   **có** ⇒ `FULL`. Map trả lời **không** cho mọi thực thể bị chạm ⇒ `LIGHT`, và dừng ở đó — không
   đoán tiếp bằng từ khoá.
3. **Từ khoá** — chỉ dùng khi dự án **chưa có map**, hoặc map **chưa có thực thể đó**. Bộ chung
   (tiền, thanh toán, hoàn tiền, payment, refund, wallet, tồn kho, quyền, hoá đơn, số dư, chiết
   khấu) nằm trong code; **tên gọi riêng của từng nghiệp vụ** nằm ở
   `<thư mục dự án>/knowledge/impact-config.yml`.

Hệ quả thực tế: **muốn bước này chính xác thì giữ map đầy đủ**, đừng nhồi từ khoá. Một thực thể có
mặt trong map với cột Giá trị rõ ràng đáng giá hơn mười từ khoá.

Ô "Giá trị?" đọc không ra ⇒ tính là **có**. Map không đọc được là lý do phân tích nhiều hơn, không
phải ít hơn.

**Quy tắc khớp từ khoá:** từ **≥2 âm tiết** khớp sau khi bỏ dấu, nên "ví xu" và "vi xu" như nhau. Từ **một âm tiết có dấu** phải khớp **đúng dấu** — bỏ dấu thì "tiền" trúng cả "tiến độ" và "tiện ích". Áp cho **cả** bộ chung trong code **và** `value_words` của dự án.

Từ khoá chung chỉ giữ thứ **gắn với tiền hoặc giá trị**. Từ chỉ quyền truy cập, hay từ có mặt trong
gần như mọi tính năng, bị bỏ — chúng làm mọi task thành `FULL` và biến mức sâu thành vô nghĩa. Task
thật sự về quyền vẫn đi `FULL` qua đường khai nhóm rủi ro.

**Map thắng từ khoá.** Thêm một từ vào cấu hình dự án mà mức không đổi thì xem lại map: map đã trả
lời "không" cho thực thể bị chạm.

Thấy mức `LIGHT` mà tin rằng phải `FULL` thì **sửa map** (hoặc khai `value_entities` tại bước đó),
đừng tự nâng trong đầu.

---

## Bước 0 — Tra bằng chứng cũ (bắt buộc, trước mọi thứ khác)

**Không được ghi "chưa biết" hay đặt một câu hỏi mở cho điều đã được đo rồi.**

Làm **hai pha**. Pha 1 quét **tên file toàn dự án** theo mẫu; pha 2 mới **mở** những file liên quan
module đang phân tích. Đừng dùng một **danh sách thư mục cố định** — đó là cách đã sót hai lần
(Ca 01, Ca 06): bằng chứng nằm ở thư mục mà danh sách không kể tên.

### Pha 1 — quét TÊN FILE toàn dự án (chỉ liệt kê, KHÔNG đọc)

Quét **cả cây dự án**, khớp theo mẫu, và **chỉ lấy danh sách đường dẫn**. Rẻ, vì không mở file nào:

| Loại mẫu | Mẫu |
|---|---|
| Thư mục | `reports/` · `report/` · `evidence/` · `test-execution/` · `runs/` · `outputs/` · `_reviews/` · `logs/` |
| Tên file | `EXEC-*` · `*REPORT*` · `*DEFECT*` · `*run_*` · `*execution*` · `*regression*` · `*triage*` · `*findings*` · `*evidence*` |
| Đuôi | `*.md` trong các thư mục trên · `*.json` trong `test-execution/` và `runs/` |

Mẫu là **khớp tên, không phân biệt hoa thường**, và quét **từ gốc dự án** — kể cả thư mục không ai
nghĩ là chỗ chứa bằng chứng: thư mục của một **kênh** hay một **module** (`<kênh>/reports/`,
`<module>/test-execution/`) thường không mang chữ nào gợi ra "bằng chứng". Đây chính là điểm khác với
bản cũ: phạm vi của pha 1 là **cả dự án**, không phải module.

Kết quả pha 1 là **một danh sách và một con số**: mẫu nào, ra bao nhiêu file. Con số đó phải được ghi
vào `evidence_checked` (xem dưới) — nó là bằng chứng rằng việc quét đã xảy ra.

### Pha 2 — mở những file LIÊN QUAN module / thực thể đang phân tích

Từ danh sách pha 1, chọn file liên quan **module hoặc thực thể** đang phân tích rồi mới đọc. Phạm vi
hẹp ở **pha 2** là có chủ ý: mở cả danh sách thì chậm và loãng. Nhưng hẹp **sau khi đã thấy toàn
cảnh**, không hẹp vì chưa nhìn.

Ngoài danh sách pha 1, vẫn tra hai nguồn không phải file:

- Test case **của module bị chạm** — cột *Actual Result* và trạng thái case. Case `NOT_RUN` là chưa
  đo; case **có** Actual Result **không phải** chưa đo
- Kinh nghiệm đã lưu cho **đúng** dự án đó

Tìm thấy ⇒ ghi là quan sát đã có, kèm mã bằng chứng. Không tìm thấy ⇒ được ghi "chưa biết", nhưng
phải nói **đã tra ở đâu**. Nghi là có ở module khác thì nói ra, đừng mở rộng im lặng.

**Ghi lại dạng từng nguồn kèm kết quả**, không phải một lời khẳng định đã tra:

```
scan:reports|evidence|EXEC-*|*REPORT*|*DEFECT*   → quét toàn dự án: 14 file khớp
reports/run_<ngày>_<luồng>.md       → tìm thấy huỷ phần con/phần gốc đều PASS, 2 mã case
<kênh-A>/test-execution/EXEC-*.json → 3 bản ghi, cả 3 chỉ nói về hạ tầng, không đo rule nào
<kênh-B>/reports/REGRESSION_*.md    → 2 báo cáo chạy thật, sinh ~20 defect
logs/<ngày>_<luồng>.md              → không có gì về thao tác sửa nhiều lần
TestCase/<module>/test_cases.md     → 2 case liên quan vẫn NOT_RUN
memory:project                      → ghi chú hai endpoint cùng nghiệp vụ hành xử khác nhau
<TICKET>                             → comment đã ghi caveat về nguồn gốc dữ liệu
```

**Dòng `scan:…` là bắt buộc** và phải là dòng đầu: nó ghi lại pha 1 — mẫu đã quét và **số file khớp**.
Thiếu nó thì không có gì chứng minh việc quét đã xảy ra, và code từ chối bước này.

"đã tra", "done", "checked" **không phải kết quả** — chúng chỉ nói việc đã xảy ra, không nói tìm
thấy gì. "Không có gì" **là** một kết quả hợp lệ. Nguồn phải tìm lại được: đường dẫn, tên file
case, mã ticket, hay `memory:…`.

Câu hỏi còn lại phải **hẹp hơn** câu hỏi ban đầu: không hỏi *"hệ thống làm gì"* khi đã đo được nó
làm gì — chỉ hỏi *"cái nó đang làm có đúng ý nghiệp vụ không"*.

> Bước này sinh ra từ hai ca sót thật, cách nhau một ngày. Xem
> `pam-qc-test-planning/references/missed-case-postmortem.md`, **Ca 01** (ghi "chưa đo" cho thứ đã đo) và
> **Ca 06** (danh sách thư mục cố định bỏ sót bằng chứng — sót **hai lần trong cùng một phiên**).

---

## Khi nhận yêu cầu test một tính năng

### 1. Xác định thực thể dữ liệu bị chạm

Đọc ticket, hỏi: **thao tác này ghi ra / đọc vào những dữ liệu nào?** Trả lời bằng tên thực thể
trong data flow map của dự án, không bằng tên màn hình.

Thực thể chưa có trong map ⇒ thêm vào map ở mức sơ khai trước, rồi tiếp tục.

### 2. Tra map — chỉ phần liên quan

Với mỗi thực thể, đọc **đúng mục của nó** trong `<thư mục dự án>/knowledge/data-flow-map.md`:

```
sed -n '/^## E-03/,/^## E-04/p' <thư mục dự án>/knowledge/data-flow-map.md
```

Lấy ra: **điểm tiêu thụ**, **thao tác ảnh hưởng**, **invariant**, **mâu thuẫn** và **câu hỏi mở**
đang treo. Không đọc cả file.

### 3. Ma trận Thao tác × Tài nguyên (`FULL`)

Hàng là thao tác, cột là thực thể. Mỗi ô trả lời **ba** câu:

| | phân bổ thế nào | hoàn thế nào | làm tròn thế nào |
|---|---|---|---|

Thao tác tối thiểu phải xét: **tạo · sửa (tăng) · sửa (giảm) · sửa nhiều lần liên tiếp · tách ·
gộp · huỷ một phần · huỷ toàn bộ · hoàn / đổi trả**.

- Ô có câu trả lời `[confirmed]`/`[doc]` có phê duyệt ⇒ sinh **case** với expected là câu trả lời đó.
  **Mỗi expected ghi nhãn nguồn của oracle ngay cạnh nó.** Nhãn dùng được mà không assert **cũng là
  thiếu sót** — không chỉ nhãn không dùng được mà vẫn assert (Ca 03).
- Ô chỉ có quan sát ⇒ sinh **case đối chứng** và một **câu hỏi**; quan sát không phải expected.
- Ô trống ⇒ **sinh câu hỏi hoặc case khám phá**. Ô trống không bao giờ có nghĩa "không áp dụng".
- Thao tác không tồn tại trong hệ thống ⇒ ghi rõ "không có thao tác này" kèm nguồn.

### 4. Liệt kê invariant liên quan

Lấy invariant của từng thực thể bị chạm. **Đây là expected result của mọi case** trong phạm vi
task — không chỉ của case nào nhắc tới nó.

Invariant phải **so sánh được bằng số**. "Hiển thị đúng" không phải invariant.

### 5. Viết output

`<thư mục dự án>/work/<TICKET>/qc/impact-analysis.md` (đường dẫn chuẩn duy nhất; card cũ trước khi có `work/` còn ở
`reports/<TICKET>-impact-analysis.md` — đọc cả hai, chỉ ghi mới vào đường chuẩn), nguyên văn, không nén, gồm:

- **Thực thể bị chạm** — và vì sao
- **Điểm tiêu thụ bị ảnh hưởng** — danh sách đầy đủ, và **bảng truy vết hai chiều điểm tiêu thụ ×
  thao tác**. Một điểm tiêu thụ chỉ được coi là đã phủ khi **mọi thao tác trong phạm vi task** chạm
  tới nó đều có case hoặc có lý do viết ra. Bảng một chiều "điểm tiêu thụ → có case" báo "đủ" trong
  khi lỗ hổng nằm ở tổ hợp — xem Ca 02 của checklist postmortem
- **Ma trận** (mức `FULL`)
- **Invariant** phải giữ, viết dạng số
- **Câu hỏi mở** — kèm câu đó chặn case nào
- **Đã tra bằng chứng ở đâu** (Bước 0)

---

## Khi nhận một bug cần test hoặc verify

Trả lời **năm** câu, theo thứ tự. Không nhảy sang bước chạy lại trước khi trả lời xong.

### 1. Data nào sai?

Trường nào, giá trị **đang là** gì, giá trị **đúng phải là** gì — và đúng theo **nguồn nào**. Không
có nguồn có thẩm quyền thì đây là *khác biệt chưa rõ đúng sai*, chưa phải bug; ghi thành câu hỏi.

### 2. Sai từ điểm nào?

Lúc nhập · lúc xử lý · lúc lưu · hay chỉ lúc hiển thị. Khoanh vùng bằng **request/response thật**:
API trả sai, hay API trả đúng mà UI hiển thị sai — hai cái dẫn tới hai mức độ và hai người sửa
khác nhau.

Khoanh vùng cũng phải nói rõ **phạm vi**: sai ở **endpoint nào**, **kênh nào**, **loại đối tượng
nào**. Một hành vi đo trên một endpoint không phải luật của cả thực thể.

### 3. Data sai đã chảy tới đâu? (blast radius) & Quét mẫu code anh em (Ca 07)

Đi theo **điểm tiêu thụ** của thực thể đó trong map: màn hình khác, báo cáo, export, app khác, ví /
số dư, công nợ, đối soát, thông báo, bên thứ ba. Mỗi điểm nói rõ **đã bị ảnh hưởng** hay **chưa
kiểm**.

**Bắt buộc khi dự án có source code (Ca 07 — sibling pattern sweep):** ngay khi khoanh vùng được
mẫu lỗi ở một màn hình hoặc endpoint (ví dụ trừ float không làm tròn, format ẩn số lẻ, thiếu check
quyền, gọi nhầm trạng thái…), **trước** khi kết luận hoặc log bug phải:
1. Grep toàn bộ repo (FE lẫn BE) tìm mọi màn hình, modal, service, endpoint anh em dùng chung mẫu
   logic/hiển thị đó hoặc chạm cùng thực thể dữ liệu.
2. Kiểm tra code và **dữ liệu thật trên môi trường test** cho từng luồng anh em tìm thấy.
3. Ghi rõ kết quả từng luồng anh em (dính / không dính / dữ liệu đo được) vào báo cáo và mục *Ảnh
   hưởng* của bug ngay từ lần đầu — không đợi người dùng hỏi tới mới kiểm.

### 4. Bản ghi đã sai có cần sửa không?

Sau khi dev fix code, bản ghi cũ **tự đúng lại** (vì được tính lại khi đọc) hay **giữ nguyên sai**
(vì giá trị đã được ghi cố định)? Trường hợp sau cần dev xử lý dữ liệu — và đó là một việc riêng,
phải nêu rõ, không gộp vào "đã fix".

### 5. Khi dev fix, cần regression ở đâu?

Mọi điểm tiêu thụ của thực thể đó, cộng các thao tác liên quan trong ma trận. Liệt kê cụ thể, không
viết "test lại chức năng liên quan".

### Đưa vào bug log

Kết quả năm câu này là nội dung bắt buộc của hai mục trong card:

- **Ảnh hưởng** — câu 1, 2, 3, 4
- **Đề xuất kiểm tra sau fix** — câu 5

Thiếu hai mục đó thì bug chưa log được.

---

## Sau khi xong

Cập nhật data flow map của dự án với những gì vừa học: thực thể mới, điểm tiêu thụ mới, và đổi nhãn
cho những dòng vừa được kiểm chứng. Map không được cập nhật thì lần sau lại phân tích từ số không.
