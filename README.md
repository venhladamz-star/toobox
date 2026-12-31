# Toolbox v3.1.11

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.11`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.11-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.

## Có gì ở v3.1.11 (audit vòng 10 — 4 subagent)

- **Updater (Critical):** thêm cờ `SRC_APPLIED`; rollback chỉ khôi phục/xoá `source-code` khi script đã thực sự ghi đè — lỗi copy exe không còn xoá nhầm bản cài lành.
- **Cửa sổ (High):** work area multi-monitor dùng `EnumDisplayMonitors` + DPI từng màn hình (đúng mixed-DPI, tọa độ âm); chống overflow kích thước từ settings hỏng.
- **Backend:** `_reg_query_value` rc=0 không parse được → `exists=None`; VNU nhận `chrome-error`/`edge-error`, thu hẹp pattern lỗi đăng nhập (captcha/validation không báo nhầm sai mật khẩu); chỉ dọn đúng thư mục `ToolboxUpdate-*` của lượt update lỗi; cảnh báo phiên VNU dùng đúng số phút.
- **Frontend:** reset progress khi tải lỗi/huỷ; palette "Kiểm tra lại" kiểm cả Office ở mọi tab; resume cây tiến trình bỏ qua PID đã thoát; ghi đè 0 byte mật khẩu VNU trước khi clear.
- Test: **109** backend-bridge + **81** integration + **11** Rust unit = **201 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.11-full.zip` ở Releases.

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
