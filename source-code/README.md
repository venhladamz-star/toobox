# Toolbox — source code

Bản chính: **Rust/iced 3.2.14** (frontend) + **Python backend** (`toolbox_backend.py`, bridge JSON-line thường trú).

## Cấu trúc

```
Toolbox/
├── Toolbox.exe              ← chạy app (Rust, đã nhúng icon + version 3.2.14 + backend bundle)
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
        └── docs/            ← design contract (DESIGN.md)
```

## Chạy

Chạy `Toolbox.exe` — app tự dùng Python đóng gói sẵn trong `source-code\runtime\python\python.exe`, không cần cài Python. Chỉ cần Microsoft Edge cho tab Đăng Ký Học.

> Repo GitHub chỉ chứa mã nguồn (không chứa `runtime/` và `important_library/` do dung lượng lớn).
> Muốn build lại từ mã nguồn cần đặt sẵn `runtime/python/` (và `psutil`) cạnh `toolbox_backend.py` vì `build.rs` nhúng runtime vào exe; dùng bản `Toolbox-v3.2.14-full.zip` để có đủ.
> Bản chạy đầy đủ nằm ở mục **Releases**: `Toolbox-v3.2.14-full.zip` (giải nén rồi chạy `Toolbox.exe`) hoặc **chỉ cần `Toolbox.exe`** — exe đã nhúng sẵn backend Python + runtime, lần đầu tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code`; các tool `yt-dlp/deno/aria2c/ffmpeg` sẽ được backend tự tải và verify checksum nếu thiếu.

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
cargo test --release
```

## Tự cập nhật

Nút **Kiểm tra cập nhật** (sidebar) gọi GitHub Releases API của repo mặc định:
`https://api.github.com/repos/venhladamz-star/toobox/releases/latest`; nếu API ẩn danh bị
rate limit (HTTP 403/429) app tự fallback sang trang GitHub Releases HTML để lấy tag + digest
sha256 của asset (không cần token).

- **Phát hành bản mới:** tạo GitHub Release với tag dạng `vX.Y.Z` (lớn hơn `APP_VERSION`
  trong `toolbox_backend.py`) và đính kèm asset tên đúng `Toolbox.exe`. GitHub tự tính
  `digest: sha256:...`; app so sánh version, tải exe mới, verify SHA-256 + chữ ký
  Authenticode với thumbprint publisher **ghim cứng** (`DEFAULT_UPDATE_SIGNER`),
  backup `Toolbox.exe.bak`, thay exe và tự rollback nếu bản mới không khởi động.
  Bản release luôn dùng hằng ghim + URL mặc định; override chỉ dành cho dev/test chạy từ
  source với `TOOLBOX_ALLOW_UPDATE_OVERRIDE=1` (`update_url.txt`/`update_signer.txt`/
  `TOOLBOX_UPDATE_URL`/`TOOLBOX_UPDATE_SIGNER` bị bỏ qua trong exe đã đóng gói).
- **Gói nhiều file (tùy chọn):** đính kèm thêm `Toolbox-update.zip` gồm `Toolbox.exe`,
  `source-code/...`, `checksums.sha256` (mỗi dòng `<sha256>  <đường dẫn>`),
  `checksums.sha256.sig` (RSA-SHA256) và `signer.cer`. App verify chữ ký gói + thumbprint
  ghim trước khi giải nén, verify từng file, chặn path traversal, rồi robocopy vào thư mục
  cài đặt; URL cập nhật bắt buộc HTTPS (chỉ nới HTTP loopback khi test).
- **Ghi chú:** backend/runtime/tools chỉ tự cập nhật khi có gói zip; không có gói thì chỉ
  thay `Toolbox.exe`. Chữ ký hiện là self-signed nên Windows vẫn có thể cảnh báo SmartScreen.
- **Đổi nguồn cập nhật (chỉ dev/test từ source):** đặt `TOOLBOX_ALLOW_UPDATE_OVERRIDE=1`
  rồi dùng `source-code\update_url.txt` hoặc `TOOLBOX_UPDATE_URL` (URL GitHub repo/release API,
  hoặc URL `manifest.json` dạng `{version, url, sha256, notes}`). Bản release bỏ qua hoàn toàn.

