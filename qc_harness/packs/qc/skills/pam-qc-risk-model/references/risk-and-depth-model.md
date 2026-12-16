# Mô hình rủi ro và độ sâu test — RR1–RR4

> Nguyên tắc chung, dùng cho mọi dự án. Sổ rủi ro **của từng dự án** (tính năng nào, hạng gì, ai
> duyệt) là dữ liệu dự án — đặt ở `<thư mục dự án>/knowledge/risk-register.md` theo mẫu
> mẫu sổ rủi ro, **không** ghi vào pack.
>
> Định nghĩa nhãn (`RR1`…, `P1`…, 14 chiều, `Z-`…) có một nguồn duy nhất:
> [`label-taxonomy.md`](label-taxonomy.md). File này nói **cách chấm** và **phải test sâu tới đâu**.

## Vì sao cần

Bộ test phủ đủ 100% AC vẫn có thể nông: mỗi rule một case dương, chỗ chạm tiền test giống hệt chỗ
đổi màu nút. Hạng rủi ro quyết định ba thứ: **độ sâu tối thiểu** (mục 4), **thứ tự chạy**, và **mức
kiểm soát của task** (`LIGHT`/`FULL`, đội nào được gọi). Hạng phải:

- chấm được **giống nhau** bởi hai người khác nhau — mọi bước dưới đây là tra bảng và đếm, không phải
  cảm nhận;
- **phân biệt** được, kể cả trong hệ thống mà gần như tính năng nào cũng chạm tiền. Hạng mà 9/10
  tính năng cùng RR1 thì không còn nói gì — vì vậy có *điểm chi tiết*, *thứ hạng* và *trần phân bố*
  (mục 2.3–2.5).

## 1. Đơn vị chấm: tính năng

- **Một tính năng** = một nhóm thao tác người dùng thấy được trên **cùng một thực thể** dữ liệu, ở
  mức một dòng của sổ kiểm kê tính năng (mẫu sổ kiểm kê tính năng).
  Ví dụ: "đổi điểm lấy voucher", "duyệt đơn nghỉ phép", "nhập kho theo phiếu".
- Mỗi tính năng có mã `F-xx` duy nhất trong dự án. Task, case, vùng hồi quy trỏ về tính năng bằng mã
  này. **Code tra hạng theo mã `F-xx`**, không theo tên.
- Quá thô (một tính năng gồm cả "tạo đơn" lẫn "báo cáo doanh thu") ⇒ tách. Quá mịn (mỗi nút một
  tính năng) ⇒ gộp theo thực thể. Quy tắc tách: **khác thực thể chính, hoặc khác vai thao tác chính**
  ⇒ tách.
- Một rule/AC dùng chung nhiều tính năng ⇒ thuộc **tính năng chủ** — tính năng **ghi** dữ liệu theo rule
  đó; sàn của rule tính theo hạng của tính năng chủ (mục 4.1). Không xác định được tính năng chủ ⇒ lấy
  hạng cao nhất trong các tính năng chứa nó.

## 2. Công thức

**Người điền cột đầu vào, script tính phần còn lại** (script tính hạng của deployment). Người/agent
chấm điền Tác động, Loại tác động, Bug 12 tháng, S2, S3, S4 — mỗi ô có nguồn (2.1–2.2). Script tính S1,
bão hoà, Khả năng vỡ, Điểm, Điểm chi tiết, Thứ hạng, Hạng thô và Hạng (2.3–2.5), rồi ghi lại bảng *Sổ*.
**Không sửa tay cột do script tính**; muốn đổi kết quả thì sửa đầu vào hoặc ghi đè có lý do. Code cổng
chỉ đọc cột `Hạng`.

**Tác động quyết định trước** *(v3)*. Ở bản trước, Điểm = Tác động × Khả năng vỡ quyết định thứ tự, nên
một tính năng phụ gọi bên thứ ba đứng trên tính năng lõi ghi tiền chỉ vì tính năng lõi chưa có bug —
mà nó chưa có bug vì **chưa ai test**. Lịch sử và tích hợp nói *chỗ nào hay vỡ*; tác động nói *vỡ thì
mất gì*. Khi phải chọn, cái mất quyết định trước. Vì vậy ở v3:

- điểm chi tiết bắt đầu bằng một mức nền theo tác động đủ lớn để dấu hiệu chỉ xếp trong cùng tác động
  (trừ khi lịch sử lỗi thật sự dày);
- Tác động 2 **không bao giờ** RR1;
- bug có trọng số thật (mỗi bug một phần, bug nặng nhất thêm phần nữa);
- "chưa test" nặng cho tính năng **ghi** giá trị.

### 2.1 Tác động (1–3) và Loại tác động

| Tác động | Khi tính năng ghi, tính, quyết định hoặc hiển thị… | Loại rủi ro (R1–R5) thường gặp |
|---|---|---|
| **3** | tiền, điểm/xu/ví, voucher/mã giảm giá, công nợ, tồn kho, đăng nhập/OTP/phiên, quyền/vai, **dữ liệu không hồi được** (xoá cứng, ghi đè không lịch sử, gửi ra bên thứ ba), dữ liệu cá nhân | R1 tiền · R3 tuân thủ · một phần R2 |
| **2** | nghiệp vụ chính sai nhưng **phát hiện được và sửa được**: trạng thái đơn/phiếu, lịch, phân công, nội dung thông báo, báo cáo vận hành không dùng để thanh toán | R4 vận hành · R2 niềm tin |
| **1** | chỉ hiển thị hoặc tiện ích không chạm thứ ở dòng 3: sắp xếp, lọc, giao diện, văn bản tĩnh | R5 danh tiếng (nhẹ) |

Luật tra:

1. **Đọc theo dữ liệu, không theo màn.** Câu hỏi: *"sai ở đây thì ai mất tiền, mất quyền, hay mất dữ
   liệu không lấy lại được?"* Màn chỉ đọc số dư vẫn là Tác động 3, vì người dùng quyết định dựa trên nó.
2. Một tính năng chạm nhiều mức ⇒ lấy **mức cao nhất**.
3. Báo cáo/đối soát dùng để **trả tiền, tính lương, chốt công nợ, quyết toán** ⇒ 3. Báo cáo chỉ để
   xem tình hình ⇒ 2.
4. Không chắc giữa hai mức ⇒ chọn **mức cao hơn** và ghi "lưỡng lự" ở ghi chú; người duyệt hạ nếu muốn.

**Loại tác động** — chỉ ghi khi Tác động = 3; mức 1–2 ghi `—`:

