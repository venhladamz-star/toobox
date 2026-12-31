# Toolbox v3.2.5

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.2.5`:

- `Toolbox.exe` — **chỉ cần 1 file này là chạy được**. Exe đã nhúng sẵn backend Python + runtime Python; lần đầu chạy tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code` (các tool nặng ffmpeg/deno/yt-dlp/aria2c tự tải khi cần). Tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode.
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.2.5-full.zip` — bản portable đầy đủ (offline): `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library` với sẵn ffmpeg/deno/yt-dlp/aria2c; có marker `RELEASE_BUILD` khoá override dev).

## Có gì ở v3.2.5 (audit vòng 15 — 4 subagent)

- **Fail-closed backend:** bỏ fallback `toolbox_backend.py`/`python` theo CWD/PATH; chỉ chạy script tuyệt đối đã xác minh (portable có runtime cạnh exe hoặc bundle manifest SHA-256).
- **Dev/test flags:** `TOOLBOX_ALLOW_MULTI`, `TOOLBOX_ALLOW_LOCAL_VNU` chỉ có tác dụng ở debug/source; full.zip có `RELEASE_BUILD` nên override URL/signer bị khoá cả bản portable.
- **Updater rollback:** `TARGET_NEW` + `rollback_fail`: không khởi động lại bản lỗi/source hỏng, kiểm errorlevel khi copy `.bak`/robocopy restore, xoá exe mới nếu không có bản cũ; từ chối đường dẫn chứa `%`.
- **Khác:** `kill_bridge_proc` diệt cả cây bằng taskkill System32; `taskkill`/`powershell` ở đường xác minh chữ ký/MAS dùng System32; ConfirmYes không mất thao tác khi đang bận; cache resolve backend một lần kể cả standalone; MAS cap 24KB; banner động số tweak; docs.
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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.2.5-full.zip` ở Releases.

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
