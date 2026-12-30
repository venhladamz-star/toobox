# Parity Plan — Python backend → Rust backend

Mục tiêu: xác định **chính xác** những gì phải port để bản Rust đạt **100% chức năng như Python `1.10.19.0`**, theo thứ tự ưu tiên và tiêu chí test rõ ràng.

## 0. Định nghĩa "100% parity"

Chỉ được tuyên bố 100% khi đạt đủ **4 lớp**:

1. **Feature parity:** tất cả mục trong bảng A–F bên dưới có trong Rust backend (hoặc được thay bằng hành vi tương đương đã duyệt).
2. **Behavior parity:** cùng input → cùng output/kết quả (cùng tên file, thư mục, registry key, exit code, log chính).
3. **Safety parity:** snapshot/undo registry, cảnh báo chữ ký số, UAC/Admin, không phá dữ liệu khi lỗi giữa chừng, có fallback khi offline.
4. **Regression parity:** toàn bộ test matrix cũ (13 luồng đã verify) + test mới cho Rust backend PASS 100% trên máy thật (không chỉ unit test / mock).

> Trong lúc chuyển tiếp: **Python backend vẫn là mặc định**, Rust backend chạy song song qua cờ `--backend=rust --parity`. Chỉ đổi mặc định khi bảng test cuối PASS.

---

## 1. Tổng quan source hiện tại

| Hạng mục | Số liệu | Ghi chú |
|---|---|---|
| `toolbox.pyw` | 5.017 dòng / 236 hàm | `def` gồm cả Tk UI và helper lồng nhau |
| Backend logic (không tính Tk UI) | ~2.960 dòng | ước tính: helpers đầu file + khối 2.242–4.580 + bridge 4.581–5.017 |
| Tkinter UI | ~1.960 dòng | không port sang Rust (iced đã thay); chỉ port **hành vi** gắn với backend |
| External binaries | `yt-dlp.exe`, `deno.exe`, `ffmpeg.exe` + `ffprobe`, `aria2c.exe`, `powershell`, `cscript`, `reg.exe`, `powercfg`, `mountvol`, `msiexec`, `msconfig`, `SystemPropertiesPerformance.exe`, Microsoft Edge | Rust backend vẫn gọi các binary này, không rewrite |
| Bridge hiện có | 24 lệnh (14 request/response + 10 stream) | là lớp tạm; nhiều lệnh còn thiếu so với UI Python gốc (xem cột "Hiện tại") |

**Crates đề xuất cho Rust backend**

| Nhu cầu | Crate |
|---|---|
| async runtime, spawn process, stream stdout | `tokio` (đã có qua iced `tokio`) |
| HTTP: tải file `.part`, HEAD ETag, GitHub API, page scrape | `reqwest` (native-tls/schannel để tin cert hệ thống Windows) + `serde_json` |
| regex/parse HTML bảng lớp, page app | `regex`, `scraper` hoặc `tl` |
| zip giải nén FFmpeg/Deno/EVKey | `zip` |
| SHA-256 (yt-dlp, Deno, GitHub asset digest) | `sha2` + `hex` |
| URL encode/parse | `url` |
| CDP WebSocket cho VNU | `tokio-tungstenite` (thay cho WebSocket tự viết RFC 6455 bằng Python) |
| encoding output console (ANSI/OEM) | `encoding_rs` + `windows-sys` / `CommandExt` |
| UAC / elevation | `windows-sys` (`ShellExecuteW` verb `runas`, `IsUserAnAdmin`) |
| registry snapshot/undo | `winreg` hoặc gọi `reg.exe` (khuyến nghị `reg.exe` để giữ nguyên behavior) |
| chọn file HTML (VNU import) | `rfd` (native file dialog) |

---

