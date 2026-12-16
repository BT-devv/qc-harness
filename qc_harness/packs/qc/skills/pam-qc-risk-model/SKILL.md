---
name: pam-qc-risk-model
description: Lập và cập nhật sổ rủi ro của một dự án (hạng RR1–RR4 cho từng tính năng), chấm theo Tác động trước rồi dấu hiệu khả năng vỡ, có sàn cứng và trần phân bố, kèm nguồn cho từng điểm; agent đề xuất, người duyệt. Dùng khi dự án chưa có sổ, khi gặp tính năng chưa có trong sổ, khi có dấu hiệu làm đổi hạng (bug mới, code đổi, tích hợp mới), hoặc khi user nói "chấm rủi ro", "sổ rủi ro", "risk register". English - build and maintain a per-feature risk register (RR1–RR4) with sourced scores and human approval.
---

# Sổ rủi ro của dự án

Sổ rủi ro là **nguồn duy nhất** của hạng `RR1`–`RR4`. Thiết kế case, test-card, thực thi và code đều
**tra** hạng từ sổ; không ai tự khai hạng lúc đang làm việc. Skill này chỉ làm một việc: lập và giữ
sổ đúng.

| Thứ | Ở đâu |
|---|---|
| Công thức, sàn cứng, trần phân bố, độ sâu tối thiểu theo hạng | [references/risk-model.md](references/risk-model.md) — **đọc trước khi chấm** |
| Sổ của dự án | `<thư mục dự án>/knowledge/risk-register.md` |
| Kiểm kê tính năng (danh sách dòng của sổ) | `<thư mục dự án>/knowledge/feature-inventory.md` |
| Kỹ thuật tham khảo | skill `risk-based-testing` (nếu có) |

## Khi nào dùng

| Tình huống | Việc |
|---|---|
| Dự án chưa có sổ | Lập sổ đầy đủ (mục dưới) |
| Gặp tính năng chưa có trong sổ | Coi là `RR1` ngay; thêm một dòng đề xuất |
| Bug mới vào vùng đã có bug, code vùng vừa đổi, thêm tích hợp ngoài | Chấm lại dòng đó, đề xuất |
| Bug lọt ra môi trường thật ở một tính năng | Chấm lại dòng đó, ghi bug làm nguồn |
| Người làm việc thấy hạng có vẻ sai | Vẫn dùng hạng trong sổ; đề xuất chấm lại qua skill này |

## BẮT BUỘC 1 — Lập sổ

1. Tạo `<thư mục dự án>/knowledge/risk-register.md` theo bố cục ở
   [references/risk-model.md](references/risk-model.md) mục "Bố cục sổ". Cột riêng của dự án thêm vào cuối.
2. **Dòng của sổ = tính năng trong kiểm kê tính năng** (một nhóm thao tác trên cùng một thực thể dữ
   liệu, mã `F-xx`). Chưa có kiểm kê thì lập danh sách tính năng từ tài liệu, swagger/bundle và đi thật
   trên UI (`pam-qc-exploration`); ghi rõ nguồn của danh sách. Đừng chấm theo module to (một module có
   cả tính năng RR1 lẫn RR4).
3. Chấm từng dòng: **Tác động** (1–3) trước, rồi **dấu hiệu** khả năng vỡ, áp sàn cứng, áp trần phân
   bố, ra hạng.
4. **Mỗi điểm có nguồn** viết ra, kiểm được:

   | Cột | Nguồn hợp lệ |
   |---|---|
   | Tác động | thực thể bị chạm (tiền, điểm/ví, voucher, công nợ, tồn kho, đăng nhập, quyền, dữ liệu không hồi được) — dẫn tài liệu hoặc bản đồ dữ liệu |
   | Bug cũ trong vùng | mã bug trên tracker, hoặc thư mục bug của dự án |
   | Code vừa đổi | commit/PR trong 30 ngày (`pam-qc-branch-review`), hoặc ticket dev sang chờ QC |
   | Tích hợp ngoài / bất đồng bộ | bản đồ dữ liệu, tài liệu tích hợp |
   | Tính năng chưa từng test | không có case/report nào trong dự án (ghi đã tra ở đâu) |

   Không có nguồn cho một dấu hiệu ⇒ không cộng điểm cho dấu hiệu đó, và ghi `chưa kiểm: <lý do>`.
   Ngoại lệ một chiều: không xác định được Tác động ⇒ chấm 3 (an toàn), ghi `chưa kiểm`.
