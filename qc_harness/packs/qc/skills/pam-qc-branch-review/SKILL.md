---
name: pam-qc-branch-review
description: QC đọc code nhánh của ticket (góc nhìn QC, không phải dev) — fetch chỉ đọc, kiểm code đã lên môi trường test chưa, quét mọi repo theo khung giờ dev, đối chiếu diff với AC, soát logic theo checklist QC, tìm lỗi tồn đọng, nơi gọi phần đã sửa trên từng nhánh môi trường và case còn thiếu, đẩy kết quả vào phân tích ảnh hưởng và thiết kế case. Dùng khi user nói "review nhánh", "check code", "pull code về test", "đọc code ticket", "/branch-review" kèm mã ticket; và tự chạy ở bước 5 của pam-qc-test-card khi dự án có repo source. English - read-only QC review of a ticket's branch to derive test cases and questions, never a dev code review.
---

# /branch-review &lt;KEY&gt; — QC đọc code nhánh

**QC không phải dev.** Đọc code để trả lời 4 câu của QC, không để chấm code đẹp hay xấu:

1. Code của ticket **đã lên môi trường mình sắp test chưa**?
2. Code có làm **đúng và đủ** AC không — AC nào không thấy code, code nào không có trong AC?
3. Logic có **nhánh / biên / trường hợp nào chưa xử lý** — tức là case nào phải test thêm?
4. Có **lỗi tồn đọng** (vết debug, TODO, hardcode, nuốt lỗi) hoặc **ảnh hưởng ngoài diff** không?

Kết quả là **giả thuyết và case để test**, không phải kết luận. Mọi nghi vấn phải tái hiện trên
DEV/STG có ảnh bằng chứng mới được log bug. Đọc code **không thay** bước 6 của `pam-qc-test-card`.

## Vị trí trong quy trình

```
pam-qc-test-card: 1 đọc ticket → 2 status → 3 làm rõ AC → 4 chuyển "đang test"
            → 5.0 branch-review       (skill này — có repo source thì bắt buộc)
            → 5   pam-qc-data-impact  (nhận thực thể/điểm tiêu thụ từ 5.0)
            → 5   pam-qc-test-planning (nhận case từ 5.0)
            → 6 chạy STG → 7 pass/fail → 8 tiến độ/log
```

Gọi riêng (user nói "review nhánh X" không kèm test): làm bước 0–7, **không ghi tracker**, trả report
+ danh sách case đề xuất; ticket đang chờ QC ⇒ có thể chạy tiếp `pam-qc-test-card`, trạng thái khác ⇒
chỉ báo trong thẻ kết quả.

## Luật cứng

- **Chỉ đọc.** Lệnh git được phép: `fetch`, `for-each-ref`, `log`, `diff`, `show`, `grep`,
  `merge-base`, `rev-parse`, `rev-list`, `status`, `blame`. **Cấm**: `checkout`, `switch`, `pull`,
  `merge`, `rebase`, `reset`, `stash`, `commit`, `push`, `clean`, `worktree add`, sửa file trong repo
  source. "Pull code về" = `fetch` + đọc ref, không đụng working copy (repo có thể đang có file sửa
  dở — ghi lại số file đó, không chạm).
- **Không build, không chạy app/test local từ source**, không cài dependency của source. Test thật
  chỉ trên DEV/STG đã khai.
- **Không đụng code host ngoài fetch**: không comment PR, không review PR, không tạo issue.
  Mạng chỉ mở cho đúng host git của repo, cho đúng lệnh fetch.
- **Không log bug chỉ vì đọc code.** Phải tái hiện được trên DEV/STG.
- **Secret trong diff** (`.env`, file cấu hình, key): chỉ báo đường dẫn + loại, không chép giá trị vào
  report, chat, tracker. Chạy quét secret (`python3 -m qc_harness.security scan <thư mục>`) trên thư mục output.
- **Không đoán repo.** Chỉ dùng repo đã đăng ký cho dự án trong cấu hình deployment (kèm nhánh của
  từng môi trường). Thiếu repo / repo chỉ là bản zip ⇒ ghi câu hỏi, không tự clone.
- Một phiên một dự án — không đọc repo của dự án khác.

## Bước 0 — Điều kiện vào

