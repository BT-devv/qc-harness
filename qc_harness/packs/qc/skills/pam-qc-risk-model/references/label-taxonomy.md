# Hệ nhãn — một nguồn định nghĩa

> **Một nhãn, một nghĩa.** Mọi skill, mẫu, script và báo cáo dùng nhãn theo đúng file này. Skill
> khác được **trỏ** về đây, không định nghĩa lại. Thấy hai nơi định nghĩa khác nhau ⇒ file này thắng,
> và nơi kia phải sửa.
>
> Cách chấm hạng rủi ro và độ sâu: [`risk-and-depth-model.md`](risk-and-depth-model.md).

Ngày ban hành: CHƯA BAN HÀNH

## Cách đọc file này (cho người và cho script)

- Mỗi **họ nhãn** là một mục cấp 3 dạng `### Họ: <tên>`. Dòng ngay dưới tiêu đề có `Mã họ: `<mã>``
  và `Hiệu lực: <mốc>`.
- **Bảng đầu tiên** sau tiêu đề họ là danh sách giá trị hợp lệ. Cột đầu tiên luôn là `Nhãn`; giá trị
  nằm trong dấu backtick. Script kiểm nhãn đọc **đúng cột đó**, bỏ qua mọi bảng khác.
- Với họ **tiền tố mã** (vd. `E-`, `TC-`), cột `Mẫu` là biểu thức chính quy mà mã đầy đủ phải khớp.
- Mục không bắt đầu bằng `### Họ:` (bảng ánh xạ, hiệu lực…) là giải thích, script không đọc làm danh
  sách giá trị.
- Họ có `Hiệu lực: đang dùng` là nhãn đã có trước file này; họ khác có hiệu lực theo mốc ghi ở dòng
  đó (cho tới khi có *Ngày ban hành* thì mọi họ chỉ cảnh báo — mục *Hiệu lực*).

## Dạng ghi trong file (để script đọc được)

| Ở đâu | Dạng | Ví dụ |
|---|---|---|
| Plan, bộ case, báo cáo — hạng của tính năng | một dòng `Hạng RR: <RRx> — nguồn: <sổ + mã F-xx>` | `Hạng RR: RR1 — nguồn: <thư mục dự án>/knowledge/risk-register.md F-01` |
| Trong một case — chiều | `- Chiều: <NHÃN>` hoặc ô bảng chỉ chứa nhãn chiều | `- Chiều: ABUSE` |
| Trong một case — tầng | `- Tầng: <TẦNG>` hoặc ô bảng chỉ chứa tầng | `- Tầng: UI` |
| Kết quả theo tầng | `PASS@<TẦNG>` / `FAIL@<TẦNG>`, không dấu cách | `PASS@ANDROID` |
| Ma trận tính năng × chiều | **dòng = chiều** (ô đầu là một trong 14 nhãn viết hoa), **cột = tính năng**. Ma trận THIẾT KẾ: ô = mã case / `không áp dụng: <lý do>`. Ma trận SOÁT: ô = số case, `0` = lỗ hổng, `n/a` = không áp dụng có lý do | xem `risk-and-depth-model.md` mục 4.2 |
| Lý do bị chặn | `BLOCKED:<LÝ DO>` | `BLOCKED:ACCOUNT` |
| Ghi đè hạng của người duyệt (cột *Ghi chú* sổ rủi ro) | `ghi đè: RRx — <lý do>` | `ghi đè: RR1 — luồng doanh thu chính của đợt phát hành` |
| Ghi chú trần do script thêm | `RR2 do trần phân bố — hạng thô RR1` | — |
| Trích tình huống danh mục | mã case + `(AF-xx-nn)` | `TC-APP-DOIQUA-021 (AF-VI-01)` |
| Bảng truy vết — cột `Sàn` (miễn hoặc treo sàn theo rule) | một trong bốn dạng: `trích — <thuộc tính năng/nguồn nào>` · `dưới sàn — <lý do>` · `sàn không đạt: <lý do>` · `chờ — <mã câu hỏi/xung đột>`; ô trống = rule phải đạt sàn | `trích — F-01 (tính năng chủ ghi điểm)` · `chờ — Q-07` |
| Rule dùng chung nhiều tính năng | dòng truy vết đặt ở bảng của **tính năng chủ** (tính năng ghi dữ liệu theo rule đó); tính năng khác ghi dòng với cột `Sàn` = `trích — <F-chủ>` | `BR-04` ở bảng F-01; bảng F-06 ghi `trích — F-01` |
| Cả nhóm danh mục không áp dụng | `AF-<nhóm>-*: không áp dụng — <lý do>, nguồn <…>` | `AF-GT-*: không áp dụng — không có chương trình giới thiệu, nguồn kiểm kê tính năng` |
| Lỗi nhận diện bằng tiêu đề (không phải loại Bug) | mã issue + `(tiêu đề)` trong sổ rủi ro; `(nhận diện bằng tiêu đề)` trong sổ vùng | `TASK-D (tiêu đề)` |
- Cột **Ai gán** dùng tên vai: `test-designer` (người viết case), `reviewer` (người soát độc lập),
  `executor` (người chạy: `ui-executor`, `regression-runner`, `mobile-tester`…), `abuse-tester`,
  `exploratory-tester`, `business-analyst`, `Pam` (bất kỳ vai nào của Pam), `user`, `code` (do
  script/cổng tính, không ai khai tay).

## Hiệu lực

| Loại file | Script kiểm nhãn làm gì |
|---|---|
| **File cũ** — tạo trước *Ngày ban hành* | Chỉ **cảnh báo**. Không từ chối, không bắt sửa hàng loạt |
| **File mới** — tạo từ *Ngày ban hành* trở đi | **Từ chối** nhãn ngoài danh sách, nhãn sai mẫu, thiếu nhãn bắt buộc |
| Họ nhãn có `Hiệu lực` là một mốc chưa tới | Chỉ cảnh báo, kể cả với file mới |

*(Quy ước)* Ngày tạo của một file = ngày của **commit đầu tiên** chứa file; file chưa commit thì lấy
dòng `Ngày tạo:` ở đầu file; không xác định được ⇒ coi là **file cũ** (chỉ cảnh báo).
*Ngày ban hành* do user đặt khi duyệt; tới lúc đó **mọi** họ chỉ cảnh báo.

Mã test case cũ **không đổi**. Đưa nhãn lên tracker hay không do user quyết.

## Ghi nhãn lên tracker dùng wiki markup

Nhiều tracker render comment và mô tả bằng **wiki markup**, không phải Markdown. Ở đó `[…]` là cú pháp
**link** (và trong `{{…}}` thì thành khối lỗi), `{…}` trần là **macro** (phá luôn định dạng phía sau). Nhãn
nguồn dạng ngoặc vuông chỉ dùng trong file của workspace; **khi đưa lên tracker thì viết thành chữ**:

