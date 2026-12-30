# Toolbox v3.1.2

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.2`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.1.2-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.2 (sửa theo audit độc lập)

- **Toast/log cập nhật đúng:** khi có bản mới thật (`updated=true`) báo “Đã tải v… — đang khởi động lại”, không còn báo nhầm “Đã là bản mới nhất”.
- **Toàn vẹn file tải:** app dùng lại chỉ khi khớp sidecar `.sha256` (thiếu/sai → xoá & tải lại); FFmpeg fail-closed khi thiếu digest GitHub hoặc thiếu hash (bỏ TOFU).
- **Script cập nhật an toàn:** ghi UTF-8 + `chcp 65001` (đường dẫn tiếng Việt không bị `?`), validate PID là số, gói cập nhật bắt buộc có `Toolbox.exe` đã ký.
- **Tray Thoát tôn trọng đang bận:** không thoát giữa lúc tải; close guard kiểm tra busy trước.
- **Restore points:** chỉ đánh dấu đã tải khi lệnh gửi thành công; tự tải lại khi rảnh nếu lúc mở tab đang bận.
- **Bridge chết giữa lúc tải:** đi cùng luồng lỗi/retry/lịch sử như `done ok=false`.
- **Hardening:** chặn mở đường dẫn không tồn tại & URL không phải http/https (`open_path`, `vnu_open_url`, `open_path_native`); probe không gọi trùng; toast `save_log` đúng kết quả; giới hạn file kéo-thả 2 MB / 100 link; `is_probable_url` chỉ nhận http/https; suspend báo đúng; `free_disk_info` không panic; settings ghi atomic + throttle; dọn code thừa backend (`DNS_SERVERS`, `PING_TARGETS`, `_bridge_is_admin`, biến chết, gộp `run_cmd`/`_run_cmd`) và cập nhật `DESIGN.md`.
- **Giữ nguyên từ v3.1.x/v3.0.0:** chip CLIPBOARD, kéo-thả `.txt`, auto-retry 2 lần (1.5s → 3s), error banner (Thử lại/Bỏ qua), lịch sử Xong/Đã huỷ/Lỗi + Mở/↻, toast action, tray Mở thư mục tải, motion system, quiet chrome, drawer Cài đặt, palette Ctrl+K, Sau Cài Win 1 nút Tối ưu an toàn.
- Test: 79 backend-bridge + 78 integration + 9 Rust unit = **166 PASS**; build 0 lỗi/0 warning; smoke test UI v3.1.2 OK.

## Cấu trúc repo

```
.
├── README.md
├── RevoUninstallerPro-5.5.4-x64-Setup.exe   ← giữ nguyên
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.2-full.zip` ở Releases.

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
