# Toolbox v3.2.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.0`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.0-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c).

## Có gì ở v3.2.0

- **Exe đơn lẻ:** `build_bundle.py` + `build.rs` nén `toolbox_backend.py` + `runtime/python` nhúng vào `Toolbox.exe` (~47 MB). Chạy exe đơn lẻ ở bất kỳ đâu → lần đầu tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` bằng `tar.exe`, có `bundle_version.txt` để tự làm mới sau auto-update. Bản portable (có `source-code` cạnh exe) vẫn dùng layout cũ, không giải nén thêm.
- **Gỡ toàn bộ animation/chuyển động:** bỏ crate `iced_anim`; nút, sidebar, chuyển tab, toast, bảng lệnh Ctrl+K, skeleton đều tức thì/tĩnh; bỏ công tắc "Giảm chuyển động".
- **Updater:** dùng `TOOLBOX_EXE_PATH` để thay đúng exe đang chạy (kể cả exe đơn lẻ nằm ngoài `%LOCALAPPDATA%\Toolbox`); cập nhật đúng thư mục source-code đang hoạt động (portable hoặc exe đơn lẻ).
- **Sửa lỗi nặng (audit vòng 10):** rollback updater có cờ `SRC_APPLIED` (không xoá nhầm `source-code`); work area multi-monitor mixed-DPI (`EnumDisplayMonitors` + DPI từng màn hình); `_reg_query_value` rc=0 lạ → `exists=None`; VNU nhận `chrome-error`/`edge-error`, thu hẹp pattern lỗi đăng nhập; chỉ dọn đúng thư mục `ToolboxUpdate-*` của lượt lỗi; reset progress khi tải lỗi/huỷ; palette "Kiểm tra lại" kiểm cả Office; resume bỏ qua PID đã thoát; ghi đè 0 byte mật khẩu VNU.
- Test: **109** backend-bridge + **81** integration + **11** Rust unit = **201 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + build_bundle.py + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.0-full.zip` ở Releases.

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

Tạo GitHub Release tag `vX.Y.Z` lớn hơn `APP_VERSION`, đính kèm `Toolbox.exe` + `Toolbox-update.zip` + `Toolbox-vX.Y.Z-full.zip`.
Chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