| Trong file | Trên tracker (wiki) |
|---|---|
| `[confirmed CF-03]` · `[confirmed DEC-11]` | `đã xác nhận (CF-03)` · `theo quyết định đã duyệt (DEC-11)` |
| `[doc] FRS v1.2 BR-04` | `theo tài liệu FRS v1.2, BR-04` |
| `[observed EV-07]` | `quan sát trên môi trường test (EV-07)` |
| `[code] tinh_diem() @a1b2c3d` | `nghi ngờ khi đọc code tại tinh_diem @a1b2c3d` — chưa tái hiện thì không đưa lên |
| `[bugfix BUG-A]` | `theo bug đã sửa BUG-A` |
| `[derived từ BR-04: …]` | `suy ra từ BR-04: …` |
| `[assumed] DX-02` | `giả định theo đề xuất DX-02` — case mang `TENTATIVE` |

- Nhãn không ngoặc giữ nguyên: `PASS@UI`, `FAIL@API`, `TENTATIVE`, `BLOCKED:BA`, `RR1`, `P1`, mã `TC-`/`DX-`/`Q-`.
- `BLOCKED` trên tracker ghi thêm **chờ ai, chờ gì**: `BLOCKED (chờ dev trả lời câu 2)`.
- Tham số đường dẫn viết `:id`, không `{id}`; mảng không đặt trong `{{…}}`.
- Cách viết cụ thể của tracker công ty (tool nào lưu nguyên văn) nằm ở tài liệu tích hợp tracker của tổ chức.

---

## A. Nhãn của bằng chứng và kết luận

### Họ: Nguồn oracle

Mã họ: `oracle-source` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `[confirmed]` | Người có thẩm quyền (BA/PO/dev chủ rule) đã xác nhận, truy được nơi xác nhận | Có mã `CF-xx` ghi ai và ở đâu; **hoặc** dạng viết tắt `[confirmed DEC-xx]` khi sổ quyết định ghi `DEC-xx` là `APPROVED` và có người quyết | Pam, sau khi có xác nhận | `[confirmed CF-03]` hạn voucher tính tới 23:59 ngày cuối · `[confirmed DEC-011]` | `[doc]` — tài liệu không phải lời xác nhận; lời nhắn chat chưa có người có quyền chốt **không** là `[confirmed]`; `DEC-xx` còn `PROPOSED` (hoặc `REJECTED`/`SUPERSEDED`) **không** dùng được |
| `[doc]` | Từ tài liệu đặc tả. **Dùng làm expected chỉ khi** tài liệu có phê duyệt đúng phạm vi | Trích được tài liệu + phiên bản | test-designer | `[doc] FRS v1.2 BR-04` | `[doc]` không phê duyệt / không rõ hiệu lực ⇒ chỉ là suy luận, không làm expected |
| `[observed]` | Quan sát thật trên môi trường test, có bằng chứng | Có mã `EV-xx` + phạm vi đã đo | executor, exploratory-tester | `[observed EV-07]` huỷ đơn không hoàn điểm (đo ở API huỷ, đơn tại quầy) | Hành vi **đúng**. Quan sát trả lời "đang làm gì", không trả lời "phải làm gì" |
| `[code]` | Đọc từ source, có thể cũ | Trích file:hàm @sha | test-designer, reviewer | `[code] tinh_diem() @a1b2c3d` | `[observed]` — code chưa chạy không phải quan sát |
| `[bugfix]` | Kết quả mong muốn ghi trong một bug **đã sửa và retest PASS**. Dạng đầy đủ `[bugfix <mã bug>]` | Dự án thiếu tài liệu, case hồi quy cho đúng hành vi bug đó mô tả. Bug còn mở, bị bác, huỷ không sửa ⇒ **không** dùng | test-designer | `[bugfix BUG-A]` bấm đổi hai lần chỉ trừ điểm một lần | `[doc]` — chỉ phủ **đúng** hành vi bug mô tả, không suy rộng sang luật khác; `[observed]` lúc retest — oracle là kết quả mong muốn đã được sửa theo, không phải cái thấy được |
| `[derived]` | Suy ra bằng phép tính hoặc lô-gic từ một nguồn `[doc]`/`[confirmed]` có trích dẫn. Dạng đầy đủ `[derived từ <mã nguồn>: <phép suy>]` | Expected là hệ quả trực tiếp của rule đã có nguồn (vd. biên, tổng, phần còn lại) | test-designer | `[derived từ BR-04: hạn 30 ngày ⇒ ngày 31 hết hạn]` | `[assumed]` — thiếu mã nguồn gốc hoặc thiếu phép suy ⇒ coi là `[assumed]`, case phải `TENTATIVE`. Viết `[Derived]` hoa hay thường đều là nhãn này |
| `[assumed]` | Suy đoán chưa kiểm, hoặc rule do Pam viết ở vai BA chưa được duyệt | Mọi chỗ chưa có nguồn khác; mọi `DX` chưa duyệt | Pam | `[assumed] DX-02` | Bị để im — `[assumed]` phải đi kèm một câu hỏi hoặc một case kiểm chứng |

Được làm expected để kết luận bug: `[confirmed]` (gồm `[confirmed DEC-xx]` đã `APPROVED`), `[doc]` có phê
duyệt, `[bugfix <mã>]` (chỉ cho đúng hành vi bug đó), `[derived từ …: …]` (đủ nguồn và phép suy).
**Thứ bậc khi mâu thuẫn:** `[doc]`/`[confirmed]` thắng `[bugfix]` và `[derived]` — nhưng mâu thuẫn vẫn
phải ghi ra (mục Mâu thuẫn / `CONFLICT`), không tự chọn rồi im lặng. Nhãn dùng được mà
không assert **cũng là** thiếu sót.

### Họ: Trạng thái case

