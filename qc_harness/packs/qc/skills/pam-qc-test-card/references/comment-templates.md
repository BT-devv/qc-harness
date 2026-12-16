# Mẫu comment kết quả (bước 7) — ngắn, chi tiết vào file đính kèm

Phần tách ra từ `SKILL.md`: chỉ mẫu. Luật bắt buộc nằm ở `SKILL.md` và skill `pam-qc-reporting`;
mâu thuẫn thì `SKILL.md` thắng. Mẫu viết dạng Markdown; tracker dùng wiki markup thì đổi cú pháp
(tiêu đề, đậm, bảng, ảnh nhúng) theo cấu hình tracker — **không** dán Markdown vào tracker chỉ hiểu wiki.

Ngân sách: PASS ≤ 15 dòng hiển thị, FAIL ≤ 10, BLOCKED vì môi trường ≤ 5.

## Comment PASS

```
### Kết quả test: PASS
Tạo đơn có giảm giá chạy đúng trên UI và API, 14/14 case đạt, hồi quy 5 bug cũ đạt.
**Môi trường:** STG — <host> · **Vai:** <vai, chi nhánh> · **Build:** <sha7 / ngày deploy> · **Lúc:** <YYYY-MM-DD HH:mm>
| TC | Nội dung (trọng tâm) | UI | API |
|---|---|---|---|
| TC-01 | <thao tác ⇒ kỳ vọng, ≤ 12 từ> | PASS@UI | PASS@API |
| TC-02 | ... | PASS@UI | — |
(≤ 8 dòng — case P1)
**Hồi quy:** 5/5 đạt · vùng <Z-… / màn> · bên tiêu thụ: <…> | chưa xác định — <thiếu gì> · card khác 30 ngày: <KEY> | không có — đã tra tiến độ, log, tracker · chưa chạy: không
**Bằng chứng:** <ảnh-1.png> <chứng minh gì> · <ảnh-2.png> <…>
**Đầy đủ 14 case + bảng hồi quy:** <KEY>-ket-qua.md (đính kèm)
```

## File đính kèm `<KEY>-ket-qua.md` (không dán vào comment)

Bảng case đầy đủ (một cột kết quả mỗi tầng, cột Kỹ thuật, cột Trạng thái cho `TENTATIVE` — theo đề
xuất nào — và `BLOCKED (chờ ai, chờ gì)`), dòng *Phạm vi đã đo / chưa kiểm*, và bảng hồi quy:

```
| Bug cũ / case | Nội dung | Cách chạy | Kết quả |
|---|---|---|---|
| PROJ-101 / TC-03 | ... | tự động | PASS@API |
| PROJ-102 / TC-07 | ... | tay | PASS@UI |
| PROJ-120 / TC-05 | ... (card khác, cùng hàm <tên hàm>) | tự động | PASS@API |
| PROJ-103 | ... | — | N/A: <không dựng lại được dữ liệu vì …> |
Chưa chạy: <n bug — lý do (vượt trần 10 case tay)> | không
```

Không có bug đã đóng nào trong vùng ⇒ dòng *Hồi quy* vẫn ghi *bên tiêu thụ* và *card khác…*, bảng trong
file chỉ một dòng `N/A: <lý do>`.

## Comment FAIL

```
### Kết quả test: FAIL
Áp mã giảm giá hai lần liên tiếp thì tổng tiền bị trừ hai lần; 2 lỗi, đã tạo bug con.
**Môi trường:** STG · **Vai:** <vai> · **Build:** <sha7>
- <lỗi 1 bằng chữ người dùng> — PROJ-131
- <lỗi 2> — PROJ-132
**Hồi quy:** 4/5 đạt, 1 FAIL — PROJ-132
**Chi tiết:** <KEY>-ket-qua.md (đính kèm)
```

## Comment BLOCKED vì môi trường

```
### Chưa test được: môi trường STG hỏng
<host> trả 502 từ 09:10 (3 lần thử, cách 5 phút); chưa vào được màn của card. Chưa ghi PASS/FAIL.
**Bằng chứng:** <env-502.png>
Chờ: <người phụ trách môi trường> khôi phục STG — QC test lại ngay khi STG sống.
```