| Loại | Khi nào | Ví dụ |
|---|---|---|
| `GHI` | Tính năng **ghi, tính, hoặc quyết định trực tiếp** giá trị: tạo/sửa/huỷ giao dịch, trừ/cộng số dư, tính giá/giảm giá, cấp/thu quyền, điều chỉnh tồn | đổi điểm, hoàn tiền, chốt ca, phân quyền |
| `ĐỌC` | Tính năng **chỉ đọc hoặc hiển thị** giá trị, không gửi lệnh ghi nào làm đổi nó | xem lịch sử điểm, tra cứu tồn, xem công nợ |

Không chắc ⇒ `GHI`. Tính năng có cả đọc lẫn ghi ⇒ `GHI`. Loại `ĐỌC` **vẫn là Tác động 3** và vẫn
hưởng sàn cứng RR2; khác biệt là nền điểm chi tiết (600 so với 450, mục 2.3) và S4 chỉ nâng hạng
thô cho dòng `GHI`.

### 2.2 Dấu hiệu — người điền, có nguồn

Bốn dấu hiệu. Người chấm điền ô `Bug 12 tháng` (từ đó script tính S1), `S2`, `S3`, `S4`; mỗi ô ghi
**nguồn**, ô không có dấu hiệu ghi `—`. Dấu hiệu không có nguồn ⇒ để `—`. Cách script dùng chúng: mục 2.3
(điểm chi tiết) và 2.4 (hạng thô).

**Cột `Bug 12 tháng`** — liệt kê mã các lỗi được đếm theo luật S1 dưới đây, cách nhau bằng dấu phẩy
(hoặc ghi một con số ở đầu ô khi danh sách quá dài, kèm nguồn ở *Ghi chú*). Đánh dấu `*` ngay sau mã
của bug ở **mức nặng nhất theo thang của tracker dự án** (mức đầu thang, vd. mức chặn/khẩn cấp). Mã nhận
diện bằng tiêu đề ghi thêm `(tiêu đề)`.

**S1 — bug cũ dày** *(quy ước)*

- **Đếm bug nào:** mọi issue là **lỗi đã xác nhận**, **bất kể loại issue**, gắn với tính năng (mục
  "Gán bug" dưới), có **ngày tạo** trong **12 tháng** trước ngày chấm. Nhận diện:
  - loại Bug hoặc bug con ⇒ là lỗi;
  - loại khác (task dev, việc phát sinh…) ⇒ là lỗi **chỉ khi** cả hai: tiêu đề hoặc nhãn có dấu hiệu
    lỗi rõ (`[BUG]`, `Lỗi`, `bug`, `fix`, `sửa lỗi`…) **và** dev đã nhận sửa (đã có người nhận, đã sang
    trạng thái dev đang làm, hoặc có commit sửa). Ô nguồn ghi `nhận diện bằng tiêu đề` cạnh các mã này.
  - Một lỗi được log hai lần (bug + task sửa của nó) ⇒ đếm **một**.
- **Loại khỏi đếm:** bị bác, trùng, không tái hiện, không phải bug; **và bug bị huỷ/đóng mà không qua
  xác nhận là lỗi** — nhận diện: trạng thái/kết luận kiểu huỷ, không sửa, lỗi thời, quá hạn, *và*
  không có commit sửa, *và* không có comment của dev/BA/PO xác nhận đó là lỗi. Bug đóng "không sửa"
  nhưng **có** xác nhận là lỗi ⇒ vẫn đếm. Không đọc được bug thuộc loại nào ⇒ không đếm, ghi ở ghi chú.
- **Ngưỡng:** S1 có mặt khi **≥3 bug** được đếm, **hoặc ≥2 bug ở mức nặng cao nhất** của tracker
  (mức đầu thang, vd. mức chặn/khẩn cấp).
- **Gán bug → tính năng:** tracker có component/label/epic khớp tính năng ⇒ dùng nó. Không có ⇒ gán
  tay hoặc theo từ khoá, và:
  - ghi ở ô nguồn `gán bằng từ khoá, chưa đọc lại` cho tới khi đã đọc;
  - **chỉ đếm bug đã đọc tiêu đề và thấy khớp tính năng**; bug chỉ khớp từ khoá mà chưa đọc thì liệt
    kê riêng ở ghi chú, **không đếm**.

**S2 — logic của tính năng vừa đổi** *(quy ước)*

- Có commit **đổi logic của tính năng** vào **nhánh môi trường test** trong 30 ngày trước ngày chấm.
  Commit thuộc tính năng khi thông điệp nhắc tính năng/card của nó, **hoặc** commit sửa file trong
  module của tính năng.
- **Không đếm:** commit chỉ định dạng, đổi tên, tối ưu không đổi hành vi, nâng phiên bản thư viện
  (thông điệp kiểu format/lint/rename/refactor/bump và diff không đổi điều kiện, phép tính, dữ liệu
  ghi); và **commit cắt ngang** chạm module của **> 5 tính năng** — không đếm cho tính năng nào, ghi
  chú `commit cắt ngang <sha7>: chạm <n> tính năng`.
- Dự án không có repo source, **hoặc** repo không có nhánh riêng cho môi trường test ⇒ dùng: có card
  dev của tính năng **chuyển sang chờ QC** trong 30 ngày đó. **Card đã huỷ không đếm.**
- Code của tính năng nằm ở backend **dùng chung với sản phẩm khác** mà luật cách ly dự án không cho
  đọc ⇒ ô S2 ghi `chưa kiểm — backend dùng chung, ngoài phạm vi đọc`, **không đếm** dấu hiệu, và liệt
  kê tính năng ở mục *Chưa kiểm* của sổ. Phần code thuộc dự án (front-end, app) vẫn kiểm bình thường.

**S3 — tích hợp bất đồng bộ hoặc bên thứ ba** *(quy ước)*

Chỉ tính khi dữ liệu của tính năng đi qua **một** trong hai đường:

- **bên thứ ba**: cổng thanh toán, SMS/OTP, vận chuyển, hoá đơn điện tử, nền tảng bán hàng ngoài…;
- **đồng bộ bất đồng bộ** giữa các hệ thống: webhook, hàng đợi, job/lịch chạy, chế độ offline rồi
  đồng bộ lại.

**Không** tính:

- hai ứng dụng của sản phẩm (app khách, web quản trị, máy bán hàng) **cùng gọi một API đồng bộ**;
- hai giao diện, hai màn hay hai module của **cùng một ứng dụng web** — đó là một hệ thống;
- **dịch vụ nội bộ riêng** của cùng sản phẩm (đăng nhập, lưu file, in ấn, gửi thông báo nội bộ) được
  gọi **đồng bộ trong cùng giao dịch**. Dịch vụ nội bộ chỉ tính khi tính năng **ghi** dữ liệu qua nó
  theo kiểu **bất đồng bộ** (hàng đợi, job, callback) — khi đó ghi `đồng bộ: <dịch vụ>`.

Ô nguồn bắt đầu bằng `bên thứ ba:` hoặc `đồng bộ:` — điểm chi tiết đọc tiền tố này.

**S4 — chưa từng có kết quả** *(quy ước)*

- S4 có mặt chỉ khi **chưa có** kết quả test nào có bằng chứng (run `PASS`/`FAIL`) **và chưa có** bug
  nào của tính năng có bằng chứng tái hiện.
- Bug có bằng chứng tái hiện — **đang mở hay đã sửa** — tính là tính năng đã có kết quả ⇒ S4 **không** tính.
- S4 không cộng vào Khả năng vỡ; nó cộng vào điểm chi tiết (80 cho dòng Tác động 3 `GHI`, 30 cho dòng
  khác) và nâng hạng thô **chỉ** cho dòng Tác động 3 `GHI`.
- Case đã viết mà chưa chạy **vẫn tính là chưa test**.

**Dấu hiệu bão hoà** *(script tính, áp cho S1–S4)* — dấu hiệu có mặt ở gần mọi tính năng thì không
phân biệt được gì (vd. dự án mới: S2 và S4 đúng cho gần hết):

- Sổ có **N ≥ 5** dòng và một dấu hiệu có mặt ở **> 80%** số dòng ⇒ dấu hiệu đó **bão hoà**: **không**
  dùng để tính Hạng thô và Khả năng vỡ; **vẫn** cộng vào điểm chi tiết (cộng đều thì không đổi thứ tự).
- Script in dấu hiệu bão hoà vào mục *Tổng*. Ngưỡng nằm trong cấu hình của script.

### 2.3 Điểm chi tiết *(script tính)*

**Điểm chi tiết = Nền tác động + Bug + Bug nặng + S2 + S3 + S4.** Trọng số mặc định dưới đây; **nguồn
sự thật là cấu hình của script** (file cấu hình mô hình rủi ro của deployment, có `version`). Bảng này chỉ để
đọc và tính tay; đổi trọng số thì sửa cấu hình rồi chạy lại script, không chấm lại bằng tay.

| Thành phần | Mặc định | Đọc từ ô |
|---|---|---|
| Nền tác động: Tác động 3 `GHI` / 3 `ĐỌC` / 2 / 1 | **600 / 450 / 250 / 0** | `Tác động`, `Loại tác động` (Tác động 3 mà trống ⇒ coi là `GHI`) |
| Bug: mỗi bug trong cửa sổ, tối đa 30 bug | **10** | `Bug 12 tháng` — số mã (tách bằng dấu phẩy) hoặc con số đứng đầu ô; `—`/trống = 0 |
| Bug nặng: cộng thêm cho mỗi bug mức nặng nhất (mã có `*`), tối đa 5 bug | **30** | `Bug 12 tháng` — mã có `*` |
| S2 logic vừa đổi | **60** | `S2` có giá trị, không phải `—`, không bắt đầu bằng `chưa kiểm` |
| S3 bên thứ ba / đồng bộ bất đồng bộ | **40 / 25** | `S3` bắt đầu bằng `bên thứ ba:` / `đồng bộ:` |
| S4 chưa có kết quả test: dòng Tác động 3 `GHI` / dòng khác | **80 / 30** | `S4` có giá trị, không phải `—` |

Ví dụ đọc thang: tính năng phụ Tác động 2 gọi bên thứ ba, có S2 và 5 bug = 250 + 50 + 60 + 40 = 400 —
vẫn dưới mọi tính năng Tác động 3 `ĐỌC` (≥ 450). Tính năng `ĐỌC` vượt được một tính năng `GHI` chỉ khi
lịch sử lỗi dày (vd. 15 bug, 2 nặng nhất = 450 + 150 + 60 = 660 > 600 + 0).

Dấu hiệu bão hoà (2.2) **vẫn được cộng** vào điểm chi tiết: cộng đều cho gần mọi dòng thì không đổi thứ tự.

### 2.4 Thứ hạng, Hạng thô, Khả năng vỡ *(script tính)*

**`S1`** = `có` khi số bug ≥ 3 hoặc số bug mức nặng nhất ≥ 2; ngược lại `—`.

**`Thứ hạng`** = vị trí khi xếp **mọi dòng bảng *Sổ*** theo: điểm chi tiết giảm dần → số bug giảm dần →
số bug mức nặng nhất giảm dần → số trong mã `F-xx` tăng dần. 1 = rủi ro nhất. Thứ hạng cũng là **thứ tự
chạy và thứ tự bù case**.

**`Hạng thô`** — chỉ dùng dấu hiệu **không bão hoà**:

| Tác động | `RR1` khi | `RR2` khi | `RR3` khi | `RR4` khi |
|---|---|---|---|---|
| **3** | có ít nhất một trong: S1, S2, S3, hoặc (S4 **và** `GHI`) | không có tín hiệu nào *(sàn cứng)* | — | — |
| **2** | **không bao giờ** | có S1, S2 hoặc S3 | không có | — |
| **1** | — | — | có S1 hoặc S2 | không có |

**BẮT BUỘC — sàn cứng:** Tác động 3 không bao giờ dưới RR2. **Tác động 2 không bao giờ RR1.**

**`Khả năng vỡ`** = 1 + số dấu hiệu trong {S1, S2, S3} có mặt và không bão hoà, tối đa 3; **`Điểm`** =
Tác động × Khả năng vỡ. Hai cột này chỉ để người đọc tham khảo — **không quyết định hạng hay thứ tự**.

### 2.5 Trần phân bố ⇒ Hạng *(script tính)*

- **Trần RR1** = `max(3, ⌈0,3 × N⌉)`, N = số dòng bảng *Sổ* **không bị ghi đè**.
- Số dòng Hạng thô RR1 (không ghi đè) **không vượt** trần ⇒ `Hạng` = Hạng thô.
- **Vượt trần** ⇒ trong các dòng Hạng thô RR1, chỉ những dòng có `Thứ hạng` tốt nhất, đủ số trần, giữ
  `RR1`; còn lại `Hạng` = `RR2` và script thêm vào *Ghi chú* cụm `RR2 do trần phân bố — hạng thô RR1`
  (chạy lại thì cụm được gỡ/thêm cho khớp, không lặp).