Mã họ: `case-status` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `NOT_RUN` | Đã thiết kế, chưa chạy | Mặc định khi viết case | test-designer | case mới trong bộ | `BLOCKED` — chưa chạy vì chưa tới lượt khác với chưa chạy vì bị chặn |
| `PASS` | Chạy, đúng expected, có bằng chứng | Sau khi chạy | executor | ảnh + response khớp | `PASS@<tầng>` — trạng thái case chung; khi case khai tầng thì ghi kèm tầng |
| `FAIL` | Chạy, lệch expected có thẩm quyền | Expected đứng trên `[confirmed]`/`[doc]` duyệt | executor | số dư trừ hai lần | Lệch đề xuất `DX` — đó là "cần xác nhận nghiệp vụ", không phải `FAIL` |
| `BLOCKED` | Không chạy được vì một chặn cụ thể | Luôn kèm lý do họ *Lý do bị chặn* | executor, test-designer | `BLOCKED:ACCOUNT` thiếu vai kế toán | `NOT_RUN`; `INFRA_ERROR` |
| `INCONCLUSIVE` | Đã chạy nhưng bằng chứng không đủ để kết luận | Kết quả mâu thuẫn, không có đối chứng dương | executor | nhật ký thay đổi trả rỗng, không có đối tượng đối chứng để biết API có hoạt động | `FAIL` — thiếu đối chứng thì chưa phải FAIL |
| `NOT_APPLICABLE` | Case không áp cho build/cấu hình này | Tính năng tắt ở cấu hình đang test, có nguồn | executor | kênh chưa bật trong đợt phát hành này | `OUT:` trong bảng phần tử quan sát (ngoài phạm vi task) |
| `INFRA_ERROR` | Môi trường/công cụ hỏng giữa lúc chạy | Lỗi không thuộc hệ thống đang test | executor | trình duyệt sập, mất mạng máy chạy | `BLOCKED:ENV` — chặn trước khi chạy; `INFRA_ERROR` là hỏng trong lúc chạy |
| `TENTATIVE` | Expected theo đề xuất `DX` chưa duyệt | Oracle là `[assumed] DX-xx` | test-designer | TC-14 theo DX-02 | `BLOCKED` — `TENTATIVE` vẫn chạy được |
| `STALE` | Case viết cho hành vi đã đổi, chờ cập nhật | Requirement đổi (`CR-`) hoặc quan sát cũ hơn build | tc-maintainer, Pam | case cũ trước CR-05 | `FAIL` — case lỗi thời không chứng minh hệ thống sai |

### Họ: Lý do bị chặn

Mã họ: `blocked-reason` · Hiệu lực: đợt 0

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `BLOCKED:DATA` | Thiếu dữ liệu test và chưa dựng được | Cần khách/đơn/voucher ở trạng thái chưa có | executor | cần đơn đã giao quá 7 ngày | `:TIME` — dữ liệu dựng được nhưng phải chờ thời gian |
| `BLOCKED:ACCOUNT` | Thiếu tài khoản cho vai cần | Kho tài khoản không có vai đó | executor | thiếu vai quản lý chi nhánh | `:PERMISSION` — có tài khoản nhưng thiếu quyền |
| `BLOCKED:ENV` | Môi trường test không dùng được | Sập, chưa deploy, sai cấu hình, chưa có môi trường | executor | môi trường test trả 502 cả buổi | `INFRA_ERROR` (hỏng trong lúc chạy); `:DEV-BUG` |
| `BLOCKED:PERMISSION` | Có tài khoản nhưng hệ thống hoặc công cụ không cho quyền làm bước cần | Bị chặn quyền ở hệ thống test, sandbox, hook, luật hỏi quyền | executor | sandbox chặn host test chưa khai | `:ACCOUNT` |
| `BLOCKED:BA` | Chờ câu trả lời nghiệp vụ, không lập nổi đề xuất | Câu hỏi `Q-`/`GAP` chặn đúng case này | test-designer | chưa biết hoàn điểm khi huỷ một phần | `TENTATIVE` — có đề xuất thì không `BLOCKED` |
| `BLOCKED:DEV-BUG` | Bug khác chặn đường tới bước cần kiểm | Bug đã log chặn luồng trước đó | executor | không tạo được đơn nên không test được huỷ | `FAIL` — case bị chặn không tự FAIL |
| `BLOCKED:DEV-CONFIRM` | Chờ dev xác nhận hành vi là cố ý hay lỗi | Hành vi lạ nhưng không có nguồn đã duyệt nói sai, hoặc code có dấu hiệu cố ý | Pam | nhánh code riêng bỏ qua giảm giá cho đơn nội bộ | `BLOCKED:BA` — câu cho BA/PO về nghiệp vụ; `FAIL` — chưa có nguồn thì không FAIL |
| `BLOCKED:TIME` | Phải chờ mốc thời gian không chỉnh được | Hết hạn, chu kỳ, cooldown không có cách chỉnh giờ | executor | cooldown 30 ngày | `:DATA` |
| `BLOCKED:TOOL` | Thiếu công cụ hoặc đường chạy cho tầng cần | Chưa có máy ảo, chưa có bản build, công cụ chưa cài | executor, mobile-tester | chưa có bản build Android | Giới hạn **đã khai** ⇒ không BLOCKED mà PASS kèm dòng giới hạn (họ *Kết quả card*) |

### Họ: Loại phát hiện

Mã họ: `finding-class` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `BUG` | Lệch nguồn có thẩm quyền, đã tái hiện có bằng chứng | Expected `[confirmed]`/`[doc]` duyệt + tái hiện | executor, bug-verifier | điểm trừ hai lần khi bấm đổi hai lần | `GAP` — không nguồn nào nói thì chưa phải bug; giả thuyết từ đọc code chưa phải bug |
| `CONFLICT` | ≥2 nguồn mâu thuẫn nhau | Hai tài liệu, hoặc tài liệu và quan sát, nói khác | Pam | FRS nói 30 ngày, màn hình ghi 60 ngày | `BUG` — chưa biết bên nào đúng thì là câu hỏi |
| `GAP` | Không nguồn nào nói, hoặc đọc được nhiều cách | Chỗ thiếu tài liệu | Pam | huỷ một phần đơn có hoàn voucher không | `DX` — `GAP` là chỗ thiếu; `DX` là đề xuất lấp nó |
| `UX` | Đúng logic nhưng khó dùng | Kèm ảnh + mức `CAO`/`TRUNG`/`THAP` | executor | nút xác nhận nằm sát nút huỷ | `BUG` — không log bug cho `UX` |

### Họ: Nguyên nhân gốc

Mã họ: `root-cause` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `RC-1` | Code đè: thay đổi sau ghi đè bản sửa trước | Truy được commit đè lên dòng đã sửa | Pam | merge làm mất dòng gán cờ | `RC-2` — đè là mất bản sửa; hồi quy là card khác làm vỡ chỗ khác |
| `RC-2` | Hồi quy do card khác | Card khác sửa cùng vùng sau ngày PASS | Pam | card đổi luồng lưu làm vỡ chuyển trạng thái | `RC-4` — RC-2 nói ai làm vỡ; RC-4 nói vì sao không ai bắt |
| `RC-3` | Test thiếu: bộ case không có case bắt lỗi này | Lỗi nằm ở chiều/điều kiện chưa có case | Pam | không có case huỷ một phần | `RC-4` |
| `RC-4` | Thiếu hồi quy: có case/test nhưng không chạy lại khi vùng bị sửa | Có test cũ, không chạy ở lần đóng card sau | Pam | bug cũ tái phát, test của nó không chạy | `RC-3` |
| `RC-5` | Bản sửa chưa lên môi trường | Commit sửa chưa vào nhánh môi trường test | Pam | retest khi build cũ còn chạy | `RC-7` |
| `RC-6` | Requirement đổi hoặc sai | Rule thay đổi/mâu thuẫn là gốc | Pam | hai bản đặc tả nói khác nhau | `CONFLICT` — RC-6 là nguyên nhân của bug đã có; CONFLICT là phát hiện chưa thành bug |
| `RC-7` | Dữ liệu hoặc môi trường | Dữ liệu bẩn, cấu hình sai, môi trường bị xoá | Pam | dữ liệu test bị làm sạch giữa chừng | `RC-5` |