## 2. Bảng A — Hạ tầng & thư viện nền (Phase 0)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| I1 | Resolve đường dẫn tool: `important_library`, `ffmpeg/bin`, `Toolbox Downloads`, `aria2c` bundled hoặc trong lib, `Desktop\Toolbox Apps` | `get_toolbox_paths` (2975), `apps_download_dir` (2276) | `paths.rs`: dùng `current_exe()`, env `TOOLBOX_HOME`; giữ nguyên cấu trúc thư mục exe | S | Thấp | Đã có `backend_script()` tạm; thiếu paths cho Rust backend | P0 | Đường dẫn khớp khi chạy exe tại `toolk` và `toolk-rust\target\release` |
| I2 | HTTP tải file streaming → `.part` → `replace`; hỗ trợ headers/UA, timeout, callback tiến độ | `_fetch_to_file` (2295), `_http_get_text` (2242) | `net.rs`: `reqwest::Client` stream bytes, ghi `.part`, atomic rename, retry/error như cũ | M | TB | Bridge dùng HTTP của Python | P0 | Tải file có/không có `Content-Length`; file dở không để lại tên đích; lỗi mạng trả lỗi sạch |
| I3 | Chạy lệnh ẩn cửa sổ, gộp stdout/stderr, decode đúng locale/OEM, timeout, `CREATE_NO_WINDOW` | `run_cmd` (2699), `_run_cmd` (3403) | `proc.rs`: `tokio::process`/`std::process`, `encoding_rs` decode, timeout + kill, `creation_flags(CREATE_NO_WINDOW)` | M | TB | Có spawn python bridge; chưa có lớp proc dùng chung | P0 | 3 lệnh `reg`, `cscript`, `powershell` output có tiếng Việt không mojibake; timeout trả rc=-1 |
| I4 | Phát hiện Admin, xin UAC nâng quyền, chạy lại app | `_is_admin` (4581), `relaunch_as_admin` (4588) | `admin.rs`: `IsUserAnAdmin`, `ShellExecuteW("runas", current_exe)`; UI hiển thị chip Admin/quyền thường | S | TB | Bridge `ping` trả `admin`; chưa có nút elevate | P0 | Chạy thường → badge "Quyền thường"; chạy elevated → "Admin"; UAC Yes → process elevated |
| I5 | SHA-256 file + verify `SHA2-256SUMS` yt-dlp + verify digest GitHub release asset (Deno/7-Zip…) | `_sha256_file`, `_checksum_for`, `verify_ytdlp_checksum`, `github_asset_digest` (2338–2366) | `verify.rs`: `sha2`; GitHub API `assets[].digest` = `sha256:<hex>`; fallback `SHA2-256SUMS` | M | TB | Không có trong bridge/UI | P0 | Hash khớp file thật; hash sai → từ chối cài; API không có digest → chỉ dựa HTTPS như Python |
| I6 | Trạng thái chữ ký Authenticode (`Get-AuthenticodeSignature`) | `authenticode_status` (2378) | `verify.rs`: PowerShell `Get-AuthenticodeSignature` parse `Status` (giữ PowerShell để parity) | S | TB | Thiếu | P0 | VS Code installer → `Valid`; file sửa tay/không ký → `NotSigned`/`HashMismatch` |
| I7 | Log/event nội bộ Rust backend | bridge `_bridge_emit` + stream JSON lines (4606+) | `Event` enum (`Progress{pct,label}`, `Line{text,tag}`, `Report`, `Done{ok,...}`) + channel tokio → iced Subscription; bỏ JSON-line | S | Thấp | Đang dùng JSON-line ra Python | P0 | UI nhận đủ event thay tiến trình; không mất log khi lỗi giữa chừng |

---