- Trần chỉ hạ RR1 xuống RR2; không nâng dòng nào, không chạm RR2–RR4. Sàn cứng giữ nguyên.
- **Ghi đè của người duyệt**: *Ghi chú* chứa đúng cụm `ghi đè: RRx — <lý do>` ⇒ script đặt `Hạng` = RRx
  cho dòng đó, vẫn tính các cột khác, và **không** tính dòng đó vào N hay trần. Ghi đè do user/người
  duyệt quyết; Pam không tự ghi đè.
- Script ghi mục *Tổng*: N, trần, số dòng mỗi hạng, số dòng bị trần đẩy xuống, dấu hiệu bão hoà, ngày
  chạy, phiên bản trọng số.

Vì sao có trần: trong hệ thống chạm tiền ở khắp nơi, phần lớn tính năng có hạng thô RR1. Trần buộc sổ
trả lời câu "**nếu chỉ kịp làm sâu một phần ba, làm phần nào**" — và Thứ hạng trả lời bằng tác động trước.

### 2.6 Ví dụ chấm từng tính năng (miền giả, không xét bão hoà)

| Tính năng | Đầu vào | Điểm chi tiết | Hạng thô |
|---|---|---|---|
| Đổi điểm lấy voucher; voucher đẩy sang quầy bằng job | 3 · GHI · 4 bug · S3 `đồng bộ:` | 600 + 40 + 25 = **665** | RR1 (S1, S3) |
| Duyệt đơn nghỉ trừ quỹ phép, vừa sửa logic tuần trước | 3 · GHI · S2 | 600 + 60 = **660** | RR1 (S2) |
| Tạo đơn tại quầy, chưa từng test | 3 · GHI · S4 | 600 + 80 = **680** | RR1 (S4 và `GHI`) |
| Xem lịch sử điểm, đã test, chưa có bug | 3 · ĐỌC | **450** | RR2 *(sàn)* |
| Tra cứu tồn trên app và web, cùng gọi một API đồng bộ | 3 · ĐỌC · S3 **không** tính | **450** | RR2 *(sàn)* |
| Chọn chi nhánh trên bản đồ của bên thứ ba | 2 · S3 `bên thứ ba:` | 250 + 40 = **290** | RR2 — Tác động 2 không lên RR1 |
| Sửa thông tin hồ sơ nhân viên | 2 | **250** | RR3 |
| Tải ảnh hồ sơ qua dịch vụ lưu file nội bộ, gọi đồng bộ | 2 · S3 **không** tính | **250** | RR3 |
| Bộ lọc danh sách phiếu kho, chưa test | 1 · S4 | 0 + 30 = **30** | RR4 (S4 không nâng Tác động 1) |
| Đổi giao diện màu trang giới thiệu | 1 | **0** | RR4 |

### 2.7 Ví dụ trần phân bố — dự án giả 10 tính năng

N = 10, không dòng ghi đè ⇒ trần RR1 = max(3, ⌈3,0⌉) = **3**. Không dấu hiệu nào bão hoà (S1 4/10, S2 4/10,
S3 4/10, S4 1/10). Bảy dòng có Hạng thô RR1 ⇒ bốn dòng xuống RR2.

| Mã | Tính năng | Tác động · Loại | Bug (nặng) | S2 | S3 | S4 | Phép tính điểm chi tiết | Điểm chi tiết | Thứ hạng | Hạng thô | Hạng |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F-01 | Bán hàng tại quầy | 3 · GHI | 15 (2) | có | — | — | 600 + 150 + 60 + 60 | 870 | 1 | RR1 | **RR1** |
| F-02 | Thanh toán qua cổng | 3 · GHI | 4 (1) | — | bên thứ ba | — | 600 + 40 + 30 + 40 | 710 | 2 | RR1 | **RR1** |
| F-03 | Hoàn tiền khi huỷ đơn | 3 · GHI | 0 | — | — | có | 600 + 80 | 680 | 3 | RR1 | **RR1** |
| F-05 | Chốt ca và két | 3 · GHI | 1 (0) | có | — | — | 600 + 10 + 60 | 670 | 4 | RR1 | RR2 — trần |
| F-09 | Điều chỉnh tồn sau kiểm kê | 3 · GHI | 0 | có | — | — | 600 + 60 | 660 | 5 | RR1 | RR2 — trần |
| F-04 | Đổi điểm lấy voucher | 3 · GHI | 3 (0) | — | đồng bộ | — | 600 + 30 + 25 | 655 | 6 | RR1 | RR2 — trần |
| F-06 | Xem lịch sử điểm | 3 · ĐỌC | 3 (0) | — | — | — | 450 + 30 | 480 | 7 | RR1 | RR2 — trần |
| F-08 | Đẩy đơn sang phần mềm kế toán (chỉ để xem) | 2 · — | 0 | có | bên thứ ba | — | 250 + 60 + 40 | 350 | 8 | RR2 | RR2 |
| F-07 | Chọn chi nhánh qua bản đồ bên thứ ba | 2 · — | 2 (0) | — | bên thứ ba | — | 250 + 20 + 40 | 310 | 9 | RR2 | RR2 |
| F-10 | Đổi giao diện trang chủ | 1 · — | 0 | — | — | — | 0 | 0 | 10 | RR4 | RR4 |

Đọc ví dụ: mọi tính năng ghi tiền đứng trên mọi tính năng phụ, kể cả hai tính năng phụ có bên thứ ba
(F-07, F-08); hoàn tiền chưa test (F-03) giữ RR1 nhờ S4 nặng cho dòng `GHI`. Nếu người duyệt muốn đổi
điểm lấy voucher cũng sâu như thanh toán, họ ghi vào *Ghi chú* của F-04 `ghi đè: RR1 — luồng doanh thu
chính của đợt phát hành`; F-04 thành RR1 và ra khỏi N (N = 9, trần vẫn 3), F-01/F-02/F-03 giữ RR1.

### 2.8 Ví dụ dự án mới — hầu hết chưa test

Dự án giả 10 tính năng, chưa tính năng nào có kết quả test, code đang viết. S4 có ở 10/10 và S2 ở 9/10 ⇒
cả hai **bão hoà**: không dùng cho Hạng thô hay Khả năng vỡ, **vẫn cộng** vào điểm chi tiết. S3 có ở 3/10
⇒ tính bình thường. Trần RR1 = 3.

