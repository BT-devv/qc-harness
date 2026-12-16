# Thực thi test theo dữ liệu

Chạy test chỉ nhìn màn hình đang sửa thì chỉ thấy lỗi của màn hình đó. Dữ liệu sai đã chảy sang
báo cáo, sang app khác, sang ví, sang công nợ — và không ai nhìn.

Phần này **nối sau** `data-impact-analysis`. Nó không tự quyết phạm vi: phạm vi là **danh sách điểm
tiêu thụ** mà bước phân tích đã liệt kê cho task này.

## Phạm vi — chỉ những gì đã liệt kê

**Không quét toàn hệ thống.** Snapshot và diff chỉ ở các điểm tiêu thụ nằm trong
`impact-analysis.md` của chính task này. Điểm không có trong danh sách thì không chạm tới; thấy
thiếu thì **quay lại sửa phân tích**, đừng mở rộng ngầm lúc chạy.

| Mức | Snapshot | Diff | Invariant |
|---|---|---|---|
| `LIGHT` | **tối thiểu**: chỉ thực thể bị chạm, tại chính nơi thao tác, trước/sau | so giá trị trước/sau của các trường quan trọng | kiểm invariant nào rẻ, nêu rõ cái nào bỏ |
| `FULL` | **mọi** điểm tiêu thụ trong danh sách, trước/sau | diff đầy đủ từng điểm, kèm phép tính | kiểm **mọi** invariant liên quan, viết phép tính ra |

Mức đến từ bước phân tích, không tự chọn.

## Bước 0 — tra định nghĩa trường và hình dạng body trong map

**Trước khi viết một assert, và trước khi gọi bất kỳ API ghi nào**, đọc trong data flow map:

1. **Tên trường và nghĩa của nó.** Hai trường tên gần giống nhau có thể là hai đại lượng khác hẳn —
   một cái là giá trị gốc, cái kia đã trừ đi khoản giảm. Chia cho sai trường thì mọi tỉ lệ sai, và
   phép tính vẫn in ra trông rất thuyết phục.
2. **Hình dạng body của đúng endpoint sắp gọi.** Hai endpoint cùng làm một việc nghiệp vụ có thể
   nhận body khác cấu trúc. Gửi sai hình dạng thì nhận lỗi validate, và lỗi đó **trông giống** như
   hệ thống từ chối nghiệp vụ.
3. **Điều kiện trạng thái của thao tác.** Thao tác bị chặn ở một trạng thái nào đó thì fixture phải
   đưa đối tượng sang trạng thái đúng trước, nếu không kết quả đo là lỗi của fixture.

Map không có thông tin đó ⇒ **bổ sung vào map trước**, rồi mới viết assert. Đừng đoán từ tên trường.

> Bước này sinh ra từ một ca thật: 10 kết luận FAIL giả vì chia cho sai trường, một kết luận sai về
> nghiệp vụ vì gửi sai hình dạng body, và 2 FAIL giả vì fixture để đối tượng ở trạng thái bị chặn —
> **cả ba đều đã có câu trả lời trong map** mà không ai tra. Xem Ca 04 của checklist postmortem.

## Vòng chạy

```
snapshot trước  →  thao tác  →  snapshot sau  →  diff tại từng điểm tiêu thụ  →  kiểm invariant
```

1. **Snapshot trước.** Đọc giá trị ở từng điểm tiêu thụ trong phạm vi, **trước** khi thao tác. Ghi
   số cụ thể, không ghi "bình thường". Thiếu snapshot trước thì sau đó không chứng minh được gì —
   "nó vốn đã sai từ trước" là lời bào chữa không thể bác bỏ nếu không có số ban đầu.
2. **Thao tác** đúng một lần, đúng đường người dùng thật. Đường API thay cho đường người dùng thì
   phải ghi rõ đó là fixture, không phải kịch bản thật.
3. **Snapshot sau** ở **cùng** những điểm đó, cùng cách đọc.
4. **Diff.** Mỗi điểm: trước → sau → kỳ vọng. Điểm không đổi cũng phải ghi là không đổi — "không
   kiểm" và "đã kiểm, không đổi" là hai kết luận khác nhau.