Đã có: mã ticket, dự án, **AC đã đọc** (bước 1–3 của `pam-qc-test-card`, hoặc tự đọc ticket qua adapter
tracker khi gọi riêng). Chưa có AC thì không review — không có gì để đối chiếu.

## Bước 1 — Lấy code nhánh về (chỉ đọc)

Với mỗi repo của dự án: `git fetch` (không có mạng thì dùng ref cũ), tìm nhánh và PR nhắc mã ticket
(`git for-each-ref`, `git log --all --grep '<KEY>'`), rồi ghi ra thư mục
`<thư mục dự án>/reports/<KEY>-branch-review/<repo>/`: danh sách ref + trạng thái, danh sách commit,
danh sách file, diffstat, `diff.patch` (so với merge-base của nhánh môi trường test).

Xác định trạng thái và xử lý:

| Trạng thái | Nghĩa | Làm gì |
|---|---|---|
| `KHONG_CO_SOURCE` | dự án chưa có clone nào | ghi "không có source — test black-box", sang bước 5 của test-card |
| `KHONG_TIM_THAY` | không nhánh, không PR nào nhắc mã | ghi câu hỏi "nhánh/PR của <KEY> ở đâu?" + **tiếp tục black-box**; **không** đoán nhánh. Tính năng `RR1`/`RR2` chưa có bảng nơi gọi ⇒ kết quả ticket tối đa **DỞ** |
| `CHUA_MERGE_VAO_<env>` | code chưa vào nhánh môi trường test | **dừng phần test trên môi trường đó**, báo user: test bây giờ là test code cũ. Vẫn review được để chuẩn bị case |
| `DA_MERGE_VAO_<env>` | code đã vào nhánh môi trường test | vẫn ghi chú: đã merge ≠ đã deploy; đối chiếu build/ngày deploy ở comment kết quả |
| `DIFF_QUA_LON` | nhánh merge cả nhánh khác vào | đọc danh sách commit, chọn commit của ticket (theo tác giả + nội dung), `git show <sha> -- <file>` từng commit |
| `FETCH_LOI` | mạng/xác thực | dùng ref local, ghi rõ "ref có thể cũ tới <ngày fetch cuối>" trong report |

Dự án nhiều repo (BE + FE + app): review **mọi repo**; ticket chỉ có nhánh ở một bên thì ghi rõ bên kia
"không thấy thay đổi" — đó là tín hiệu (vd. BE thêm validate mà FE không chặn, hoặc ngược lại).

**BẮT BUỘC — quét theo khung giờ dev trên MỌI repo**, không chỉ repo có nhánh mang mã ticket (nửa còn
lại của bản sửa thường nằm ở commit không mang mã). Mốc: giờ ticket vào "dev đang làm" và giờ chuyển
"chờ QC" (lịch sử trạng thái trên tracker). Trên từng repo:

```
git -C <repo> log --remotes --no-merges --since="<vào dev đang làm>" --until="<chuyển chờ QC>" --format='%h %ci %an %s' --shortstat
```

Đầu ra trong report, **mỗi repo đúng một dòng**: `<repo>: không có commit trong khung giờ` hoặc
`<repo>: <sha7> <nội dung> → file/hàm → AC hoặc NGOAI_PHAM_VI`. Repo chưa có dòng ⇒ bước 1 chưa xong.
Commit trong khung giờ không thuộc AC nào ⇒ `NGOAI_PHAM_VI` (case hồi quy + câu hỏi dev); không bỏ vì
"không mang mã ticket".

## Bước 2 — Khoanh phạm vi, đọc có ưu tiên

Đọc danh sách file + diffstat trước, phân loại từng file:

| Tầng | Dấu hiệu | Ưu tiên |
|---|---|---|
| Nghiệp vụ / tính toán | Service, Handler, UseCase, `utils` tính tiền/điểm/tồn | 1 — đọc kỹ |
| Dữ liệu | Migration, Entity/Model, SQL, script backfill | 1 |
| Quyền / validate | Policy, Permission, Guard, Validator, middleware | 1 |
| API contract | Controller, Dto/Request/Response, route, enum | 2 |
| Giao diện | page/component, form, store/state | 2 |
| Cấu hình / job | file cấu hình, workflow CI, cron/job, feature flag | 2 — chú ý đổi theo môi trường |
| Còn lại | style, i18n, test của dev | 3 — lướt |

