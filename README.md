# Toolbox v3.1.4

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.4`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.1.4-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.4 (audit vòng 3 — 4 subagent)

- **High — Restore Point không còn lặp vô hạn:** lỗi tải (vd thiếu Admin) giữ `restore_loaded=true` + lưu `restore_error`; chỉ thử lại khi mở tab hoặc bấm Tải lại; thêm chốt `restore_error.is_empty()` ở auto-chain.
- **Single-instance:** instance 2 tìm đúng cửa sổ process khác (kể cả đang ẩn tray), `ShowWindow(SW_RESTORE)` + `SetForegroundWindow` rồi thoát.
- **Toàn vẹn:** FFmpeg fail-closed khi zip thiếu `ffmpeg.exe` (không ghi SHA giả), thay file atomic qua `.new`; updater kiểm tra backup, rollback `source-code` bằng `/MIR`, giới hạn chờ PID 60s, retry khởi động 30s, dọn `%TEMP%\ToolboxUpdate`; `ensure_deno` xoá `.zip` cả khi lỗi; `_reg_query_value` phân biệt timeout (`exists=None`) không xoá nhầm registry; `_bridge_download` kill child trong `finally`.
- **Undo tweak thật:** `windowsai` có script khôi phục service/feature/EndOfLife; `widgets` lưu snapshot đánh dấu và báo rõ không thể hoàn tác (không tính thành công).
- **An toàn tải app:** bắt buộc chữ ký Authenticode `Valid` cho installer/portable EVKey (không Valid → không chạy, ghi failed); chặn host lạ sau khi scrape (`resolve_app_url`); yt-dlp ép UTF-8 (`PYTHONIOENCODING`/`PYTHONUTF8`); parser `TB|` dùng chung `parse_tb_progress_line` + test FakePopen.
- **UI/UX:** toast bọc `opaque` không click xuyên; panel phải cuộn được ở 980×620; PowerShell xuất UTF-8 (tiếng Việt không thành `?`); rollback resume khi suspend lỗi giữa chừng; WCAG cho icon toast/log `↩`, `btn_tiny` ≥24px; checkbox Restore Point disabled thật khi chờ xác nhận; probe không kẹt khi bridge lỗi; mở thư mục tải trực tiếp không chặn khi bận; `free_disk_info` đọc thư mục cài + cache lỗi; lọc placeholder `--:--`/`Unknown`/`---b/s`; check_update timeout 10s; palette luôn có lệnh Đóng; ghi atomic queue/history; lưu `restore_point` vào settings; `build.rs` lấy version từ Cargo + fail nếu resource lỗi.
- **Dọn code/docs:** bỏ `parse_ytdlp_progress_line`, nhánh chết `__bridge_end__`/`TB|` thô; gộp trùng `ShellExecuteW`, kill/wait bridge, `tiktok/want_cookies`, validate seq Restore Point, điều kiện VNU, ps_cmds MAS; bỏ tham số `preferred` chết; `time_hm` gọn; `load_theme_pref` đọc settings 1 lần; `DL_AUDIO_FORMATS` được dùng chuẩn hoá nhãn; README/DESIGN sửa typo, version 3.1.4; test Admin ổn định (không phụ thuộc quyền/aria2c cài sẵn), thêm test hồi quy.
- Test: **89** backend-bridge + **80** integration + **9** Rust unit = **178 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.4-full.zip` ở Releases.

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
