# Bug đã đóng phải được bảo vệ khi vùng code của nó bị sửa lại

> Nguyên tắc chung. Danh sách vùng chạm cụ thể (endpoint, màn hình, bộ test hồi quy) là dữ liệu của
> dự án — **không** ghi vào `pack qc`; nó nằm trong file bài học và bản đồ dữ liệu của từng dự án.

## Vấn đề

Một bug được retest PASS rồi đóng. Vài ngày sau, các card **khác** sửa đúng vùng code đó — mỗi card
được retest theo **đúng câu chữ của chính nó** và cũng PASS. Không ai chạy lại kịch bản của bug cũ.
Bug cũ quay lại trên môi trường thật.

Trong lần xảy ra thật, cả hai đầu cùng đổi sau ngày PASS:

- Back-end thôi làm bước chuyển trạng thái bên trong lệnh lưu.
- Front-end thêm một lệnh chuyển trạng thái riêng nhưng **gọi nhầm chiều**, vì mã trạng thái nội bộ
  đặt tên **ngược** với tên hiển thị. Lệnh nhầm chiều trả thành công mà không làm gì.
- Front-end **nuốt lỗi** của bước chuyển trạng thái và vẫn hiện thông báo thành công.

Người dùng thấy "lưu thành công", nhưng bản ghi vẫn ở trạng thái cũ. Lần retest gốc **không sai** —
nó đúng với build lúc đó. Lỗi nằm ở chỗ **không có gì canh** bug đã đóng khi vùng của nó bị sửa.

## Luật

1. **Hồi quy theo vùng chạm, không theo card, không dừng ở ranh giới tính năng.** Mỗi bug đã đóng gắn
   với một **vùng** (endpoint, màn hình, chuyển trạng thái). Vùng của một card = vùng của tính năng của
   nó **cộng vùng của mọi tính năng khác tiêu thụ cùng thực thể / cấu hình / hàm** mà bản sửa đụng, lấy
   từ bảng nơi gọi (mọi nhánh môi trường, mọi repo) và data-flow map. Đóng card nào chạm vùng đó ⇒ chạy
   lại kịch bản của mọi bug đã đóng trong vùng, ghi kết quả vào chính comment PASS của card đang đóng.
   Bug của tính năng khác chỉ vào khi tính năng đó là bên tiêu thụ **và** kịch bản bug đi qua phần đã
   sửa; "cùng màn" hay "cùng dự án" không đủ. Trần số bug test tay giữ nguyên; bên tiêu thụ nào có bug
   nằm trên đường code bản sửa được giữ một suất trong trần.
1b. **Cổng chéo card.** Card đang đóng chạm hàm/luồng mà card khác đã PASS trong 30 ngày ⇒ chạy lại case
   đã PASS của card đó. Tra bằng: dòng PASS trong progress và log, Jira (card rời trạng thái đang test
   trong 30 ngày), rồi giao tập chạm của hai card theo bảng nơi gọi, data-flow map và sổ vùng.
2. **Bug đã đóng phải để lại một test chạy lại được.** Retest PASS mà chỉ có ảnh chụp thì không bảo
   vệ được gì cho lần sửa sau. Đóng bug ở luồng nghiệp vụ quan trọng ⇒ có một suite tự động (tầng API
   là đủ) nằm trong bộ hồi quy.
3. **Oracle là trạng thái đọc lại, không phải phản hồi.** Kiểm "lưu / chuyển trạng thái thành công"
   bằng cách đọc lại bản ghi (và mọi bản ghi sinh kèm). Thông báo xanh và mã thành công chỉ là thông tin
   phụ — luồng có thể trả thành công mà không làm gì.
4. **Replay đúng traffic hiện tại của client.** Trước khi kết luận ở tầng API, xác định client **đang**
   gửi lệnh nào, body gì (bắt network hoặc đọc bundle). Client có thể đã đổi từ lần đo trước; probe lệch
   body cho ra kết luận sai theo cả hai chiều.
5. **Dữ liệu mới, có đối chứng dương.** Mỗi ca tạo bản ghi mới đi đúng đường người dùng, kèm ít nhất
   một ca đối chứng **phải PASS** trên cùng hạ tầng. Không có đối chứng thì FAIL có thể là lỗi probe.
6. **Bug báo từ môi trường thật mà chỉ verify được ở môi trường test** ⇒ comment PASS ghi rõ phạm vi
   ("verify trên môi trường test, môi trường thật chưa đối chiếu") và luồng cần xem lại sau deploy.
7. **Bug đã đóng tái phát ⇒ so trước/sau trước tiên.** So traffic/bundle của ngày PASS với hiện tại.
   Khác lệnh hoặc khác body ⇒ code đã đổi (hồi quy), không phải lần retest gốc bỏ lọt. Muốn so được thì
   evidence retest phải **giữ lại request/response**, không chỉ ảnh.

## Dấu hiệu nên nghi sớm

- Mã trạng thái nội bộ đặt tên khác/ngược với tên hiển thị.
- Client gọi thao tác ghi với cờ tắt thông báo lỗi, hoặc bọc trong khối bắt lỗi rồi vẫn báo thành công.
- Cùng một thao tác người dùng đi qua **nhiều** đường code khác nhau tuỳ màn hình.
- Vùng code từng lọt dấu vết merge chưa xử lý xong (ký hiệu conflict hiện lên giao diện).

## Checklist khi đóng một card

- [ ] Card này chạm vùng nào? Tính năng nào khác tiêu thụ cùng thực thể / cấu hình / hàm? Vùng đó có bug đã đóng nào không?
- [ ] Card nào khác đã PASS trong 30 ngày chạm cùng hàm/luồng? Đã chạy lại case của chúng chưa?
- [ ] Đã chạy lại test của các bug đó trên build hiện tại, kết quả ghi trong comment PASS
- [ ] Oracle đọc lại trạng thái bản ghi chính và bản ghi sinh kèm, không dựa vào thông báo
- [ ] Probe replay đúng request client hiện tại; có một ca đối chứng PASS
- [ ] Evidence giữ request/response để lần sau so trước/sau
- [ ] Bug đóng mới nhất của card này đã có test vào bộ hồi quy
