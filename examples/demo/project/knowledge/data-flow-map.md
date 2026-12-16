# Data flow map — DEMO (rút gọn)

| Mã | Thực thể | Giá trị? | Nguồn | Lưu ở | Điểm tiêu thụ |
|---|---|---|---|---|---|
| E-01 | Coupon (mã, mức giảm, đơn tối thiểu) | **có** | cấu hình | bảng coupon | CP-1 |
| E-02 | Tổng tiền đơn | **có** | tính khi áp coupon | đơn hàng | CP-1, CP-2 |

| Mã | Điểm tiêu thụ | Kênh |
|---|---|---|
| CP-1 | Màn thanh toán — dòng "Giảm giá", "Tổng" | Web |
| CP-2 | Chi tiết đơn sau khi đặt | Web |

Invariant: `INV-1: tổng = tiền hàng − giảm giá`, `INV-2: giảm giá = mức giảm của coupon khi đơn ≥ tối thiểu`.