Ngân sách: đọc `diff.patch` theo file ưu tiên 1→2; file > 400 dòng diff thì đọc theo hàm
(`git show <branch>:<path>`). Cần ngữ cảnh ngoài diff thì `git show <branch>:<path>` hoặc
`git grep -n '<từ>' <branch> -- <thư mục>` — **không checkout**.

## Bước 3 — Truy vết AC ↔ code

Bảng bắt buộc, mỗi AC một dòng, rồi thêm dòng cho mọi thay đổi không thuộc AC nào:

| AC | Code thực hiện (file:hàm @sha7) | Khớp? | Ghi chú |
|---|---|---|---|
| AC1 | `src/order/order_service.py:apply_discount` | KHỚP / LỆCH / KHÔNG THẤY | |
| — (ngoài AC) | `src/report/report_controller.py` | NGOÀI PHẠM VI | ticket không nhắc |

- `KHÔNG THẤY` code cho một AC ⇒ có thể chưa làm, làm ở repo khác, hoặc ở nhánh khác. **Bắt buộc tra các
  repo còn lại trước khi kết luận**: grep tên hàm/field/endpoint của AC trên mọi repo + dòng `log` khung
  giờ ở bước 1. Tra hết mà không thấy ⇒ `CAU_HOI` cho dev ("AC<n> làm ở đâu?"); chưa tra hết thì kết
  luận duy nhất được ghi là `CAU_HOI`, không ghi "dev chưa làm" hay `LECH_AC`.
- `LỆCH` ⇒ ghi cụ thể code làm gì so với AC nói gì. Có nguồn có thẩm quyền thì là nghi vấn lỗi; không
  có thì là câu hỏi BA.
- `NGOÀI PHẠM VI` ⇒ luôn thành case hồi quy; cần dev xác nhận ý đồ thì ghi câu hỏi.

## Bước 4 — Soát logic: mỗi chỗ trong code sinh ra case gì

Không cần hiểu hết code — chỉ cần thấy **điều kiện** và **dữ liệu**.

| Nhìn thấy trong code | Câu hỏi QC | Case sinh ra |
|---|---|---|
| `if / else / switch / ternary` mới hoặc đổi | mỗi nhánh có đường vào từ UI/API không? nhánh `else`/`default` làm gì? | ≥1 case mỗi nhánh, kể cả nhánh mặc định |
| So sánh `>`, `>=`, `<`, hằng số, `Max/Min`, `Take/Limit` | biên nằm đúng chỗ AC nói không? | BVA: biên −1 / biên / biên +1 |
| Tiền, %, chia, làm tròn (`round`, `floor`, `toFixed`, decimal ↔ float) | làm tròn ở bước nào, tổng có lệch 1 đơn vị? | case số lẻ, nhiều dòng cộng dồn, 0 |
| `null`, `?.`, `??`, `FirstOrDefault`, `[0]`, `.length` | dữ liệu rỗng/thiếu thì sao? | case thiếu field, danh sách rỗng, bản ghi đã xoá |
| Đổi trạng thái (enum status, state machine) | chuyển nào được phép, chuyển ngược, chuyển lặp? | case từng transition + transition cấm |
| Kiểm quyền / role / chi nhánh / tenant | lọc theo đúng phạm vi? role thiếu quyền gọi thẳng API được không? | case role khác, phạm vi khác, gọi API trực tiếp |
| Validate ở FE nhưng không thấy ở BE (hoặc ngược) | bỏ qua UI gọi API thì sao? | case API với dữ liệu UI chặn |
| Ghi nhiều bảng / nhiều bước không có transaction | lỗi giữa chừng thì dữ liệu nửa vời? | case lỗi giữa luồng (huỷ, timeout, mất mạng) |
| Cùng bản ghi có thể bị sửa song song (cập nhật, đếm tồn, ví) | hai thao tác cùng lúc? | case song song / bấm 2 lần |
| Ngày giờ (`now`, UTC, timezone, đầu ngày) | lệch múi giờ, qua nửa đêm, cuối tháng? | case 23:59 / 00:00, cuối tháng, khác ngày UTC |
| Migration / đổi cột / default value | **bản ghi cũ** thì sao? có backfill không? | case trên dữ liệu tạo trước bản deploy |
| Đổi Dto / response / enum / route | ai khác đang đọc field này? (FE khác, app, báo cáo, export) | case ở từng điểm tiêu thụ — chuyển sang bước 6 |
| Gọi bên thứ 3, job, queue, email, webhook | thất bại / gọi lại / trùng lặp? | case lỗi tích hợp, retry, idempotent |
| Feature flag / config theo môi trường | môi trường test có bật cờ đó không? | ghi vào tiền điều kiện của case |