## 3. Bảng B — Tab 1: Tải Nhạc & Video (Phase 1, ưu tiên số 1)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| D1 | Tự kiểm tra/cập nhật `yt-dlp` khi cần (thiếu/hỏng → tải + verify SHA-256 → thay; có → `yt-dlp -U`) | `_ytdlp_version`, `_install_ytdlp`, `ensure_ytdlp` (2445–2498) | `libs/ytdlp.rs`: dùng I2 + I5; khóa file tạm trước khi replace; chạy `-U` có timeout | M | TB | **Thiếu** (bridge dùng sẵn bản cài) | P1 | Xóa tạm yt-dlp → tự tải lại đúng hash; bản cũ → update; mất mạng → log lỗi, app không crash |
| D2 | Kiểm tra/cài `deno.exe` cho YouTube (digest GitHub, giải nén zip, đặt cạnh yt-dlp) | `deno_version`, `verify_deno_zip`, `ensure_deno` (2390–2444) | `libs/deno.rs`: zip + I5; chỉ cài khi URL YouTube/youtu.be | M | TB | **Thiếu** | P1 | `deno --version` chạy; YouTube EJS không lỗi "JS runtime" |
| D3 | Kiểm tra FFmpeg (`ok/missing/stale/offline`), auto-download zip + giải nén + ghi ETag; lazy chỉ khi tải | `_ffmpeg_remote_etag`, `_ffmpeg_local_etag`, `ffmpeg_check`, `download_ffmpeg_auto_redirect`, `ffmpeg_zip_top_folders` (2284, 3241–3378) | `libs/ffmpeg.rs`: HEAD + ETag, tải zip, extract vào `ffmpeg/`, cập nhật metadata ETag; giữ fallback khi offline | L | TB | **Thiếu** (bridge dùng `ffmpeg_check`, không tải) | P1 | `ffmpeg -version` chạy; đổi ETag giả → `stale`; offline → `offline` nhưng vẫn tải được dạng không cần FFmpeg |
| D4 | Probe link: chạy `yt-dlp -j`, parse JSON, `sanitize_title`, `build_quality_options` (danh sách chất lượng thật), debounce 700ms, `format_id` map | `parse_ytdlp_json`, `sanitize_title`, `build_quality_options`, `probe_video_info`, `_on_dl_url_changed`, `_probe_link_thread` (3037–3205, 1678–1767) | `download/probe.rs`: spawn `yt-dlp -j --no-playlist`, parse JSON; debounce tokio timer; trả `title`, `formats/height`, map `qual → format_id` | L | TB | **Thiếu** (UI dùng danh sách tĩnh, gửi `format_id=None`) | P1 | Dán link thật → hiện title + danh sách chất lượng khớp `yt-dlp -j`; 4K/2K/1080p truyền đúng `format_id` |
| D5 | Build lệnh tải: mode Audio/Video; 5 audio format; 6 video quality; ưu tiên avc1+mp4a; aria2c 16 luồng hoặc `--concurrent-fragments 8`; `--ffmpeg-location`; progress template `TB\|pct\|speed\|eta`; `--print after_move` | `build_download_cmd` (3129–3204), `DL_AUDIO_FORMATS`, `DL_VIDEO_QUALITIES` | `download/cmd.rs`: port 1-1 logic, unit test so argv với Python golden | L | TB | Một phần (`build_download_cmd` trong Python đã đủ tham số nhưng Rust chưa tự build) | P1 | Golden argv giống Python cho 5 audio × 6 video; file MP3 320/192, FLAC, WAV, video 1080p/720p chạy được |
| D6 | Worker tải: stream stdout, parse `TB\|`, `TOOLBOX_FILE:`, log, lỗi, dọn process khi lỗi, khóa UI/đóng app an toàn | `_download_worker_impl`, `output_reader`, `parse_ytdlp_progress_line`, `_download_finished`, `_close_blocked_reason` (1507–1839, 3206) | `download/worker.rs`: tokio task + reader lines, event progress; CancellationToken; kill child khi đóng app | L | TB | Đã có stream qua Python bridge (`download_start`) | P1 | Test MP4/YouTube/MP3: progress mượt, log đúng, file đúng thư mục, không treo khi lỗi mạng |
| D7 | Routing thư mục theo host (`YouTube`, `TikTok`, `Facebook`, `Instagram`, `SoundCloud`, `ZingMP3`, `CapCut`, `Other`…) + TikTok cookie redirect trước URL | `get_platform_folder` (2997), `_apply_tiktok_cookie_redirect` (3379) | `download/platform.rs`: tách host chính xác (netloc, không substring); port cookie redirect | M | TB | Routing có; **thiếu** TikTok cookie redirect | P1 | Link từng nền tảng vào đúng folder; TikTok tải được |
| D8 | Preflight đầu download: `ensure_ytdlp`, YouTube thiếu Deno → cài, cảnh báo thiếu aria2c, FFmpeg auto | `_download_worker_impl` (1507–1545), `ensure_libs` (2554), `_start_silent_downloads` (2126) | `download/preflight.rs`: gọi D1/D2/D3 đúng thứ tự; chạy nền lúc boot kiểm tra lib như `ensure_libs` | M | TB | **Thiếu** | P1 | Lần đầu trên máy sạch: tải được YouTube audio/MP4 không cần chuẩn bị tay |

---

## 4. Bảng C — Tab 2: Tải Ứng Dụng (Phase 1)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| A1 | Catalog 16 app + resolve link theo 3 kiểu: `direct` (10), `github` release asset regex (4), `page` HTML regex (2); headers UA cho Zalo/nguồn khác | `APP_SOURCES` (2181–2238), `resolve_app_url`, `_http_get_text` (2242–2275) | `apps/catalog.rs` + `apps/resolve.rs`: reqwest GET, GitHub API `/releases/latest`, regex HTML; lỗi → `AppSourceError` tương đương | M | TB | Có trong Python bridge (bridge gọi Python) nhưng chưa có Rust | P1 | Resolve đúng 16/16 key (EVKey/7-Zip/Telegram/Notepad++/UltraViewer/VLC…) ra URL tải thật |
| A2 | Tải tuần tự các app đã tick: dùng lại file đã có, `.part` atomic, lỗi 1 app không dừng app khác, progress theo tổng số app, báo `ok/failed/paths` | `download_apps` (2591–2627) | `apps/download.rs`: dùng I2; event `Progress{pct,label}`; result struct | M | TB | Đã stream qua bridge `app_download` (chỉ Phase A) | P1 | Tick 2 app (EVKey + 7-Zip): file đúng hash/digest; file đã có → "dùng lại"; 1 app lỗi → app kia vẫn tải |
| A3 | **Cài đặt sau tải (Phase B):** `.msi` → `msiexec /i`; `.exe` → chạy wizard và chờ; EVKey `.zip` → giải nén `dest/<key>/`, chạy `x64/EVKey64.exe`; cảnh báo chữ ký Authenticode trước khi mở | `_run_app_batch_impl` (804–862), `authenticode_status` | `apps/install.rs`: spawn installer, chờ, log; unzip bằng `zip`; cảnh báo nếu chữ ký != Valid; UI khóa nút khi đang chạy | M | **Cao** (chạy installer thật) | **THIẾU trong bridge** (Rust hiện chỉ tải, chưa cài) | P1 | Cài/gỡ sạch VS Code + 7-Zip; EVKey portable giải nén và mở đúng file; chữ ký Valid được xác nhận; hủy giữa chừng không kẹt UI |

