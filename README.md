# Toolbox v3.1.5

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.5`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.1.5-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.5 (audit vòng 4 — 4 subagent)

- **Backend High:** `_bridge_app_download` lỗi mở cài đặt/giải nén Phase B được cộng vào `failed` + gỡ khỏi `ok` (không còn báo `ok=true` sai); `proc.wait(timeout=900)` + kill khi installer treo; EVKey giải nén vào thư mục tạm rồi verify chữ ký trước khi đưa vào thư mục chính thức.
- **Undo tweak:** `windowsai` báo `partial=true`, `ok=false` kèm lý do Appx đã gỡ cần cài lại từ Microsoft Store (UI không báo thành công trọn vẹn); `widgets` vẫn báo rõ không thể hoàn tác.
- **Toàn vẹn:** `_ytdlp_run` ép UTF-8; `_bridge_mas` prefix UTF-8 PowerShell; `ensure_deno` ghi `.new` + `os.replace` atomic; updater tự xoá kiểu `(goto)` (cmd không còn "batch file cannot be found"), xoá `.bak` cũ trước backup, dọn `source-code.bak` sau cập nhật thành công; `resolve_app_url` chặn hạ cấp HTTPS + bỏ tham số chết; FFmpeg không xoá nhầm `ffmpeg_dir`; `download_apps` không xoá file cũ trước khi tải lại; `_vnu_kill_browser` khớp đúng `--user-data-dir=`; validate `SystemDrive`; `reg query` timeout chính xác; bỏ `_YTDLP_LOCK`, gộp timeout tweak, bỏ IPC `run_tweak`/`undo_tweak` thừa.
- **Frontend UI/UX:** sửa tràn ngang 980×620 (history/queue/status header/apps footer, text `width(Length::Fill)`, nút xuống dòng riêng); reset `progress`/`detail` sau kiểm tra trạng thái; updater stale `updated:false` và thiếu `script`; huỷ tải không log trùng; toast lỗi Restore Point; validate URL khi tải/dán; style checkbox disabled rõ ràng; bỏ `ui_theme.txt`/`HistoryItem.url` chết; `build.rs` fail nếu thiếu `CARGO_PKG_VERSION`; palette Enter vào lệnh Đóng; reduced-motion không còn frame `Target`; docs/comment sửa khớp.
- Test: **90** backend-bridge + **81** integration + **9** Rust unit = **180 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.5-full.zip` ở Releases.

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