Commit gốc không mang mã ticket ⇒ ghi "nghi ngờ", hỏi dev trước khi khẳng định. Không truy được ⇒
ghi lý do, không đoán.

### Họ: Pattern sót case

Mã họ: `miss-pattern` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `DIEM_TIEU_THU` | Thiếu case ở một điểm tiêu thụ khác của cùng dữ liệu | Chỉ kiểm màn đang sửa | Pam (postmortem) | báo cáo cuối ngày lệch sau khi sửa đơn | `THAO_TAC` |
| `THAO_TAC` | Thiếu một thao tác trên cùng dữ liệu | Thiếu sửa/tách/gộp/huỷ một phần/hoàn | Pam | không test tách đơn | `DIEM_TIEU_THU` |
| `INVARIANT` | Sai luật bảo toàn mà không case nào kiểm bằng số | Có invariant, không assert | Pam | tổng hoàn vượt tổng đã dùng | `BIEN` |
| `PHAM_VI_QUAN_SAT` | Kết luận từ một endpoint/kênh rồi áp cho cả thực thể | Quan sát hẹp viết thành luật | Pam | đo ở API quản trị, kết luận cho cả app | — |
| `BIEN` | Thiếu biên | Số lẻ, 0, âm, min−1/max+1 | Pam | không test số lượng 0 | `INVARIANT` |
| `TRANG_THAI` | Thiếu chuyển trạng thái hoặc chuyển bị cấm | — | Pam | không test huỷ đơn đã giao | `QUYEN` |
| `QUYEN` | Thiếu vai/phạm vi hoặc vai thấp gọi thẳng API | — | Pam | nhân viên gọi API duyệt | `TRANG_THAI` |
| `DU_LIEU_CU` | Không hỏi bản ghi cũ có tự đúng lại sau fix không | — | Pam | đơn cũ vẫn sai số dư sau fix | `LEGACY` (chiều test) — pattern là lỗi quy trình, chiều là nơi sinh case |

### Họ: Nguồn phát hiện

Mã họ: `found-by` · Hiệu lực: đợt 0

Mỗi bug hoặc mỗi lần user phải nhắc ghi đúng **một** nguồn — nguồn **đầu tiên** làm lộ ra vấn đề.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `SUITE` | Case đã thiết kế trong bộ test bắt được | Case có sẵn trước khi chạy FAIL | Pam | TC-08 FAIL | `AUTO` — `SUITE` là chạy theo bộ case của task; `AUTO` là smoke/hồi quy tự động định kỳ |
| `EXPLORE` | Phiên khám phá có charter bắt được | Phát hiện trong ghi chú khám phá | exploratory-tester | thấy nút huỷ ở trạng thái lạ | `SUITE` |
| `AUTO` | Smoke hoặc hồi quy tự động chạy định kỳ / theo commit | Bộ tự động FAIL ngoài task thiết kế | regression-runner | hồi quy sáng nay đỏ | `SUITE` |
| `USER-NUDGE` | User phải nhắc thì Pam mới thấy | User chỉ ra case/lỗi Pam bỏ sót | Pam (ghi trung thực) | "sao không thử huỷ một phần?" | `DEV-BA` — người nhắc là user |
| `DEV-BA` | Dev hoặc BA báo | Dev/BA nêu trong comment, chat | Pam | dev báo đã thấy lỗi khi sửa | `CUSTOMER` |
| `CUSTOMER` | Khách hoặc người dùng thật báo | Đi qua User Report đã xác nhận | Pam | khách báo mất điểm | `DEV-BA` |

Đọc code chỉ cho giả thuyết ⇒ **không** phải nguồn phát hiện; nguồn là bước tái hiện được.

### Họ: Mức đề xuất DX

Mã họ: `dx-level` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `THẤP` | Validation, thông báo, định dạng; sai thấy ngay, sửa rẻ | Pam tự chốt, liệt kê "Pam tự chốt" | test-designer | thông báo khi lý do rỗng | Rủi ro thấp — DX là thang "ai chốt", không phải RR |
| `VỪA` | Nghiệp vụ chính, không chạm giá trị | Gom một lượt hỏi | test-designer | thứ tự sắp xếp mặc định của lịch | — |
| `CAO` | Chạm thực thể mang giá trị hoặc dữ liệu không hồi được | Cần người duyệt | test-designer | huỷ đơn đã duyệt có hoàn số dư | `RR1` |

### Họ: Trạng thái đề xuất DX

Mã họ: `dx-status` · Hiệu lực: đang dùng *(quy ước đặt tên cho hai trạng thái skill mô tả bằng lời)*

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `CHỜ DUYỆT` | Đề xuất đã lập, chưa ai chốt | Khi lập DX | test-designer | DX-02 | — |
| `ĐÃ DUYỆT` | Người có quyền chốt; có `CF-xx` | Sau xác nhận | Pam | DX-02 → CF-05 | `APPROVED` của yêu cầu BA |
| `BỊ BÁC` | Bị bác hoặc có nguồn mới nói khác | Sửa cả cụm case mang mã DX đó | Pam | DX-03 bị bác | — |

### Họ: Trạng thái mâu thuẫn

Mã họ: `conflict-status` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `ứng viên bug` | Một bên là nguồn có thẩm quyền, bên kia là quan sát lệch | Mục Mâu thuẫn của bản đồ dữ liệu | Pam | doc 30 ngày, observed 60 ngày | `BUG` — chưa tái hiện theo quy trình bug |
| `cần BA chốt` | Hai nguồn ngang thẩm quyền, hoặc không nguồn nào có thẩm quyền | — | Pam | hai bản FRS nói khác | `GAP` |

---

## B. Nhãn của rủi ro và độ phủ

### Họ: Mức rủi ro

Mã họ: `risk-tier` · Hiệu lực: khi mô hình rủi ro xong

Gán cho **tính năng**, không cho case. Cách chấm: [`risk-and-depth-model.md`](risk-and-depth-model.md).

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `RR1` | Giá trị cột `Hạng` (script tính): Tác động 3 có ít nhất một tín hiệu không bão hoà (S1, S2, S3, hoặc S4 với `GHI`) và nằm **trong trần phân bố**, hoặc `ghi đè: RR1 — …`; khi tra: tính năng chưa có trong sổ hoặc dòng `ĐỀ XUẤT` | Tra sổ | code (tra sổ); Pam đề xuất, user duyệt | đổi điểm lấy voucher | `P1` (ưu tiên case), `R1` (loại rủi ro tiền) |
| `RR2` | Tác động 3 không có tín hiệu (sàn cứng); Tác động 2 có S1/S2/S3; hoặc Hạng thô RR1 bị trần hạ xuống | Tra sổ | như trên | xem lịch sử điểm | `P2` |
| `RR3` | Tác động 2 không có S1/S2/S3; hoặc Tác động 1 có S1/S2 | Tra sổ | như trên | sửa hồ sơ nhân viên | `R3` |
| `RR4` | Tác động 1 không có S1/S2 | Tra sổ | như trên | đổi màu trang giới thiệu | — |