| Mã | Tính năng | Tác động · Loại | S2 | S3 | Phép tính điểm chi tiết | Điểm chi tiết | Thứ hạng | Hạng thô | Hạng |
|---|---|---|---|---|---|---|---|---|---|
| F-01 | Thanh toán qua cổng | 3 · GHI | có | bên thứ ba | 600 + 60 + 40 + 80 | 780 | 1 | RR1 | **RR1** |
| F-02 | Tích điểm sau đơn (job cộng điểm) | 3 · GHI | có | đồng bộ | 600 + 60 + 25 + 80 | 765 | 2 | RR1 | **RR1** |
| F-03 | Tạo đơn tại quầy | 3 · GHI | có | — | 600 + 60 + 80 | 740 | 3 | RR2 *(sàn)* | RR2 |
| F-04 | Phân quyền nhân viên | 3 · GHI | có | — | 600 + 60 + 80 | 740 | 4 | RR2 *(sàn)* | RR2 |
| F-05 | Xem số dư điểm | 3 · ĐỌC | có | — | 450 + 60 + 30 | 540 | 5 | RR2 *(sàn)* | RR2 |
| F-06 | Gửi thông báo khuyến mại qua nhà cung cấp | 2 · — | có | bên thứ ba | 250 + 60 + 40 + 30 | 380 | 6 | RR2 | RR2 |
| F-07 | Lịch làm việc nhân viên | 2 · — | có | — | 250 + 60 + 30 | 340 | 7 | RR3 | RR3 |
| F-08 | Báo cáo tình hình (chỉ xem) | 2 · — | — | — | 250 + 30 | 280 | 8 | RR3 | RR3 |
| F-09 | Bộ lọc danh sách sản phẩm | 1 · — | có | — | 0 + 60 + 30 | 90 | 9 | RR4 | RR4 |
| F-10 | Trang giới thiệu | 1 · — | có | — | 0 + 60 + 30 | 90 | 10 | RR4 | RR4 |

F-03/F-04 và F-09/F-10 hoà điểm, không có bug ⇒ phá hoà bằng mã. Kết quả: 2 RR1, 4 RR2, 2 RR3, 2 RR4. Thứ
tự chạy vẫn đặt bốn tính năng ghi giá trị lên đầu; hạng RR1 dành cho nơi thật sự có bên thứ ba hoặc đồng bộ
bất đồng bộ. Không có luật bão hoà thì S2 (và S4 với `GHI`) làm mọi dòng Tác động 3 ra RR1.

### 2.9 Yêu cầu chéo — không chấm như tính năng

Yêu cầu không thuộc một thực thể cụ thể — phi chức năng (`NFR-`), bảo mật thiết bị, hiệu năng, tương
thích, nhật ký kiểm toán chung — **không** là một dòng của bảng *Sổ*, **không** tính vào N, trần hay
bão hoà.

- Ghi ở bảng riêng **Yêu cầu chéo** của sổ, mã `YC-xx`, cột *Kiểm cùng* liệt kê các `F-xx` mà yêu cầu
  được kiểm cùng.
- Hạng áp dụng của một yêu cầu chéo = **hạng cao nhất** (cột `Hạng`) trong các tính năng nó được kiểm
  cùng. Không kiểm cùng tính năng nào ⇒ RR1 tới khi gán.
- Code không đọc bảng này để tra hạng tính năng.

## 3. Ai chấm, ai duyệt, code tra thế nào

| Việc | Ai | Ghi ở đâu |
|---|---|---|
| Đề xuất tính năng, Tác động, dấu hiệu, điểm, hạng | Pam (vai QC) | sổ rủi ro dự án; `Trạng thái` = `ĐỀ XUẤT` |
| Duyệt | user (một lần cho cả sổ khi lập; sau đó từng dòng đổi) | `Trạng thái` = `DUYỆT` + *Người duyệt* + *Ngày duyệt* |
| Tra hạng khi mở task | **code**, không phải model | đọc cột `Hạng` của sổ theo mã `F-xx` |

**BẮT BUỘC — luật tra hạng:**

1. **Code tra hạng từ sổ, chỉ đọc cột `Hạng`.** Model không tự khai hạng trong prompt, facts hay
   comment. Plan, bộ case và báo cáo **chép lại** hạng code tra được bằng đúng một dòng
   `Hạng RR: RR1 — nguồn: <thư mục dự án>/knowledge/risk-register.md F-01` (thiếu sổ thì
   `Hạng RR: RR1 — nguồn: chưa có trong sổ`).
2. Tính năng **chưa có trong sổ** ⇒ **RR1**.
3. *(Quy ước)* Dòng có `Trạng thái` = `ĐỀ XUẤT` (chưa duyệt) ⇒ **RR1**, bất kể ô `Hạng` ghi gì.
4. Task chạm nhiều tính năng ⇒ lấy **hạng cao nhất**.
5. Task không khai được nó chạm tính năng nào ⇒ RR1 (không đoán theo từ khoá để hạ hạng).

**Chấm lại** — dấu hiệu `S1`, `S2`, `S4` và trần đổi theo thời gian:

- Mỗi khi nhận một card mới của tính năng, Pam cập nhật **cột đầu vào** của dòng đó rồi **chạy lại
  script** cho cả sổ (`risk_rank.py <sổ>`; `--check` để chỉ so, `--explain F-xx` để xem phép tính).
- *(Quy ước)* So cột `Hạng` trước và sau khi chạy:
  - Hạng **tăng** ⇒ có hiệu lực ngay (nghiêm hơn); thêm dòng *Lịch sử đổi hạng*, **báo** trong thẻ kết quả.
  - Hạng **giảm** (kể cả do trần) ⇒ đặt `Trạng thái` = `ĐỀ XUẤT` (code tra ra RR1 cho tới khi duyệt),
    thêm dòng *Lịch sử đổi hạng* với cột *Duyệt* trống. Người duyệt đồng ý ⇒ `DUYỆT`; muốn giữ hạng cũ
    ⇒ ghi `ghi đè: RRx — <lý do>` vào *Ghi chú* rồi chạy lại script.
- Tác động và Loại tác động **không** tự đổi theo thời gian; đổi luôn cần duyệt.

**Chấm lại một sổ lập theo bản trước** (v1/v2):

1. **Cột**: bảng *Sổ* theo đúng tên và thứ tự cột của mẫu sổ rủi ro (script
   nhận cột theo tên, thiếu cột thì báo lỗi). Dòng NFR/bảo mật thiết bị/hiệu năng ở bảng *Yêu cầu chéo*.
