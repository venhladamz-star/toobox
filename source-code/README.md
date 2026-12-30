# Toolbox — source code

Bản chính: **Rust/iced 2.8.0** (frontend) + **Python backend** (`toolbox_backend.py`, bridge JSON-line thường trú).

## Cấu trúc

```
Toolbox/
├── Toolbox.exe              ← chạy app (Rust, đã nhúng icon + version 2.8.0)
└── source-code/
    ├── toolbox_backend.py   ← backend Python (không còn Tkinter/UI)
    ├── runtime/python/      ← Python 3.13.15 embeddable + psutil (app tự dùng, KHÔNG cần Python hệ thống)
    ├── important_library/   ← yt-dlp.exe, deno.exe, aria2c.exe, ffmpeg/
    ├── Toolbox Downloads/   ← thư mục tải mặc định + file log xuất ra
    ├── logs/                ← toolbox.log (tự tạo khi chạy)
    ├── README.md
    └── frontend/            ← mã nguồn Rust (iced 0.14)
        ├── Cargo.toml, Cargo.lock, build.rs
        ├── src/main.rs      ← toàn bộ UI + bridge client
        ├── assets/          ← logo (PNG/ICO)
        ├── tests/           ← test backend/bridge/integration
        └── docs/            ← thiết kế (DESIGN.md) + parity plan
```

## Chạy

Chạy `Toolbox.exe` — app tự dùng Python đóng gói sẵn trong `source-code\runtime\python\python.exe`, không cần cài Python. Chỉ cần Microsoft Edge cho tab Đăng Ký Học.

> Repo GitHub chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng lớn).
> Bản chạy đầy đủ nằm ở mục **Releases**: `Toolbox-v2.8.0-full.zip` (giải nén rồi chạy `Toolbox.exe`) hoặc tự tải `Toolbox.exe` + bộ source; các tool `yt-dlp/deno/aria2c/ffmpeg` sẽ được backend tự tải và verify checksum nếu thiếu.

## Build lại frontend

```powershell
cd frontend
cargo build --release
Copy-Item target\release\toolk-rust.exe ..\..\Toolbox.exe -Force
```

## Test

```powershell
cd frontend
..\runtime\python\python.exe -B -X utf8 tests\test_backend_bridge.py
..\runtime\python\python.exe -B -X utf8 tests\test_integration_flows.py
```

## Tự cập nhật

Nút **Kiểm tra cập nhật** (sidebar) gọi GitHub Releases API của repo mặc định:
`https://api.github.com/repos/venhladamz-star/toobox/releases/latest`.

- **Phát hành bản mới:** tạo GitHub Release với tag dạng `vX.Y.Z` (lớn hơn `APP_VERSION`
  trong `toolbox_backend.py`) và đính kèm asset tên đúng `Toolbox.exe`. GitHub tự tính
  `digest: sha256:...`; app so sánh version, tải exe mới, verify SHA-256 + chữ ký
  Authenticode (ghim thumbprint publisher, `update_signer.txt` / `TOOLBOX_UPDATE_SIGNER`),
  backup `Toolbox.exe.bak`, thay exe và tự rollback nếu bản mới không khởi động.
- **Gói nhiều file (tùy chọn):** đính kèm thêm `Toolbox-update.zip` gồm `Toolbox.exe` và
  `source-code/...` kèm `checksums.sha256` (mỗi dòng `<sha256>  <đường dẫn>`). App verify
  từng file, chặn path traversal, giải nén rồi robocopy vào thư mục cài đặt.
- **Ghi chú:** backend/runtime/tools chỉ tự cập nhật khi có gói zip; không có gói thì chỉ
  thay `Toolbox.exe`. Chữ ký hiện là self-signed nên Windows vẫn có thể cảnh báo SmartScreen.
- **Đổi nguồn cập nhật:** đặt `source-code\update_url.txt` hoặc biến môi trường
  `TOOLBOX_UPDATE_URL` (nhận URL GitHub repo/release API, hoặc URL `manifest.json` dạng
  `{version, url, sha256, notes}`).

## Tính năng vận hành (v2.8.0)

