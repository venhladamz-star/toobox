# Toolbox v2.10.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + công cụ + restore point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.10.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v2.10.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.10.0

- **1 nút “Tối ưu an toàn”:** gộp toàn bộ 23 tweak thành một nút duy nhất (kèm checkbox Tạo Restore Point trước khi áp dụng + nút Hoàn tác). Không còn 23 checkbox rời.
- **Ghi chú bên dưới:** liệt kê ngắn gọn, dễ hiểu 23 mục theo 2 cột.
- **Vẫn giữ:** công cụ (Quét/Ẩn EFI, msconfig, Tạo Restore Point, Dọn cache WU, Dọn Disk Cleanup/WinSxS, Xoá file tạm, Sửa NTP pool.ntp.org) + Điểm khôi phục trong cùng 1 card cuộn.
- **Đã dọn code chết:** bỏ nhánh `open` trong run_tweak, bỏ nhánh `efi` trong log kết quả tweak; sửa Not Responding (cache HWND, cache dung lượng ổ đĩa, tick 50ms).
- Test: 77 backend-bridge + 78 integration + 4 Rust unit = 159 PASS.

## Cấu trúc repo

```
.
├── README.md
├── RevoUninstallerPro-5.5.4-x64-Setup.exe   ← giữ nguyên
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + docs)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v2.10.0-full.zip` ở Releases.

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
