# Toolbox v3.1.1

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.1`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source.
- `Toolbox-v3.1.1-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.1

- **Sửa lỗi thông báo lỗi tải:** dòng `ERROR` dùng để chẩn đoán nguyên nhân (DNS/mạng/403/404…) giờ được ghi riêng theo **job tải hiện tại**, không tìm trong log chung nên không thể lấy nhầm lỗi của job cũ; reset sạch khi job xong/hủy/bắt đầu mới.
- **Giữ nguyên từ v3.1.0:**
  - Gợi ý link **CLIPBOARD** (Dùng link này / ✕), kéo-thả file `.txt/.list/.urls` chứa danh sách link.
  - Tự thử lại tối đa 2 lần (1.5s → 3s) khi lỗi tạm thời; lỗi vĩnh viễn (403/404/unsupported/hết dung lượng) dừng ngay.
  - Lỗi viết thân thiện kèm gợi ý xử lý; banner **LỖI TẢI GẦN NHẤT** có **Thử lại / Bỏ qua**.
  - Trung tâm hoạt động: job đang tải, hàng đợi “đang chờ”, lịch sử Xong/Đã huỷ/Lỗi + nút **Mở** file + **↻** tải lại, empty state; toast có hành động (Mở thư mục / Thử lại).
  - Notification hệ thống chỉ khi cửa sổ ẩn/thu nhỏ; tray menu thêm **Mở thư mục tải**.
- **Giữ nguyên từ v3.0.0:** motion system (iced_anim buttons, sidebar spring Ctrl+B, tab crossfade, palette Ctrl+K, skeleton, toast dưới-phải, Giảm chuyển động), bố cục quiet chrome, drawer Cài đặt, tab Sau Cài Win 1 nút Tối ưu an toàn.
- Test: 77 backend-bridge + 78 integration + 9 Rust unit = **164 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.1-full.zip` ở Releases.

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
