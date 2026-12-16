# Checklist — soát UI/UX khi test màn hình

> Chạy **kèm** khi test một màn hình, không phải một đợt riêng. Phát hiện ở đây là loại **UX**:
> *đúng logic nhưng khó dùng hoặc không nhất quán*. **Không log bug.**
>
> Lệch một nguồn có thẩm quyền thì đó là **BUG**, không phải UX — xem bảng bốn loại trong
> `pam-qc-execution/references/data-driven-execution.md`.

**Mức `LIGHT`:** chỉ chạy các mục liên quan tới **chính màn đang test**. Đừng đi hết checklist cho
một màn chỉ đổi nhãn — giữ nhanh là một yêu cầu, không phải sự dễ dãi.

**Mức `FULL`:** đi hết năm nhóm cho các màn trong phạm vi task.

## 1. Trạng thái

- [ ] **Rỗng** — chưa có dữ liệu: có nói gì không, hay chỉ là một vùng trắng
- [ ] **Đang tải** — có dấu hiệu đang chạy không, hay trông như bị treo
- [ ] **Lỗi** — khi gọi thất bại: màn hình nói gì, có cách thử lại không
- [ ] **Dữ liệu dài** — tên dài, số lớn, chữ nhiều dòng: tràn, cắt mất chữ, hay xuống dòng được
- [ ] **Nhiều item** — danh sách dài: phân trang, cuộn, hay đứng máy

## 2. Nhất quán với màn tương tự trong cùng app

- [ ] **Nút** — cùng hành động thì cùng chữ, cùng vị trí, cùng màu
- [ ] **Định dạng tiền** — dấu phân cách, số lẻ, đơn vị, chỗ đặt đơn vị
- [ ] **Định dạng ngày** — thứ tự ngày/tháng, có giờ hay không, múi giờ
- [ ] **Thuật ngữ** — cùng một thứ thì gọi cùng một tên; đối chiếu với tên trong data flow map

## 3. Thông báo lỗi

- [ ] Nói **nguyên nhân**, không chỉ "có lỗi xảy ra"
- [ ] Nói **cách xử lý** — người dùng làm gì tiếp
- [ ] Không phơi chi tiết kỹ thuật (tên exception, mã nội bộ, câu truy vấn)

## 4. Luồng

- [ ] **Bước thừa** — có bước nào không thêm thông tin gì không
- [ ] **Thao tác nhầm không hoàn tác được** — thao tác nào mất dữ liệu mà không xác nhận, không hoàn tác

## 5. Người dùng có thấy tác động dữ liệu không

Mục quan trọng nhất của checklist này, vì nó nối thẳng với phần còn lại của bộ skill:

- [ ] Thao tác này **đổi dữ liệu gì** — màn hình có cho biết không
- [ ] Số tiền / số dư / số lượng **thay đổi** có hiện ra ngay không, hay phải tự đi tìm màn khác
- [ ] Thao tác chạm tới **điểm tiêu thụ khác** (ví, công nợ, báo cáo) — có nói không

Người dùng không thấy tác động thì họ không phát hiện được cái sai. Một màn hình im lặng về tiền là
một màn hình biến lỗi hệ thống thành thiệt hại của khách.

## Ghi phát hiện

Mỗi phát hiện UX cần **đủ ba thứ**, thiếu thì không ghi được:

| | |
|---|---|
| **Ảnh màn hình** | bắt buộc — "khó dùng" không review được dạng chữ |
| **Mức ưu tiên** | `CAO` / `TRUNG` / `THAP` |
| **Mô tả** | thấy gì, ở đâu, và vì sao nó khó dùng |

Vào mục **UX** của `<thư mục dự án>/reports/<TICKET>-findings.md`. **Không** có mã Jira, **không**
có câu hỏi cho BA/PO — UX là báo cáo cải tiến. Ràng buộc này kiểm ở tầng code.