---

## 5. Bảng D — Tab 3: Kích Hoạt (Phase 2)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| S1 | Trạng thái Windows: `slmgr.vbs /xpr` (nhanh ~0.2s) + fallback WMI PowerShell nếu output không nhận dạng | `windows_status` (bridge 4866, tối ưu mới) | `system/status.rs`: cscript slmgr + parse đa ngôn ngữ có fallback WMI | S | TB | Đã có trong Python bridge | P2 | Kết quả giống `slmgr /xpr`; EN/VI; fallback khi slmgr lỗi |
| S2 | Trạng thái Office: tìm `OSPP.VBS`, chạy `cscript //nologo <ospp> /dstatus`, parse `LICENSE NAME/STATUS/ERROR CODE`, xác định `installed/checked/activated` | `find_ospp_vbs`, `parse_ospp_status`, `office_license_status` (102–149) | `system/office_status.rs`: port parser 1-1 + cscript | M | TB | Đã có Python bridge; parse kết quả máy này `---NOTIFICATIONS---` / `0xC004F009` / `activated=false` | P2 | Khớp kết quả Python trên máy đã cài Office 2019; máy chưa cài → `installed=false`; ospp lỗi → `checked=false` |
| S3 | Kích hoạt Windows (HWID) / Office (Ohook) / cả hai qua MAS: PowerShell `irm get.activated.win` + fallback `curl.exe --doh-url`, 3 lần thử, timeout 180s, cần Admin, chặn Office khi chưa cài | `_run_mas`, `_activate_windows`, `_activate_office`, `_activate_both` (1992–2060) | `system/activate.rs`: port 3 lệnh PowerShell giữ nguyên, stream line events, timeout/kill, kiểm tra `OFFICE_PATHS` trước | L | **Cao** (mạng + UAC + thay đổi license máy) | Python bridge `activate` đã stream (chưa test chạy thật vì cần Admin/không auto kích hoạt) | P2 | Chạy elevated: Windows HWID thành công, status → Đã kích hoạt; Office Ohook chỉ chạy khi có Office; mất mạng → báo lỗi rõ, không treo |
| S4 | Tải 4 bộ cài Office (2016/2019/2021/2024) từ Microsoft CDN về Desktop, file `.img`, progress, atomic `.part`, báo đường dẫn | `_download_office`, `OFFICE_SOURCES` (151–174, 2061–2112) | `system/office_download.rs`: dùng I2 + progress callback; map 4 key/file/url | M | Thấp | Python bridge `office_download` đã có (stream progress) | P2 | HEAD/GET 4 URL trả 200; tải thử 1 file nhỏ/range check; file xong đúng Desktop\Office20xx.img; lỗi giữa chừng không để file đích |

---

