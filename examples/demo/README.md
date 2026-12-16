# Demo — 10 phút với qc-harness

Chạy trên app giả (`tests/mock_app`), chỉ dùng `127.0.0.1`, không cần tài khoản hay mạng.

```sh
python3 examples/demo/run_demo.py            # tạo deployment trong thư mục tạm
python3 examples/demo/run_demo.py --home ~/qc-demo
```

Cần mở được cổng local. Agent chạy trong sandbox chặn bind cổng thì chạy lệnh này ở terminal thường.

## Demo cho thấy gì

| Bước | Điều harness làm thay prompt |
|---|---|
| 1. `init --env DEMO:DEV=localhost` | deployment deny-by-default; host không có nhãn môi trường hoặc giống production bị từ chối ngay |
| 2. `task open --type FEATURE_TEST` | plan theo loại task, mỗi bước có skill |
| 3. `task step data_impact_analysis` | "xong rồi" suông bị **từ chối**; data flow map đánh dấu thực thể mang giá trị ⇒ tự nâng mức FULL, đòi ma trận thao tác + invariant, và bắt buộc review độc lập |
| 4. kiểm app có lỗi cài sẵn | so từng giá trị: mong đợi / thực tế / chênh |
| 5. nháp comment | đúng mẫu của skill `pam-qc-reporting`, có khối tái hiện + nguyên nhân |
| 6. `task close` | verdict PASS/FAIL bị từ chối khi không có run qua gate ⇒ đóng `INCONCLUSIVE` và nói vì sao |

Dữ liệu dự án mẫu: [project/](project/) — README, tiến độ, ticket `DEMO-1`, data flow map.

## Làm thật với dự án của bạn

1. `qc-harness --home ~/qc-work init --workspace-id <team> --project <ID>=projects/<thư mục> --reviewer <bạn> --workspace-root ~/qc-work --env <ID>:STG=<host stg>`
2. Sửa `~/qc-work/config/tracker-workflow.md` theo tracker của bạn.
3. `qc-harness --home ~/qc-work host install --host claude-code --target <repo của bạn>`
4. Trong agent: "test card SHOP-12".

Chi tiết: [SETUP.md](../../SETUP.md).
