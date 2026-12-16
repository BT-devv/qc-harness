# DEMO-1 — Coupon giảm 50.000 cho đơn từ 200.000

**Status:** QC TO DO · **Dev:** dev-a (người chuyển sang QC)

## Mô tả
Khách nhập mã `ALPHA50K` ở bước thanh toán để được giảm giá.

## Acceptance criteria
- AC-1: Đơn có tiền hàng ≥ 200.000 nhập `ALPHA50K` ⇒ giảm đúng 50.000; tổng = tiền hàng − 50.000.
- AC-2: Đơn < 200.000 ⇒ từ chối với lỗi `ERR_MINIMUM_ORDER_NOT_MET`, tổng không đổi.
- AC-3: Mã không tồn tại hoặc đã tắt ⇒ từ chối với `ERR_INVALID_COUPON`.

## Lịch sử trạng thái
- Open → Analyzing → Ready for Dev → In Progress → **QC TO DO** (dev-a)
