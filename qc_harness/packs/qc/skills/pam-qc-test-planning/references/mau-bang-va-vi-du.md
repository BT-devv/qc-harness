# mau bang va vi du

> Phần tách ra từ `SKILL.md`: chỉ ví dụ, mẫu, lệnh dài. Luật BẮT BUỘC và cổng chặn vẫn nằm ở `SKILL.md`; mâu thuẫn thì `SKILL.md` thắng.

## #8 — mẫu bảng nơi gọi theo môi trường

| Nơi gọi | Nhánh test | Nhánh production | Case / lý do loại |
|---|---|---|---|
| duyệt phiếu trả | có | có | TC-01, TC-12 |
| ép hoàn khi sửa giảm phiếu | không | có | Q-02 cho dev + TC-31 `BLOCKED:ENV` — không kiểm được ở môi trường test |
| công cụ chạy tay của quản trị | có | có | loại: chỉ đọc, không gọi nhánh đã sửa |

## BẮT BUỘC 6 — mẫu bảng phần tử quan sát

| Phần tử | Thấy ở đâu | Gắn với | Case / xử lý |
|---|---|---|---|
| OB-1 Nút "Huỷ" trên đơn Đã duyệt | `[observed EV-04]` | không AC nào | DX-02 → TC-14, TC-15 (TENTATIVE) |
| OB-2 Ô lý do | `[observed EV-01]` | AC-1 | TC-03, TC-06 |
| OB-3 Màn "Lịch nghỉ của nhóm" | `[observed EV-07]` | điểm tiêu thụ của đơn nghỉ | TC-11 |
| OB-4 Email báo quản lý | `[observed EV-09]` | không AC nào | OUT: ngoài phạm vi task, đã ghi vào map |

## BẮT BUỘC 7 — mẫu đề xuất DX

```
### DX-02 Huỷ đơn đã duyệt có hoàn số dư không
- Thiếu: AC-4 chỉ cho huỷ khi Chờ duyệt; không nói gì về đơn Đã duyệt.
- Bằng chứng: [observed EV-04] huỷ được, số dư không cộng lại. [doc] AC-6: duyệt thì trừ số dư.
- Đề xuất: cho huỷ và hoàn đủ số đã trừ, đối xứng với AC-6.
- Phương án khác: không cho huỷ đơn đã duyệt.
- Sai thì mất gì: người dùng mất số dư oan, hoặc số dư cao hơn thực tế.
- Mức: CAO (chạm số dư)
- Trạng thái: CHỜ DUYỆT, đang giữ TENTATIVE cho TC-14, TC-15
```

## BẮT BUỘC 8 — mẫu ma trận 14 chiều

| Chiều | Đổi điểm lấy voucher (RR1) | Xem lịch sử điểm (RR2) |
|---|---|---|
| HAPPY | TC-01 | TC-20 |
| ALT | TC-02 | không áp dụng: màn chỉ có một luồng xem |
| NEG | TC-03, TC-04 | TC-21 |
| BVA | TC-05, TC-06 | TC-22 |
| STATE | TC-07 | không áp dụng: không có trạng thái |
| ROLE | TC-08 | TC-23 |
| CONC | TC-09 | không áp dụng: chỉ đọc |
| E2E | TC-10, TC-11 | TC-24 |
| ABUSE | TC-12, TC-13 | TC-25 |
| INTEG | TC-14 | không áp dụng: không gọi bên ngoài |
| TIME | TC-15 | TC-26 |
| LEGACY | DX-04 | TC-27 |
| UX | TC-16 | TC-28 |
| NFR | TC-17 | không áp dụng: ngoài phạm vi ticket, đã ghi ở "Chưa xét" |

## BẮT BUỘC 8 — nhiều tính năng: bảng ngang / bảng dọc

Dự án nhiều tính năng không vừa một bảng thì dùng một trong hai cách (công cụ truy vết, nếu có, gộp được cả hai, qua
nhiều bảng và nhiều file):

- **Tách bảng ngang**: nhiều bảng cùng dạng trên, mỗi bảng một nhóm tính năng (cột). Đặt mã `F-xx` ở
  tên cột (`F-07 Đổi điểm`) để gộp đúng tính năng qua các bảng; không có mã thì gộp theo tên
  cột, nên tên phải giống hệt nhau.
- **Bảng dọc**, mỗi dòng một ô của ma trận:

  | Mã tính năng | Chiều | Case / lý do |
  |---|---|---|
  | F-07 | HAPPY | TC-01 |
  | F-07 | INTEG | không áp dụng: không gọi bên ngoài |

Mỗi tính năng phải có đủ 14 chiều tính gộp mọi bảng; báo chiều thiếu theo từng tính năng.

## BẮT BUỘC 11 — mẫu bảng bên đọc/ghi

Mẫu bảng:

| Bên | Đọc/ghi | Nơi | Nguồn | Chiều → case |
|---|---|---|---|---|
| Màn Cấu hình mốc (bộ A) | ghi | `PUT /gift-config` | data-flow map E-07 | `A sửa → B đọc`: TC-21 (kiểu b) |
| Luồng tạo đơn lẻ (bộ B) | đọc | job `createRetail` @a1b2c3d | `git grep` repo BE | `B sửa → A đọc`: TC-22 (kiểu b, e) |
