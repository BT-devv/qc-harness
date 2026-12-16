# Data Flow Map — <tên dự án>

> Hiểu biết **sống** về đường đi của dữ liệu trong hệ thống. Không phải tài liệu đặc tả: đây là
> thứ QC tự xây dần qua mỗi lần test, dùng để biết **một thay đổi chạm vào đâu**.
>
> Đặt tại `<thư mục dự án>/knowledge/data-flow-map.md`. File này **chưa đầy đủ là bình thường** —
> thiếu thì ghi thành câu hỏi mở, không bịa.

## Cách đọc (quan trọng với token)

Mỗi thực thể là một mục `## E-xx`. **Chỉ đọc mục liên quan tới task**, không đọc cả file:

```
sed -n '/^## E-03/,/^## E-04/p' <thư mục dự án>/knowledge/data-flow-map.md
```

Bảng chỉ mục dưới đây là thứ duy nhất nên đọc toàn bộ.

## Cách cập nhật

1. Sau mỗi task: thêm cái mới, và **đổi nhãn** `[assumed]` → `[observed]`/`[confirmed]` khi đã
   kiểm chứng. Không xoá dòng cũ sai — gạch bỏ và ghi lý do, vì cái sai cũng là tri thức.
2. Mỗi dòng **bắt buộc có nhãn nguồn**. Dòng không nhãn coi như chưa tồn tại.
3. **`[observed]` phải trỏ một mã `EV-xx` trong Sổ bằng chứng** — viết `[observed EV-03]`. Không
   truy được bằng chứng ⇒ **hạ xuống `[assumed]`**, không giữ `[observed]` bằng ký ức.
4. **`[confirmed]` phải trỏ một mã `CF-xx`** — sổ ghi **ai** xác nhận và **ở đâu** (mã ticket +
   mã comment, tin nhắn, biên bản). Không có nơi truy được ⇒ hạ xuống `[assumed]`.
5. Nguồn mâu thuẫn nhau → vào mục **Mâu thuẫn** của thực thể đó. **Không tự chọn một bên.**
   Mâu thuẫn là ứng viên bug hoặc câu hỏi cho BA/PO.
6. Giữ ngắn. Một dòng một sự thật. Dài quá thì tách thực thể mới.

## Nhãn nguồn và ánh xạ sang hợp đồng code

| Nhãn | Nghĩa | Nhãn tương ứng trong `pam.qc_team.conclusions` | Dùng làm expected? |
|---|---|---|---|
| `[confirmed]` | BA/PO/dev xác nhận, có bằng chứng phê duyệt | `VERIFIED_REQUIREMENT` | **Có** |
| `[doc]` | Từ tài liệu **có phê duyệt đúng scope** | `VERIFIED_REQUIREMENT` | **Có** |
| `[doc]` | Từ tài liệu **không có** phê duyệt / sai scope / không rõ hiệu lực | `SOURCE_INFERENCE` | **KHÔNG** |
| `[observed]` | Quan sát thật trên DEV/STG (UI, request/response) có evidence | `OBSERVED_BEHAVIOR` | **KHÔNG** |
| `[code]` | Từ source tham khảo — có thể đã cũ | `SOURCE_INFERENCE` | **KHÔNG** |
| `[assumed]` | QC suy đoán, chưa kiểm chứng | `HYPOTHESIS` | **KHÔNG** |

`[observed]` trả lời **"hệ thống đang làm gì"**, không trả lời **"hệ thống phải làm gì"**. Quan sát
As-Is không tự biến thành To-Be. Mọi `[assumed]` phải có một câu hỏi mở hoặc một case kiểm chứng
đi kèm — `[assumed]` nằm im là nợ.

Ba luật nữa cho `[observed]`, vi phạm là sinh ra kết luận sai mức độ:

1. **Phạm vi đã đo là một phần của sự thật.** Hành vi đo trên **một** endpoint / một kênh / một
   loại đối tượng **không phải** luật của cả thực thể. Dòng `[observed]` phải nói rõ đo ở đâu
   (endpoint nào, App hay Portal, loại đơn/phiếu nào, tầng API hay UI). Thiếu phạm vi thì dòng đó
   vô dụng và dễ bị đọc thành luật chung.
2. **Quan sát ≠ hành vi đúng.** Một hành vi quan sát được mà chưa có nguồn có thẩm quyền nói nó
   đúng thì **không được viết như rule**. Nó đi vào mục **Mâu thuẫn** (nếu lệch tài liệu) hoặc
   **Câu hỏi mở** (nếu tài liệu im lặng) — kể cả khi trông có vẻ hợp lý.
3. **`[observed]` cũ hơn build hiện tại là STALE.** Sổ bằng chứng ghi build/phiên bản lúc đo. Trước
   khi dựa vào một dòng `[observed]` đo trên build cũ hơn build đang test: **kiểm lại**, hoặc dùng
   nó như `[assumed]`. Không dùng một quan sát cũ làm expected cho một build mới.

## Sổ bằng chứng

Mọi `[observed]` và `[confirmed]` trong file trỏ về đây. Giữ sổ **ngắn**: một dòng một lần đo, và
cột *Phạm vi đã đo* là cột quan trọng nhất.

| Mã | Ngày | Môi trường | Build / phiên bản | Bằng chứng | Phạm vi đã đo |
|---|---|---|---|---|---|
| `EV-01` | `<YYYY-MM-DD>` | `<STG / DEV + vai>` | `<commit / build id / ngày deploy>` | `<đường dẫn report, run id, file payload, ảnh>` | `<endpoint / kênh / loại đối tượng / tầng API hay UI>` |

