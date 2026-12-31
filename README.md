# Toolbox v3.2.14

Toolbox Windows: **frontend Rust/iced 0.14** + **backend Python** (`toolbox_backend.py`).

## Tải bản chạy

Vào **Releases** → `v3.2.14`: chỉ cần `Toolbox.exe` là chạy (tự giải nén backend+runtime vào `%LOCALAPPDATA%\Toolbox\source-code`), hoặc `Toolbox-update.zip` / `Toolbox-v3.2.14-full.zip`.

## Có gì ở v3.2.14

- Pin cứng SHA-256 yt-dlp 2026.12.12, deno 2.9.10, ffmpeg, aria2c; tải từ URL versioned; verify hash ghim trước khi chạy; tắt plugin dirs khi Admin.
- Kế thừa: VNU HTML UTF-8/16/32 BOM, ghi atomic tmp unique, System32 resolver toàn backend, portable verify full runtime, rollback giữ app cũ/cleanup, checkbox Restore Point disable thật, palette 9 dòng, updater ẩn console.
- Test: 118 backend-bridge + 81 integration + 12 Rust = 211 PASS; build 0 lỗi/0 warning.

Repo chỉ chứa mã nguồn (`README.md` + `source-code/`).
