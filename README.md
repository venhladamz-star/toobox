# Toolbox v3.2.1

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.1`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.1-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c).

## Có gì ở v3.2.1 (audit vòng 11 — 4 subagent)

- **Exe đơn lẻ:** giải nén bằng `current_dir` + đối số ASCII tương đối (hết lỗi `tar` khi đường dẫn có dấu/Unicode); giải nén vào thư mục staging, verify SHA-256 của `toolbox_backend.py` + `runtime/python/python.exe` nhúng và từ chối reparse point trước khi thay thế (fail-closed); `bundle_version.txt` ghi cuối bundle; resolver Python/script thống nhất, bỏ fallback `python` theo PATH.
- **Updater:** backup `source-code` loại trừ `Toolbox Downloads`/`important_library`/`logs`/settings/queue/history; rollback dùng `/E` (không `/MIR`) kiểm errorlevel và giữ `source-code.bak` nếu restore lỗi; chỉ xoá backup khi thành công.
- **Backend:** thêm pattern `sai mật khẩu` cho VNU (không báo nhầm captcha/validation).
- **Frontend:** đọc file thả UTF-16 LE/BE có BOM (Notepad "Unicode"); dọn code thừa sau khi gỡ animation (`pulse`/`tt`).
- **Docs:** sửa literal `\n` trong README, ghi rõ cần `runtime/python` khi build lại từ mã nguồn, bỏ tài liệu "giảm chuyển động"/"Giao diện & chuyển động".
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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.1-full.zip` ở Releases.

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