5. **Trước khi tính invariant của một thao tác: khẳng định thao tác đã thật sự xảy ra.**
   - HTTP **2xx**, và
   - **trạng thái/giá trị thật sự đổi** như thao tác đó phải gây ra.

   Thao tác không xảy ra ⇒ mọi invariant của nó là **`NOT_RUN`**, **không phải `PASS`**. Một
   invariant xanh trên một thao tác chưa hề xảy ra là kết quả tệ hơn cả một FAIL: nó nói rằng đã
   kiểm, trong khi chưa kiểm gì.

   *Ví dụ đã gặp:* "tổng hoàn 0 ≤ tổng đã dùng 60.000" cho `PASS` — trong khi không lần sửa nào
   thành công, nên không thể hoàn trùng. Bất đẳng thức đúng, kết luận vô nghĩa.

6. **Kiểm invariant bằng số, ghi phép tính vào kết quả.** Không viết "tổng khớp". Viết:

   ```
   INV-7: 36.000 + 24.000 = 60.000 = điểm đã dùng trước khi tách ✓  (diff = 0)
   INV-1: 36.000 / 120.000 = 30,0% ≤ 30% ✓
   INV-1: 36.000 / 80.000  = 45,0% > 30% ✗  vượt trần 24.000
   ```

   Phép tính là thứ người đọc kiểm lại được. "Khớp" thì không.

   **Mỗi invariant một assert riêng, và nêu rõ trường nào.** Ghi `36.000 / 120.000` là chưa đủ —
   phải đọc được đó là `<trường điểm> / <trường tiền hàng>`. Gộp nhiều invariant vào một assert thì
   khi nó đỏ không biết cái nào vỡ; và một suite chỉ ghi verdict vào evidence mà **không** assert sẽ
   báo "tất cả passed" trong khi evidence đầy FAIL.

## Viết lại hay refactor suite — diff danh sách mã case trước/sau

Đổi tên, gộp, chia hay viết lại một suite thì **trước khi commit phải diff danh sách mã case cũ và
mã case mới**. Không đọc lại bằng mắt: liệt kê hai danh sách và so.

```
case cũ:  ACC-01  ACC-02  ACC-03  ACC-04  ACC-05
case mới: EXEC-01 EXEC-02 ─      EXEC-06 EXEC-05
                           ↑ ACC-03 mất, không ai khai lý do
```

Mỗi mã có trong danh sách cũ mà không có trong danh sách mới phải nằm ở **đúng một** trong hai chỗ:

| | |
|---|---|
| **Có lý do viết ra** | ghi vào suite hoặc report: case đó đã trùng case nào, hoặc đã hết hiệu lực vì sao |
| **Không có lý do** | **khôi phục case đó.** Không phải "xem lại sau" — khôi phục ngay trong cùng lần sửa |

Và diff **invariant**, không chỉ diff case: với mỗi invariant của map, nêu test nào đang assert nó.
Một invariant **không còn test nào assert** là một lỗ hổng, kể cả khi mọi case đều xanh và mọi điểm
tiêu thụ đều có case. Ma trận *điểm tiêu thụ × thao tác* không bắt được mất mát này, vì nó đi theo
điểm tiêu thụ còn thứ mất là một **thao tác** hoặc một **invariant**.

## Bằng chứng

- **Bắt request/response** cho mỗi thao tác chính, lưu payload làm bằng chứng. Nó trả lời câu hỏi
  mà ảnh màn hình không trả lời được: **API trả sai, hay API đúng mà UI hiển thị sai**.
- Ghi **phạm vi đã đo** cùng bằng chứng: endpoint nào, kênh nào, loại đối tượng nào, tầng API hay
  UI. Thiếu phạm vi thì kết luận dễ bị đọc thành luật chung và sai mức độ.
- Bắt được traffic thật của giao diện **trước** khi kết luận ở tầng API: giao diện có thể gọi một
  endpoint khác với endpoint ta đang đo.

## Phân loại phát hiện — bốn loại, mỗi loại một đích

Không bỏ qua phát hiện nào. Mỗi phát hiện thuộc **đúng một** loại, và loại quyết định nó đi đâu:

| Loại | Dấu hiệu | Đi đâu |
|---|---|---|
| **BUG** | lệch một nguồn **có thẩm quyền** | log bug, kèm 5 câu của `data-impact-analysis` |
| **CONFLICT** | **các nguồn mâu thuẫn nhau** — doc vs doc, doc vs hệ thống, rule vs rule | câu hỏi cho BA/PO, **và** ghi vào mục Mâu thuẫn của map |
| **GAP** | không nguồn nào nói gì, **hoặc** nguồn đọc được nhiều cách | câu hỏi cho BA/PO |
| **UX** | **đúng logic** nhưng khó dùng / không nhất quán | báo cáo cải tiến — **không log bug** |

Hai lằn ranh hay bị vượt:

- **Lệch một nguồn ≠ các nguồn lệch nhau.** Có một nguồn có thẩm quyền và hệ thống làm khác ⇒ `BUG`.
  Hai nguồn nói khác nhau và chưa biết bên nào đúng ⇒ `CONFLICT`, không phải bug: chưa ai sai cho tới
  khi BA chốt bên nào có hiệu lực.
- **Khó dùng ≠ sai.** `UX` là *đúng logic* mà vẫn tệ. Log UX thành bug làm loãng danh sách bug và đẩy
  việc thiết kế sang dev; đó là một trong hai lỗi phân loại mà reviewer soát.

Quan sát được không có nghĩa là đúng. Không biến nó thành expected.

### Format cố định cho CONFLICT và GAP

Hai loại này đi tới BA/PO, nên phải đọc được **không cần hỏi lại**. Thiếu một mục là chưa ghi được —
ràng buộc kiểm ở tầng code:

| Mục | Nội dung |
|---|---|
| **Mô tả** | một câu, nói đúng cái lệch hoặc cái thiếu |
| **Bằng chứng** | doc nói gì / hệ thống làm gì, **kèm nhãn nguồn + mã bằng chứng**. `CONFLICT` phải có **≥2 nguồn** — mâu thuẫn một bên thì không phải mâu thuẫn |
| **Thực thể + điểm tiêu thụ bị ảnh hưởng** | lấy từ impact analysis |
| **Rủi ro nếu để nguyên** | hậu quả nghiệp vụ, không phải "không rõ ràng" |
| **Câu hỏi cụ thể cho BA/PO** | trả lời được bằng một quyết định, không phải "làm rõ giúp" |
| **Đề xuất** | **để trống** |

**Vì sao "Đề xuất" để trống:** quyết định luật nghiệp vụ *phải thế nào* là việc của BA/PO. QC điền
vào đó là tự trả lời câu hỏi mình vừa đặt, và câu trả lời ấy rất dễ thành expected cho các case sau.
Code từ chối một bản ghi có trường này.

### Câu hỏi chưa có trả lời chặn cái gì

**Chỉ những case phụ thuộc nó.** Mỗi `CONFLICT`/`GAP` khai rõ nó chặn case nào; case không có trong
danh sách đó **chạy bình thường**. Một câu hỏi mở không được làm đứng cả bộ test.

Và câu trả lời chưa có thì **không dùng làm expected** — kể cả khi chỉ còn một cách đọc trông hợp lý.

## Soát UI/UX khi test màn hình

Chạy kèm [checklist ui-ux-review](../../pam-qc-test-planning/references/ui-ux-review.md): trạng thái (rỗng, đang tải, lỗi,
dữ liệu dài, nhiều item) · nhất quán với màn tương tự (nút, định dạng tiền/ngày, thuật ngữ) · thông
báo lỗi nói nguyên nhân + cách xử lý · luồng (bước thừa, thao tác nhầm không hoàn tác được) · **người
dùng có thấy tác động dữ liệu của thao tác không**.

Mức `LIGHT` chỉ chạy các mục liên quan màn đang test. Mỗi phát hiện cần **ảnh màn hình**, **mức ưu
tiên** (`CAO`/`TRUNG`/`THAP`) và **mô tả** — thiếu ảnh thì code từ chối, vì "khó dùng" không review
được dạng chữ.

## Output phát hiện

`<thư mục dự án>/reports/<TICKET>-findings.md`, ba mục: **CONFLICT** · **GAP** · **UX**.