## Tính năng vận hành (v3.2.14)

- **Single-instance:** mở app lần 2 sẽ focus cửa sổ đang chạy rồi thoát.
- **Log xoay vòng:** `source-code\logs\toolbox.log` tự xoay 5 MB (giữ `.1`–`.3`).
- **Hàng đợi & lịch sử tải:** lưu ở `source-code\queue.json` / `history.json`, tự chạy tiếp
  hàng đợi khi mở lại; hiển thị đầy đủ (cuộn) trong panel Trạng thái, nút ↑/↓/✕ từng mục;
  lịch sử có nút ↻ tải lại và **Xoá lịch sử**.
- **Hủy tải:** nút `✕ Hủy` kill cả cây tiến trình tải và tự dọn file tạm `.part/.ytdl/.tmp`
  còn dở của lượt tải đó; `Tạm dừng`/`Tiếp tục` vẫn dùng suspend/resume.
- **System tray & thông báo:** nút `Ẩn xuống tray`, nhấp đúp icon để mở lại, chuột phải có
  menu Mở Toolbox / Mở thư mục tải / Thoát; nút **Cài đặt** bật/tắt “Đóng / thu nhỏ xuống
  system tray” và thông báo (balloon chỉ bắn khi cửa sổ ẩn/thu nhỏ).
- **Cửa sổ an toàn:** kích thước/vị trí được kẹp trong work area màn hình (kể cả khi cấu
  hình cũ bị lỗi), không lưu size lúc maximize/minimize, min size 980×620.
- **Tự kiểm tra cập nhật:** tự check khi khởi động + mỗi 6 giờ, hiện badge “Có bản mới” và
  banner ghi chú thay đổi trước khi bấm **Cập nhật ngay**.
- **Tùy chọn tải:** tải cả playlist, cookie trình duyệt, cắt quảng cáo (SponsorBlock), phụ đề
  + chapters (chọn ngôn ngữ), PO Token (YouTube); hiển thị tốc độ/ETA và dung lượng ổ đĩa trống.