## Bước 5 — Lỗi tồn đọng

Quét **chỉ trong phần diff thêm vào** (dòng `+`), không quét cả repo:

```
grep -nE '^\+.*(TODO|FIXME|HACK|XXX|console\.log|debugger|print\(|alert\()' diff.patch
grep -niE '^\+.*(localhost|127\.0\.0\.1|password|secret|apikey|token)' diff.patch
grep -nE '^\+\s*(//|#|/\*).*(if|return|await|=)' diff.patch        # code bị comment-out
grep -nE '^\+.*catch\s*(\([^)]*\))?\s*\{\s*\}' diff.patch           # nuốt lỗi
```

Thêm bằng mắt: hardcode id/chi nhánh/ngày/host, magic number, `return true` tạm, nhánh `if (false)`,
commit message kiểu "tạm", "test", "fix nhanh". Mỗi vết ghi: vị trí, tác động **có thể quan sát được**
là gì. Không có tác động quan sát được ⇒ chỉ là ghi chú cho user, không log.

Dò thêm ngoài diff: commit `revert` hoặc bị ghi đè trong cùng nhánh, và bug cũ của dự án ở cùng
file/vùng code (`git log --oneline -- <file>` trên nhánh môi trường + bug đã đóng) ⇒ case hồi quy
theo vùng chạm ([regression-by-touched-area](../pam-qc-test-planning/references/regression-by-touched-area.md)).

Ticket là **retest / bug tái phát**, hoặc diff chạm file của một fix cũ đã PASS ⇒ kiểm xem commit của
fix cũ còn trên nhánh môi trường không (`git branch -r --contains <sha fix>`, `git log -S '<dòng fix>'`).
Fix bị đè ⇒ ghi vào Phát hiện "fix `<KEY>` bị đè tại `<sha7>`" + case hồi quy cho đúng dòng fix đó;
commit đè nằm trong nhiều nhánh merge ⇒ ghi rủi ro "có thể đè lại khi merge" vào câu hỏi cho dev.

## Bước 6 — Ảnh hưởng ngoài diff → đưa vào data-impact

Với mỗi hàm / endpoint / field / enum bị đổi, tìm ai gọi, ai đọc — trên **mọi repo** của dự án
(BE, FE, app):

```
git -C <repo> grep -n '<TênHàm|tênField|/api/route>' <nhánh> -- .
```

**BẮT BUỘC — nơi gọi trên nhánh của TỪNG môi trường.** Nhánh test và nhánh production có thể khác nhau
(bản sửa vào hai nhánh bằng hai PR, nhánh này có commit nhánh kia chưa có). Chạy grep trên **mỗi**
nhánh môi trường, không chỉ nhánh của ticket:

```
git -C <repo> grep -n '<TênHàm>' <nhánh test> -- .
git -C <repo> grep -n '<TênHàm>' <nhánh production> -- .   # không có nhánh riêng thì nhánh base — ghi rõ đã dùng ref nào
```

| Nơi gọi (file:hàm) | Nhánh test @sha7 | Nhánh production @sha7 | Case / lý do loại |
|---|---|---|---|
| `src/order/return_service.py:approve` | có | có | TC-xx |
| `src/order/adjust_service.py:force_refund` | **không** | có | `CAU_HOI` cho dev + case `BLOCKED:ENV` — "chỉ có ở nhánh production, không kiểm được ở môi trường test" |

- Mỗi nơi gọi có **≥ 1 case hoặc lý do loại** đọc được. Đếm số nơi gọi bằng lệnh, không chép từ mô tả
  của dev hay của vai khác.
- Nơi gọi chỉ có ở một môi trường ⇒ `CAU_HOI` + case `BLOCKED:ENV`. Đây là rủi ro, chưa phải bug.
- Ref chưa fetch ⇒ ghi "theo ref local, chưa fetch" cạnh sha.