2. **Đầu vào**: giữ Tác động; ghi `GHI`/`ĐỌC` cho mọi dòng Tác động 3 (lưỡng lự ⇒ `GHI`). Điền lại
   `Bug 12 tháng` (mã lỗi đã xác nhận mọi loại issue, theo ngày tạo, `*` cho mức nặng nhất), `S2` (chỉ
   commit đổi logic; card đã huỷ không đếm), `S3` (chỉ `bên thứ ba:`/`đồng bộ:`), `S4` (chưa có kết quả
   test **và** chưa có bug có bằng chứng). Mọi ô có nguồn.
3. **Chạy script**, rồi đọc mục *Tổng* (N, trần, số dòng mỗi hạng, dòng bị trần, dấu hiệu bão hoà) và
   `--top 10` xem thứ tự có hợp lý không. Không sửa tay cột do script tính.
4. **Duyệt**: áp luật tăng/giảm ở trên cho từng dòng so với bản cũ; dòng mới ⇒ `ĐỀ XUẤT`. Thứ tự sai
   rõ ràng ⇒ sửa đầu vào nếu đầu vào sai; nếu đầu vào đúng mà vẫn sai ⇒ đề xuất ghi đè cho người duyệt
   và báo điều phối (có thể trọng số cần chỉnh). Gom cả lượt vào "Cần bạn" **một lần**.

## 4. Độ sâu tối thiểu

Hai đơn vị khác nhau — **không trộn**.

### 4.1 Số điều kiện test trên mỗi rule/AC

Một **điều kiện test** = một case có **một mục đích chính** (một vùng EP, một giá trị biên, một tổ
hợp bảng quyết định, một chuyển trạng thái, một vai…). Hai case khác dữ liệu nhưng cùng mục đích là
**một** điều kiện.

| Hạng của tính năng chứa rule | Điều kiện tối thiểu / rule | Trong đó bắt buộc |
|---|---|---|
| RR1 | **≥ 6** | ≥1 dương, ≥1 âm, ≥1 biên nếu rule có ngưỡng, ≥1 thuộc chiều `ABUSE`/`CONC`/`STATE`/`ROLE` áp được |
| RR2 | **≥ 4** | ≥1 dương, ≥1 âm, ≥1 biên nếu rule có ngưỡng |
| RR3, RR4 | **≥ 2** | ≥1 dương, ≥1 âm — **đúng luật hiện có, không nới** |

- Rule không đủ điều kiện có nghĩa (vd. rule chỉ có một nhánh, không ngưỡng, không vai) ⇒ được thấp
  hơn sàn **chỉ khi** ghi một dòng `sàn không đạt: <lý do>` cạnh rule trong bảng truy vết. Không lý do
  ⇒ coi là thiếu.
- Sàn là **tối thiểu**, không phải chỉ tiêu. Đừng độn case cùng mục đích để đủ số.
- Rule chưa chốt vẫn tính: case `TENTATIVE` (theo đề xuất `DX`) được đếm vào số điều kiện; case
  `BLOCKED` thì không.
- *(Quy ước)* **Rule dùng chung**: dòng truy vết và sàn của rule nằm ở bảng của **tính năng chủ**; tính
  năng khác ghi một dòng với cột `Sàn` = `trích — <F-chủ>` và không đếm sàn lần nữa. Bốn dạng miễn/treo
  sàn hợp lệ ở cột `Sàn`: `trích — …`, `dưới sàn — <lý do>`, `sàn không đạt: <lý do>`, `chờ — <mã câu
  hỏi/xung đột>` (định nghĩa ở `label-taxonomy.md`, mục *Dạng ghi trong file*).
- *(Quy ước)* **Đơn vị đếm sàn**: một `AC-` và một `BR-` nói **cùng một nội dung** và đã được ánh xạ
  với nhau (bảng truy vết ghi `AC-3 ↔ BR-04`) ⇒ đếm sàn **một lần cho cả cặp**, case của hai mã gộp
  lại. Không ánh xạ ⇒ đếm riêng, và nghi ngờ trùng thì ghi câu hỏi `Q-` thay vì tự gộp.
- *(Quy ước)* **Case không truy vết về rule nào** (case biên, case khám phá, case danh mục kẻ gian
  không gắn rule) **không** tính vào sàn theo rule. Nó được tính vào độ phủ theo **chiều** của tính
  năng (ma trận 4.2). Đừng gán ngược một case vào rule chỉ để đủ sàn.
- Soát **bộ cũ** (thường truy vết 1 AC : 1 case): báo cáo nêu **riêng** hai con số — `số rule dưới
  sàn` (kèm tổng phần thiếu) và `số case chưa truy vết` — **không cộng lẫn**, không dùng số case chưa
  truy vết để bù cho rule dưới sàn.

### 4.2 Chiều test trên mỗi tính năng

