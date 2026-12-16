# Mô hình rủi ro và độ sâu test — RR1–RR4

Nguyên tắc chung, dùng cho mọi dự án. Sổ rủi ro của từng dự án là dữ liệu dự án, đặt trong thư mục
dự án, không ghi vào kho phương pháp chung.

Hạng rủi ro quyết định ba thứ: **độ sâu tối thiểu**, **thứ tự chạy**, và **mức kiểm soát của task**
(`LIGHT`/`FULL`, đội nào được gọi). Hạng phải chấm được **giống nhau** bởi hai người khác nhau (tra
bảng và đếm, không cảm nhận) và **phân biệt** được, kể cả khi gần như tính năng nào cũng chạm tiền.

## 1. Đơn vị chấm: tính năng

- Một tính năng = một nhóm thao tác người dùng thấy được trên **cùng một thực thể** dữ liệu, mã `F-xx`
  duy nhất trong dự án. Task, case, vùng hồi quy trỏ về tính năng bằng mã này.
- Quá thô ⇒ tách; quá mịn ⇒ gộp theo thực thể. Khác thực thể chính hoặc khác vai thao tác chính ⇒ tách.
- Rule dùng chung nhiều tính năng ⇒ thuộc tính năng **ghi** dữ liệu theo rule đó; không xác định được
  ⇒ lấy hạng cao nhất trong các tính năng chứa nó.

## 2. Tác động quyết định trước

Lịch sử và tích hợp nói *chỗ nào hay vỡ*; tác động nói *vỡ thì mất gì*. Một tính năng lõi ghi tiền
chưa có bug thường là vì **chưa ai test**, không phải vì an toàn. Khi phải chọn, cái mất quyết định trước.

### 2.1 Tác động (1–3)

| Tác động | Khi tính năng ghi, tính, quyết định hoặc hiển thị… |
|---|---|
| **3** | tiền, điểm/ví, voucher, công nợ, tồn kho, đăng nhập/OTP/phiên, quyền/vai, dữ liệu không hồi được (xoá cứng, ghi đè không lịch sử, gửi ra bên thứ ba), dữ liệu cá nhân |
| **2** | nghiệp vụ chính sai nhưng phát hiện được và sửa được: trạng thái đơn/phiếu, lịch, phân công, nội dung thông báo, báo cáo vận hành không dùng để thanh toán |
| **1** | chỉ hiển thị hoặc tiện ích: sắp xếp, lọc, giao diện, văn bản tĩnh |

- Đọc theo dữ liệu, không theo màn: "sai ở đây thì ai mất tiền, mất quyền, hay mất dữ liệu không lấy
  lại được?" Màn chỉ đọc số dư vẫn là Tác động 3.
- Chạm nhiều mức ⇒ mức cao nhất. Báo cáo dùng để trả tiền / tính lương / chốt công nợ ⇒ 3.
- Lưỡng lự ⇒ mức cao hơn, ghi "lưỡng lự"; người duyệt hạ nếu muốn.

**Loại tác động** (chỉ khi Tác động 3): `GHI` (ghi, tính, quyết định trực tiếp giá trị) hoặc `ĐỌC`
(chỉ hiển thị). Không chắc hoặc có cả hai ⇒ `GHI`.

### 2.2 Bốn dấu hiệu — người điền, có nguồn

| Dấu hiệu | Có mặt khi |
|---|---|
| **S1** bug cũ dày | ≥ 3 lỗi đã xác nhận trong 12 tháng, hoặc ≥ 2 lỗi ở mức nặng nhất của tracker. Đếm mọi loại issue là lỗi đã xác nhận; bỏ bug bị bác, trùng, không tái hiện, huỷ mà không xác nhận là lỗi. Bug gán theo từ khoá mà chưa đọc tiêu đề ⇒ không đếm |
| **S2** logic vừa đổi | commit đổi logic của tính năng vào nhánh môi trường test trong 30 ngày (không đếm format/rename/bump; commit cắt ngang > 5 tính năng không đếm cho ai). Không có repo ⇒ ticket dev của tính năng sang chờ QC trong 30 ngày (ticket huỷ không đếm). Code nằm ngoài phạm vi được đọc ⇒ `chưa kiểm`, không đếm |
| **S3** bên thứ ba / bất đồng bộ | dữ liệu đi qua bên thứ ba (cổng thanh toán, SMS/OTP, vận chuyển, hoá đơn điện tử…) hoặc đồng bộ bất đồng bộ (webhook, hàng đợi, job, offline rồi đồng bộ). Không tính hai app cùng gọi một API đồng bộ, hay dịch vụ nội bộ gọi đồng bộ trong cùng giao dịch |
| **S4** chưa từng có kết quả | chưa có run PASS/FAIL có bằng chứng **và** chưa có bug có bằng chứng tái hiện. Case đã viết mà chưa chạy vẫn là chưa test |

