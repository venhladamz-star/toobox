# Toolbox v2.5.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng gồm 5 tab: Tải Nhạc/Video (yt-dlp + aria2c + ffmpeg, hàng đợi, tạm dừng/hủy, lịch sử, proxy, phụ đề),
Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (tweak + restore point + xoá điểm khôi phục + dọn Windows Update), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.5.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-v2.5.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.5.0

- **Xoá điểm khôi phục hệ thống:** tab Sau Cài Win → chọn 1 điểm → bấm **Xoá điểm đã chọn** → xác nhận (cần quyền Admin; chỉ xoá đúng điểm đó qua Windows API `srclient.dll!SRRemoveRestorePoint`, không đụng dữ liệu cá nhân hay điểm khác).
- Giữ nguyên toàn bộ tính năng v2.4.0 (single-instance, log xoay vòng, tự cập nhật có verify chữ ký + rollback, hàng đợi/hủy tải, tray/thông báo, proxy/tốc độ/phụ đề, ghi nhớ cài đặt, giao diện tối).

## Cấu trúc repo

```
.
├── README.md
├── RevoUninstallerPro-5.5.4-x64-Setup.exe   ← giữ nguyên
└── source-code/
    ├── README.md                ← hướng dẫn chi tiết
    ├── toolbox_backend.py       ← backend Python
    └── frontend/                ← mã nguồn Rust/iced
        ├── Cargo.toml, Cargo.lock, build.rs
        ├── src/main.rs
        ├── assets/              ← logo
        ├── tests/               ← 64 backend-bridge + 77 integration tests
        └── docs/                ← thiết kế + parity plan
```

Repo chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng ~312 MB);
bản đầy đủ nằm trong `Toolbox-v2.5.0-full.zip` ở Releases hoặc backend tự tải tool còn thiếu kèm verify checksum.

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
```

## Phát hành bản mới (auto-update)

Tạo GitHub Release với tag `vX.Y.Z` lớn hơn `APP_VERSION` trong `source-code/toolbox_backend.py` và đính kèm
asset tên đúng `Toolbox.exe` (GitHub tự tính digest SHA-256). App sẽ tự phát hiện, tải, verify SHA-256 +
chữ ký Authenticode ghim thumbprint publisher, backup `.bak` rồi thay exe và rollback nếu bản mới lỗi.

Lưu ý: chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