- **Single-instance:** mở app lần 2 sẽ focus cửa sổ đang chạy rồi thoát.
- **Log xoay vòng:** `source-code\logs\toolbox.log` tự xoay 5 MB (giữ `.1`–`.3`).
- **Hàng đợi & lịch sử tải:** lưu ở `source-code\queue.json` / `history.json`, tự chạy tiếp
  hàng đợi khi mở lại; hiển thị đầy đủ (cuộn) trong panel Trạng thái, nút ↑/↓/✕ từng mục;
  lịch sử có nút ↻ tải lại và **Xoá lịch sử**.
- **Hủy tải:** nút `✕ Hủy` kill cả cây tiến trình tải và tự dọn file tạm `.part/.ytdl/.tmp`
  còn dở của lượt tải đó; `Tạm dừng`/`Tiếp tục` vẫn dùng suspend/resume.
- **System tray & thông báo:** nút `Ẩn xuống tray`, nhấp đúp icon để mở lại, chuột phải có
  menu Mở/Thoát; nút **Cài đặt** bật/tắt “Đóng / thu nhỏ xuống system tray” và thông báo.
- **Cửa sổ an toàn:** kích thước/vị trí được kẹp trong work area màn hình (kể cả khi cấu
  hình cũ bị lỗi), không lưu size lúc maximize/minimize, min size 980×620.
- **Tự kiểm tra cập nhật:** tự check khi khởi động + mỗi 6 giờ, hiện badge “Có bản mới” và
  banner ghi chú thay đổi trước khi bấm **Cập nhật ngay**.
- **Tùy chọn tải:** tải cả playlist, cookie trình duyệt, cắt quảng cáo (SponsorBlock), phụ đề
  + chapters (chọn ngôn ngữ), PO Token (YouTube); hiển thị tốc độ/ETA và dung lượng ổ đĩa trống.
- **Ghi chú 2 cột:** mẹo tải + giải thích thuật ngữ (cookie trình duyệt, SponsorBlock, phụ
  đề/chapters, PO Token).
- **Xoá điểm khôi phục:** tab Sau Cài Win chọn 1 điểm rồi bấm **Xoá điểm đã chọn** (xác nhận;
  cần Admin; chỉ xoá đúng điểm đó qua `srclient.dll!SRRemoveRestorePoint`).
- **WinUtil tweaks (ChrisTitusTech/winutil):** tab Sau Cài Win có thêm 34 tweak chia nhóm
  Essential (A), Giao diện (B), Nâng cao (C): Activity History, Widgets, Location, Consumer
  Features, Telemetry, Delivery Optimization, Auto Folder Discovery, End Task, Start layout,
  Store Search, WPBT, Device Metadata; Dark theme, đuôi file, file ẩn, taskbar căn giữa/Search/
  Task View, tắt Bing Search/gợi ý Start, ẩn Settings Home, Lock Screen, Sticky Keys, Num Lock,
  Scrollbars, tắt tăng tốc chuột, Window Snapping, Game Mode, Long Paths; Classic context menu,
  ẩn Home/Gallery, tắt & gỡ Windows AI/Copilot, tắt WSearch, tắt Teredo — kèm snapshot/undo
  registry + script undo riêng (một số tweak WinUtil chỉ có hiệu lực trên Windows 11).
- **Tác vụ WinUtil một lần:** Dọn Disk Cleanup/WinSxS (DISM StartComponentCleanup /ResetBase +
  cleanmgr), Xoá file tạm (%TEMP%, C:\Windows\Temp, giữ `remoteIpMoProxy_*`), Sửa NTP
  `pool.ntp.org` (w32tm config + restart w32time + resync).
- **Ghi nhớ:** theme, tùy chọn tải, cài đặt tray/thông báo, kích thước/vị trí cửa sổ trong
  `source-code\settings.json`.
- **Accessibility:** chữ tối thiểu 11px, màu chữ/nền đạt WCAG AA (≥4.5:1) ở cả theme sáng
  và tối (có test tự động).
- **Checksum tools:** yt-dlp cập nhật bằng tải + verify `SHA2-256SUMS`; Deno dùng digest
  GitHub, fallback `.sha256sum` (fail closed).
