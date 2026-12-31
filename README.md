# Toolbox v3.1.9

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`, bridge JSON-line thường trú).
Ứng dụng 5 tab: Tải Nhạc/Video, Tải Ứng Dụng, Kích Hoạt Windows/Office, Sau Cài Win (Tối ưu an toàn + Công cụ + Restore Point), Đăng Ký Học VNU (CDP tự viết).

## Tải bản chạy

Vào mục **Releases** → bản mới nhất `v3.1.9`:

- `Toolbox.exe` — app chính (tự cập nhật qua GitHub Releases, verify SHA-256 + chữ ký Authenticode).
- `Toolbox-update.zip` — gói tự cập nhật kèm backend + source (checksums.sha256 được ký RSA-SHA256 + signer.cer).
- `Toolbox-v3.1.9-full.zip` — bản đầy đủ: `Toolbox.exe` + `source-code/` (gồm `runtime/python`, `important_library`, mã nguồn). Giải nén rồi chạy `Toolbox.exe`.

## Có gì ở v3.1.9 (audit vòng 8 — 4 subagent)

- **Phân phối sạch:** bỏ `RevoUninstallerPro-5.5.4-x64-Setup.exe` (không có chữ ký Authenticode) khỏi release và repo; repo chỉ còn mã nguồn + 3 asset Toolbox.
- **VNU:** allowlist chặn backslash/userinfo/control/port xấu; frontend để backend quyết định; `_vnu_clear_session` xoá file read-only đúng và trả True khi profile sạch; cap HTML VNU 10 MB / 5000 lớp; CDP loopback bỏ proxy.
- **Tweaks:** `snapshot_tweak` giữ `old` gốc + ghi atomic; `activity` đặt `EnableActivityFeed=0`.
- **Watchdog/updater:** timeout worst-case (run/undo tweaks 3600s, probe 600s, app_update/office 1200s); `valid_update_script` nhận thêm `TMPDIR`; script update tự `rmdir` thư mục; GUI Popen (Edge/msconfig/cleanmgr) `DEVNULL` không giữ pipe.
- **Backend/khác:** `_safe_rel_path` chặn ký tự điều khiển; `verify_deno_zip` dùng `fetch_text`; docs/version 3.1.9.
- Test: **103** backend-bridge + **81** integration + **10** Rust unit = **194 PASS**; build 0 lỗi/0 warning.

## Cấu trúc repo

```
.
├── README.md
└── source-code/
    ├── README.md
    ├── toolbox_backend.py
    └── frontend/ (Rust/iced + tests + docs/design/DESIGN.md)
```

Repo chỉ chứa mã nguồn; bản đầy đủ nằm trong `Toolbox-v3.1.9-full.zip` ở Releases.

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