**Bão hoà:** sổ có ≥ 5 dòng và một dấu hiệu có mặt ở > 80% số dòng ⇒ dấu hiệu đó không dùng để tính
hạng thô (vẫn cộng vào điểm chi tiết — cộng đều không đổi thứ tự). Dự án mới thường bão hoà S2, S4.

### 2.3 Điểm chi tiết (để xếp thứ tự)

| Thành phần | Mặc định |
|---|---|
| Nền tác động: 3 `GHI` / 3 `ĐỌC` / 2 / 1 | 600 / 450 / 250 / 0 |
| Mỗi bug trong 12 tháng (tối đa 30) | +10 |
| Mỗi bug mức nặng nhất (tối đa 5) | +30 thêm |
| S2 | +60 |
| S3 bên thứ ba / đồng bộ bất đồng bộ | +40 / +25 |
| S4: dòng 3 `GHI` / dòng khác | +80 / +30 |

Nền đủ lớn để dấu hiệu chỉ xếp trong cùng mức tác động, trừ khi lịch sử lỗi thật sự dày. Ví dụ: tính
năng Tác động 2 gọi bên thứ ba, có S2 và 5 bug = 250 + 50 + 60 + 40 = 400, vẫn dưới mọi tính năng Tác
động 3 `ĐỌC`. Trọng số là cấu hình, có phiên bản; đổi trọng số thì chấm lại cả sổ.

**Thứ hạng** = xếp mọi dòng theo điểm chi tiết giảm dần → số bug → số bug nặng nhất → số trong `F-xx`.
Thứ hạng là thứ tự chạy và thứ tự bù case.

### 2.4 Hạng thô (chỉ dùng dấu hiệu không bão hoà)

| Tác động | RR1 khi | RR2 khi | RR3 khi | RR4 khi |
|---|---|---|---|---|
| **3** | có S1, S2, S3, hoặc (S4 và `GHI`) | không có tín hiệu nào | — | — |
| **2** | **không bao giờ** | có S1, S2 hoặc S3 | không có | — |
| **1** | — | — | có S1 hoặc S2 | không có |

**Sàn cứng:** Tác động 3 không bao giờ dưới RR2. Tác động 2 không bao giờ RR1.

### 2.5 Trần phân bố ⇒ Hạng

- **Trần RR1** = `max(3, ⌈0,3 × N⌉)`, N = số dòng không bị ghi đè.
- Số dòng hạng thô RR1 vượt trần ⇒ chỉ các dòng có thứ hạng tốt nhất (đủ số trần) giữ RR1; còn lại
  thành RR2, ghi chú `RR2 do trần phân bố — hạng thô RR1`.
- Trần chỉ hạ RR1 xuống RR2; không chạm sàn cứng.
- Ghi đè của người duyệt (`ghi đè: RRx — <lý do>`) đặt hạng cho dòng đó và không tính vào N/trần.

Vì sao có trần: trong hệ thống chạm tiền khắp nơi, hạng mà 9/10 tính năng cùng RR1 thì không còn nói
gì. Trần buộc sổ trả lời "nếu chỉ kịp làm sâu một phần ba, làm phần nào".

### 2.6 Chấm lại

- Nhận ticket mới của một tính năng ⇒ cập nhật đầu vào của dòng đó rồi tính lại cả sổ (trần phụ
  thuộc N).
- Hạng **tăng** ⇒ hiệu lực ngay, ghi lịch sử, báo trong thẻ kết quả.
- Hạng **giảm** (kể cả do trần) ⇒ `ĐỀ XUẤT` (tra ra RR1) tới khi duyệt.
- Tác động và Loại tác động không tự đổi theo thời gian; đổi luôn cần duyệt.

## 3. Độ sâu tối thiểu

### 3.1 Số điều kiện test trên mỗi rule/AC

Một điều kiện test = một case có **một mục đích chính** (một vùng EP, một giá trị biên, một tổ hợp
bảng quyết định, một chuyển trạng thái, một vai…).

| Hạng tính năng chứa rule | Điều kiện tối thiểu / rule | Trong đó bắt buộc |
|---|---|---|
| RR1 | ≥ 6 | ≥1 dương, ≥1 âm, ≥1 biên nếu có ngưỡng, ≥1 thuộc `ABUSE`/`CONC`/`STATE`/`ROLE` áp được |
| RR2 | ≥ 4 | ≥1 dương, ≥1 âm, ≥1 biên nếu có ngưỡng |
| RR3, RR4 | ≥ 2 | ≥1 dương, ≥1 âm |