### Họ: Trạng thái dòng sổ rủi ro

Mã họ: `risk-row-status` · Hiệu lực: khi mô hình rủi ro xong

Ô `Trạng thái` của bảng *Sổ* trong `risk-register.md`; code đọc cùng ô `Hạng`.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `ĐỀ XUẤT` | Pam đã chấm, user chưa duyệt — **code coi là RR1** | Khi lập dòng | Pam | F-03 mới chấm RR3 | `PROPOSED` (quyết định PO) — cùng ý, khác họ |
| `DUYỆT` | User đã duyệt; có *Người duyệt* + *Ngày duyệt* | Sau khi user duyệt | user; Pam ghi lại | F-01 RR1 | `APPROVED` (yêu cầu BA) |

### Họ: Dấu hiệu khả năng vỡ

Mã họ: `fragility-signal` · Hiệu lực: khi mô hình rủi ro xong

Người chấm điền `Bug 12 tháng`, `S2`, `S3`, `S4`; script tính `S1`, bão hoà, điểm chi tiết, hạng
(`risk-and-depth-model.md` mục 2.2–2.5). Mỗi dấu hiệu phải có nguồn.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `S1` | ≥3 lỗi đã xác nhận (mọi loại issue), hoặc ≥2 lỗi mức nặng nhất (`*`), **tạo** trong 12 tháng | Script tính từ ô `Bug 12 tháng`; người điền ô đó loại bị bác, trùng, huỷ không xác nhận là lỗi; gán bằng từ khoá chỉ ghi khi đã đọc tiêu đề | code (script) | 3 bug ở `Z-DOIQUA` | Bug của tính năng khác cùng màn — không đếm; task không có dấu hiệu lỗi trong tiêu đề/nhãn — không đếm |
| `S2` | Logic của tính năng đổi trong 30 ngày (không đếm commit định dạng/đổi tên, commit cắt ngang > 5 tính năng) | Có commit vào nhánh môi trường test; không có repo hoặc không có nhánh đó ⇒ card dev của tính năng sang chờ QC trong 30 ngày; card đã huỷ không đếm | Pam | commit tuần trước | Đổi cấu hình môi trường — không phải đổi code |
| `S3` | Dữ liệu đi qua **bên thứ ba** hoặc **đồng bộ bất đồng bộ** (webhook, hàng đợi, job, offline) | Ô nguồn bắt đầu bằng `bên thứ ba:` hoặc `đồng bộ:` | Pam | `bên thứ ba: cổng thanh toán` | **Không** tính: hai ứng dụng cùng gọi một API đồng bộ; hai màn của cùng ứng dụng web; dịch vụ nội bộ (đăng nhập, lưu file, in) gọi đồng bộ trong cùng giao dịch |
| `S4` | Chưa có kết quả test có bằng chứng **và** chưa có bug (mở hay đã sửa) có bằng chứng tái hiện. Không cộng vào Khả năng vỡ; điểm chi tiết +80 (Tác động 3 `GHI`) / +30; nâng hạng thô chỉ cho Tác động 3 `GHI` | Không tìm thấy cả hai | Pam | tính năng mới | Có case `NOT_RUN` — vẫn là chưa test; có bug đã tái hiện — **không** còn S4 |

*Dấu hiệu bão hoà:* sổ có N ≥ 5 dòng và một dấu hiệu S1–S4 có mặt ở > 80% dòng ⇒ không dùng cho Hạng thô
và Khả năng vỡ, vẫn cộng vào điểm chi tiết (script tính; `risk-and-depth-model.md` mục 2.2).

### Họ: Loại tác động

Mã họ: `impact-kind` · Hiệu lực: khi mô hình rủi ro xong

Chỉ ghi khi Tác động = 3; mức 1–2 ghi `—`. Nền điểm chi tiết 600 cho `GHI`, 450 cho `ĐỌC`; Tác động 3 để trống ⇒ script coi là `GHI`.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `GHI` | Ghi, tính hoặc quyết định trực tiếp giá trị | Tính năng gửi lệnh làm đổi giá trị; lưỡng lự hoặc vừa đọc vừa ghi cũng là `GHI` | Pam, user duyệt | đổi điểm, hoàn tiền, chốt ca | — |
| `ĐỌC` | Chỉ đọc/hiển thị giá trị | Không có lệnh ghi nào làm đổi giá trị | Pam, user duyệt | xem lịch sử điểm | Tác động thấp hơn — `ĐỌC` **vẫn** là Tác động 3 và hưởng sàn RR2 |

### Họ: Mức task

Mã họ: `task-depth` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `LIGHT` | Task chỉ chạm tính năng RR3/RR4 và code không tính FULL | Mở task | code | sửa bộ lọc danh sách | `RR4` |
| `FULL` | Task chạm RR1/RR2, hoặc code tính FULL vì lý do khác | Mở task | code | đổi luồng hoàn tiền | `RR1` — FULL là mức kiểm soát task |

### Họ: Ưu tiên case

Mã họ: `case-priority` · Hiệu lực: đang dùng

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `P1` | Tiền, tồn kho, công nợ, quyền, mất/sai dữ liệu không hồi được | Mỗi case | test-designer | trừ điểm đúng một lần | `RR1` |
| `P2` | Nghiệp vụ chính sai nhưng phát hiện và sửa được | Mỗi case | test-designer | trạng thái đơn hiển thị sai | — |
| `P3` | Hiển thị, UX, trường hợp hiếm | Mỗi case | test-designer | căn lề nhãn | `UX` (loại phát hiện) |

### Họ: Loại rủi ro nghiệp vụ

Mã họ: `risk-type` · Hiệu lực: đang dùng

Danh mục để tra trục Tác động; không phải hạng.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `R1` | Tiền: mất tiền, sai số dư, sai công nợ | Phân loại rủi ro khi soát case | reviewer, Pam | hoàn tiền vượt số đã trả | `RR1`, `P1` |
| `R2` | Niềm tin: người dùng thấy số liệu sai, mất lòng tin | — | reviewer, Pam | lịch sử điểm không khớp số dư | — |
| `R3` | Tuân thủ: luật, hoá đơn, dữ liệu cá nhân | — | reviewer, Pam | lộ số điện thoại khách cho vai không được xem | `RR3` |
| `R4` | Vận hành: nhân viên không làm việc được, sai quy trình | — | reviewer, Pam | không chốt được ca | — |
| `R5` | Danh tiếng: lỗi lộ ra ngoài, ảnh hưởng thương hiệu | — | reviewer, Pam | thông báo gửi nhầm hàng loạt | — |

