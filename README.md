# Toolbox v2.8.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (tweak hệ thống + WinUtil + restore point + công cụ), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.8.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (app dùng asset này khi bấm Cập nhật).
- `Toolbox-v2.8.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.8.0

Tham khảo bộ tweak **ChrisTitusTech/winutil** (`config/tweaks.json`, `config/feature.json`):

- **FULL A — Essential Tweaks (12):** Activity History, Widgets, Location Tracking, Consumer Features, Telemetry (13 registry + Defender sample consent + POWERSHELL_TELEMETRY_OPTOUT), Delivery Optimization, Explorer Auto Folder Discovery, End Task khi chuột phải taskbar, Start Menu Previous Layout (25H2), Store Recommended Search (ACL), WPBT, Prevent Device Companion Apps.
- **FULL B — Customize Preferences (17):** Dark theme Windows, hiện đuôi file, hiện file ẩn, taskbar căn giữa (Win11), Search trên taskbar, nút Task View, tắt Bing Search, tắt gợi ý Start Menu, ẩn trang Home của Settings, tắt Lock Screen, tắt Sticky Keys, Num Lock khi khởi động, thanh cuộn luôn hiện, tắt tăng tốc chuột, Window Snapping, Game Mode, Long Paths (>260 ký tự).
- **C1, C2, C3, C4, C6 — Advanced Tweaks:** menu chuột phải kiểu cũ (Win11), ẩn Home & Gallery trong Explorer, tắt & gỡ Windows AI/Copilot (kèm guard Win10), tắt Windows Search Indexing (WSearch), tắt Teredo.
- **D5 — NTP pool.ntp.org:** `w32tm /config /manualpeerlist:"pool.ntp.org,0x8"` + restart w32time + resync.
- **Tác vụ một lần:** Dọn Disk Cleanup/WinSxS (DISM StartComponentCleanup /ResetBase + cleanmgr /VERYLOWDISK), Xoá file tạm (%TEMP%, %TMP%, C:\Windows\Temp — giữ `remoteIpMoProxy_*`).
- **An toàn:** registry được snapshot trước khi sửa để Hoàn tác; tweak dùng PowerShell có script undo riêng; một số tweak chỉ có hiệu lực trên Windows 11 (Win10 sẽ ghi key vô hại và có thể không thay đổi UI). Tất cả 20 script PowerShell đã được kiểm tra cú pháp bằng PowerShell Parser.
- Giữ nguyên v2.7.0: clamp cửa sổ, tự check update + ghi chú, update zip backend, queue/history đầy đủ + retry/xoá lịch sử, dọn file dở khi hủy tải, cài đặt tray/thông báo, WCAG AA.

## Cấu trúc repo

```
.
├── README.md
├── RevoUninstallerPro-5.5.4-x64-Setup.exe   ← giữ nguyên
└── source-code/
    ├── README.md                ← hướng dẫn chi tiết
    ├── toolbox_backend.py       ← backend Python (41 tweaks + 3 action WinUtil)
    └── frontend/                ← mã nguồn Rust/iced
        ├── Cargo.toml, Cargo.lock, build.rs
        ├── src/main.rs
        ├── assets/              ← logo
        ├── tests/               ← 74 backend-bridge + 78 integration tests
        └── docs/                ← thiết kế + parity plan
```

Repo chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng ~312 MB);
bản đầy đủ nằm trong `Toolbox-v2.8.0-full.zip` ở Releases hoặc backend tự tải tool còn thiếu kèm verify checksum.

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

Tạo GitHub Release với tag `vX.Y.Z` lớn hơn `APP_VERSION` trong `source-code/toolbox_backend.py` và đính kèm
asset tên đúng `Toolbox.exe` + `Toolbox-update.zip` (cập nhật cả source-code). GitHub tự tính digest SHA-256;
app so sánh version, hiện ghi chú, tải về verify SHA-256 + chữ ký Authenticode ghim thumbprint publisher,
backup `.bak` rồi thay exe/robocopy source và rollback nếu bản mới lỗi.

Lưu ý: chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