## 6. Bảng E — Tab 4: Sau Cài Win (Phase 2)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| W1 | Định nghĩa 7 tweak (`hiber`, `efi`, `visfx`, `cortana`, `menu`, `bg`, `msconfig`): op `run` (powercfg/reg add), `open` (exe), `efi` | `POST_TWEAKS`, `tweak_ops`, `_CDM_KEYS` (2676–2754) | `tweaks/defs.rs`: bảng op tĩnh y hệt; emit argv giống Python | S | TB | Đã có trong Python bridge | P2 | Golden argv/registry path khớp 7/7 tweak; `menu` dưới Admin ghi đủ 6/6 key |
| W2 | Snapshot registry trước khi ghi (query `reg query` các value sẽ sửa) + lưu file snapshot + kiểm tra `has_tweak_snapshot` | `_snapshot_dir`, `_reg_add_parts`, `_reg_query_value`, `snapshot_tweak`, `has_tweak_snapshot` (2755–2815) | `tweaks/snapshot.rs`: gọi `reg query`, parse type/value, lưu JSON trong `%LOCALAPPDATA%\Toolbox\...` giống Python; test injectable runner | M | **Cao** (mất snapshot = không undo được) | Python bridge dùng Python | P2 | Snapshot đủ entries; file JSON đọc lại được; tweak không có key → entries rỗng hợp lệ |
| W3 | Hoàn tác tweak: đọc snapshot, `reg add` lại đúng type/value (kể cả value rỗng/không tồn tại) | `undo_tweak` (2816–2838) | `tweaks/undo.rs`: port query/restore; trả `ok` chỉ khi mọi lệnh rc=0 | M | **Cao** | Python bridge `undo_tweaks` | P2 | Chạy `menu` rồi Undo → 6/6 value trở lại như trước (đã verify Python); Rust cho kết quả tương đương |
| W4 | Chạy batch tweak tuần tự, log từng bước, lỗi 1 tweak vẫn tiếp tục, tổng kết; tùy chọn tạo Restore Point trước | `_run_post_batch` (998–1046), `_start_post_batch` (967), `create_restore_point` (2657) | `tweaks/run.rs` + `system/restore_point.rs`: PowerShell `Checkpoint-Computer`, nhận diện lỗi rate-limit `0x80042316`; giữ thứ tự op | M | TB | Python bridge `run_tweaks`/`undo_tweaks` (thiếu Restore Point tự động trong batch) | P2 | Batch 2 tweak OK; 1 tweak lỗi → chạy hết còn lại; rate-limit Restore Point → log cảnh báo đúng như Python |
| W5 | Quét ổ EFI/Recovery đang gán letter | `list_efi_partitions` (2868–2895) | `system/efi.rs`: PowerShell/WMI query partition (giữ lệnh giống Python), trả `(scan_ok, items)` | M | TB | Python bridge `efi_scan` | P2 | Trả list đúng định dạng `{letter,type,disk,part}`; không có ổ → list rỗng, scan_ok=true |
| W6 | Ẩn ổ EFI/Recovery bằng `mountvol <letter>: /D` (chỉ bỏ letter, không xóa dữ liệu), log từng ổ, đếm thành công/lỗi | `hide_partitions` (2896–2913), `_do_efi_hide` (1053) | `system/efi.rs`: chạy mountvol, tổng hợp kết quả; UI cần bước xác nhận trước khi ẩn (giống Python) | M | **Cao** (đụng phân vùng ổ đĩa) | Python bridge `efi_hide` chạy ngay, UI chưa có hộp xác nhận | P2 | Trên máy có ổ EFI gắn letter (hoặc test mock runner): ẩn đúng, ổ hệ thống không bị đụng |
| W7 | Dọn cache Windows Update: stop dịch vụ → đổi tên/xóa `.old` → xóa cache → start lại dịch vụ, báo `(ok,msg)` | `clean_update_cache` (2914–2974) | `system/wu.rs`: port đúng chuỗi lệnh service/xóa, timeout, restore service kể cả khi lỗi giữa chừng | L | **Cao** (dịch vụ hệ thống) | Python bridge `wu_clean` | P2 | Test mock runner giống Python + test thật: WU cache sạch, dịch vụ `wuauserv` chạy lại sau khi xong/dù lỗi |

---

## 7. Bảng F — Tab 5: Đăng Ký Học VNU (Phase 3 — khó nhất)

