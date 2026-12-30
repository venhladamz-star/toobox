# Toolbox v2.7.0

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video (yt-dlp + aria2c + ffmpeg, hàng đợi, tạm dừng/hủy, lịch sử),
Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (tweak + restore point + xoá điểm khôi phục + dọn Windows Update), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v2.7.0`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (app dùng asset này khi bấm Cập nhật).
- `Toolbox-v2.7.0-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì mới ở v2.7.0 (P0 + P1)

P0:
- **Cửa sổ không còn vượt màn hình:** kích thước/vị trí lưu trong `settings.json` được kẹp vào work area (trừ viền/title bar), không lưu khi maximize/minimize, min size 980×620.
- **Tự kiểm tra cập nhật:** tự check khi khởi động + mỗi 6 giờ, hiện badge “⬆ Có bản mới” + banner ghi chú thay đổi trước khi bấm **Cập nhật ngay**; bấm **Để sau** để ẩn.
- **Tự cập nhật cả backend:** release có asset `Toolbox-update.zip` (checksums.sha256 từng file, verify chữ ký exe, robocopy vào `source-code/`).
- **Contrast/accessibility:** sửa màu nút tím/đỏ và icon checkbox ở theme tối đạt WCAG AA ≥4.5:1; chữ nhỏ nhất 11px.

P1:
- **Hàng đợi & lịch sử đầy đủ:** panel Trạng thái cuộn hiển thị toàn bộ hàng đợi và lịch sử (tối đa 30); lịch sử có nút ↻ tải lại theo đúng thông số cũ và nút **Xoá lịch sử**.
- **Dọn file dở khi hủy tải:** tự xoá `.part/.ytdl/.temp/.tmp` của lượt tải vừa hủy và báo số file đã dọn.
- **Tùy chọn tray/thông báo:** nút **Cài đặt** bật/tắt “Đóng / thu nhỏ xuống system tray” và “Hiện thông báo khi tải xong / lỗi / có bản mới”.
- **Cửa sổ & tray:** Close/minimize ẩn xuống tray khi bật tùy chọn; nhấp đúp icon mở lại; chuột phải → Thoát thoát hẳn kể cả khi đang bật chế độ tray.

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
        ├── tests/               ← 64 backend-bridge + 78 integration tests
        └── docs/                ← thiết kế + parity plan
```

Repo chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng ~312 MB);
bản đầy đủ nằm trong `Toolbox-v2.7.0-full.zip` ở Releases hoặc backend tự tải tool còn thiếu kèm verify checksum.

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
asset tên đúng `Toolbox.exe` (và tùy chọn `Toolbox-update.zip` để cập nhật cả source-code). GitHub tự tính
digest SHA-256; app so sánh version, hiện ghi chú, tải về verify SHA-256 + chữ ký Authenticode ghim thumbprint
publisher, backup `.bak` rồi thay exe/robocopy source và rollback nếu bản mới lỗi.

Lưu ý: chữ ký hiện là self-signed (`CN=Toolbox Local Code Signing`) nên Windows có thể vẫn cảnh báo SmartScreen.
