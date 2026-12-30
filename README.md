# Toolbox v2.12.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.12.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v2.12.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.12.0

- **Motion system đầy đủ:** nút bấm chuyển màu mượt (`iced_anim::widget::button`), thanh bên thu gọn/mở rộng bằng spring (`Ctrl+B`), chuyển tab crossfade + trượt nhẹ, toast stack góc dưới-phải trượt vào/tự ẩn, skeleton shimmer khi backend khởi động, bảng lệnh `Ctrl+K` mở bằng spring.
- **Bảng lệnh `Ctrl+K`:** tìm lệnh không dấu tiếng Việt, `↑/↓` chọn, `Enter` chạy, `Esc` đóng, tự focus ô nhập, phím tắt vẫn ăn khi text_input đang giữ focus.
- **Redesign bố cục theo "quiet chrome":** thanh bên dịu hơn, bỏ card ENGINE rườm rà, điều hướng dạng pill gọn, footer 2 hàng nút + gợi ý phím tắt; header chỉ còn tiêu đề tab + chip trạng thái; card phẳng, bỏ viền lồng card; ghi chú & thuật ngữ ẩn mặc định (nút "Ghi chú & thuật ngữ (5 mục)") — tab Tải Nhạc/Video gọn trong 1 màn hình.
- **Cài đặt dạng drawer bên phải:** không đẩy nội dung/không nhảy layout; đóng bằng nút, `Esc`, hoặc click nền; có bảng phím tắt.
- **Giảm chuyển động:** công tắc trong Cài đặt (lưu `settings.json`) tắt mọi animation, chuyển cảnh tức thì.
- **Sau Cài Win:** 1 nút **Tối ưu an toàn** (23 tweak, snapshot/hoàn tác, checkbox Restore Point) + ghi chú 23 mục 2 cột gọn trong card riêng, card **Công cụ** hàng phẳng (EFI, msconfig, WU, Disk Cleanup, file tạm, NTP, Restore Point).
- **Hiệu năng nghỉ:** subscription chỉ chạy khi cần (tick tải, tray khi bật, toast/skeleton khi đang hiện), stack overlay luôn đủ slot cố định để không reset focus; đo CPU nghỉ ~1% (8s).
- Test: 77 backend-bridge + 78 integration + 6 Rust unit = **161 PASS**.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v2.12.0-full.zip` ở Releases.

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