| ID | Chức năng | Nguồn Python | Rust (crate/cách làm) | Độ khó | Rủi ro | Hiện tại | Phase | Test PASS |
|---|---|---|---|---|---|---|---|---|
| V1 | Parse chuỗi lịch `T3(5-6) T5(1-2)` + bỏ dấu tiếng Việt + normalize | `_vnu_norm`, `vnu_parse_schedule_text` (3421–3467) | `vnu/schedule.rs`: port regex; unit test bảng ví dụ | S | Thấp | Python bridge `vnu_parse` | P3 | 5+ case có/không dấu, khoảng tiết, tiết ngoài 1..12 bị bỏ |
| V2 | Parse HTML bảng lớp đã chọn: tách `<tr>/<td>/<th>`, đoán cột (mã lớp, mã HP, tên, TC, thứ, tiết, phòng, giảng viên), sinh `records`, `warnings` | `_vnu_html_rows`, `_vnu_match_columns`, `_vnu_credits`, `_vnu_record_from_row`, `vnu_parse_class_table` (3468–3660) | `vnu/table.rs`: `scraper`/`tl` hoặc port state machine; giữ heuristic map cột và warning | L | TB | Python bridge `vnu_import_table` | P3 | Parse file HTML mẫu → đúng số lớp, TC, phòng, thứ/tiết; file sai/vô nghĩa → warning + lỗi thân thiện |
| V3 | Phân tích lịch: trùng giờ (`a,b,weekday,periods`), trùng mã HP, tổng tín chỉ, lưới tuần `{(thứ,tiết): [dòng lớp]}`, format report + week grid | `vnu_find_conflicts`, `vnu_find_duplicate_courses`, `vnu_total_credits`, `vnu_weekly_grid`, `vnu_format_report`, `vnu_format_week_grid` (3661–3727, 4536–4580) | `vnu/report.rs`: port thuật toán; golden output so khớp từng dòng với Python | M | Thấp | Python bridge trả report | P3 | Golden text giống Python trên 3 bộ dữ liệu mẫu; trùng lịch/HP/TC báo đúng |
| V4 | WebSocket CDP tới Edge: tìm browser (64-bit → 32-bit/per-user), chọn port trống hoặc port đang chạy với profile cố định, `/json` targets, handshake WS, frame mask/parse, ping→pong echo, `call(method,params)`, `evaluate(expr)` | `_vnu_browser_path`, `_vnu_free_port`, `_vnu_cdp_port`, `_vnu_cdp_targets`, websocket classes `_vnu_ws_*`, `_vnu_ws_parse` (3728–3964, 3800–3913) | `vnu/cdp.rs`: `tokio-tungstenite` + reqwest `http://127.0.0.1:<port>/json`; giữ timeout, retry, dialog accept | L | **Cao** (phụ thuộc Edge/CDP, protocol) | Python bridge `vnu_login` (dùng Python) | P3 | Kết nối được Edge thật; `Runtime.evaluate("1+2")` = 3; ping/pong không treo; đóng browser sạch |
| V5 | Script inject JS: build script điền user/password (escape JSON), state script (form/token/error/đã đăng nhập), phân loại trạng thái, quyết định dùng lại session | `vnu_build_login_script`, `_vnu_state_script`, `vnu_classify_login_state`, `vnu_should_reuse_session` (3965–4057) | `vnu/scripts.rs`: giữ nguyên JS string (escape cẩn thận), logic parse state; unit test state→(status,detail) | M | **Cao** (DOM trang đổi là hỏng) | Python bridge | P3 | Trang login thật: điền đúng form, nhận diện `logged_in`/`bad_credentials`/`server_busy`/`no_form` như Python |
| V6 | Điều phối auto-login: launch Edge profile cố định (`--remote-debugging-port`, `--user-data-dir`, stealth), purge temp profile, cookie/session stamp, reuse session, cảnh báo vừa đăng nhập trong 5 phút, pacing/backoff lần submit, tối đa submit, keep_open, timeout 180s, kill browser khi cần | `_vnu_profile_dir`, `_vnu_purge_temp_profiles`, `vnu_note_login`, `vnu_recent_login_warning`, `_vnu_has_session`, `vnu_pace`, `_vnu_launch_browser`, `vnu_login_action`, `vnu_auto_login` (4058–4535) | `vnu/login.rs`: state machine port 1-1; dùng `tokio::time` (sleep/pacing), process kill đúng profile; log từng bước như Python | L | **Cao** (thao tác tài khoản thật + CAPTCHA/anti-bot) | Python bridge `vnu_login` | P3 | Đăng nhập tài khoản test (hoặc trang mock local): thành công → `logged_in`, mở browser giữ nguyên; sai mật khẩu → `bad_credentials`; session cũ tái sử dụng không login lại |
| V7 | Xóa phiên VNU: xóa cookie/profile cố định, clear read-only/hidden/system, purge profile tạm | `_vnu_clear_session`, `_vnu_clear_attrs`, `_vnu_purge_temp_profiles` (4114–4255) | `vnu/session.rs`: xóa file/session đúng profile, xử lý attr bằng `SetFileAttributesW` hoặc `attrib`; trả true chỉ khi có cookie và xóa được | M | TB | Python bridge `vnu_clear_session` | P3 | Có cookie → xóa, lần sau bắt login lại; không có cookie → trả false rõ ràng |
| V8 | Mở URL đăng ký, chọn file HTML bảng lớp, validate input, thông báo lỗi thiếu tài khoản/mật khẩu/URL | `_open_dk_url`, `_dk_import_classes`, `_start_dk_login` (1264–1337) | `vnu/mod.rs`: `open` qua `cmd /C start` hoặc `os.startfile` tương đương; `rfd` chọn file thay ô nhập path | S | Thấp | Có `vnu_open_url`, `vnu_import_table`; thiếu native file dialog | P3 | Mở đúng trang; chọn file bằng dialog; thiếu input báo lỗi đúng |

---

## 8. Bảng G — Hành vi UI Python cần giữ (không port Tkinter, nhưng Rust UI phải có)

