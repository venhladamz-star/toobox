# Toolbox v3.1.6

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.6`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.6-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.
- `RevoUninstallerPro-5.5.4-x64-Setup.exe` — bộ cài Revo Uninstaller Pro (giữ nguyên như cũ).

## Có gì ở v3.1.6 (audit vòng 5 — 4 subagent)

- **Toàn vẹn cập nhật:** ký RSA-SHA256 `checksums.sha256` + `signer.cer` trong `Toolbox-update.zip`; verify thumbprint ghim trước khi giải nén; bắt buộc HTTPS cho manifest/package/url (chỉ nới HTTP loopback khi test/dev); updater chỉ `/MIR` rollback khi backup `source-code` thành công (`SRC_BACKUP_OK`/`SRC_HAD_OLD`), tự xoá `(goto)`, xoá `.bak` cũ trước backup.
- **Bridge/treo app:** watchdog theo lệnh + kill cây Python/`taskkill /T`, installer `DEVNULL` + kiểm tra exit code, X khi bận ẩn tray, palette thêm `Thoát ngay (buộc)`, kill cây yt-dlp/ffmpeg/installer khi timeout.
- **Backend:** `download_apps` không xoá file cũ khi fetch lỗi; `reg delete` giá trị vắng mặt là no-op; `undo hiber` bật lại `powercfg /hibernate on`; EVKey đổi thư mục cũ sang tạm rồi swap (rollback nếu lỗi); `probe` phân biệt `None` timeout với hỏng; Restore Point done có `error`; chỉ nhận Ohook khi chữ ký invalid tường minh.
- **Frontend:** `is_probable_url` chặt hơn + `ProbeUrl` validate; updater kiểm tra `apply_update.cmd` tồn tại trong `ToolboxUpdate` + chỉ 100% khi updated; `fold_vi` bỏ dấu tổ hợp NFD; history neutral/lọc label rỗng; bridge fail reset `backend_ok`/progress/restore_error; tab 2 tự retry khi rảnh; latest truncate; disabled button contrast; save settings báo lỗi; docs/comment khớp.
- Test: **94** backend-bridge + **81** integration + **9** Rust unit = **184 PASS**; build 0 lỗi/0 warning.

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

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.6-full.zip` ở Releases.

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