| Hạng | Bắt buộc |
|---|---|
| RR1, RR2 | Xét **đủ 14 chiều** ([bảng chiều](label-taxonomy.md#họ-chiều-test)). Mỗi chiều kết thúc ở **≥1 case** hoặc một dòng `không áp dụng: <lý do đọc được>` |
| RR3, RR4 | Theo luật 8 kỹ thuật hiện có của skill thiết kế case (mỗi kỹ thuật áp dụng hoặc ghi lý do) |

- Chiều `ABUSE`, `INTEG`, `TIME`, `LEGACY` lấy tình huống từ
  [`abuse-and-failure-catalog.md`](abuse-and-failure-catalog.md), chọn theo
  thực thể tính năng chạm.
- Lý do "không áp dụng" phải **kiểm được**: `TIME không áp dụng: tính năng không có hạn, mốc giờ hay
  lịch` là được; `TIME không áp dụng: ít gặp` là **không** được.
- Mỗi case ghi chiều và tầng bằng đúng dạng `- Chiều: ABUSE` và `- Tầng: UI` (hoặc ô bảng chỉ chứa
  nhãn chiều / chỉ chứa tầng).

**Ma trận tính năng × chiều — hai dạng, cùng bố cục**: **mỗi dòng là một chiều** (ô đầu là đúng một
trong 14 nhãn viết hoa), **mỗi cột là một tính năng**. Ô trống không có lý do ⇒ bộ test chưa giao được.

| Dạng | Dùng khi | Ô chứa |
|---|---|---|
| **Ma trận THIẾT KẾ** | giao bộ case mới | mã case, hoặc `không áp dụng: <lý do>` |
| **Ma trận SOÁT** | soát bộ cũ, báo cáo độ phủ | **số case** của chiều đó; `0` = lỗ hổng; `n/a` = không áp dụng có lý do (lý do ghi dưới bảng) |

**Nhiều tính năng** (bảng ngang quá rộng, vd. > 8 tính năng) — chọn **một** trong hai cách, script đọc
được cả hai:

1. **Tách thành nhiều bảng ngang**, mỗi bảng ≤ 8 cột tính năng, cùng 14 dòng chiều, mỗi bảng có tiêu
   đề nhỏ nêu nhóm tính năng (vd. `#### Ma trận — F-01…F-08`).
2. **Bảng dọc**, mỗi dòng một cặp tính năng × chiều, đúng ba cột:

   | Mã tính năng | Chiều | Case / lý do |
   |---|---|---|
   | F-01 | HAPPY | TC-APP-DOIQUA-001 |
   | F-01 | ABUSE | TC-APP-DOIQUA-021 (AF-VI-01) |
   | F-02 | ABUSE | không áp dụng: màn chỉ đọc, không nhận tham số ngoài phiên |

   Ma trận SOÁT dạng dọc ghi số case ở cột cuối (`0`, `n/a: <lý do>`). Mỗi tính năng RR1/RR2 phải đủ
   14 dòng.

Ma trận THIẾT KẾ (rút gọn; bảng thật đủ 14 dòng):

| Chiều | F-01 Đổi điểm lấy voucher | F-02 Xem lịch sử điểm |
|---|---|---|
| HAPPY | TC-APP-DOIQUA-001 | TC-APP-LSDIEM-001 |
| ABUSE | TC-APP-DOIQUA-021 (AF-VI-01), TC-APP-DOIQUA-022 (AF-VC-03) | không áp dụng: màn chỉ đọc, không nhận tham số ngoài phiên |
| TIME | TC-APP-DOIQUA-030 (AF-VC-08) | TC-APP-LSDIEM-006 (lô điểm hết hạn hiển thị) |

Ma trận SOÁT (rút gọn):

| Chiều | F-01 Đổi điểm lấy voucher | F-02 Xem lịch sử điểm |
|---|---|---|
| HAPPY | 3 | 2 |
| ABUSE | 0 | n/a |
| TIME | 0 | 1 |

*n/a F-02 ABUSE: màn chỉ đọc, không nhận tham số ngoài phiên.*

### 4.3 Ước lượng số case cần bù *(quy ước)*

Dùng một công thức chung để mọi báo cáo soát bộ cũ ra cùng kiểu số. Chỉ tính trên tính năng **RR1/RR2**
(theo cột `Hạng`).

| Ký hiệu | Đếm gì |
|---|---|
| `Z` | số ô bằng `0` trong ma trận SOÁT (ô `n/a` không tính) |
| `T` | tổng phần thiếu theo rule: Σ (sàn của hạng − số điều kiện hiện có) trên mọi rule dưới sàn, trừ rule có `sàn không đạt: <lý do>` |
| `A` | số tình huống danh mục kẻ gian và sự cố đã xét là **áp dụng** cho tính năng mà chưa có case |

- **Cận dưới = max(T, Z, A)** — giả định mỗi case mới vừa lấp một chỗ thiếu theo rule vừa lấp một ô 0
  hoặc một tình huống danh mục.
- **Cận trên = T + Z + A** — giả định không case nào lấp hai chỗ.

Báo cáo ghi cả ba thành phần và hai cận, vd. `Cần bù: 140–310 case (T 140 · Z 96 · A 74)`. Con số thật
có sau khi thiết kế; không trình bày một số duy nhất như thể đã biết.

## 5. Quan hệ với các thang đang có

| Thang | Gán cho | Quan hệ với RR |
|---|---|---|
| `RR1`–`RR4` | tính năng | Nguồn gốc của các thang dưới. Luôn là giá trị cột `Hạng` (sau trần), không phải `Hạng thô` |
| `LIGHT` / `FULL` (code tính) | task | RR1, RR2 ⇒ `FULL`. RR3, RR4 ⇒ `LIGHT`, **trừ khi** code đã tính `FULL` vì lý do khác (vd. thực thể mang giá trị trong bản đồ dữ liệu) thì **giữ `FULL`**. Không bao giờ hạ `FULL` xuống `LIGHT` |
| fact `high_risk` | task | `high_risk = true` ⇔ task chạm ít nhất một tính năng **RR1** |
| `P1`–`P3` | từng case | Giữ nguyên định nghĩa của skill thiết kế case. Tính năng RR1/RR2 **phải có ≥1 case P1**. Không suy P từ RR một-đối-một: tính năng RR1 vẫn có case P3 (thông báo, hiển thị) |
| `DX` THẤP/VỪA/CAO | chỗ thiếu tài liệu | Không đổi. Là thang **"ai chốt"**, không phải rủi ro. Tính năng RR1 vẫn có thể có DX THẤP |
| `R1`–`R5` (loại rủi ro nghiệp vụ) | loại rủi ro | Là **danh mục** để tra Tác động (cột phải bảng 2.1), không phải hạng |

Thứ tự chạy khi không đủ thời gian: **RR1 trước**; trong cùng hạng theo **Thứ hạng** của sổ; trong
một tính năng thì **P1 trước**, rồi chiều `ABUSE`/`CONC`/`STATE`/`ROLE` trước `UX`. Cắt phạm vi luôn
cắt từ cuối Thứ hạng lên và **nói ra** phần đã cắt — không âm thầm làm nông.

## 6. Vùng hồi quy và trần

**Vùng** (`Z-xx`) = **một màn, một endpoint, hoặc một chuyển trạng thái** thuộc **cùng một tính
năng**; một vùng không thuộc hai tính năng. Nhưng **vùng hồi quy của một card** = vùng của tính năng của
card **cộng vùng của mọi tính năng khác tiêu thụ cùng thực thể / cấu hình / hàm** mà bản sửa đụng (theo
bảng nơi gọi và data-flow map). Bug của tính năng khác chỉ vào lượt hồi quy khi tính năng đó là bên tiêu
thụ **và** kịch bản bug đi qua phần đã sửa; chạm chung bảng dữ liệu mà kịch bản không đi qua phần đã sửa
thì không vào. Sổ vùng theo mẫu
mẫu sổ vùng hồi quy; nguyên tắc nền ở
[`hoi-quy-theo-vung-cham.md`](../../pam-qc-test-planning/references/regression-by-touched-area.md).

**BẮT BUỘC — khi đóng một card** chạm vùng nào:

1. Chạy lại **mọi test tự động** của bug **đã sửa** trong vùng đó. Không có trần.
2. Test **tay**: tối đa **10 bug đã sửa** mỗi lần đóng card. *(Quy ước chọn 10)* xếp theo:
   1. mức nặng **giảm dần**;
   2. ngày đóng **mới nhất trước**;
   3. ngày tạo **mới nhất trước**;
   4. mã bug.

   **Đóng hàng loạt**: vùng có **≥5 bug cùng một ngày đóng** ⇒ ngày đóng không còn nói gì; bỏ bước 2,
   xếp theo mức nặng rồi ngày tạo. Lấy 10 đầu — **ngoại lệ:** mỗi bên tiêu thụ (tính năng khác) có bug nằm trên đường code bản sửa được giữ một
   suất, bug nặng nhất của nó, trước khi xếp phần còn lại; số còn lại liệt kê `chưa chạy` kèm mã — không bỏ im.
3. Bug **huỷ chưa sửa** không vào lượt hồi quy (không có bản sửa để canh); bug **đang mở** liệt kê
   riêng để biết vùng còn lỗi đã biết. Trạng thái bug ghi ở sổ vùng.
4. Bug cũ không dựng lại được dữ liệu ⇒ ghi `N/A: <lý do>` (vd. `N/A: dữ liệu bị xoá khi làm sạch môi
   trường, không có API dựng lại`). **Không bịa kết quả.**
5. Kết quả hồi quy ghi vào comment kết quả của card đang đóng, mỗi bug một dòng: mã bug · vùng · tự
   động/tay · kết quả.
6. Bug đóng ở tính năng **RR1** phải để lại test tự động trong bộ hồi quy — chỉ áp cho dự án đã có
   guard host bị cấm đủ ba tầng ([`forbidden-host-network-guard.md`](../../pam-qc-execution/references/forbidden-host-network-guard.md)).
   Dự án chưa có guard ⇒ ghi `test tay, chờ guard`.

"Retest đúng phạm vi": card đang đóng kéo theo vùng của **tính năng nó chạm và của các bên tiêu thụ phần đã
sửa**. Không kéo bug của tính năng khác vào chỉ vì cùng màn hay cùng dự án.

## 7. Chế độ HOTFIX — hai pha (chốt 08/12/2026)

Bản sửa khẩn cần lên Production nhanh. Độ sâu theo hạng RR (mục 4) áp cho **cả hai pha cộng lại**, không áp hết
trước khi phát hành.

**Nhận diện:** card thuộc nhóm vận hành/hotfix của tracker, nhãn hoặc tiêu đề có `hotfix`, hoặc người duyệt nói
"hotfix". Mở task khai `--input hotfix_phase=A` (thêm `hotfix_critical=true` khi bug ở mức nặng nhất của tracker:
chặn bán hàng/vận hành, sai tiền, mất dữ liệu).

**Pha A — trước Production: chỉ trọng tâm.**
- Case = (a) đúng bước tái hiện của bug; (b) luồng chính đi qua chỗ sửa; (c) 1–2 nơi gọi trực tiếp của phần đã
  sửa (từ review nhánh); (d) bug cũ đã đóng trên cùng hàm/luồng. Mục tiêu ≤ 10 case.
- Bỏ khám phá rộng. Vòng soát case vẫn có nhưng **soát nhanh**: một người soát khác người viết, một câu hỏi
  "bộ trọng tâm có thiếu luồng chính hay nơi gọi trực tiếp nào không", trả lời trong một lượt.
- Hồi quy chỉ vùng chạm trực tiếp của phần đã sửa.
- Bug mức nặng nhất ⇒ **bắt buộc chạy tay trên giao diện** luồng chính (≥ 1 case `PASS@UI`), không chỉ API.
- PASS pha A phải trỏ tới việc theo dõi pha B (`hotfix_followup`: mã card/sub-task hoặc dòng tiến độ) — cổng
  `hotfix` từ chối nếu thiếu.

**Pha B — sau khi lên Production: mở rộng.**
- Mở task mới `hotfix_phase=B`: case biên, vai khác, dữ liệu ít gặp, hồi quy đủ vùng theo mục 6, vòng soát đầy đủ
  theo hạng RR.
- Lỗi tìm thấy ở pha B ⇒ bug mới liên kết card hotfix; không mở lại card đã phát hành.

## Checklist

**Khi lập hoặc chấm lại sổ:**

- [ ] Mỗi tính năng có `F-xx`, Tác động, và Loại tác động nếu Tác động = 3.
- [ ] S1 đếm theo ngày tạo, đã loại bug huỷ không xác nhận; bug gán bằng từ khoá chưa đọc không đếm.
- [ ] S3 chỉ khi có `bên thứ ba:` hoặc `đồng bộ:`; không tính vì hai ứng dụng cùng đọc một API, hai màn của cùng ứng dụng web, hay dịch vụ nội bộ gọi đồng bộ.
- [ ] S1 đếm lỗi đã xác nhận mọi loại issue; task nhận diện bằng tiêu đề có ghi chú.
- [ ] S2 chỉ đếm commit đổi logic của tính năng; commit cắt ngang (> 5 tính năng) ghi chú, không đếm.
- [ ] S4 chỉ khi chưa có kết quả test có bằng chứng và chưa có bug có bằng chứng (bug mở hay đã sửa đều tính là đã có kết quả).
- [ ] `Bug 12 tháng` có `*` cho mức nặng nhất của tracker; S2 không đếm card đã huỷ.
- [ ] Yêu cầu chéo (NFR, bảo mật thiết bị, hiệu năng) nằm ở bảng *Yêu cầu chéo*, không ở *Sổ*.
- [ ] Cột đầu vào đủ và có nguồn; đã chạy `risk_rank.py`, `--check` sạch; không sửa tay cột do script tính.
- [ ] Dòng hạ hạng ⇒ `ĐỀ XUẤT` + lịch sử + gom vào "Cần bạn"; ghi đè chỉ bằng `ghi đè: RRx — <lý do>`.

**Khi mở task:**

- [ ] Task chạm tính năng nào (mã `F-xx`)? Có trong sổ và đã `DUYỆT` chưa? Không ⇒ RR1.
- [ ] Hạng do code tra từ cột `Hạng`, chép lại bằng dòng `Hạng RR: … — nguồn: …`.
- [ ] Đếm lại dấu hiệu của tính năng; hạng tăng ⇒ ghi sổ và báo.
- [ ] Độ sâu: số điều kiện/rule đạt sàn theo hạng; RR1/RR2 đủ 14 chiều hoặc lý do.
- [ ] RR1/RR2 có ≥1 case P1.
- [ ] Liệt kê vùng `Z-xx` sẽ chạy hồi quy khi đóng card, và bug nào sẽ ghi `chưa chạy`.