| ID | Hành vi | Nguồn Python | Rust UI hiện tại | Việc cần làm |
|---|---|---|---|---|
| U1 | Chặn đóng app khi tác vụ đang chạy (hoặc hỏi xác nhận/hủy an toàn) | `_close_blocked_reason`, `_safe_close`, `_rescue_suspended` | Chưa chặn | Thêm cờ `busy` → chặn/confirm khi đóng; kill child sạch |
| U2 | Nâng quyền Admin ngay trong app | `_require_admin`, `_relaunch_admin` | Chưa có | Nút/chip "Chạy bằng Admin" → UAC relaunch, giữ tab hiện tại |
| U3 | Tab 1: tự probe title/quality, chọn danh sách quality động, cảnh báo codec VP9 cho 4K/2K | `_on_dl_url_changed`, `_probe_link_thread`, `_build_dl_tab` | Chưa có probe; dùng list tĩnh | Gọi D4; hiển thị title + quality map |
| U4 | Tab 2: nút đổi text "Tải & cài"; khóa khi chạy; chờ wizard từng app; EVKey báo portable | `_start_app_batch`, `_run_app_batch_impl` | Nút ghi "Tải & cài" nhưng bridge chưa cài | Gọi A3; khóa nút khi busy |
| U5 | Tab 4: checkbox "Tạo Restore Point trước khi áp dụng"; hộp xác nhận trước khi ẩn EFI, trước khi dọn WU cache, trước khi áp tweak | `_start_post_batch`, `_do_efi_hide`, `_start_wu_clean` | Chưa có confirm/checkbox | Thêm confirm dialog + checkbox restore point (mặc định tick như Python) |
| U6 | Tab 5: chọn file HTML bằng dialog, ẩn/hiện mật khẩu, nút login disabled khi đang chạy | `fd.askopenfilename`, `_field(show=...)`, `_start_dk_login` | Ô nhập path thủ công; mật khẩu secure; chưa disable nút | Thêm `rfd` + trạng thái disabled/loading |
| U7 | Đóng app dọn temp/profile/item treo (`_cleanup_temp`) | `_cleanup_temp` (2137) | Chưa có | Dọn temp khi exit; không xóa session VNU cố định |

---

## 9. Trạng thái triển khai (cập nhật 30/12/2026)

**Đã hoàn tất — frontend Python (Tkinter) đã bị xoá khỏi `toolk`; `Toolbox.exe` là bản Rust/iced 1.11.0, engine là `toolbox_backend.py` chạy bridge thường trú:**

- Bridge thường trú: 1 tiến trình Python cho cả phiên, sentinel `{"__bridge_end__": true}`, ping thứ 2 ~0.2 ms (thay vì ~184 ms/lệnh khi spawn lại).
- `download_start`: preflight `ensure_ytdlp` (SHA-256), Deno cho YouTube, FFmpeg ETag/lazy auto-download, cảnh báo aria2c, TikTok cookie redirect, `format_id` từ probe (D1–D4, D7–D8).
- `app_download`: Phase A tải + Phase B mở installer (`msiexec /i` cho `.msi`, exe wizard, giải nén & chạy EVKey portable), cảnh báo Authenticode (A3).
- `probe`: `yt-dlp -j` → title + danh sách quality thật (`build_quality_options`); UI tự probe khi dán link hoặc bấm "Phân tích".
- `run_tweaks`: snapshot registry, xử lý `efi` (list + mountvol /D ẩn ổ), tùy chọn tạo Restore Point trước batch; `undo_tweaks` chỉ undo tweak có snapshot.
- UI: confirm trước Apply tweaks / ẩn EFI / dọn WU cache; checkbox Restore Point; chặn đóng app khi đang chạy; nút "Chạy Admin" (UAC relaunch); file dialog HTML cho VNU (`rfd`); logo mới + icon cửa sổ/exe.
- `windows_status`: `slmgr /xpr` ~0.2s + fallback WMI; `office_status`: cscript OSPP /dstatus.
- `toolbox_backend.py`: đã bỏ toàn bộ Tkinter/App UI, không còn dead code top-level, 36 test hồi quy PASS (`toolk-rust/tests/test_backend_bridge.py`).

**Còn lại (roadmap, chưa làm):** port backend Python sang Rust thuần (P0–P4 ở trên). Hiện app chạy ổn định với Rust frontend + Python backend qua bridge thường trú; các mục A3/EFI/WU/MAS/VNU-login thật vẫn cần test thủ công dưới Admin/tài khoản thật khi phát hành.

---

## 10. Thứ tự port & ước lượng

| Phase | Nội dung | Mục | Ước lượng code Rust | Rủi ro tổng | Điều kiện chuyển phase |
|---|---|---|---|---|---|
| **P0** | Test harness parity (golden argv/registry/output) + hạ tầng paths/net/proc/verify/admin/event | I1–I7 | ~600–850 dòng | Thấp–TB | Unit test + gọi thật 6 lệnh hệ thống PASS |
| **P1** | Tab 1 (download + libs + probe + TikTok) + Tab 2 (resolve/download/install) | D1–D8, A1–A3 | ~1.000–1.400 dòng | TB–Cao (installer) | 13 luồng download/app cũ PASS + test cài/gỡ app thật |
| **P2** | Tab 3 (status, MAS, office download) + Tab 4 (tweak, snapshot/undo, restore point, EFI, WU) | S1–S4, W1–W7 | ~700–1.000 dòng | **Cao** (admin/registry/EFI/WU) | Test dưới Admin: menu+undo, EFI mock/thật, WU clean, Office status, Office CDN 200 |
| **P3** | Tab 5 VNU: parser + report + CDP/WS + login/session | V1–V8 | ~800–1.200 dòng | **Cao** (Edge/CDP/website) | Mock server + trang VNU thật: import HTML, login, reuse session, clear session PASS |
| **P4** | Cutover: bỏ Python bridge, Rust backend mặc định, flag fallback; build/version; dọn Python runtime | U1–U7 + toàn bộ | ~300–500 dòng UI | TB | **Toàn bộ test matrix PASS 100%**; giữ bản cũ backup; user duyệt |