- **Giao diện (v3.2.14):**
  - **Quiet chrome:** thanh bên dịu hơn, ít viền, bỏ card “ENGINE” rườm rà; điều hướng dạng
    pill gọn (mã 01–05 + nhãn); footer chỉ còn 2 hàng nút (giao diện/cài đặt, cập nhật/ẩn tray)
    + gợi ý phím tắt. Header chỉ còn tiêu đề tab + chip trạng thái (Backend, quyền, bản mới).
  - **Cài đặt dạng drawer bên phải:** mở/đóng bằng nút Cài đặt, `Esc`, hoặc click nền — không
    đẩy nội dung, không nhảy layout; gồm Hành vi, Giao diện, bảng phím tắt.
  - **Bảng lệnh `Ctrl+K`:** tìm không dấu tiếng Việt, `↑/↓` chọn, `Enter` chạy, `Esc` đóng,
    tự focus ô nhập, phím tắt vẫn ăn khi text_input đang giữ focus.
  - **Không animation/chuyển động:** đã gỡ toàn bộ `iced_anim` (nút, sidebar spring, crossfade
    tab, toast trượt/mờ, skeleton shimmer, palette spring, công tắc Giảm chuyển động). Chuyển
    tab, thu gọn sidebar, toast, bảng lệnh và skeleton đều hiển thị tức thì/tĩnh; sub
    `ui_tick` chỉ chạy khi còn toast/focus palette.
  - **Progressive disclosure:** ghi chú & thuật ngữ ở tab Tải Nhạc/Video ẩn mặc định, mở bằng
    nút **Ghi chú & thuật ngữ (9 mục)**; tab Sau Cài Win tách 2 card (Tối ưu an toàn · Công cụ)
    với ghi chú 23 mục 2 cột gọn, không lồng card.
  - **Hiệu năng nghỉ:** chỉ giữ subscription nền tối thiểu (window event/close, phím tắt,
    auto-update 6h); tick tải chỉ khi bận, tray khi bật, toast/skeleton khi đang hiện;
    stack overlay luôn đủ slot cố định để không reset focus.
  - **Audit v3.1.3:** sửa toast cập nhật đúng khi có bản mới; script cập nhật UTF-8 (`chcp 65001`),
    validate PID, bắt buộc gói có Toolbox.exe đã ký; tray Thoát tôn trọng chặn khi đang bận;
    restore points tự tải lại khi rảnh; lỗi bridge giữa lúc tải đi cùng luồng retry/lịch sử;
    FFmpeg/app dùng lại phải khớp SHA-256 (fail-closed, bỏ TOFU); chặn mở đường dẫn/URL không
    hợp lệ; probe không gọi trùng; toast save_log đúng kết quả; giới hạn file kéo-thả 2 MB /
    100 link; suspend báo đúng; free_disk không panic; settings ghi atomic + throttle; dọn code
    thừa backend & cập nhật DESIGN.md.
  - **Audit v3.1.3 (vòng 2 — subagent):** khoá đúng điểm Restore Point lúc mở xác nhận (`confirm_seq`,
    hiện `#seq` trên banner, khoá đổi checkbox khi đang xác nhận); FFmpeg offline/tải lỗi chỉ dùng
    bản khớp SHA-256 (fail-closed); gói cập nhật có backup + rollback cả `source-code`, check
    errorlevel, từ chối PID ≤ 0; `ensure_ytdlp` timeout giữ bản hiện tại (không tải lại 23 MB);
    tách đúng `speed`/`eta` (không còn hiện `%` ở tốc độ); lỗi hết dung lượng tiếng Việt không
    retry; đủ WCAG AA cho accent/dim/danger (có test); `open_path` allowlist + báo lỗi khi
    `vnu_open_url`/`open_path` thất bại; `open_path_native` chỉ mở file media trong thư mục
    Toolbox; restore_loaded reset khi lỗi (v3.1.4 sửa lại: giữ loaded + lưu error, không lặp);
    kéo-thả BOM/O(n²)/100 link/queue save 1 lần; giảm
    chuyển động tắt cả toast/skeleton; ẩn tray kiểm tra `tray::is_ready`; id ổn định cho
    queue/history (không trỏ nhầm); settings throttle có flush; suspend yêu cầu đủ cây; dọn thêm
    code thừa backend, sửa docs (9 mục, 10px, token mới).
  - **Audit v3.1.4 (vòng 3 — subagent):** sửa vòng lặp vô hạn tải Restore Point khi lỗi
    (giữ `restore_loaded=true`, chỉ thử lại khi mở tab/bấm Tải lại); single-instance tìm đúng
    cửa sổ process khác (kể cả đang ẩn tray) rồi focus; FFmpeg fail-closed khi zip thiếu
    `ffmpeg.exe` + thay file atomic; undo tweak thật cho `windowsai` (service/feature/EndOfLife),
    `widgets` báo rõ không thể hoàn tác; updater kiểm tra backup, rollback `/MIR`, giới hạn chờ
    PID, retry khởi động 30s, dọn `%TEMP%\ToolboxUpdate`; bắt buộc chữ ký Authenticode `Valid`
    cho installer/portable, chặn host lạ sau khi scrape; parser `TB|` dùng chung + test
    FakePopen; toast `opaque` không click xuyên; panel phải cuộn được ở 980×620; PowerShell
    xuất UTF-8 (tiếng Việt không thành `?`); rollback suspend khi lỗi giữa chừng; WCAG cho icon
    toast/log `↩`, `btn_tiny` ≥24px; checkbox Restore Point disabled thật khi chờ xác nhận;
    probe không kẹt khi bridge lỗi; mở thư mục tải trực tiếp không chặn khi bận; `free_disk_info`
    đọc thư mục cài + cache lỗi; lọc placeholder `--:--`/`Unknown`/`---b/s`; check_update timeout
    10s; dọn `.zip` Deno, phân biệt timeout `reg query`, kill child yt-dlp mồ côi; palette luôn
    có lệnh Đóng; ghi atomic queue/history, lưu `restore_point` vào settings; build.rs lấy
    version từ Cargo + fail nếu resource lỗi; test Admin ổn định + test hồi quy mới; sửa docs.
  - **Exe đơn lẻ (v3.2.0):** `build_bundle.py` + `build.rs` nhúng `toolbox_backend.py` + `runtime/python`
    (nén) vào `Toolbox.exe`; lần đầu chạy exe đơn lẻ tự giải nén vào `%LOCALAPPDATA%\Toolbox\source-code`
    bằng `tar.exe` (có kiểm `bundle_version.txt` để tự cập nhật sau auto-update); các tool nặng
    (`ffmpeg/deno/yt-dlp/aria2c`) vẫn tự tải khi cần. Updater dùng `TOOLBOX_EXE_PATH` để thay đúng
    exe đang chạy và cập nhật đúng thư mục source-code đang hoạt động (portable hoặc exe đơn lẻ).
  - **v3.2.14 (pin hash công cụ theo bản release):** ghim cứng SHA-256 yt-dlp 2026.12.12, deno 2.9.10, ffmpeg, aria2c; tải từ URL versioned; verify hash ghim trước khi chạy/dùng (không tin sidecar); tắt plugin dirs khi Admin.
  - **Audit v3.2.13 (vòng 23):** giảm rủi ro thực thi binary user-writable: yt-dlp/deno phải khớp sidecar SHA-256 (ghi sau lần tải đã xác minh) trước khi chạy `--version`/dùng; ffmpeg kiểm reparse; tắt `--plugin-dirs` khi chạy Admin.
  - **Audit v3.2.12 (vòng 22):** VNU HTML import hỗ trợ UTF-8/UTF-16/UTF-32 có BOM; `write_text_atomic` dùng file `.tmp` unique (pid+nanos) thay tên cố định; thêm test `_resolve_argv`/`_assert_no_reparse`/`_read_text_auto`.
  - **Audit v3.2.11 (vòng 21 — subagent):** checkbox Restore Point disable thật (bỏ on_toggle khi chờ xác nhận); palette 9 dòng để lệnh Cài đặt không bị ẩn; script updater chạy ẩn console (`show_cmd=0`); `_path_is_reparse` set restype/argtypes chuẩn.
  - **Audit v3.2.10 (vòng 20 — subagent):** sửa Critical PowerShell `_update_kill_ps` sai ngoặc (rollback kill đúng); `chcp.com`/`srclient.dll` System32; bỏ `winget` trần; queue không kẹt sau `app_update`; race done/hủy tải có cờ `download_done_ok`; `min_size` động theo work area; reload Restore Point chỉ khi có yêu cầu.
  - **Audit v3.2.9 (vòng 19 — subagent):** `_resolve_argv` thêm powercfg/msiexec + đường dẫn System32 trong script PS và batch updater; portable verify toàn bộ runtime theo manifest nhúng + reject file thừa; rollback giữ app cũ khi chưa ghi đè + cleanup `/S`; clear confirm khi chạy lệnh khác; reload Restore Point sau run_tweaks; reparse cho giải nén portable EVKey.
  - **Audit v3.2.8 (vòng 18 — subagent):** `_resolve_argv` đưa mọi tool hệ thống backend (`cscript/reg/tasklist/msconfig/dism/cleanmgr/cmd/mountvol/net/...`) về System32 fail-closed; portable resolver verify hash backend/python nhúng từ build + chống reparse; test hồi quy.
  - **Audit v3.2.7 (vòng 17 — subagent):** sửa Critical `%%` trong `apply_update.cmd` (rollback/restore/kiểm errorlevel hoạt động lại); standalone từ chối file thừa trong `runtime/` (chống `.pth`/sitecustomize) + chạy Python `-I`; reparse fail-closed cả `.part`/dest; kill cây có `Wait-Process`; MAS cap 24,000 B; khoá checkbox Restore Point khi chờ xác nhận; `system32_exe` không fallback PATH; docs mojibake.
  - **Audit v3.2.6 (vòng 16 — subagent):** backend gọi PowerShell/taskkill qua System32 (fail-closed, không fallback PATH); thêm guard reparse point (`GetFileAttributesW`) cho `_fetch_to_file`/giải nén gói cập nhật; kill cây tiến trình updater đệ quy + chờ; test PowerShell nhận cả đường dẫn System32.
  - **Audit v3.2.5 (vòng 15 — subagent):** fail-closed backend: bỏ fallback đường dẫn tương đối/CWD, chỉ chấp nhận script tuyệt đối đã xác minh; gate `TOOLBOX_ALLOW_MULTI`/`TOOLBOX_ALLOW_LOCAL_VNU` + marker `RELEASE_BUILD` trong full.zip; rollback updater không khởi động bản lỗi, kiểm errorlevel/restore, xoá exe mới khi không có bản cũ; từ chối đường dẫn chứa `%`; `kill_bridge_proc` diệt cả cây; `taskkill`/`powershell` chính System32 ở đường xác minh chữ ký/MAS; ConfirmYes không mất thao tác khi bận; cache resolve đơn lần kể cả standalone; MAS cap 24KB; banner động số tweak; docs.
  - **Audit v3.2.4 (vòng 14 — subagent):** chặn ghi xuyên reparse point khi cài/giải nén standalone
    (fail-closed + verify lại sau install); gate `TOOLBOX_PYTHON`/`TOOLBOX_HOME` chỉ debug build;
    cache resolve/verify backend một lần (`OnceLock`, hết rehash 20.75 MB mỗi lần lưu log/settings);
    `install_staging` chỉ xoá đích sau khi đã tách bản cũ thành công (không mất file gốc);
    watchdog/request id: id tăng dần + backend echo id mọi event/`__bridge_end__`/fail, UI bỏ
    response cũ; rollback updater dừng exe+python con trước khi copy `.bak`, kiểm errorlevel,
    không khởi động bản lỗi; xoá `Toolbox.exe.bak` sau cập nhật thành công; MAS không ghi file
    tạm nữa (truyền base64 đã verify thẳng vào PowerShell System32); taskkill luôn System32;
    đọc settings/queue/history UTF-16/32 BOM; UTF-32BE; bỏ ghi thẳng không atomic;
    confirm banner hiển thị toàn cục mọi tab; docs override đúng; thêm test.
  - **Audit v3.2.3 (vòng 13 — subagent):** sửa Critical mất dữ liệu exe đơn lẻ: chỉ thay các entry
    bundle (`toolbox_backend.py`, `runtime/`, `bundle_manifest.sha256`, `bundle_version.txt`), giữ
    nguyên settings/logs/queue/history/Toolbox Downloads/important_library; verify manifest SHA-256
    toàn bộ runtime + chống reparse từng file; tar fail-closed (chỉ `%SystemRoot%\System32\tar.exe`);
    xác nhận trước khi kích hoạt MAS (banner hiện ở mọi tab) và trước tweak/disk_cleanup/temp_cleanup/
    ntp_pool; MAS tải về file tạm, kiểm SHA-256 ghim mới chạy (fail-closed); `DEV_UPDATE_OVERRIDE`
    build-time (bundle release = False, env override bị bỏ qua); `check_update` fallback sang trang
    GitHub Releases HTML khi API 403 rate limit; updater apply cũng `/XD`/`/XF` dữ liệu người dùng,
    `verify_start` chờ luôn Python bridge con; file thả UTF-32LE; test mới.
  - **Audit v3.2.2 (vòng 12 — subagent):** khoá override `update_url.txt`/`update_signer.txt`/env
    (chỉ test/dev qua `TOOLBOX_ALLOW_UPDATE_OVERRIDE=1`, release luôn dùng hằng ghim); thêm xác
    nhận rõ ràng trước khi chạy MAS PowerShell từ xa (kích hoạt); `verify_start` kiểm đúng
    đường dẫn exe đích (`Get-Process ... $_.Path -eq target`) thay vì chỉ tên ảnh `Toolbox.exe`.
  - **Audit v3.2.1 (vòng 11 — subagent):** exe đơn lẻ giải nén bằng `current_dir` + đối số ASCII
    (hết lỗi `tar` với đường dẫn Unicode), giải nén vào staging + verify SHA-256 backend/python
    nhúng + từ chối reparse point rồi mới thay thế (fail-closed); resolver Python/script thống nhất,
    bỏ fallback PATH; updater backup loại trừ dữ liệu người dùng/tools, rollback `/E` kiểm errorlevel
    và giữ `source-code.bak` nếu restore lỗi; đọc file thả UTF-16; dọn code thừa sau gỡ animation.
  - **Audit v3.1.10 (vòng 9 — subagent):** VNU coi `about:`/`edge:`/`chrome:` là trạng thái trung
    gian (không báo `blocked_domain` oan khi trang chưa commit); `_reg_query_value` chỉ trả
    `exists=False` khi đúng "not found", Access denied/lỗi khác trả `exists=None` để undo không
    xoá nhầm; resume suspend tiếp tục resume hết các PID còn lại (không bỏ dở gây treo con);
    cửa sổ chọn work area theo màn hình chứa vị trí đã lưu (`MonitorFromPoint`/`GetMonitorInfoW`/
    `GetDpiForMonitor`, hỗ trợ multi-monitor, tọa độ âm); palette thêm lệnh bàn phím cho Bắt đầu
    tải/Mở thư mục tải/Đăng nhập VNU/Mở VNU/Tối ưu/Hoàn tác/Kiểm tra lại/Xác nhận/Huỷ; xoá
    `_vnu_has_cookie_file` chết; harden `_validate_app_download_url` (backslash/userinfo/control);
    dọn `ToolboxUpdate-*` khi update lỗi; reset progress sau tác vụ không phải tải; toast lỗi VNU;
    xoá mật khẩu VNU khỏi RAM sau đăng nhập/xoá phiên; docs/version 3.1.10.
  - **Audit v3.1.9 (vòng 8 — subagent):** bỏ asset Revo không chữ ký khỏi release/repo (repo chỉ
    còn mã nguồn); VNU allowlist chặn backslash/userinfo/control/port xấu + frontend để backend
    quyết định; `valid_update_script` nhận thêm `TMPDIR`; `_vnu_clear_session` xoá read-only đúng
    và trả True khi profile sạch; `snapshot_tweak` giữ `old` gốc + ghi atomic; `activity` đặt
    `EnableActivityFeed=0`; nâng timeout worst-case (run/undo tweaks 3600s, probe 600s, app_update/
    office 1200s); GUI Popen (Edge/msconfig/cleanmgr) `DEVNULL` không giữ pipe; cap HTML VNU 10MB/
    5000 lớp; `_safe_rel_path` chặn ký tự điều khiển; `verify_deno_zip` dùng `fetch_text`; CDP
    loopback bỏ proxy; script update tự `rmdir` thư mục; docs/version 3.1.9.
  - **Audit v3.1.8 (vòng 7 — subagent):** watchdog timeout map đủ dài cho tác vụ nặng (run/undo
    tweaks/tweak_action 1800s, wu_clean 900s, restore 240–300s, probe 300s, vnu_login 450s…);
    cập nhật thư mục update random `ToolboxUpdate-*`, backend trả `script_sha256`, frontend băm
    SHA-256 kiểm tra lại script + canonicalize trong TEMP/TMP trước `ShellExecuteW`; `is_probable_url`
    so prefix ASCII theo byte (hết panic Unicode KELVIN SIGN); VNU chỉ HTTPS `*.vnu.edu.vn` cho
    login/open_url/redirect (loopback chỉ khi cờ test), `_VnuWS` chỉ ws loopback đúng port + kiểm
    `Sec-WebSocket-Accept`; `_ytdlp_version` OSError→hỏng, TimeoutExpired→None; `_safe_rel_path`
    chặn `CON .txt`/`CONIN$`/`CONOUT$`/`COM¹`/ký tự cấm; EVKey giải nén từng entry có cap 200
    file/200MB; `kill_backend_tree` chỉ xoá PID khi taskkill thành công + fallback sau 2 lần;
    reset progress khi restore lỗi; test Unicode/SHA-256/OSError/device/VNU; docs/version 3.1.8.
  - **Audit v3.1.7 (vòng 6 — subagent):** sửa watchdog theo inactivity (refresh `busy_since` khi có
    JSON/progress, kill cây Python nhưng giữ pending chờ `__bridge_fail__` đúng request — không
    giết oan/race); `backend_ok` tự bật lại khi có response/`__DONE__`; chặn vòng lặp
    `windows_status`↔`office_status` khi bridge fail; `valid_update_script` canonicalize đúng
    `%TEMP%\\ToolboxUpdate` + chạy bằng `ShellExecuteW`; Thử lại khi đang đếm ngược chạy ngay
    (không tạo job trùng); `probe` cài yt-dlp khi thiếu file, phân biệt `None` timeout; FFmpeg
    `total=None`; Ohook allowlist `NotSigned`/`HashMismatch`; EFI PowerShell `ErrorAction Stop`;
    rollback exe có cờ `BAK_OK` (cả package/exe-only); chặn redirect HTTPS→HTTP; VNU chỉ HTTPS
    `*.vnu.edu.vn` (loopback test); `_safe_rel_path` chặn tên thiết bị; cap 200 entry/200MB zip;
    `reg query` REG_SZ rỗng; `update_url/signer.txt` đọc UTF-8-SIG; `_kill_process_tree` fallback
    nếu taskkill lỗi; sửa typo VNU; cancel-vs-done/reset restore list/error progress; test bổ sung.
  - **Audit v3.1.6 (vòng 5 — subagent):** ký RSA-SHA256 `checksums.sha256` + `signer.cer` trong
    `Toolbox-update.zip`, verify thumbprint ghim trước khi giải nén; bắt buộc HTTPS cho manifest/
    package/url (chỉ nới HTTP loopback khi test); script updater chỉ `/MIR` rollback khi backup
    `source-code` thành công (`SRC_BACKUP_OK`/`SRC_HAD_OLD`), tự xoá `(goto)`; bridge watchdog
    theo lệnh + kill cây Python/`taskkill /T`, installer `DEVNULL` + kiểm tra exit code, X khi bận
    ẩn tray, palette thêm `Thoát ngay (buộc)`; `download_apps` không xoá file cũ khi fetch lỗi;
    `reg delete` giá trị vắng mặt là no-op; `undo hiber` bật lại `powercfg /hibernate on`; EVKey
    đổi thư mục cũ sang tạm rồi swap (rollback nếu lỗi); `probe` phân biệt `None` timeout với
    hỏng; kill cây tiến trình khi timeout; Restore Point done có `error`; `is_probable_url` chặt
    hơn + `ProbeUrl` validate; updater kiểm tra `apply_update.cmd` tồn tại trong `ToolboxUpdate`
    + chỉ 100% khi updated; validate URL/`fold_vi` NFD/history neutral/status reset/tab2 retry/
    latest truncate/disabled button contrast; test bổ sung.
  - **Audit v3.1.5 (vòng 4 — subagent):** sửa app_download báo `ok=true` sai khi mở cài đặt/giải nén
    lỗi (cộng vào `failed`, gỡ khỏi `ok`), `proc.wait(timeout=900)` + kill khi installer treo,
    EVKey giải nén vào thư mục tạm rồi mới verify chữ ký; undo `windowsai` báo `partial=true` +
    `ok=false` kèm lý do Appx cần cài lại từ Store (UI không báo thành công trọn vẹn); `_ytdlp_run`
    ép UTF-8, `_bridge_mas` prefix UTF-8 PowerShell, `ensure_deno` ghi `.new` + `os.replace`;
    updater tự xoá kiểu `(goto)` (cmd không còn lỗi "batch file cannot be found"), xoá `.bak` cũ
    trước backup, dọn `source-code.bak` sau cập nhật thành công; `resolve_app_url` chặn hạ cấp
    HTTPS + bỏ tham số chết; FFmpeg không xoá nhầm `ffmpeg_dir`; `download_apps` không xoá file cũ
    trước khi tải lại; `_vnu_kill_browser` khớp đúng `--user-data-dir=`; validate `SystemDrive`;
    `reg query` timeout chính xác; bỏ `_YTDLP_LOCK`, gộp timeout tweak, bỏ IPC bridge `run_tweak`/`undo_tweak`
    thừa (hàm nội bộ vẫn dùng cho `run_tweaks`/`undo_tweaks`); frontend sửa tràn ngang 980×620 (history/queue/status header/apps footer, text width Fill),
    reset `progress`/`detail` sau kiểm tra trạng thái, updater stale/thiếu script, huỷ tải không
    log trùng, toast lỗi Restore Point, validate URL khi tải/dán, style checkbox disabled, ẩn
    `ui_theme.txt`/`HistoryItem.url` chết, `build.rs` fail nếu thiếu `CARGO_PKG_VERSION`,
    palette Enter vào lệnh Đóng, reduced-motion không còn frame `Target`, docs/comment sửa khớp.
  - **Tải file & phản hồi thông minh (v3.1.3):** chip **CLIPBOARD** gợi ý link (không tự ghi đè
    ô URL); kéo-thả file `.txt/.list/.urls` chứa danh sách link vào cửa sổ; tự thử lại tối đa 2
    lần (1.5s → 3s) khi lỗi tạm thời (mạng/5xx/429/timeout), dừng ngay với lỗi vĩnh viễn
    (403/404/unsupported/hết dung lượng); lỗi viết thân thiện kèm gợi ý xử lý.
  - **Trung tâm hoạt động:** job đang tải + đếm ngược tự thử lại + banner “Lỗi tải gần nhất”
    (Thử lại/Bỏ qua); hàng đợi có nhãn “đang chờ”; lịch sử rõ Xong/Đã huỷ/Lỗi, nút **Mở** file
    và **↻** tải lại; empty state hướng dẫn; toast có hành động (Mở thư mục / Thử lại).
  - **Notification đúng lúc:** balloon hệ thống chỉ khi cửa sổ ẩn/thu nhỏ; tray menu thêm
    **Mở thư mục tải**.