### Sổ xác nhận CF

Mọi mã `CF-xx` của dự án nằm ở bảng này. Bản đồ của dự án chưa có mục này ⇒ **tạo mục khi phát sinh
`CF-` đầu tiên**, đúng các cột dưới đây.

| Mã | Ngày | Ai xác nhận | Ở đâu | Nội dung |
|---|---|---|---|---|
| `CF-01` | `<YYYY-MM-DD>` | `<BA / PO / dev — nêu vai>` | `<mã ticket + mã comment / tin nhắn / biên bản>` | `<…>` |

Bằng chứng phải **truy được**: đường dẫn trong repo dự án, hoặc mã run + mã comment. "Đã test rồi",
"phiên trước thấy" không phải bằng chứng.

## Chỉ mục thực thể

| Mã | Thực thể | Giá trị? | Độ chín | Cập nhật |
|---|---|---|---|---|
| E-01 | `<thực thể>` | có/không | sơ khai / dùng được / vững | `<YYYY-MM-DD>` |

- **Giá trị?** — thực thể có mang giá trị kinh tế hay quyền không (tiền, xu/điểm, voucher, tồn kho,
  công nợ, quyền truy cập). **Cột này được code đọc**: `qc_harness/qc_team/routing.py:impact_depth()` tra
  đúng mã `E-xx` ở bảng này để chọn mức phân tích ảnh hưởng — **có ⇒ `FULL`**. Viết `có` hoặc
  `không`; ô để trống hoặc viết khác hai giá trị đó bị tính là **có**. Vì vậy bảng chỉ mục không
  phải trang trí: thiếu một thực thể ở đây là bước phân tích phải đoán bằng từ khoá.
- **Độ chín** — *sơ khai*: mới có nguồn tạo và điểm lưu · *dùng được*: đã đủ điểm tiêu thụ và
  invariant để sinh case · *vững*: invariant đã được kiểm bằng số thật ít nhất một lần.

---

## E-01 `<tên thực thể>`

**Một câu nó là gì:** `<…>` `[nhãn]`

### Nguồn tạo / thay đổi

| Nguồn | Kênh | Ghi chú | Nhãn |
|---|---|---|---|
| `<màn hình / API / job / hệ thống ngoài>` | `<App / Portal / CMS / webhook / cron>` | `<…>` | `[…]` |

### Xử lý — rule biến đổi

| Rule | Nội dung | Nhãn |
|---|---|---|
| `<R-01>` | `<tính giá / phân bổ / làm tròn / hoàn trả / trần - sàn>` | `[…]` |

Làm tròn và thứ tự phép tính ghi **rõ bằng số**, không ghi "tính theo tỉ lệ".

### Lưu trữ

| Nơi lưu | Trường quan trọng | Lấy từ đâu | Nhãn |
|---|---|---|---|
| `<bảng / ledger / document>` | `<field: ý nghĩa>` | `<DB / response của API nào>` | `[…]` |

Không có DB thì lấy tên trường từ **response API thật** và ghi rõ endpoint.

### Điểm tiêu thụ — ai đọc dữ liệu này

| Điểm tiêu thụ | Loại | Phải khớp cái gì | Nhãn |
|---|---|---|---|
| `<màn hình / báo cáo / app khác / thông báo / đối soát / bên thứ 3>` | `<UI / report / export / notify / integration>` | `<…>` | `[…]` |

**Đây là mục quan trọng nhất của file.** Bộ test case phải có case ở **mọi dòng** trong bảng này —
đó là định nghĩa của "chức năng kề" khi thiết kế regression.

### Thao tác ảnh hưởng

| Thao tác | Dữ liệu này đổi thế nào | Đã kiểm? | Nhãn |
|---|---|---|---|
| tạo | `<…>` | `<có / chưa>` | `[…]` |
| sửa (tăng) | `<…>` | | |
| sửa (giảm) | `<…>` | | |
| tách | `<phân bổ theo gì? làm tròn số lẻ vào đâu?>` | | |
| gộp | `<…>` | | |
| huỷ một phần | `<…>` | | |
| huỷ toàn bộ | `<…>` | | |
| hoàn / đổi trả | `<…>` | | |

Ô trống **không phải là "không áp dụng"** — là chưa biết. Thao tác không tồn tại thì ghi
`không có thao tác này [nhãn]`.

### Invariant — luật bảo toàn

| Mã | Invariant | Kiểm bằng cách nào | Nhãn |
|---|---|---|---|
| `<I-01>` | `<tổng phần con = phần gốc>` | `<so số ở đâu với ở đâu>` | `[…]` |
| `<I-02>` | `<tổng hoàn ≤ tổng đã dùng>` | | |

Invariant là **expected result của mọi case** chạm thực thể này. Viết dạng **so sánh được bằng số**.

**Dùng lại mã invariant dự án đã có** (trong test plan, suite đối soát, script) thay vì tự đặt bộ
mới — hai bộ mã song song cho cùng một luật là nguồn sai sót. Chỉ đánh mã mới cho invariant thật sự
chưa ai viết, và ghi rõ nó là mới.

### Mâu thuẫn

| Mã | Nguồn A nói | Nguồn B nói | Trạng thái |
|---|---|---|---|
| `<X-01>` | `<doc: …>` | `<observed: …>` | `ứng viên bug` / `cần BA chốt` |

### Câu hỏi mở

| Mã | Câu hỏi | Hỏi ai | Chặn cái gì |
|---|---|---|---|
| `<Q-01>` | `<…>` | `BA / PO / dev` | `<case nào đang Blocked vì thiếu câu trả lời này>` |
