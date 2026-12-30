# Toolbox v3.0.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.0.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.0.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.0.0

- **Motion system đầy đủ:** nút bấm mượt (`iced_anim::widget::button`), thanh bên thu gọn/mở rộng bằng spring (`Ctrl+B`), chuyển tab crossfade + trượt nhẹ, toast stack góc dưới-phải trượt vào/tự ẩn, skeleton shimmer khi backend khởi động, bảng lệnh `Ctrl+K` mở bằng spring.
- **Bảng lệnh `Ctrl+K`:** tìm lệnh không dấu tiếng Việt, `↑/↓` chọn, `Enter` chạy, `Esc` đóng, tự focus ô nhập, phím tắt vẫn ăn khi text_input đang giữ focus.
- **Bố cục “quiet chrome”:** thanh bên dịu + gọn (pill điều hướng, footer 2 hàng nút + gợi ý phím tắt), header chỉ còn tiêu đề tab + chip trạng thái, card phẳng không viền lồng nhau, ghi chú & thuật ngữ ẩn mặc định (nút "Ghi chú & thuật ngữ (5 mục)"), tab Sau Cài Win tách 2 card (Tối ưu an toàn · Công cụ) với ghi chú 23 mục 2 cột gọn.
- **Cài đặt dạng drawer bên phải:** đóng bằng nút / `Esc` / click nền, không đẩy layout; kèm bảng phím tắt; công tắc Giảm chuyển động (lưu `settings.json`).
- **Sau Cài Win:** 1 nút **Tối ưu an toàn** (23 tweak, snapshot/hoàn tác, checkbox Restore Point) + **Công cụ** hàng phẳng (EFI, msconfig, WU, Disk Cleanup, file tạm, NTP, Restore Point).
- **Audit v3.0.0:** build 0 lỗi / 0 warning, không code chết/không import thừa, xoá tài liệu cũ (parity plan, ảnh preview cũ), cập nhật design contract; 77 backend-bridge + 78 integration + 6 Rust unit = **161 PASS**; UI smoke test thực tế 5 tab, palette, drawer, sidebar, toast, skeleton; CPU nghỉ ~1%; dọn sạch target/temp/process.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.0.0-full.zip` ở Releases.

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