Danh sách nơi gọi/đọc nằm **ngoài** diff là điểm tiêu thụ cho `pam-qc-data-impact`: map vào thực thể
`E-xx` của bản đồ dữ liệu dự án; thực thể mang giá trị (tiền, điểm/ví, voucher, tồn kho, công nợ,
quyền) ⇒ mức `FULL`. Điểm tiêu thụ mới mà bản đồ chưa có ⇒ đề xuất bổ sung (không tự sửa bản đồ).

## Bước 7 — Report

Ghi `<thư mục dự án>/reports/<KEY>-branch-review.md` (theo luật thư mục của dự án nếu khác):

```
# <KEY> — Review code nhánh (QC)
**Repo / nhánh:** <repo> · <nhánh> @<sha7> · base <base>@<sha7> · fetch <ngày giờ | "ref có thể cũ">
**Đã lên môi trường test?** DA_MERGE / CHUA_MERGE / không xác định · **PR:** #…
**Phạm vi:** <n> file, +<a>/−<d> · tầng: nghiệp vụ, dữ liệu, API, UI…
**Khung giờ dev:** <một dòng mỗi repo>

## Truy vết AC ↔ code
<bảng bước 3>

## Phát hiện
| # | Loại | Vị trí (file:hàm @sha7) | Mô tả | Cách kiểm trên STG | Case |
|---|---|---|---|---|---|
| F1 | NGHI_VAN_LOI | … | … | … | TC-xx |

## Nơi gọi phần đã sửa theo môi trường
<bảng bước 6>

## Ảnh hưởng ngoài diff (→ data-impact)
<nơi gọi/đọc, thực thể E-xx, mức đề xuất>

## Case đề xuất (→ test planning)
<mỗi case: tiền điều kiện, thao tác, mong đợi, sinh từ phát hiện/kỹ thuật nào>

## Câu hỏi
<cho BA/dev, mỗi câu kèm "nếu A thì expected…, nếu B thì…">
```

Loại phát hiện — dùng đúng 7 nhãn:

| Nhãn | Nghĩa | Đi đâu |
|---|---|---|
| `NGHI_VAN_LOI` | code có vẻ làm sai so với AC/nguồn có thẩm quyền | case ưu tiên cao; tái hiện được ⇒ bug |
| `THIEU_XU_LY` | nhánh/biên/null/quyền chưa thấy xử lý | case âm; tái hiện được ⇒ bug |
| `LECH_AC` | AC không thấy code, hoặc code khác AC mà không rõ nguồn nào đúng | câu hỏi (bước 3 test-card) |
| `NGOAI_PHAM_VI` | code đổi chỗ ticket không nhắc | case hồi quy (+ câu hỏi nếu cần xác nhận ý đồ) |
| `VET_TON_DONG` | debug/TODO/hardcode/nuốt lỗi | ghi chú; chỉ bug khi có tác động quan sát được |
| `CAU_HOI` | không đủ thông tin để phân loại | câu hỏi (BA/dev trả lời) |
| `NGHI_CO_CHU_DICH` | code lạ với QC nhưng có **dấu hiệu dev cố ý** và không có AC/spec đã duyệt nói khác | **câu hỏi cho dev**, không bug; case `BLOCKED:DEV-CONFIRM` |

**Kiểm chủ đích trước khi gán `NGHI_VAN_LOI` / `THIEU_XU_LY`** — code có chủ đích của dev không được
phán bừa là bug. Mỗi phát hiện trả lời 2 câu, ghi vào cột *Mô tả*:

1. **Có dấu hiệu cố ý không?** — nhánh `if`/`switch` viết riêng cho đúng trường hợp đó; comment code
   giải thích; commit/PR message nói rõ; cờ cấu hình/hằng số đặt tên có nghĩa; unit test khẳng định hành
   vi đó; quyết định cũ đã ghi nhận "đúng thiết kế".
2. **Có AC/spec đã duyệt nói hành vi này sai không?** (trích mã + câu).

