# Toolbox v3.1.8

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.8`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.8-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.8 (audit vòng 7 — 4 subagent)

- **Watchdog/updater:** timeout map đủ dài cho tác vụ nặng (run/undo tweaks/tweak_action 1800s, wu_clean 900s, restore 240–300s, probe 300s, vnu_login 450s…); thư mục update random `ToolboxUpdate-*`, backend trả `script_sha256`; frontend băm SHA-256 kiểm tra lại script + canonicalize trong TEMP/TMP trước `ShellExecuteW`; `kill_backend_tree` chỉ xoá PID khi taskkill thành công + fallback sau 2 lần.
- **Frontend:** `is_probable_url` so prefix ASCII theo byte (hết panic Unicode KELVIN SIGN); VNU mở URL chỉ HTTPS `*.vnu.edu.vn`; reset progress khi restore lỗi.
- **Backend:** VNU chỉ HTTPS `*.vnu.edu.vn` cho login/open_url/redirect (loopback chỉ khi cờ test), `_VnuWS` chỉ ws loopback đúng port + kiểm `Sec-WebSocket-Accept`; `_ytdlp_version` OSError→hỏng, TimeoutExpired→None; `_safe_rel_path` chặn `CON .txt`/`CONIN$`/`CONOUT$`/`COM¹`/ký tự cấm; EVKey giải nén từng entry có cap 200 file/200MB.
- Test: **100** backend-bridge + **81** integration + **10** Rust unit = **191 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.8-full.zip` ở Releases.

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
