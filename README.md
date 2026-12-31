# Toolbox v3.1.7

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.7`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.7-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.7 (audit vòng 6 — 4 subagent)

- **Watchdog/bridge:** watchdog theo inactivity (refresh `busy_since` khi có JSON/progress), kill cây Python nhưng giữ `busy`/`pending` chờ `__bridge_fail__` đúng request (không giết oan/race); `backend_ok` tự bật lại khi có response/`__DONE__`; chặn vòng lặp `windows_status`↔`office_status` khi bridge fail.
- **Updater:** `valid_update_script` canonicalize đúng `%TEMP%\ToolboxUpdate` + chạy bằng `ShellExecuteW` (an toàn với `&`/`^`/`()`); rollback exe có cờ `BAK_OK` (cả package/exe-only); script có `SRC_BACKUP_OK`/`SRC_HAD_OLD`; `(goto)` self-delete.
- **Backend:** `probe` cài yt-dlp khi thiếu file, phân biệt `None` timeout; `_ytdlp_version` FileNotFoundError → hỏng; FFmpeg `total=None`; Ohook allowlist `NotSigned`/`HashMismatch`; EFI PowerShell `ErrorAction Stop`; chặn redirect HTTPS→HTTP; VNU chỉ HTTPS `*.vnu.edu.vn` (loopback test); `_safe_rel_path` chặn tên thiết bị; cap 200 entry/200MB zip; `reg query` REG_SZ rỗng; config UTF-8-SIG; `_kill_process_tree` fallback nếu taskkill lỗi; sửa typo VNU.
- **Frontend:** Thử lại khi đang đếm ngược chạy ngay (không tạo job trùng); cancel-vs-done; reset restore list/error progress; `progress/detail` reset khi bridge fail; tab2 retry có guard; docs/comment/version khớp.
- Test: **97** backend-bridge + **81** integration + **9** Rust unit = **187 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.7-full.zip` ở Releases.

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