### Họ: Chiều test

Mã họ: `test-dimension` · Hiệu lực: khi danh mục kẻ gian và sự cố xong

Tính năng RR1/RR2 xét đủ 14 chiều; mỗi chiều kết thúc ở case hoặc `không áp dụng: <lý do>`.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `HAPPY` | Luồng chính đúng | Case đi luồng chuẩn | test-designer | đổi 100 điểm lấy voucher | `ALT` |
| `ALT` | Luồng thay thế hợp lệ | Cách khác cũng đúng để đạt mục tiêu | test-designer | đổi điểm từ màn chi tiết quà thay vì danh sách | `HAPPY` |
| `NEG` | Dữ liệu sai, vùng không hợp lệ | Input ngoài vùng hợp lệ | test-designer | số điểm chữ cái | `BVA` |
| `BVA` | Giá trị biên | Có ngưỡng, số lượng, tiền, ngày | test-designer | đổi đúng bằng số dư; số dư − 1 | `NEG` |
| `STATE` | Chuyển trạng thái hợp lệ và bị cấm | Đối tượng có trạng thái | test-designer | huỷ đơn đã giao | `TIME` |
| `ROLE` | Vai, phạm vi, gọi thẳng URL/API | Có vai/chi nhánh/kho | test-designer | nhân viên gọi API duyệt của quản lý | `ABUSE` — ROLE kiểm ma trận quyền; ABUSE là ý đồ lợi dụng |
| `CONC` | Đồng thời, lặp lại | Có ghi dữ liệu | test-designer | bấm đổi hai lần liên tiếp | `ABUSE` — cùng hành động có thể là vô ý (CONC) hoặc cố ý (ABUSE); ghi theo mục đích của case |
| `E2E` | Điểm tiêu thụ và liên hệ thống | Dữ liệu chảy sang màn/hệ khác | test-designer | voucher vừa đổi dùng được ở quầy | `INTEG` |
| `ABUSE` | Kẻ gian, lạm dụng, nhân viên gian lận | Tình huống từ danh mục | **abuse-tester** | sửa giá ở client | `ROLE`, `CONC` |
| `INTEG` | Sự cố tích hợp, mạng, bên thứ ba | Có hệ thống ngoài hoặc mạng giữa luồng | test-designer, abuse-tester | cổng thanh toán trả hai lần | `E2E` — E2E kiểm luồng đúng; INTEG kiểm khi luồng hỏng |
| `TIME` | Hết hạn, nửa đêm, cuối tháng, múi giờ, đổi giờ thiết bị | Có hạn, mốc, lịch, chu kỳ | test-designer | voucher dùng lúc 23:59:59 ngày hết hạn | `BVA` — biên thời gian ghi `TIME` |
| `LEGACY` | Dữ liệu cũ, di trú | Có bản ghi tạo trước thay đổi | test-designer | đơn tạo trước khi đổi công thức điểm | `DU_LIEU_CU` (pattern sót) |
| `UX` | Hiển thị, dễ dùng | Checklist UI/UX | executor | thông báo lỗi không nói phải làm gì | `UX` loại phát hiện — cùng chữ, khác họ |
| `NFR` | Hiệu năng, bảo mật cơ bản, tương thích | Có ngưỡng NFR hoặc dữ liệu nhạy cảm | test-designer | lọc 10.000 dòng dưới ngưỡng thời gian | `NFR-` (mã yêu cầu) |

### Họ: Tầng test

Mã họ: `test-layer` · Hiệu lực: khi tầng test xong

**Tầng** là **nền tảng kỹ thuật để chạy case**, chỉ năm giá trị dưới đây. **Kênh/hệ thống** (app
khách, trang quản trị, máy bán hàng, kiosk…) là thuộc tính **khác**: ghi ở cột *Kênh* của kiểm kê tính
năng và ở phần `<HỆ>` của mã case (`TC-<HỆ>-<MODULE>-<SỐ>`), không thành tầng mới. Máy bán hàng chạy
trên trình duyệt ⇒ `UI`; là app ⇒ `ANDROID`/`IOS`; là phần mềm máy tính cài riêng chưa có đường chạy
⇒ khai giới hạn trong bảng nền tảng × đường chạy, case vẫn mang tầng thật gần nhất và kết quả theo
luật "giới hạn đã khai".

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `API` | Gọi thẳng API, không qua giao diện | Chỉ khi hành vi **không có mặt** trên giao diện | test-designer khai, reviewer soát | job đêm cộng điểm | `UI` — mặc định là UI |
| `UI` | Giao diện web | **Mặc định** | test-designer | màn đổi điểm trên web | `API` |
| `IOS` | Ứng dụng iOS | Tính năng có trên iOS | test-designer | đổi điểm trên app iOS | `ANDROID` — kết quả iOS không nói gì về Android |
| `ANDROID` | Ứng dụng Android | Tính năng có trên Android | test-designer | — | `IOS` |
| `MINIAPP` | Mini app chạy trong ứng dụng khác | Tính năng có trên mini app | test-designer | — | `UI` |

### Họ: Kết quả theo tầng

Mã họ: `layer-result` · Hiệu lực: khi tầng test xong

Một cách ghi duy nhất: `PASS@<tầng>` / `FAIL@<tầng>`. Case khai nhiều tầng có **một kết quả mỗi tầng**.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `PASS@API` | Đúng ở tầng API | Chạy API có bằng chứng | executor | — | Không thay được `PASS@UI` cho case khai UI |
| `FAIL@API` | Sai ở tầng API | — | executor | — | — |
| `PASS@UI` | Đúng trên web | — | executor | — | — |
| `FAIL@UI` | Sai trên web | — | executor | — | — |
| `PASS@IOS` | Đúng trên iOS | — | mobile-tester | — | `PASS@ANDROID` |
| `FAIL@IOS` | Sai trên iOS | — | mobile-tester | — | — |
| `PASS@ANDROID` | Đúng trên Android | — | mobile-tester | — | `PASS@IOS` |
| `FAIL@ANDROID` | Sai trên Android | — | mobile-tester | — | — |
| `PASS@MINIAPP` | Đúng trên mini app | — | mobile-tester | — | — |
| `FAIL@MINIAPP` | Sai trên mini app | — | mobile-tester | — | — |

### Họ: Kết quả card

Mã họ: `card-verdict` · Hiệu lực: đang dùng (thẻ kết quả); bảng tầng dưới có hiệu lực khi tầng test xong

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `PASS` | Card đạt | Theo bảng *Kết quả theo tầng → kết quả card* | code tính từ kết quả case; Pam ghi | — | `XONG` — XONG cho việc không phải test |
| `FAIL` | Card không đạt | Có case FAIL ở bất kỳ tầng nào | như trên | — | — |
| `DỞ` | Chưa xong, card ở lại đang test | Case khai UI/app mới có `PASS@API`, hoặc dừng giữa chừng | như trên | — | `BLOCKED` |
| `BLOCKED` | Không làm tiếp được vì chặn bên ngoài | Chặn ngoài tầm Pam | Pam | thiếu môi trường cả buổi | `DỞ` — DỞ là còn việc của Pam |
| `XONG` | Việc không phải test đã xong | Viết sổ, phân tích, soát tài liệu | Pam | lập sổ rủi ro | `PASS` |