- **Xoá điểm khôi phục:** tab Sau Cài Win chọn 1 điểm rồi bấm **Xoá điểm đã chọn** (xác nhận;
  cần Admin; chỉ xoá đúng điểm đó qua `srclient.dll!SRRemoveRestorePoint`).
- **Sau Cài Win — 1 nút “Tối ưu an toàn”:** toàn bộ tweak (23 mục, không còn checkbox rời)
  gom vào 1 nút duy nhất **Tối ưu an toàn** (kèm checkbox Restore Point và nút Hoàn tác);
  bên dưới có **ghi chú 2 cột liệt kê ngắn gọn 23 mục**: Hibernate, Hiệu ứng: bóng cửa sổ +
  ảnh thu nhỏ + mượt chữ (đúng 3 hiệu ứng Show shadows under windows / Show thumbnails
  instead of icons / Smooth edges of screen fonts), Cortana & quảng cáo, menu & tắt máy, app
  chạy nền, lịch sử hoạt động, Widgets, vị trí, gợi ý cài app, Telemetry, Delivery
  Optimization, WPBT, app cắm thiết bị, Dark theme, đuôi file, file ẩn, Bing Search, gợi ý
  Start, Settings Home, màn hình khóa, Sticky Keys, menu chuột phải kiểu cũ (Win11), Windows
  AI/Copilot. Tab chia 2 card: **Tối ưu an toàn** và **Công cụ** (không lồng card, hàng phẳng).
- **Công cụ:** Quét/Ẩn EFI, mở msconfig, Dọn cache WU, Dọn Disk Cleanup/WinSxS
  (DISM StartComponentCleanup /ResetBase + cleanmgr), Xoá file tạm (%TEMP%, %TMP%,
  C:\Windows\Temp — giữ `remoteIpMoProxy_*`), Sửa NTP `pool.ntp.org`, Restore Point
  (tạo/tải lại/khôi phục/xoá).
- **Chống Not Responding:** cache HWND cửa sổ chính (không EnumWindows mỗi event/timer),
  cache dung lượng ổ đĩa 3 giây, nhịp tick 50ms thay vì 25ms.
- **Ghi nhớ:** theme, tùy chọn tải, cài đặt tray/thông báo, thu gọn thanh
  bên, kích thước/vị trí cửa sổ trong `source-code\settings.json`.
- **Accessibility:** chữ tối thiểu 10px (metadata), màu chữ/nền đạt WCAG AA (≥4.5:1) ở cả theme sáng
  và tối (có test tự động).
- **Checksum tools:** yt-dlp cập nhật bằng tải + verify `SHA2-256SUMS`; Deno dùng digest
  GitHub, fallback `.sha256sum` (fail closed).