`BUG` không nằm ở đây — nó đi thẳng lên ticket. Nhưng file này ghi mã ticket đã log, để người đọc
sau thấy đủ bức tranh một lần.

## Ghi ngược vào data flow map — dạng đề xuất

Kết quả đo phải quay lại map, nếu không lần sau lại phân tích từ số không. Nhưng **có giới hạn rõ**:

| Được phép | Không được phép |
|---|---|
| Thêm mã bằng chứng mới vào Sổ bằng chứng (ngày, môi trường, build, đường dẫn, **phạm vi đã đo**) | Sửa, xoá, hay đổi nhãn bất kỳ dòng `[confirmed]` hoặc `[doc]` |
| Thêm dòng `[observed]` mới, trỏ mã bằng chứng đó | Biến một `[observed]` thành `[confirmed]`/`[doc]` |
| Nâng một dòng `[assumed]` thành `[observed]` khi đã đo được | Xoá một câu hỏi mở mà chưa có câu trả lời có nguồn |
| Thêm mục Mâu thuẫn, thêm câu hỏi mở | Sửa invariant đã được nguồn có thẩm quyền chốt |
| Thu hẹp một câu hỏi mở đã đo được một phần | Đổi cột "Giá trị?" của thực thể |

**Quan sát mâu thuẫn với một dòng `[confirmed]`/`[doc]` thì không được sửa dòng đó.** Thêm một dòng
vào mục **Mâu thuẫn**, nêu cả hai bên và trạng thái (`ứng viên bug` hay `cần BA chốt`). Đó là việc
của người duyệt, không phải của người chạy test.

### Khi BA/PO trả lời một câu hỏi mở

Câu trả lời của người có thẩm quyền là thứ duy nhất tạo ra `[confirmed]`. Nhưng **QC không tự ghi**:

1. Soạn **đề xuất**: một mã `CF-xx` mới (ngày, **ai** trả lời, **ở đâu** — mã ticket + mã comment,
   tin nhắn, hay biên bản), cộng dòng sẽ đổi và nhãn mới.
2. Nêu rõ đề xuất này **đóng câu hỏi nào** và **mở khoá case nào** đang `BLOCKED`.
3. **Chờ người duyệt.** Chỉ sau khi được duyệt mới ghi vào map.

Mẫu đề xuất:

```
ĐỀ XUẤT cập nhật map — chờ duyệt
  CF-xx  | <ngày> | <ai, nêu vai> | <ticket + mã comment / tin nhắn / biên bản> | <nội dung>
  Đổi    : <mục, dòng nào> từ [assumed]/[observed] → [confirmed CF-xx]
  Đóng   : Q-xx
  Mở khoá: <các case đang BLOCKED vì Q-xx>
```

Vì sao phải chờ: `[confirmed]` **dùng được làm expected**. Một câu trả lời đọc nhầm, hay một câu trả
lời ngoài phạm vi, sẽ thành oracle cho mọi case sau đó. Đây là **một trong hai** chỗ duy nhất cần
người duyệt lúc đang làm — chỗ còn lại là chính câu hỏi gửi cho PO.

Trong lúc chờ: câu hỏi vẫn mở, và **chỉ những case phụ thuộc nó** mang `BLOCKED`. Các case còn lại
chạy bình thường.

Mẫu phần thêm vào map:

```
Sổ bằng chứng
| EV-13 | <ngày> | <môi trường + vai> | <report §, run id, file payload> | <endpoint / kênh / loại đối tượng / tầng> |

Thao tác ảnh hưởng (thực thể E-xx)
| <thao tác> | <dữ liệu đổi thế nào, bằng số> | có | [observed EV-13] |

Mâu thuẫn — chỉ khi lệch [confirmed]/[doc]
| X-xx | [doc] <nguồn nói gì> | [observed EV-13] <đo được gì> | ứng viên bug / cần BA chốt |
```

Đổi cột **Cập nhật** của thực thể, và **Độ chín** nếu invariant đã được kiểm bằng số thật.

## Trước khi chạy

Guard host bị cấm phải còn nguyên và còn chạy — xem
`pam-qc-execution/references/forbidden-host-network-guard.md`. Không nới guard để một lần chạy đi qua.