### Họ: Trạng thái bug trong sổ vùng

Mã họ: `zone-bug-status` · Hiệu lực: khi hồi quy khi retest xong

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `đã sửa` | Có bản sửa, đã đóng/đạt — vào lượt hồi quy | Bug đóng sau khi sửa | Pam | BUG-A | `huỷ chưa sửa` |
| `huỷ chưa sửa` | Đóng/huỷ không có bản sửa — không vào lượt hồi quy | Không sửa, lỗi thời, quá hạn | Pam | task để lâu bị đóng | `đã sửa` — đóng không có nghĩa là đã sửa |
| `đang mở` | Chưa đóng — liệt kê riêng là lỗi đã biết của vùng | — | Pam | BUG-E | — |

### Họ: Vùng hồi quy

Mã họ: `regression-zone` · Hiệu lực: khi hồi quy khi retest xong

| Nhãn | Mẫu | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|---|
| `Z-` | `^Z-[A-Z0-9]{2,12}$` | Một màn, một endpoint hoặc một chuyển trạng thái của **cùng một tính năng** | Khi lập sổ vùng, khi bug đóng | Pam đề xuất, user duyệt sổ | `Z-DOIQUA` | `F-` — một tính năng có nhiều vùng |

---

## C. Mã tham chiếu

### Họ: Tiền tố mã

Mã họ: `id-prefix` · Hiệu lực: xem cột ghi chú của từng mã

Mã đánh số **trong phạm vi một file hoặc một dự án**; không dùng lại mã đã xoá.

| Nhãn | Mẫu | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|---|
| `E-` | `^E-\d{2,}$` | Thực thể trong bản đồ dữ liệu | Lập/bổ sung bản đồ | Pam | `E-03` ví điểm | `F-` — thực thể là dữ liệu, tính năng là nhóm thao tác |
| `F-` | `^F-\d{2,}$` | Tính năng trong kiểm kê và sổ rủi ro *(quy ước mới của file này)* | Lập kiểm kê tính năng | Pam đề xuất, user duyệt | `F-12` đổi điểm lấy voucher | `E-`, `Z-` |
| `OB-` | `^OB-\d+$` | Phần tử quan sát được trong phạm vi task | Bảng phần tử quan sát | test-designer | `OB-1` nút Huỷ trên đơn đã duyệt | `EV-` — OB là thứ thấy; EV là bằng chứng của lần đo |
| `EV-` | `^EV-\d{2,}$` | Một lần đo có bằng chứng | Sổ bằng chứng | executor | `EV-07` | `CF-` |
| `CF-` | `^CF-\d{2,}$` | Một lần xác nhận của người có quyền; ghi ở mục **Sổ xác nhận CF** của bản đồ dữ liệu dự án (theo mẫu `pam-qc-data-impact/references/data-flow-map-template.md`); bản đồ chưa có mục đó ⇒ tạo khi phát sinh `CF-` đầu tiên | Sổ xác nhận | Pam | `CF-05` | `DEC-` — CF xác nhận rule cho QC; DEC là quyết định sản phẩm của PO |
| `DX-` | `^DX-\d{2,}$` | Đề xuất lấp chỗ thiếu tài liệu | Gặp `GAP` | test-designer | `DX-02` | `Q-` — DX có đề xuất; Q chỉ là câu hỏi |
| `I-` | `^I-\d{2,}$` | Invariant của thực thể | Bản đồ dữ liệu | Pam | `I-02` tổng hoàn ≤ tổng đã dùng | `BR-` |
| `R-` | `^R-\d{2,}$` | Rule biến đổi của một thực thể trong bản đồ dữ liệu (tính giá, phân bổ, làm tròn) | Bản đồ dữ liệu | Pam | `R-01` làm tròn điểm xuống | `R1`–`R5` (loại rủi ro), `BR-` |
| `YC-` | `^YC-\d{2,}$` | Yêu cầu chéo trong sổ rủi ro (NFR, bảo mật thiết bị, hiệu năng) — không chấm như tính năng, hạng áp theo tính năng kiểm cùng | Lập sổ rủi ro | Pam | `YC-01` lọc ≤ 5 giây | `NFR-` — `NFR-` là mã yêu cầu của BA; `YC-` là dòng của sổ rủi ro, có thể trỏ tới một `NFR-` |
| `X-` | `^X-\d{2,}$` | Mâu thuẫn trong bản đồ dữ liệu | Hai nguồn nói khác | Pam | `X-01` | `CONFLICT` (loại phát hiện) |
| `AF-` | `^AF-[A-Z]{2,4}-\d{2}$` | Tình huống trong danh mục kẻ gian và sự cố | Đã có sẵn trong danh mục; case trích lại | abuse-tester, test-designer | `AF-VI-03` | `TC-` |
| `TC-` | `^TC-[A-Z0-9]+-[A-Z0-9]+-\d{2,}$` | Mã test case `TC-<HỆ>-<MODULE>-<SỐ>` — **chỉ cho case mới**; mã cũ giữ nguyên | Viết case | test-designer | `TC-APP-DOIQUA-014` | Mã cũ dạng `TC-01` vẫn hợp lệ trong file cũ |
| `BR-` | `^BR-\d{2,}$` | Rule nghiệp vụ (BA) | Viết đặc tả | business-analyst | `BR-04` voucher hết hạn 23:59 ngày cuối | `R-` trong bản đồ dữ liệu (rule biến đổi của một thực thể) |
| `AC-` | `^AC-\d+$` | Tiêu chí nghiệm thu dạng kiểm được | Viết đặc tả/Story | business-analyst | `AC-3` | `BR-` — AC kiểm được trong một Story; BR là luật dùng chung |
| `NFR-` | `^NFR-\d{2,}$` | Yêu cầu phi chức năng có ngưỡng | Viết đặc tả | business-analyst | `NFR-02` lọc ≤ 5 giây p95 | `NFR` (chiều test) |
| `Q-` | `^Q-\d{2,}$` | Câu hỏi mở | Viết đặc tả, bản đồ dữ liệu | business-analyst, Pam | `Q-07` | `DX-` |
| `CR-` | `^CR-\d{2,}$` | Yêu cầu đổi: rule nào bị thay, case và vùng nào làm lại | Có thay đổi sau khi đã duyệt | business-analyst | `CR-03` | `DEC-` |
| `DEC-` | `^DEC-\d{2,}$` | Quyết định sản phẩm của PO, kèm ai quyết, ở đâu, ngày nào; ghi ở `<thư mục dự án>/knowledge/decision-log.md` | Ghi sổ quyết định | Pam (vai PO) ghi, **user/PIC quyết** | `DEC-011` | `CF-` |
| `CH-` | `^CH-\d{2,}$` | Charter của một phiên khám phá có giới hạn (mục tiêu, phạm vi, thời lượng) | Trước phiên khám phá | exploratory-tester | `CH-03` khám phá đổi điểm khi ví sát hạn | `TC-` — charter không có expected cố định |
| `NV-` | `^NV-\d{2,}$` | Nghi vấn lỗi thấy khi khám phá — **ứng viên** BUG, chưa tái hiện có bằng chứng theo quy trình bug | Ghi chú khám phá thấy điều đáng ngờ | exploratory-tester | `NV-02` hai đơn trùng ngày cùng được duyệt | `BUG` — NV chưa phải phát hiện đã phân loại; sau khi tái hiện và có nguồn có thẩm quyền mới thành `BUG` (hoặc `CONFLICT`/`GAP`/`UX`). Không log bug từ `NV-` |

