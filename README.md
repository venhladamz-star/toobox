# Toolbox v2.9.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (tweak + công cụ + restore point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.9.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v2.9.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.9.0

- **Gộp 1 vùng duy nhất tab Sau Cài Win:** tweak + công cụ + điểm khôi phục nằm trong 1 card cuộn liên tục, không chia card/nhóm rời.
- **S3 viết lại:** nút **“Hiệu ứng: bóng cửa sổ + ảnh thu nhỏ + mượt chữ”** đặt đúng 3 hiệu ứng (Show shadows under windows, Show thumbnails instead of icons, Smooth edges of screen fonts) và tắt các hiệu ứng khác; có snapshot/undo registry.
- **S2, S7 sang nhóm Công cụ:** Ẩn phân vùng EFI/Recovery + Mở msconfig thành nút công cụ (không còn checkbox trùng).
- **Giảm còn 23 tweak gọn:** bỏ A8,A9,A10,A11; B4 (taskbar căn giữa/Search/Task View), B10,B11,B12,B13 (Snapping/Game Mode),B14; C2,C4,C6 và gộp toàn bộ giao diện.
- **Giữ WinUtil A/B/C đã lọc:** Hibernate, Hiệu ứng 3 mục, Cortana, menu, app nền; Activity History, Widgets, Location, Consumer Features, Telemetry, Delivery Optimization, WPBT, Device Metadata; Dark theme, đuôi file, file ẩn, tắt Bing Search, tắt gợi ý Start, ẩn Settings Home, Lock Screen, Sticky Keys; Classic context menu, Windows AI/Copilot.
- **Tác vụ:** Quét/Ẩn EFI, msconfig, Dọn cache WU, Dọn Disk Cleanup/WinSxS, Xoá file tạm, Sửa NTP pool.ntp.org, Restore Point.
- **Chống Not Responding:** cache HWND cửa sổ chính thay vì EnumWindows mỗi event/timer, cache dung lượng ổ đĩa 3 giây, giảm nhịp tick 25ms → 50ms.

## Cấu trúc repo

```
.
├── README.md
├── RevoUninstallerPro-5.5.4-x64-Setup.exe   ← giữ nguyên
└── source-code/
    ├── README.md                ← hướng dẫn chi tiết
    ├── toolbox_backend.py       ← backend Python (23 tweaks + công cụ WinUtil)
    └── frontend/                ← mã nguồn Rust/iced
        ├── Cargo.toml, Cargo.lock, build.rs
        ├── src/main.rs
        ├── assets/              ← logo
        ├── tests/               ← 77 backend-bridge + 78 integration tests
        └── docs/                ← thiết kế + parity plan
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v2.9.0-full.zip` ở Releases.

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

Tạo GitHub Release tag `vX.Y.Z` lớn hơn `APP_VERSION`, đính kèm `Toolbox.exe` (và `Toolbox-update.zip` để cập nhật
cả source-code). Chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
