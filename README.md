# Toolbox v3.2.4

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.4`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.4-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c).

## Có gì ở v3.2.4 (audit vòng 14 — 5 subagent)

- **Standalone an toàn:** chặn ghi xuyên reparse point (junction/symlink) khi cài/giải nén — fail-closed; `install_staging` chỉ thay entry bundle, tách bản cũ thành công mới ghi bản mới, rollback không xoá file gốc; verify lại `standalone_ready` sau khi cài.
- **Hiệu năng:** resolve + verify backend một lần lúc khởi động (`OnceLock`) — hết cảnh đọc/SHA-256 20.75 MB runtime mỗi lần lưu log/settings.
- **Bảo mật:** `TOOLBOX_PYTHON`/`TOOLBOX_HOME` chỉ dùng ở debug build (release bỏ qua); MAS không ghi script ra file tạm rồi mở lại theo path nữa — truyền nội dung đã verify SHA-256 qua base64 thẳng vào PowerShell System32; taskkill dùng `%SystemRoot%\System32\taskkill.exe`.
- **Watchdog / request id:** mỗi request có id tăng dần, backend echo id trong mọi event/`__bridge_end__`/fail; UI bỏ qua response cũ sau khi force-reset — không ghi nhầm lịch sử/lệnh mới.
- **Updater:** rollback dừng exe mới + python con trước khi copy `.bak`, kiểm errorlevel, không khởi động lại bản lỗi; xoá `Toolbox.exe.bak` sau cập nhật thành công.
- **Khác:** settings/queue/history đọc được UTF-16/UTF-32 BOM; `decode_text_file` thêm UTF-32BE; bỏ ghi thẳng không atomic khi MoveFileEx lỗi; banner xác nhận hiển thị toàn cục mọi tab; docs override đúng; test mới.
- Test: **115** backend-bridge + **81** integration + **12** Rust unit = **208 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + build_bundle.py + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.4-full.zip` ở Releases.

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