### Họ: Trạng thái yêu cầu

Mã họ: `req-status` · Hiệu lực: khi vai BA/PO xong

Gán cho `BR-`, `AC-`, `NFR-`.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `DRAFT` | Mới viết, chưa soát | Khi viết | business-analyst | BR-04 vừa viết | — |
| `REVIEWED` | Đã qua soát độc lập, chưa ai có quyền duyệt | Sau lượt soát mù | spec-reviewer | — | `APPROVED` — soát không phải duyệt; QC **không** dùng rule `REVIEWED` làm oracle |
| `APPROVED` | User hoặc PIC đã duyệt, truy được nơi duyệt | Có nơi duyệt | user/PIC; Pam ghi lại | — | `CF-` cho rule đã có trước |
| `SUPERSEDED` | Bị thay bởi rule khác | Có `CR-` hoặc `DEC-` thay thế | business-analyst | BR-04 thay bằng BR-19 theo CR-03 | xoá — rule bị thay không xoá |

### Họ: Trạng thái quyết định

Mã họ: `decision-status` · Hiệu lực: khi vai BA/PO xong

Gán cho `DEC-`.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `PROPOSED` | Phương án đang bàn hoặc lời nhắn chưa có người có quyền chốt | Mặc định | Pam (vai PO) | — | `APPROVED` — "mọi người đồng ý" trong chat chưa đủ |
| `APPROVED` | Người có quyền đã chốt, ghi ai/ở đâu/ngày | — | user/PIC | — | — |
| `REJECTED` | Bị bác | — | user/PIC | — | `SUPERSEDED` |
| `SUPERSEDED` | Bị quyết định sau thay | Ghi mã DEC thay thế | Pam ghi | DEC-004 thay bởi DEC-011 | `REJECTED` |

### Họ: Trạng thái việc

Mã họ: `work-status` · Hiệu lực: đợt 0

Dùng đúng giá trị sẵn có của bảng việc; bổ sung chỉ khi thiếu và ghi vào đây trước.

| Nhãn | Nghĩa | Khi nào gán | Ai gán | Ví dụ | Hay nhầm với |
|---|---|---|---|---|---|
| `open` | Đã nhận, đang làm hoặc chưa bắt đầu | — | Pam | — | `waiting-me` |
| `waiting-me` | Chờ chính chủ bảng việc làm/quyết | — | Pam | chờ user duyệt sổ | `waiting-other` |
| `waiting-other` | Chờ người khác (dev, BA, khách) | Ghi kèm chờ ai từ ngày nào | Pam | chờ BA trả lời Q-07 | — |
| `done` | Xong | — | Pam | — | — |
| `dropped` | Bỏ, có lý do | — | Pam (theo lời user) | — | `done` |

---

## Ánh xạ 14 chiều ↔ 12 kỹ thuật

Kỹ thuật là **cách sinh case**; chiều là **câu hỏi phải trả lời** cho tính năng. Kỹ thuật #1–#8 là của
skill thiết kế case hiện có; #9–#12 mới, lấy tình huống từ danh mục kẻ gian và sự cố.

| Chiều | Kỹ thuật chính | Ghi chú |
|---|---|---|
| `HAPPY` | — | Luồng chính; không quá 50% số case |
| `ALT` | — | Luồng thay thế hợp lệ |
| `NEG` | #1 Phân vùng tương đương · #6 Dữ liệu sai | |
| `BVA` | #2 Giá trị biên | Biên phải có nguồn |
| `STATE` | #4 Chuyển trạng thái | ≥2 chuyển bị cấm |
| `ROLE` | #5 Phân quyền / vai trò | Gồm vai thấp gọi thẳng URL/API |
| `CONC` | #7 Đồng thời / lặp lại | |
| `E2E` | #8 Ảnh hưởng chức năng liên quan | Mọi điểm tiêu thụ |
| `ABUSE` | **#9 Kẻ gian và lạm dụng** | Chỉ `abuse-tester` chạy |
| `INTEG` | **#10 Sự cố tích hợp, mạng, bên thứ ba** | |
| `TIME` | **#11 Thời gian** | |
| `LEGACY` | **#12 Dữ liệu cũ, di trú** | |
| `UX` | checklist UI/UX | Không phải kỹ thuật sinh case |
| `NFR` | checklist phi chức năng | Có ngưỡng thì dùng #2 cho ngưỡng |

**#3 Bảng quyết định** không gắn một chiều: nó là cách sinh case dùng được trong **mọi** chiều có từ 2
điều kiện kết hợp trở lên.

## Kết quả theo tầng → kết quả card

Tầng do người viết case khai, reviewer soát. Mặc định UI; chỉ khai API khi hành vi không có mặt trên
giao diện. Bảng viết cho UI; iOS, Android, mini app áp y hệt, **mỗi nền tảng một kết quả riêng**.

| Tình huống | Kết quả card | Hành động trên tracker |
|---|---|---|
| Mọi case khai tầng UI đều `PASS@UI` (và mọi tầng khác khai đều PASS) | `PASS` | chuyển đạt, comment theo mẫu |
| Có case `FAIL@<tầng>` ở bất kỳ tầng nào | `FAIL` | chuyển không đạt, gán lại dev |
| Case khai UI mới có `PASS@API` | `DỞ` | card ở lại "đang test"; thẻ kết quả liệt kê case UI còn nợ |
| Tầng không chạy được vì **giới hạn đã khai** trong README dự án và **user đã duyệt** giới hạn đó | `PASS` kèm dòng `chưa kiểm ở tầng <X> — giới hạn đã khai` | chuyển đạt |
| Tầng không chạy được, giới hạn **chưa khai** hoặc **chưa duyệt** | `DỞ` (case mang `BLOCKED:TOOL`) | card ở lại; "Cần bạn": duyệt giới hạn hoặc cấp đường chạy |

`PASS@IOS` không nói gì về Android, và ngược lại.
