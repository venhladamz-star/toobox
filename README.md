# Toolbox v3.2.2

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.2`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.2-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c).

## Có gì ở v3.2.2 (audit vòng 12)

- **Updater bảo mật:** khoá override `update_url.txt`/`update_signer.txt`/env — bản release luôn dùng URL GitHub Releases + thumbprint ghim (`TOOLBOX_ALLOW_UPDATE_OVERRIDE=1` chỉ dành cho test/dev).
- **Kích hoạt:** thêm bước xác nhận rõ ràng trước khi tải & chạy script MAS PowerShell từ `https://get.activated.win` (cảnh báo cần mạng/quyền).
- **Updater verify_start:** kiểm đúng đường dẫn exe đích (`Get-Process ... $_.Path -eq <target>`) thay vì chỉ tên ảnh `Toolbox.exe` — không báo thành công giả khi instance cũ/đổi tên exe.
- **Kế thừa v3.2.1:** exe đơn lẻ tar Unicode + staging verify SHA-256/reparse point, resolver Python/script thống nhất, rollback `/E` giữ `source-code.bak`, backup loại trừ dữ liệu người dùng/tools, đọc file thả UTF-16, VNU `sai mật khẩu`, gỡ toàn bộ animation.
- Test: **111** backend-bridge + **81** integration + **11** Rust unit = **203 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + build_bundle.py + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.2-full.zip` ở Releases.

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
