# webwright-guard — chặn Production ở tầng trình duyệt cho Webwright/CUAWright

> Luật gốc: `AGENTS.md` ("Môi trường được phép: DEV và STG. PRODUCTION CẤM TUYỆT ĐỐI").
> Nguồn chuẩn danh sách host Production: `pam/org/environments.md` (P1–P5).
> Đây là **nơi chặn thứ 5**, bên cạnh 4 nơi đã có trong `environments.md` §4.

Vào đây **không** qua `pam/qc_engine` (engine đó chỉ chạy loopback 127.0.0.1). Đây là đường
riêng cho Webwright: trình duyệt chạy trên máy, truy cập host **DEV/STG thật**.

## Ba lớp, độc lập nhau

| Lớp | Ở đâu | Chặn được gì | Bỏ qua được không |
|---|---|---|---|
| **L1** envGuard trên `--start-url` | `scripts/webwright-launcher.sh` + `prodguard.py` | start-url trỏ PROD hoặc host lạ ⇒ không mở trình duyệt | không, nếu chạy qua launcher |
| **L2** proxy allowlist 127.0.0.1 | `allowlist_proxy.py` | **mọi** request: redirect giữa chừng, iframe, XHR, fetch, ảnh. Deny-by-default | không, trừ khi process tự bỏ proxy |
| **L3** shim Playwright fail-closed | `sitecustomize.py` + `pam_webwright_guard.py` | ép `proxy=` vào mọi `launch()`; `route('**/*')` abort host ngoài allowlist; thiếu `PAM_WW_PROXY` ⇒ **không** mở trình duyệt | có, nếu chạy script **không** qua launcher (xem dưới) |

## Vì sao proxy, không phải `--host-resolver-rules`

1. `--host-resolver-rules` là **cờ của Chromium**. Skill chính thức của CUAWright
   (`skills/cuawright-web/SKILL.md`) chạy Playwright **Firefox** — cờ đó không tồn tại.
2. Ngay trên Chromium, pattern của `HostResolverRules` chỉ hỗ trợ wildcard **ở đầu**
   (`*.endpoint.example.com`). Không biểu diễn được **P3** "mọi host chứa `.cloud.`", cũng
   không biểu diễn được **P4–P5** "`app.delta.example.com` là PROD *trừ khi* có nhãn `.dev.`/`.stg.`".

⇒ Proxy là lớp duy nhất biểu diễn đủ P1–P5. `--host-resolver-rules` vẫn được thêm cho Chromium
như **lớp phụ**, chỉ với các pattern suffix biểu diễn được.

Vì allowlist là **deny-by-default**, host Production **mới sinh** và host lạ bị chặn mà không cần
cập nhật blacklist — mạnh hơn cách blacklist của Codex (`environments.md` §4 đã ghi hạn chế đó).

## Lỗ đã biết, và cách bịt

Chạy `python final_script.py` **trực tiếp**, không qua launcher ⇒ L3 không được nạp ⇒ đi mạng
trực tiếp. Bịt bằng quy ước **bắt buộc**: mọi `final_script.py` sinh ra phải mở đầu bằng

```python
import pam_webwright_guard  # bat buoc — chay qua scripts/webwright-launcher.sh
```

để script tự chết (`ImportError`) khi chạy ngoài launcher.
`tests/test_webwright_prodguard.py::TestScriptSinhRaCoGuard` kiểm dòng này trên mọi
`projects/*/Automation/webwright/**/final_script.py`.

## Dùng

```bash
cd pam/runtime
# chỉ kiểm start-url, không mở gì
./scripts/webwright-launcher.sh --check --start-url https://admin.alpha.stg.example.com/orders

# chạy một script đã sinh (hoặc chạy lại skill) — luôn phải qua đây
./scripts/webwright-launcher.sh --start-url https://admin.alpha.stg.example.com/orders -- \
    .ww_venv/bin/python projects/Alpha/Automation/webwright/<tc>/final_runs/run_1/final_script.py
```

Quyết định mạng của từng request ghi JSONL vào `pam/runtime/outputs/webwright-guard/<project>-<env>-<run>.jsonl`
— đây là bằng chứng "chặn đúng / chặn sai" cho báo cáo test.

Thêm host DEV/STG mới: sửa **cả ba** — `projects/<dự án>/Automation/envGuard.ts`,
`config/webwright-hosts.json`, và ô Môi trường trong `projects/<dự án>/README.md`. Test
`TestMotNguonSuThat` bắt hai danh sách đầu phải khớp nhau.

## Test

```bash
cd pam/runtime
.venv/bin/python3 -m unittest tests.test_webwright_prodguard -v   # 13 chạy, 9 skip (hermetic)
.qc_venv/bin/python tests/test_webwright_prodguard.py             # 18 chạy, 4 skip
```

3 test cuối (proxy chặn thật trên socket) cần bind cổng local — sandbox Claude Code trả EPERM,
nên phải chạy qua **Terminal panel**.

## Lộ trình

**Giai đoạn 1 — hiện tại.** Không dùng CLI Skill Factory. Phần distill script do Claude làm
qua `/cuawright:craft`. Không thêm API key bên thứ ba, không gửi dữ liệu dự án ra ngoài.

**Giai đoạn 2 — thử Skill Factory với model LOCAL,** chỉ sau khi giai đoạn 1 ổn định.
Điều kiện bắt buộc, cả bốn:

1. Model chạy local (Ollama / LM Studio), endpoint kiểu OpenAI trên `127.0.0.1:<port>`.
   `OPENAI_ENDPOINT` / `SKILL_MODEL_ENDPOINT` trỏ vào đó. **Không host ngoài nào** —
   `api.openai.com` và mọi endpoint từ xa đều `deny`.
2. Endpoint local phải nằm trong allowlist của proxy L2, khai **đúng host:port**, không
   dùng `--allow-loopback` (cờ đó mở cả dải loopback, chỉ dành cho test offline).
   Thêm khoá `local_models` vào `config/webwright-hosts.json` và cho `decide()` chấp nhận
   đúng cặp host:port đã khai.
3. Test chứng minh: script Skill Factory không gọi được ra ngoài `127.0.0.1:<port>` đã khai —
   kể cả khi biến môi trường bị đặt sai sang `api.openai.com`.
4. Lệnh `learn` gửi toàn bộ transcript solve (URL, selector, DOM của STG) tới endpoint
   cấu hình. Chỉ chạy `learn` sau khi điều kiện 1–3 đã có test xanh.
