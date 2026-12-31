# Toolbox v3.2.9

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.9`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.9-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c; có marker `RELEASE_BUILD` khoá override dev).

## Có gì ở v3.2.9 (audit vòng 19)

- **System32:** `_resolve_argv` thêm `powercfg`/`msiexec` (msiexec gọi qua System32); script PowerShell dùng đường dẫn System32 cho `explorer`/`powercfg`/`w32tm`; batch updater dùng `%SystemRoot%\System32\tasklist/find/ping/robocopy.exe`.
- **Portable:** verify toàn bộ runtime theo manifest nhúng + hash backend/python + reject file thừa/reparse (tương đương standalone).
- **Rollback updater:** giữ app cũ khi target chưa bị ghi đè (`BAK_OK=0 && TARGET_NEW=0`), chỉ `rollback_fail` khi target mới còn sót; cleanup `/S /Q` thư mục temp mọi nhánh.
- **State/UI:** `start_backend` clear confirm cũ khi chạy lệnh khác; `Activate`/`ApplyTweaks` clear `confirm_seq`; reload danh sách Restore Point sau `run_tweaks` có tạo RP; reparse guard khi giải nén portable EVKey.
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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.9-full.zip` ở Releases.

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