5. Ghi ngày chấm và trạng thái dòng: `ĐỀ XUẤT` cho tới khi người duyệt duyệt.

## BẮT BUỘC 2 — Không hạ hạng mà không có người duyệt

- Agent chỉ **đề xuất**; người duyệt (user/PO) duyệt **một lần mỗi dự án** cho bản đầu, rồi duyệt
  từng thay đổi sau đó.
- Dòng còn `ĐỀ XUẤT` ⇒ khi tra hạng coi là **RR1**. Hạ hạng chỉ có hiệu lực sau khi duyệt.
- Nâng hạng có hiệu lực ngay (an toàn hơn), vẫn ghi vào lịch sử đổi hạng và báo trong thẻ kết quả.
- Không sửa, không xoá dòng đã duyệt: ghi dòng thay thế kèm `thay cho <ngày cũ>` và lý do.
- Ghi đè hạng là quyết định của người duyệt, đúng dạng `ghi đè: RRx — <lý do>`; agent không tự ghi đè.

## BẮT BUỘC 3 — Đầu ra và người duyệt

Mỗi lần lập hoặc cập nhật sổ, phần giao việc có:

```
Sổ rủi ro <dự án>: <n> tính năng · RR1 <a> · RR2 <b> · RR3 <c> · RR4 <d> · ĐỀ XUẤT <e> dòng chờ duyệt
Trần RR1: <max(3, ⌈0,3N⌉)> · bị trần đẩy xuống: <k> · dấu hiệu bão hoà: <…|không>
Thay đổi so với bản trước: <tính năng> RR3 → RR1 (bug mới <mã>, code đổi <sha7>) · …
Chưa kiểm: <dấu hiệu nào, ở dòng nào, vì sao>
Cần duyệt: <danh sách dòng ĐỀ XUẤT, hạ hạng ghi trước>
```

"Cần duyệt" vào mục "Cần bạn" của thẻ kết quả. Duyệt xong: đổi trạng thái dòng thành `DUYỆT`, ghi ai
duyệt và ở đâu.

## Luật tra hạng (cho mọi skill khác)

1. Tra hạng từ sổ, chỉ đọc cột `Hạng`. Plan, bộ case và báo cáo chép lại đúng một dòng
   `Hạng RR: RR1 — nguồn: risk-register.md F-01` (thiếu sổ: `Hạng RR: RR1 — nguồn: chưa có trong sổ`).
2. Tính năng chưa có trong sổ ⇒ RR1. Dòng `ĐỀ XUẤT` ⇒ RR1.
3. Task chạm nhiều tính năng ⇒ lấy hạng cao nhất. Không khai được tính năng nào ⇒ RR1 (không đoán
   theo từ khoá để hạ hạng).
4. RR1, RR2 ⇒ task mức `FULL`; RR3, RR4 ⇒ `LIGHT` trừ khi đã là `FULL` vì lý do khác. Không bao giờ
   hạ `FULL` xuống `LIGHT`.

## Không làm

- Không chấm hạng ngay trong bộ case hay test plan.
- Không dùng `P1–P3` (ưu tiên case) hay `R1–R5` (loại rủi ro) thay cho `RR`.
- Không điền hạng `RR` vào trường nào trên tracker.
- Không ghi tên dự án, khách, người, host vào kho phương pháp chung khi rút bài học từ sổ — bài học
  chung đi qua người duyệt.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
