# Danh mục kẻ gian và sự cố

> Nguồn tình huống cho bốn chiều test `ABUSE` (#9 kẻ gian, lạm dụng), `INTEG` (#10 sự cố tích hợp,
> mạng, bên thứ ba), `TIME` (#11 thời gian) và `LEGACY` (#12 dữ liệu cũ, di trú). Định nghĩa chiều:
> [`knowledge/label-taxonomy.md`](label-taxonomy.md). Tính năng nào phải xét đủ:
> [`knowledge/risk-and-depth-model.md`](risk-and-depth-model.md) (RR1/RR2 bắt buộc).
>
> Danh mục chung, không gắn dự án. Luật nghiệp vụ cụ thể (hoàn bao nhiêu, hết hạn lúc nào) là của
> từng dự án — cột **Câu hỏi kiểm** chỉ hỏi, không trả lời thay.

## BẮT BUỘC — ranh giới an toàn

1. **Chỉ chạy trên môi trường test được phép** (DEV/STG đã khai trong README dự án). Không bao giờ
   trên môi trường thật, kể cả "thử một lần".
2. **Không dò quét hàng loạt.** Tình huống "dò mã" kiểm **cơ chế chặn** bằng một số lần thử nhỏ, đủ
   để thấy có giới hạn hay không (vd. vượt ngưỡng khoá + 2). Không chạy từ điển, không thử toàn bộ
   không gian mã.
3. **Không tấn công từ chối dịch vụ**, không bắn tải để làm sập, không gửi spam thật tới số điện
   thoại/email người thật. Kiểm giới hạn gửi lại bằng tài khoản test và số lần nhỏ.
4. **Không chạm dữ liệu người thật.** Đổi ID sang "của người khác" nghĩa là sang **tài khoản test thứ
   hai** do mình dựng.
5. **Chỉ vai `abuse-tester` chạy** các tình huống chiều `ABUSE`. Vai khác gặp tình huống `ABUSE` thì
   ghi lại và chuyển, không tự chạy.
6. Phát hiện từ đọc code chỉ là giả thuyết; kết luận cần tái hiện có bằng chứng như mọi bug khác.

## Cách dùng

0. **Lọc nhanh trước khi thiết kế** — để ước lượng số case cần bù không bị phồng. Với cả dự án (hoặc
   cả tính năng), đi 13 nhóm dưới đây, mỗi nhóm hỏi một câu: *sản phẩm/phase này có thực thể đó
   không?* (tra kiểm kê tính năng và bản đồ dữ liệu). Không có ⇒ ghi ngay một dòng
   `AF-<nhóm>-*: không áp dụng — <lý do>, nguồn <…>` (cách ghi ở bước 2). Số tình huống **áp được** =
   tổng số dòng của các nhóm còn lại; đó là trần của thành phần `A` trong công thức ước lượng số case
   cần bù (`risk-and-depth-model.md` mục 4.3). `A` thật chỉ đếm sau bước 2, khi từng dòng đã được xét.
1. **Chọn thực thể** mà tính năng chạm (một tính năng thường chạm 2–4 nhóm dưới đây). Tra bản đồ dữ
   liệu của dự án: thực thể có cột *Giá trị? = có* thì nhóm tương ứng **bắt buộc** đọc.
2. Với **mỗi dòng** trong nhóm đã chọn, kết thúc ở **đúng một** trong bốn chỗ:
   - **case** — ghi mã case và trích mã tình huống, vd. `TC-APP-DOIQUA-021 (AF-VI-01)`;
   - **`không áp dụng: <lý do kiểm được>`** — vd. `AF-VC-02 không áp dụng: voucher gán theo tài
     khoản, không có mã nhập tay`;
   - **câu hỏi** — luật đúng chưa có nguồn ⇒ đề xuất `DX` hoặc câu hỏi `Q-`, case `TENTATIVE`;
   - **`ngoài phạm vi thay đổi → chuyển hồi quy: <vùng>`** — tình huống áp được cho thực thể nhưng
     không nằm trên đường mà thay đổi đang test chạm tới (không đi qua phần đã sửa, không đổi dữ liệu
     phần đã sửa ghi ra). Không viết case mới; ghi vùng hồi quy để `regression-runner` xét theo sổ,
     vd. `AF-VC-04 ngoài phạm vi thay đổi → chuyển hồi quy: vùng áp mã ở bước thanh toán`. Không dùng
     để né: tình huống chạm phần đã sửa hoặc nơi gọi của nó thì phải về một trong ba chỗ trên.
   **Cả nhóm không áp dụng** — sản phẩm hoặc phase **không có** thực thể đó (vd. không có điểm thưởng,
   không có thanh toán qua cổng): ghi **một dòng** thay cho từng tình huống:
   `AF-<nhóm>-*: không áp dụng — <lý do kiểm được>, nguồn <tài liệu/bản đồ dữ liệu/kiểm kê tính năng>`,
   vd. `AF-GT-*: không áp dụng — sản phẩm không có chương trình giới thiệu, nguồn kiểm kê tính năng
   (không dòng nào chạm giới thiệu) + FRS v1.2 mục Ngoài phạm vi`. Chỉ dùng khi **cả** thực thể không
   có; thực thể có mà vài tình huống không áp thì vẫn ghi từng dòng.
3. Tình huống gợi ra ý mới cho dự án ⇒ thêm vào case của dự án. Ý **chung** cho mọi hệ thống ⇒ đề
   xuất bổ sung danh mục này (qua người duyệt), không tự sửa.
4. Mỗi tình huống `ABUSE` khi chạy phải có **đối chứng dương** (luồng hợp lệ cùng dữ liệu thành
   công) — không có đối chứng thì "bị chặn" có thể chỉ là probe sai.

Đọc bảng:

- **Chiều**: `ABUSE` · `INTEG` · `TIME` · `LEGACY`. Dấu **NB** = nhân viên **nội bộ** gian lận.
- **Câu hỏi kiểm**: hệ thống đúng phải thế nào — viết dạng câu hỏi để biến thành expected khi đã có
  nguồn có thẩm quyền.
- **Dấu hiệu nên nghi**: điều thấy được trên giao diện, request, code hay tài liệu khiến tình huống
  này đáng chạy trước.

Mục lục: [VI điểm/xu/ví](#vi--điểm-xu-ví) · [VC voucher/mã](#vc--voucher-mã-giảm-giá) ·
[DH đơn hàng/thanh toán](#dh--đơn-hàng-và-thanh-toán) · [HT hoàn/huỷ/đổi trả](#ht--hoàn-huỷ-đổi-trả) ·
[TK tài khoản/OTP/phiên](#tk--tài-khoản-otp-phiên-đăng-nhập) · [QV quyền/vai](#qv--quyền-và-vai) ·
[KHO tồn kho](#kho--tồn-kho) · [CA ca/két](#ca--ca-làm-việc-và-két-tiền) ·
[GT giới thiệu](#gt--giới-thiệu) · [HG hạng thành viên](#hg--hạng-thành-viên) ·
[TB thông báo](#tb--thông-báo) · [DB đồng bộ giữa hệ thống](#db--đồng-bộ-giữa-các-hệ-thống) ·
[BC báo cáo/đối soát](#bc--báo-cáo-và-đối-soát)

---

## VI — Điểm, xu, ví

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-VI-01 | ABUSE | Tiêu hai lần song song | Gửi hai lệnh đổi/tiêu cùng lúc khi số dư chỉ đủ một lần | Đúng một lệnh thành công? Số dư có xuống âm không? Lệnh kia bị từ chối với thông báo rõ? | Kiểm số dư và trừ số dư là hai bước tách rời; không khoá theo ví |
| AF-VI-02 | ABUSE | Số âm, số lẻ, số cực lớn | Gửi số điểm âm để được cộng, số lẻ, số vượt giới hạn kiểu dữ liệu | Server từ chối trước khi ghi? Phần lẻ làm tròn theo luật nào, ai được lợi? Số cực lớn có tràn thành âm? | Chỉ chặn ở ô nhập trên giao diện; trường số không có min/max trong API |
| AF-VI-03 | ABUSE | Tích xong rồi huỷ/hoàn | Mua, nhận điểm, tiêu điểm ngay, rồi huỷ đơn gốc | Điểm đã tích có bị thu hồi? Đã tiêu hết thì số dư âm, ghi nợ hay chặn huỷ — nguồn nào nói? | Luồng huỷ không đọc ví; điểm cộng ngay lúc tạo đơn thay vì lúc hoàn tất |
| AF-VI-04 | ABUSE | Đổi ID ví/khách trong request | Thay mã khách trong body bằng mã tài khoản test thứ hai để tiêu điểm của người đó | Chủ ví lấy từ phiên đăng nhập hay từ body? Trả lỗi quyền hay vẫn trừ? | Request mang mã khách dạng số tăng dần; API dùng chung cho app khách và quản trị |
| AF-VI-05 | ABUSE | Chuyển/tặng điểm vòng tròn | Chuyển qua lại giữa nhiều tài khoản để vượt hạn mức hoặc làm tròn có lợi mỗi lần | Có hạn mức theo ngày/tài khoản? Tổng điểm toàn hệ thống có bảo toàn sau vòng? | Phí/làm tròn mỗi lần chuyển; không giới hạn số lần |
| AF-VI-06 | ABUSE · NB | Nhân viên cộng điểm tay cho người quen | Dùng chức năng điều chỉnh tay cộng điểm không có giao dịch gốc | Điều chỉnh tay có bắt buộc lý do, người duyệt khác người tạo, nhật ký ai/lúc nào? Có hạn mức theo vai? | Màn điều chỉnh chỉ có ô số và nút lưu; không có lịch sử điều chỉnh |
| AF-VI-07 | TIME | Tiêu đúng lúc lô điểm hết hạn | Tiêu điểm vào giây cuối của hạn; hoặc chỉnh giờ thiết bị lùi lại | Hết hạn tính theo giờ server, múi giờ nào? Thứ tự trừ lô (gần hết hạn trước?) có nguồn? Giờ thiết bị có ảnh hưởng? | Thời điểm giao dịch lấy từ client; hạn ghi dạng ngày không có giờ |
| AF-VI-08 | INTEG | Mất mạng sau khi gửi lệnh trừ | Client không nhận phản hồi, tự gửi lại | Lệnh có khoá chống lặp (idempotency)? Gửi lại có trừ lần hai? Client hiển thị gì khi không rõ kết quả? | Nút bấm lại được ngay sau timeout; request không có mã giao dịch phía client |
| AF-VI-09 | LEGACY | Ví tạo trước khi đổi công thức/đơn vị | Số dư và lô điểm cũ đi qua luật mới | Số dư cũ quy đổi thế nào? Lịch sử cũ hiển thị đúng đơn vị? Lô cũ có hạn theo luật cũ hay mới? | Ghi chú phát hành có "đổi tỉ lệ"; không thấy script chuyển dữ liệu |

## VC — Voucher, mã giảm giá

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-VC-01 | ABUSE | Dùng một mã hai lần song song | Hai thiết bị cùng thanh toán với cùng mã dùng một lần | Đúng một đơn được giảm? Đơn kia báo mã đã dùng trước khi thu tiền? | Trạng thái "đã dùng" chỉ ghi sau khi thanh toán xong |
| AF-VC-02 | ABUSE | Dò mã voucher | Thử một số mã theo mẫu đoán được (giới hạn nhỏ, xem ranh giới an toàn) | Mã đủ dài và ngẫu nhiên? Có khoá sau N lần sai? Thông báo có phân biệt "không tồn tại" và "đã dùng"? | Mã ngắn, tuần tự, chứa ngày; không giới hạn thử sai |
| AF-VC-03 | ABUSE | Đổi quà rồi huỷ đơn gốc | Dùng điểm đổi voucher, dùng voucher cho đơn, rồi huỷ đơn để lấy lại cả điểm lẫn voucher | Huỷ đơn có trả voucher? Trả rồi thì điểm có bị hoàn lần nữa? Tổng giá trị nhận lại ≤ đã bỏ ra? | Hai luồng hoàn (voucher, điểm) viết riêng, không nhìn nhau |
| AF-VC-04 | ABUSE | Tách đơn né giới hạn | Tách một giỏ thành nhiều đơn nhỏ để dùng nhiều voucher "mỗi đơn một mã", hoặc né ngưỡng hạn chế | Giới hạn tính theo khách, theo ngày, hay theo đơn — nguồn nào? Tách đơn có bị chặn hoặc tính gộp? | Điều kiện chỉ kiểm trong phạm vi một đơn |
| AF-VC-05 | ABUSE | Cộng dồn khuyến mại cấm cộng dồn | Áp mã thứ hai qua API, hoặc đổi thứ tự áp | Server có kiểm luật cộng dồn, không chỉ giao diện ẩn ô? Thứ tự áp có đổi tổng giảm? | Giao diện chỉ có một ô mã nhưng API nhận mảng |
| AF-VC-06 | ABUSE | Sửa giá trị giảm ở client | Đổi số tiền giảm, phần trăm hoặc mã chương trình trong request | Server tự tính lại mức giảm từ mã, bỏ qua số client gửi? | Request mang sẵn số tiền giảm |
| AF-VC-07 | ABUSE | Áp mã rồi bớt giỏ dưới ngưỡng | Áp voucher "đơn từ X", sau đó xoá bớt món | Voucher có bị gỡ hoặc tính lại khi tổng xuống dưới ngưỡng? | Kiểm ngưỡng chỉ lúc áp mã |
| AF-VC-08 | TIME | Dùng lúc hết hạn | Áp mã lúc 23:59:59 ngày cuối; đơn tạo trước hạn nhưng thanh toán sau hạn | Hạn tính tới thời điểm nào (áp mã, tạo đơn, thanh toán)? Múi giờ? | Hạn lưu dạng ngày; kiểm hạn ở một bước, ghi nhận ở bước khác |
| AF-VC-09 | ABUSE · NB | Nhân viên dùng voucher của khách | Áp voucher của khách vắng mặt vào đơn khác, hoặc tự phát mã cho mình | Voucher gắn khách có bắt buộc xác thực khách (OTP, quét mã)? Phát mã tay có nhật ký và người duyệt? | Voucher tra được theo số điện thoại không cần xác thực |
| AF-VC-10 | LEGACY | Voucher phát hành theo luật cũ | Voucher cũ còn hạn sau khi đổi luật áp dụng | Voucher cũ theo luật cũ hay mới? Hiển thị điều kiện có đúng bản đã phát hành? | Điều kiện voucher không lưu cùng bản ghi mà đọc từ cấu hình hiện tại |

## DH — Đơn hàng và thanh toán

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-DH-01 | ABUSE | Sửa giá, số lượng, mã sản phẩm ở client | Đổi đơn giá, đổi mã sản phẩm sang món rẻ nhưng giữ tên món đắt | Server lấy giá từ danh mục, bỏ qua giá client gửi? Đơn lưu và in đúng món thật? | Request tạo đơn mang đơn giá và thành tiền |
| AF-DH-02 | ABUSE | Số lượng 0, âm, lẻ | Gửi số lượng âm để trừ tổng, số lẻ cho món đếm theo cái | Server từ chối? Món âm có thành "hoàn" ngầm? | Chỉ giao diện có nút +/−; API không validate |
| AF-DH-03 | ABUSE | Gửi đơn hai lần | Bấm đặt hai lần nhanh, hoặc phát lại request tạo đơn | Có tạo hai đơn, trừ hai lần tiền/tồn/điểm? Có khoá chống lặp? | Nút đặt không khoá khi đang xử lý |
| AF-DH-04 | INTEG | Mất mạng giữa lúc thanh toán | Tắt mạng sau khi cổng trừ tiền, trước khi hệ thống nhận kết quả | Tiền đã trừ mà không có đơn thì xử lý sao (đối soát, tự hoàn)? Người dùng thấy gì khi mở lại? | Không có trạng thái "chờ xác nhận thanh toán" |
| AF-DH-05 | INTEG | Tắt app giữa luồng | Đóng app ở bước xác nhận / bước chuyển sang ví điện tử | Đơn treo ở trạng thái nào, bao lâu thì tự huỷ, tồn và voucher giữ chỗ có được nhả? | Đơn "chờ thanh toán" không có hạn |
| AF-DH-06 | INTEG | Bên thanh toán trả chậm | Kết quả thanh toán về sau khi đơn đã tự huỷ vì quá hạn | Đơn đã huỷ nhận tiền thì sao: mở lại, hoàn tiền, hay ghi treo chờ đối soát? | Job huỷ đơn quá hạn chạy độc lập với callback |
| AF-DH-07 | INTEG | Kết quả thanh toán về hai lần / phát lại cũ | Cổng gửi lại callback, hoặc phát lại một callback cũ | Lần hai có cộng tiền, cộng điểm, gửi thông báo lần nữa? | Xử lý callback không kiểm mã giao dịch đã xử lý |
| AF-DH-08 | ABUSE | Callback giả hoặc sửa số tiền | Gửi kết quả "thành công" tự tạo, hoặc số tiền nhỏ hơn đơn | Chữ ký/nguồn callback có được kiểm? Số tiền nhận có được so với số tiền đơn? | Endpoint callback không xác thực; chỉ đọc cờ thành công |
| AF-DH-09 | ABUSE | Đổi phương thức sau khi hưởng ưu đãi | Áp ưu đãi chỉ dành cho phương thức A, rồi đổi sang phương thức B | Ưu đãi có bị tính lại khi đổi phương thức? | Ưu đãi tính một lần lúc chọn phương thức |
| AF-DH-10 | ABUSE · NB | Sửa đơn sau khi in bill/thu tiền | Thu đủ tiền theo bill, sau đó bớt món trên hệ thống và giữ phần chênh | Sửa đơn đã thu tiền có cần duyệt, có nhật ký, có in lại bill? Báo cáo có thấy chênh? | Đơn đã thanh toán vẫn mở sửa tự do |
| AF-DH-11 | TIME | Đơn qua nửa đêm, cuối tháng | Tạo đơn 23:59, thanh toán 00:01; khuyến mại theo khung giờ | Đơn thuộc ngày/kỳ nào cho doanh thu, khuyến mại, hạn mức ngày? | Thời điểm tạo và thời điểm thanh toán lưu khác nhau, báo cáo dùng lẫn |
| AF-DH-12 | ABUSE | Thanh toán nhiều phương thức, làm tròn | Chia đơn ra nhiều phần nhỏ để mỗi phần làm tròn có lợi | Tổng các phần = tổng đơn? Phần lẻ làm tròn về đâu? | Mỗi phần làm tròn riêng |

## HT — Hoàn, huỷ, đổi trả

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-HT-01 | ABUSE | Hoàn từng phần vượt tổng | Hoàn nhiều lần, mỗi lần một phần, tổng vượt số đã trả | Tổng đã hoàn ≤ tổng đã trả được kiểm ở mỗi lần? | Mỗi lần hoàn chỉ so với giá dòng, không cộng các lần trước |
| AF-HT-02 | ABUSE | Huỷ một phần đơn có voucher/điểm | Huỷ món được phân bổ giảm giá ít, giữ món phân bổ nhiều | Giảm giá phân bổ theo gì? Hoàn bằng tiền hay trả lại điểm/voucher — nguồn nào? | Phân bổ không lưu theo dòng |
| AF-HT-03 | ABUSE | Đổi sang hàng rẻ hơn, nhận chênh bằng tiền mặt | Trả bằng điểm/voucher, đổi hàng rẻ hơn, nhận phần chênh bằng tiền | Chênh lệch hoàn về đúng phương thức gốc? | Màn đổi trả chỉ có một lựa chọn hoàn "tiền mặt" |
| AF-HT-04 | ABUSE | Hoàn hai lần song song | Hai người/hai thiết bị cùng bấm hoàn một đơn | Đúng một lệnh hoàn được ghi? | Trạng thái đơn chỉ đổi sau khi hoàn xong |
| AF-HT-05 | ABUSE | Huỷ đơn ở trạng thái cấm | Gọi thẳng API huỷ cho đơn đã giao / dịch vụ đã dùng | Server chặn theo trạng thái, không chỉ ẩn nút? | Nút ẩn trên giao diện nhưng API huỷ không kiểm trạng thái |
| AF-HT-06 | ABUSE · NB | Huỷ đơn sau khi thu tiền mặt | Thu tiền mặt, huỷ đơn trên hệ thống, giữ tiền | Huỷ đơn đã thu tiền cần lý do và người duyệt? Báo cáo ca có hiện đơn huỷ sau thanh toán? | Huỷ không cần lý do; không báo cáo đơn huỷ theo nhân viên |
| AF-HT-07 | INTEG | Hoàn qua cổng thất bại | Cổng từ chối hoặc không phản hồi lệnh hoàn | Hệ thống ghi "đã hoàn" trước hay sau xác nhận của cổng? Có trạng thái chờ và thử lại? | Trạng thái đổi ngay khi gửi lệnh |
| AF-HT-08 | TIME | Hoàn/đổi trả quá hạn | Yêu cầu hoàn đúng biên hạn đổi trả | Hạn tính từ ngày mua, ngày giao hay ngày kích hoạt? Biên tính đến giờ nào? | Hạn ghi "X ngày" không rõ mốc |

## TK — Tài khoản, OTP, phiên đăng nhập

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-TK-01 | ABUSE | Dò OTP | Thử sai OTP vượt ngưỡng (vài lần, xem ranh giới an toàn) | Có khoá sau N lần sai? OTP có hết hạn? Khoá theo tài khoản hay theo thiết bị? | OTP 4 số, không giới hạn thử |
| AF-TK-02 | ABUSE | Yêu cầu OTP liên tục | Bấm gửi lại nhiều lần để tốn phí tin nhắn hoặc làm phiền | Có giới hạn gửi lại theo thời gian và theo số? Kiểm bằng tài khoản test, số lần nhỏ | Nút gửi lại không có đếm ngược ở server |
| AF-TK-03 | ABUSE | Dùng OTP sai mục đích | Dùng OTP của luồng đăng nhập cho luồng đổi mật khẩu/đổi số điện thoại; dùng lại OTP đã dùng | OTP gắn với mục đích và dùng một lần? | Một endpoint xác minh OTP chung cho mọi luồng |
| AF-TK-04 | ABUSE | Phiên sau đăng xuất / đổi mật khẩu | Dùng lại token cũ sau khi đăng xuất hoặc sau khi đổi mật khẩu ở thiết bị khác | Token cũ bị vô hiệu? Thiết bị khác có bị đăng xuất? | Token sống lâu, không có danh sách thu hồi |
| AF-TK-05 | ABUSE | Nhiều tài khoản cùng một người | Tạo nhiều tài khoản để nhận ưu đãi người mới | Nhận diện trùng theo gì (số điện thoại, thiết bị, thanh toán)? Ưu đãi người mới giới hạn thế nào — nguồn nào? | Ưu đãi chỉ dựa trên "tài khoản mới" |
| AF-TK-06 | ABUSE | Đổi số điện thoại/email sang của người khác | Đổi định danh sang số đang thuộc tài khoản test thứ hai | Có chặn trùng? Có OTP xác minh số mới? Tài khoản kia bị ảnh hưởng gì? | Đổi số không cần OTP số mới |
| AF-TK-07 | ABUSE | Lộ tài khoản tồn tại | Dùng thông báo lỗi đăng nhập/quên mật khẩu để biết số nào đã đăng ký | Thông báo có giống nhau cho có và không có tài khoản? | "Số điện thoại chưa đăng ký" khác "sai mật khẩu" |
| AF-TK-08 | ABUSE | Khoá tài khoản khi phiên đang mở | Quản trị khoá tài khoản trong lúc người dùng đang thao tác | Phiên đang mở bị cắt ở lệnh kế tiếp? Giao dịch đang dở xử lý sao? | Kiểm khoá chỉ lúc đăng nhập |
| AF-TK-09 | LEGACY | Tài khoản di trú | Tài khoản chuyển từ hệ cũ chưa có mật khẩu/OTP; hai bản ghi trùng sau gộp | Lần đầu đăng nhập đi luồng nào? Trùng thì gộp hay chặn, số dư đi về đâu? | Dữ liệu nhập từ file, không có cờ "đã kích hoạt" |

## QV — Quyền và vai

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-QV-01 | ABUSE | Vai thấp gọi thẳng API vai cao | Lấy request của quản lý, phát lại bằng phiên nhân viên | Server kiểm quyền theo vai, không chỉ ẩn menu? Trả lỗi quyền thay vì thực hiện? | Menu ẩn theo vai nhưng mọi API dùng một quyền "đã đăng nhập" |
| AF-QV-02 | ABUSE | Đổi mã chi nhánh/kho trong request | Đổi tham số chi nhánh để xem/sửa dữ liệu chi nhánh không được giao | Phạm vi lấy từ quyền của tài khoản hay từ tham số? | Tham số chi nhánh trên URL; bộ lọc chỉ ở giao diện |
| AF-QV-03 | ABUSE | Tự nâng quyền qua API cập nhật hồ sơ | Thêm trường vai/quyền vào body cập nhật hồ sơ của chính mình | Server bỏ qua trường không được sửa? | API cập nhật nhận nguyên đối tượng |
| AF-QV-04 | ABUSE · NB | Người tạo tự duyệt | Tạo phiếu rồi tự duyệt bằng chính tài khoản | Luật tách nhiệm vụ có được kiểm ở server? Có nguồn nói người tạo không được duyệt? | Nút duyệt hiện cho người tạo |
| AF-QV-05 | ABUSE | Nhân viên đã nghỉ | Tài khoản bị khoá nhưng phiên/token/thiết bị đã đăng nhập vẫn chạy | Khoá có cắt phiên đang mở và thiết bị đã ghi nhớ? | Máy bán hàng giữ phiên nhiều ngày |
| AF-QV-06 | ABUSE | Xuất file vượt phạm vi | Xuất danh sách/báo cáo chứa dữ liệu ngoài phạm vi vai (chi nhánh khác, số điện thoại đầy đủ) | Dữ liệu xuất có lọc theo vai giống màn xem? Trường nhạy cảm có che? | Xuất file gọi API khác với màn xem |
| AF-QV-07 | ABUSE | Đổi vai giữa phiên | Bị hạ vai nhưng không đăng xuất | Quyền cũ còn dính trong token/bộ nhớ đệm bao lâu? | Quyền nằm trong token, token sống lâu |

## KHO — Tồn kho

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-KHO-01 | ABUSE | Hai đơn cùng mua món cuối cùng | Hai phiên đặt cùng lúc khi tồn = 1 | Có bán vượt? Tồn có âm? Đơn thứ hai bị chặn ở bước nào? | Trừ tồn khi giao chứ không khi đặt; không khoá dòng tồn |
| AF-KHO-02 | ABUSE | Giữ hàng để chặn người khác | Đặt nhiều đơn chờ thanh toán để giữ hết tồn | Giữ chỗ có hạn? Hết hạn có nhả tồn? Giới hạn số đơn chờ theo khách? | Đơn chờ thanh toán không bao giờ hết hạn |
| AF-KHO-03 | ABUSE | Sửa phiếu nhập sau khi đã xuất | Giảm số lượng phiếu nhập khi hàng đã bán, làm tồn âm | Phiếu đã có phát sinh sau có được sửa? Sửa có sinh bút toán điều chỉnh thay vì ghi đè? | Phiếu nhập sửa tự do sau khi duyệt |
| AF-KHO-04 | ABUSE · NB | Điều chỉnh tồn che thất thoát | Kiểm kê ghi đè số thực tế, không lý do, không duyệt | Điều chỉnh kiểm kê có lý do, người duyệt, chênh lệch được báo cáo? | Kiểm kê ghi thẳng số tồn mới, không lưu số cũ |
| AF-KHO-05 | ABUSE | Chuyển kho dở dang | Xuất chuyển rồi huỷ phiếu nhận, hoặc nhận hai lần | Hàng trên đường thuộc kho nào? Huỷ giữa chừng có trả về đúng kho? Nhận hai lần có bị chặn? | Xuất và nhập là hai phiếu không ràng buộc |
| AF-KHO-06 | ABUSE | Trả hàng lỗi vào tồn bán được | Trả hàng hỏng và để hệ thống cộng vào kho bán | Hàng trả có phân loại tình trạng, vào kho nào? | Trả hàng luôn cộng vào kho mặc định |
| AF-KHO-07 | INTEG | Đồng bộ tồn với kênh ngoài chậm | Kênh bán ngoài còn hiện tồn cũ, nhận đơn vượt | Đồng bộ bao lâu một lần? Đơn vượt tồn từ kênh ngoài xử lý sao? | Đồng bộ theo lịch, không theo sự kiện |
| AF-KHO-08 | LEGACY | Tồn đầu kỳ di trú, đổi đơn vị tính | Nhập tồn đầu từ hệ cũ; đổi đơn vị (thùng → cái) | Tồn quy đổi đúng? Phiếu cũ hiển thị đơn vị nào? | Đơn vị lưu ở danh mục, không lưu trên phiếu |

## CA — Ca làm việc và két tiền

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-CA-01 | ABUSE · NB | Thu tiền không nhập đơn | Thu tiền mặt của khách nhưng không tạo đơn, két lệch dương | Hệ thống có cách phát hiện (chênh két khi chốt, đơn tạm bị xoá)? | Xoá được đơn tạm không để dấu vết |
| AF-CA-02 | ABUSE · NB | Mở lại ca đã chốt để sửa số | Mở lại ca, sửa đơn/số tiền, chốt lại | Mở lại ca cần quyền gì, có nhật ký? Báo cáo đã gửi có cập nhật hay giữ bản chốt? | Ca chốt rồi vẫn sửa được đơn trong ca |
| AF-CA-03 | ABUSE · NB | Giảm giá tay, huỷ món sau tạm tính | In tạm tính cho khách, sau đó giảm giá tay hoặc huỷ món trước khi chốt | Giảm giá tay có hạn mức theo vai và lý do? Huỷ món sau in có được báo cáo? | Giảm giá tay không giới hạn |
| AF-CA-04 | ABUSE | Chốt ca khi còn đơn treo | Chốt ca khi còn đơn chưa thanh toán hoặc đang chờ cổng | Có chặn hoặc chuyển đơn treo sang ca sau? Doanh thu đơn treo thuộc ca nào? | Chốt ca không kiểm đơn mở |
| AF-CA-05 | ABUSE | Hai thiết bị cùng mở ca một két | Mở cùng ca trên hai máy, chốt ở cả hai | Một két chỉ một ca mở? Chốt hai lần có nhân đôi số? | Ca gắn theo thiết bị, không theo két |
| AF-CA-06 | TIME | Ca qua nửa đêm | Ca 18:00–02:00 | Doanh thu tính cho ngày mở ca hay ngày phát sinh? Báo cáo ngày khớp báo cáo ca? | Báo cáo ngày lọc theo giờ đơn, báo cáo ca theo mã ca |
| AF-CA-07 | INTEG | Máy bán hàng mất mạng rồi đồng bộ lại | Bán khi mất mạng, đồng bộ lại khi có mạng | Đơn có trùng hoặc mất? Giá/khuyến mại lúc mất mạng theo bản nào? Số thứ tự hoá đơn có trùng? | Không có mã đơn sinh ở máy trước khi đồng bộ |

## GT — Giới thiệu

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-GT-01 | ABUSE | Tự giới thiệu chính mình | Dùng tài khoản thứ hai nhập mã giới thiệu của tài khoản thứ nhất | Nhận diện cùng người theo gì? Luật chặn tự giới thiệu có nguồn? | Chỉ chặn trùng mã tài khoản |
| AF-GT-02 | ABUSE | Dò mã giới thiệu | Thử vài mã đoán được (giới hạn nhỏ) | Mã đoán được không (số điện thoại, tên)? Có giới hạn thử? | Mã giới thiệu = số điện thoại |
| AF-GT-03 | ABUSE | Nhận thưởng rồi huỷ đơn đầu | Người được giới thiệu mua, cả hai nhận thưởng, rồi đơn bị huỷ/hoàn | Thưởng có thu hồi? Thưởng chỉ phát khi đơn hoàn tất? | Thưởng phát ngay khi tạo đơn |
| AF-GT-04 | ABUSE | Vòng giới thiệu | A giới thiệu B, B giới thiệu lại A, hoặc chuỗi dài để nhân thưởng | Có chặn vòng? Thưởng có giới hạn tầng/số lượng? | Không giới hạn số người giới thiệu |
| AF-GT-05 | ABUSE | Gắn mã giới thiệu muộn | Nhập mã sau khi đã đăng ký hoặc đã mua | Có cho gắn sau? Gắn sau có hưởng thưởng cho đơn cũ? | Ô nhập mã luôn hiện trong hồ sơ |
| AF-GT-06 | ABUSE · NB | Nhân viên gắn mã của mình cho khách vãng lai | Nhập mã giới thiệu của mình khi tạo tài khoản hộ khách | Kênh tạo tài khoản tại quầy có cho gắn mã? Có báo cáo thưởng theo nhân viên? | Nhân viên là người giới thiệu nhiều bất thường |
| AF-GT-07 | TIME | Điều kiện trong X ngày | Đơn đầu ở đúng biên X ngày sau đăng ký | Tính theo ngày lịch hay 24 giờ × X? Múi giờ? | Hạn ghi "trong X ngày" không rõ mốc |

## HG — Hạng thành viên

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-HG-01 | ABUSE | Mua dồn rồi hoàn để lên hạng | Mua lớn, lên hạng, hoàn đơn, giữ hạng và ưu đãi | Hoàn đơn có trừ chi tiêu tích luỹ, xét lại hạng? Ưu đãi đã nhận xử lý sao? | Xét hạng ngay khi tạo đơn, không xét lại |
| AF-HG-02 | TIME | Xét hạng cuối kỳ | Đơn lúc 23:59 ngày cuối kỳ; đơn tạo trong kỳ nhưng hoàn tất sau kỳ | Đơn tính vào kỳ nào? Job xét hạng chạy lúc nào, múi giờ nào? | Job chạy theo giờ máy chủ khác múi giờ người dùng |
| AF-HG-03 | ABUSE | Hạ hạng nhưng giữ ưu đãi | Ưu đãi phát theo hạng cũ dùng sau khi bị hạ | Ưu đãi đã phát có còn hiệu lực — nguồn nào? Ưu đãi định kỳ có dừng? | Ưu đãi kiểm hạng lúc phát, không kiểm lúc dùng |
| AF-HG-04 | ABUSE | Gộp tài khoản để cộng chi tiêu | Gộp nhiều tài khoản của cùng người/người quen | Gộp có cộng chi tiêu và điểm? Ai được gộp, cần xác minh gì? | Chức năng gộp không cần xác minh hai phía |
| AF-HG-05 | ABUSE · NB | Sửa hạng tay | Nhân viên nâng hạng cho người quen | Sửa hạng tay cần quyền gì, lý do, nhật ký? | Ô hạng sửa được trong màn hồ sơ |
| AF-HG-06 | LEGACY | Hạng di trú từ hệ cũ | Khách mang hạng và chi tiêu từ hệ cũ | Chi tiêu cũ có tính vào kỳ hiện tại? Hạng giữ tới khi nào? | Hạng nhập trực tiếp, không có chi tiêu đi kèm |

## TB — Thông báo

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-TB-01 | ABUSE | Thông báo lộ dữ liệu người khác | Thông báo gửi nhầm người, hoặc chứa dữ liệu của tài khoản khác | Người nhận lấy từ đâu? Nội dung có che dữ liệu nhạy cảm? | Gửi theo số điện thoại nhập tay, không theo mã tài khoản |
| AF-TB-02 | INTEG | Gửi trùng hoặc gửi khi giao dịch thất bại | Thử lại gây gửi hai lần; báo "đã cộng điểm" trong khi giao dịch rollback | Thông báo gửi sau khi giao dịch chắc chắn thành công? Có chống trùng? | Thông báo gửi trong cùng khối với ghi dữ liệu, trước khi xác nhận |
| AF-TB-03 | ABUSE | Link đoán được, không cần đăng nhập | Đổi mã trong link thông báo để xem đơn/hoá đơn người khác | Link có mã khó đoán, hết hạn, hoặc đòi đăng nhập? | Link chứa mã đơn tăng dần |
| AF-TB-04 | ABUSE | Nội dung chèn mã | Tên hoặc ghi chú chứa ký tự đặc biệt/thẻ HTML hiện trong thông báo | Nội dung được thoát ký tự ở mọi kênh (push, email, SMS, màn quản trị)? | Mẫu thông báo ghép chuỗi trực tiếp |
| AF-TB-05 | TIME | Lịch gửi sai múi giờ | Thông báo hẹn giờ gửi lúc nửa đêm, hoặc nhắc hết hạn sau khi đã hết | Lịch gửi theo múi giờ nào? Nhắc hết hạn có tính đúng mốc? | Hẹn giờ lưu không kèm múi giờ |
| AF-TB-06 | INTEG | Nhà cung cấp SMS/push lỗi | Nhà cung cấp trả lỗi, chậm, hoặc báo thành công giả | Có thử lại có giới hạn, ghi trạng thái gửi, không tính phí hai lần? Luồng nghiệp vụ (OTP) có lối thay thế? | Không lưu trạng thái gửi |
| AF-TB-07 | ABUSE | Đã huỷ nhận vẫn nhận | Người dùng tắt nhận khuyến mại vẫn được gửi | Cài đặt nhận được đọc ở mọi luồng gửi, kể cả gửi hàng loạt? | Gửi hàng loạt dùng danh sách xuất sẵn |

## DB — Đồng bộ giữa các hệ thống

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-DB-01 | INTEG | Phát lại sự kiện/webhook cũ | Gửi lại một sự kiện đã xử lý | Sự kiện có mã duy nhất và được bỏ qua khi lặp? | Xử lý dựa trên nội dung, không có mã sự kiện |
| AF-DB-02 | INTEG | Sự kiện đến sai thứ tự | Sự kiện "huỷ" đến trước "tạo", "cập nhật" cũ đến sau bản mới | Bản cũ có ghi đè bản mới? Sự kiện mồ côi xử lý sao? | Không có số phiên bản/thời điểm trên sự kiện |
| AF-DB-03 | INTEG | Một bên thành công, bên kia lỗi | Hệ A trừ điểm xong, hệ B tạo đơn lỗi | Có bù trừ/hoàn tự động hoặc hàng chờ đối soát? Người dùng thấy gì? | Hai lệnh ghi ở hai hệ không có cơ chế bù |
| AF-DB-04 | INTEG | Bên thứ ba trả sai định dạng | Thiếu trường, sai kiểu, số tiền dạng chuỗi, mã lạ | Hệ thống từ chối có kiểm soát và ghi lỗi, hay ghi dữ liệu rỗng/0? | Không validate phản hồi bên ngoài |
| AF-DB-05 | INTEG | Timeout nhưng đã xử lý | Gọi sang hệ khác hết giờ chờ, thực ra bên kia đã làm | Thử lại có tạo bản ghi thứ hai? Có cách hỏi trạng thái trước khi thử lại? | Thử lại tự động không mang khoá chống lặp |
| AF-DB-06 | TIME | Lệch giờ giữa hệ thống | Hai hệ khác múi giờ hoặc lệch đồng hồ | Hạn, kỳ, thứ tự sự kiện so theo đồng hồ nào? | Một hệ lưu giờ địa phương, hệ kia lưu giờ chuẩn |
| AF-DB-07 | LEGACY | Mã khác nhau giữa hệ cũ và mới | Bản ghi đồng bộ một phần; một khách có hai mã | Bảng ánh xạ mã có đủ? Bản ghi đồng bộ dở dang có được phát hiện? | Đồng bộ chạy theo lô, không có báo cáo lỗi từng bản ghi |

## BC — Báo cáo và đối soát

| Mã | Chiều | Tình huống | Kẻ gian / sự cố làm gì | Câu hỏi kiểm | Dấu hiệu nên nghi |
|---|---|---|---|---|---|
| AF-BC-01 | INTEG | Tổng báo cáo ≠ tổng chi tiết | Báo cáo tổng hợp tính khác danh sách giao dịch | Tổng các dòng chi tiết = số tổng? Cùng bộ lọc cho ra cùng tập? | Báo cáo tổng đọc bảng tổng hợp cập nhật theo lịch |
| AF-BC-02 | ABUSE | Huỷ/hoàn không trừ đúng kỳ | Đơn tháng trước hoàn tháng này | Hoàn trừ vào kỳ phát sinh hay kỳ gốc — nguồn nào? Báo cáo đã chốt có đổi? | Báo cáo chỉ lọc theo ngày tạo đơn |
| AF-BC-03 | TIME | Cắt kỳ | Nửa đêm, cuối tháng, tháng 2, năm nhuận, đổi múi giờ | Đơn ở biên thuộc kỳ nào? Không trùng, không sót giữa hai kỳ liền nhau? | Lọc "đến ngày" bằng `<` ngày thay vì hết ngày |
| AF-BC-04 | ABUSE | Lọc lộ dữ liệu ngoài phạm vi | Đổi tham số chi nhánh trong bộ lọc báo cáo | Báo cáo áp phạm vi theo quyền như màn chi tiết? | Bộ lọc chi nhánh gửi danh sách mã từ client |
| AF-BC-05 | ABUSE · NB | Sửa dữ liệu sau khi chốt kỳ | Sửa đơn/phiếu thuộc kỳ đã chốt sổ | Kỳ đã chốt có khoá? Sửa có sinh điều chỉnh ở kỳ hiện tại? | Không có khái niệm chốt kỳ |
| AF-BC-06 | ABUSE | Chèn công thức vào file xuất | Tên/ghi chú bắt đầu bằng `=`, `+`, `-`, `@` rồi xuất file bảng tính | Ô xuất có được thoát để không chạy như công thức? | Xuất CSV ghép chuỗi thô |
| AF-BC-07 | LEGACY | Dữ liệu di trú trong báo cáo kỳ cũ | Báo cáo kỳ trước ngày chuyển hệ | Dữ liệu cũ có vào báo cáo? Có đánh dấu nguồn? Số khớp hệ cũ? | Báo cáo kỳ cũ trả rỗng hoặc chỉ một phần |

---

## Tình huống chung cho mọi thực thể

Khi tính năng chạm một thực thể không có nhóm riêng ở trên, đi bảng ngắn này:

| Mã | Chiều | Câu hỏi |
|---|---|---|
| AF-CH-01 | ABUSE | Có giá trị nào client gửi mà server lẽ ra phải tự tính (giá, số lượng, chủ sở hữu, trạng thái)? |
| AF-CH-02 | ABUSE | Đổi mã đối tượng trong request sang đối tượng của tài khoản test khác thì sao? |
| AF-CH-03 | ABUSE | Gửi cùng lệnh ghi hai lần, song song và nối tiếp, thì sao? |
| AF-CH-04 | ABUSE | Có thao tác tạo giá trị rồi thao tác đảo ngược (huỷ, hoàn, xoá) để giữ lại giá trị không? |
| AF-CH-05 | INTEG | Mất mạng hoặc đóng ứng dụng ở từng bước giữa luồng thì trạng thái dừng ở đâu? |
| AF-CH-06 | TIME | Có hạn, mốc, chu kỳ, lịch nào? Biên tính theo đồng hồ nào, múi giờ nào? |
| AF-CH-07 | LEGACY | Bản ghi tạo trước thay đổi đi qua luật mới thế nào? |
| AF-CH-08 | ABUSE · NB | Nhân viên có quyền sửa tay, huỷ, điều chỉnh ở đâu — có lý do, người duyệt khác, nhật ký không? |

Mã `AF-CH-xx` dùng như mọi mã khác (`AF-[A-Z]{2,4}-\d{2}`).
