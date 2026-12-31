# Toolbox v3.1.10

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.10`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.10-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.

## Có gì ở v3.1.10 (audit vòng 9 — 4 subagent)

- **VNU:** `about:`/`edge:`/`chrome:` là trạng thái trung gian (không báo `blocked_domain` oan); `_reg_query_value` chỉ trả `exists=False` khi đúng not found, Access denied/lỗi khác trả `exists=None` để undo không xoá nhầm.
- **Cửa sổ/suspend:** resume tiếp tục resume hết các PID còn lại (không bỏ dở gây treo con); chọn work area theo màn hình chứa vị trí đã lưu (`MonitorFromPoint`/`GetMonitorInfoW`/`GetDpiForMonitor`) — hỗ trợ multi-monitor, tọa độ âm.
- **Bàn phím:** palette thêm lệnh cho Bắt đầu tải / Mở thư mục tải / Đăng nhập VNU / Mở VNU / Tối ưu / Hoàn tác / Kiểm tra lại / Xác nhận / Huỷ (Ctrl+K).
- **Dọn code/UX:** xoá `_vnu_has_cookie_file` chết; harden `_validate_app_download_url` (backslash/userinfo/control); dọn `ToolboxUpdate-*` khi update lỗi; reset progress sau tác vụ không phải tải; toast lỗi VNU; xoá mật khẩu VNU khỏi RAM sau đăng nhập/xoá phiên; docs/version 3.1.10.
- Test: **106** backend-bridge + **81** integration + **10** Rust unit = **197 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.10-full.zip` ở Releases.

## Build lại

```powershell
cd source-code\frontend
cargo build --release
Copy-Item target\release\toolk-rust.exe ..\..\Toolbox.exe -Force
```

## Test

```powershell
cd source-code\frontend
..\runtime\python\python.exe -B -X utf8 tests\test_backend_bridge.py
..\runtime\python\python.exe -B -X utf8 tests\test_integration_flows.py
cargo test --release
```

## Phát hành bản mới (auto-update)

Tạo GitHub Release tag `vX.Y.Z` lớn hơn `APP_VERSION`, đính kèm `Toolbox.exe` + `Toolbox-update.zip` (cập nhật cả source-code).
Chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
