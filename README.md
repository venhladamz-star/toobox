# Toolbox v3.2.3

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.3`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.3-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c).

## Có gì ở v3.2.3 (audit vòng 13 — 4 subagent)

- **Sửa Critical mất dữ liệu exe đơn lẻ:** khi đổi version chỉ thay các entry bundle (`toolbox_backend.py`, `runtime/`, `bundle_manifest.sha256`, `bundle_version.txt`), giữ nguyên `settings.json`/`queue.json`/`history.json`/`logs/`/`Toolbox Downloads/`/`important_library/`; verify manifest SHA-256 toàn bộ runtime + chống reparse từng file.
- **Update check hết lỗi 403 rate limit:** khi GitHub API ẩn danh bị 403/429, tự fallback sang trang GitHub Releases HTML để lấy tag + digest sha256 của asset (không cần token).
- **Bảo mật MAS:** tải script về file tạm, kiểm SHA-256 ghim mới chạy (fail-closed); có xác nhận rõ ràng trước khi kích hoạt (banner hiện ở mọi tab).
- **Updater:** `DEV_UPDATE_OVERRIDE` build-time (bundle release = False nên env override bị bỏ qua); apply cũng loại trừ dữ liệu người dùng/tools (`/XD`/`/XF`); `verify_start` kiểm đúng đường dẫn exe + chờ Python bridge con; rollback `/E` giữ `source-code.bak` khi lỗi; tar chỉ dùng `%SystemRoot%\System32\tar.exe`.
- **Xác nhận thao tác nguy hiểm:** thêm banner xác nhận cho Tối ưu an toàn (23 tweak), Disk Cleanup/WinSxS, Xoá file tạm, NTP pool.
- **Frontend:** đọc file thả UTF-16/UTF-32 có BOM; giữ nguyên toàn bộ animation đã gỡ từ v3.2.0.
- Test: **114** backend-bridge + **81** integration + **12** Rust unit = **207 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + build_bundle.py + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.3-full.zip` ở Releases.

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
