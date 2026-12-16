# Bảng "Vùng chạm" (bước 6c.1) — MẪU

Phần tách ra từ `SKILL.md`: chỉ mẫu và ví dụ. Luật bắt buộc nằm ở `SKILL.md`; mâu thuẫn thì `SKILL.md` thắng.

Ghi vào test plan, sau review nhánh (5.2) và impact analysis (5.4), trước khi chạy hồi quy.

| Bên tiêu thụ (tính năng / màn) | Tiêu thụ cái gì (hàm · endpoint · field · cấu hình · thực thể `E-xx`) | Nguồn | Vùng `Z-…` | Bug đã đóng / case sẽ chạy lại |
|---|---|---|---|---|
| Xuất kho (màn Phiếu xuất) | hàm tính giá vốn bình quân | bảng nơi gọi 5.2 | Z-STOCK-OUT | PROJ-101, PROJ-102 |
| Báo cáo tồn | field tồn đầu kỳ (`E-04`) | data-flow map | Z-STOCK-REPORT | PROJ-103 |
| Đơn hàng (card khác, PASS 12 ngày trước) | endpoint cập nhật đơn | giao tập chạm 6c.2 | Z-ORDER | PROJ-120 / TC-05 |

Dưới bảng, ghi các dòng loại để reviewer soát:

```
đã loại: PROJ-104 — cùng màn nhưng kịch bản không đi qua hàm đã sửa
PROJ-090: không giao — đã so bảng nơi gọi, data-flow map, sổ vùng
```

Không xác định được bên tiêu thụ (không có bảng nơi gọi và không có data-flow map):

```
bên tiêu thụ: chưa xác định — thiếu bảng nơi gọi và data-flow map
câu hỏi dev: ngoài <tính năng>, còn nơi nào đọc/ghi <hàm/cấu hình>?
```
