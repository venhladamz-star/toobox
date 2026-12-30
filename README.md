# Toolbox v3.1.3

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.3`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.1.3-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.3 (audit vòng 2 — 4 subagent)

- **High — Restore Point an toàn:** lưu `confirm_seq` lúc mở xác nhận, banner hiện `#seq`, khoá đổi checkbox khi đang chờ xác nhận, ConfirmYes dùng đúng seq đã lưu (không thể khôi phục/xoá nhầm điểm).
- **Toàn vẹn:** FFmpeg offline/tải lỗi chỉ dùng bản khớp SHA-256 (fail-closed); gói cập nhật có backup + rollback cả `source-code`, check errorlevel, từ chối PID ≤ 0, script UTF-8 + `chcp 65001`; `ensure_ytdlp` timeout `--version` giữ bản hiện tại (không tải lại 23 MB); `_safe_rel_path` chặn `..`/trailing dot/space/ADS; `ffmpeg_zip_top_folders` lọc tên an toàn; tweak id validate regex.
- **Lỗi & bảo mật:** tách đúng `speed`/`eta` (không còn hiện `%` ở tốc độ); lỗi hết dung lượng tiếng Việt là lỗi vĩnh viễn (không retry); `open_path` allowlist downloads/apps + báo lỗi khi `open_path`/`vnu_open_url` thất bại; `open_path_native` chỉ mở file media trong thư mục Toolbox (chặn exe/bat/cmd/ps1/lnk từ history.json); `vnu_login` chỉ nhận URL http/https.
- **UI/UX:** đủ WCAG AA cho accent/dim/danger (có test); `reduce_motion` tắt cả toast/skeleton; ẩn tray kiểm tra `tray::is_ready`; kéo-thả strip BOM, O(n) + tối đa 100 link, save queue 1 lần, không mất job đầu khi bridge chưa sẵn sàng; id ổn định cho queue/history (không trỏ nhầm khi danh sách đổi); settings throttle có flush tự động; suspend yêu cầu đủ cây; probe không gọi trùng khi đang probe; toast `save_log` đúng kết quả; docs sửa 9 mục/10px/token mới.
- **Dọn code:** bỏ `_update_dl_progress_ui`, `DNS_SERVERS`, `PING_TARGETS`, `_bridge_is_admin`, biến chết, gộp `run_cmd`/`_run_cmd`; bỏ arm chết `vnu_parse`; backend 139 định nghĩa top-level không trùng/không import thừa.
- Test: **81** backend-bridge + **78** integration + **9** Rust unit = **168 PASS**; build 0 lỗi/0 warning; smoke UI v3.1.3 OK.
- Giữ nguyên từ v3.1.x/v3.0.0: chip CLIPBOARD, kéo-thả `.txt`, auto-retry 2 lần, error banner, lịch sử Xong/Đã huỷ/Lỗi + Mở/↻, toast action, tray Mở thư mục tải, motion system, quiet chrome, drawer Cài đặt, palette Ctrl+K, Sau Cài Win 1 nút Tối ưu an toàn.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.3-full.zip` ở Releases.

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