Rule không đủ điều kiện có nghĩa ⇒ được thấp hơn sàn chỉ khi ghi `sàn không đạt: <lý do>`. Sàn là tối
thiểu, không phải chỉ tiêu — đừng độn case cùng mục đích.

### 3.2 Chiều test trên mỗi tính năng (RR1, RR2)

Xét đủ 14 chiều; mỗi chiều kết thúc ở ≥ 1 case hoặc `không áp dụng: <lý do kiểm được>`:

`HAPPY` luồng chính · `ALT` luồng thay thế · `NEG` dữ liệu sai · `BVA` biên · `STATE` chuyển trạng thái
hợp lệ và bị cấm · `ROLE` vai, phạm vi, gọi thẳng URL/API · `CONC` đồng thời, lặp lại · `E2E` điểm tiêu
thụ và liên hệ thống · `ABUSE` kẻ gian, lạm dụng · `INTEG` sự cố tích hợp, mạng, bên thứ ba · `TIME` hết
hạn, nửa đêm, cuối tháng, múi giờ · `LEGACY` dữ liệu cũ, di trú · `UX` hiển thị, dễ dùng · `NFR` hiệu
năng, bảo mật cơ bản, tương thích.

`TIME không áp dụng: tính năng không có hạn, mốc giờ hay lịch` là lý do được; `ít gặp` thì không.
RR3, RR4: theo luật kỹ thuật của `pam-qc-test-planning`.

### 3.3 Thứ tự chạy khi không đủ thời gian

RR1 trước; trong cùng hạng theo thứ hạng; trong một tính năng P1 trước, rồi `ABUSE`/`CONC`/`STATE`/
`ROLE` trước `UX`. Cắt phạm vi luôn cắt từ cuối thứ hạng lên và **nói ra** phần đã cắt.

## 4. Quan hệ với các thang khác

| Thang | Gán cho | Quan hệ |
|---|---|---|
| `RR1`–`RR4` | tính năng | nguồn gốc của các thang dưới |
| `LIGHT` / `FULL` | task | RR1, RR2 ⇒ `FULL`; không bao giờ hạ `FULL` xuống `LIGHT` |
| `P1`–`P3` | từng case | tính năng RR1/RR2 phải có ≥ 1 case P1; không suy P từ RR một-đối-một |
| `R1`–`R5` | loại rủi ro nghiệp vụ | danh mục để tra Tác động, không phải hạng |

## 5. Bố cục sổ

```
# Sổ rủi ro — <dự án>

## Tổng
N · Trần RR1 · RR1/RR2/RR3/RR4 · bị trần đẩy xuống · ghi đè · dấu hiệu bão hoà · ngày chấm · phiên bản trọng số

## Sổ
| Mã | Tính năng | Thực thể | Tác động | Loại tác động | Lý do tác động | Bug 12 tháng | S1 | S2 | S3 | S4 | Điểm chi tiết | Thứ hạng | Hạng thô | Hạng | Trạng thái | Người duyệt | Ngày duyệt | Ngày chấm | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F-01 | Thanh toán qua cổng (ví dụ) | E-02 | 3 | GHI | tiền | PROJ-101*, PROJ-102, PROJ-103 | có | commit `abc1234` | bên thứ ba: cổng thanh toán | — | 760 | 1 | RR1 | RR1 | DUYỆT | <vai người duyệt> | 2026-01-10 | 2026-01-09 | |
| F-04 | Bộ lọc danh sách phiếu (ví dụ) | E-08 | 1 | — | chỉ hiển thị | — | — | — | — | chưa có run, chưa có bug | 30 | 4 | RR4 | RR4 | ĐỀ XUẤT | | | 2026-01-09 | tra ra RR1 tới khi duyệt |

## Yêu cầu chéo
NFR, bảo mật thiết bị, hiệu năng: không chấm như tính năng; hạng = hạng cao nhất của các tính năng kiểm cùng.

## Lịch sử đổi hạng
| Ngày | Tính năng | Từ | Sang | Lý do (dấu hiệu nào đổi, nguồn) | Ai ghi | Duyệt |

## Chưa kiểm
| Tính năng | Dấu hiệu | Vì sao |

## Chưa xếp
Tính năng đã thấy nhưng chưa đủ thông tin để chấm (coi như RR1).
```

Ô `Hạng` chỉ chứa đúng một trong `RR1` `RR2` `RR3` `RR4`; ô `Trạng thái` chỉ `ĐỀ XUẤT` hoặc `DUYỆT`.
Mã bug nặng nhất đánh `*` ngay sau mã.
