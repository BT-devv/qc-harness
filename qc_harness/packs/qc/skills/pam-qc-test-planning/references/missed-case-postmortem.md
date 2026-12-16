# Checklist — postmortem khi sót case

> Chạy checklist này **mỗi lần user nói QC sót một case**, hoặc khi tự phát hiện đã bỏ qua một
> điểm đáng kiểm. Mục đích **không** phải bổ sung đúng case đó — mà tìm **bước nào trong quy trình**
> đã để nó lọt, rồi sửa bước đó cho mọi dự án.
>
> Chỉ thêm đúng case bị sót là chữa triệu chứng. Lần sau sẽ sót một case khác cùng loại.

## Phần 1 — Case bị sót thuộc pattern nào

| Pattern | Dấu hiệu |
|---|---|
| `DIEM_TIEU_THU` | Case thiếu nằm ở **một điểm tiêu thụ khác** của cùng dữ liệu (báo cáo, app khác, đối soát, thông báo) — chỉ kiểm màn hình đang sửa |
| `THAO_TAC` | Thiếu một **thao tác** trên cùng dữ liệu: sửa, tách, gộp, huỷ một phần, huỷ toàn bộ, hoàn/đổi trả, lặp lại nhiều lần |
| `INVARIANT` | Dữ liệu sai một luật bảo toàn mà không case nào kiểm luật đó bằng số |
| `PHAM_VI_QUAN_SAT` | Kết luận rút từ **một** endpoint / một kênh / một loại đối tượng rồi áp cho cả thực thể |
| `BIEN` | Thiếu biên: số lẻ, làm tròn, min−1/max+1, 0, âm, rỗng |
| `TRANG_THAI` | Thiếu một chuyển trạng thái, hoặc thiếu chuyển **bị cấm** |
| `QUYEN` | Thiếu vai/scope, hoặc thiếu case vai thấp gọi thẳng URL/API |
| `DU_LIEU_CU` | Dữ liệu đã sai trước đó trong hệ thống, không ai hỏi "bản ghi cũ có tự đúng lại sau fix không" |

## Phần 2 — Thiếu ở bước nào

Đi lần lượt, ghi ra bước đầu tiên bị hỏng. Hỏng ở bước sớm thì các bước sau không cứu được.

- [ ] **Map thiếu** — thực thể/điểm tiêu thụ đó chưa có trong data flow map ⇒ sửa map
- [ ] **Map có nhưng không tra** — có trong map mà impact analysis không đọc tới ⇒ sửa bước tra map
- [ ] **Ma trận Thao tác × Tài nguyên thiếu ô** — thao tác đó không có trong ma trận ⇒ sửa danh sách thao tác
- [ ] **Ô ma trận có nhưng để trống, không sinh câu hỏi** ⇒ sửa luật "ô trống phải thành câu hỏi hoặc case khám phá"
- [ ] **Invariant chưa được viết ra** ⇒ bổ sung invariant vào map
- [ ] **Invariant có nhưng không được kiểm bằng số** ⇒ sửa bước thực thi
- [ ] **Không tra bằng chứng cũ** — việc đã làm/đã đo rồi mà vẫn coi là chưa biết ⇒ xem Ca 01
- [ ] **Có case nhưng không chạy**, hoặc chạy mà đọc kết quả sai nhãn ⇒ sửa bước đọc evidence

## Phần 2b — Kiểm số trước khi kết luận quy trình

Trước khi đổ cho con người, đọc log của chính run đó: mức phân tích đã chạy là `LIGHT` hay `FULL`,
và gate đã từ chối bao nhiêu lần, ở chỗ nào.

- Mức là `LIGHT` trong khi case bị sót thuộc dữ liệu mang giá trị ⇒ lỗi ở **tiêu chí chọn mức**,
  không ở người chạy. Sửa map hoặc cấu hình, đừng thêm case.
- Gate từ chối nhiều lần ở cùng một chỗ ⇒ quy tắc đó **sai hoặc giải thích kém**. Sửa thông báo hoặc
  sửa quy tắc; người ta sẽ tìm cách đi vòng một quy tắc không hiểu được.
- Không có lần từ chối nào mà vẫn sót ⇒ thiếu **một quy tắc**, không phải thiếu tuân thủ.

## Phần 3 — Sửa cái gì

