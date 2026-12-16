# mau phan giao viec

> Phần tách ra từ `SKILL.md`: chỉ ví dụ, mẫu, lệnh dài. Luật BẮT BUỘC và cổng chặn vẫn nằm ở `SKILL.md`; mâu thuẫn thì `SKILL.md` thắng.

## Phần giao việc — mẫu đầy đủ

```
Rủi ro và thứ tự chạy
  Tính năng chạm: đổi điểm lấy voucher (RR1), lịch sử điểm (RR2) — ví điểm, kho voucher, báo cáo điểm
  5 rủi ro lớn nhất:
    1. Trừ điểm hai lần khi bấm đổi liên tục (CONC) → TC-09
    2. Dùng lại voucher đã đổi (ABUSE, chờ abuse-tester) → TC-12
    3. Đổi quà rồi huỷ đơn gốc mà điểm không hoàn (STATE, E2E) → TC-07, TC-10
    4. Voucher hết hạn đúng nửa đêm vẫn dùng được (TIME) → TC-15
    5. Bản ghi điểm trước đợt đổi cấu trúc hiển thị sai (LEGACY) → DX-04
  Chạy trước: P1 của RR1 (TC-09, TC-07, TC-10, TC-15) → P1 của RR2 → P2 → P3
  Bỏ / để sau và vì sao: NFR tải cao — ngoài phạm vi ticket; UX trên máy tính bảng — chưa có máy ảo
Coverage: AC 6/6 (đủ dương + âm; đạt sàn hạng: RR1 4/4 AC ≥6, RR2 2/2 AC ≥4)
          ma trận chiều: RR1 14/14 (2 không áp dụng) · RR2 14/14 (5 không áp dụng)
          case theo chiều: HAPPY 2 · NEG 3 · BVA 3 · ABUSE 3 · … · tầng: UI 18, API 4, IOS 0
          phần tử quan sát 11/12 (1 OUT) · điểm tiêu thụ 4/4
          TENTATIVE 5 case (DX-01..03) · BLOCKED 1 · kiểm truy vết: sạch (script hoặc đếm tay)
Cần duyệt (2): DX-02 [CAO] huỷ đơn đã duyệt → đề xuất hoàn đủ số dư · DX-03 [VỪA] …
Pam tự chốt (1): DX-01 [THẤP] thông báo khi lý do rỗng → theo thông lệ form
Đã tự thử chạy được (5): TC-03, TC-07, TC-09, TC-12, TC-15 — sửa cả bộ: thiếu "đọc lại ở đâu" ở case E2E
Cấu hình dùng chung (1): danh sách mốc quà — bên A (màn Cấu hình), bên B (luồng tạo đơn lẻ); cả hai chiều TC-21/TC-22, 5 kiểu dữ liệu a–e
Mâu thuẫn và case cũ cần xem lại (0): —
Nghi vấn lỗi thấy khi khám phá (1): hai đơn trùng ngày cùng được duyệt, số dư bị trừ hai lần [observed EV-05]
Đề xuất cho sổ rủi ro (0): —
Chưa xét và lý do: hiệu năng — ngoài phạm vi ticket; ABUSE chưa chạy — phiên không gọi được abuse-tester
```
