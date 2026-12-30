# Toolbox v2.6.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng gồm 5 tab: Tải Nhạc/Video (yt-dlp + aria2c + ffmpeg, hàng đợi, tạm dừng/hủy, lịch sử),
Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (tweak + restore point + xoá điểm khôi phục + dọn Windows Update), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.6.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-v2.6.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.6.0

- **Tab Tải Nhạc/Video gọn hơn:** đã bỏ các mục Proxy, Tốc độ tối đa, Tắt máy khi tải xong và Bỏ qua video đã tải (kèm xử lý backend tương ứng).
- **Ghi chú chia 2 cột:** cột trái là mẹo tải; cột phải **Giải thích thuật ngữ** (Cookie trình duyệt dùng để làm gì, Cắt quảng cáo SponsorBlock, Phụ đề + chapters, PO Token).
- Giữ nguyên v2.5.0/v2.4.0: xoá điểm khôi phục hệ thống, single-instance, log xoay vòng, tự cập nhật verify chữ ký + rollback, hủy/tạm dừng tải, hàng đợi + lịch sử tự lưu, tray/thông báo, phụ đề + PO Token, ghi nhớ cài đặt, giao diện tối.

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
        ├── tests/               ← 64 backend-bridge + 76 integration tests
        └── docs/                ← thiết kế + parity plan
```

Repo chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng ~312 MB);
bản đầy đủ nằm trong `Toolbox-v2.6.0-full.zip` ở Releases hoặc backend tự tải tool còn thiếu kèm verify checksum.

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