1. Sửa **bước** đã xác định ở Phần 2, trong skill hoặc checklist **dùng chung** — không chỉ sửa cho
   dự án đang làm.
2. Cập nhật data flow map của dự án nếu thiếu dữ liệu.
3. Thêm case bị sót **và** các case cùng pattern ở những thực thể khác đang có cùng lỗ hổng.
4. Ghi vào mục **Ca đã gặp** dưới đây: pattern, bước hỏng, luật đã thêm. Một ca một đoạn, ngắn.

### Bài học đi đâu — ba nơi, không trộn

| Loại bài học | Nơi ghi | Ví dụ |
|---|---|---|
| **Chung** — đúng với mọi dự án, mọi hệ thống | checklist / skill ở `pack qc` | "ô trống trong ma trận phải thành câu hỏi" |
| **Riêng dự án** — luật nghiệp vụ, hành vi hệ thống, cấu hình | `<thư mục dự án>/knowledge/` | "chia hoá đơn phân bổ theo tỉ lệ, dư làm tròn lên" |
| **Kinh nghiệm thao tác** — cách làm, công cụ, cạm bẫy khi chạy | kinh nghiệm đã lưu của dự án | "bắt traffic UI trước khi kết luận ở tầng API" |

Đặt sai nơi là mất bài học: điều chung mà nhét vào dự án thì dự án khác lặp lại lỗi; điều riêng mà
đẩy lên `pack qc` thì vi phạm luật `core` không chứa dữ liệu dự án, và thành luật sai cho dự án
khác.

## Phần 4 — Rà các task đang mở cùng module

Một case sót hiếm khi sót một lần. Cùng lỗ hổng quy trình, cùng module, thì các task đang mở cũng
đang sót theo.

1. Liệt kê task **đang mở** của dự án (chưa đóng, hoặc đã đóng mà bộ case chưa chạy hết).
2. Lọc những task **chạm cùng thực thể dữ liệu** hoặc cùng module với case vừa sót.
3. Với mỗi task đó, kiểm đúng **một** câu: lỗ hổng vừa tìm ra có mặt ở đây không?
   - điểm tiêu thụ đó có trong impact analysis của task đó không
   - có case cho nó không
   - invariant đó có được kiểm không
4. **Báo danh sách** cho người duyệt: task nào có cùng lỗ hổng, task nào không, task nào chưa kiểm
   được và vì sao.

Không tự sửa hàng loạt. Báo trước — phạm vi sửa là quyết định của người duyệt, và sửa nhiều task một
lúc mà không ai soát là cách nhanh nhất để tạo ra lỗi mới.

---

## Ca đã gặp

### Ca 07 — Điều tra/log bug chỉ kiểm đúng một màn được hỏi, bỏ qua các màn anh em dùng chung mẫu code

**Pattern:** `DIEM_TIEU_THU` + `PHAM_VI_QUAN_SAT`. **Bước hỏng:** *đã đọc source code ở một màn để tìm nguyên nhân gốc, nhưng không quét toàn bộ repo tìm các màn/modal/service anh em dùng chung mẫu logic và kiểm dữ liệu của chúng trên môi trường test trước khi kết luận hoặc log bug*.

Khi điều tra một lỗi tính toán phân bổ số thập phân trên một màn hình thanh toán/công nợ, QC đọc source code và xác định đúng nguyên nhân (trừ số thực dấu phẩy động không làm tròn và format hiển thị ẩn số lẻ), tái hiện xong và mở ticket bug cho đúng màn được hỏi. Hai màn anh em khác trong cùng phân hệ tài chính dùng **y hệt cùng mẫu trừ float và cùng hàm format** — thậm chí một màn còn có dữ liệu thật mang số lẻ trên môi trường test — nhưng không được quét và kiểm tra ngay lúc đó, phải đợi người dùng hỏi tới mới quay lại kiểm và bổ sung vào ticket.

**Hậu quả:** dev chỉ sửa ở màn được nêu trong bug; các màn anh em dùng chung mẫu lỗi vẫn giữ nguyên lỗ hổng hoặc sinh thêm một vòng báo lỗi và sửa lại thứ hai.

