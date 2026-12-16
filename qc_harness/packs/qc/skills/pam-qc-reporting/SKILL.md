---
name: pam-qc-reporting
description: Chuẩn đầu ra QC — mẫu comment kết quả test (PASS/FAIL), khối báo lỗi (tái hiện, thực tế/mong đợi, tần suất, nguyên nhân), bug log có mục Ảnh hưởng + Đề xuất kiểm tra sau fix, luật ảnh bằng chứng (khoanh đỏ + nhãn vàng) và hàm vẽ khoanh cho Playwright. Dùng trước khi ghi bất kỳ comment/bug/report nào lên tracker hoặc gửi cho dev. English - QC output standard - test-result comment, failure block, bug log with impact section, annotated screenshot evidence.
---

# Báo cáo QC — mẫu và luật

Áp cho mọi thứ người khác sẽ đọc: comment kết quả, bug, tóm tắt cho lead/PO. Thiếu phần bắt buộc ⇒
**chưa gửi**. Chỉ dùng claim có bằng chứng; không đổi verdict khi soạn lại.

## 1. Bằng chứng = ảnh chụp màn hình đã khoanh

- Mỗi case FAIL tối thiểu **một ảnh**; tên ảnh nói được nội dung: `<KEY>_<TC>_<điều thấy>.png`.
- **Khoanh đỏ đúng chỗ lỗi + nhãn nền vàng ngay trên ảnh**, ghi lỗi gì và số đúng phải là bao nhiêu
  ("LỖI: điểm 36.000 = 45% tiền hàng 80.000, trần 30% = 24.000"). Giá trị dùng để đối chứng khoanh
  **xanh**. Vẽ trong trang trước khi chụp — hàm `mark()` ở
  [references/evidence-mark.ts](references/evidence-mark.ts). Ảnh trơn không khoanh = chưa đạt.
- Lỗi chỉ thấy ở API ⇒ chụp **màn UI đang hiển thị đúng dữ liệu sai đó**; JSON là phụ lục, không
  thay ảnh.
- Comment ghi **tên ảnh + ảnh chứng minh gì**, ví dụ:
  "`SHOP-12_TC-03_points.png` — panel thanh toán: điểm 36.000, tiền hàng 80.000".
- **Không bao giờ** ghi đường dẫn máy local (`/Users/…`, `projects/…`, `reports/…`) làm bằng chứng:
  người đọc không mở được. Đường dẫn local chỉ dùng trong tiến độ, log, report nội bộ.
- Chưa đính kèm được ảnh lên ticket ⇒ chưa ghi comment kết quả; báo danh sách ảnh cần đính kèm.

## 2. Mẫu comment kết quả test

```
### Kết quả test: PASS|FAIL

**Môi trường:** STAGING — <host> · **Tài khoản/vai:** <vai, chi nhánh — không ghi mật khẩu>
**Build/phiên bản:** <commit | build id | ngày deploy>
**Thời điểm:** <YYYY-MM-DD HH:mm>

| TC | Nội dung | Kỹ thuật | Kết quả |
|---|---|---|---|
| TC-01 | ... | BVA | PASS |
| TC-02 | ... | negative | FAIL |

**Bằng chứng (ảnh đính kèm):** `<tên ảnh>` — <ảnh chứng minh gì>; …
**Kết luận:** <1–2 câu. FAIL thì nói rõ sai ở đâu so với AC nào>
```

## 3. FAIL — khối báo lỗi (dev đọc xong làm lại được ngay, không phải hỏi)

```
### Các bước tái hiện
**Tiền điều kiện:** <tài khoản/vai, chi nhánh, dữ liệu cần có — vd. khách có ≥ Y điểm>
1. <thao tác cụ thể trên màn nào, bấm gì, nhập gì>
2. …
**Kết quả thực tế:** <thấy gì, số liệu cụ thể — kèm tên ảnh>
**Kết quả mong đợi:** <đúng phải là gì — theo AC/tài liệu nào>
**Tần suất tái hiện:** <n/m lần, trên những đối tượng nào>

### Nguyên nhân
<khoanh vùng bằng request/response thật: endpoint nào, field nào sai, sai ở bước nhập | xử lý |
lưu | hiển thị. Chưa xác minh tới code thì ghi rõ "nghi ngờ", không khẳng định.>
```

Chỉ có đường API ⇒ ghi đúng request (method, endpoint, field quan trọng của body) như một bước.

## 4. Bug log — thêm hai mục bắt buộc

Hai mục này là kết quả 5 câu hỏi của skill `pam-qc-data-impact`. Thiếu ⇒ bug chưa log được.

```
## Ảnh hưởng
*Dữ liệu sai:* <trường nào, đang là gì, đúng phải là gì — theo nguồn nào>
*Sai từ điểm nào:* <lúc nhập | xử lý | lưu | chỉ hiển thị> — khoanh vùng bằng request/response thật
*Phạm vi đã đo:* <endpoint | kênh | loại đối tượng | tầng API hay UI>
*Đã chảy tới đâu:* <từng điểm tiêu thụ: màn khác, báo cáo, export, app khác, ví, công nợ, đối
soát, thông báo, bên thứ 3 — mỗi điểm "đã ảnh hưởng" hoặc "chưa kiểm">
*Bản ghi cũ:* <tự đúng lại sau fix | cần dev xử lý dữ liệu — nêu rõ, không gộp vào "đã fix">

## Đề xuất kiểm tra sau fix
<liệt kê cụ thể từng điểm tiêu thụ và từng thao tác cần test lại. Không viết "test lại chức năng
liên quan">
```

Hai luật:

- Không có nguồn có thẩm quyền nói giá trị đúng phải là gì ⇒ **khác biệt chưa rõ đúng sai**, chưa
  phải bug. Ghi thành câu hỏi cho BA/PO.
- Hành vi đo trên **một** endpoint không phải luật của cả nghiệp vụ. Ghi phạm vi đã đo, nếu không sẽ
  kết luận sai mức độ.

## 5. Tóm tắt có tiền / số liệu

Report về tiền, điểm, tồn kho: liệt kê **mọi case, cả case chưa test** (ghi NOT_RUN + lý do); mỗi
case trình bày luồng giá trị từng bước — **đúng phải là** vs **thực tế** vs **chênh bao nhiêu**.
Kết luận đặt **đầu** báo cáo. Còn đường giả lập/API để đo thì chưa được kết luận BLOCKED.

## 6. Sau khi ghi

- Đọc lại comment trên tracker: vỡ định dạng (bảng, code, ký tự đặc biệt) thì sửa ngay.
- Đổi trạng thái ⇒ người nhận đúng (FAIL ⇒ dev đã fix); không gán được ⇒ báo user tên người cần gán.
- Sửa nội dung card do người khác viết ⇒ thêm một comment ngắn nêu đã sửa gì và vì sao.

## Checklist

- [ ] Môi trường, tài khoản/vai (không mật khẩu), build, thời điểm
- [ ] Bảng case có kỹ thuật + kết quả từng case
- [ ] Ảnh đã khoanh + nhãn, đã đính kèm; comment ghi tên ảnh + chứng minh gì
- [ ] Không có đường dẫn local, secret, host production
- [ ] FAIL: tái hiện, thực tế/mong đợi có nguồn, tần suất, nguyên nhân
- [ ] Bug: Ảnh hưởng + Đề xuất kiểm tra sau fix