Có dấu hiệu cố ý **và** không có nguồn nói sai ⇒ `NGHI_CO_CHU_DICH`. Không có nguồn nói sai (dù không
thấy dấu hiệu cố ý) ⇒ `CAU_HOI`. Chỉ khi nguồn đã duyệt nói rõ khác code mới là `NGHI_VAN_LOI`. Không
hiểu đoạn code ⇒ hỏi dev, không đoán. Câu hỏi dạng A/B: "Ở <màn/API>, khi <điều kiện> hệ thống
<hành vi> (code `<hàm>` @sha7). Đây là cố ý (A) hay lỗi (B)?".

## Bước 8 — Chuyển kết quả sang các bước sau

- Case đề xuất ⇒ `pam-qc-test-planning`, cột "kỹ thuật" ghi `code-review` + kỹ thuật gốc (BVA, state
  transition…). Case từ code **không thay** case từ AC — bộ case vẫn phải truy vết đủ AC.
- Ghi một dòng vào test plan và impact analysis: `Review code: <trạng thái> — <đường dẫn report>`.
- Khi FAIL và đã tái hiện trên STG: mục **Nguyên nhân** của comment được nêu
  `nghi ngờ tại <đường dẫn trong repo>:<hàm> @<sha7>` — đường dẫn **trong repo** thì được, đường dẫn
  **máy local** thì cấm. Không dán khối code quá 5 dòng. Chưa tái hiện được ⇒ không nhắc code trên tracker.
- Code chưa vào nhánh môi trường test mà ticket đang chờ QC ⇒ báo user trước bước 6; không tự trả ticket.
- Chạy độc lập (không nằm trong test-card) ⇒ câu trả lời cuối là thẻ kết quả ngắn.

## Checklist tự kiểm

- [ ] Không chạy lệnh git nào ngoài danh sách chỉ đọc; working copy không đổi
- [ ] Đã ghi trạng thái nhánh: đã/chưa lên môi trường test, sha, ngày fetch
- [ ] Mọi repo của dự án có đúng một dòng `git log` khung giờ dev
- [ ] Bảng truy vết có đủ mọi AC + mọi thay đổi ngoài AC; `KHÔNG THẤY` đã tra repo còn lại
- [ ] Mọi `if`/biên/trạng thái mới trong diff đều có case
- [ ] Đã quét vết tồn đọng trên dòng `+`
- [ ] Bảng nơi gọi có cột cho **từng** nhánh môi trường; mỗi nơi gọi có case hoặc lý do loại; nơi gọi
      chỉ có ở một môi trường ⇒ `CAU_HOI` + case `BLOCKED:ENV`
- [ ] Mỗi phát hiện có nhãn + cách kiểm trên STG; đã kiểm chủ đích; không phát hiện nào được log thẳng thành bug
- [ ] Report không chứa giá trị secret, không có đường dẫn máy local trong phần sẽ lên tracker

## Lỗi cần tránh

1. **Tin code hơn hệ thống.** Code đọc được là code trên nhánh, không chắc là bản đang chạy trên STG.
   Hành vi thật trên STG mới là bằng chứng.
2. **Review thành code review của dev** (đặt tên, kiến trúc, hiệu năng chung chung). Chỉ ghi thứ đổi
   được thành case hoặc câu hỏi.
3. **Chỉ test những gì code viết.** Code chỉ cho biết dev đã nghĩ tới gì; case thiếu nằm ở thứ AC yêu
   cầu mà code không có, và ở nơi đọc dữ liệu ngoài diff.
4. **Đọc cả `diff.patch` khổng lồ.** Gặp `DIFF_QUA_LON` thì lọc commit của ticket trước.
5. **Đếm nơi gọi trên một nhánh.** Nhánh production có thể có nơi gọi mà nhánh test không có — đường
   đó chạy thật trên production mà môi trường test không kiểm được.
6. **Chỉ quét repo có nhánh mang mã ticket.** Nửa còn lại của bản sửa (FE hoặc BE) nằm ở commit không
   mang mã; ghi "FE không đổi" khi chưa `log` FE cùng khung giờ ⇒ bỏ sót chính phần sửa.
7. **Phán code có chủ đích là bug.** Hỏi dev "cố ý hay lỗi" khi không có nguồn đã duyệt nói sai.

## Kinh nghiệm

Guidance đã duyệt đến từ `pam task open`. Bài học mới nêu khi `pam task close`; chỉ người duyệt mới promote được.