**Luật đã thêm:** **Quét mẫu anh em (sibling pattern sweep) là bắt buộc khi điều tra/log bug ở dự án có source code.** Ngay khi định vị được mẫu lỗi trong source (FE hoặc BE), **trước** khi kết luận hoặc mở ticket bug, phải:
1. Grep toàn bộ repo (cả FE lẫn BE) tìm mọi màn hình, modal, component, service, endpoint dùng chung mẫu tính toán/hiển thị đó hoặc chạm cùng thực thể dữ liệu.
2. Kiểm tra cả code lẫn **dữ liệu thật trên môi trường test** cho từng luồng anh em tìm thấy.
3. Đưa kết quả rà soát của từng luồng anh em (có dính / không dính / dữ liệu đo được) thẳng vào báo cáo và ticket bug ngay từ lần đầu — không chờ người dùng nhắc mới đi kiểm.

### Ca 02 — Điểm tiêu thụ được đánh "đã phủ" vì **một** thao tác chạm nó

**Pattern:** `DIEM_TIEU_THU`. **Bước hỏng:** *ma trận có ô nhưng bảng truy vết không chéo*.

Bộ case có bảng truy vết "điểm tiêu thụ → case" và mọi dòng đều có case, nên trông như phủ đủ.
Nhưng mỗi dòng chỉ được một **thao tác** chạm tới: một điểm tiêu thụ được kiểm ở *tạo* và *sửa*,
còn ở *tách* và *huỷ* thì không case nào kiểm — dù ma trận Thao tác × Tài nguyên có đúng những ô
đó. Hai điểm tiêu thụ bị hở theo đúng cách này, và **một trong hai đã có đối chứng dương**: map
ghi sẵn một quan sát cho thấy nó vỡ ở chính thao tác không được kiểm.

**Hậu quả:** bảng truy vết báo "đủ" trong khi lỗ hổng nằm ở tổ hợp. Đây là loại sót khó thấy nhất,
vì mọi bảng kiểm đều xanh.

**Luật đã thêm:** bảng truy vết điểm tiêu thụ **phải là ma trận hai chiều: điểm tiêu thụ × thao
tác**, không phải danh sách một chiều. Mỗi ô có case, hoặc có lý do viết ra. Một điểm tiêu thụ chỉ
được coi là đã phủ khi **mọi thao tác trong phạm vi task** chạm tới nó đều có case hoặc lý do.

### Ca 03 — Oracle của expected lấy sai nhãn, **cả hai chiều**

**Pattern:** `PHAM_VI_QUAN_SAT`. **Bước hỏng:** *không ai kiểm nhãn nguồn của từng expected*.

Luật nhãn đã có và viết rõ: chỉ `[confirmed]` và `[doc]` có phê duyệt mới dùng làm expected. Người
viết case vẫn áp sai, và sai **theo hai hướng ngược nhau trong cùng một bộ**:

- **Quá lỏng:** một case lấy số `[observed]` làm expected cho đúng cái quy tắc mà một case khác
  đang `BLOCKED` vì chưa ai chốt. Cùng một quy tắc, một case không được đặt expected, case kia lại
  đặt.
- **Quá chặt:** một invariant có nhãn `[confirmed]` — tức **dùng được** làm expected — lại bị từ
  chối assert vì "chưa chốt văn bản". Kết quả: invariant duy nhất trong bộ có nhãn hợp lệ là
  invariant không ai kiểm.

**Hậu quả:** cái đáng kết luận thì không kết luận, cái chưa đáng thì kết luận. Hai lỗi ngược chiều
nên cộng lại không lộ ra ở bất kỳ bảng đếm nào.

**Luật đã thêm:** mỗi expected **ghi nhãn nguồn của oracle ngay cạnh nó**. Reviewer kiểm cột đó như
một mục riêng. Và nói rõ cả hai chiều: nhãn dùng được mà không assert **cũng là** thiếu sót, không
chỉ nhãn không dùng được mà vẫn assert.

### Ca 04 — Tầng thực thi không tra map, và tạo ra kết luận giả theo ba cách

**Pattern:** `PHAM_VI_QUAN_SAT`. **Bước hỏng:** *tầng thực thi không đọc định nghĩa trường và hình
dạng body trong map trước khi viết assert*.

Một đợt đo sinh ra **13 FAIL, trong đó 10 là lỗi của chính bộ đo**, theo ba cách khác nhau — và
**cả ba đều đã có câu trả lời sẵn trong map**:

1. **Chia cho sai trường.** Hai trường tên gần giống nhau: một là giá trị gốc, một đã trừ khoản
   giảm. Suite lấy cái đã trừ làm mẫu số ⇒ mọi tỉ lệ sai, 10 FAIL giả. Phép tính vẫn in ra trông
   rất thuyết phục, và nó che mất 2 FAIL thật ở giữa.
2. **Gửi sai hình dạng body.** Hai endpoint cùng làm một việc nghiệp vụ nhận body khác cấu trúc.
   Gửi sai thì nhận lỗi validate — và lỗi đó **trông giống** hệ thống từ chối nghiệp vụ. Suýt
   thành câu trả lời cho một câu hỏi đang chờ BA.
3. **Fixture để đối tượng ở trạng thái bị chặn** rồi gọi thao tác, nên thao tác không xảy ra và hai
   invariant FAIL vì không có gì để đo.

**Hậu quả:** nếu không tính tay lại thì đợt đó sẽ log 10 bug không tồn tại, và trả lời sai một câu
hỏi nghiệp vụ. Loại sai này tệ hơn một FAIL thật, vì nó **tạo ra** bằng chứng.

**Luật đã thêm:** `data-driven-execution` có **Bước 0** — trước khi viết assert và trước khi gọi
API ghi, tra trong map: tên trường và nghĩa, hình dạng body của **đúng** endpoint sắp gọi, và điều
kiện trạng thái của thao tác. Map chưa có thì **bổ sung vào map trước**. Cộng luật: khẳng định
HTTP 2xx **và** trạng thái thật sự đổi **trước khi** tính bất kỳ invariant nào của thao tác đó;
thao tác không xảy ra thì invariant là `NOT_RUN`, không phải `PASS`.

### Ca 05 — Viết lại suite làm **mất** một case, và mất luôn invariant duy nhất kiểm nó

**Pattern:** `DIEM_TIEU_THU`. **Bước hỏng:** *refactor suite không diff danh sách mã case*.

Một suite được viết lại để đổi tiền tố mã case (tránh trùng mã với bộ case thiết kế). Suite cũ có 6
test, suite mới có 5 — **một case bị bỏ mất trong lúc gõ lại**, không ai cố ý bỏ và không ai khai
lý do. Case mất là *"sửa giảm hai lần liên tiếp"*, và nó là **test duy nhất** assert invariant
*"Σ hoàn ≤ Σ đã dùng"*. Sau lần viết lại đó, invariant ấy không được kiểm ở đâu nữa.

**Hậu quả:** không phải thiếu từ đầu như Ca 02, mà **mất khi sửa** — nguy hiểm hơn, vì lần trước đã
có người nghĩ ra case đó rồi. Mọi bảng kiểm vẫn xanh: suite xanh, bảng *điểm tiêu thụ × thao tác*
vẫn đủ ô, vì nó đi theo điểm tiêu thụ còn cái mất là một **thao tác** không có điểm tiêu thụ riêng.

**Luật đã thêm:** `data-driven-execution` có mục *"Viết lại hay refactor suite"* — **diff danh sách
mã case cũ và mới trước khi commit**; mã nào mất phải có lý do viết ra, **không có lý do thì khôi
phục ngay trong cùng lần sửa**. Kèm theo: diff cả **invariant → test đang assert nó**, vì một
invariant không còn ai assert là lỗ hổng mà không bảng kiểm nào hiện có bắt được.

### Ca 06 — Danh sách thư mục cố định bỏ sót bằng chứng, **hai lần trong cùng một phiên**

**Pattern:** `PHAM_VI_QUAN_SAT`. **Bước hỏng:** *bước tra bằng chứng cũ dùng một danh sách thư mục
cố định, nên nó chỉ tìm ở chỗ nó biết tên*.

Ca 01 đã thêm luật "phải tra bằng chứng cũ trước khi ghi *chưa biết*", kèm **bốn nguồn** được kể tên:
`reports/`, `logs/`, test case, memory. Luật đó được thi hành đúng — và **vẫn sót**, hai lần trong
một phiên, ở cùng một dự án:

1. Tra xong `TestCase/`, `logs/`, review và phân tích rồi viết *"chưa có quan sát nào"*. Nhưng thư
   mục của **một kênh** có `test-execution/` với **3 bản ghi chạy thật** — thư mục kênh đó không có
   tên trong danh sách.
