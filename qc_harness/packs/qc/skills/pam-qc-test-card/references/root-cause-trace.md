# Truy nguyên nhân gốc bằng git chỉ đọc (bước 7a)

Phần tách ra từ `SKILL.md`: chỉ cách làm. Luật bắt buộc nằm ở `SKILL.md`; mâu thuẫn thì `SKILL.md` thắng.

Chỉ đọc git trên máy: không checkout, pull, merge, reset, commit, push. Muốn code mới nhất thì `git fetch`
trước (qua công cụ fetch chỉ đọc của deployment nếu có).

Đầu vào: `<KEY của fix>` (bug tái phát ⇒ mã bug cũ; retest FAIL ⇒ chính card), giờ QC PASS cũ và giờ
phát hiện lỗi (đọc ở changelog bước 1).

```
# 1. Commit của fix
git -C <repo> log --all --grep='<KEY của fix>' --format='%h %ci %an %s'

# 2. Commit sau giờ QC PASS cũ chạm cùng file của fix
git -C <repo> log --all --since='<giờ QC PASS cũ>' --until='<giờ phát hiện>' --format='%h %ci %an %s' -- <file của fix>

# 3. Fix còn trong nhánh của môi trường không
git -C <repo> branch -r --contains <sha fix>

# 4. Không có commit mang mã ticket ⇒ lọc theo tác giả + khung giờ card ở dev, đọc diff từng ứng viên
git -C <repo> log --remotes --no-merges --author='<git author>' --since='<vào dev>' --until='<sang chờ QC>' --format='%h %ci %s' --shortstat
git -C <repo> show <sha>
```

Đọc kết quả:

| Thấy gì | Mã RC |
|---|---|
| Commit sau PASS xoá/đổi đúng dòng của fix, có mã ticket khác | RC-1 code đè (hoặc RC-2 nếu là thay đổi chủ đích của card khác) |
| Fix còn nguyên, lỗi ở nhánh code mà bộ case không đi qua | RC-3 test thiếu |
| Card khác sửa cùng vùng sau đó mà không chạy hồi quy | RC-4 thiếu hồi quy |
| Fix không có trong nhánh của môi trường đang test | RC-5 fix chưa lên môi trường |
| Requirement đã đổi sau lần PASS | RC-6 requirement đổi |
| Dữ liệu/môi trường khác lần PASS | RC-7 dữ liệu/môi trường |

Dựng một timeline (fix → QC PASS → các commit chạm cùng file → phát hiện lỗi), chụp thành ảnh đính kèm
cùng ảnh bằng chứng UI. Trên tracker chỉ ghi sha7, đường dẫn trong repo và PR — không đường dẫn máy local,
không nêu tên dev khi user chưa duyệt.
