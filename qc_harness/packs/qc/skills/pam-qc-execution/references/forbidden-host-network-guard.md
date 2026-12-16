# Guard host bị cấm phải nằm ở tầng network

> Nguyên tắc chung. Danh sách nhãn và host cụ thể là dữ liệu của tổ chức/dự án — **không** ghi vào
> `pack qc`; nó nằm ở bảng môi trường của tổ chức và trong guard của từng dự án.

## Vấn đề

Kiểm môi trường ở tầng **biến môi trường** (đọc `BASE_URL`, kiểm, rồi dừng nếu sai) là cần nhưng
**không đủ**. Nó không thấy ba đường sau:

1. **URL hardcode** thẳng trong một script test
2. **URL dựng động** lúc chạy, từ dữ liệu hoặc từ cấu hình khác
3. **Redirect** từ một host hợp lệ sang host khác

Cả ba đã thật sự dẫn tới môi trường bị cấm trong một đợt khảo sát: có script lấy token từ hệ thống
thật, có ảnh màn hình của hệ thống thật, và một file token của hệ thống thật đi vào git. Guard theo
biến môi trường và theo quy ước đặt tên **đã có** lúc đó, và nó không chặn được.

## Luật

Mỗi dự án có automation phải có guard ở **đúng chỗ request rời máy**, đủ **ba tầng**:

| Tầng | Chặn ở đâu | Phải chặn được |
|---|---|---|
| Trình duyệt | interceptor của mọi request trong browser context | điều hướng, XHR, ảnh, redirect |
| Client HTTP | lớp phát request dùng chung của suite | URL hardcode và URL dựng động |
| Công cụ tải | lớp cấu hình/lib dùng chung của suite tải | host mặc định trong chính file cấu hình |

Và phải thoả:

- **Fail-closed.** Host chưa phân loại thì **dừng**, không phải cảnh báo rồi chạy tiếp. Không có
  giá trị mặc định ngầm cho host.
- **Dừng ngay, không chỉ ghi log.** Ở tầng trình duyệt: vừa huỷ request vừa làm test fail. Ở tầng
  client và tầng tải: ném lỗi.
- **Một nguồn sự thật cho bộ phân loại.** Chạy nhiều ngôn ngữ (một bản cho test UI, một bản cho
  công cụ tải) thì phải có **test canh hai bản không lệch nhau**.
- **Thông báo nói đúng lý do.** "Host bị cấm vì là hệ thống thật" khác "host chưa khai" khác "môi
  trường tồn tại nhưng hiện không dùng". Gộp cả ba thành "host lạ" làm người đọc nới guard sai chỗ.
- **Nhãn môi trường phải được tôn trọng.** Khi hệ thống thật và môi trường test **dùng chung tên
  miền**, chỉ nhãn mới phân biệt được. Guard chặn theo tên miền sẽ chặn cả môi trường test hợp lệ;
  guard bỏ qua nhãn sẽ cho qua cả hệ thống thật.
- **Không chặn oan.** URL không đi ra mạng (`data:`, `blob:`, `about:`…) phải đi qua, nếu không
  guard sẽ làm chết mọi test và người ta sẽ tắt nó.

## Test bắt buộc

Guard không có test là guard chưa tồn tại. Bộ test phải chứng minh **run dừng**, không phải chỉ
chứng minh hàm trả về đúng:

- [ ] Mỗi nhãn host bị cấm: một URL thật của dự án, khẳng định **ném lỗi**
- [ ] Mỗi tầng trong ba tầng trên: khẳng định **không một request nào được phát**
- [ ] Host chưa khai nhưng "trông giống" môi trường test: vẫn bị chặn
- [ ] Host dùng chung tên miền: có nhãn thì đi được, không nhãn thì bị chặn
- [ ] URL không đi ra mạng: **không** bị chặn
- [ ] Hai bản của bộ phân loại cho cùng kết quả trên cùng tập host
- [ ] Mọi file cấu hình của suite đều đã gắn guard

Bộ test này phải chạy được **không cần credential và không cần browser** — nó là lưới an toàn, phải
chạy được ở mọi nơi, mọi lúc. Config riêng cho nó, tách khỏi config đòi secret.

## Hai điều guard này không làm được

Nói ra để không ai tưởng đã an toàn tuyệt đối:

1. **Script mở browser trực tiếp**, không qua runner của suite, thì không nhận fixture ⇒ không có
   tầng 1. Nó vẫn còn tầng 2 nếu dùng client dùng chung; dùng client riêng thì không còn gì.
   Đây đúng là hình dạng của các script khảo sát một lần đã chạm hệ thống thật.
2. **Lệnh gọi tay** (`curl`, công cụ API, trình duyệt của người) không đi qua code nào cả.

Vì vậy guard trong code là lớp **thứ hai**, không thay thế luật và không thay thế cổng phê duyệt
execution.