2. Sửa lần một, thêm đúng thư mục kênh ấy vào danh sách, viết lại *"chưa rule nghiệp vụ nào được
   đo"*. Vẫn **sai**: **một kênh khác** có `reports/` với **hai báo cáo chạy thật**, sinh ~20 defect,
   một cái đánh *rủi ro tài chính*. Thư mục đó cũng không có tên trong danh sách.

**Hậu quả:** bản đồ dữ liệu khẳng định một điều không đúng về chính dự án — rằng nó chưa từng được
đo. Nếu không ai bắt được, mọi phân tích sau sẽ coi hành vi đã quan sát là "chưa biết" và đi hỏi lại
những thứ đã có câu trả lời, đúng y Ca 01 — chỉ là lần này **cơ chế chống Ca 01 lại là thứ gây ra
nó**, vì một danh sách tên thư mục không bao giờ đầy.

**Vì sao sửa lần một không đủ:** thêm một thư mục vào danh sách là chữa đúng **một** chỗ sót, không
chữa **loại** sót. Danh sách dài hơn vẫn là danh sách. Đây là dấu hiệu quen: khi bản sửa có dạng
*"thêm một phần tử vào danh sách"*, hỏi xem cái sai có phải là **việc dùng danh sách** hay không.

**Luật đã thêm:** Bước 0 của `data-impact-analysis` chia **hai pha**.
**Pha 1** quét **tên file toàn dự án** theo **mẫu** (thư mục `reports/ evidence/ test-execution/
runs/ outputs/ _reviews/ logs/`; tên `EXEC-* *REPORT* *DEFECT* *run_* *execution* *regression*
*triage* *findings*`), **chỉ liệt kê, không đọc** — nên rẻ, và không phụ thuộc việc có nghĩ ra tên
thư mục hay không. **Pha 2** mới mở những file liên quan module/thực thể đang phân tích.
Phạm vi hẹp chuyển từ pha 1 sang **pha 2**: hẹp **sau khi đã thấy toàn cảnh**, không hẹp vì chưa nhìn.

`evidence_checked` phải mang **kết quả pha 1** — mẫu đã quét và **số file khớp** — ở một dòng
`scan:…`. Không có dòng đó thì không có gì chứng minh việc quét đã xảy ra, và code từ chối bước.

### Ca 01 — Đánh dấu "chưa biết" cho thứ đã đo rồi

**Pattern:** `DIEM_TIEU_THU` + `PHAM_VI_QUAN_SAT`. **Bước hỏng:** *không tra bằng chứng cũ*.

Khi dựng data flow map lần đầu cho một dự án, QC chỉ đọc **tài liệu đặc tả** rồi điền map. Hai
thao tác đã được đo thật trong một phiên test trước đó — kết quả, số liệu và file bằng chứng đều
còn trong `reports/` và `logs/` của dự án — vẫn bị ghi là *"chưa đo"* và biến thành **câu hỏi mở
cho BA**. Đồng thời một hành vi quan sát trên **một** endpoint bị viết thành **rule** của cả thực
thể, dù không nguồn nào có thẩm quyền nói hành vi đó là đúng.

**Hậu quả:** đi hỏi BA thứ mình đã biết; và tạo ra một expected giả từ quan sát, dẫn tới sẽ kết
luận sai mức độ cho bug ở chính luồng đó.

**Luật đã thêm — bắt buộc TRƯỚC khi ghi "chưa biết" hoặc đặt một câu hỏi mở:**

Phải tra hết bốn nguồn sau, và ghi là đã tra:

1. `reports/` của dự án — report của các lần chạy trước, kèm run id và file evidence
2. `logs/` của dự án — log theo task
3. Test case đã có: cột *Actual Result* / trạng thái case (`PASS`/`FAIL`/`NOT_RUN`/`BLOCKED`) —
   một case `NOT_RUN` là "chưa đo", một case có Actual Result **không phải** "chưa đo"
4. Kinh nghiệm đã lưu của Pam cho đúng dự án đó

Tìm thấy kết quả đo ⇒ ghi `[observed]` kèm mã bằng chứng, **không** ghi "chưa biết".
Không tìm thấy ⇒ được ghi "chưa biết", và nói rõ **đã tra ở đâu** mà không có.

Câu hỏi mở còn lại phải **hẹp hơn** câu hỏi ban đầu: không hỏi *"hệ thống làm gì"* khi đã đo được
nó làm gì — chỉ hỏi *"cái nó đang làm có đúng ý nghiệp vụ không"*.