Tổng ước tính Rust backend: **~3.400–4.900 dòng** (chưa gồm UI iced đã có) + test. Không nên gộp P1–P3 vào một lần vì mỗi phase đều có thao tác ghi hệ thống/tài khoản thật.

---

## 11. Test matrix bắt buộc trước khi tuyên bố 100%

**Nhóm cũ đã verify trên Python 1.10.19.0 (phải PASS lại trên Rust backend):**

- Tải MP4 (~788 KB) vào đúng platform folder, file phát được.
- Tải YouTube audio (~3.4 MB), có Deno xử lý JS challenge.
- FFmpeg auto-download (~173 MB) + MP3 320 (~5.5 MB) chạy được.
- Tải EVKey zip (~1.2 MB), giải nén, chạy `x64/EVKey64.exe`.
- Tải 7-Zip (~1.7 MB), hash khớp digest GitHub.
- VS Code installer (~288 MB): chữ ký Authenticode `Valid`, cài/gỡ sạch.
- Tweak `menu` dưới Admin: 6/6 registry key đúng; Undo: 6/6 giá trị khôi phục.
- Office license: đọc `---NOTIFICATIONS---` / `0xC004F009` / `activated=false` trên máy đã cài.
- Office CDN: HEAD 4 nguồn 2016/2019/2021/2024 trả 200.
- Windows status: `Đã kích hoạt` khi `slmgr /xpr` báo permanently activated.
- Bridge ping/tweaks/apps/EFI scan/VNU parse smoke.
- GUI smoke: đủ 5 tab, tiến trình nền không kẹt, đóng app sạch.
- Không còn file tạm/process treo sau khi thoát.

**Nhóm mới cho Rust backend:**

- Offline: tải media/app báo lỗi rõ, app không crash, không còn `.part` rác.
- Kill giữa chừng: process con bị dọn, UI không kẹt busy, đóng app được.
- Chạy quyền thường: hành động cần Admin bị chặn kèm hướng dẫn, không treo.
- VNU: mock server local cho `logged_in`, `bad_credentials`, `no_form`, `timeout`, `server_busy`; import HTML mẫu cho conflict/duplicate/credits/week grid; clear session.
- Golden parity: argv download, registry ops, output report/format giống Python từng dòng.
- Hồi quy dữ liệu: không xóa `Toolbox Downloads` cũ, không đụng file người dùng ngoài phạm vi.

---

## 12. Rủi ro cao nhất & giảm thiểu

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| VNU đổi DOM / CAPTCHA / anti-bot | Cao | Giữ nguyên JS + state machine; test mock + thật; không auto đăng ký học phần; log rõ trạng thái |
| MAS cần mạng + Admin + UAC | Cao | Giữ đúng 3 lệnh PowerShell + timeout; chỉ chạy khi user bấm; không auto activate khi test |
| Registry snapshot/undo sai → mất giá trị gốc | Cao | Golden test runner mock; chạy thật dưới Admin với tweak `menu`; snapshot JSON giống Python; không ghi khi snapshot lỗi |
| EFI/WU/restore point ảnh hưởng hệ thống | Cao | Giữ confirm + log; mock runner trước; chỉ test thật khi user đồng ý; không đụng ổ hệ thống |
| Installer chạy wizard (Phase B) treo chờ | TB | Spawn riêng, chờ tiến trình, cho phép hủy/đóng app có kiểm soát; ghi log từng app |
| Windows ngôn ngữ khác (slmgr/OSPP output) | TB | Parse theo dấu hiệu ổn định + fallback WMI; test output EN/VI |
| Cắt Python quá sớm | Cao | Chỉ cutover P4 khi test matrix PASS 100%; giữ `Toolbox.exe` fallback + cờ `--backend=python` |

---

## 13. Quyết định cần user chốt trước khi code Rust backend

1. Có giữ **PowerShell/cscript/reg.exe** (giống Python, ít rủi ro, chậm hơn chút) hay muốn thay hoàn toàn bằng Win32 API/`winreg` thuần Rust? → khuyến nghị **giữ binary hệ thống** để parity hành vi.
2. Tab 2 Phase B: có cần Rust tự mở installer wizard từng app như Python không, hay chỉ tải về + mở thư mục cho user tự cài? → mặc định **port đủ Phase B** để đạt 100%.
3. VNU: có đồng ý test auto-login trên tài khoản thật (có thể bị CAPTCHA phải xử lý tay) hay chỉ test bằng mock + trang login? → cần chốt phạm vi test.
4. Có muốn port theo đúng thứ tự P0 → P1 → P2 → P3 → P4 (khuyến nghị) hay ưu tiên Tab 5 VNU trước?
