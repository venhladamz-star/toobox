#![windows_subsystem = "windows"]
// Toolbox Rust UI — iced 0.14 · Swiss Minimalism light theme.
// Frontend chính (Rust/iced); backend Python (toolbox_backend.py --bridge) thường trú.
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Write};
use std::os::windows::ffi::OsStrExt;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicIsize, AtomicU32, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{LazyLock, Mutex, OnceLock};
use std::time::{Duration, Instant, SystemTime};

use serde_json::{json, Value};

use iced::widget::{
    button, checkbox, column, container, image, mouse_area, opaque, progress_bar, row, scrollable,
    space, stack, text, text_input,
};
use iced::{
    Background, Border, Color, Degrees, Element, Font, Gradient, Length, Padding, Shadow,
    Subscription, Task, Theme, Vector,
};

// ── Design tokens: Swiss Minimalism light + dark mode (pal() theo DARK_MODE)
struct Palette {
    bg_top: Color,
    bg_bottom: Color,
    sidebar: Color,
    card: Color,
    card_hi: Color,
    input: Color,
    border: Color,
    border_strong: Color,
    input_border: Color,
    text: Color,
    muted: Color,
    dim: Color,
    primary: Color,
    accent: Color,
    violet: Color,
    violet_deep: Color,
    cyan: Color,
    success: Color,
    warn: Color,
    danger: Color,
    danger_bg: Color,
    on_primary: Color,
    hover_blue: Color,
    hover_neutral: Color,
    warn_bg: Color,
    scrim: Color,
}

static LIGHT: Palette = Palette {
    bg_top: Color::from_rgb(0.973, 0.980, 0.988),
    bg_bottom: Color::from_rgb(0.937, 0.965, 1.0),
    sidebar: Color::from_rgb(0.953, 0.965, 0.984),
    card: Color::from_rgb(1.0, 1.0, 1.0),
    card_hi: Color::from_rgb(0.914, 0.933, 0.961),
    input: Color::from_rgb(0.973, 0.980, 0.988),
    border: Color::from_rgb(0.859, 0.918, 0.996),
    border_strong: Color::from_rgb(0.576, 0.773, 0.992),
    input_border: Color::from_rgb(0.490, 0.560, 0.640),
    text: Color::from_rgb(0.059, 0.090, 0.165),
    muted: Color::from_rgb(0.278, 0.337, 0.416),
    dim: Color::from_rgb(0.357, 0.404, 0.467),
    primary: Color::from_rgb(0.118, 0.227, 0.541),
    accent: Color::from_rgb(0.145, 0.388, 0.922),
    violet: Color::from_rgb(0.486, 0.227, 0.929),
    violet_deep: Color::from_rgb(0.427, 0.157, 0.851),
    cyan: Color::from_rgb(0.055, 0.455, 0.565),
    success: Color::from_rgb(0.016, 0.471, 0.341),
    warn: Color::from_rgb(0.706, 0.325, 0.035),
    danger: Color::from_rgb(0.725, 0.110, 0.110),
    danger_bg: Color::from_rgb(0.863, 0.149, 0.149),
    on_primary: Color::from_rgb(1.0, 1.0, 1.0),
    hover_blue: Color::from_rgb(0.937, 0.965, 1.0),
    hover_neutral: Color::from_rgb(0.945, 0.961, 0.976),
    warn_bg: Color::from_rgb(1.0, 0.976, 0.925),
    scrim: Color::from_rgb(0.02, 0.03, 0.06),
};

static DARK: Palette = Palette {
    bg_top: Color::from_rgb(0.043, 0.055, 0.094),
    bg_bottom: Color::from_rgb(0.067, 0.078, 0.133),
    sidebar: Color::from_rgb(0.035, 0.045, 0.082),
    card: Color::from_rgb(0.071, 0.090, 0.141),
    card_hi: Color::from_rgb(0.118, 0.153, 0.216),
    input: Color::from_rgb(0.043, 0.059, 0.102),
    border: Color::from_rgba(0.580, 0.639, 0.722, 0.20),
    border_strong: Color::from_rgba(0.580, 0.639, 0.722, 0.42),
    input_border: Color::from_rgba(0.580, 0.639, 0.722, 0.60),
    text: Color::from_rgb(0.973, 0.980, 0.988),
    muted: Color::from_rgb(0.796, 0.835, 0.882),
    dim: Color::from_rgb(0.580, 0.639, 0.722),
    primary: Color::from_rgb(0.576, 0.773, 0.992),
    accent: Color::from_rgb(0.376, 0.647, 0.980),
    violet: Color::from_rgb(0.490, 0.300, 0.900),
    violet_deep: Color::from_rgb(0.427, 0.157, 0.851),
    cyan: Color::from_rgb(0.133, 0.827, 0.933),
    success: Color::from_rgb(0.290, 0.871, 0.502),
    warn: Color::from_rgb(0.984, 0.749, 0.141),
    danger: Color::from_rgb(0.973, 0.443, 0.443),
    danger_bg: Color::from_rgb(0.720, 0.160, 0.160),
    on_primary: Color::from_rgb(0.043, 0.055, 0.094),
    hover_blue: Color::from_rgb(0.118, 0.153, 0.216),
    hover_neutral: Color::from_rgb(0.098, 0.125, 0.184),
    warn_bg: Color::from_rgb(0.180, 0.141, 0.078),
    scrim: Color::from_rgb(0.02, 0.03, 0.06),
};

fn pal() -> &'static Palette {
    if DARK_MODE.load(Ordering::Relaxed) {
        &DARK
    } else {
        &LIGHT
    }
}
const APP_VERSION: &str = "3.2.12";
const LOGO_MARK_PNG: &[u8] = include_bytes!("../assets/logo-128.png");
const LOGO_ICON_PNG: &[u8] = include_bytes!("../assets/logo-256.png");

// Handle cố định cho logo sidebar: nếu tạo Handle mới mỗi lần view() thì iced
// coi là ảnh mới -> nạp lại texture liên tục -> logo bị nhấp nháy.
static LOGO_MARK: LazyLock<image::Handle> =
    LazyLock::new(|| image::Handle::from_bytes(LOGO_MARK_PNG));

fn mix(a: Color, b: Color, t: f32) -> Color {
    Color {
        r: a.r + (b.r - a.r) * t,
        g: a.g + (b.g - a.g) * t,
        b: a.b + (b.b - a.b) * t,
        a: a.a + (b.a - a.a) * t,
    }
}

fn with_alpha(c: Color, a: f32) -> Color {
    Color::from_rgba(c.r, c.g, c.b, a)
}

fn gradient(angle: f32, from: Color, to: Color) -> Background {
    Background::Gradient(Gradient::Linear(
        iced::gradient::Linear::new(Degrees(angle))
            .add_stop(0.0, from)
            .add_stop(1.0, to),
    ))
}

const NAV_CODES: [&str; 5] = ["01", "02", "03", "04", "05"];
const NAV_LABELS: [&str; 5] = [
    "Tải Nhạc / Video",
    "Tải Ứng Dụng",
    "Kích Hoạt",
    "Sau Cài Win",
    "Đăng Ký Học",
];
const TAB_TITLES: [&str; 5] = [
    "Tải Nhạc & Video",
    "Tải Ứng Dụng",
    "Kích Hoạt",
    "Sau Cài Win",
    "Đăng Ký Học",
];
const TAB_SUBS: [&str; 5] = [
    "Dán link — tool tự phân tích. Hỗ trợ YouTube, TikTok, Facebook, Instagram, SoundCloud, ZingMP3, CapCut.",
    "Bộ cài từ nguồn phát hành chính thức. Tick ứng dụng cần dùng rồi bấm tải.",
    "Kiểm tra bản quyền Windows/Office · Kích hoạt HWID/Ohook · Tải bộ cài Office từ Microsoft CDN.",
    "Tinh chỉnh hệ thống có snapshot để hoàn tác · Ẩn phân vùng EFI/Recovery · Dọn cache Windows Update.",
    "Đăng nhập tự động VNU và kiểm tra trùng lịch từ bảng lớp HTML. Không tự động đăng ký học phần.",
];

const AUDIO_LABELS: [&str; 5] = [
    "MP3 · 320 kbps",
    "Bản gốc · Opus/M4A",
    "MP3 · 192 kbps",
    "FLAC",
    "WAV",
];
// Khớp đúng hợp đồng DL_AUDIO_FORMATS bên backend (dấu — em dash).
const AUDIO_VALUES: [&str; 5] = [
    "MP3 - 320 kbps (Tốt nhất)",
    "Nhạc gốc (Opus/M4A — không chuyển mã)",
    "MP3 - 192 kbps (Khuyên dùng)",
    "FLAC (từ nguồn lossy — không tốt hơn gốc)",
    "WAV (từ nguồn lossy — file rất nặng)",
];
const VIDEO_LABELS: [&str; 6] = [
    "Tự động · Cao nhất",
    "4K · Ultra HD",
    "2K · Quad HD",
    "1080p · Full HD",
    "720p · HD",
    "480p · SD",
];
const VIDEO_VALUES: [&str; 6] = [
    "Tự động (Cao nhất)",
    "4K (Ultra HD — cần VLC)",
    "2K (Quad HD — cần VLC)",
    "1080p (Full HD)",
    "720p (HD)",
    "480p (SD)",
];

// (tên hiển thị, key backend, nhóm)
const APPS: [(&str, &str, &str); 16] = [
    ("Google Chrome", "chrome", "browser"),
    ("Firefox", "firefox", "browser"),
    ("Brave", "brave", "browser"),
    ("Cốc Cốc", "coccoc", "browser"),
    ("Zalo", "zalo", "chat"),
    ("Telegram", "telegram", "chat"),
    ("Discord", "discord", "chat"),
    ("EVKey (portable)", "evkey", "input"),
    ("UniKey", "unikey", "input"),
    ("UltraViewer", "ultraviewer", "tools"),
    ("AnyDesk", "anydesk", "tools"),
    ("7-Zip", "7zip", "tools"),
    ("VLC media player", "vlc", "tools"),
    ("Notepad++", "notepadpp", "tools"),
    ("Visual Studio Code", "vscode", "tools"),
    ("Zoom Workplace", "zoom", "tools"),
];
const APP_GROUPS: [(&str, &str); 4] = [
    ("browser", "TRÌNH DUYỆT"),
    ("chat", "NHẮN TIN"),
    ("input", "BỘ GÕ TIẾNG VIỆT"),
    ("tools", "TIỆN ÍCH"),
];

// ── Layout & timing (không animation/chuyển động) ─────────────────────
const SIDEBAR_W: f32 = 232.0;
const SIDEBAR_W_COLLAPSED: f32 = 76.0;
const TOAST_LIFE_MS: u64 = 5200;
const PALETTE_ROWS: usize = 9;
const MAX_DOWNLOAD_RETRIES: u8 = 2;
// 5 ghi chú + 4 thuật ngữ trong card Ghi chú & thuật ngữ (tab Tải Nhạc/Video).
const DL_NOTES_COUNT: usize = 9;

// Chỉ chấp nhận script cập nhật thật nằm trong %TEMP%\ToolboxUpdate\apply_update.cmd.
fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut msg = data.to_vec();
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());
    for chunk in msg.chunks_exact(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                chunk[4 * i],
                chunk[4 * i + 1],
                chunk[4 * i + 2],
                chunk[4 * i + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let (mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh) =
            (h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7]);
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }
    h.iter().map(|x| format!("{x:08x}")).collect()
}

fn vnu_html_ok(path: &str) -> bool {
    std::fs::metadata(path)
        .map(|m| m.is_file() && m.len() <= 10 * 1024 * 1024)
        .unwrap_or(false)
}

fn valid_update_script(path: &str, expected_sha: &str) -> bool {
    let Ok(real) = std::fs::canonicalize(Path::new(path)) else {
        return false;
    };
    if !real.is_file() {
        return false;
    }
    let name_ok = real
        .file_name()
        .map(|n| n.to_string_lossy().eq_ignore_ascii_case("apply_update.cmd"))
        .unwrap_or(false);
    if !name_ok {
        return false;
    }
    let parent_ok = real
        .parent()
        .and_then(|p| p.file_name())
        .map(|n| n.to_string_lossy().starts_with("ToolboxUpdate-"))
        .unwrap_or(false);
    if !parent_ok {
        return false;
    }
    // Chấp nhận temp_dir/TEMP/TMP (Windows ưu tiên khác nhau giữa Rust/Python).
    let mut roots: Vec<PathBuf> = Vec::new();
    for cand in [
        Some(std::env::temp_dir()),
        std::env::var_os("TEMP").map(PathBuf::from),
        std::env::var_os("TMP").map(PathBuf::from),
        std::env::var_os("TMPDIR").map(PathBuf::from),
    ]
    .into_iter()
    .flatten()
    {
        if let Ok(c) = std::fs::canonicalize(cand) {
            roots.push(c);
        }
    }
    let under_temp = real
        .parent()
        .map(|p| roots.iter().any(|r| p.starts_with(r)))
        .unwrap_or(false);
    if !under_temp {
        return false;
    }
    let Ok(bytes) = std::fs::read(&real) else {
        return false;
    };
    expected_sha.len() == 64 && sha256_hex(&bytes).eq_ignore_ascii_case(expected_sha.trim())
}

// Watchdog bridge: quá thời gian cho lệnh không phải tải dài → kill cây Python, reset busy.
fn pending_timeout_secs(pending: Option<&str>) -> Option<u64> {
    match pending {
        Some("download_start") => None,
        Some("app_download") => Some(950),
        Some("office_download") => Some(1200),
        Some("app_update") => Some(1200),
        Some("activate") => Some(620),
        Some("probe") => Some(600),
        Some("vnu_login") => Some(450),
        Some("vnu_import_table") => Some(60),
        Some("check_update_info") => Some(30),
        Some("restore_point") => Some(300),
        Some("restore_point_apply") => Some(240),
        Some("wu_clean") => Some(900),
        Some("efi_scan") | Some("efi_hide") => Some(300),
        Some("run_tweaks") | Some("undo_tweaks") | Some("tweak_action") => Some(3600),
        _ => Some(300),
    }
}

// 23 tweak gom vào 1 nút "Tối ưu an toàn" (id backend, tên hiển thị ghi chú)
const TWEAKS: [(&str, &str); 23] = [
    ("hiber", "Tắt Hibernate & Fast Startup"),
    ("visfx", "Hiệu ứng: bóng cửa sổ + ảnh thu nhỏ + mượt chữ"),
    ("cortana", "Tắt Cortana & gợi ý/quảng cáo"),
    ("menu", "Tối ưu menu & tắt máy"),
    ("bg", "Tắt app chạy nền"),
    ("activity", "Tắt lịch sử hoạt động"),
    ("widgets", "Gỡ Widgets khỏi taskbar"),
    ("location", "Tắt theo dõi vị trí"),
    ("consumer", "Tắt gợi ý cài app (Consumer Features)"),
    ("telemetry", "Tắt Telemetry (nâng cao)"),
    ("deliveryopt", "Tắt chia sẻ băng thông (Delivery Optimization)"),
    ("wpbt", "Tắt WPBT (phần mềm từ firmware)"),
    ("devicemeta", "Chặn app tự cài khi cắm thiết bị"),
    ("darkmode", "Bật Dark theme cho Windows"),
    ("showext", "Hiện đuôi file trong Explorer"),
    ("hiddenfiles", "Hiện file ẩn"),
    ("bingsearch", "Tắt Bing Search trên Start/Search"),
    ("startrecs", "Tắt gợi ý Start Menu"),
    ("settingshome", "Ẩn trang Home của Settings"),
    ("lockscreen", "Tắt màn hình khóa"),
    ("stickykeys", "Tắt Sticky Keys (Shift 5 lần)"),
    ("classicmenu", "Menu chuột phải kiểu cũ (Win11)"),
    ("windowsai", "Tắt & gỡ Windows AI/Copilot"),
];

const OFFICE_VERSIONS: [(&str, &str, &str); 4] = [
    ("hs2016", "Office 2016", "Home & Student · nhẹ, máy yếu"),
    ("hs2019", "Office 2019", "Home & Student · Ink, Morph, TEXTJOIN/IFS"),
    ("hs2021", "Office 2021", "Home & Student · XLOOKUP, giao diện Win 11"),
    ("hs2024", "Office 2024", "Home · mới nhất, Excel nhanh, ODF 1.4"),
];

// ── Command palette (Ctrl+K) ────────────────────────────────────────────
#[derive(Debug, Clone, Copy)]
struct PaletteCmd {
    id: &'static str,
    group: &'static str,
    title: &'static str,
    keys: &'static str,
    keywords: &'static str,
}

const PALETTE_CMDS: [PaletteCmd; 24] = [
    PaletteCmd { id: "tab0", group: "Đi tới", title: "Tải Nhạc / Video", keys: "Ctrl+1", keywords: "download nhac video tai link" },
    PaletteCmd { id: "tab1", group: "Đi tới", title: "Tải Ứng Dụng", keys: "Ctrl+2", keywords: "app ung dung tai" },
    PaletteCmd { id: "tab2", group: "Đi tới", title: "Kích Hoạt Windows / Office", keys: "Ctrl+3", keywords: "activate kich hoat windows office mas" },
    PaletteCmd { id: "tab3", group: "Đi tới", title: "Sau Cài Win — Tối ưu an toàn", keys: "Ctrl+4", keywords: "sau cai win tweak toi uu an toan restore" },
    PaletteCmd { id: "tab4", group: "Đi tới", title: "Đăng Ký Học VNU", keys: "Ctrl+5", keywords: "vnu dang ky hoc lich bang lop" },
    PaletteCmd { id: "theme", group: "Giao diện", title: "Đổi giao diện Sáng / Tối", keys: "Ctrl+D", keywords: "theme dark light sang toi giao dien" },
    PaletteCmd { id: "sidebar", group: "Giao diện", title: "Thu gọn / mở rộng thanh bên", keys: "Ctrl+B", keywords: "sidebar collapse expand thanh ben" },
    PaletteCmd { id: "settings", group: "Cài đặt", title: "Mở / đóng bảng Cài đặt", keys: "", keywords: "settings cai dat tray notifications thong bao" },
    PaletteCmd { id: "check_update", group: "Cập nhật", title: "Kiểm tra bản cập nhật", keys: "", keywords: "update cap nhat phien ban github" },
    PaletteCmd { id: "save_log", group: "Tiện ích", title: "Lưu nhật ký ra file", keys: "Ctrl+S", keywords: "log save luu nhat ky export" },
    PaletteCmd { id: "hide", group: "Tiện ích", title: "Ẩn xuống system tray", keys: "", keywords: "tray hide an xuong khay" },
    PaletteCmd { id: "refresh_restore", group: "Tiện ích", title: "Tải lại điểm khôi phục", keys: "", keywords: "restore point khoi phuc diem" },
    PaletteCmd { id: "reload_backend", group: "Tiện ích", title: "Kiểm tra lại backend & trạng thái", keys: "", keywords: "backend ping status trang thai kiem tra" },
    PaletteCmd { id: "force_quit", group: "Trợ giúp", title: "Thoát ngay (buộc) — dùng khi backend treo", keys: "", keywords: "force quit thoat ngay buoc kill treo" },
    PaletteCmd { id: "start_download", group: "Hành động", title: "Bắt đầu tải link hiện tại", keys: "", keywords: "start download bat dau tai link" },
    PaletteCmd { id: "open_downloads", group: "Hành động", title: "Mở thư mục tải", keys: "", keywords: "open downloads thu muc tai" },
    PaletteCmd { id: "vnu_login", group: "Hành động", title: "Đăng nhập VNU", keys: "", keywords: "vnu login dang nhap hoc" },
    PaletteCmd { id: "vnu_open", group: "Hành động", title: "Mở trang đăng nhập VNU", keys: "", keywords: "vnu open mo trang dang nhap" },
    PaletteCmd { id: "apply_tweaks", group: "Hành động", title: "Tối ưu an toàn", keys: "", keywords: "apply tweaks toi uu an toan" },
    PaletteCmd { id: "undo_tweaks", group: "Hành động", title: "Hoàn tác tweak", keys: "", keywords: "undo tweaks hoan tac" },
    PaletteCmd { id: "refresh_status", group: "Hành động", title: "Kiểm tra lại bản quyền Windows/Office", keys: "", keywords: "refresh status kiem tra ban quyen windows office" },
    PaletteCmd { id: "confirm_yes", group: "Hành động", title: "Xác nhận thao tác đang chờ", keys: "", keywords: "confirm yes xac nhan dong y" },
    PaletteCmd { id: "confirm_no", group: "Hành động", title: "Huỷ thao tác đang chờ", keys: "", keywords: "confirm no huy thao tac" },
    PaletteCmd { id: "close", group: "Trợ giúp", title: "Đóng bảng lệnh", keys: "Esc", keywords: "close dong thoat bang lenh" },
];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ToastKind {
    Info,
    Success,
    Warn,
    Error,
}

#[derive(Debug, Clone)]
struct Toast {
    id: u64,
    kind: ToastKind,
    title: String,
    body: String,
    born: Instant,
    action: Option<(&'static str, Message)>,
}

#[derive(Debug, Clone)]
enum Message {
    Tab(usize),
    Url(String),
    Mode(usize),
    AudioFormat(usize),
    VideoQuality(usize),
    ToggleDlPlaylist,
    ToggleDlCookies,
    ToggleDlSponsor,
    ToggleDlSubs,
    ToggleDlPot,
    SubLangs(String),
    TogglePauseDownload,
    CancelDownload,
    RemoveQueueItem(u64),
    MoveQueueUp(u64),
    MoveQueueDown(u64),
    ClearQueue,
    HideToTray,
    ToggleTheme,
    CheckUpdate,
    InstallUpdate,
    DismissUpdateNotes,
    AutoUpdateTick,
    ToggleSettingsPanel,
    ToggleTrayClose,
    ToggleNotifications,
    ClearHistory,
    WindowEvent(iced::window::Event),
    WindowWatch,
    Noop,
    PasteUrl,
    ClipboardUrl(Option<String>),
    ProbeUrl,
    ProbeTick,
    StartDownload,
    OpenDownloads,
    ToggleApp(usize),
    AppsSelectAll,
    AppsClear,
    DownloadApps,
    OpenAppsDir,
    RefreshStatus,
    Activate(&'static str),
    OfficeDownload(&'static str),
    ToggleRestorePoint,
    ApplyTweaks,
    UndoTweaks,
    RestorePoint,
    EfiScan,
    EfiHide,
    WuClean,
    TweakAction(&'static str),
    ConfirmYes,
    ConfirmNo,
    VnuUrl(String),
    VnuUser(String),
    VnuPw(String),
    VnuLogin,
    VnuOpen,
    VnuClear,
    VnuHtmlPath(String),
    PickVnuHtml,
    VnuHtmlPicked(Option<String>),
    VnuImport,
    ElevateAdmin,
    SaveLog,
    RefreshRestorePoints,
    SelectRestorePoint(u32),
    ApplyRestorePoint,
    DeleteRestorePoint,
    CloseRequested(iced::window::Id),
    Tick,
    UiTick,
    SidebarToggle,
    PaletteOpen,
    PaletteClose,
    PaletteQuery(String),
    PaletteMove(i32),
    PaletteExecute,
    PaletteCommand(&'static str),
    ToastDismiss(u64),
    ToggleNotes,
    DismissOverlay,
    ToastAction(u64),
    OpenPath(String),
    ClipboardProbe(Option<String>),
    UseClipboardSuggestion,
    DismissClipboardSuggestion,
    RetryTick,
    RetryJob(DlJob),
    DismissError,
    FlushSettings,
}

#[derive(Debug, Clone)]
struct RestorePointItem {
    seq: u32,
    description: String,
    time: String,
}

#[derive(Debug, Clone)]
struct DlJob {
    id: u64,
    url: String,
    mode: String,
    fmt: String,
    qual: String,
    format_id: Option<String>,
    label: String,
    playlist: bool,
    cookies: bool,
    sponsorblock: bool,
    subs_chapters: bool,
    pot: bool,
    sub_langs: String,
}

impl DlJob {
    fn to_json(&self) -> Value {
        json!({
            "id": self.id, "url": self.url, "mode": self.mode, "fmt": self.fmt, "qual": self.qual,
            "format_id": self.format_id, "label": self.label,
            "playlist": self.playlist, "cookies": self.cookies,
            "sponsorblock": self.sponsorblock,
            "subs_chapters": self.subs_chapters, "pot": self.pot,
            "sub_langs": self.sub_langs
        })
    }

    fn from_json(v: &Value) -> Option<DlJob> {
        let url = v["url"].as_str()?.trim().to_string();
        if url.is_empty() {
            return None;
        }
        Some(DlJob {
            id: v["id"].as_u64().unwrap_or(0),
            url,
            mode: v["mode"].as_str().unwrap_or("1").to_string(),
            fmt: v["fmt"].as_str().unwrap_or(AUDIO_VALUES[0]).to_string(),
            qual: v["qual"].as_str().unwrap_or(VIDEO_VALUES[0]).to_string(),
            format_id: v["format_id"].as_str().map(|s| s.to_string()),
            label: v["label"].as_str().unwrap_or("").to_string(),
            playlist: v["playlist"].as_bool().unwrap_or(false),
            cookies: v["cookies"].as_bool().unwrap_or(false),
            sponsorblock: v["sponsorblock"].as_bool().unwrap_or(false),
            subs_chapters: v["subs_chapters"].as_bool().unwrap_or(false),
            pot: v["pot"].as_bool().unwrap_or(false),
            sub_langs: v["sub_langs"]
                .as_str()
                .unwrap_or("vi.*,en.*")
                .to_string(),
        })
    }
}

#[derive(Debug, Clone)]
struct HistoryItem {
    label: String,
    status: String,
    time: String,
    job: Option<DlJob>,
    file: Option<String>,
}

struct App {
    tab: usize,
    // Backend
    busy: bool,
    busy_since: Option<Instant>,
    watchdog_tries: u8,
    download_done_ok: bool,
    req_seq: u64,
    active_id: u64,
    rx: Option<Receiver<String>>,
    cmd_tx: Option<Sender<String>>,
    pending: Option<&'static str>,
    backend_version: String,
    backend_ok: bool,
    is_admin: bool,
    // Activity
    log: Vec<String>,
    progress: f32,
    detail: String,
    // Tab 1
    url: String,
    mode: usize,
    audio_format: usize,
    video_quality: usize,
    video_choices: Vec<(String, String)>,
    probe_title: String,
    probe_due: Option<Instant>,
    probe_inflight_url: Option<String>,
    clipboard_suggest: Option<String>,
    file_hover: bool,
    retry_job: Option<DlJob>,
    retry_due: Option<Instant>,
    retry_attempt: u8,
    last_error: Option<(String, Option<DlJob>)>,
    current_job_error_detail: Option<String>,
    dl_playlist: bool,
    dl_cookies: bool,
    dl_sponsorblock: bool,
    dl_subs: bool,
    dl_pot: bool,
    sub_langs: String,
    download_queue: VecDeque<DlJob>,
    job_seq: u64,
    download_paused: bool,
    cancelling_download: bool,
    current_job: Option<DlJob>,
    current_job_started: Option<SystemTime>,
    download_history: Vec<HistoryItem>,
    pending_update_script: Option<String>,
    pending_update_sha: Option<String>,
    update_latest: Option<String>,
    update_notes: String,
    show_update_notes: bool,
    check_update_manual: bool,
    show_settings: bool,
    tray_close: bool,
    notifications: bool,
    dark_theme: bool,
    win_size: (f32, f32),
    win_pos: Option<(f32, f32)>,
    last_win_save: Option<Instant>,
    settings_dirty: bool,
    // Tab 2
    apps: Vec<bool>,
    // Tab 3
    win_known: bool,
    win_ok: bool,
    win_text: String,
    off_text: String,
    off_ok: Option<bool>,
    off_detail: String,
    // Tab 4
    restore_point: bool,
    confirm_action: Option<&'static str>,
    confirm_seq: Option<u32>,
    restore_points: Vec<RestorePointItem>,
    restore_selected: Option<u32>,
    restore_error: String,
    restore_loaded: bool,
    refresh_both: bool,
    // Tab 5
    vnu_url: String,
    vnu_user: String,
    vnu_pw: String,
    vnu_html_path: String,
    vnu_report: String,
    // UI state (không animation)
    boot_ready: bool,
    sidebar_collapsed: bool,
    palette_open: bool,
    palette_query: String,
    palette_index: usize,
    palette_focus_due: Option<Instant>,
    toasts: Vec<Toast>,
    toast_seq: u64,
    show_notes: bool,
}

impl Default for App {
    fn default() -> Self {
        Self {
            tab: 0,
            busy: false,
            busy_since: None,
            watchdog_tries: 0,
            download_done_ok: false,
            req_seq: 0,
            active_id: 0,
            rx: None,
            cmd_tx: None,
            pending: None,
            backend_version: "…".into(),
            backend_ok: false,
            is_admin: false,
            log: vec!["Sẵn sàng. Chọn tab và bắt đầu.".into()],
            progress: 0.0,
            detail: "Chưa có tác vụ nào.".into(),
            url: String::new(),
            mode: 0,
            audio_format: 0,
            video_quality: 0,
            video_choices: Vec::new(),
            probe_title: String::new(),
            probe_due: None,
            probe_inflight_url: None,
            clipboard_suggest: None,
            file_hover: false,
            retry_job: None,
            retry_due: None,
            retry_attempt: 0,
            last_error: None,
            current_job_error_detail: None,
            dl_playlist: false,
            dl_cookies: false,
            dl_sponsorblock: false,
            dl_subs: false,
            dl_pot: false,
            sub_langs: "vi.*,en.*".into(),
            download_queue: VecDeque::new(),
            job_seq: 0,
            download_paused: false,
            cancelling_download: false,
            current_job: None,
            current_job_started: None,
            download_history: Vec::new(),
            pending_update_script: None,
            pending_update_sha: None,
            update_latest: None,
            update_notes: String::new(),
            show_update_notes: false,
            check_update_manual: false,
            show_settings: false,
            tray_close: false,
            notifications: true,
            dark_theme: false,
            win_size: (1160.0, 675.0),
            win_pos: None,
            last_win_save: None,
            settings_dirty: false,
            apps: vec![false; APPS.len()],
            win_known: false,
            win_ok: false,
            win_text: "Chưa kiểm tra".into(),
            off_text: "Chưa kiểm tra".into(),
            off_ok: None,
            off_detail: String::new(),
            restore_point: true,
            confirm_action: None,
            confirm_seq: None,
            restore_points: Vec::new(),
            restore_selected: None,
            restore_error: String::new(),
            restore_loaded: false,
            refresh_both: false,
            vnu_url: "https://dangkyhoc.vnu.edu.vn/dang-nhap".into(),
            vnu_user: String::new(),
            vnu_pw: String::new(),
            vnu_html_path: String::new(),
            vnu_report: String::new(),
            boot_ready: false,
            sidebar_collapsed: false,
            palette_open: false,
            palette_query: String::new(),
            palette_index: 0,
            palette_focus_due: None,
            toasts: Vec::new(),
            toast_seq: 0,
            show_notes: false,
        }
    }
}

impl App {
    fn boot() -> (App, Task<Message>) {
        let mut app = App::default();
        let st = load_settings_value();
        app.dark_theme = load_theme_pref(&st);
        DARK_MODE.store(app.dark_theme, Ordering::Relaxed);
        app.restore_point = st["restore_point"].as_bool().unwrap_or(true);
        app.mode = if st["mode"].as_u64() == Some(1) { 1 } else { 0 };
        app.audio_format = (st["audio_format"].as_u64().unwrap_or(0) as usize)
            .min(AUDIO_LABELS.len() - 1);
        app.video_quality = (st["video_quality"].as_u64().unwrap_or(0) as usize)
            .min(VIDEO_LABELS.len() - 1);
        app.dl_playlist = st["dl_playlist"].as_bool().unwrap_or(false);
        app.dl_cookies = st["dl_cookies"].as_bool().unwrap_or(false);
        app.dl_sponsorblock = st["dl_sponsorblock"].as_bool().unwrap_or(false);
        app.dl_subs = st["dl_subs"].as_bool().unwrap_or(false);
        app.dl_pot = st["dl_pot"].as_bool().unwrap_or(false);
        app.sub_langs = st["sub_langs"]
            .as_str()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or("vi.*,en.*")
            .to_string();
        app.tray_close = st["tray_close"].as_bool().unwrap_or(false);
        app.notifications = st["notifications"].as_bool().unwrap_or(true);
        app.sidebar_collapsed = st["sidebar_collapsed"].as_bool().unwrap_or(false);
        app.download_queue = load_queue();
        // Cấp id ổn định cho job nạp từ queue.json (tránh trùng id cũ).
        for job in app.download_queue.iter_mut() {
            app.job_seq = app.job_seq.saturating_add(1);
            job.id = app.job_seq;
        }
        app.download_history = load_history();
        let (cmd_tx, cmd_rx) = mpsc::channel::<String>();
        let (line_tx, line_rx) = mpsc::channel::<String>();
        std::thread::spawn(move || bridge_worker(cmd_rx, line_tx));
        app.cmd_tx = Some(cmd_tx);
        app.rx = Some(line_rx);
        app.start_backend("ping", json!({}));
        // Gợi ý link trong clipboard ngay khi mở app (không tự ghi đè ô URL).
        (
            app,
            iced::clipboard::read().map(Message::ClipboardProbe),
        )
    }

    fn push_log(&mut self, line: impl Into<String>) {
        let line = line.into();
        append_log_file(&line);
        self.log.insert(0, line);
        if self.log.len() > 80 {
            self.log.truncate(80);
        }
    }

    fn save_settings(&mut self) {
        self.settings_dirty = false;
        let v = json!({
            "dark": self.dark_theme,
            "mode": self.mode,
            "audio_format": self.audio_format,
            "video_quality": self.video_quality,
            "dl_playlist": self.dl_playlist,
            "dl_cookies": self.dl_cookies,
            "dl_sponsorblock": self.dl_sponsorblock,
            "dl_subs": self.dl_subs,
            "dl_pot": self.dl_pot,
            "sub_langs": self.sub_langs,
            "tray_close": self.tray_close,
            "notifications": self.notifications,
            "sidebar_collapsed": self.sidebar_collapsed,
            "restore_point": self.restore_point,
            "window": {
                "w": self.win_size.0,
                "h": self.win_size.1,
                "x": self.win_pos.map(|p| p.0),
                "y": self.win_pos.map(|p| p.1)
            }
        });
        if let Ok(text) = serde_json::to_string_pretty(&v) {
            if !write_text_atomic(&settings_path(), &text) {
                self.push_log("⚠ Không ghi được settings.json — kiểm tra quyền thư mục cài.");
            }
        }
    }

    fn save_settings_throttled(&mut self) {
        self.settings_dirty = true;
        let due = self
            .last_win_save
            .map(|t| t.elapsed() >= Duration::from_millis(400))
            .unwrap_or(true);
        if due {
            self.last_win_save = Some(Instant::now());
            self.save_settings();
        }
    }

    fn save_queue(&self) {
        let arr: Vec<Value> = self.download_queue.iter().map(|j| j.to_json()).collect();
        if let Ok(text) = serde_json::to_string_pretty(&Value::Array(arr)) {
            let _ = write_text_atomic(&queue_path(), &text);
        }
    }

    fn notify(&self, title: &str, body: &str) {
        // Notification hệ thống chỉ khi cửa sổ đang ẩn/thu nhỏ; còn mở thì toast trong app là đủ.
        if self.notifications && main_window_in_background() {
            tray::notify(title, body);
        }
    }

    fn toast_action(
        &mut self,
        kind: ToastKind,
        title: impl Into<String>,
        body: impl Into<String>,
        action: Option<(&'static str, Message)>,
    ) {
        self.toast_seq = self.toast_seq.wrapping_add(1);
        self.toasts.push(Toast {
            id: self.toast_seq,
            kind,
            title: title.into(),
            body: body.into(),
            born: Instant::now(),
            action,
        });
        if self.toasts.len() > 4 {
            let excess = self.toasts.len() - 4;
            self.toasts.drain(0..excess);
        }
    }

    fn toast(&mut self, kind: ToastKind, title: impl Into<String>, body: impl Into<String>) {
        self.toast_action(kind, title, body, None);
    }

    fn open_palette(&mut self) {
        self.palette_open = true;
        self.palette_query.clear();
        self.palette_index = 0;
        // Focus ngay khi widget vừa được dựng; thêm nhịp retry sau ~60ms cho chắc.
        self.palette_focus_due = Some(Instant::now() + Duration::from_millis(60));
    }

    fn close_palette(&mut self) {
        self.palette_open = false;
        self.palette_query.clear();
        self.palette_index = 0;
        self.palette_focus_due = None;
    }

    fn palette_move(&mut self, delta: i32) {
        let len = palette_filter(&self.palette_query).len();
        if len == 0 {
            self.palette_index = 0;
        } else {
            let cur = self.palette_index.min(len - 1) as i32;
            self.palette_index = (cur + delta).rem_euclid(len as i32) as usize;
        }
    }

    fn run_command(&mut self, id: &'static str) {
        match id {
            "tab0" => {
                let _ = self.update(Message::Tab(0));
            }
            "tab1" => {
                let _ = self.update(Message::Tab(1));
            }
            "tab2" => {
                let _ = self.update(Message::Tab(2));
            }
            "tab3" => {
                let _ = self.update(Message::Tab(3));
            }
            "tab4" => {
                let _ = self.update(Message::Tab(4));
            }
            "theme" => {
                let _ = self.update(Message::ToggleTheme);
            }
            "sidebar" => {
                let _ = self.update(Message::SidebarToggle);
            }
            "settings" => {
                let _ = self.update(Message::ToggleSettingsPanel);
            }
            "check_update" => {
                let _ = self.update(Message::CheckUpdate);
            }
            "save_log" => {
                let _ = self.update(Message::SaveLog);
            }
            "hide" => {
                let _ = self.update(Message::HideToTray);
            }
            "refresh_restore" => {
                let _ = self.update(Message::RefreshRestorePoints);
            }
            "reload_backend" => {
                if self.start_backend("ping", json!({})) {
                    self.progress = 0.0;
                    self.detail = "Đang kiểm tra backend…".into();
                    self.toast(ToastKind::Info, "Backend", "Đang kiểm tra kết nối Python…");
                } else {
                    self.toast(ToastKind::Warn, "Backend", "Đang có tác vụ chạy — thử lại sau.");
                }
            }
            "start_download" => {
                let _ = self.update(Message::StartDownload);
            }
            "open_downloads" => {
                let _ = self.update(Message::OpenDownloads);
            }
            "vnu_login" => {
                let _ = self.update(Message::VnuLogin);
            }
            "vnu_open" => {
                let _ = self.update(Message::VnuOpen);
            }
            "apply_tweaks" => {
                let _ = self.update(Message::ApplyTweaks);
            }
            "undo_tweaks" => {
                let _ = self.update(Message::UndoTweaks);
            }
            "refresh_status" => {
                self.refresh_both = true;
                let _ = self.update(Message::RefreshStatus);
            }
            "confirm_yes" => {
                let _ = self.update(Message::ConfirmYes);
            }
            "confirm_no" => {
                let _ = self.update(Message::ConfirmNo);
            }
            "force_quit" => {
                self.save_settings();
                kill_backend_tree();
                std::process::exit(0);
            }
            "close" => self.close_palette(),
            _ => {}
        }
    }

    fn add_history(&mut self, status: &str, job: &DlJob, file: Option<String>) {
        let (h, mi) = time_hm();
        self.download_history.insert(
            0,
            HistoryItem {
                label: job.label.clone(),
                status: status.to_string(),
                time: format!("{h:02}:{mi:02}"),
                job: Some(job.clone()),
                file,
            },
        );
        self.download_history.truncate(30);
        self.save_history();
    }

    fn save_history(&self) {
        let arr: Vec<Value> = self
            .download_history
            .iter()
            .map(|it| {
                json!({
                    "label": it.label, "status": it.status,
                    "time": it.time, "job": it.job.as_ref().map(|j| j.to_json()),
                    "file": it.file
                })
            })
            .collect();
        if let Ok(text) = serde_json::to_string_pretty(&Value::Array(arr)) {
            let _ = write_text_atomic(&history_path(), &text);
        }
    }

    fn start_update_check(&mut self, manual: bool) -> bool {
        if self.busy {
            return false;
        }
        if !manual && self.update_latest.is_some() {
            return false;
        }
        if self.start_backend("check_update_info", json!({})) {
            self.check_update_manual = manual;
            if manual {
                self.progress = 0.0;
                self.detail = "Đang kiểm tra cập nhật…".into();
                self.push_log("▶ Kiểm tra cập nhật…");
            }
            true
        } else {
            false
        }
    }

    fn save_log_export(&mut self) -> bool {
        let dir = app_source_dir().join("Toolbox Downloads");
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join(format!("toolbox-log-{}.txt", timestamp_compact()));
        let mut content = format!("Toolbox v{} — log {}\n\n", APP_VERSION, timestamp());
        for line in self.log.iter().rev() {
            content.push_str(line);
            content.push('\n');
        }
        match std::fs::write(&path, content) {
            Ok(_) => {
                self.push_log(format!("✓ Đã lưu log: {}", path.display()));
                true
            }
            Err(e) => {
                self.push_log(format!("❌ Không lưu được log: {e}"));
                false
            }
        }
    }

    fn is_probable_url(value: &str) -> bool {
        let u = value.trim();
        if u.len() < 10 || u.chars().any(char::is_whitespace) {
            return false;
        }
        // So prefix theo byte ASCII trực tiếp trên u (không suy index từ
        // to_lowercase vì Unicode như KELVIN SIGN U+212A làm đổi độ dài → panic).
        let bytes = u.as_bytes();
        let rest = if bytes
            .get(..8)
            .is_some_and(|p| p.eq_ignore_ascii_case(b"https://"))
        {
            &u[8..]
        } else if bytes
            .get(..7)
            .is_some_and(|p| p.eq_ignore_ascii_case(b"http://"))
        {
            &u[7..]
        } else {
            return false;
        };
        let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
        if authority.is_empty() || authority.contains('@') {
            return false;
        }
        let (host, port) = match authority.rsplit_once(':') {
            Some((h, p)) => (h, Some(p)),
            None => (authority, None),
        };
        if let Some(p) = port {
            if p.is_empty() || !p.chars().all(|c| c.is_ascii_digit()) {
                return false;
            }
        }
        if host.len() < 3
            || !host.contains('.')
            || host.starts_with('.')
            || host.ends_with('.')
            || host.contains("..")
        {
            return false;
        }
        host.chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '.')
            && !host.split('.').any(|label| label.is_empty() || label.starts_with('-') || label.ends_with('-'))
    }

    fn on_url_changed(&mut self, value: String) {
        if value == self.url {
            return;
        }
        self.url = value;
        self.probe_title.clear();
        self.video_choices.clear();
        self.video_quality = 0;
        if Self::is_probable_url(&self.url) {
            self.probe_due = Some(Instant::now() + Duration::from_millis(700));
        } else {
            self.probe_due = None;
        }
    }

    fn start_probe_now(&mut self) {
        let url = self.url.trim().to_string();
        if url.is_empty() {
            self.push_log("⚠ Hãy dán link trước khi phân tích.");
            return;
        }
        if !Self::is_probable_url(&url) {
            self.probe_due = None;
            self.push_log("⚠ Link không hợp lệ — cần URL http/https có tên miền.");
            return;
        }
        // Xoá hẹn giờ probe tự động để không probe trùng 2 lần (Enter/chip + debounce).
        self.probe_due = None;
        if self.busy {
            if self.probe_inflight_url.as_deref() != Some(url.as_str()) {
                self.probe_due = Some(Instant::now() + Duration::from_millis(250));
            }
            return;
        }
        if self.start_backend("probe", json!({"url": url})) {
            self.probe_inflight_url = Some(url);
            self.progress = 0.0;
            self.detail = "Đang phân tích link…".into();
            self.push_log("▶ Đang phân tích link…");
        }
    }

    // Dựng job từ 1 URL với tùy chọn hiện tại; chất lượng đã probe chỉ áp cho URL đang nhập.
    fn job_from_url(&mut self, url: &str) -> DlJob {
        self.job_seq = self.job_seq.saturating_add(1);
        let id = self.job_seq;
        let url = url.trim().to_string();
        let (fmt, qual, format_id, label): (String, String, Option<String>, String) =
            if self.mode == 0 {
                (
                    AUDIO_VALUES[self.audio_format].to_string(),
                    VIDEO_VALUES[0].to_string(),
                    None,
                    AUDIO_LABELS[self.audio_format].to_string(),
                )
            } else if url == self.url.trim() {
                if let Some((lab, fid)) = self.video_choices.get(self.video_quality) {
                    (
                        AUDIO_VALUES[0].to_string(),
                        lab.clone(),
                        if fid.is_empty() { None } else { Some(fid.clone()) },
                        lab.clone(),
                    )
                } else {
                    let idx = self.video_quality.min(VIDEO_LABELS.len() - 1);
                    (
                        AUDIO_VALUES[0].to_string(),
                        VIDEO_VALUES[idx].to_string(),
                        None,
                        VIDEO_LABELS[idx].to_string(),
                    )
                }
            } else {
                let idx = self.video_quality.min(VIDEO_LABELS.len() - 1);
                (
                    AUDIO_VALUES[0].to_string(),
                    VIDEO_VALUES[idx].to_string(),
                    None,
                    VIDEO_LABELS[idx].to_string(),
                )
            };
        DlJob {
            id,
            url,
            mode: if self.mode == 0 { "1" } else { "2" }.into(),
            fmt,
            qual,
            format_id,
            label,
            playlist: self.dl_playlist,
            cookies: self.dl_cookies,
            sponsorblock: self.dl_sponsorblock,
            subs_chapters: self.dl_subs,
            pot: self.dl_pot,
            sub_langs: self.sub_langs.trim().to_string(),
        }
    }

    fn build_dl_job(&mut self) -> Result<DlJob, String> {
        let url = self.url.trim().to_string();
        if url.is_empty() {
            return Err("⚠ Hãy dán link trước khi tải.".into());
        }
        if !Self::is_probable_url(&url) {
            return Err("⚠ Link không hợp lệ — cần URL http/https có tên miền.".into());
        }
        Ok(self.job_from_url(&url))
    }

    fn start_dl_job_now(&mut self, job: &DlJob) -> bool {
        let args = json!({
            "url": job.url, "mode": job.mode, "fmt": job.fmt, "qual": job.qual,
            "format_id": job.format_id, "playlist": job.playlist,
            "cookies": job.cookies, "sponsorblock": job.sponsorblock,
            "subs_chapters": job.subs_chapters, "pot": job.pot,
            "sub_langs": job.sub_langs
        });
        if self.start_backend("download_start", args) {
            self.probe_due = None;
            self.download_paused = false;
            self.cancelling_download = false;
            self.download_done_ok = false;
            self.retry_due = None;
            self.retry_job = None;
            self.last_error = None;
            self.current_job_error_detail = None;
            self.current_job = Some(job.clone());
            self.current_job_started = Some(SystemTime::now());
            self.progress = 0.0;
            self.detail = "Đang chuẩn bị tải…".into();
            self.push_log(format!("▶ Bắt đầu tải: {} · {}", job.url, job.label));
            true
        } else {
            false
        }
    }

    // Thả file .txt chứa danh sách link → thêm lần lượt vào hàng đợi.
    fn handle_dropped_file(&mut self, path: std::path::PathBuf) {
        let ext = path
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("")
            .to_lowercase();
        if !matches!(ext.as_str(), "txt" | "list" | "urls" | "text") {
            self.push_log("⚠ Chỉ hỗ trợ thả file .txt chứa danh sách link.");
            self.toast(
                ToastKind::Warn,
                "Thả file",
                "Chỉ hỗ trợ file .txt chứa danh sách link.",
            );
            return;
        }
        const MAX_DROP_BYTES: u64 = 2 * 1024 * 1024;
        match std::fs::metadata(&path) {
            Ok(meta) if meta.len() <= MAX_DROP_BYTES => {}
            Ok(_) => {
                self.push_log("⚠ File đã thả quá lớn (> 2 MB).");
                self.toast(
                    ToastKind::Warn,
                    "Thả file",
                    "File quá lớn (tối đa 2 MB danh sách link).",
                );
                return;
            }
            Err(e) => {
                self.push_log(format!("❌ Không đọc được thông tin file đã thả: {e}"));
                self.toast(ToastKind::Error, "Thả file", format!("Không đọc được file: {e}"));
                return;
            }
        }
        let text = match std::fs::read(&path) {
            Ok(bytes) => decode_text_file(&bytes),
            Err(e) => {
                self.push_log(format!("❌ Không đọc được file đã thả: {e}"));
                self.toast(ToastKind::Error, "Thả file", format!("Không đọc được file: {e}"));
                return;
            }
        };
        let urls = extract_urls_from_text(&text);
        if urls.is_empty() {
            self.push_log("⚠ File đã thả không có link hợp lệ.");
            self.toast(
                ToastKind::Warn,
                "Thả file",
                "File không chứa link hợp lệ (mỗi dòng 1 URL).",
            );
            return;
        }
        let added = urls.len();
        let mut queued: Vec<DlJob> = Vec::new();
        for (idx, u) in urls.into_iter().enumerate() {
            let job = self.job_from_url(&u);
            let can_start = idx == 0
                && !self.busy
                && self.download_queue.is_empty()
                && self.retry_due.is_none();
            if can_start && self.start_dl_job_now(&job) {
                continue;
            }
            queued.push(job);
        }
        if !queued.is_empty() {
            for j in queued {
                self.download_queue.push_back(j);
            }
            self.save_queue();
        }
        let name = path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("file.txt")
            .to_string();
        self.push_log(format!("• Đã thêm {added} link từ file {name}."));
        self.toast(
            ToastKind::Success,
            "Đã thêm link",
            format!("{added} link từ file {name}."),
        );
    }

    fn retry_download_job(&mut self, mut job: DlJob) {
        self.job_seq = self.job_seq.saturating_add(1);
        job.id = self.job_seq;
        // Bấm Thử lại khi đang đếm ngược = chạy ngay (huỷ hẹn giờ) để RetryTick
        // không chạy thêm lần nữa gây tải trùng.
        if self.retry_due.is_some() {
            self.retry_due = None;
            self.retry_job = None;
            self.retry_attempt = 0;
        }
        if self.busy {
            self.download_queue.push_front(job.clone());
            self.save_queue();
            self.push_log(format!("↻ Đã xếp lại vào đầu hàng đợi: {}", job.url));
            self.toast(
                ToastKind::Info,
                "Thử lại",
                "Đã xếp vào đầu hàng đợi — sẽ chạy khi tới lượt.",
            );
        } else {
            self.retry_attempt = 0;
            self.retry_due = None;
            self.retry_job = None;
            self.last_error = None;
            self.push_log(format!("↻ Thử lại: {}", job.url));
            self.start_dl_job_now(&job);
        }
    }

    // Xử lý lỗi tải dùng chung cho done ok=false và khi bridge Python chết giữa lúc tải.
    fn handle_download_failure(&mut self, err: &str, detail: Option<String>) {
        // Tải lỗi/huỷ giữa chừng không được để thanh tiến trình kẹt ở % cũ.
        self.progress = 0.0;
        let detail = detail.or_else(|| self.current_job_error_detail.take());
        let classify_src = detail.as_deref().unwrap_or(err);
        let friendly = friendly_download_error(classify_src);
        self.push_log(format!("❌ Tải thất bại: {friendly}"));
        let Some(job) = self.current_job.clone() else {
            return;
        };
        if self.retry_attempt < MAX_DOWNLOAD_RETRIES && is_transient_download_error(classify_src) {
            self.retry_attempt += 1;
            let delay_ms = 1500u64 << (self.retry_attempt - 1);
            let secs = delay_ms as f32 / 1000.0;
            self.retry_due = Some(Instant::now() + Duration::from_millis(delay_ms));
            self.retry_job = Some(job);
            self.detail = format!(
                "{friendly} · thử lại sau {secs:.1}s ({}/{})",
                self.retry_attempt, MAX_DOWNLOAD_RETRIES
            );
            self.push_log(format!(
                "↻ Lỗi tạm thời — sẽ tự thử lại sau {secs:.1}s ({}/{}).",
                self.retry_attempt, MAX_DOWNLOAD_RETRIES
            ));
            self.toast(
                ToastKind::Warn,
                format!(
                    "Tải lỗi — sẽ thử lại ({}/{})",
                    self.retry_attempt, MAX_DOWNLOAD_RETRIES
                ),
                friendly,
            );
        } else {
            self.retry_attempt = 0;
            self.retry_due = None;
            self.retry_job = None;
            self.add_history("error", &job, None);
            self.notify("Toolbox", &format!("Tải lỗi: {}", job.label));
            self.last_error = Some((friendly.clone(), Some(job.clone())));
            self.detail = friendly.clone();
            self.toast_action(
                ToastKind::Error,
                "Tải thất bại",
                friendly,
                Some(("Thử lại", Message::RetryJob(job))),
            );
        }
    }

    fn start_activate(&mut self, kind: &'static str) {
        let label = match kind {
            "win" => "Windows (HWID)",
            "office" => "Office (Ohook)",
            _ => "Windows + Office",
        };
        if self.start_backend("activate", json!({"kind": kind})) {
            self.progress = 0.0;
            self.detail = format!("Đang kích hoạt {label}…");
            self.push_log(format!("▶ Kích hoạt {label} qua MAS…"));
        }
    }

    fn start_backend(&mut self, cmd: &'static str, args: Value) -> bool {
        if self.busy {
            self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
            return false;
        }
        let Some(tx) = self.cmd_tx.as_ref() else {
            self.push_log("❌ Bridge Python chưa sẵn sàng.");
            return false;
        };
        self.confirm_action = None;
        self.confirm_seq = None;
        self.download_done_ok = false;
        self.req_seq = self.req_seq.wrapping_add(1);
        self.active_id = self.req_seq;
        let req = json!({"id": self.active_id, "cmd": cmd, "args": args}).to_string();
        self.busy = true;
        self.busy_since = Some(Instant::now());
        self.watchdog_tries = 0;
        self.pending = Some(cmd);
        if tx.send(req).is_err() {
            self.busy = false;
            self.busy_since = None;
            self.pending = None;
            APP_BUSY.store(false, Ordering::Relaxed);
            self.push_log("❌ Không gửi được lệnh tới bridge Python.");
            return false;
        }
        APP_BUSY.store(true, Ordering::Relaxed);
        true
    }

    fn handle_json(&mut self, line: &str) {
        let v: Value = match serde_json::from_str(line) {
            Ok(v) => v,
            Err(_) => {
                self.push_log(line.to_string());
                return;
            }
        };
        // Có dữ liệu JSON hợp lệ từ bridge = backend đang sống; làm mới watchdog
        // theo inactivity để tác vụ dài có progress không bị giết oan.
        self.backend_ok = true;
        if self.busy {
            self.busy_since = Some(Instant::now());
        }
        if v.get("event").is_some() {
            self.handle_stream(&v);
        } else {
            self.handle_bridge(&v, line);
        }
    }

    fn handle_stream(&mut self, v: &Value) {
        let event = v["event"].as_str().unwrap_or("");
        match event {
            "progress" => {
                if let Some(p) = v["pct"].as_f64() {
                    self.progress = (p as f32).clamp(0.0, 100.0);
                }
                let label = v["label"].as_str().unwrap_or("").trim();
                if !label.is_empty() {
                    self.detail = format!("Đang tải: {label}");
                } else {
                    let speed = v["speed"].as_str().unwrap_or("").trim();
                    let eta = v["eta"].as_str().unwrap_or("").trim();
                    let speed_ok = !is_placeholder_progress_meta(speed);
                    let eta_ok = !is_placeholder_progress_meta(eta);
                    if speed_ok || eta_ok {
                        let mut parts = Vec::new();
                        if speed_ok {
                            parts.push(speed.to_string());
                        }
                        if eta_ok {
                            parts.push(format!("còn {eta}"));
                        }
                        self.detail = parts.join(" · ");
                    }
                }
            }
            "line" => {
                if let Some(t) = v["text"].as_str() {
                    let trimmed = t.trim();
                    if !trimmed.is_empty() {
                        // Ghi lại dòng ERROR thật của job tải hiện tại (không lẫn log job cũ)
                        // để báo nguyên nhân thân thiện khi yt-dlp chỉ trả "mã thoát 1".
                        if self.pending == Some("download_start")
                            && self.current_job_error_detail.is_none()
                        {
                            let low = trimmed.to_lowercase();
                            if trimmed.contains("ERROR:")
                                || low.contains("failed to resolve")
                                || low.contains("http error")
                                || low.contains("unable to download")
                                || low.contains("timed out")
                            {
                                self.current_job_error_detail =
                                    Some(trimmed.chars().take(300).collect());
                            }
                        }
                        self.push_log(trimmed.to_string());
                    }
                }
            }
            "report" => {
                if let Some(t) = v["text"].as_str() {
                    self.vnu_report = t.to_string();
                }
            }
            "done" => {
                let ok = v["ok"].as_bool().unwrap_or(false);
                let pending = self.pending;
                if ok {
                    // Hoàn tất thắng yêu cầu huỷ đang chờ → tránh ghi 2 history/toast mâu thuẫn.
                    if pending == Some("download_start") {
                        self.download_done_ok = true;
                    }
                    self.cancelling_download = false;
                }
                if pending == Some("app_update") {
                    if ok {
                        let updated = v["updated"].as_bool().unwrap_or(false);
                        let latest: String = v["latest"]
                            .as_str()
                            .unwrap_or("?")
                            .chars()
                            .take(24)
                            .collect();
                        if updated {
                            let script_sha = v["script_sha256"]
                                .as_str()
                                .map(str::trim)
                                .unwrap_or("");
                            let script_opt = v["script"]
                                .as_str()
                                .map(str::trim)
                                .filter(|s| valid_update_script(s, script_sha));
                            if let Some(script) = script_opt {
                                self.progress = 100.0;
                                self.pending_update_script = Some(script.to_string());
                                self.pending_update_sha = Some(script_sha.to_string());
                                self.push_log(format!(
                                    "✓ Đã tải bản cập nhật v{latest} — đang khởi động lại..."
                                ));
                                self.detail = "Đang cài bản cập nhật...".into();
                                self.toast(
                                    ToastKind::Success,
                                    "Cập nhật",
                                    format!("Đã tải v{latest} — đang khởi động lại…"),
                                );
                            } else {
                                // Backend báo updated nhưng script thiếu/không nằm trong
                                // %TEMP%\ToolboxUpdate → không giả vờ restart.
                                self.progress = 0.0;
                                self.push_log(
                                    "❌ Cập nhật thiếu script khởi động lại hợp lệ — thử lại.",
                                );
                                self.detail = "Cập nhật thiếu script — thử lại.".into();
                                self.show_update_notes = true;
                                self.toast(
                                    ToastKind::Error,
                                    "Cập nhật thất bại",
                                    "Thiếu script khởi động lại hợp lệ.",
                                );
                            }
                        } else {
                            // Đã là mới nhất → xoá trạng thái "có bản mới" cũ để lần sau
                            // CheckUpdate hỏi lại backend thay vì mở ghi chú cũ.
                            self.update_latest = None;
                            self.update_notes.clear();
                            self.show_update_notes = false;
                            self.push_log(format!("✓ Đã là bản mới nhất (v{latest})."));
                            self.detail = "Đã là bản mới nhất.".into();
                            self.toast(
                                ToastKind::Success,
                                "Cập nhật",
                                format!("Đã là bản mới nhất (v{latest})."),
                            );
                        }
                    } else {
                        let err = v["error"].as_str().unwrap_or("thất bại");
                        self.push_log(format!("❌ Cập nhật thất bại: {err}"));
                        self.detail = "Cập nhật thất bại.".into();
                        if self.update_latest.is_some() {
                            self.show_update_notes = true;
                        }
                        self.toast(ToastKind::Error, "Cập nhật thất bại", err.to_string());
                    }
                } else if ok {
                    self.progress = 100.0;
                    let msg = match pending {
                        Some("download_start") => "✓ Tải xong.".to_string(),
                        Some("app_download") => {
                            let n = v["ok_count"].as_u64().unwrap_or(0);
                            format!("✓ Đã tải xong {n} ứng dụng.")
                        }
                        Some("office_download") => {
                            let path = v["path"].as_str().unwrap_or("");
                            if path.is_empty() {
                                "✓ Đã tải bộ cài Office.".to_string()
                            } else {
                                format!("✓ Đã tải bộ cài Office: {path}")
                            }
                        }
                        Some("activate") => {
                            "✓ Kích hoạt xong — bấm Kiểm tra lại để xem trạng thái.".to_string()
                        }
                        Some("vnu_login") => "✓ Đăng nhập VNU thành công.".to_string(),
                        Some("vnu_import_table") => "✓ Đã đọc bảng lớp.".to_string(),
                        Some("efi_scan") => "✓ Quét phân vùng xong.".to_string(),
                        Some("efi_hide") => "✓ Đã ẩn phân vùng EFI/Recovery.".to_string(),
                        Some("wu_clean") => "✓ Dọn cache Windows Update xong.".to_string(),
                        Some("tweak_action") => "✓ Đã chạy xong tác vụ.".to_string(),
                        Some("restore_point") => "✓ Đã tạo Restore Point.".to_string(),
                        Some("restore_point_apply") => {
                            "✓ Đã gửi yêu cầu khôi phục — máy sẽ khởi động lại.".to_string()
                        }
                        _ => "✓ Hoàn tất.".to_string(),
                    };
                    self.push_log(msg.clone());
                    self.detail = "Hoàn tất.".into();
                    if pending == Some("restore_point") {
                        // Danh sách điểm khôi phục đã cũ → lần sau mở tab 3 sẽ tải lại.
                        self.restore_loaded = false;
                    }
                    if pending == Some("vnu_login") {
                        // Không giữ mật khẩu trong RAM sau khi đăng nhập xong.
                        wipe_secret(&mut self.vnu_pw);
                    }
                    if pending == Some("download_start") {
                        self.retry_attempt = 0;
                        self.retry_due = None;
                        self.retry_job = None;
                        self.last_error = None;
                        self.current_job_error_detail = None;
                        let file = v["file"].as_str().unwrap_or("").trim().to_string();
                        let folder = v["folder"].as_str().unwrap_or("").trim().to_string();
                        if let Some(job) = self.current_job.clone() {
                            self.add_history(
                                "ok",
                                &job,
                                if file.is_empty() { None } else { Some(file.clone()) },
                            );
                            self.notify("Toolbox", &format!("Tải xong: {}", job.label));
                            let fname = std::path::Path::new(&file)
                                .file_name()
                                .and_then(|n| n.to_str())
                                .unwrap_or("")
                                .to_string();
                            let body = if fname.is_empty() {
                                format!("Tải xong: {}", job.label)
                            } else {
                                format!("{} · {}", job.label, fname)
                            };
                            let act = if !folder.is_empty() {
                                Message::OpenPath(folder.clone())
                            } else {
                                Message::OpenDownloads
                            };
                            self.toast_action(
                                ToastKind::Success,
                                "Tải xong",
                                body,
                                Some(("Mở thư mục", act)),
                            );
                        }
                    } else if pending == Some("app_download") {
                        self.toast_action(
                            ToastKind::Success,
                            "Hoàn tất",
                            msg.trim_start_matches("✓ ").to_string(),
                            Some(("Mở thư mục", Message::OpenAppsDir)),
                        );
                    } else if matches!(pending, Some("office_download") | Some("activate")) {
                        self.toast(
                            ToastKind::Success,
                            "Hoàn tất",
                            msg.trim_start_matches("✓ ").to_string(),
                        );
                    }
                } else {
                    let err = v["error"].as_str().unwrap_or("thất bại");
                    if pending == Some("download_start") {
                        if self.cancelling_download {
                            self.retry_attempt = 0;
                            self.retry_due = None;
                            self.retry_job = None;
                            self.last_error = None;
                            self.current_job_error_detail = None;
                            // Log "■ Đã hủy tải." do worker_done ghi 1 lần (tránh trùng).
                            self.detail = "Đã hủy tải.".into();
                            self.toast(ToastKind::Info, "Đã hủy tải", "Đã dừng và dọn file tạm.");
                        } else {
                            let detail = self.current_job_error_detail.take();
                            self.handle_download_failure(err, detail);
                        }
                    } else {
                        let msg = match pending {
                            Some("app_download") => format!("❌ Tải ứng dụng lỗi: {err}"),
                            Some("activate") => format!("❌ Kích hoạt thất bại: {err}"),
                            Some("office_download") => format!("❌ Tải Office thất bại: {err}"),
                            Some("vnu_login") => format!("❌ Đăng nhập thất bại: {err}"),
                            Some("vnu_import_table") => {
                                format!("❌ Đọc bảng lớp thất bại: {err}")
                            }
                            Some("restore_point") => {
                                format!("❌ Tạo Restore Point lỗi: {err}")
                            }
                            Some("restore_point_apply") => {
                                format!("❌ Khôi phục hệ thống lỗi: {err}")
                            }
                            _ => format!("❌ Lỗi: {err}"),
                        };
                        self.push_log(msg);
                        self.progress = 0.0;
                        self.detail = "Có lỗi — xem nhật ký.".into();
                        if matches!(
                            pending,
                            Some("app_download")
                                | Some("office_download")
                                | Some("activate")
                                | Some("restore_point")
                                | Some("restore_point_apply")
                                | Some("vnu_login")
                                | Some("vnu_import_table")
                        ) {
                            let short: String = err.chars().take(120).collect();
                            self.toast(ToastKind::Error, "Có lỗi", short);
                        }
                    }
                }
            }
            _ => {}
        }
    }

    fn handle_bridge(&mut self, v: &Value, raw: &str) {
        let data = &v["data"];
        let pending = self.pending;
        if v["ok"].as_bool() == Some(false) {
            let err = v["error"].as_str().unwrap_or(raw).to_string();
            self.progress = 0.0;
            self.check_update_manual = false;
            if pending != Some("restore_points") {
                self.detail = "Có lỗi — xem nhật ký.".into();
            }
            if pending == Some("restore_points") {
                // Giữ restore_loaded=true để on_tick KHÔNG tự gọi lại vô hạn khi lỗi
                // (vd thiếu quyền Admin); người dùng bấm Tải lại hoặc mở lại tab để thử.
                self.restore_loaded = true;
                self.restore_points.clear();
                self.restore_selected = None;
                self.restore_error = err;
                self.detail = "Không tải được điểm khôi phục.".into();
                self.push_log(format!("⚠ {}", self.restore_error.clone()));
                return;
            }
            if pending == Some("probe") {
                self.probe_inflight_url = None;
            }
            self.push_log(format!("❌ {err}"));
            if pending == Some("ping") {
                self.boot_ready = true;
            }
            let short: String = err.chars().take(140).collect();
            self.toast(ToastKind::Error, "Lỗi tác vụ", short);
            return;
        }
        match pending {
            Some("ping") => {
                let ver = data["version"].as_str().unwrap_or("?").to_string();
                self.backend_version = format!("Python {ver}");
                self.backend_ok = true;
                self.boot_ready = true;
                self.progress = 0.0;
                self.detail = "Backend sẵn sàng.".into();
                self.is_admin = data["admin"].as_bool().unwrap_or(false);
                self.push_log(format!(
                    "✓ Kết nối backend Python {ver} ({})",
                    if self.is_admin { "Admin" } else { "quyền thường" }
                ));
                self.toast(
                    ToastKind::Success,
                    "Backend sẵn sàng",
                    format!(
                        "Python {ver} · {}",
                        if self.is_admin {
                            "quyền Admin"
                        } else {
                            "quyền thường"
                        }
                    ),
                );
            }
            Some("windows_status") => {
                self.win_known = true;
                let checked = data["checked"].as_bool().unwrap_or(false);
                let activated = data["activated"].as_bool().unwrap_or(false);
                self.win_ok = activated;
                self.win_text = if !checked {
                    "Không kiểm tra được".into()
                } else if activated {
                    "Đã kích hoạt".into()
                } else {
                    "Chưa kích hoạt".into()
                };
                self.progress = 0.0;
                self.detail = "Đã kiểm tra bản quyền Windows.".into();
            }
            Some("office_status") => {
                let installed = data["installed"].as_bool().unwrap_or(false);
                let checked = data["checked"].as_bool().unwrap_or(false);
                let activated = data["activated"].as_bool().unwrap_or(false);
                if !installed {
                    self.off_ok = Some(false);
                    self.off_text = "Chưa cài Office".into();
                    self.off_detail = String::new();
                } else if activated {
                    self.off_ok = Some(true);
                    let method = data["activation_method"].as_str().unwrap_or("");
                    let lic = data["license_name"].as_str().unwrap_or("").trim();
                    if method == "ohook" || data["ohook"].as_bool().unwrap_or(false) {
                        self.off_text = "Đã kích hoạt (Ohook)".into();
                        self.off_detail = if lic.is_empty() {
                            "Ohook — bỏ qua hạn grace expired của OSPP".into()
                        } else {
                            format!("{lic} · Ohook")
                        };
                        self.push_log(
                            "✓ Office đã kích hoạt bằng Ohook (OSPP vẫn có thể báo grace expired — bình thường).",
                        );
                    } else {
                        self.off_text = "Đã kích hoạt".into();
                        self.off_detail = lic.to_string();
                        self.push_log("✓ Office đã kích hoạt.");
                    }
                } else if checked {
                    self.off_ok = Some(false);
                    self.off_text = "Chưa kích hoạt".into();
                    let status = data["license_status"].as_str().unwrap_or("?");
                    let code = data["error_code"].as_str().unwrap_or("?");
                    let desc = data["error_description"].as_str().unwrap_or("");
                    self.off_detail = format!("{status} · {code} · {desc}");
                    self.push_log(format!("Office: {status} · {code} — {desc}"));
                } else {
                    self.off_ok = None;
                    self.off_text = "Đã cài Office (không đọc được license)".into();
                    self.off_detail = data["error"].as_str().unwrap_or("").to_string();
                }
                self.progress = 0.0;
                self.detail = "Đã kiểm tra trạng thái Office.".into();
            }
            Some("run_tweaks") | Some("undo_tweaks") => {
                let is_undo = pending == Some("undo_tweaks");
                if let Some(rp) = data.get("restore_point") {
                    let msg = rp["message"].as_str().unwrap_or("").trim();
                    if !msg.is_empty() {
                        let ok = rp["ok"].as_bool().unwrap_or(false);
                        self.push_log(format!("{} {msg}", if ok { "✓" } else { "⚠" }));
                    }
                }
                if let Some(rp) = data.get("restore_point") {
                    if rp["ok"].as_bool().unwrap_or(false)
                        && pending == Some("run_tweaks")
                        && self.restore_point
                    {
                        self.restore_loaded = false;
                        self.restore_error.clear();
                    }
                }
                if let Some(err) = data["error"].as_str() {
                    if !err.trim().is_empty() {
                        self.push_log(format!("⚠ {err}"));
                        if is_undo {
                            self.detail = "Không có snapshot để hoàn tác.".into();
                            return;
                        }
                    }
                }
                let mut ok_n = 0usize;
                let mut fail_n = 0usize;
                let results = data["results"].as_array();
                if let Some(results) = results {
                    for r in results {
                        let id = r["id"].as_str().unwrap_or("?");
                        let ok = r["ok"].as_bool().unwrap_or(false);
                        let name = TWEAKS
                            .iter()
                            .find(|t| t.0 == id)
                            .map(|t| t.1)
                            .unwrap_or(id);
                        if ok {
                            ok_n += 1;
                            self.push_log(format!(
                                "{} {name}",
                                if is_undo { "↩ Đã hoàn tác:" } else { "✓ Đã áp dụng:" }
                            ));
                        } else {
                            fail_n += 1;
                            let extra = r["error"].as_str().unwrap_or("");
                            self.push_log(format!(
                                "❌ {} {name} {extra}",
                                if is_undo { "Hoàn tác lỗi:" } else { "Áp dụng lỗi:" }
                            ));
                        }
                    }
                    self.push_log(format!(
                        "{}: {ok_n} thành công, {fail_n} lỗi{}",
                        if is_undo { "Hoàn tác tweak" } else { "Áp dụng tweak" },
                        if self.is_admin { "" } else { " — cần chạy app bằng quyền Admin" }
                    ));
                    if fail_n == 0 {
                        self.toast(
                            ToastKind::Success,
                            if is_undo { "Hoàn tác tweak" } else { "Tối ưu an toàn" },
                            format!(
                                "{ok_n} mục thành công{}.",
                                if self.is_admin { "" } else { " (thiếu quyền Admin)" }
                            ),
                        );
                    } else {
                        self.toast(
                            ToastKind::Warn,
                            if is_undo { "Hoàn tác tweak" } else { "Tối ưu an toàn" },
                            format!("{ok_n} thành công, {fail_n} lỗi — xem nhật ký."),
                        );
                    }
                }
            }
            Some("probe") => {
                let sent = self.probe_inflight_url.take();
                let current = self.url.trim().to_string();
                if sent.as_deref() != Some(current.as_str()) {
                    self.push_log("• Link đã đổi — bỏ qua kết quả phân tích cũ.");
                } else if let Some(err) = data["error"].as_str() {
                    self.push_log(format!("❌ Phân tích link: {err}"));
                    self.detail = "Không phân tích được link.".into();
                } else {
                    let title = data["title"].as_str().unwrap_or("").trim().to_string();
                    let mut choices: Vec<(String, String)> = Vec::new();
                    if let Some(opts) = data["options"].as_array() {
                        for o in opts {
                            let label = o["label"].as_str().unwrap_or("").to_string();
                            let fid = o["format_id"].as_str().unwrap_or("").to_string();
                            if !label.is_empty() {
                                choices.push((label, fid));
                            }
                        }
                    }
                    self.video_choices = choices;
                    self.video_quality = 0;
                    if !title.is_empty() {
                        self.probe_title = title.clone();
                        self.push_log(format!(
                            "✓ Đã phân tích: {title} · {} chất lượng",
                            self.video_choices.len()
                        ));
                    } else {
                        self.probe_title.clear();
                        self.push_log(format!(
                            "✓ Đã phân tích link · {} chất lượng",
                            self.video_choices.len()
                        ));
                    }
                    self.detail = "Đã phân tích link.".into();
                }
            }
            Some("vnu_clear_session") => {
                if data["ok"].as_bool().unwrap_or(false) {
                    wipe_secret(&mut self.vnu_pw);
                    self.push_log("✓ Đã xoá phiên đăng nhập VNU.");
                } else {
                    self.push_log("⚠ Không xoá được phiên VNU.");
                }
            }
            Some("restore_points") => {
                self.restore_loaded = true;
                if let Some(err) = data["error"].as_str() {
                    let err = err.trim().to_string();
                    if !err.is_empty() {
                        // loaded=true + restore_error: không auto-retry loop; mở tab/Tải lại để thử.
                        self.progress = 0.0;
                        self.restore_error = err.clone();
                        self.restore_points.clear();
                        self.restore_selected = None;
                        self.push_log(format!("⚠ {err}"));
                        self.detail = "Không tải được điểm khôi phục.".into();
                    }
                } else {
                    let mut pts: Vec<RestorePointItem> = Vec::new();
                    if let Some(arr) = data["points"].as_array() {
                        for p in arr {
                            let seq = p["seq"].as_u64().unwrap_or(0) as u32;
                            if seq == 0 {
                                continue;
                            }
                            pts.push(RestorePointItem {
                                seq,
                                description: p["description"].as_str().unwrap_or("").to_string(),
                                time: p["time"].as_str().unwrap_or("").to_string(),
                            });
                        }
                    }
                    self.restore_error.clear();
                    if let Some(sel) = self.restore_selected {
                        if !pts.iter().any(|p| p.seq == sel) {
                            self.restore_selected = None;
                        }
                    }
                    self.push_log(format!("✓ Tìm thấy {} điểm khôi phục.", pts.len()));
                    self.detail = "Đã tải danh sách điểm khôi phục.".into();
                    self.restore_points = pts;
                }
            }
            Some("delete_restore_point") => {
                if data["ok"].as_bool() == Some(false) {
                    let err = data["error"].as_str().unwrap_or("thất bại");
                    self.push_log(format!("❌ Xoá điểm khôi phục thất bại: {err}"));
                    self.detail = "Không xoá được điểm khôi phục.".into();
                } else {
                    let msg = data["message"]
                        .as_str()
                        .unwrap_or("Đã xoá điểm khôi phục.");
                    self.push_log(format!("✓ {msg}"));
                    self.restore_selected = None;
                    self.restore_loaded = false;
                    self.detail = "Đã xoá điểm khôi phục.".into();
                }
            }
            Some("check_update_info") => {
                let manual = self.check_update_manual;
                self.check_update_manual = false;
                if let Some(err) = data["error"].as_str() {
                    if manual {
                        self.push_log(format!("❌ Kiểm tra cập nhật lỗi: {err}"));
                        self.detail = "Không kiểm tra được cập nhật.".into();
                        self.toast(ToastKind::Error, "Kiểm tra cập nhật lỗi", err.to_string());
                    }
                } else {
                    let info = &data["info"];
                    let available = info["available"].as_bool().unwrap_or(false);
                    let latest: String = info["latest"]
                        .as_str()
                        .unwrap_or("?")
                        .chars()
                        .take(24)
                        .collect();
                    let current: String = info["current"]
                        .as_str()
                        .unwrap_or("?")
                        .chars()
                        .take(24)
                        .collect();
                    let notes = info["notes"].as_str().unwrap_or("").trim().to_string();
                    if available {
                        self.update_latest = Some(latest.clone());
                        self.update_notes = notes;
                        self.show_update_notes = manual;
                        self.push_log(format!(
                            "⬆ Có bản mới v{latest} (đang dùng v{current})."
                        ));
                        self.detail = format!("Có bản mới v{latest} — bấm để xem ghi chú.");
                        self.notify("Toolbox", &format!("Có bản mới v{latest}"));
                        self.toast(
                            ToastKind::Info,
                            format!("Có bản mới v{latest}"),
                            "Bấm Kiểm tra cập nhật để xem ghi chú & cài đặt.",
                        );
                    } else {
                        self.update_latest = None;
                        self.update_notes.clear();
                        self.show_update_notes = false;
                        if manual {
                            self.push_log(format!("✓ Đã là bản mới nhất (v{current})."));
                            self.detail = "Đã là bản mới nhất.".into();
                            self.toast(
                                ToastKind::Success,
                                "Cập nhật",
                                format!("Đã là bản mới nhất (v{current})."),
                            );
                        }
                    }
                }
            }
            Some("open_path") | Some("vnu_open_url") => {
                if data["ok"].as_bool() == Some(false) {
                    let err = data["error"].as_str().unwrap_or("Không mở được.");
                    self.push_log(format!("❌ {err}"));
                    self.detail = "Không mở được.".into();
                    self.toast(ToastKind::Error, "Không mở được", err.to_string());
                }
            }
            _ => {
                if data["ok"].as_bool() == Some(true) {
                    self.push_log("✓ Xong.");
                }
            }
        }
    }

    fn on_tick(&mut self) {
        // Watchdog: bridge treo quá hạn cho lệnh hiện tại → kill cây Python, reset busy
        // để app không bị khoá vĩnh viễn (đóng/tray vẫn dùng được).
        if self.busy {
            if let (Some(since), Some(limit)) =
                (self.busy_since, pending_timeout_secs(self.pending))
            {
                if since.elapsed().as_secs() > limit {
                    let p = self.pending.unwrap_or("?");
                    self.push_log(format!(
                        "❌ Backend không phản hồi ({p} > {limit}s) — khởi động lại bridge."
                    ));
                    self.toast(
                        ToastKind::Error,
                        "Backend quá hạn",
                        "Đã dừng tiến trình treo và khởi động lại bridge.",
                    );
                    // Kill cây Python nhưng GIỮ busy/pending: worker sẽ gửi
                    // __bridge_fail__ cho đúng request này rồi worker_done mới reset,
                    // tránh race fail cũ rơi vào lệnh mới. Nếu taskkill thất bại 2 lần
                    // thì buộc reset UI để app không kẹt vĩnh viễn.
                    let killed = kill_backend_tree();
                    self.watchdog_tries = self.watchdog_tries.saturating_add(1);
                    self.progress = 0.0;
                    if !killed && self.watchdog_tries >= 2 {
                        // Bump active id để mọi response muộn của request cũ bị bỏ qua.
                        self.req_seq = self.req_seq.wrapping_add(1);
                        self.active_id = self.req_seq;
                        self.busy = false;
                        self.busy_since = None;
                        self.pending = None;
                        self.download_paused = false;
                        self.cancelling_download = false;
                        self.probe_inflight_url = None;
                        self.watchdog_tries = 0;
                        APP_BUSY.store(false, Ordering::Relaxed);
                        self.detail = "Backend treo — đã buộc dừng.".into();
                    } else {
                        self.busy_since = Some(Instant::now());
                        self.detail = "Backend quá hạn — đang khởi động lại bridge...".into();
                        if self.pending == Some("restore_points") {
                            self.restore_loaded = true;
                            self.restore_points.clear();
                            self.restore_selected = None;
                            self.restore_error =
                                "Backend quá hạn khi tải điểm khôi phục.".into();
                        }
                    }
                }
            }
        }
        let mut incoming = Vec::new();
        if let Some(rx) = &self.rx {
            while let Ok(line) = rx.try_recv() {
                incoming.push(line);
            }
        }
        let mut worker_done = false;
        let mut bridge_failed = false;
        for line in incoming {
            if line == "__DONE__" || line.starts_with("__DONE__:") {
                if let Some(id) = line
                    .strip_prefix("__DONE__:")
                    .and_then(|s| s.parse::<u64>().ok())
                {
                    if id != self.active_id {
                        continue;
                    }
                }
                worker_done = true;
                self.backend_ok = true;
            } else if line.starts_with("{\"__bridge_fail__\"") {
                let v: Value = serde_json::from_str(&line).unwrap_or(Value::Null);
                if let Some(id) = v.get("id").and_then(|x| x.as_u64()) {
                    if id != self.active_id {
                        continue;
                    }
                }
                bridge_failed = true;
                if self.pending == Some("download_start")
                    && (self.cancelling_download || self.download_done_ok)
                {
                    worker_done = true;
                    continue;
                }
                let msg = v["__bridge_fail__"]
                    .as_str()
                    .unwrap_or("lỗi không rõ")
                    .to_string();
                self.backend_ok = false;
                self.progress = 0.0;
                if self.pending == Some("restore_points") {
                    self.restore_loaded = true;
                    self.restore_points.clear();
                    self.restore_selected = None;
                    self.restore_error = msg.clone();
                }
                if self.pending == Some("download_start") {
                    self.push_log(format!("❌ Bridge Python: {msg}"));
                    self.handle_download_failure(&msg, None);
                } else {
                    self.push_log(format!("❌ Bridge Python: {msg}"));
                    self.detail = "Bridge Python gặp lỗi — thử lại.".into();
                    self.toast(ToastKind::Error, "Bridge Python", msg);
                }
                worker_done = true;
            } else if line.starts_with('{') {
                if let Ok(v) = serde_json::from_str::<Value>(&line) {
                    if let Some(id) = v.get("id").and_then(|x| x.as_u64()) {
                        if id != self.active_id {
                            continue;
                        }
                    }
                }
                self.handle_json(&line);
            } else {
                self.push_log(line);
            }
        }
        if worker_done {
            let finished = self.pending;
            if finished == Some("probe") {
                self.probe_inflight_url = None;
            }
            if finished == Some("ping") {
                self.boot_ready = true;
            }
            let was_cancel =
                self.cancelling_download && finished == Some("download_start");
            if finished != Some("download_start") {
                // Không để panel "Sẵn sàng" kèm 100% sau VNU/tweaks/activate.
                self.progress = 0.0;
            }
            self.busy = false;
            self.busy_since = None;
            self.watchdog_tries = 0;
            APP_BUSY.store(false, Ordering::Relaxed);
            self.pending = None;
            self.download_paused = false;
            self.cancelling_download = false;
            if was_cancel {
                self.progress = 0.0;
                self.retry_attempt = 0;
                self.retry_due = None;
                self.retry_job = None;
                self.last_error = None;
                self.current_job_error_detail = None;
                self.push_log("■ Đã hủy tải.");
                self.detail = "Đã hủy tải.".into();
                if let Some(job) = self.current_job.clone() {
                    self.add_history("cancelled", &job, None);
                }
                if let Some(started) = self.current_job_started.take() {
                    let cleaned = cleanup_partial_files(started);
                    if cleaned > 0 {
                        self.push_log(format!("• Đã dọn {cleaned} file tạm còn dở."));
                    }
                }
            }
            let mut chained = false;
            if !bridge_failed
                && matches!(finished, Some("windows_status"))
                && (self.tab == 2 || self.refresh_both)
            {
                self.start_backend("office_status", json!({}));
                chained = true;
            } else if !bridge_failed
                && matches!(
                    finished,
                    Some("restore_point") | Some("delete_restore_point")
                )
                && self.tab == 3
            {
                if self.start_backend("restore_points", json!({})) {
                    self.restore_loaded = true;
                    chained = true;
                }
            } else if !bridge_failed
                && self.tab == 3
                && !self.restore_loaded
                && self.restore_error.is_empty()
            {
                // Nếu lúc mở tab đang bận (không tải được danh sách) → tự tải lại khi rảnh.
                // Có restore_error thì KHÔNG tự gọi lại (tránh vòng lặp vô hạn khi thiếu quyền).
                if self.start_backend("restore_points", json!({})) {
                    self.restore_loaded = true;
                    chained = true;
                }
            } else if !bridge_failed && self.tab == 2 && !self.win_known {
                // Mở tab 2 lúc đang bận → tự kiểm tra lại khi rảnh.
                if self.start_backend("windows_status", json!({})) {
                    self.progress = 0.0;
                    self.detail = "Đang kiểm tra bản quyền…".into();
                    chained = true;
                }
            }
            if finished == Some("windows_status") || bridge_failed {
                self.refresh_both = false;
            }
            if !chained
                && self.retry_due.is_none()
                && !self.download_queue.is_empty()
            {
                if let Some(job) = self.download_queue.front().cloned() {
                    if self.start_dl_job_now(&job) {
                        self.download_queue.pop_front();
                        self.save_queue();
                        self.retry_attempt = 0;
                        self.last_error = None;
                        self.push_log(format!(
                            "▶ Hàng đợi (còn {}): {}",
                            self.download_queue.len(),
                            job.url
                        ));
                    }
                }
            }
            if finished == Some("app_update") {
                let script_sha = self.pending_update_sha.take().unwrap_or_default();
                if let Some(script) = self.pending_update_script.take() {
                    if !valid_update_script(&script, &script_sha) {
                        self.push_log(
                            "❌ Script cập nhật không còn tồn tại/không hợp lệ — không thoát app.",
                        );
                        self.detail = "Script cập nhật không hợp lệ.".into();
                        self.toast(
                            ToastKind::Error,
                            "Cập nhật",
                            "Script cập nhật không còn tồn tại — thử lại.",
                        );
                    } else if shell_execute_path_impl("open", Path::new(&script), 0) {
                        // Ẩn cửa sổ console của script cập nhật (show_cmd = 0);
                        // chỉ exit khi đã chạy script.
                        self.save_settings();
                        std::process::exit(0);
                    } else {
                        self.push_log(
                            "❌ Không chạy được script cập nhật (ShellExecute thất bại).",
                        );
                        self.detail = "Không khởi động lại được để cập nhật.".into();
                        self.toast(
                            ToastKind::Error,
                            "Cập nhật",
                            "Không chạy được script cập nhật — thử lại.",
                        );
                    }
                }
            }
            if finished == Some("ping") && !self.busy {
                self.start_update_check(false);
            }
        }
    }

    fn subscription(state: &App) -> Subscription<Message> {
        let tick = if state.busy {
            iced::time::every(Duration::from_millis(50)).map(|_| Message::Tick)
        } else {
            Subscription::none()
        };
        let probe_tick = if state.probe_due.is_some() {
            iced::time::every(Duration::from_millis(100)).map(|_| Message::ProbeTick)
        } else {
            Subscription::none()
        };
        let retry_tick = if state.retry_due.is_some() {
            iced::time::every(Duration::from_millis(100)).map(|_| Message::RetryTick)
        } else {
            Subscription::none()
        };
        let flush_tick = if state.settings_dirty {
            iced::time::every(Duration::from_millis(500)).map(|_| Message::FlushSettings)
        } else {
            Subscription::none()
        };
        let close = iced::window::close_requests().map(Message::CloseRequested);
        // Dùng listen_with để phím tắt vẫn ăn kể cả khi text_input đang giữ focus (text_input "capture" Esc/Enter/mũi tên).
        let keys = if state.palette_open {
            iced::event::listen_with(palette_listener)
        } else {
            iced::event::listen_with(global_listener)
        };
        let win_events = iced::window::events().map(|(_id, ev)| Message::WindowEvent(ev));
        let auto_update =
            iced::time::every(Duration::from_secs(6 * 3600)).map(|_| Message::AutoUpdateTick);
        // Chỉ poll tray khi bật "thu nhỏ xuống tray" — tắt thì không redraw định kỳ (idle ~0% CPU).
        let watch = if state.tray_close {
            iced::time::every(Duration::from_millis(600)).map(|_| Message::WindowWatch)
        } else {
            Subscription::none()
        };
        // Chỉ tick khi còn toast cần hết hạn hoặc đang chờ focus palette (tự tắt khi rảnh → 0 CPU).
        let ui_needed = !state.toasts.is_empty() || state.palette_focus_due.is_some();
        let ui_tick = if ui_needed {
            iced::time::every(Duration::from_millis(100)).map(|_| Message::UiTick)
        } else {
            Subscription::none()
        };
        Subscription::batch([
            tick,
            probe_tick,
            retry_tick,
            flush_tick,
            close,
            keys,
            win_events,
            auto_update,
            watch,
            ui_tick,
        ])
    }

    fn update(&mut self, message: Message) -> Task<Message> {
        match message {
            Message::Tab(i) => {
                let next = i.min(4);
                if next != self.tab {
                    self.tab = next;
                }
                if self.tab == 2 && !self.busy && !self.win_known {
                    self.start_backend("windows_status", json!({}));
                }
                if self.tab == 3
                    && !self.busy
                    && (!self.restore_loaded || !self.restore_error.is_empty())
                {
                    if self.start_backend("restore_points", json!({})) {
                        self.restore_loaded = true;
                        self.restore_error.clear();
                        self.detail = "Đang tải điểm khôi phục…".into();
                    }
                }
            }
            Message::Url(v) => self.on_url_changed(v),
            Message::Mode(i) => {
                self.mode = i;
                self.save_settings();
            }
            Message::AudioFormat(i) => {
                self.audio_format = i.min(AUDIO_LABELS.len() - 1);
                self.save_settings();
            }
            Message::VideoQuality(i) => {
                let max = if self.video_choices.is_empty() {
                    VIDEO_LABELS.len()
                } else {
                    self.video_choices.len()
                };
                self.video_quality = i.min(max.saturating_sub(1));
                self.save_settings();
            }
            Message::ToggleDlPlaylist => {
                self.dl_playlist = !self.dl_playlist;
                self.save_settings();
            }
            Message::ToggleDlCookies => {
                self.dl_cookies = !self.dl_cookies;
                self.save_settings();
            }
            Message::ToggleDlSponsor => {
                self.dl_sponsorblock = !self.dl_sponsorblock;
                self.save_settings();
            }
            Message::SubLangs(v) => {
                self.sub_langs = v;
                self.save_settings_throttled();
            }
            Message::PasteUrl => {
                return iced::clipboard::read().map(Message::ClipboardUrl);
            }
            Message::ClipboardUrl(opt) => match opt {
                Some(s) if !s.trim().is_empty() => {
                    let t = s.trim().to_string();
                    if Self::is_probable_url(&t) {
                        self.on_url_changed(t);
                        self.push_log("• Đã dán link từ clipboard.");
                    } else {
                        self.push_log("⚠ Clipboard không giống link http/https hợp lệ.");
                    }
                }
                _ => self.push_log("⚠ Clipboard trống hoặc không phải văn bản."),
            },
            Message::ProbeUrl => self.start_probe_now(),
            Message::ProbeTick => {
                if let Some(due) = self.probe_due {
                    if Instant::now() >= due {
                        self.probe_due = None;
                        let url = self.url.trim().to_string();
                        if Self::is_probable_url(&url) {
                            if self.busy {
                                self.probe_due =
                                    Some(Instant::now() + Duration::from_millis(250));
                            } else {
                                self.start_probe_now();
                            }
                        }
                    }
                }
            }
            Message::StartDownload => match self.build_dl_job() {
                Err(msg) => self.push_log(msg),
                Ok(job) => {
                    if self.busy || self.retry_due.is_some() {
                        let pos = self.download_queue.len() + 1;
                        let url = job.url.clone();
                        self.download_queue.push_back(job);
                        self.save_queue();
                        self.push_log(format!(
                            "• Đã thêm vào hàng đợi (#{pos}): {url}"
                        ));
                        self.toast(
                            ToastKind::Info,
                            "Đã xếp hàng",
                            format!("Vị trí #{pos} · sẽ tự chạy khi tới lượt."),
                        );
                    } else {
                        self.retry_attempt = 0;
                        self.retry_due = None;
                        self.retry_job = None;
                        self.last_error = None;
                        self.start_dl_job_now(&job);
                    }
                }
            },
            Message::ToggleDlSubs => {
                self.dl_subs = !self.dl_subs;
                self.save_settings();
            }
            Message::ToggleDlPot => {
                self.dl_pot = !self.dl_pot;
                self.save_settings();
            }
            Message::RemoveQueueItem(id) => {
                if let Some(pos) = self.download_queue.iter().position(|j| j.id == id) {
                    let removed = self.download_queue.remove(pos).unwrap();
                    self.save_queue();
                    self.push_log(format!("• Đã bỏ khỏi hàng đợi: {}", removed.url));
                }
            }
            Message::MoveQueueUp(id) => {
                if let Some(pos) = self.download_queue.iter().position(|j| j.id == id) {
                    if pos > 0 {
                        self.download_queue.swap(pos - 1, pos);
                        self.save_queue();
                    }
                }
            }
            Message::MoveQueueDown(id) => {
                if let Some(pos) = self.download_queue.iter().position(|j| j.id == id) {
                    if pos + 1 < self.download_queue.len() {
                        self.download_queue.swap(pos, pos + 1);
                        self.save_queue();
                    }
                }
            }
            Message::ClearQueue => {
                let n = self.download_queue.len();
                self.download_queue.clear();
                self.save_queue();
                if n > 0 {
                    self.push_log(format!("• Đã xoá hàng đợi ({n} mục)."));
                }
            }
            Message::CancelDownload => {
                if self.busy && self.pending == Some("download_start") {
                    let pid = BACKEND_PID.load(Ordering::Relaxed);
                    if kill_process_tree(pid) {
                        self.cancelling_download = true;
                        self.retry_due = None;
                        self.retry_job = None;
                        self.retry_attempt = 0;
                        self.push_log("■ Đang hủy tải…");
                        self.detail = "Đang hủy tải…".into();
                    } else {
                        self.push_log("❌ Không hủy được tiến trình tải.");
                    }
                } else {
                    self.push_log("⚠ Không có tác vụ tải nào để hủy.");
                }
            }
            Message::HideToTray => {
                if tray::is_ready() {
                    hide_main_window();
                    self.push_log("• Đã ẩn xuống khay hệ thống — nhấp đúp biểu tượng Toolbox để mở lại.");
                } else {
                    self.push_log("⚠ Khay hệ thống chưa sẵn sàng.");
                }
            }
            Message::WindowEvent(ev) => match ev {
                iced::window::Event::Moved(p) => {
                    if !main_window_max_or_min() {
                        self.win_pos = Some((p.x, p.y));
                        self.save_settings_throttled();
                    }
                }
                iced::window::Event::Resized(s) => {
                    if !main_window_max_or_min() {
                        self.win_size = (s.width, s.height);
                        self.save_settings_throttled();
                    }
                }
                iced::window::Event::Opened { position, size } => {
                    if !main_window_max_or_min() {
                        if let Some(p) = position {
                            self.win_pos = Some((p.x, p.y));
                        }
                        self.win_size = (size.width, size.height);
                    }
                }
                iced::window::Event::Focused => {
                    // Có link mới trong clipboard → hiện chip gợi ý, không tự ghi đè ô URL.
                    return iced::clipboard::read().map(Message::ClipboardProbe);
                }
                iced::window::Event::FileHovered(_) => self.file_hover = true,
                iced::window::Event::FilesHoveredLeft => self.file_hover = false,
                iced::window::Event::FileDropped(path) => {
                    self.file_hover = false;
                    self.handle_dropped_file(path);
                }
                _ => {}
            },
            Message::WindowWatch => {
                if self.tray_close && tray::is_ready() && main_window_iconic_visible() {
                    hide_main_window();
                    self.push_log("• Đã thu nhỏ xuống system tray — nhấp đúp biểu tượng để mở lại.");
                    self.notify("Toolbox", "Toolbox vẫn chạy trong tray — nhấp đúp để mở lại.");
                }
            }
            Message::ToggleSettingsPanel => self.show_settings = !self.show_settings,
            Message::ToggleTrayClose => {
                self.tray_close = !self.tray_close;
                self.save_settings();
            }
            Message::ToggleNotifications => {
                self.notifications = !self.notifications;
                self.save_settings();
            }
            Message::ClearHistory => {
                let n = self.download_history.len();
                self.download_history.clear();
                self.save_history();
                self.push_log(format!("• Đã xoá lịch sử tải ({n} mục)."));
            }
            Message::InstallUpdate => {
                if self.start_backend("app_update", json!({"pid": std::process::id()})) {
                    self.show_update_notes = false;
                    self.progress = 0.0;
                    self.detail = "Đang tải bản cập nhật…".into();
                    let latest = self.update_latest.clone().unwrap_or_default();
                    self.push_log(format!("▶ Tải bản cập nhật v{latest}…"));
                }
            }
            Message::DismissUpdateNotes => self.show_update_notes = false,
            Message::AutoUpdateTick => {
                if !self.busy && self.update_latest.is_none() {
                    self.start_update_check(false);
                }
            }
            Message::TogglePauseDownload => {
                if !(self.busy && self.pending == Some("download_start")) {
                    self.push_log("⚠ Chỉ tạm dừng được khi đang tải.");
                } else {
                    let pause = !self.download_paused;
                    let pid = BACKEND_PID.load(Ordering::Relaxed);
                    if suspend_process_tree(pid, pause) {
                        self.download_paused = pause;
                        self.push_log(if pause {
                            "⏸ Đã tạm dừng tải."
                        } else {
                            "▶ Đã tiếp tục tải."
                        });
                    } else {
                        self.push_log("❌ Không tạm dừng/tiếp tục được tiến trình tải.");
                    }
                }
            }
            Message::ToggleTheme => {
                self.dark_theme = !self.dark_theme;
                DARK_MODE.store(self.dark_theme, Ordering::Relaxed);
                self.save_settings();
                self.push_log(if self.dark_theme {
                    "• Đã chuyển giao diện tối."
                } else {
                    "• Đã chuyển giao diện sáng."
                });
            }
            Message::CheckUpdate => {
                if self.update_latest.is_some() {
                    self.show_update_notes = true;
                } else if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.start_update_check(true);
                }
            }
            Message::Noop => {}
            Message::OpenDownloads => {
                // Mở trực tiếp bằng ShellExecute: không bị chặn khi backend đang bận.
                if !open_downloads_folder_native() {
                    self.push_log("❌ Không mở được thư mục tải.");
                    self.toast(
                        ToastKind::Error,
                        "Thư mục tải",
                        "Không mở được thư mục Toolbox Downloads.",
                    );
                }
            }
            Message::ToggleApp(i) => {
                if let Some(v) = self.apps.get_mut(i) {
                    *v = !*v;
                }
            }
            Message::AppsSelectAll => self.apps.iter_mut().for_each(|v| *v = true),
            Message::AppsClear => self.apps.iter_mut().for_each(|v| *v = false),
            Message::DownloadApps => {
                let keys: Vec<&str> = APPS
                    .iter()
                    .enumerate()
                    .filter(|(i, _)| self.apps[*i])
                    .map(|(_, a)| a.1)
                    .collect();
                if keys.is_empty() {
                    self.push_log("⚠ Chưa chọn ứng dụng nào.");
                } else if self.start_backend("app_download", json!({"keys": keys})) {
                    self.progress = 0.0;
                    self.detail = format!("Đang tải {} ứng dụng…", keys.len());
                    self.push_log(format!("▶ Bắt đầu tải {} ứng dụng đã chọn.", keys.len()));
                }
            }
            Message::OpenAppsDir => {
                self.start_backend("open_path", json!({"path": "apps"}));
            }
            Message::RefreshStatus => {
                if self.start_backend("windows_status", json!({})) {
                    self.progress = 0.0;
                    self.detail = "Đang kiểm tra bản quyền…".into();
                    self.push_log("Đang kiểm tra trạng thái Windows & Office…");
                }
            }
            Message::Activate(kind) => {
                if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_seq = None;
                    self.confirm_action = Some(match kind {
                        "win" => "activate_win",
                        "office" => "activate_office",
                        _ => "activate_both",
                    });
                }
            }
            Message::OfficeDownload(kind) => {
                let name = OFFICE_VERSIONS
                    .iter()
                    .find(|o| o.0 == kind)
                    .map(|o| o.1)
                    .unwrap_or("Office");
                if self.start_backend("office_download", json!({"kind": kind})) {
                    self.progress = 0.0;
                    self.detail = format!("Đang tải {name} về Desktop…");
                    self.push_log(format!("▶ Tải {name} từ Microsoft CDN về Desktop…"));
                }
            }
            Message::ToggleRestorePoint => {
                if self.confirm_action != Some("apply_tweaks") {
                    self.restore_point = !self.restore_point;
                    self.save_settings();
                }
            }
            Message::ApplyTweaks => {
                if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_seq = None;
                    self.confirm_action = Some("apply_tweaks");
                }
            }
            Message::UndoTweaks => {
                let ids: Vec<&str> = TWEAKS.iter().map(|t| t.0).collect();
                if self.start_backend("undo_tweaks", json!({"ids": ids})) {
                    self.progress = 0.0;
                    self.detail = "Đang hoàn tác tweak…".into();
                    self.push_log("▶ Hoàn tác các tweak đã áp dụng từ snapshot…");
                }
            }
            Message::RestorePoint => {
                if self.start_backend("restore_point", json!({})) {
                    self.progress = 0.0;
                    self.detail = "Đang tạo Restore Point…".into();
                    self.push_log("▶ Tạo System Restore Point…");
                }
            }
            Message::RefreshRestorePoints => {
                if self.start_backend("restore_points", json!({})) {
                    self.restore_loaded = true;
                    self.restore_error.clear();
                    self.progress = 0.0;
                    self.detail = "Đang tải điểm khôi phục…".into();
                    self.push_log("▶ Đang tải danh sách điểm khôi phục…");
                }
            }
            Message::SelectRestorePoint(seq) => {
                // Khoá đổi lựa chọn khi đang chờ xác nhận khôi phục/xoá.
                if !matches!(
                    self.confirm_action,
                    Some("restore_point") | Some("delete_restore_point")
                ) {
                    self.restore_selected = Some(seq);
                }
            }
            Message::ApplyRestorePoint => {
                if self.restore_selected.is_none() {
                    self.push_log("⚠ Hãy chọn 1 điểm khôi phục trước.");
                } else if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_seq = self.restore_selected;
                    self.confirm_action = Some("restore_point");
                }
            }
            Message::DeleteRestorePoint => {
                if self.restore_selected.is_none() {
                    self.push_log("⚠ Hãy chọn 1 điểm khôi phục trước khi xoá.");
                } else if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_seq = self.restore_selected;
                    self.confirm_action = Some("delete_restore_point");
                }
            }
            Message::EfiScan => {
                if self.start_backend("efi_scan", json!({})) {
                    self.progress = 0.0;
                    self.detail = "Đang quét phân vùng EFI/Recovery…".into();
                    self.push_log("▶ Quét phân vùng EFI/Recovery…");
                }
            }
            Message::TweakAction(aid) => {
                if matches!(aid, "disk_cleanup" | "temp_cleanup" | "ntp_pool") {
                    if self.busy {
                        self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                    } else {
                        self.confirm_action = Some(match aid {
                            "disk_cleanup" => "act_disk_cleanup",
                            "temp_cleanup" => "act_temp_cleanup",
                            _ => "act_ntp_pool",
                        });
                    }
                } else {
                    let label = match aid {
                        "msconfig" => "Mở msconfig",
                        other => other,
                    };
                    if self.start_backend("tweak_action", json!({"id": aid})) {
                        self.progress = 0.0;
                        self.detail = format!("Đang chạy: {label}…");
                        self.push_log(format!("▶ {label}…"));
                    }
                }
            }
            Message::EfiHide => {
                if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_action = Some("efi_hide");
                }
            }
            Message::WuClean => {
                if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                } else {
                    self.confirm_action = Some("wu_clean");
                }
            }
            Message::ConfirmYes => {
                if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong đã.");
                    return Task::none();
                }
                let confirm_seq = self.confirm_seq.take();
                if let Some(kind) = self.confirm_action.take() {
                    match kind {
                        "efi_hide" => {
                            if self.start_backend("efi_hide", json!({})) {
                                self.progress = 0.0;
                                self.detail = "Đang ẩn phân vùng EFI/Recovery…".into();
                                self.push_log(
                                    "▶ Quét và ẩn ổ EFI/Recovery (chỉ bỏ letter, không xoá dữ liệu)…",
                                );
                            }
                        }
                        "activate_win" => self.start_activate("win"),
                        "activate_office" => self.start_activate("office"),
                        "activate_both" => self.start_activate("both"),
                        "apply_tweaks" => {
                            let ids: Vec<&str> = TWEAKS.iter().map(|t| t.0).collect();
                            if self.start_backend(
                                "run_tweaks",
                                json!({"ids": ids, "restore_point": self.restore_point}),
                            ) {
                                self.progress = 0.0;
                                self.detail = "Đang tối ưu an toàn…".into();
                                self.push_log(format!(
                                    "▶ Tối ưu an toàn: {} tweak{}…",
                                    ids.len(),
                                    if self.restore_point {
                                        " (có tạo Restore Point trước)"
                                    } else {
                                        ""
                                    }
                                ));
                            }
                        }
                        "act_disk_cleanup" | "act_temp_cleanup" | "act_ntp_pool" => {
                            let aid = match kind {
                                "act_disk_cleanup" => "disk_cleanup",
                                "act_temp_cleanup" => "temp_cleanup",
                                _ => "ntp_pool",
                            };
                            if self.start_backend("tweak_action", json!({"id": aid})) {
                                self.progress = 0.0;
                                self.detail = "Đang chạy công cụ…".into();
                                self.push_log(format!("▶ Chạy công cụ: {aid}…"));
                            }
                        }
                        "wu_clean" => {
                            if self.start_backend("wu_clean", json!({})) {
                                self.progress = 0.0;
                                self.detail = "Đang dọn cache Windows Update…".into();
                                self.push_log("▶ Dọn cache Windows Update…");
                            }
                        }
                        "restore_point" => {
                            if let Some(seq) = confirm_seq {
                                if self.start_backend(
                                    "restore_point_apply",
                                    json!({"seq": seq}),
                                ) {
                                    self.progress = 0.0;
                                    self.detail = "Đang khôi phục hệ thống…".into();
                                    self.push_log(format!(
                                        "▶ Khôi phục hệ thống về điểm #{seq} — máy sẽ khởi động lại!"
                                    ));
                                }
                            }
                        }
                        "delete_restore_point" => {
                            if let Some(seq) = confirm_seq {
                                if self.start_backend(
                                    "delete_restore_point",
                                    json!({"seq": seq}),
                                ) {
                                    self.progress = 0.0;
                                    self.detail = "Đang xoá điểm khôi phục…".into();
                                    self.push_log(format!(
                                        "▶ Xoá điểm khôi phục hệ thống #{seq}…"
                                    ));
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }
            Message::ConfirmNo => {
                self.confirm_seq = None;
                if self.confirm_action.take().is_some() {
                    self.push_log("• Đã huỷ thao tác.");
                }
            }
            Message::VnuUrl(v) => self.vnu_url = v,
            Message::VnuUser(v) => self.vnu_user = v,
            Message::VnuPw(v) => {
                wipe_secret(&mut self.vnu_pw);
                self.vnu_pw = v;
            }
            Message::VnuLogin => {
                if self.vnu_user.trim().is_empty() || self.vnu_pw.is_empty() {
                    self.push_log("⚠ Nhập tài khoản và mật khẩu VNU trước.");
                } else if self.start_backend(
                    "vnu_login",
                    json!({"url": self.vnu_url.trim(), "user": self.vnu_user.trim(), "pw": self.vnu_pw}),
                ) {
                    self.progress = 0.0;
                    self.detail = "Đang đăng nhập VNU…".into();
                    self.push_log("▶ Mở trình duyệt và đăng nhập VNU…");
                }
            }
            Message::VnuOpen => {
                // Backend là nơi duy nhất validate host/scheme (tránh parser
                // frontend lệch với backend); lỗi sẽ được surface qua toast.
                self.start_backend("vnu_open_url", json!({"url": self.vnu_url.trim()}));
            }
            Message::VnuClear => {
                if self.start_backend("vnu_clear_session", json!({})) {
                    self.detail = "Đang xoá phiên VNU…".into();
                    self.push_log("▶ Xoá phiên đăng nhập VNU…");
                }
            }
            Message::VnuHtmlPath(v) => self.vnu_html_path = v,
            Message::PickVnuHtml => {
                return Task::perform(
                    async {
                        rfd::AsyncFileDialog::new()
                            .set_title("Chọn file bảng lớp học phần (Ctrl+S trên trang đăng ký)")
                            .add_filter("Trang web HTML", &["html", "htm"])
                            .add_filter("Tất cả", &["*"])
                            .pick_file()
                            .await
                            .map(|h| h.path().to_string_lossy().into_owned())
                    },
                    Message::VnuHtmlPicked,
                );
            }
            Message::VnuHtmlPicked(opt) => {
                if let Some(path) = opt {
                    self.vnu_html_path = path.clone();
                    if !vnu_html_ok(&path) {
                        self.push_log("⚠ File HTML không hợp lệ hoặc quá lớn (>10 MB).");
                        self.toast(
                            ToastKind::Warn,
                            "Bảng lớp VNU",
                            "File HTML phải ≤ 10 MB.",
                        );
                    } else if self.start_backend("vnu_import_table", json!({"path": path})) {
                        self.progress = 0.0;
                        self.detail = "Đang đọc bảng lớp…".into();
                        self.push_log("▶ Đọc bảng lớp từ file HTML…");
                    }
                }
            }
            Message::VnuImport => {
                let path = self.vnu_html_path.trim().to_string();
                if path.is_empty() {
                    self.push_log("⚠ Nhập đường dẫn file HTML bảng lớp.");
                } else if !vnu_html_ok(&path) {
                    self.push_log("⚠ File HTML không tồn tại hoặc quá lớn (>10 MB).");
                    self.toast(
                        ToastKind::Warn,
                        "Bảng lớp VNU",
                        "File HTML phải tồn tại và ≤ 10 MB.",
                    );
                } else if self.start_backend("vnu_import_table", json!({"path": path})) {
                    self.progress = 0.0;
                    self.detail = "Đang đọc bảng lớp…".into();
                    self.push_log("▶ Đọc bảng lớp từ HTML…");
                }
            }
            Message::ElevateAdmin => {
                if self.is_admin {
                    self.push_log("✓ Đang chạy quyền Admin.");
                } else if self.busy {
                    self.push_log("⏳ Đang có tác vụ chạy — đợi xong rồi hãy nâng quyền Admin.");
                } else {
                    self.save_settings();
                    release_single_instance();
                    if elevate_current_process() {
                        std::process::exit(0);
                    } else {
                        let _ = acquire_single_instance();
                        self.push_log("❌ Không mở được UAC / người dùng đã huỷ nâng quyền.");
                    }
                }
            }
            Message::CloseRequested(id) => {
                if self.busy && self.download_paused {
                    EXIT_REQUESTED.store(false, Ordering::SeqCst);
                    if tray::is_ready() {
                        self.save_settings();
                        hide_main_window();
                        self.push_log("• Đang tạm dừng tải — đã ẩn xuống tray (Ctrl+K → Thoát ngay nếu cần).");
                    } else {
                        self.push_log("⚠ Đang tạm dừng tải — hãy bấm Tiếp tục trước khi đóng app.");
                    }
                } else if self.busy {
                    EXIT_REQUESTED.store(false, Ordering::SeqCst);
                    if tray::is_ready() {
                        self.save_settings();
                        hide_main_window();
                        self.push_log("• Đang có tác vụ chạy — đã ẩn xuống tray (Ctrl+K → Thoát ngay (buộc) nếu backend treo).");
                    } else {
                        self.push_log("⚠ Đang có tác vụ chạy — đợi xong hoặc dùng Ctrl+K → Thoát ngay (buộc).");
                    }
                } else if EXIT_REQUESTED.load(Ordering::SeqCst) {
                    self.save_settings();
                    return iced::window::close(id);
                } else if self.tray_close && tray::is_ready() {
                    self.save_settings();
                    hide_main_window();
                    self.push_log("• Đã ẩn xuống system tray (tắt trong Cài đặt hoặc chuột phải icon → Thoát).");
                    self.notify("Toolbox", "Toolbox vẫn chạy trong tray — nhấp đúp để mở lại.");
                } else {
                    self.save_settings();
                    return iced::window::close(id);
                }
            }
            Message::SaveLog => {
                if self.save_log_export() {
                    self.toast(
                        ToastKind::Success,
                        "Nhật ký",
                        "Đã lưu file log vào Toolbox Downloads.",
                    );
                } else {
                    self.toast(
                        ToastKind::Error,
                        "Nhật ký",
                        "Không lưu được file log — xem nhật ký.",
                    );
                }
            }
            Message::Tick => self.on_tick(),
            Message::UiTick => {
                self.toasts
                    .retain(|t| t.born.elapsed() < Duration::from_millis(TOAST_LIFE_MS));
                if let Some(due) = self.palette_focus_due {
                    if Instant::now() >= due {
                        self.palette_focus_due = None;
                        if self.palette_open {
                            return iced::widget::operation::focus(iced::widget::Id::new(
                                "palette-input",
                            ));
                        }
                    }
                }
            }
            Message::SidebarToggle => {
                self.sidebar_collapsed = !self.sidebar_collapsed;
                self.save_settings();
                self.push_log(if self.sidebar_collapsed {
                    "• Đã thu gọn thanh bên (Ctrl+B để mở lại)."
                } else {
                    "• Đã mở rộng thanh bên (Ctrl+B để thu gọn)."
                });
            }
            Message::PaletteOpen => {
                if self.palette_open {
                    self.close_palette();
                } else {
                    self.open_palette();
                    return iced::widget::operation::focus(iced::widget::Id::new("palette-input"));
                }
            }
            Message::PaletteClose => self.close_palette(),
            Message::PaletteQuery(q) => {
                self.palette_query = q;
                self.palette_index = 0;
            }
            Message::PaletteMove(d) => self.palette_move(d),
            Message::PaletteExecute => {
                let results = palette_filter(&self.palette_query);
                if let Some(cmd) = results
                    .get(self.palette_index.min(results.len().saturating_sub(1)))
                    .copied()
                {
                    self.close_palette();
                    self.run_command(cmd.id);
                } else {
                    self.toast(ToastKind::Warn, "Bảng lệnh", "Không có lệnh nào khớp.");
                }
            }
            Message::PaletteCommand(id) => {
                self.close_palette();
                self.run_command(id);
            }
            Message::ToastDismiss(id) => self.toasts.retain(|t| t.id != id),
            Message::ToggleNotes => self.show_notes = !self.show_notes,
            Message::DismissOverlay => {
                if self.show_settings {
                    self.show_settings = false;
                } else if self.confirm_action.take().is_some() {
                    self.confirm_seq = None;
                    self.push_log("• Đã huỷ thao tác.");
                }
            }
            Message::ToastAction(id) => {
                if let Some(pos) = self.toasts.iter().position(|t| t.id == id) {
                    let t = self.toasts.remove(pos);
                    if let Some((_, msg)) = t.action {
                        return self.update(msg);
                    }
                }
            }
            Message::OpenPath(path) => {
                if open_path_native(&path) {
                    self.push_log(format!("• Đã mở: {path}"));
                } else {
                    self.push_log(format!("❌ Không mở được: {path}"));
                    self.toast(ToastKind::Error, "Không mở được", path);
                }
            }
            Message::ClipboardProbe(opt) => {
                let cand = opt
                    .map(|s| s.trim().trim_matches('"').to_string())
                    .filter(|s| !s.is_empty() && Self::is_probable_url(s));
                match cand {
                    Some(u) if u != self.url.trim() => self.clipboard_suggest = Some(u),
                    _ => self.clipboard_suggest = None,
                }
            }
            Message::UseClipboardSuggestion => {
                if let Some(u) = self.clipboard_suggest.take() {
                    self.on_url_changed(u);
                    self.push_log("• Đã dùng link từ clipboard.");
                    self.start_probe_now();
                }
            }
            Message::DismissClipboardSuggestion => self.clipboard_suggest = None,
            Message::RetryTick => {
                if let Some(due) = self.retry_due {
                    if Instant::now() >= due && !self.busy {
                        if let Some(job) = self.retry_job.take() {
                            self.retry_due = None;
                            self.push_log(format!(
                                "↻ Thử lại lần {}/{}: {}",
                                self.retry_attempt, MAX_DOWNLOAD_RETRIES, job.url
                            ));
                            self.start_dl_job_now(&job);
                        }
                    }
                }
            }
            Message::RetryJob(job) => self.retry_download_job(job),
            Message::DismissError => self.last_error = None,
            Message::FlushSettings => {
                if self.settings_dirty {
                    self.save_settings();
                }
            }
        }
        Task::none()
    }

    // ── View ───────────────────────────────────────────────────────────────
    fn view(&self) -> Element<'_, Message> {
        let body: Element<'_, Message> = if !self.boot_ready {
            self.skeleton_view()
        } else {
            self.tab_body(self.tab)
        };
        let mut cols: Vec<Element<'_, Message>> = vec![self.view_header()];
        if let Some(kind) = self.confirm_action {
            cols.push(confirm_banner(kind, self.confirm_seq));
        }
        if let Some(banner) = self.update_banner() {
            cols.push(banner);
        }
        cols.push(container(body).height(Length::Fill).into());
        let main = container(column(cols).spacing(12))
            .width(Length::Fill)
            .height(Length::Fill)
            .padding([16, 22])
            .style(main_style);
        let base: Element<'_, Message> = row![self.view_sidebar(), main].into();
        // Luôn giữ đủ 4 lớp theo thứ tự cố định: base · settings · toast · palette.
        // Fixed slots: bỏ lớp giữa không làm đổi index của text_input trong palette (mất focus).
        let empty = || -> Element<'_, Message> {
            space::horizontal()
                .width(Length::Fill)
                .height(Length::Fill)
                .into()
        };
        let settings_slot: Element<'_, Message> = if self.show_settings {
            self.settings_overlay()
        } else {
            empty()
        };
        let toast_slot: Element<'_, Message> = if self.toasts.is_empty() {
            empty()
        } else {
            self.toast_layer()
        };
        let palette_slot: Element<'_, Message> = if self.palette_open {
            self.palette_overlay()
        } else {
            empty()
        };
        stack(vec![base, settings_slot, toast_slot, palette_slot])
            .width(Length::Fill)
            .height(Length::Fill)
            .into()
    }

    // Nội dung tab (chuyển tab tức thì, không hiệu ứng chuyển động).
    fn tab_body(&self, tab: usize) -> Element<'_, Message> {
        match tab {
            0 => self.view_download(),
            1 => self.view_apps(),
            2 => self.view_activate(),
            3 => self.view_tweaks(),
            _ => self.view_vnu(),
        }
    }

    // Skeleton tĩnh khi backend còn khởi động (boot_ready = false).
    fn skeleton_view(&self) -> Element<'_, Message> {
        let base = pal().card_hi;
        let hi = mix(base, pal().border_strong, 0.205);
        let bar = |w: Length, h: f32, c: Color| -> Element<'static, Message> {
            container(space::horizontal())
                .width(w)
                .height(Length::Fixed(h))
                .style(move |_| container::Style {
                    background: Some(c.into()),
                    border: Border {
                        radius: 7.0.into(),
                        ..Default::default()
                    },
                    ..Default::default()
                })
                .into()
        };
        let left = card(column![
            bar(Length::Fixed(96.0), 10.0, hi),
            bar(Length::Fixed(240.0), 18.0, hi),
            bar(Length::Fill, 38.0, hi),
            row![
                bar(Length::Fixed(84.0), 30.0, hi),
                bar(Length::Fixed(84.0), 30.0, hi),
            ]
            .spacing(8),
            bar(Length::Fill, 14.0, hi),
            bar(Length::FillPortion(4), 14.0, hi),
            bar(Length::Fill, 14.0, hi),
            row![
                bar(Length::Fixed(120.0), 36.0, hi),
                bar(Length::Fixed(110.0), 36.0, hi),
            ]
            .spacing(8),
        ]
        .spacing(12));
        let right = card(column![
            bar(Length::Fixed(90.0), 10.0, hi),
            row![
                bar(Length::Fixed(130.0), 22.0, hi),
                space::horizontal(),
                bar(Length::Fixed(52.0), 22.0, hi),
            ],
            bar(Length::Fill, 8.0, hi),
            bar(Length::Fixed(190.0), 11.0, hi),
            bar(Length::Fixed(120.0), 11.0, hi),
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fixed(1.0))
                .style(divider_style),
            bar(Length::Fixed(80.0), 10.0, hi),
            bar(Length::Fill, 11.0, hi),
            bar(Length::FillPortion(5), 11.0, hi),
            bar(Length::FillPortion(3), 11.0, hi),
        ]
        .spacing(11));
        column![
            row![
                text("Đang khởi động backend…")
                    .size(13)
                    .color(pal().muted)
                    .font(bold()),
                space::horizontal(),
                btn_small_secondary("Bảng lệnh  Ctrl+K", Message::PaletteOpen),
            ]
            .align_y(iced::Center),
            row![
                container(left).width(Length::FillPortion(3)),
                container(right).width(Length::FillPortion(2)),
            ]
            .spacing(14)
            .height(Length::Fill),
        ]
        .spacing(12)
        .height(Length::Fill)
        .into()
    }

    fn update_banner(&self) -> Option<Element<'_, Message>> {
        if !self.show_update_notes {
            return None;
        }
        let latest = self.update_latest.as_ref()?;
        let has_notes = !self.update_notes.trim().is_empty();
        let notes_el: Element<'_, Message> = if has_notes {
            scrollable(
                text(self.update_notes.trim().to_string())
                    .size(12)
                    .color(pal().muted)
                    .line_height(1.35),
            )
            .height(Length::Fixed(110.0))
            .into()
        } else {
            text("Không có ghi chú cho bản này.")
                .size(12)
                .color(pal().muted)
                .into()
        };
        Some(card(column![
            row![
                label_colored(&format!("CÓ BẢN MỚI v{latest}"), pal().accent),
                space::horizontal(),
                btn_small_secondary("Để sau", Message::DismissUpdateNotes),
            ]
            .align_y(iced::Center),
            notes_el,
            row![
                btn_primary("Cập nhật ngay", Message::InstallUpdate),
                text("Tự tải, xác minh SHA-256 + chữ ký rồi khởi động lại.")
                    .size(11)
                    .color(pal().dim),
            ]
            .spacing(10)
            .align_y(iced::Center),
        ]
        .spacing(8)))
    }

    // Settings dạng drawer trượt bên phải (không đẩy nội dung, không nhảy layout).
    fn settings_overlay(&self) -> Element<'_, Message> {
        let backdrop = mouse_area(
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fill)
                .style(|_| container::Style {
                    background: Some(with_alpha(pal().scrim, 0.32).into()),
                    ..Default::default()
                }),
        )
        .on_press(Message::ToggleSettingsPanel);

        let drawer = container(
            column![
                row![
                    label_colored("CÀI ĐẶT", pal().primary),
                    space::horizontal(),
                    btn_tiny("✕", Message::ToggleSettingsPanel),
                ]
                .align_y(iced::Center),
                container(space::horizontal())
                    .width(Length::Fill)
                    .height(Length::Fixed(1.0))
                    .style(divider_style),
                field_label("HÀNH VI"),
                opt_check(
                    "Đóng / thu nhỏ cửa sổ xuống system tray",
                    self.tray_close,
                    Message::ToggleTrayClose,
                ),
                opt_check(
                    "Hiện thông báo khi tải xong / lỗi / có bản mới",
                    self.notifications,
                    Message::ToggleNotifications,
                ),
                container(space::horizontal())
                    .width(Length::Fill)
                    .height(Length::Fixed(1.0))
                    .style(divider_style),
                field_label("GIAO DIỆN"),
                row![
                    btn_small_secondary(
                        if self.dark_theme {
                            "Giao diện sáng (Ctrl+D)"
                        } else {
                            "Giao diện tối (Ctrl+D)"
                        },
                        Message::ToggleTheme,
                    ),
                    btn_small_secondary("Bảng lệnh (Ctrl+K)", Message::PaletteOpen),
                ]
                .spacing(6),
                container(space::horizontal())
                    .width(Length::Fill)
                    .height(Length::Fixed(1.0))
                    .style(divider_style),
                field_label("PHÍM TẮT"),
                shortcut_row("Ctrl+K", "Mở bảng lệnh"),
                shortcut_row("Ctrl+B", "Thu gọn / mở thanh bên"),
                shortcut_row("Ctrl+D", "Đổi giao diện sáng / tối"),
                shortcut_row("Ctrl+1…5", "Chuyển nhanh 5 tab"),
                shortcut_row("Ctrl+S", "Lưu nhật ký ra file"),
                shortcut_row("Esc", "Đóng bảng lệnh / drawer"),
                space::vertical(),
                text(format!("Toolbox v{} · backend {}", APP_VERSION, self.backend_version))
                    .size(11)
                    .color(pal().dim),
            ]
            .spacing(10),
        )
        .width(Length::Fixed(380.0))
        .height(Length::Fill)
        .padding(20)
        .style(drawer_style);

        stack(vec![
            backdrop.into(),
            container(opaque(drawer))
                .width(Length::Fill)
                .height(Length::Fill)
                .align_x(iced::alignment::Horizontal::Right)
                .into(),
        ])
        .width(Length::Fill)
        .height(Length::Fill)
        .into()
    }

    fn view_sidebar(&self) -> Element<'_, Message> {
        let target = if self.sidebar_collapsed {
            SIDEBAR_W_COLLAPSED
        } else {
            SIDEBAR_W
        };
        self.sidebar_at(target)
    }

    // Thanh bên "quiet chrome": ít viền, ít nút, footer gọn — nội dung chính nổi bật.
    fn sidebar_at(&self, width: f32) -> Element<'_, Message> {
        let collapsed = self.sidebar_collapsed;
        let logo_side = if collapsed { 32.0 } else { 34.0 };
        let logo = image(LOGO_MARK.clone())
            .width(Length::Fixed(logo_side))
            .height(Length::Fixed(logo_side))
            .content_fit(iced::ContentFit::Contain);
        let header: Element<'_, Message> = if collapsed {
            column![logo, btn_tiny("»", Message::SidebarToggle)]
                .spacing(6)
                .align_x(iced::alignment::Horizontal::Center)
                .into()
        } else {
            row![
                logo,
                column![
                    text("Toolbox").size(16).color(pal().text).font(bold()),
                    text(format!("v{}", APP_VERSION))
                        .size(11)
                        .color(pal().dim),
                ]
                .spacing(0),
                space::horizontal(),
                btn_tiny("«", Message::SidebarToggle),
            ]
            .spacing(8)
            .align_y(iced::Center)
            .into()
        };
        let nav: Vec<Element<'_, Message>> = (0..5)
            .map(|i| nav_button(NAV_CODES[i], NAV_LABELS[i], i, self.tab, collapsed))
            .collect();
        let nav_hint: Element<'_, Message> = if collapsed {
            space::vertical().height(Length::Fixed(6.0)).into()
        } else {
            container(label("ĐIỀU HƯỚNG")).padding([18, 4]).into()
        };

        let footer: Element<'_, Message> = if collapsed {
            column![
                btn_small_secondary("Lệnh", Message::PaletteOpen),
                btn_small_secondary(
                    if self.dark_theme { "Sáng" } else { "Tối" },
                    Message::ToggleTheme,
                ),
                btn_small_secondary("Cài", Message::ToggleSettingsPanel),
                btn_small_secondary("Ẩn", Message::HideToTray),
            ]
            .spacing(5)
            .align_x(iced::alignment::Horizontal::Center)
            .into()
        } else {
            let update_label = match &self.update_latest {
                Some(lat) => format!("⬆ Bản mới v{lat}"),
                None => "Kiểm tra cập nhật".to_string(),
            };
            column![
                row![
                    btn_small_secondary(
                        if self.dark_theme {
                            "Giao diện sáng"
                        } else {
                            "Giao diện tối"
                        },
                        Message::ToggleTheme,
                    ),
                    btn_small_secondary("Cài đặt", Message::ToggleSettingsPanel),
                ]
                .spacing(4),
                row![
                    btn_small_secondary(&update_label, Message::CheckUpdate),
                    btn_small_secondary("Ẩn tray", Message::HideToTray),
                ]
                .spacing(4),
                text("Ctrl+K bảng lệnh · Ctrl+B thu gọn")
                    .size(10)
                    .color(pal().dim),
            ]
            .spacing(6)
            .into()
        };

        container(
            column![
                header,
                nav_hint,
                column(nav).spacing(2),
                space::vertical(),
                footer,
            ]
            .spacing(2),
        )
        .width(Length::Fixed(width))
        .height(Length::Fill)
        .padding(if collapsed { 8 } else { 14 })
        .style(sidebar_style)
        .into()
    }

    // Lớp toast stack (góc dưới-phải): hiển thị tĩnh, không hiệu ứng trượt/mờ.
    fn toast_layer(&self) -> Element<'_, Message> {
        let mut items: Vec<Element<'_, Message>> = Vec::new();
        for t in self.toasts.iter() {
            let (icon, kc) = match t.kind {
                ToastKind::Success => ("✓", pal().success),
                ToastKind::Warn => ("!", pal().warn),
                ToastKind::Error => ("✕", pal().danger),
                ToastKind::Info => ("i", pal().accent),
            };
            let bg = pal().card;
            let fg = pal().text;
            let muted = pal().muted;
            let border_col = with_alpha(kc, 0.55);
            let icon_bg = kc;
            // Nền badge là màu trạng thái (sáng ở dark theme) → chữ tối; light theme → trắng.
            let icon_fg = if DARK_MODE.load(Ordering::Relaxed) {
                pal().bg_bottom
            } else {
                Color::WHITE
            };
            let action_btn: Element<'_, Message> = match t.action.as_ref() {
                Some((label, _)) => btn_small_secondary(*label, Message::ToastAction(t.id)),
                None => space::horizontal().width(0).into(),
            };
            let card_el = container(
                row![
                    container(
                        text(icon)
                            .size(12)
                            .color(icon_fg)
                            .font(bold())
                    )
                    .width(22)
                    .height(22)
                    .center_x(22)
                    .center_y(22)
                    .style(move |_| container::Style {
                        background: Some(icon_bg.into()),
                        border: Border {
                            radius: 99.0.into(),
                            ..Default::default()
                        },
                        ..Default::default()
                    }),
                    column![
                        text(t.title.clone()).size(12).color(fg).font(bold()),
                        text(t.body.clone()).size(11).color(muted).line_height(1.3),
                    ]
                    .spacing(1)
                    .width(Length::Fill),
                    action_btn,
                    btn_tiny("✕", Message::ToastDismiss(t.id)),
                ]
                .spacing(10)
                .align_y(iced::Center),
            )
            .padding([10, 12])
            .width(Length::Fixed(350.0))
            .style(move |_| container::Style {
                background: Some(bg.into()),
                border: Border {
                    color: border_col,
                    width: 1.0,
                    radius: 12.0.into(),
                },
                shadow: Shadow {
                    color: with_alpha(Color::BLACK, 0.20),
                    offset: Vector::new(0.0, 6.0),
                    blur_radius: 18.0,
                },
                ..Default::default()
            });
            // opaque: click vào thân toast không xuyên xuống widget bên dưới;
            // phần trong suốt ngoài card vẫn xuyên như bình thường.
            items.push(opaque(card_el).into());
        }
        container(
            column(items)
                .spacing(8)
                .width(Length::Fill)
                .align_x(iced::alignment::Horizontal::Right),
        )
        .width(Length::Fill)
        .height(Length::Fill)
        .padding([16, 22])
        .align_y(iced::alignment::Vertical::Bottom)
        .into()
    }

    // Bảng lệnh Ctrl+K: overlay tĩnh (không animation), gõ không dấu vẫn tìm được.
    fn palette_overlay(&self) -> Element<'_, Message> {
        self.palette_body()
    }

    fn palette_body(&self) -> Element<'_, Message> {
        let backdrop = mouse_area(
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fill)
                .style(move |_| container::Style {
                    background: Some(with_alpha(pal().scrim, 0.55).into()),
                    ..Default::default()
                }),
        )
        .on_press(Message::PaletteClose);

        let results = palette_filter(&self.palette_query);
        let sel = self.palette_index.min(results.len().saturating_sub(1));
        let mut rows: Vec<Element<'_, Message>> = Vec::new();
        if results.is_empty() {
            rows.push(
                container(
                    text("Không tìm thấy lệnh phù hợp — thử “tối ưu”, “sáng”, “cập nhật”…")
                        .size(12)
                        .color(pal().muted),
                )
                .padding([18, 10])
                .into(),
            );
        } else {
            for (i, cmd) in results.iter().enumerate() {
                let is_sel = i == sel;
                let key_el: Element<'static, Message> = if cmd.keys.is_empty() {
                    space::horizontal().width(0).into()
                } else {
                    container(
                        text(cmd.keys)
                            .size(10)
                            .color(if is_sel { pal().primary } else { pal().dim })
                            .font(bold()),
                    )
                    .padding([3, 6])
                    .style(kbd_style)
                    .into()
                };
                let row_el = button(
                    row![
                        container(
                            text(cmd.group)
                                .size(10)
                                .color(if is_sel { pal().primary } else { pal().dim })
                                .font(bold())
                        )
                        .width(Length::Fixed(84.0)),
                        text(cmd.title)
                            .size(13)
                            .color(if is_sel {
                                pal().text
                            } else {
                                pal().muted
                            })
                            .font(if is_sel { bold() } else { Font::default() }),
                        space::horizontal(),
                        key_el,
                    ]
                    .spacing(10)
                    .align_y(iced::Center)
                    .width(Length::Fill),
                )
                .on_press(Message::PaletteCommand(cmd.id))
                .padding([8, 10])
                .width(Length::Fill)
                .style(move |_theme, status| palette_item_style(is_sel, status))
                .into();
                rows.push(row_el);
            }
        }

        let card = container(
            column![
                row![
                    label_colored("BẢNG LỆNH", pal().primary),
                    space::horizontal(),
                    text("Ctrl+K hoặc Esc để đóng")
                        .size(11)
                        .color(pal().dim),
                ]
                .align_y(iced::Center),
                text_input("Gõ lệnh: tối ưu, sáng/tối, cập nhật, thu gọn…", &self.palette_query)
                    .id("palette-input")
                    .on_input(Message::PaletteQuery)
                    .padding([10, 12])
                    .size(14)
                    .style(input_style),
                container(space::horizontal())
                    .width(Length::Fill)
                    .height(Length::Fixed(1.0))
                    .style(divider_style),
                column(rows).spacing(3),
                container(space::horizontal())
                    .width(Length::Fill)
                    .height(Length::Fixed(1.0))
                    .style(divider_style),
                text("↑ ↓ chọn · Enter chạy · Esc đóng · gõ không dấu vẫn tìm được")
                    .size(11)
                    .color(pal().dim),
            ]
            .spacing(9),
        )
        .width(Length::Fixed(560.0))
        .padding(14)
        .style(move |_| palette_card_style());

        let holder = container(opaque(card))
            .width(Length::Fill)
            .height(Length::Fill)
            .padding(Padding {
                top: 74.0,
                ..Padding::ZERO
            })
            .align_x(iced::alignment::Horizontal::Center)
            .align_y(iced::alignment::Vertical::Top);

        stack(vec![backdrop.into(), holder.into()])
            .width(Length::Fill)
            .height(Length::Fill)
            .into()
    }

    fn view_header(&self) -> Element<'_, Message> {
        let ver_color = if self.backend_ok { pal().success } else { pal().warn };
        let admin_color = if self.is_admin { pal().success } else { pal().warn };
        let mut chip_items: Vec<Element<'static, Message>> = vec![
            chip(&format!("Backend {}", self.backend_version), ver_color),
            chip(
                if self.is_admin { "Admin" } else { "Quyền thường" },
                admin_color,
            ),
        ];
        if let Some(lat) = &self.update_latest {
            chip_items.push(chip(&format!("⬆ v{lat}"), pal().accent));
        }
        if !self.is_admin {
            chip_items.push(btn_admin("Chạy Admin", Message::ElevateAdmin));
        }
        let chips = row(chip_items).spacing(8).align_y(iced::Center);

        // Tiêu đề gọn, không nền/banner — chỉ còn chữ + trạng thái.
        container(
            column![
                row![
                    text(TAB_TITLES[self.tab]).size(21).color(pal().text).font(bold()),
                    space::horizontal(),
                    chips,
                ]
                .align_y(iced::Center),
                text(TAB_SUBS[self.tab]).size(11).color(pal().muted),
            ]
            .spacing(2),
        )
        .width(Length::Fill)
        .padding([0, 4])
        .into()
    }

    fn view_activity(&self) -> Element<'_, Message> {
        let status = if self.download_paused {
            "Đã tạm dừng"
        } else if self.busy && self.pending == Some("download_start") {
            "Đang tải…"
        } else if self.busy {
            "Đang xử lý…"
        } else {
            "Sẵn sàng"
        };
        let pct = format!("{:.0}%", self.progress.clamp(0.0, 100.0));
        let status_color = if self.busy { pal().primary } else { pal().text };
        let detail = if self.detail.is_empty() {
            "Chưa có tác vụ nào."
        } else {
            self.detail.as_str()
        };
        let mut action_btns: Vec<Element<'_, Message>> = Vec::new();
        if self.busy && self.pending == Some("download_start") {
            action_btns.push(btn_small_secondary(
                if self.download_paused {
                    "▶ Tiếp tục"
                } else {
                    "⏸ Tạm dừng"
                },
                Message::TogglePauseDownload,
            ));
            action_btns.push(btn_small_danger("✕ Hủy", Message::CancelDownload));
        }
        action_btns.push(btn_small_secondary("Lưu log", Message::SaveLog));
        let queue_el: Element<'_, Message> = if self.download_queue.is_empty() {
            space::vertical().height(Length::Fixed(0.0)).into()
        } else {
            let qlen = self.download_queue.len();
            let mut q_rows: Vec<Element<'_, Message>> = Vec::new();
            for (i, j) in self.download_queue.iter().enumerate() {
                let name = if j.label.trim().is_empty() {
                    short_url(&j.url, 24)
                } else {
                    format!("{} · {}", short_url(j.label.trim(), 10), short_url(&j.url, 14))
                };
                let mut btns: Vec<Element<'_, Message>> = Vec::new();
                if i > 0 {
                    btns.push(btn_tiny("↑", Message::MoveQueueUp(j.id)));
                }
                if i + 1 < qlen {
                    btns.push(btn_tiny("↓", Message::MoveQueueDown(j.id)));
                }
                btns.push(btn_tiny("✕", Message::RemoveQueueItem(j.id)));
                // Panel phải chỉ ~190px ở 980px: text 1 dòng đầy đủ, nút xuống dòng dưới.
                q_rows.push(
                    column![
                        text(format!("{}. {}", i + 1, name))
                            .size(11)
                            .color(pal().muted)
                            .width(Length::Fill),
                        row(btns).spacing(2),
                    ]
                    .spacing(2)
                    .width(Length::Fill)
                    .into(),
                );
            }
            let qh = (qlen as f32 * 54.0).clamp(54.0, 170.0);
            column![
                row![
                    label_colored(&format!("HÀNG ĐỢI · {qlen}"), pal().primary),
                    space::horizontal(),
                    btn_small_secondary("Xoá hết", Message::ClearQueue),
                ]
                .align_y(iced::Center),
                scrollable(column(q_rows).spacing(4).width(Length::Fill))
                    .height(Length::Fixed(qh)),
            ]
            .spacing(4)
            .into()
        };
        let history_el: Element<'_, Message> = if self.download_history.is_empty() {
            column![
                row![
                    label_colored("LỊCH SỬ TẢI", pal().primary),
                    space::horizontal(),
                ]
                .align_y(iced::Center),
                text("Chưa có lịch sử tải — link tải xong/lỗi sẽ hiện ở đây kèm nút Thử lại / Mở.")
                    .size(11)
                    .color(pal().dim)
                    .line_height(1.3),
            ]
            .spacing(4)
            .into()
        } else {
            let mut items: Vec<Element<'_, Message>> = Vec::new();
            for it in self.download_history.iter() {
                let (icon, status_label, color) = match it.status.as_str() {
                    "ok" => ("✓", "Xong", pal().success),
                    "cancelled" => ("■", "Đã huỷ", pal().warn),
                    "error" => ("✕", "Lỗi", pal().danger),
                    _ => ("•", "Không rõ", pal().muted),
                };
                let mut lab = it.label.clone();
                if lab.chars().count() > 14 {
                    lab = format!("{}…", lab.chars().take(13).collect::<String>());
                }
                let mut row_items: Vec<Element<'_, Message>> = Vec::new();
                if let Some(file) = &it.file {
                    row_items.push(btn_tiny("Mở", Message::OpenPath(file.clone())));
                }
                if let Some(job) = &it.job {
                    // Gửi kèm job thay vì index để không tải nhầm khi lịch sử đổi giữa chừng.
                    row_items.push(btn_tiny("↻", Message::RetryJob(job.clone())));
                }
                // Panel phải ~190px ở 980px: dòng trạng thái chiếm full width, nút xuống dưới
                // để không bị scrollable cắt mất nút Mở/↻.
                let mut col_items: Vec<Element<'_, Message>> = vec![text(format!(
                    "{icon} {status_label} · {lab} · {}",
                    it.time
                ))
                .size(11)
                .color(color)
                .width(Length::Fill)
                .into()];
                if !row_items.is_empty() {
                    col_items.push(row(row_items).spacing(4).into());
                }
                items.push(column(col_items).spacing(2).width(Length::Fill).into());
            }
            let hh = (items.len() as f32 * 56.0).clamp(56.0, 190.0);
            column![
                row![
                    label_colored("LỊCH SỬ TẢI", pal().primary),
                    space::horizontal(),
                    btn_tiny("Xoá lịch sử", Message::ClearHistory),
                ]
                .align_y(iced::Center),
                scrollable(column(items).spacing(4).width(Length::Fill))
                    .height(Length::Fixed(hh)),
            ]
            .spacing(4)
            .into()
        };
        let active_el: Element<'_, Message> = if self.busy && self.pending == Some("download_start") {
            match &self.current_job {
                Some(job) => text(format!(
                    "Đang tải: {} · {}",
                    short_url(job.label.trim(), 24),
                    short_url(&job.url, 36)
                ))
                .size(11)
                .color(pal().dim)
                .into(),
                None => space::vertical().height(Length::Fixed(0.0)).into(),
            }
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };
        let retry_el: Element<'_, Message> = if let Some(due) = self.retry_due {
            let left = due.saturating_duration_since(Instant::now()).as_secs_f32();
            text(format!(
                "↻ Sẽ tự thử lại sau {:.1}s (lần {}/{})",
                left.max(0.0),
                self.retry_attempt,
                MAX_DOWNLOAD_RETRIES
            ))
            .size(11)
            .color(pal().warn)
            .font(bold())
            .into()
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };
        let error_el: Element<'_, Message> = if let Some((msg, job)) = &self.last_error {
            let mut ebtns: Vec<Element<'_, Message>> = Vec::new();
            if let Some(j) = job {
                ebtns.push(btn_tiny("↻ Thử lại", Message::RetryJob(j.clone())));
            }
            ebtns.push(btn_tiny("Bỏ qua", Message::DismissError));
            container(
                column![
                    text("LỖI TẢI GẦN NHẤT")
                        .size(10)
                        .color(pal().danger)
                        .font(bold()),
                    text(msg.clone()).size(11).color(pal().text).line_height(1.3),
                    row(ebtns).spacing(4),
                ]
                .spacing(4),
            )
            .padding([8, 10])
            .width(Length::Fill)
            .style(|_| container::Style {
                background: Some(with_alpha(pal().danger, 0.08).into()),
                border: Border {
                    color: with_alpha(pal().danger, 0.35),
                    width: 1.0,
                    radius: 10.0.into(),
                },
                ..Default::default()
            })
            .into()
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };
        let (disk_label, disk_low) = free_disk_info();

        let log_items: Vec<Element<'_, Message>> = self
            .log
            .iter()
            .map(|line| {
                text(line.as_str())
                    .size(12)
                    .color(log_color(line))
                    .line_height(1.4)
                    .into()
            })
            .collect();
        let log_box: Element<'_, Message> = if log_items.is_empty() {
            text("Chưa có hoạt động.").size(12).color(pal().dim).into()
        } else {
            scrollable(column(log_items).spacing(7).width(Length::Fill))
                .height(Length::Fixed(160.0))
                .into()
        };

        // Cuộn toàn bộ panel phải: ở cửa sổ tối thiểu 980×620 (có queue +
        // history + lỗi/retry) mọi khối vẫn truy cập được, không bị cắt/chen mất.
        container(
            scrollable(
                column![
                    label_colored("TRẠNG THÁI", pal().primary),
                    // Nút thao tác xuống dòng riêng để không tràn panel hẹp 190px.
                    row(action_btns).spacing(4).align_y(iced::Center),
                    row![
                        text(status).size(17).color(status_color).font(bold()),
                        space::horizontal(),
                        text(pct).size(24).color(pal().primary).font(bold()),
                    ]
                    .align_y(iced::Center),
                    progress_bar(0.0..=100.0, self.progress)
                        .girth(7)
                        .style(progress_style),
                    active_el,
                    text(detail).size(12).color(pal().muted),
                    retry_el,
                    error_el,
                    text(disk_label)
                        .size(11)
                        .color(if disk_low { pal().warn } else { pal().dim }),
                    queue_el,
                    history_el,
                    container(space::horizontal())
                        .width(Length::Fill)
                        .height(Length::Fixed(1.0))
                        .style(divider_style),
                    label_colored("NHẬT KÝ", pal().primary),
                    log_box,
                ]
                .spacing(11)
                .width(Length::Fill),
            )
            .height(Length::Fill),
        )
        .width(Length::FillPortion(4))
        .height(Length::Fill)
        .padding(20)
        .style(card_style)
        .into()
    }

    fn view_download(&self) -> Element<'_, Message> {
        let mut options: Vec<Element<'_, Message>> = Vec::new();
        if self.mode == 0 {
            let labels = AUDIO_LABELS;
            options.push(
                row![
                    format_pill(labels[0], 0, self.audio_format, false),
                    format_pill(labels[1], 1, self.audio_format, false),
                    format_pill(labels[2], 2, self.audio_format, false),
                ]
                .spacing(8)
                .into(),
            );
            options.push(
                row![
                    format_pill(labels[3], 3, self.audio_format, false),
                    format_pill(labels[4], 4, self.audio_format, false),
                ]
                .spacing(8)
                .into(),
            );
        } else if !self.video_choices.is_empty() {
            let mut idx = 0usize;
            for chunk in self.video_choices.chunks(3) {
                let mut row_items: Vec<Element<'static, Message>> = Vec::new();
                for (lab, _fid) in chunk {
                    row_items.push(format_pill(lab, idx, self.video_quality, true));
                    idx += 1;
                }
                options.push(row(row_items).spacing(8).into());
            }
        } else {
            let labels = VIDEO_LABELS;
            options.push(
                row![
                    format_pill(labels[0], 0, self.video_quality, true),
                    format_pill(labels[1], 1, self.video_quality, true),
                    format_pill(labels[2], 2, self.video_quality, true),
                ]
                .spacing(8)
                .into(),
            );
            options.push(
                row![
                    format_pill(labels[3], 3, self.video_quality, true),
                    format_pill(labels[4], 4, self.video_quality, true),
                    format_pill(labels[5], 5, self.video_quality, true),
                ]
                .spacing(8)
                .into(),
            );
        }

        let probe_el: Element<'_, Message> = if self.probe_inflight_url.is_some() {
            container(
                text("Đang phân tích link…")
                    .size(12)
                    .color(pal().cyan),
            )
            .padding([8, 11])
            .width(Length::Fill)
            .style(inner_card_style)
            .into()
        } else if self.probe_title.is_empty() {
            space::vertical().height(Length::Fixed(0.0)).into()
        } else {
            let extra: Element<'_, Message> = if self.video_choices.is_empty() {
                space::horizontal().width(0).into()
            } else {
                text(format!("· {} chất lượng tìm thấy", self.video_choices.len()))
                    .size(11)
                    .color(pal().dim)
                    .into()
            };
            container(
                row![
                    text(format!("✓ {}", self.probe_title))
                        .size(12)
                        .color(pal().primary)
                        .font(bold()),
                    extra,
                ]
                .spacing(8)
                .align_y(iced::Center),
            )
            .padding([8, 11])
            .width(Length::Fill)
            .style(inner_card_style)
            .into()
        };

        let clip_el: Element<'_, Message> = if let Some(u) = &self.clipboard_suggest {
            container(
                row![
                    label_colored("CLIPBOARD", pal().primary),
                    text(short_url(u, 44))
                        .size(12)
                        .color(pal().text),
                    space::horizontal(),
                    btn_tiny("Dùng link này", Message::UseClipboardSuggestion),
                    btn_tiny("✕", Message::DismissClipboardSuggestion),
                ]
                .spacing(8)
                .align_y(iced::Center),
            )
            .padding([7, 10])
            .width(Length::Fill)
            .style(inner_card_style)
            .into()
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };

        let drop_el: Element<'_, Message> = if self.file_hover {
            container(
                text("Thả file .txt để thêm danh sách link vào hàng đợi")
                    .size(12)
                    .color(pal().primary)
                    .font(bold()),
            )
            .padding([9, 12])
            .width(Length::Fill)
            .style(|_| container::Style {
                background: Some(with_alpha(pal().accent, 0.12).into()),
                border: Border {
                    color: pal().accent,
                    width: 1.0,
                    radius: 10.0.into(),
                },
                ..Default::default()
            })
            .into()
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };

        let subs_lang_el: Element<'_, Message> = if self.dl_subs {
            row![
                text("Ngôn ngữ phụ đề").size(11).color(pal().muted),
                text_input("vi.*,en.*", &self.sub_langs)
                    .on_input(Message::SubLangs)
                    .padding([7, 10])
                    .size(12)
                    .style(input_style),
            ]
            .spacing(8)
            .align_y(iced::Center)
            .into()
        } else {
            space::vertical().height(Length::Fixed(0.0)).into()
        };

        let link_card = card(column![
            label("NGUỒN TẢI"),
            text("Dán URL video hoặc playlist — tool tự động phân tích")
                .size(14)
                .color(pal().text)
                .font(bold()),
            row![
                text_input("https://www.youtube.com/watch?v=…", &self.url)
                    .on_input(Message::Url)
                    .on_submit(Message::ProbeUrl)
                    .padding([11, 13])
                    .size(14)
                    .style(input_style),
                btn_secondary("Dán", Message::PasteUrl),
            ]
            .spacing(8)
            .align_y(iced::Center),
            text("Mẹo: dán link, bấm Dán / Ctrl+V, hoặc kéo-thả file .txt chứa danh sách link vào cửa sổ.")
                .size(11)
                .color(pal().dim),
            clip_el,
            probe_el,
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fixed(1.0))
                .style(divider_style),
            label("ĐỊNH DẠNG"),
            row![
                mode_pill("Nhạc", 0, self.mode),
                mode_pill("Video", 1, self.mode),
            ]
            .spacing(6),
            column(options).spacing(8),
            label("TÙY CHỌN NÂNG CAO"),
            row![
                opt_check("Tải cả playlist", self.dl_playlist, Message::ToggleDlPlaylist),
                opt_check("Cookie trình duyệt", self.dl_cookies, Message::ToggleDlCookies),
            ]
            .spacing(18),
            row![
                opt_check("Cắt quảng cáo (SponsorBlock)", self.dl_sponsorblock, Message::ToggleDlSponsor),
            ]
            .spacing(18),
            row![
                opt_check("Phụ đề + chapters (video)", self.dl_subs, Message::ToggleDlSubs),
                opt_check("PO Token (YouTube)", self.dl_pot, Message::ToggleDlPot),
            ]
            .spacing(18),
            subs_lang_el,
            row![
                btn_primary("Bắt đầu tải", Message::StartDownload),
                btn_secondary("Mở thư mục tải", Message::OpenDownloads),
            ]
            .spacing(8),
        ]
        .spacing(12));

        let notes_left = column![
            label("GHI CHÚ"),
            tip_line("YouTube cần Deno để giải JS challenge — đã kèm sẵn trong backend."),
            tip_line("MP3 cần FFmpeg — backend tự dùng bản đã cài, thiếu sẽ tự tải."),
            tip_line("Hàng đợi & lịch sử tải tự lưu; ẩn xuống tray để chạy nền."),
            tip_line("FLAC/WAV được chuyển từ nguồn lossy nên không tốt hơn bản gốc."),
            tip_line("Video 4K/2K cần VLC để phát — file tải về nằm trong Toolbox Downloads."),
        ]
        .spacing(7)
        .width(Length::FillPortion(1));
        let notes_right = column![
            label("GIẢI THÍCH THUẬT NGỮ"),
            glossary_item(
                "Cookie trình duyệt",
                "Mượn phiên đăng nhập sẵn có của Edge để tải video cần đăng nhập, giới hạn tuổi, video riêng tư hoặc TikTok bị chặn. Không bật nếu tải video công khai bình thường.",
            ),
            glossary_item(
                "Cắt quảng cáo (SponsorBlock)",
                "Dùng dữ liệu cộng đồng SponsorBlock để cắt bỏ đoạn tài trợ/quảng cáo trong video và nhúng chapters (mục lục chương) vào file.",
            ),
            glossary_item(
                "Phụ đề + chapters",
                "Chapters là mục lục chương của video; phụ đề là file chữ (sub). Ở chế độ Video, app tải phụ đề theo ngôn ngữ chọn, chuyển .srt và nhúng vào video.",
            ),
            glossary_item(
                "PO Token (YouTube)",
                "Token chống bot của YouTube, dùng khi tải nhiều video. Cần plugin đặt trong important_library\\yt-dlp-plugins; chưa có plugin thì app tự bỏ qua.",
            ),
        ]
        .spacing(7)
        .width(Length::FillPortion(1));
        // Ghi chú + thuật ngữ ẩn mặc định (progressive disclosure) để tab gọn, không phải cuộn.
        let notes_toggle: Element<'_, Message> = if self.show_notes {
            let tips = card(
                row![notes_left, notes_right]
                    .spacing(18)
                    .width(Length::Fill),
            );
            column![
                row![
                    btn_small_secondary("Ẩn ghi chú & thuật ngữ", Message::ToggleNotes),
                    text(format!("{} mục — bấm để thu gọn", DL_NOTES_COUNT))
                        .size(11)
                        .color(pal().dim)
                        .width(Length::Fill),
                ]
                .spacing(10)
                .align_y(iced::Center),
                tips,
            ]
            .spacing(8)
            .into()
        } else {
            row![
                btn_small_secondary(
                    format!("Ghi chú & thuật ngữ ({} mục)", DL_NOTES_COUNT),
                    Message::ToggleNotes,
                ),
                text("YouTube, FFmpeg, cookie, SponsorBlock, PO Token…")
                    .size(11)
                    .color(pal().dim)
                    .width(Length::Fill),
            ]
            .spacing(10)
            .align_y(iced::Center)
            .into()
        };

        self.two_col(
            column![drop_el, link_card, notes_toggle].spacing(12).into(),
            self.view_activity(),
        )
    }

    fn view_apps(&self) -> Element<'_, Message> {
        let mut col1: Vec<Element<'_, Message>> = Vec::new();
        let mut col2: Vec<Element<'_, Message>> = Vec::new();
        for (group_key, group_label) in APP_GROUPS {
            let mut group_rows: Vec<Element<'_, Message>> = Vec::new();
            for (i, (name, _key, g)) in APPS.iter().enumerate() {
                if *g == group_key {
                    group_rows.push(app_row(i, name, self.apps[i]));
                }
            }
            let block: Element<'_, Message> = column![
                container(label_colored(group_label, pal().primary)).padding([4, 2]),
                column(group_rows).spacing(2),
            ]
            .spacing(4)
            .into();
            if group_key == "browser" || group_key == "chat" {
                col1.push(block);
            } else {
                col2.push(block);
            }
        }

        let count = self.apps.iter().filter(|x| **x).count();
        let apps_card = card(column![
            row![
                column![
                    label("ỨNG DỤNG CHÍNH THỨC"),
                    text("Tick ứng dụng cần tải — link lấy từ nguồn phát hành chính thức")
                        .size(12)
                        .color(pal().muted),
                ]
                .spacing(4),
                space::horizontal(),
                text(format!("Đã chọn {count}/{}", APPS.len()))
                    .size(12)
                    .color(if count > 0 { pal().primary } else { pal().dim })
                    .font(bold()),
            ]
            .align_y(iced::Center),
            row![
                column(col1).spacing(14).width(Length::FillPortion(1)),
                column(col2).spacing(14).width(Length::FillPortion(1)),
            ]
            .spacing(20),
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fixed(1.0))
                .style(divider_style),
            row![
                btn_primary(
                    format!("Tải & cài đã chọn ({count})"),
                    Message::DownloadApps
                ),
                btn_small_secondary("Chọn tất cả", Message::AppsSelectAll),
                btn_small_secondary("Bỏ chọn", Message::AppsClear),
            ]
            .spacing(8)
            .align_y(iced::Center),
            row![btn_small_secondary("Mở thư mục tải", Message::OpenAppsDir)]
                .align_y(iced::Center),
            column![
                tip_line("File cài đặt được tải về rồi chạy — chỉ tick ứng dụng bạn tin dùng."),
                tip_line("EVKey tải dạng zip portable, giải nén và chạy bản x64."),
                tip_line("App đã có sẵn trong thư mục tải sẽ được dùng lại, không tải trùng."),
            ]
            .spacing(5),
        ]
        .spacing(14));

        self.two_col(column![apps_card].into(), self.view_activity())
    }

    fn view_activate(&self) -> Element<'_, Message> {
        let win_color = if !self.win_known {
            pal().warn
        } else if self.win_ok {
            pal().success
        } else {
            pal().danger
        };
        let off_color = match self.off_ok {
            Some(true) => pal().success,
            Some(false) => pal().danger,
            None => pal().warn,
        };

        let status_card = card(column![
            row![
                label("TRẠNG THÁI HIỆN TẠI"),
                space::horizontal(),
                btn_secondary("Kiểm tra lại", Message::RefreshStatus),
            ]
            .align_y(iced::Center),
            container(
                column({
                    let mut items: Vec<Element<'_, Message>> = vec![
                        status_row("Windows", &self.win_text, win_color),
                        status_row("Office", &self.off_text, off_color),
                    ];
                    if !self.off_detail.is_empty() {
                        items.push(
                            text(self.off_detail.as_str())
                                .size(11)
                                .color(pal().dim)
                                .into(),
                        );
                    }
                    items
                })
                .spacing(9),
            )
            .padding(14)
            .width(Length::Fill)
            .style(inner_card_style),
            if self.is_admin {
                tip_line("Đang chạy quyền Admin — có thể kích hoạt trực tiếp.")
            } else {
                tip_line(
                    "Chưa chạy Admin — nếu MAS không tự hiện UAC, hãy mở app bằng quyền Admin.",
                )
            },
        ]
        .spacing(12));

        let act_card = card(column![
            label("KÍCH HOẠT BẢN QUYỀN"),
            text("Dùng MAS (Microsoft Activation Scripts) — cần mạng và xác nhận UAC nếu được yêu cầu.")
                .size(12)
                .color(pal().muted),
            action_row(
                "Kích hoạt Windows vĩnh viễn qua HWID",
                "Kích hoạt Windows",
                Message::Activate("win"),
                true,
            ),
            action_row(
                "Kích hoạt Office 365/2019/2021/2024 qua Ohook",
                "Kích hoạt Office",
                Message::Activate("office"),
                false,
            ),
            action_row(
                "Kích hoạt đồng thời Windows + Office",
                "Kích hoạt cả hai",
                Message::Activate("both"),
                false,
            ),
        ]
        .spacing(12));

        let office_rows: Vec<Element<'_, Message>> = OFFICE_VERSIONS
            .iter()
            .map(|(key, name, desc)| {
                container(
                    row![
                        column![
                            text(*name).size(13).color(pal().text).font(bold()),
                            text(*desc).size(11).color(pal().muted),
                        ]
                        .spacing(2)
                        .width(Length::Fill),
                        btn_secondary("Tải về Desktop", Message::OfficeDownload(key)),
                    ]
                    .spacing(10)
                    .align_y(iced::Center),
                )
                .padding([8, 2])
                .width(Length::Fill)
                .into()
            })
            .collect();

        let office_card = card(column![
            label("BỘ CÀI OFFICE CHÍNH HÃNG"),
            text("Tải trực tiếp từ Microsoft CDN về Desktop (file .img — nhấp đúp để gắn ổ ảo rồi chạy Setup.exe)")
                .size(12)
                .color(pal().muted),
            column(office_rows).spacing(8),
        ]
        .spacing(12));

        self.two_col(
            column![status_card, act_card, office_card]
                .spacing(14)
                .into(),
            self.view_activity(),
        )
    }

    fn view_tweaks(&self) -> Element<'_, Message> {
        let half = TWEAKS.len() / 2;
        let bullet = |s: &str| -> Element<'static, Message> {
            row![
                text("•").size(11).color(pal().dim),
                text(s.to_string())
                    .size(11)
                    .color(pal().muted)
                    .line_height(1.25)
                    .width(Length::Fill),
            ]
            .spacing(6)
            .into()
        };
        let note_left: Vec<Element<'_, Message>> = TWEAKS[..half].iter().map(|(_id, name)| bullet(name)).collect();
        let note_right: Vec<Element<'_, Message>> = TWEAKS[half..].iter().map(|(_id, name)| bullet(name)).collect();
        let notes = column![
            field_label(&format!("GỒM {} MỤC", TWEAKS.len())),
            row![
                column(note_left).spacing(3).width(Length::FillPortion(1)),
                column(note_right).spacing(3).width(Length::FillPortion(1)),
            ]
            .spacing(18),
        ]
        .spacing(6);

        let tweak_card = card(column![
            row![
                label("TỐI ƯU AN TOÀN"),
                space::horizontal(),
                if self.is_admin {
                    chip("Sẵn sàng Admin", pal().success)
                } else {
                    chip("Cần quyền Admin", pal().warn)
                },
            ]
            .align_y(iced::Center),
            text(format!(
                "Một nút áp dụng {} tinh chỉnh an toàn — registry được snapshot để hoàn tác. Một số mục chỉ có hiệu lực trên Windows 11.",
                TWEAKS.len()
            ))
                .size(12)
                .color(pal().muted)
                .line_height(1.35),
            row![
                btn_primary("Tối ưu an toàn", Message::ApplyTweaks),
                btn_secondary("Hoàn tác", Message::UndoTweaks),
            ]
            .spacing(8),
            if matches!(self.confirm_action, Some("apply_tweaks")) {
                checkbox(self.restore_point)
                    .label("Tạo Restore Point trước khi áp dụng (có thể 30–60 giây)")
                    .size(15)
                    .text_size(12)
                    .style(checkbox_style)
            } else {
                checkbox(self.restore_point)
                    .label("Tạo Restore Point trước khi áp dụng (có thể 30–60 giây)")
                    .on_toggle(|_| Message::ToggleRestorePoint)
                    .size(15)
                    .text_size(12)
                    .style(checkbox_style)
            },
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fixed(1.0))
                .style(divider_style),
            notes,
        ]
        .spacing(12));

        let mut rp_rows: Vec<Element<'_, Message>> = Vec::new();
        let rp_locked = matches!(
            self.confirm_action,
            Some("restore_point") | Some("delete_restore_point")
        );
        for p in &self.restore_points {
            let seq = p.seq;
            let selected = self.restore_selected == Some(seq);
            let desc = if p.description.trim().is_empty() {
                "(không mô tả)"
            } else {
                p.description.trim()
            };
            let label_text = format!("#{} · {} · {}", p.seq, desc, p.time);
            let cb = checkbox(selected)
                .label(label_text)
                .size(15)
                .text_size(12)
                .style(checkbox_style);
            // Đang chờ xác nhận → bỏ on_toggle để checkbox hiển thị disabled thật sự.
            rp_rows.push(if rp_locked {
                cb.into()
            } else {
                cb.on_toggle(move |_| Message::SelectRestorePoint(seq))
                    .into()
            });
        }
        let rp_body: Element<'_, Message> = if !self.restore_error.is_empty() {
            text(self.restore_error.as_str())
                .size(12)
                .color(pal().danger)
                .into()
        } else if rp_rows.is_empty() {
            text("Chưa có điểm khôi phục nào — bật System Protection hoặc bấm Tạo Restore Point (cần Admin).")
                .size(12)
                .color(pal().muted)
                .into()
        } else {
            let h = (rp_rows.len() as f32 * 28.0).clamp(32.0, 132.0);
            scrollable(column(rp_rows).spacing(4).width(Length::Fill))
                .height(Length::Fixed(h))
                .into()
        };

        let tool_rows: Vec<Element<'_, Message>> = vec![
            action_row(
                "Quét các phân vùng EFI/Recovery đang gắn chữ cái ổ",
                "Quét ổ EFI",
                Message::EfiScan,
                false,
            ),
            action_row(
                "Ẩn chữ cái ổ EFI/Recovery (mountvol /D — không xoá dữ liệu)",
                "Ẩn ổ EFI/Recovery",
                Message::EfiHide,
                false,
            ),
            action_row(
                "Mở msconfig (Startup / Services / Boot)",
                "Mở msconfig",
                Message::TweakAction("msconfig"),
                false,
            ),
            action_row(
                "Tạo điểm khôi phục hệ thống ngay (cần Admin)",
                "Tạo Restore Point",
                Message::RestorePoint,
                false,
            ),
            action_row(
                "Dọn cache Windows Update (dừng dịch vụ, xoá cache, chạy lại)",
                "Dọn cache WU",
                Message::WuClean,
                false,
            ),
            action_row(
                "DISM StartComponentCleanup /ResetBase (WinSxS) + mở Disk Cleanup — có thể mất vài phút",
                "Dọn Disk Cleanup",
                Message::TweakAction("disk_cleanup"),
                false,
            ),
            action_row(
                "Xoá file tạm trong %TEMP%, %TMP% và C:\\Windows\\Temp (bỏ qua file đang mở)",
                "Xoá file tạm",
                Message::TweakAction("temp_cleanup"),
                false,
            ),
            action_row(
                "Đổi NTP sang pool.ntp.org, khởi động lại w32time và resync giờ",
                "Sửa NTP pool.ntp.org",
                Message::TweakAction("ntp_pool"),
                false,
            ),
        ];

        let tools_card = card(column![
            label("CÔNG CỤ"),
            text("Tác vụ hệ thống nâng cao — chạy riêng từng mục.")
                .size(12)
                .color(pal().muted),
            column(tool_rows).spacing(2),
            container(space::horizontal())
                .width(Length::Fill)
                .height(Length::Fixed(1.0))
                .style(divider_style),
            row![
                label_colored("ĐIỂM KHÔI PHỤC HỆ THỐNG", pal().primary),
                space::horizontal(),
                btn_small_secondary("Tải lại", Message::RefreshRestorePoints),
            ]
            .align_y(iced::Center),
            text("Windows System Restore — chọn 1 điểm rồi khôi phục hoặc xoá (cần Admin; khôi phục sẽ khởi động lại).")
                .size(12)
                .color(pal().muted),
            rp_body,
            row![
                btn_danger("Khôi phục điểm đã chọn", Message::ApplyRestorePoint),
                btn_secondary("Xoá điểm đã chọn", Message::DeleteRestorePoint),
            ]
            .spacing(8),
        ]
        .spacing(12));

        let mut left: Vec<Element<'_, Message>> = Vec::new();
        left.push(tweak_card);
        left.push(tools_card);
        self.two_col(column(left).spacing(12).into(), self.view_activity())
    }

    fn view_vnu(&self) -> Element<'_, Message> {
        let login_card = card(column![
            label("ĐĂNG NHẬP HỆ THỐNG ĐĂNG KÝ"),
            field_label("LINK ĐĂNG KÝ"),
            text_input("https://dangkyhoc.vnu.edu.vn/dang-nhap", &self.vnu_url)
                .on_input(Message::VnuUrl)
                .padding([10, 12])
                .size(13)
                .style(input_style),
            row![
                column![
                    field_label("TÀI KHOẢN"),
                    text_input("Mã sinh viên / tài khoản", &self.vnu_user)
                        .on_input(Message::VnuUser)
                        .padding([10, 12])
                        .size(13)
                        .style(input_style),
                ]
                .spacing(5)
                .width(Length::FillPortion(1)),
                column![
                    field_label("MẬT KHẨU"),
                    text_input("••••••••", &self.vnu_pw)
                        .on_input(Message::VnuPw)
                        .secure(true)
                        .on_submit(Message::VnuLogin)
                        .padding([10, 12])
                        .size(13)
                        .style(input_style),
                ]
                .spacing(5)
                .width(Length::FillPortion(1)),
            ]
            .spacing(10),
            row![
                btn_primary("Đăng nhập", Message::VnuLogin),
                btn_secondary("Mở trang đăng ký", Message::VnuOpen),
                btn_secondary("Xoá phiên", Message::VnuClear),
            ]
            .spacing(8),
            tip_line("Chỉ tự động điền form và đăng nhập — không tự động đăng ký học phần."),
        ]
        .spacing(11));

        let import_card = card(column![
            label("BẢNG LỚP ĐÃ CHỌN"),
            text("Mở trang \"Chọn môn học toàn trường\", nhấn Ctrl+S lưu HTML rồi trỏ tới file đó.")
                .size(12)
                .color(pal().muted),
            row![
                text_input("C:\\Users\\…\\Downloads\\bảng lớp.html", &self.vnu_html_path)
                    .on_input(Message::VnuHtmlPath)
                    .on_submit(Message::VnuImport)
                    .padding([10, 12])
                    .size(13)
                    .style(input_style),
                btn_secondary("Chọn file…", Message::PickVnuHtml),
                btn_primary("Đọc bảng lớp", Message::VnuImport),
            ]
            .spacing(8)
            .align_y(iced::Center),
        ]
        .spacing(11));

        let report_text = if self.vnu_report.is_empty() {
            "Chưa có dữ liệu. Đọc bảng lớp HTML để xem báo cáo trùng lịch, trùng mã học phần và tổng tín chỉ."
                .to_string()
        } else {
            self.vnu_report.clone()
        };
        let report_card = card(column![
            label("BÁO CÁO"),
            container(
                scrollable(
                    text(report_text)
                        .size(12)
                        .color(if self.vnu_report.is_empty() { pal().dim } else { pal().text })
                        .line_height(1.45)
                )
                .height(Length::Fixed(230.0))
                .width(Length::Fill)
            )
            .padding(14)
            .width(Length::Fill)
            .style(inner_card_style),
        ]
        .spacing(10));

        self.two_col(
            column![login_card, import_card, report_card]
                .spacing(14)
                .into(),
            self.view_activity(),
        )
    }

    fn two_col<'a>(
        &'a self,
        left: Element<'a, Message>,
        right: Element<'a, Message>,
    ) -> Element<'a, Message> {
        row![
            container(scrollable(left).height(Length::Fill))
                .width(Length::FillPortion(8))
                .height(Length::Fill),
            container(right)
                .width(Length::FillPortion(4))
                .height(Length::Fill),
        ]
        .spacing(16)
        .height(Length::Fill)
        .padding([12, 0])
        .into()
    }
}

// ── Small components ───────────────────────────────────────────────────────
fn bold() -> Font {
    Font {
        weight: iced::font::Weight::Bold,
        ..Default::default()
    }
}

struct BridgeProc {
    child: Child,
    stdin: ChildStdin,
    reader: BufReader<ChildStdout>,
}

fn bundled_python() -> Option<PathBuf> {
    // Cùng một resolver với backend_script (đã cache): Python luôn nằm cạnh script.
    let script = PathBuf::from(backend_script());
    script
        .parent()
        .map(|d| d.join("runtime").join("python").join("python.exe"))
        .filter(|p| p.is_file())
}

fn spawn_bridge_proc() -> Result<BridgeProc, String> {
    let dev_py = if cfg!(debug_assertions) {
        std::env::var("TOOLBOX_PYTHON")
            .ok()
            .filter(|s| !s.trim().is_empty())
            .map(PathBuf::from)
    } else {
        None
    };
    let py = match dev_py.or_else(bundled_python) {
        Some(p) => p,
        None => return Err("Không tìm thấy Python backend (runtime/python/python.exe)".to_string()),
    };
    let script = backend_script();
    if script.is_empty() || !Path::new(&script).is_absolute() {
        return Err("Backend chưa sẵn sàng hoặc chưa xác minh được (bundle/source-code).".to_string());
    }
    let mut cmd = Command::new(&py);
    cmd.args(["-I", "-B", "-X", "utf8", &script, "--bridge"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    if let Ok(exe) = std::env::current_exe() {
        // Backend dùng để updater thay đúng file exe đang chạy (kể cả exe đơn lẻ
        // nằm ngoài %LOCALAPPDATA%\Toolbox).
        cmd.env("TOOLBOX_EXE_PATH", exe);
    }
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Không chạy được Python backend: {e}"))?;
    BACKEND_PID.store(child.id(), Ordering::Relaxed);
    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| "Không mở được stdin của bridge".to_string())?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Không mở được stdout của bridge".to_string())?;
    Ok(BridgeProc {
        child,
        stdin,
        reader: BufReader::new(stdout),
    })
}

fn bridge_fail_line(id: u64, msg: &str) -> String {
    json!({ "__bridge_fail__": msg, "id": id }).to_string()
}

fn kill_bridge_proc(proc: &mut Option<BridgeProc>) {
    if let Some(mut bad) = proc.take() {
        // Diệt cả cây (python + yt-dlp/ffmpeg con) bằng taskkill System32.
        let pid_s = bad.child.id().to_string();
        let _ = Command::new(system32_exe("taskkill.exe"))
            .args(["/PID", &pid_s, "/T", "/F"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(0x0800_0000)
            .status();
        let _ = bad.child.kill();
        let _ = bad.child.wait();
    }
}

// Kill cả cây tiến trình Python bridge (kể cả yt-dlp/ffmpeg/installer con) khi
// watchdog quá hạn hoặc người dùng chọn Thoát ngay (buộc).
fn kill_backend_tree() -> bool {
    let pid = BACKEND_PID.load(Ordering::Relaxed);
    if pid == 0 {
        return false;
    }
    let ok = Command::new(system32_exe("taskkill.exe"))
        .args(["/PID", &pid.to_string(), "/T", "/F"])
        .creation_flags(0x0800_0000)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false);
    if ok {
        BACKEND_PID.store(0, Ordering::Relaxed);
    }
    ok
}

// Worker sở hữu MỘT tiến trình Python thường trú (`toolbox... --bridge`).
// Gửi request tuần tự, đọc từng dòng stdout tới sentinel `{"__bridge_end__": true}`
// (worker đổi thành "__DONE__" gửi UI). Nếu Python chết giữa chừng: báo lỗi
// cho UI và tự spawn lại ở request kế tiếp.
fn bridge_worker(cmd_rx: Receiver<String>, line_tx: Sender<String>) {
    let mut proc = spawn_bridge_proc().ok();
    while let Ok(req) = cmd_rx.recv() {
        let req_id = serde_json::from_str::<Value>(&req)
            .ok()
            .and_then(|v| v.get("id").and_then(|x| x.as_u64()))
            .unwrap_or(0);
        if proc.is_none() {
            match spawn_bridge_proc() {
                Ok(p) => proc = Some(p),
                Err(e) => {
                    let _ = line_tx.send(bridge_fail_line(req_id, &e));
                    continue;
                }
            }
        }
        let mut sent = false;
        let mut send_err: Option<String> = None;
        for _ in 0..2 {
            if proc.is_none() {
                match spawn_bridge_proc() {
                    Ok(p) => proc = Some(p),
                    Err(e) => {
                        send_err = Some(e);
                        break;
                    }
                }
            }
            let p = proc.as_mut().unwrap();
            let ok = writeln!(p.stdin, "{req}")
                .and_then(|_| p.stdin.flush())
                .is_ok();
            if ok {
                sent = true;
                break;
            }
            kill_bridge_proc(&mut proc);
        }
        if !sent {
            let msg =
                send_err.unwrap_or_else(|| "Không ghi được lệnh tới Python bridge".into());
            let _ = line_tx.send(bridge_fail_line(req_id, &msg));
            continue;
        }
        let mut done = false;
        let mut failure: Option<String> = None;
        loop {
            let p = proc.as_mut().unwrap();
            let mut line = String::new();
            match p.reader.read_line(&mut line) {
                Ok(0) => {
                    failure = Some("Tiến trình Python bridge dừng bất ngờ".into());
                    break;
                }
                Ok(_) => {
                    let trimmed = line.trim_end_matches(['\r', '\n']);
                    if trimmed.is_empty() {
                        continue;
                    }
                    if trimmed.starts_with("{\"__bridge_end__\"") {
                        done = true;
                        let end_id = serde_json::from_str::<Value>(trimmed)
                            .ok()
                            .and_then(|v| v.get("id").and_then(|x| x.as_u64()))
                            .unwrap_or(req_id);
                        let _ = line_tx.send(format!("__DONE__:{end_id}"));
                        break;
                    }
                    if line_tx.send(trimmed.to_string()).is_err() {
                        kill_bridge_proc(&mut proc);
                        return;
                    }
                }
                Err(e) => {
                    failure = Some(format!("Đọc stdout Python lỗi: {e}"));
                    break;
                }
            }
        }
        if !done {
            kill_bridge_proc(&mut proc);
            let _ = line_tx.send(bridge_fail_line(
                req_id,
                failure.as_deref().unwrap_or("Bridge Python dừng bất ngờ"),
            ));
        }
    }
    kill_bridge_proc(&mut proc);
}

static BACKEND_PID: AtomicU32 = AtomicU32::new(0);
static APP_BUSY: AtomicBool = AtomicBool::new(false);
static DARK_MODE: AtomicBool = AtomicBool::new(false);
static EXIT_REQUESTED: AtomicBool = AtomicBool::new(false);
static MAIN_HWND: AtomicIsize = AtomicIsize::new(0);
const MIN_WIN_W: i32 = 980;
const MIN_WIN_H: i32 = 620;

fn load_theme_pref(st: &Value) -> bool {
    st["dark"].as_bool().unwrap_or(false)
}

fn keyboard_shortcut(event: iced::keyboard::Event) -> Message {
    match event {
        iced::keyboard::Event::KeyPressed {
            key, modifiers, ..
        } if modifiers.control() => match key.as_ref() {
            iced::keyboard::Key::Character("1") => Message::Tab(0),
            iced::keyboard::Key::Character("2") => Message::Tab(1),
            iced::keyboard::Key::Character("3") => Message::Tab(2),
            iced::keyboard::Key::Character("4") => Message::Tab(3),
            iced::keyboard::Key::Character("5") => Message::Tab(4),
            iced::keyboard::Key::Character(c) if c.eq_ignore_ascii_case("s") => Message::SaveLog,
            iced::keyboard::Key::Character(c) if c.eq_ignore_ascii_case("d") => {
                Message::ToggleTheme
            }
            iced::keyboard::Key::Character(c) if c.eq_ignore_ascii_case("k") => {
                Message::PaletteOpen
            }
            iced::keyboard::Key::Character(c) if c.eq_ignore_ascii_case("b") => {
                Message::SidebarToggle
            }
            _ => Message::Noop,
        },
        iced::keyboard::Event::KeyPressed { key, .. }
            if matches!(
                key.as_ref(),
                iced::keyboard::Key::Named(iced::keyboard::key::Named::Escape)
            ) =>
        {
            Message::DismissOverlay
        }
        _ => Message::Noop,
    }
}

// Listener nhận MỌI event (kể cả event đã bị widget capture như Esc/Enter/mũi tên trong text_input).
fn global_listener(
    event: iced::Event,
    _status: iced::event::Status,
    _window: iced::window::Id,
) -> Option<Message> {
    if let iced::Event::Keyboard(ev) = event {
        match keyboard_shortcut(ev) {
            Message::Noop => None,
            msg => Some(msg),
        }
    } else {
        None
    }
}

fn palette_listener(
    event: iced::Event,
    _status: iced::event::Status,
    _window: iced::window::Id,
) -> Option<Message> {
    if let iced::Event::Keyboard(ev) = event {
        match palette_shortcut(ev) {
            Message::Noop => None,
            msg => Some(msg),
        }
    } else {
        None
    }
}

// Phím tắt khi bảng lệnh đang mở: chỉ chặn điều hướng/đóng, ký tự vẫn do text_input xử lý.
fn palette_shortcut(event: iced::keyboard::Event) -> Message {
    match event {
        iced::keyboard::Event::KeyPressed { key, modifiers, .. } => {
            if modifiers.control()
                && matches!(
                    key.as_ref(),
                    iced::keyboard::Key::Character(c) if c.eq_ignore_ascii_case("k")
                )
            {
                return Message::PaletteClose;
            }
            match key.as_ref() {
                iced::keyboard::Key::Named(iced::keyboard::key::Named::Escape) => {
                    Message::PaletteClose
                }
                iced::keyboard::Key::Named(iced::keyboard::key::Named::ArrowUp) => {
                    Message::PaletteMove(-1)
                }
                iced::keyboard::Key::Named(iced::keyboard::key::Named::ArrowDown) => {
                    Message::PaletteMove(1)
                }
                iced::keyboard::Key::Named(iced::keyboard::key::Named::Enter) => {
                    Message::PaletteExecute
                }
                _ => Message::Noop,
            }
        }
        _ => Message::Noop,
    }
}

// Gộp dấu tiếng Việt để tìm lệnh không cần gõ dấu ("toi uu" khớp "Tối ưu").
fn fold_vi(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.to_lowercase().chars() {
        if ('\u{0300}'..='\u{036f}').contains(&ch) {
            continue; // dấu tổ hợp NFD
        }
        let rep: &str = match ch {
            'à' | 'á' | 'ạ' | 'ả' | 'ã' | 'â' | 'ầ' | 'ấ' | 'ậ' | 'ẩ' | 'ẫ' | 'ă' | 'ằ'
            | 'ắ' | 'ặ' | 'ẳ' | 'ẵ' => "a",
            'è' | 'é' | 'ẹ' | 'ẻ' | 'ẽ' | 'ê' | 'ề' | 'ế' | 'ệ' | 'ể' | 'ễ' => "e",
            'ì' | 'í' | 'ị' | 'ỉ' | 'ĩ' => "i",
            'ò' | 'ó' | 'ọ' | 'ỏ' | 'õ' | 'ô' | 'ồ' | 'ố' | 'ộ' | 'ổ' | 'ỗ' | 'ơ' | 'ờ'
            | 'ớ' | 'ợ' | 'ở' | 'ỡ' => "o",
            'ù' | 'ú' | 'ụ' | 'ủ' | 'ũ' | 'ư' | 'ừ' | 'ứ' | 'ự' | 'ử' | 'ữ' => "u",
            'ỳ' | 'ý' | 'ỵ' | 'ỷ' | 'ỹ' => "y",
            'đ' => "d",
            _ => {
                out.push(ch);
                continue;
            }
        };
        out.push_str(rep);
    }
    out
}

fn palette_filter(query: &str) -> Vec<&'static PaletteCmd> {
    let q = fold_vi(query);
    let terms: Vec<&str> = q.split_whitespace().collect();
    let mut out: Vec<&'static PaletteCmd> = PALETTE_CMDS
        .iter()
        .filter(|c| {
            if terms.is_empty() {
                return true;
            }
            let hay = fold_vi(&format!("{} {} {} {}", c.title, c.group, c.keys, c.keywords));
            terms.iter().all(|t| hay.contains(t))
        })
        .take(PALETTE_ROWS)
        .collect();
    // Query rỗng chỉ lấy PALETTE_ROWS lệnh đầu (15 lệnh → close bị cắt);
    // luôn giữ lệnh "Đóng bảng lệnh" ở cuối để Esc/click đóng được từ palette.
    if terms.is_empty() && !out.iter().any(|c| c.id == "close") {
        if let Some(close) = PALETTE_CMDS.iter().find(|c| c.id == "close") {
            if out.len() >= PALETTE_ROWS {
                out.pop();
            }
            out.push(close);
        }
    }
    out
}

fn suspend_process_tree(root_pid: u32, pause: bool) -> bool {
    if root_pid == 0 {
        return false;
    }
    #[repr(C)]
    struct ProcessEntry32W {
        dw_size: u32,
        cnt_usage: u32,
        th32_process_id: u32,
        th32_default_heap_id: usize,
        th32_module_id: u32,
        cnt_threads: u32,
        th32_parent_process_id: u32,
        pc_pri_class_base: i32,
        dw_flags: u32,
        sz_exe_file: [u16; 260],
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> *mut std::ffi::c_void;
        fn Process32FirstW(
            snap: *mut std::ffi::c_void,
            entry: *mut ProcessEntry32W,
        ) -> i32;
        fn Process32NextW(
            snap: *mut std::ffi::c_void,
            entry: *mut ProcessEntry32W,
        ) -> i32;
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> *mut std::ffi::c_void;
        fn CloseHandle(h: *mut std::ffi::c_void) -> i32;
    }
    #[link(name = "ntdll")]
    unsafe extern "system" {
        fn NtSuspendProcess(h: *mut std::ffi::c_void) -> i32;
        fn NtResumeProcess(h: *mut std::ffi::c_void) -> i32;
    }
    const TH32CS_SNAPPROCESS: u32 = 0x2;
    const PROCESS_SUSPEND_RESUME: u32 = 0x0800;
    unsafe {
        let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snap.is_null() || snap as isize == -1 {
            return false;
        }
        let mut entry: ProcessEntry32W = std::mem::zeroed();
        entry.dw_size = std::mem::size_of::<ProcessEntry32W>() as u32;
        let mut pairs: Vec<(u32, u32)> = Vec::new();
        if Process32FirstW(snap, &mut entry) != 0 {
            loop {
                pairs.push((entry.th32_parent_process_id, entry.th32_process_id));
                if Process32NextW(snap, &mut entry) == 0 {
                    break;
                }
            }
        }
        CloseHandle(snap);
        let mut tree: Vec<u32> = Vec::new();
        let mut stack = vec![root_pid];
        while let Some(pid) = stack.pop() {
            if tree.contains(&pid) {
                continue;
            }
            tree.push(pid);
            for &(ppid, child) in &pairs {
                if ppid == pid && !tree.contains(&child) {
                    stack.push(child);
                }
            }
        }
        let order: Vec<u32> = if pause {
            tree.into_iter().rev().collect()
        } else {
            tree
        };
        let total = order.len();
        if total == 0 {
            return false;
        }
        let mut suspended: Vec<u32> = Vec::new();
        let mut all_ok = true;
        for pid in order {
            let h = OpenProcess(PROCESS_SUSPEND_RESUME, 0, pid);
            if h.is_null() {
                // Resume: PID đã thoát/không mở được coi như bỏ qua hợp lệ,
                // vẫn resume các PID còn lại và không báo lỗi giả lên UI.
                if pause {
                    all_ok = false;
                    break;
                }
                continue;
            }
            let status = if pause {
                NtSuspendProcess(h)
            } else {
                NtResumeProcess(h)
            };
            CloseHandle(h);
            if status != 0 {
                all_ok = false;
                if pause {
                    break;
                }
                continue;
            }
            if pause {
                suspended.push(pid);
            }
        }
        // Fail giữa chừng khi tạm dừng → resume lại các process đã suspend,
        // không để cây tiến trình bị treo dở.
        if !all_ok && pause {
            for pid in suspended {
                let h = OpenProcess(PROCESS_SUSPEND_RESUME, 0, pid);
                if !h.is_null() {
                    NtResumeProcess(h);
                    CloseHandle(h);
                }
            }
        }
        all_ok
    }
}

#[link(name = "shell32")]
unsafe extern "system" {
    fn ShellExecuteW(
        hwnd: *mut std::ffi::c_void,
        operation: *const u16,
        file: *const u16,
        parameters: *const u16,
        directory: *const u16,
        show_cmd: i32,
    ) -> *mut std::ffi::c_void;
}

// Một chỗ khai báo ShellExecuteW dùng chung cho mở file/thư mục và nâng quyền.
fn shell_execute_path_impl(operation: &str, target: &Path, show_cmd: i32) -> bool {
    let file: Vec<u16> = target
        .as_os_str()
        .encode_wide()
        .chain(std::iter::once(0))
        .collect();
    let op: Vec<u16> = std::ffi::OsStr::new(operation)
        .encode_wide()
        .chain(std::iter::once(0))
        .collect();
    let ret = unsafe {
        ShellExecuteW(
            std::ptr::null_mut(),
            op.as_ptr(),
            file.as_ptr(),
            std::ptr::null(),
            std::ptr::null(),
            show_cmd,
        )
    };
    (ret as isize) > 32
}

fn shell_execute_path(operation: &str, target: &Path) -> bool {
    shell_execute_path_impl(operation, target, 1)
}

fn elevate_current_process() -> bool {
    let Ok(exe) = std::env::current_exe() else {
        return false;
    };
    shell_execute_path("runas", &exe)
}

#[repr(C)]
struct WinSystemTime {
    year: u16,
    month: u16,
    day_of_week: u16,
    day: u16,
    hour: u16,
    minute: u16,
    second: u16,
    milliseconds: u16,
}

fn local_time_parts() -> (u16, u16, u16, u16, u16, u16) {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetLocalTime(lpSystemTime: *mut WinSystemTime);
    }
    let mut st = WinSystemTime {
        year: 0,
        month: 0,
        day_of_week: 0,
        day: 0,
        hour: 0,
        minute: 0,
        second: 0,
        milliseconds: 0,
    };
    unsafe {
        GetLocalTime(&mut st);
    }
    (st.year, st.month, st.day, st.hour, st.minute, st.second)
}

fn timestamp() -> String {
    let (y, mo, d, h, mi, s) = local_time_parts();
    format!("{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}")
}

fn timestamp_compact() -> String {
    let (y, mo, d, h, mi, s) = local_time_parts();
    format!("{y:04}{mo:02}{d:02}-{h:02}{mi:02}{s:02}")
}

fn app_source_dir() -> PathBuf {
    let script = backend_script();
    PathBuf::from(&script)
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .map(|p| p.to_path_buf())
        .unwrap_or_else(|| {
            std::env::current_exe()
                .ok()
                .and_then(|e| e.parent().map(|p| p.to_path_buf()))
                .unwrap_or_else(|| PathBuf::from("."))
        })
}

const LOG_MAX_BYTES: u64 = 5 * 1024 * 1024;

fn rotate_log_if_needed(dir: &std::path::Path, path: &std::path::Path) {
    if let Ok(meta) = std::fs::metadata(path) {
        if meta.len() >= LOG_MAX_BYTES {
            let _ = std::fs::remove_file(dir.join("toolbox.log.3"));
            let _ = std::fs::rename(dir.join("toolbox.log.2"), dir.join("toolbox.log.3"));
            let _ = std::fs::rename(dir.join("toolbox.log.1"), dir.join("toolbox.log.2"));
            let _ = std::fs::rename(path, dir.join("toolbox.log.1"));
        }
    }
}

fn append_log_file(line: &str) {
    let dir = app_source_dir().join("logs");
    if std::fs::create_dir_all(&dir).is_err() {
        return;
    }
    let path = dir.join("toolbox.log");
    rotate_log_if_needed(&dir, &path);
    if let Ok(mut f) = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
    {
        let _ = writeln!(f, "[{}] {}", timestamp(), line);
    }
}

// Ghi atomic: file tạm cùng thư mục + MoveFileExW(REPLACE_EXISTING|WRITE_THROUGH),
// fallback ghi trực tiếp nếu rename thất bại. Dùng chung cho settings/queue/history.
fn write_text_atomic(path: &Path, text: &str) -> bool {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn MoveFileExW(existing: *const u16, new: *const u16, flags: u32) -> i32;
    }
    let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("file");
    let nanos = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp = path.with_file_name(format!(".{fname}.{}.{}.tmp", std::process::id(), nanos));
    if std::fs::write(&tmp, text).is_ok() {
        let wide = |p: &Path| -> Vec<u16> {
            p.as_os_str()
                .encode_wide()
                .chain(std::iter::once(0))
                .collect()
        };
        let src_w = wide(&tmp);
        let dst_w = wide(path);
        let ok = unsafe { MoveFileExW(src_w.as_ptr(), dst_w.as_ptr(), 0x1 | 0x8) != 0 };
        if ok {
            return true;
        }
        let _ = std::fs::remove_file(&tmp);
    }
    // Không ghi thẳng/truncate file đích khi thay atomic thất bại (tránh hỏng dữ liệu).
    false
}

fn read_text_auto(path: PathBuf) -> Option<String> {
    let bytes = std::fs::read(path).ok()?;
    Some(decode_text_file(&bytes))
}

fn settings_path() -> PathBuf {
    app_source_dir().join("settings.json")
}

fn queue_path() -> PathBuf {
    app_source_dir().join("queue.json")
}

fn history_path() -> PathBuf {
    app_source_dir().join("history.json")
}

fn strip_bom(text: String) -> String {
    text.trim_start_matches('\u{feff}').to_string()
}

fn load_settings_value() -> Value {
    read_text_auto(settings_path())
        .map(strip_bom)
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .unwrap_or(Value::Null)
}

fn load_queue() -> VecDeque<DlJob> {
    let mut q = VecDeque::new();
    if let Some(text) = read_text_auto(queue_path()) {
        if let Ok(Value::Array(arr)) = serde_json::from_str::<Value>(&strip_bom(text)) {
            for v in arr {
                if let Some(job) = DlJob::from_json(&v) {
                    q.push_back(job);
                }
            }
        }
    }
    q
}

fn load_history() -> Vec<HistoryItem> {
    let mut out = Vec::new();
    if let Some(text) = read_text_auto(history_path()) {
        if let Ok(Value::Array(arr)) = serde_json::from_str::<Value>(&strip_bom(text)) {
            for v in arr {
                let job = if v["job"].is_object() {
                    DlJob::from_json(&v["job"])
                } else {
                    None
                };
                let label = v["label"].as_str().unwrap_or("").trim().to_string();
                if label.is_empty() {
                    continue;
                }
                out.push(HistoryItem {
                    label,
                    status: v["status"].as_str().unwrap_or("").to_string(),
                    time: v["time"].as_str().unwrap_or("").to_string(),
                    job,
                    file: v["file"].as_str().filter(|s| !s.trim().is_empty()).map(|s| s.to_string()),
                });
            }
        }
    }
    out.truncate(30);
    out
}

fn time_hm() -> (u16, u16) {
    let (_, _, _, h, mi, _) = local_time_parts();
    (h, mi)
}

// ── Single instance ─────────────────────────────────────────────────────
static SINGLE_MUTEX: AtomicIsize = AtomicIsize::new(0);

fn acquire_single_instance() -> bool {
    // Cho phép chạy nhiều instance khi test/dev (mặc định vẫn single-instance).
    if cfg!(debug_assertions) && std::env::var("TOOLBOX_ALLOW_MULTI").as_deref() == Ok("1") {
        return true;
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn CreateMutexW(attrs: *mut std::ffi::c_void, owner: i32, name: *const u16) -> *mut std::ffi::c_void;
        fn GetLastError() -> u32;
        fn CloseHandle(h: *mut std::ffi::c_void) -> i32;
    }
    let name: Vec<u16> = "Local\\ToolboxRustSingleInstance\0".encode_utf16().collect();
    let h = unsafe { CreateMutexW(std::ptr::null_mut(), 1, name.as_ptr()) };
    if h.is_null() {
        return true;
    }
    let exists = unsafe { GetLastError() } == 183;
    if exists {
        unsafe { CloseHandle(h) };
        // Instance 2 chưa có cửa sổ riêng: tìm cửa sổ của process KHÁC (kể cả đang ẩn tray).
        if let Some(hwnd) = find_main_window(true) {
            unsafe {
                ShowWindow(hwnd, 9);
                SetForegroundWindow(hwnd);
            }
        }
        false
    } else {
        SINGLE_MUTEX.store(h as isize, Ordering::Relaxed);
        true
    }
}

fn release_single_instance() {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn CloseHandle(h: *mut std::ffi::c_void) -> i32;
    }
    let h = SINGLE_MUTEX.swap(0, Ordering::Relaxed) as *mut std::ffi::c_void;
    if !h.is_null() {
        unsafe { CloseHandle(h) };
    }
}

// ── Win32: tìm cửa sổ chính, ẩn/khôi phục, tray icon ────────────────────
type Hwnd = *mut std::ffi::c_void;

#[link(name = "user32")]
unsafe extern "system" {
    fn EnumWindows(cb: unsafe extern "system" fn(Hwnd, isize) -> i32, lparam: isize) -> i32;
    fn GetWindowTextW(hwnd: Hwnd, buf: *mut u16, max: i32) -> i32;
    fn GetWindowTextLengthW(hwnd: Hwnd) -> i32;
    fn IsWindowVisible(hwnd: Hwnd) -> i32;
    fn GetWindowThreadProcessId(hwnd: Hwnd, pid: *mut u32) -> u32;
    fn GetWindowRect(hwnd: Hwnd, rect: *mut WinRect) -> i32;
    fn ShowWindow(hwnd: Hwnd, cmd: i32) -> i32;
    fn SetForegroundWindow(hwnd: Hwnd) -> i32;
    fn IsWindow(hwnd: Hwnd) -> i32;
    fn IsZoomed(hwnd: Hwnd) -> i32;
    fn IsIconic(hwnd: Hwnd) -> i32;
    fn SystemParametersInfoW(action: u32, param: u32, out: *mut WinRect, winini: u32) -> i32;
    fn GetDpiForSystem() -> u32;
}

#[repr(C)]
#[derive(Default, Clone, Copy, PartialEq, Eq, Debug)]
struct WinRect {
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
}

fn window_title(hwnd: Hwnd) -> String {
    unsafe {
        let len = GetWindowTextLengthW(hwnd);
        if len <= 0 {
            return String::new();
        }
        let mut buf = vec![0u16; (len + 1) as usize];
        let n = GetWindowTextW(hwnd, buf.as_mut_ptr(), buf.len() as i32);
        String::from_utf16_lossy(&buf[..n.max(0) as usize])
    }
}

fn window_area_ok(hwnd: Hwnd) -> bool {
    let mut rc = WinRect::default();
    unsafe { GetWindowRect(hwnd, &mut rc) };
    (rc.right - rc.left) > 300 && (rc.bottom - rc.top) > 200
}

struct FindCtx {
    skip_self: bool,
    found: Option<Hwnd>,
}

unsafe extern "system" fn find_window_cb(hwnd: Hwnd, lparam: isize) -> i32 {
    unsafe {
        let ctx = &mut *(lparam as *mut FindCtx);
        if ctx.found.is_some() {
            return 1;
        }
        // skip_self=true (instance 2): tìm cửa sổ Toolbox của process KHÁC,
        // kể cả đang ẩn xuống tray (IsWindowVisible=0 vẫn phải focus lại được).
        let mut pid: u32 = 0;
        GetWindowThreadProcessId(hwnd, &mut pid);
        let me = std::process::id();
        if ctx.skip_self {
            if pid == me {
                return 1;
            }
        } else if pid != me {
            return 1;
        }
        let area_ok = window_area_ok(hwnd) || IsIconic(hwnd) != 0;
        if window_title(hwnd) == "Toolbox" && area_ok {
            ctx.found = Some(hwnd);
            return 0;
        }
        1
    }
}

fn find_main_window(skip_self: bool) -> Option<Hwnd> {
    if !skip_self {
        let cached = MAIN_HWND.load(Ordering::Relaxed) as Hwnd;
        if !cached.is_null() && unsafe { IsWindow(cached) != 0 } {
            return Some(cached);
        }
    }
    let mut ctx = FindCtx {
        skip_self,
        found: None,
    };
    unsafe { EnumWindows(find_window_cb, &mut ctx as *mut FindCtx as isize) };
    if !skip_self {
        if let Some(h) = ctx.found {
            MAIN_HWND.store(h as isize, Ordering::Relaxed);
        }
    }
    ctx.found
}

fn hide_main_window() {
    if let Some(hwnd) = find_main_window(false) {
        unsafe { ShowWindow(hwnd, 0) };
    }
}

fn restore_main_window() {
    if let Some(hwnd) = find_main_window(false) {
        unsafe {
            ShowWindow(hwnd, 9);
            SetForegroundWindow(hwnd);
        }
    }
}

// Cửa sổ đang ẩn hoặc thu nhỏ → dùng notification hệ thống thay vì toast trong app.
fn main_window_in_background() -> bool {
    match find_main_window(false) {
        Some(hwnd) => unsafe { IsWindowVisible(hwnd) == 0 || IsIconic(hwnd) != 0 },
        None => true,
    }
}

// Mở file/thư mục trực tiếp bằng ShellExecute (không cần backend, không bị chặn khi đang bận).
fn open_path_native(path: &str) -> bool {
    let target = path.trim();
    if target.is_empty() {
        return false;
    }
    let p = std::path::Path::new(target);
    if !p.exists() {
        return false;
    }
    // Chỉ cho mở file/thư mục nằm trong thư mục cài Toolbox (downloads/apps);
    // file phải thuộc whitelist media/tài liệu — không mở .exe/.bat/.cmd/.ps1/.lnk từ history.json.
    let base = std::fs::canonicalize(app_source_dir()).ok();
    let real = std::fs::canonicalize(p).ok();
    let (Some(base), Some(real)) = (base, real) else {
        return false;
    };
    if !real.starts_with(&base) {
        return false;
    }
    if p.is_file() {
        const OK_EXT: [&str; 20] = [
            "mp3", "mp4", "mkv", "webm", "m4a", "wav", "flac", "opus", "ogg", "avi", "mov",
            "aac", "srt", "vtt", "ass", "jpg", "jpeg", "png", "gif", "webp",
        ];
        let ext = p
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("")
            .to_lowercase();
        if !OK_EXT.contains(&ext.as_str()) {
            return false;
        }
    } else if !p.is_dir() {
        return false;
    }
    shell_execute_path("open", p)
}

fn open_downloads_folder_native() -> bool {
    let dir = app_source_dir().join("Toolbox Downloads");
    let _ = std::fs::create_dir_all(&dir);
    open_path_native(&dir.to_string_lossy())
}

// yt-dlp đôi khi trả placeholder khi chưa có số liệu (--:--, Unknown, ---b/s…).
fn is_placeholder_progress_meta(s: &str) -> bool {
    let t = s.trim().to_lowercase();
    if t.is_empty() {
        return true;
    }
    matches!(
        t.as_str(),
        "--:--" | "unknown" | "n/a" | "na" | "---b/s" | "--b/s" | "-" | "0:00"
    ) || t.chars().all(|c| matches!(c, '-' | ':' | '/' | ' ' | '.'))
}

// Lỗi tải thân thiện: nói điều gì xảy ra + gợi ý xử lý, không chỉ ném mã lỗi.
fn friendly_download_error(raw: &str) -> String {
    let err = raw.trim();
    let low = err.to_lowercase();
    let msg = if low.contains("http error 403") || low.contains("403: forbidden") || low.contains("forbidden") {
        "Bị từ chối truy cập (403) — video riêng tư/giới hạn tuổi? Bật “Cookie trình duyệt” rồi thử lại."
    } else if low.contains("http error 404") || low.contains("404: not found") || low.contains("not found") {
        "Không tìm thấy nội dung (404) — link có thể đã bị xoá; kiểm tra lại link."
    } else if low.contains("http error 429") || low.contains("too many requests") {
        "Bị giới hạn tần suất (429) — đợi ít phút rồi thử lại."
    } else if low.contains("timed out") || low.contains("timeout") || low.contains("quá hạn") {
        "Kết nối quá hạn — kiểm tra mạng rồi thử lại."
    } else if low.contains("ssl") || low.contains("certificate") || low.contains("chứng chỉ") {
        "Lỗi chứng chỉ SSL — kiểm tra đồng hồ hệ thống/mạng rồi thử lại."
    } else if low.contains("no space")
        || low.contains("disk full")
        || low.contains("not enough space")
        || low.contains("dung lượng")
        || low.contains("ít dung lượng")
        || low.contains("hết dung lượng")
    {
        "Ổ đĩa không đủ chỗ trống — dọn bớt dung lượng rồi thử lại."
    } else if low.contains("unsupported url") || low.contains("is not a valid url") || low.contains("không hợp lệ") {
        "Link không được hỗ trợ — kiểm tra lại định dạng link."
    } else if low.contains("sign in") || low.contains("login") || low.contains("cookies") {
        "Cần đăng nhập để tải — bật “Cookie trình duyệt” rồi thử lại."
    } else if low.contains("failed to resolve")
        || low.contains("getaddrinfo")
        || low.contains("name or service not known")
        || low.contains("unable to download webpage")
    {
        "Không kết nối được tới trang — kiểm tra mạng/DNS rồi thử lại."
    } else if low.contains("connection") || low.contains("network") || low.contains("reset") || low.contains("unreachable") {
        "Mất kết nối mạng — kiểm tra mạng rồi thử lại."
    } else if err.is_empty() {
        "Tải thất bại không rõ nguyên nhân — thử lại hoặc xem nhật ký."
    } else {
        return format!("Lỗi tải: {}", err.chars().take(150).collect::<String>());
    };
    msg.to_string()
}

// Lỗi tạm thời (mạng/5xx/429/timeout, kể cả yt-dlp mã thoát chung) → nên tự thử lại.
// Lỗi rõ ràng vĩnh viễn (4xx, link không hỗ trợ, hết dung lượng, thiếu URL) → dừng ngay.
fn is_transient_download_error(raw: &str) -> bool {
    let low = raw.to_lowercase();
    const PERMANENT: [&str; 17] = [
        "http error 400",
        "http error 401",
        "http error 403",
        "http error 404",
        "http error 410",
        "unsupported url",
        "is not a valid url",
        "không hợp lệ",
        "không tìm thấy",
        "no space",
        "disk full",
        "not enough space",
        "dung lượng",
        "ít dung lượng",
        "hết dung lượng",
        "thiếu url",
        "chưa chọn",
    ];
    if PERMANENT.iter().any(|p| low.contains(p)) {
        return false;
    }
    true
}

/// Đọc file text: nhận UTF-8 (có/không BOM) và UTF-16 LE/BE có BOM (Notepad "Unicode").
fn decode_text_file(bytes: &[u8]) -> String {
    if bytes.starts_with(&[0xFF, 0xFE, 0x00, 0x00]) {
        return bytes[4..]
            .chunks_exact(4)
            .map(|c| u32::from_le_bytes([c[0], c[1], c[2], c[3]]))
            .filter_map(char::from_u32)
            .collect::<String>();
    }
    if bytes.starts_with(&[0x00, 0x00, 0xFE, 0xFF]) {
        return bytes[4..]
            .chunks_exact(4)
            .map(|c| u32::from_be_bytes([c[0], c[1], c[2], c[3]]))
            .filter_map(char::from_u32)
            .collect::<String>();
    }
    if bytes.starts_with(&[0xFF, 0xFE]) {
        let units: Vec<u16> = bytes[2..]
            .chunks_exact(2)
            .map(|c| u16::from_le_bytes([c[0], c[1]]))
            .collect();
        return String::from_utf16_lossy(&units);
    }
    if bytes.starts_with(&[0xFE, 0xFF]) {
        let units: Vec<u16> = bytes[2..]
            .chunks_exact(2)
            .map(|c| u16::from_be_bytes([c[0], c[1]]))
            .collect();
        return String::from_utf16_lossy(&units);
    }
    let bytes = bytes.strip_prefix(&[0xEF, 0xBB, 0xBF]).unwrap_or(bytes);
    String::from_utf8_lossy(bytes).into_owned()
}

fn extract_urls_from_text(text: &str) -> Vec<String> {
    const MAX_URLS: usize = 100;
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let mut out: Vec<String> = Vec::new();
    let mut seen: std::collections::HashSet<String> = std::collections::HashSet::new();
    'outer: for line in text.lines() {
        for raw in line.split_whitespace() {
            // Bỏ dấu câu bao quanh link (ngoặc kép, phẩy, chấm phẩy…) trước khi kiểm tra.
            let c = raw.trim_matches(|ch| {
                ch == '"' || ch == '\'' || ch == ',' || ch == ';' || ch == '<' || ch == '>'
            });
            if App::is_probable_url(c) && seen.insert(c.to_string()) {
                out.push(c.to_string());
                if out.len() >= MAX_URLS {
                    break 'outer;
                }
            }
        }
    }
    out
}

fn short_url(u: &str, max: usize) -> String {
    if u.chars().count() <= max {
        u.to_string()
    } else {
        format!("{}…", u.chars().take(max.saturating_sub(1)).collect::<String>())
    }
}

/// Ghi đè byte bằng 0 trước khi clear để mật khẩu không còn nằm trong RAM.
fn system32_exe(name: &str) -> String {
    let cand = std::env::var_os("SystemRoot")
        .map(|r| PathBuf::from(r).join("System32").join(name))
        .unwrap_or_else(|| PathBuf::from("C:\\Windows\\System32").join(name));
    // Không fallback tên trần theo PATH; nếu thiếu thì Command::new sẽ fail-closed.
    cand.to_string_lossy().into_owned()
}

fn wipe_secret(s: &mut String) {
    unsafe {
        for b in s.as_mut_vec().iter_mut() {
            std::ptr::write_volatile(b, 0);
        }
    }
    s.clear();
}

fn main_window_max_or_min() -> bool {
    match find_main_window(false) {
        Some(hwnd) => unsafe { IsZoomed(hwnd) != 0 || IsIconic(hwnd) != 0 },
        None => false,
    }
}

fn main_window_iconic_visible() -> bool {
    match find_main_window(false) {
        Some(hwnd) => unsafe { IsIconic(hwnd) != 0 && IsWindowVisible(hwnd) != 0 },
        None => false,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct WinGeom {
    x: i32,
    y: i32,
    w: u32,
    h: u32,
}

#[repr(C)]
struct MonitorInfo {
    cb_size: u32,
    rc_monitor: WinRect,
    rc_work: WinRect,
    dw_flags: u32,
}

struct MonitorPick {
    px: i32,
    py: i32,
    work: Option<WinRect>,
}

fn pick_logical_work_area(px: i32, py: i32, monitors: &[(WinRect, WinRect)]) -> Option<WinRect> {
    monitors
        .iter()
        .find(|(mon, _)| px >= mon.left && px < mon.right && py >= mon.top && py < mon.bottom)
        .map(|(_, work)| *work)
}

#[link(name = "user32")]
unsafe extern "system" {
    fn EnumDisplayMonitors(
        hdc: *mut std::ffi::c_void,
        lprc_clip: *mut WinRect,
        lpfn_enum: unsafe extern "system" fn(
            *mut std::ffi::c_void,
            *mut std::ffi::c_void,
            *mut WinRect,
            isize,
        ) -> i32,
        dw_data: isize,
    ) -> i32;
    fn GetMonitorInfoW(hmon: *mut std::ffi::c_void, mi: *mut MonitorInfo) -> i32;
}

#[link(name = "shcore")]
unsafe extern "system" {
    fn GetDpiForMonitor(
        hmon: *mut std::ffi::c_void,
        dpi_type: i32,
        dpi_x: *mut u32,
        dpi_y: *mut u32,
    ) -> i32;
}

unsafe extern "system" fn collect_monitor_work(
    hmon: *mut std::ffi::c_void,
    _hdc: *mut std::ffi::c_void,
    _clip: *mut WinRect,
    lparam: isize,
) -> i32 {
    let ctx = unsafe { &mut *(lparam as *mut MonitorPick) };
    if ctx.work.is_some() {
        return 0;
    }
    let mut mi = MonitorInfo {
        cb_size: std::mem::size_of::<MonitorInfo>() as u32,
        rc_monitor: WinRect::default(),
        rc_work: WinRect::default(),
        dw_flags: 0,
    };
    if unsafe { GetMonitorInfoW(hmon, &mut mi) } == 0 {
        return 1;
    }
    // Mỗi màn hình có DPI riêng: đổi rcMonitor/rcWork physical của chính nó
    // về logical (cùng hệ toạ độ với vị trí cửa sổ iced lưu) rồi mới so điểm.
    let mut dx: u32 = 0;
    let mut dy: u32 = 0;
    let dpi = if unsafe { GetDpiForMonitor(hmon, 0, &mut dx, &mut dy) } == 0 && dx >= 96 {
        dx
    } else {
        unsafe { GetDpiForSystem() }
    };
    let scale = if dpi >= 96 { dpi as f32 / 96.0 } else { 1.0 };
    let to_logical = |rc: WinRect| WinRect {
        left: (rc.left as f32 / scale).round() as i32,
        top: (rc.top as f32 / scale).round() as i32,
        right: (rc.right as f32 / scale).round() as i32,
        bottom: (rc.bottom as f32 / scale).round() as i32,
    };
    let mon = to_logical(mi.rc_monitor);
    let work = to_logical(mi.rc_work);
    if work.right <= work.left || work.bottom <= work.top {
        return 1;
    }
    if let Some(found) = pick_logical_work_area(ctx.px, ctx.py, &[(mon, work)]) {
        ctx.work = Some(found);
        return 0;
    }
    1
}

fn logical_work_area_at(px: i32, py: i32) -> Option<WinRect> {
    let mut ctx = MonitorPick {
        px,
        py,
        work: None,
    };
    unsafe {
        EnumDisplayMonitors(
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            collect_monitor_work,
            &mut ctx as *mut MonitorPick as isize,
        );
    }
    ctx.work
}

fn logical_work_area() -> WinRect {
    let mut rc = WinRect {
        left: 0,
        top: 0,
        right: 1920,
        bottom: 1040,
    };
    let ok = unsafe { SystemParametersInfoW(0x0030, 0, &mut rc, 0) };
    if ok == 0 || rc.right <= rc.left || rc.bottom <= rc.top {
        rc = WinRect {
            left: 0,
            top: 0,
            right: 1920,
            bottom: 1040,
        };
    }
    let dpi = unsafe { GetDpiForSystem() };
    let scale = if dpi >= 96 { dpi as f32 / 96.0 } else { 1.0 };
    WinRect {
        left: (rc.left as f32 / scale).round() as i32,
        top: (rc.top as f32 / scale).round() as i32,
        right: (rc.right as f32 / scale).round() as i32,
        bottom: (rc.bottom as f32 / scale).round() as i32,
    }
}

const WINDOW_CHROME_W: i32 = 20;
const WINDOW_CHROME_H: i32 = 48;

fn clamp_window_geom(g: WinGeom, work: WinRect, min_w: i32, min_h: i32) -> WinGeom {
    // Kích thước iced là client area; viền + title bar chiếm thêm ~20x48 logical px.
    let work_w = (work.right - work.left).max(1);
    let work_h = (work.bottom - work.top).max(1);
    let max_w = (work_w - WINDOW_CHROME_W).max(min_w.min(work_w));
    let max_h = (work_h - WINDOW_CHROME_H).max(min_h.min(work_h));
    let w = (g.w as i32).clamp(min_w.min(max_w), max_w) as u32;
    let h = (g.h as i32).clamp(min_h.min(max_h), max_h) as u32;
    let x_max = (work.right - WINDOW_CHROME_W - w as i32).max(work.left);
    let y_max = (work.bottom - WINDOW_CHROME_H - h as i32).max(work.top);
    WinGeom {
        x: g.x.clamp(work.left, x_max),
        y: g.y.clamp(work.top, y_max),
        w,
        h,
    }
}

fn load_window_geometry() -> (f32, f32, iced::window::Position) {
    let st = load_settings_value();
    let raw_w = st["window"]["w"]
        .as_f64()
        .filter(|v| v.is_finite())
        .unwrap_or(1160.0)
        .round() as i32;
    let raw_h = st["window"]["h"]
        .as_f64()
        .filter(|v| v.is_finite())
        .unwrap_or(675.0)
        .round() as i32;
    let raw_w = if raw_w > 0 { raw_w.min(10000) } else { 1160 };
    let raw_h = if raw_h > 0 { raw_h.min(10000) } else { 675 };
    let saved_pos = match (st["window"]["x"].as_f64(), st["window"]["y"].as_f64()) {
        (Some(x), Some(y)) if x.is_finite() && y.is_finite() => {
            Some((x.round() as i32, y.round() as i32))
        }
        _ => None,
    };
    // Chọn work area theo màn hình chứa vị trí đã lưu (hỗ trợ multi-monitor,
    // kể cả tọa độ âm); nếu điểm không thuộc màn hình nào → về màn hình chính.
    let work = match saved_pos {
        Some((x, y)) => logical_work_area_at(
            x.saturating_add(raw_w / 2),
            y.saturating_add(raw_h / 2),
        )
        .unwrap_or_else(logical_work_area),
        None => logical_work_area(),
    };
    let work_w = work.right - work.left;
    let work_h = work.bottom - work.top;
    let w = raw_w.clamp(MIN_WIN_W.min(work_w), work_w.max(MIN_WIN_W));
    let h = raw_h.clamp(MIN_WIN_H.min(work_h), work_h.max(MIN_WIN_H));
    let (dx, dy) = match saved_pos {
        Some(p) => p,
        None => (
            work.left + ((work_w - w).max(0)) / 2,
            work.top + ((work_h - h).max(0)) / 2,
        ),
    };
    let g = clamp_window_geom(
        WinGeom {
            x: dx,
            y: dy,
            w: w as u32,
            h: h as u32,
        },
        work,
        MIN_WIN_W,
        MIN_WIN_H,
    );
    (
        g.w as f32,
        g.h as f32,
        iced::window::Position::Specific(iced::Point::new(g.x as f32, g.y as f32)),
    )
}

fn cleanup_partial_files_in(dir: &Path, since: SystemTime) -> usize {
    let mut cleaned = 0usize;
    let Ok(rd) = std::fs::read_dir(dir) else {
        return 0;
    };
    for entry in rd.flatten() {
        let path = entry.path();
        let Ok(ft) = entry.file_type() else {
            continue;
        };
        if ft.is_dir() {
            cleaned += cleanup_partial_files_in(&path, since);
            continue;
        }
        if !ft.is_file() {
            continue;
        }
        let name = path
            .file_name()
            .map(|n| n.to_string_lossy().to_lowercase())
            .unwrap_or_default();
        let is_partial = name.ends_with(".part")
            || name.ends_with(".ytdl")
            || name.ends_with(".temp")
            || name.ends_with(".tmp");
        if !is_partial {
            continue;
        }
        let recent = entry
            .metadata()
            .and_then(|m| m.modified())
            .map(|m| m >= since)
            .unwrap_or(false);
        if recent && std::fs::remove_file(&path).is_ok() {
            cleaned += 1;
        }
    }
    cleaned
}

fn cleanup_partial_files(since: SystemTime) -> usize {
    cleanup_partial_files_in(&app_source_dir().join("Toolbox Downloads"), since)
}

mod tray {
    use super::Hwnd;
    use std::ffi::c_void;
    use std::sync::atomic::{AtomicIsize, Ordering};
    use std::sync::Mutex;

    const WM_TRAY: u32 = 0x8001;
    const WM_TRAY_NOTIFY: u32 = 0x8002;
    const WM_COMMAND: u32 = 0x0111;
    const WM_LBUTTONDBLCLK: u32 = 0x0203;
    const WM_RBUTTONUP: u32 = 0x0205;
    const NIM_ADD: u32 = 0;
    const NIM_MODIFY: u32 = 1;
    const NIF_MESSAGE: u32 = 0x1;
    const NIF_ICON: u32 = 0x2;
    const NIF_TIP: u32 = 0x4;
    const NIF_INFO: u32 = 0x10;
    const NIIF_INFO: u32 = 0x1;
    const TPM_RIGHTBUTTON: u32 = 0x0002;
    const TPM_BOTTOMALIGN: u32 = 0x0020;

    static TRAY_HWND: AtomicIsize = AtomicIsize::new(0);
    static PENDING_NOTIFY: Mutex<Option<(String, String)>> = Mutex::new(None);

    #[repr(C)]
    struct Guid {
        data1: u32,
        data2: u16,
        data3: u16,
        data4: [u8; 8],
    }

    #[repr(C)]
    struct NotifyIconDataW {
        cb_size: u32,
        hwnd: Hwnd,
        uid: u32,
        u_flags: u32,
        u_callback_message: u32,
        h_icon: *mut c_void,
        sz_tip: [u16; 128],
        dw_state: u32,
        dw_state_mask: u32,
        sz_info: [u16; 256],
        u_version: u32,
        sz_info_title: [u16; 64],
        dw_info_flags: u32,
        guid_item: Guid,
        h_balloon_icon: *mut c_void,
    }

    #[repr(C)]
    struct WndClassExW {
        cb_size: u32,
        style: u32,
        lpfn_wnd_proc: Option<unsafe extern "system" fn(Hwnd, u32, usize, isize) -> isize>,
        cb_cls_extra: i32,
        cb_wnd_extra: i32,
        h_instance: *mut c_void,
        h_icon: *mut c_void,
        h_cursor: *mut c_void,
        hbr_background: *mut c_void,
        lpsz_menu_name: *const u16,
        lpsz_class_name: *const u16,
        h_icon_sm: *mut c_void,
    }

    #[repr(C)]
    struct WinPoint {
        x: i32,
        y: i32,
    }

    #[repr(C)]
    struct WinMsg {
        hwnd: Hwnd,
        message: u32,
        wparam: usize,
        lparam: isize,
        time: u32,
        pt: WinPoint,
        lprivate: u32,
    }

    #[link(name = "user32")]
    unsafe extern "system" {
        fn RegisterClassExW(wc: *const WndClassExW) -> u16;
        fn CreateWindowExW(
            ex_style: u32,
            class_name: *const u16,
            window_name: *const u16,
            style: u32,
            x: i32,
            y: i32,
            w: i32,
            h: i32,
            parent: Hwnd,
            menu: *mut c_void,
            instance: *mut c_void,
            param: *mut c_void,
        ) -> Hwnd;
        fn DefWindowProcW(hwnd: Hwnd, msg: u32, wparam: usize, lparam: isize) -> isize;
        fn GetMessageW(msg: *mut WinMsg, hwnd: Hwnd, min: u32, max: u32) -> i32;
        fn TranslateMessage(msg: *const WinMsg) -> i32;
        fn DispatchMessageW(msg: *const WinMsg) -> isize;
        fn PostMessageW(hwnd: Hwnd, msg: u32, wparam: usize, lparam: isize) -> i32;
        fn CreatePopupMenu() -> *mut c_void;
        fn AppendMenuW(menu: *mut c_void, flags: u32, id: usize, text: *const u16) -> i32;
        fn TrackPopupMenu(
            menu: *mut c_void,
            flags: u32,
            x: i32,
            y: i32,
            reserved: i32,
            hwnd: Hwnd,
            rect: *const c_void,
        ) -> i32;
        fn DestroyMenu(menu: *mut c_void) -> i32;
        fn GetCursorPos(pt: *mut WinPoint) -> i32;
        fn SetForegroundWindow(hwnd: Hwnd) -> i32;
        fn LoadIconW(instance: *mut c_void, name: *const u16) -> *mut c_void;
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetModuleHandleW(name: *const u16) -> *mut c_void;
    }

    #[link(name = "shell32")]
    unsafe extern "system" {
        fn Shell_NotifyIconW(msg: u32, data: *mut NotifyIconDataW) -> i32;
        fn ExtractIconW(instance: *mut c_void, file: *const u16, index: u32) -> *mut c_void;
    }

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(std::iter::once(0)).collect()
    }

    fn base_nid(hwnd: Hwnd, icon: *mut c_void) -> NotifyIconDataW {
        NotifyIconDataW {
            cb_size: std::mem::size_of::<NotifyIconDataW>() as u32,
            hwnd,
            uid: 1,
            u_flags: NIF_MESSAGE | NIF_ICON | NIF_TIP,
            u_callback_message: WM_TRAY,
            h_icon: icon,
            sz_tip: {
                let mut tip = [0u16; 128];
                for (i, ch) in "Toolbox".encode_utf16().enumerate() {
                    if i < 127 {
                        tip[i] = ch;
                    }
                }
                tip
            },
            dw_state: 0,
            dw_state_mask: 0,
            sz_info: [0u16; 256],
            u_version: 0,
            sz_info_title: [0u16; 64],
            dw_info_flags: 0,
            guid_item: Guid {
                data1: 0,
                data2: 0,
                data3: 0,
                data4: [0u8; 8],
            },
            h_balloon_icon: std::ptr::null_mut(),
        }
    }

    unsafe fn show_menu(hwnd: Hwnd) {
    unsafe {
            let menu = CreatePopupMenu();
            if menu.is_null() {
                return;
            }
            let open = wide("Mở Toolbox");
            let open_dl = wide("Mở thư mục tải");
            let quit = wide("Thoát");
            AppendMenuW(menu, 0, 1, open.as_ptr());
            AppendMenuW(menu, 0, 3, open_dl.as_ptr());
            AppendMenuW(menu, 0x800, 0, std::ptr::null());
            AppendMenuW(menu, 0, 2, quit.as_ptr());
            let mut pt = WinPoint { x: 0, y: 0 };
            GetCursorPos(&mut pt);
            SetForegroundWindow(hwnd);
            TrackPopupMenu(
                menu,
                TPM_RIGHTBUTTON | TPM_BOTTOMALIGN,
                pt.x,
                pt.y,
                0,
                hwnd,
                std::ptr::null(),
            );
            PostMessageW(hwnd, 0x0000, 0, 0);
            DestroyMenu(menu);
        }
    }

    unsafe fn show_balloon(hwnd: Hwnd) {
    unsafe {
            let payload = match PENDING_NOTIFY.lock() {
                Ok(mut g) => g.take(),
                Err(_) => None,
            };
            let Some((title, body)) = payload else {
                return;
            };
            let mut nid = base_nid(hwnd, std::ptr::null_mut());
            nid.u_flags = NIF_INFO;
            for (i, ch) in title.encode_utf16().enumerate() {
                if i < 63 {
                    nid.sz_info_title[i] = ch;
                }
            }
            for (i, ch) in body.encode_utf16().enumerate() {
                if i < 255 {
                    nid.sz_info[i] = ch;
                }
            }
            nid.dw_info_flags = NIIF_INFO;
            Shell_NotifyIconW(NIM_MODIFY, &mut nid);
        }
    }

    unsafe extern "system" fn wnd_proc(
        hwnd: Hwnd,
        msg: u32,
        wparam: usize,
        lparam: isize,
    ) -> isize {
    unsafe {
            match msg {
                WM_TRAY => {
                    let ev = (lparam & 0xFFFF) as u32;
                    if ev == WM_LBUTTONDBLCLK {
                        super::restore_main_window();
                    } else if ev == WM_RBUTTONUP {
                        show_menu(hwnd);
                    }
                    0
                }
                WM_TRAY_NOTIFY => {
                    show_balloon(hwnd);
                    0
                }
                WM_COMMAND => {
                    let id = wparam & 0xFFFF;
                    if id == 1 {
                        super::restore_main_window();
                    } else if id == 3 {
                        super::open_downloads_folder_native();
                    } else if id == 2 {
                        // Tôn trọng chặn đóng khi đang bận: không thoát giữa lúc tải.
                        if super::APP_BUSY.load(std::sync::atomic::Ordering::Relaxed) {
                            notify(
                                "Toolbox",
                                "Đang có tác vụ chạy — đợi xong, hoặc mở app Ctrl+K → Thoát ngay (buộc).",
                            );
                        } else {
                            super::EXIT_REQUESTED.store(true, std::sync::atomic::Ordering::SeqCst);
                            if let Some(main) = super::find_main_window(false) {
                                PostMessageW(main, 0x0010, 0, 0);
                            }
                        }
                    }
                    0
                }
                _ => DefWindowProcW(hwnd, msg, wparam, lparam),
            }
        }
    }

    pub fn start() {
        std::thread::spawn(|| unsafe {
            let hinst = GetModuleHandleW(std::ptr::null());
            let class_name = wide("ToolboxTrayWnd");
            let window_name = wide("Toolbox Tray");
            let wc = WndClassExW {
                cb_size: std::mem::size_of::<WndClassExW>() as u32,
                style: 0,
                lpfn_wnd_proc: Some(wnd_proc),
                cb_cls_extra: 0,
                cb_wnd_extra: 0,
                h_instance: hinst,
                h_icon: std::ptr::null_mut(),
                h_cursor: std::ptr::null_mut(),
                hbr_background: std::ptr::null_mut(),
                lpsz_menu_name: std::ptr::null(),
                lpsz_class_name: class_name.as_ptr(),
                h_icon_sm: std::ptr::null_mut(),
            };
            RegisterClassExW(&wc);
            let hwnd = CreateWindowExW(
                0,
                class_name.as_ptr(),
                window_name.as_ptr(),
                0,
                0,
                0,
                0,
                0,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                hinst,
                std::ptr::null_mut(),
            );
            if hwnd.is_null() {
                return;
            }
            let icon = if let Ok(exe) = std::env::current_exe() {
                let exe_w = wide(&exe.to_string_lossy());
                let h = ExtractIconW(hinst, exe_w.as_ptr(), 0);
                if h.is_null() || h as isize == 1 {
                    std::ptr::null_mut()
                } else {
                    h
                }
            } else {
                std::ptr::null_mut()
            };
            let icon = if icon.is_null() {
                let h = LoadIconW(hinst, 1 as *const u16);
                if h.is_null() {
                    LoadIconW(std::ptr::null_mut(), 32512 as *const u16)
                } else {
                    h
                }
            } else {
                icon
            };
            let mut nid = base_nid(hwnd, icon);
            if Shell_NotifyIconW(NIM_ADD, &mut nid) == 0 {
                return;
            }
            TRAY_HWND.store(hwnd as isize, Ordering::Relaxed);
            let mut msg: WinMsg = std::mem::zeroed();
            while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            Shell_NotifyIconW(2, &mut nid);
            TRAY_HWND.store(0, Ordering::Relaxed);
        });
    }

    pub fn is_ready() -> bool {
        TRAY_HWND.load(Ordering::Relaxed) != 0
    }

    pub fn notify(title: &str, body: &str) {
        let hwnd = TRAY_HWND.load(Ordering::Relaxed);
        if hwnd == 0 {
            return;
        }
        if let Ok(mut g) = PENDING_NOTIFY.lock() {
            *g = Some((title.to_string(), body.to_string()));
        }
        unsafe {
            PostMessageW(hwnd as Hwnd, WM_TRAY_NOTIFY, 0, 0);
        }
    }
}

// ── Hủy tải / tắt máy / dung lượng ổ đĩa ───────────────────────────────
fn kill_process_tree(pid: u32) -> bool {
    if pid == 0 {
        return false;
    }
    Command::new(system32_exe("taskkill.exe"))
        .args(["/F", "/T", "/PID", &pid.to_string()])
        .creation_flags(0x0800_0000)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success() || s.code() == Some(128))
        .unwrap_or(false)
}

fn free_disk_info() -> (String, bool) {
    static CACHE: LazyLock<Mutex<(Instant, String, bool)>> = LazyLock::new(|| {
        let past = Instant::now()
            .checked_sub(Duration::from_secs(10))
            .unwrap_or_else(Instant::now);
        Mutex::new((past, String::new(), false))
    });
    if let Ok(g) = CACHE.lock() {
        if g.0.elapsed() < Duration::from_secs(3) && !g.1.is_empty() {
            return (g.1.clone(), g.2);
        }
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetDiskFreeSpaceExW(
            dir: *const u16,
            free_avail: *mut u64,
            total: *mut u64,
            total_free: *mut u64,
        ) -> i32;
    }
    // Đọc dung lượng ổ chứa source-code (luôn tồn tại) thay vì Toolbox Downloads
    // (bản cài mới chưa có thư mục con → trước đây báo lỗi và không cache lỗi).
    let dir = app_source_dir();
    let w: Vec<u16> = dir
        .as_os_str()
        .encode_wide()
        .chain(std::iter::once(0))
        .collect();
    let mut avail: u64 = 0;
    let ok = unsafe {
        GetDiskFreeSpaceExW(w.as_ptr(), &mut avail, std::ptr::null_mut(), std::ptr::null_mut())
    };
    let (label, low) = if ok == 0 {
        ("Ổ đĩa: không đọc được dung lượng trống".to_string(), false)
    } else {
        let gb = avail as f64 / (1024.0 * 1024.0 * 1024.0);
        (format!("Ổ đĩa trống: {gb:.1} GB"), gb < 1.0)
    };
    // Cache cả lỗi để không gọi WinAPI liên tục mỗi lần redraw.
    if let Ok(mut g) = CACHE.lock() {
        *g = (Instant::now(), label.clone(), low);
    }
    (label, low)
}

const BACKEND_FILE: &str = "toolbox_backend.py";
const BACKEND_BUNDLE: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/backend_bundle.zip"));
const BACKEND_MANIFEST: &str = include_str!(concat!(env!("OUT_DIR"), "/backend_bundle.manifest"));

/// Thư mục backend giải nén khi chạy exe đơn lẻ (không có source-code cạnh exe).
fn standalone_source_dir() -> PathBuf {
    std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir)
        .join("Toolbox")
        .join("source-code")
}

fn verify_runtime_tree(dir: &std::path::Path, manifest: &str) -> bool {
    let mut expected: std::collections::HashSet<String> = std::collections::HashSet::new();
    let mut count = 0usize;
    for line in manifest.lines() {
        let mut it = line.split_whitespace();
        let Some(hex) = it.next() else { continue };
        let Some(rel) = it.next() else { continue };
        if !rel.starts_with("runtime/") {
            continue;
        }
        expected.insert(rel.to_string());
        let mut cur = dir.to_path_buf();
        for comp in rel.split('/') {
            cur = cur.join(comp);
            if !path_not_reparse(&cur) {
                return false;
            }
        }
        let Ok(bytes) = std::fs::read(&cur) else {
            return false;
        };
        if sha256_hex(&bytes) != hex.to_ascii_lowercase() {
            return false;
        }
        count += 1;
    }
    if count == 0 || !expected.contains("runtime/python/python.exe") {
        return false;
    }
    fn walk(
        dir: &std::path::Path,
        cur: &std::path::Path,
        expected: &std::collections::HashSet<String>,
    ) -> bool {
        let Ok(rd) = std::fs::read_dir(cur) else {
            return false;
        };
        for entry in rd.flatten() {
            let p = entry.path();
            if !path_not_reparse(&p) {
                return false;
            }
            if p.is_dir() {
                if !walk(dir, &p, expected) {
                    return false;
                }
            } else {
                let rel = p
                    .strip_prefix(dir)
                    .map(|r| r.to_string_lossy().replace('\\', "/"))
                    .unwrap_or_default();
                if !expected.contains(&rel) {
                    return false;
                }
            }
        }
        true
    }
    walk(dir, &dir.join("runtime"), &expected)
}

fn has_portable_runtime(script: &std::path::Path) -> bool {
    let Some(dir) = script.parent() else {
        return false;
    };
    let py = dir.join("runtime").join("python").join("python.exe");
    for p in [
        dir.to_path_buf(),
        dir.join("runtime"),
        dir.join("runtime").join("python"),
        script.to_path_buf(),
        py.clone(),
    ] {
        if !path_not_reparse(&p) {
            return false;
        }
    }
    if !py.is_file() {
        return false;
    }
    // Portable khớp hash backend/python đã build + toàn bộ runtime theo manifest nhúng,
    // đồng thời reject file thừa trong runtime/.
    let backend_ok = std::fs::read(script)
        .map(|b| sha256_hex(&b) == env!("TOOLBOX_SOURCE_BACKEND_SHA256"))
        .unwrap_or(false);
    let py_ok = std::fs::read(&py)
        .map(|b| sha256_hex(&b) == env!("TOOLBOX_SOURCE_PYTHON_SHA256"))
        .unwrap_or(false);
    backend_ok && py_ok && verify_runtime_tree(dir, BACKEND_MANIFEST)
}

fn find_relative_backend(require_runtime: bool) -> Option<PathBuf> {
    let standalone = standalone_source_dir();
    let ok = |cand: &PathBuf| {
        cand.is_file()
            && (!require_runtime || has_portable_runtime(cand))
            && cand.parent() != Some(standalone.as_path())
    };
    if cfg!(debug_assertions) {
        if let Ok(home) = std::env::var("TOOLBOX_HOME") {
            let home = PathBuf::from(&home);
            for cand in [
                home.join(BACKEND_FILE),
                home.join("source-code").join(BACKEND_FILE),
            ] {
                if ok(&cand) {
                    return Some(cand);
                }
            }
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        // Chỉ nhận layout portable ngay cạnh exe (exe_dir / exe_dir\source-code),
        // không quét mò mọi thư mục cha; loại trừ thư mục standalone.
        if let Some(d) = exe.parent() {
            for cand in [
                d.join(BACKEND_FILE),
                d.join("source-code").join(BACKEND_FILE),
            ] {
                if ok(&cand) {
                    return Some(cand);
                }
            }
        }
    }
    None
}

fn not_reparse(md: &std::fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        md.file_attributes() & 0x400 == 0
    }
    #[cfg(not(windows))]
    {
        let _ = md;
        true
    }
}

fn path_not_reparse(p: &std::path::Path) -> bool {
    std::fs::symlink_metadata(p)
        .map(|md| not_reparse(&md))
        .unwrap_or(false)
}

fn standalone_ready(dir: &std::path::Path) -> bool {
    for p in [
        dir.to_path_buf(),
        dir.join("runtime"),
        dir.join("runtime").join("python"),
    ] {
        if !path_not_reparse(&p) {
            return false;
        }
    }
    let backend = dir.join(BACKEND_FILE);
    let py = dir.join("runtime").join("python").join("python.exe");
    let ver = dir.join("bundle_version.txt");
    let manifest_path = dir.join("bundle_manifest.sha256");
    for p in [&backend, &py, &ver, &manifest_path] {
        if !path_not_reparse(p) {
            return false;
        }
    }
    let ver_ok = std::fs::read_to_string(&ver)
        .map(|v| v.trim() == APP_VERSION)
        .unwrap_or(false);
    if !ver_ok {
        return false;
    }
    let Ok(manifest_bytes) = std::fs::read(&manifest_path) else {
        return false;
    };
    if sha256_hex(&manifest_bytes) != env!("TOOLBOX_BUNDLE_MANIFEST_SHA256") {
        return false;
    }
    let Ok(manifest_text) = String::from_utf8(manifest_bytes) else {
        return false;
    };
    let mut seen_backend = false;
    let mut seen_py = false;
    let mut count = 0usize;
    for line in manifest_text.lines() {
        let mut parts = line.split_whitespace();
        let Some(hex) = parts.next() else { return false };
        let Some(rel) = parts.next() else { return false };
        if hex.len() != 64 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
            return false;
        }
        if rel.is_empty()
            || rel.starts_with('/')
            || rel.contains('\\')
            || rel.contains(':')
            || rel.split('/').any(|c| c.is_empty() || c == "." || c == "..")
        {
            return false;
        }
        let mut cur = dir.to_path_buf();
        for comp in rel.split('/') {
            cur = cur.join(comp);
            if !path_not_reparse(&cur) {
                return false;
            }
        }
        let Ok(bytes) = std::fs::read(&cur) else {
            return false;
        };
        if sha256_hex(&bytes) != hex.to_ascii_lowercase() {
            return false;
        }
        if rel == BACKEND_FILE {
            seen_backend = true;
        } else if rel == "runtime/python/python.exe" {
            seen_py = true;
        }
        count += 1;
    }
    if !(count > 0 && seen_backend && seen_py) {
        return false;
    }
    // Reject m?i file th?a trong runtime/ (vd evil.pth/sitecustomize.py) kh?ng c? trong manifest.
    let expected: std::collections::HashSet<String> = manifest_text
        .lines()
        .filter_map(|l| l.split_whitespace().nth(1).map(|s| s.to_string()))
        .collect();
    fn walk_runtime(
        dir: &std::path::Path,
        cur: &std::path::Path,
        expected: &std::collections::HashSet<String>,
    ) -> bool {
        let Ok(rd) = std::fs::read_dir(cur) else {
            return false;
        };
        for entry in rd.flatten() {
            let p = entry.path();
            if !path_not_reparse(&p) {
                return false;
            }
            if p.is_dir() {
                if !walk_runtime(dir, &p, expected) {
                    return false;
                }
            } else {
                let rel = p
                    .strip_prefix(dir)
                    .map(|r| r.to_string_lossy().replace('\\', "/"))
                    .unwrap_or_default();
                if !expected.contains(&rel) {
                    return false;
                }
            }
        }
        true
    }
    walk_runtime(dir, &dir.join("runtime"), &expected)
}

/// Thay các entry bundle quản lý (backend, runtime, manifest, version) từ staging
/// vào thư mục cài mà GIỮ NGUYÊN settings/logs/queue/history/Downloads/important_library.
fn remove_path(p: &std::path::Path) {
    if let Ok(md) = std::fs::symlink_metadata(p) {
        if md.is_dir() {
            let _ = std::fs::remove_dir_all(p);
        } else {
            let _ = std::fs::remove_file(p);
        }
    }
}

fn swap_managed(
    staging: &std::path::Path,
    dir: &std::path::Path,
    name: &str,
    old: &std::path::Path,
) -> bool {
    let dst = dir.join(name);
    let dst_exists = dst.symlink_metadata().is_ok();
    if dst_exists {
        if !path_not_reparse(&dst) {
            return false;
        }
        if std::fs::rename(&dst, old).is_err() {
            return false;
        }
    }
    let src = staging.join(name);
    if std::fs::rename(&src, &dst).is_err() {
        if dst_exists {
            let _ = std::fs::rename(old, &dst);
        }
        return false;
    }
    true
}

/// Thay c?c entry bundle qu?n l? (backend, runtime, manifest, version) t? staging
/// v?o th? m?c c?i m? GI? NGUY?N settings/logs/queue/history/Downloads/important_library.
fn install_staging(staging: &std::path::Path, dir: &std::path::Path) -> bool {
    if let Some(parent) = dir.parent() {
        if parent.exists() && !path_not_reparse(parent) {
            return false;
        }
    }
    if std::fs::create_dir_all(dir).is_err() {
        return false;
    }
    if !path_not_reparse(dir) {
        return false;
    }
    let pid = std::process::id();
    let old_runtime = dir.join(format!("runtime.old-{pid}"));
    let old_backend = dir.join(format!("toolbox_backend.py.old-{pid}"));
    let old_manifest = dir.join(format!("bundle_manifest.sha256.old-{pid}"));
    let old_ver = dir.join(format!("bundle_version.txt.old-{pid}"));
    let entries: [(&str, PathBuf); 4] = [
        ("runtime", old_runtime.clone()),
        (BACKEND_FILE, old_backend.clone()),
        ("bundle_manifest.sha256", old_manifest.clone()),
        ("bundle_version.txt", old_ver.clone()),
    ];
    for (_, old) in &entries {
        remove_path(old);
    }
    let mut done: Vec<(String, PathBuf)> = Vec::new();
    for (name, old) in &entries {
        if !swap_managed(staging, dir, name, old) {
            for (n, o) in done.iter().rev() {
                let d = dir.join(n);
                remove_path(&d);
                if o.symlink_metadata().is_ok() {
                    let _ = std::fs::rename(o, &d);
                }
            }
            return false;
        }
        done.push((name.to_string(), old.clone()));
    }
    if !standalone_ready(dir) {
        for (n, o) in done.iter().rev() {
            let d = dir.join(n);
            remove_path(&d);
            if o.symlink_metadata().is_ok() {
                let _ = std::fs::rename(o, &d);
            }
        }
        return false;
    }
    for (_, old) in &done {
        remove_path(old);
    }
    let _ = std::fs::remove_dir_all(staging);
    true
}

/// Exe đơn lẻ: lần đầu (hoặc sau auto-update) giải nén backend + runtime Python
/// đã nhúng vào %LOCALAPPDATA%\Toolbox\source-code bằng tar.exe của Windows.
/// Giải nén vào thư mục staging, verify hash, rồi mới thay thế bản cũ (fail-closed).
fn ensure_standalone_backend() {
    if let Some(p) = find_relative_backend(true) {
        let _ = BACKEND_SCRIPT_CACHE.set(p.to_string_lossy().into_owned());
        return;
    }
    let dir = standalone_source_dir();
    if standalone_ready(&dir) {
        let _ = BACKEND_SCRIPT_CACHE.set(
            dir.join(BACKEND_FILE).to_string_lossy().into_owned(),
        );
        return;
    }
    let Some(parent) = dir.parent() else {
        return;
    };
    if parent.exists() && !path_not_reparse(parent) {
        return;
    }
    if dir.symlink_metadata().is_ok() && !path_not_reparse(&dir) {
        return;
    }
    if std::fs::create_dir_all(parent).is_err() {
        return;
    }
    let staging = parent.join(format!("staging-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&staging);
    if std::fs::create_dir_all(&staging).is_err() {
        return;
    }
    let zip_name = "backend_bundle.zip";
    if std::fs::write(staging.join(zip_name), BACKEND_BUNDLE).is_err() {
        let _ = std::fs::remove_dir_all(&staging);
        return;
    }
    let sys_tar = std::env::var_os("SystemRoot")
        .map(|r| PathBuf::from(r).join("System32").join("tar.exe"))
        .filter(|p| p.is_file());
    // Fail-closed: chỉ dùng tar.exe của Windows, không fallback tên trần theo PATH.
    let Some(tar) = sys_tar else {
        let _ = std::fs::remove_dir_all(&staging);
        return;
    };
    // current_dir + đối số ASCII tương đối: tránh lỗi ANSI khi đường dẫn có dấu/Unicode.
    let ok = Command::new(&tar)
        .args(["-xf", zip_name])
        .current_dir(&staging)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        .status()
        .map(|s| s.success())
        .unwrap_or(false);
    let _ = std::fs::remove_file(staging.join(zip_name));
    if !ok || !standalone_ready(&staging) {
        let _ = std::fs::remove_dir_all(&staging);
        return;
    }
    if install_staging(&staging, &dir) {
        let _ = BACKEND_SCRIPT_CACHE.set(
            dir.join(BACKEND_FILE).to_string_lossy().into_owned(),
        );
    } else {
        let _ = std::fs::remove_dir_all(&staging);
    }
}

static BACKEND_SCRIPT_CACHE: OnceLock<String> = OnceLock::new();

fn backend_script() -> String {
    BACKEND_SCRIPT_CACHE
        .get_or_init(|| {
            if let Some(p) = find_relative_backend(true) {
                return p.to_string_lossy().into_owned();
            }
            let standalone_dir = standalone_source_dir();
            if standalone_ready(&standalone_dir) {
                return standalone_dir.join(BACKEND_FILE).to_string_lossy().into_owned();
            }
            // Fail-closed: không fallback đường dẫn tương đối theo CWD.
            String::new()
        })
        .clone()
}

fn label(s: &str) -> Element<'static, Message> {
    label_colored(s, pal().primary)
}

fn label_colored(s: &str, color: Color) -> Element<'static, Message> {
    text(s.to_string()).size(11).color(color).font(bold()).into()
}

fn field_label(s: &str) -> Element<'static, Message> {
    text(s.to_string()).size(11).color(pal().muted).font(bold()).into()
}

fn tip_line(s: &str) -> Element<'static, Message> {
    row![
        text("•").size(12).color(pal().dim),
        text(s.to_string()).size(12).color(pal().muted).line_height(1.35),
    ]
    .spacing(8)
    .into()
}

fn glossary_item(term: &str, desc: &str) -> Element<'static, Message> {
    column![
        text(term.to_string()).size(12).color(pal().text).font(bold()),
        text(desc.to_string())
            .size(11)
            .color(pal().muted)
            .line_height(1.3),
    ]
    .spacing(1)
    .into()
}

fn app_row(i: usize, name: &str, checked: bool) -> Element<'static, Message> {
    container(
        checkbox(checked)
            .label(name.to_string())
            .on_toggle(move |_| Message::ToggleApp(i))
            .size(16)
            .text_size(13)
            .style(checkbox_style),
    )
    .padding([5, 4])
    .width(Length::Fill)
    .into()
}

fn opt_check<'a>(
    label: &'static str,
    checked: bool,
    on_toggle: Message,
) -> Element<'a, Message> {
    checkbox(checked)
        .label(label)
        .on_toggle(move |_| on_toggle.clone())
        .size(15)
        .text_size(12)
        .style(checkbox_style)
        .into()
}

fn status_row(name: &str, value: &str, color: Color) -> Element<'static, Message> {
    row![
        dot(color),
        text(name.to_string()).size(13).color(pal().text).font(bold()),
        space::horizontal(),
        text(value.to_string()).size(12).color(color).font(bold()),
    ]
    .spacing(8)
    .align_y(iced::Center)
    .into()
}

fn action_row<'a>(
    desc: &'static str,
    btn: &'a str,
    msg: Message,
    primary: bool,
) -> Element<'a, Message> {
    container(
        row![
            text(desc).size(12).color(pal().muted).width(Length::Fill),
            if primary {
                btn_primary(btn, msg)
            } else {
                btn_small_secondary(btn, msg)
            },
        ]
        .spacing(12)
        .align_y(iced::Center),
    )
    .padding([7, 2])
    .width(Length::Fill)
    .into()
}

fn shortcut_row(keys: &'static str, desc: &'static str) -> Element<'static, Message> {
    row![
        container(
            text(keys)
                .size(10)
                .color(pal().muted)
                .font(bold())
        )
        .padding([3, 6])
        .style(kbd_style),
        text(desc).size(12).color(pal().muted),
    ]
    .spacing(10)
    .align_y(iced::Center)
    .into()
}

fn btn_primary<'a>(title: impl Into<String>, on_press: Message) -> Element<'a, Message> {
    button(text(title.into()).size(13).color(Color::WHITE).font(bold()))
        .on_press(on_press)
        .padding([10, 16])
        .style(primary_button_style)
        .into()
}

fn btn_secondary<'a>(title: impl Into<String>, on_press: Message) -> Element<'a, Message> {
    button(text(title.into()).size(13).color(pal().text))
        .on_press(on_press)
        .padding([10, 14])
        .style(secondary_button_style)
        .into()
}

fn btn_small_secondary<'a>(title: impl Into<String>, on_press: Message) -> Element<'a, Message> {
    button(
        text(title.into())
            .size(11)
            .color(pal().primary)
            .font(bold()),
    )
    .on_press(on_press)
    .padding([5, 9])
    .style(secondary_button_style)
    .into()
}

fn btn_small_danger<'a>(title: &'a str, on_press: Message) -> Element<'a, Message> {
    button(
        text(title.to_string())
            .size(11)
            .color(pal().danger)
            .font(bold()),
    )
    .on_press(on_press)
    .padding([5, 9])
    .style(secondary_button_style)
    .into()
}

fn btn_tiny<'a>(title: &'a str, on_press: Message) -> Element<'a, Message> {
    button(
        text(title.to_string())
            .size(11)
            .color(pal().primary)
            .font(bold()),
    )
    .on_press(on_press)
    // Vùng bấm ≥24×24px (WCAG 2.5.8): 11px text + padding dọc 6px mỗi bên.
    .padding([6, 8])
    .style(secondary_button_style)
    .into()
}

fn btn_danger<'a>(title: impl Into<String>, on_press: Message) -> Element<'a, Message> {
    button(text(title.into()).size(13).color(Color::WHITE).font(bold()))
        .on_press(on_press)
        .padding([10, 14])
        .style(danger_button_style)
        .into()
}

fn btn_admin<'a>(title: &'a str, on_press: Message) -> Element<'a, Message> {
    button(
        text(title.to_string())
            .size(11)
            .color(Color::WHITE)
            .font(bold()),
    )
    .on_press(on_press)
    .padding([6, 11])
    .style(admin_button_style)
    .into()
}

fn confirm_banner(kind: &'static str, seq: Option<u32>) -> Element<'static, Message> {
    let tag = seq.map(|s| format!("#{s}")).unwrap_or_else(|| "#?".into());
    let msg: String = match kind {
        "efi_hide" => {
            "Ẩn chữ cái ổ EFI/Recovery? Chỉ bỏ letter trên Explorer (mountvol /D) — KHÔNG xoá dữ liệu.".to_string()
        }
        "restore_point" => format!(
            "Khôi phục hệ thống về điểm {tag}? Máy sẽ KHỞI ĐỘNG LẠI và mọi thay đổi sau thời điểm đó sẽ mất."
        ),
        "delete_restore_point" => format!(
            "Xoá điểm khôi phục {tag}? Không thể hoàn tác (chỉ xoá điểm khôi phục này, không đụng dữ liệu cá nhân)."
        ),
        "activate_win" | "activate_office" | "activate_both" => {
            "Tải và chạy script Microsoft Activation Scripts (MAS) từ https://get.activated.win bằng PowerShell (đã xác minh SHA-256)? Cần mạng; script chạy với quyền của Toolbox và có thể cần Admin.".to_string()
        }
        "apply_tweaks" => format!(
            "Áp dụng {} tweak tối ưu an toàn (registry/hệ thống)? Nên bật Restore Point trước.",
            TWEAKS.len()
        ),
        "act_disk_cleanup" => {
            "Chạy DISM StartComponentCleanup /ResetBase (WinSxS) + Disk Cleanup? Có thể mất bản cập nhật Windows cũ để rollback — thao tác lâu.".to_string()
        }
        "act_temp_cleanup" => {
            "Xoá file tạm trong %TEMP%, %TMP% và C:\\Windows\\Temp?".to_string()
        }
        "act_ntp_pool" => {
            "Đổi đồng hồ hệ thống sang NTP pool.ntp.org (cần quyền Admin)?".to_string()
        }
        _ => "Dọn cache Windows Update? Dịch vụ WU sẽ dừng, xoá/đổi tên cache rồi chạy lại.".to_string(),
    };
    container(
        row![
            text(msg).size(12).color(pal().text).width(Length::Fill),
            btn_primary("Xác nhận", Message::ConfirmYes),
            btn_secondary("Huỷ", Message::ConfirmNo),
        ]
        .spacing(10)
        .align_y(iced::Center),
    )
    .padding(14)
    .width(Length::Fill)
    .style(|_theme| container::Style {
        background: Some(pal().warn_bg.into()),
        border: Border {
            color: pal().warn,
            width: 1.0,
            radius: 12.0.into(),
        },
        shadow: Shadow {
            color: with_alpha(pal().warn, 0.15),
            offset: Vector::new(0.0, 4.0),
            blur_radius: 14.0,
        },
        ..Default::default()
    })
    .into()
}

fn nav_button(
    code: &str,
    title: &str,
    idx: usize,
    active: usize,
    collapsed: bool,
) -> Element<'static, Message> {
    let on = idx == active;
    let badge = container(
        text(code.to_string())
            .size(11)
            .color(if on { pal().primary } else { pal().dim })
            .font(bold()),
    )
    .padding(if collapsed { [6, 8] } else { [3, 7] })
    .style(move |_theme| container::Style {
        background: Some(if on {
            with_alpha(pal().primary, 0.12).into()
        } else {
            Color::TRANSPARENT.into()
        }),
        border: Border {
            radius: 7.0.into(),
            ..Default::default()
        },
        ..Default::default()
    });
    let content: Element<'static, Message> = if collapsed {
        container(badge)
            .width(Length::Fill)
            .align_x(iced::alignment::Horizontal::Center)
            .into()
    } else {
        row![
            badge,
            text(title.to_string())
                .size(13)
                .color(if on { pal().primary } else { pal().muted })
                .font(if on { bold() } else { Font::default() }),
        ]
        .spacing(10)
        .align_y(iced::Center)
        .into()
    };
    button(content)
        .on_press(Message::Tab(idx))
        .padding(if collapsed { [8, 4] } else { [9, 10] })
        .width(Length::Fill)
        .style(move |_theme, status| nav_style(on, status))
        .into()
}

fn mode_pill(title: &str, idx: usize, active: usize) -> Element<'static, Message> {
    let on = idx == active;
    button(
        text(title.to_string())
            .size(12)
            .color(if on { pal().text } else { pal().muted })
            .font(if on { bold() } else { Font::default() }),
    )
    .on_press(Message::Mode(idx))
    .padding([7, 16])
    .style(move |_theme, status| segment_style(on, status))
    .into()
}

fn format_pill(label: &str, idx: usize, active: usize, video: bool) -> Element<'static, Message> {
    let on = idx == active;
    button(
        text(label.to_string())
            .size(12)
            .color(if on { Color::WHITE } else { pal().muted })
            .font(if on { bold() } else { Font::default() }),
    )
    .on_press(if video {
        Message::VideoQuality(idx)
    } else {
        Message::AudioFormat(idx)
    })
    .padding([8, 13])
    .style(move |_theme, status| chip_button_style(on, status))
    .into()
}

fn card<'a>(content: impl Into<Element<'a, Message>>) -> Element<'a, Message> {
    container(content)
        .padding(18)
        .width(Length::Fill)
        .style(card_style)
        .into()
}

fn dot(color: Color) -> Element<'static, Message> {
    container(space::horizontal())
        .width(7)
        .height(7)
        .style(move |_theme| container::Style {
            background: Some(color.into()),
            border: Border {
                radius: 99.0.into(),
                ..Default::default()
            },
            ..Default::default()
        })
        .into()
}

fn chip(label: &str, color: Color) -> Element<'static, Message> {
    container(
        row![
            dot(color),
            text(label.to_string())
                .size(11)
                .color(mix(color, pal().text, 0.25))
                .font(bold())
        ]
        .spacing(6)
        .align_y(iced::Center),
    )
    .padding([6, 11])
    .style(move |_theme| container::Style {
        background: Some(with_alpha(color, 0.10).into()),
        border: Border {
            color: with_alpha(color, 0.38),
            width: 1.0,
            radius: 99.0.into(),
        },
        ..Default::default()
    })
    .into()
}

fn log_color(line: &str) -> Color {
    if line.starts_with('✓') {
        pal().success
    } else if line.starts_with('❌') || line.starts_with("Lỗi") {
        pal().danger
    } else if line.starts_with('⚠') {
        pal().warn
    } else if line.starts_with('▶') {
        pal().primary
    } else if line.starts_with("Đang") {
        pal().cyan
    } else if line.starts_with('↩') {
        // Dark theme: violet gốc chỉ ~3.5:1 trên card → dùng accent (≥4.5:1).
        if DARK_MODE.load(Ordering::Relaxed) {
            pal().accent
        } else {
            pal().violet
        }
    } else if line.starts_with('•') {
        pal().text
    } else {
        pal().muted
    }
}

// ── Styles ────────────────────────────────────────────────────────────
// Swiss Minimalism: nền sáng sạch, viền xanh nhạt, CTA tím, heading xanh navy.
fn main_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(gradient(160.0, pal().bg_top, pal().bg_bottom)),
        ..Default::default()
    }
}

fn sidebar_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().sidebar.into()),
        border: Border {
            color: with_alpha(pal().border, 0.7),
            width: 1.0,
            radius: 0.0.into(),
        },
        ..Default::default()
    }
}

fn drawer_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().card.into()),
        border: Border {
            color: pal().border,
            width: 1.0,
            radius: 0.0.into(),
        },
        shadow: Shadow {
            color: with_alpha(Color::BLACK, 0.22),
            offset: Vector::new(-8.0, 0.0),
            blur_radius: 30.0,
        },
        ..Default::default()
    }
}

fn card_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().card.into()),
        border: Border {
            color: pal().border,
            width: 1.0,
            radius: 14.0.into(),
        },
        shadow: Shadow {
            color: with_alpha(pal().primary, 0.05),
            offset: Vector::new(0.0, 4.0),
            blur_radius: 16.0,
        },
        ..Default::default()
    }
}

// Panel phụ không viền (tránh "card lồng card"), phân biệt bằng nền dịu.
fn inner_card_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().input.into()),
        border: Border {
            radius: 10.0.into(),
            ..Default::default()
        },
        ..Default::default()
    }
}

fn divider_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().border.into()),
        ..Default::default()
    }
}

fn nav_style(on: bool, status: button::Status) -> button::Style {
    let hovered = matches!(status, button::Status::Hovered | button::Status::Pressed);
    button::Style {
        background: Some(if on {
            pal().hover_blue.into()
        } else if hovered {
            pal().hover_neutral.into()
        } else {
            Color::TRANSPARENT.into()
        }),
        text_color: if on { pal().primary } else { pal().muted },
        border: Border {
            color: Color::TRANSPARENT,
            width: 0.0,
            radius: 9.0.into(),
        },
        ..Default::default()
    }
}

fn primary_button_style(_theme: &Theme, status: button::Status) -> button::Style {
    let bg = match status {
        button::Status::Hovered => pal().violet_deep,
        button::Status::Pressed => mix(pal().violet_deep, Color::BLACK, 0.15),
        button::Status::Disabled => pal().card_hi,
        _ => pal().violet,
    };
    button::Style {
        background: Some(bg.into()),
        text_color: if matches!(status, button::Status::Disabled) {
            pal().dim
        } else {
            Color::WHITE
        },
        border: Border {
            color: Color::TRANSPARENT,
            width: 1.0,
            radius: 9.0.into(),
        },
        shadow: if matches!(status, button::Status::Disabled) {
            Shadow::default()
        } else {
            Shadow {
                color: with_alpha(pal().violet, 0.26),
                offset: Vector::new(0.0, 4.0),
                blur_radius: 12.0,
            }
        },
        ..Default::default()
    }
}

fn danger_button_style(_theme: &Theme, status: button::Status) -> button::Style {
    let bg = match status {
        button::Status::Hovered => mix(pal().danger_bg, Color::BLACK, 0.10),
        button::Status::Pressed => mix(pal().danger_bg, Color::BLACK, 0.22),
        button::Status::Disabled => pal().card_hi,
        _ => pal().danger_bg,
    };
    button::Style {
        background: Some(bg.into()),
        text_color: if matches!(status, button::Status::Disabled) {
            pal().dim
        } else {
            Color::WHITE
        },
        border: Border {
            color: Color::TRANSPARENT,
            width: 1.0,
            radius: 9.0.into(),
        },
        shadow: if matches!(status, button::Status::Disabled) {
            Shadow::default()
        } else {
            Shadow {
                color: with_alpha(pal().danger, 0.24),
                offset: Vector::new(0.0, 4.0),
                blur_radius: 12.0,
            }
        },
        ..Default::default()
    }
}

fn admin_button_style(_theme: &Theme, status: button::Status) -> button::Style {
    let bg = match status {
        button::Status::Hovered => pal().violet_deep,
        button::Status::Pressed => mix(pal().violet_deep, Color::BLACK, 0.15),
        _ => pal().violet,
    };
    button::Style {
        background: Some(bg.into()),
        text_color: Color::WHITE,
        border: Border {
            color: Color::TRANSPARENT,
            width: 1.0,
            radius: 99.0.into(),
        },
        shadow: Shadow {
            color: with_alpha(pal().violet, 0.22),
            offset: Vector::new(0.0, 2.0),
            blur_radius: 8.0,
        },
        ..Default::default()
    }
}

fn secondary_button_style(_theme: &Theme, status: button::Status) -> button::Style {
    let (bg, border) = match status {
        button::Status::Hovered => (pal().hover_blue, pal().accent),
        button::Status::Pressed => (pal().border, pal().primary),
        button::Status::Disabled => (pal().card_hi, pal().border),
        _ => (pal().hover_neutral, pal().input_border),
    };
    button::Style {
        background: Some(bg.into()),
        text_color: if matches!(status, button::Status::Disabled) {
            pal().dim
        } else {
            pal().primary
        },
        border: Border {
            color: border,
            width: 1.0,
            radius: 9.0.into(),
        },
        ..Default::default()
    }
}

fn segment_style(on: bool, status: button::Status) -> button::Style {
    let hovered = matches!(status, button::Status::Hovered);
    button::Style {
        background: Some(if on {
            pal().hover_blue.into() // #eff6ff
        } else if hovered {
            pal().input.into()
        } else {
            Color::TRANSPARENT.into()
        }),
        text_color: if on { pal().primary } else { pal().muted },
        border: Border {
            color: if on { pal().border_strong } else { Color::TRANSPARENT },
            width: 1.0,
            radius: 8.0.into(),
        },
        ..Default::default()
    }
}

fn chip_button_style(on: bool, status: button::Status) -> button::Style {
    let hovered = matches!(status, button::Status::Hovered);
    if on {
        button::Style {
            background: Some(pal().violet.into()),
            text_color: Color::WHITE,
            border: Border {
                color: pal().violet,
                width: 1.0,
                radius: 9.0.into(),
            },
            shadow: Shadow {
                color: with_alpha(pal().violet, 0.24),
                offset: Vector::new(0.0, 3.0),
                blur_radius: 10.0,
            },
            ..Default::default()
        }
    } else {
        button::Style {
            background: Some(if hovered {
                pal().hover_blue.into()
            } else {
                pal().card.into()
            }),
            text_color: if hovered { pal().primary } else { pal().muted },
            border: Border {
                color: if hovered { pal().border_strong } else { pal().border },
                width: 1.0,
                radius: 9.0.into(),
            },
            ..Default::default()
        }
    }
}

fn palette_card_style() -> container::Style {
    container::Style {
        background: Some(pal().card.into()),
        border: Border {
            color: pal().border_strong,
            width: 1.0,
            radius: 16.0.into(),
        },
        shadow: Shadow {
            color: with_alpha(Color::BLACK, 0.34),
            offset: Vector::new(0.0, 14.0),
            blur_radius: 36.0,
        },
        ..Default::default()
    }
}

fn palette_item_style(selected: bool, status: button::Status) -> button::Style {
    let hovered = matches!(status, button::Status::Hovered | button::Status::Pressed);
    button::Style {
        background: Some(if selected {
            pal().hover_blue.into()
        } else if hovered {
            pal().hover_neutral.into()
        } else {
            Color::TRANSPARENT.into()
        }),
        text_color: if selected { pal().primary } else { pal().muted },
        border: Border {
            color: if selected {
                pal().border_strong
            } else {
                Color::TRANSPARENT
            },
            width: 1.0,
            radius: 9.0.into(),
        },
        ..Default::default()
    }
}

fn kbd_style(_theme: &Theme) -> container::Style {
    container::Style {
        background: Some(pal().card_hi.into()),
        border: Border {
            color: pal().border,
            width: 1.0,
            radius: 5.0.into(),
        },
        ..Default::default()
    }
}

fn checkbox_style(_theme: &Theme, status: checkbox::Status) -> checkbox::Style {
    let (is_checked, hovered, disabled) = match status {
        checkbox::Status::Active { is_checked } => (is_checked, false, false),
        checkbox::Status::Hovered { is_checked } => (is_checked, true, false),
        checkbox::Status::Disabled { is_checked } => (is_checked, false, true),
    };
    checkbox::Style {
        background: if disabled {
            pal().card_hi.into()
        } else if is_checked {
            pal().primary.into()
        } else if hovered {
            pal().hover_blue.into()
        } else {
            pal().card.into()
        },
        icon_color: if disabled {
            pal().dim
        } else if is_checked {
            pal().on_primary
        } else {
            pal().text
        },
        border: Border {
            color: if disabled {
                pal().border
            } else if is_checked {
                pal().primary
            } else if hovered {
                pal().accent
            } else {
                pal().input_border
            },
            width: 1.0,
            radius: 5.0.into(),
        },
        // Chữ mờ + nền xám để checkbox disabled nhìn rõ là không bấm được.
        text_color: Some(if disabled { pal().dim } else { pal().text }),
    }
}

fn input_style(_theme: &Theme, status: text_input::Status) -> text_input::Style {
    let focused = matches!(status, text_input::Status::Focused { .. });
    text_input::Style {
        background: if focused {
            pal().card.into()
        } else {
            pal().input.into()
        },
        border: Border {
            color: if focused { pal().accent } else { pal().input_border },
            width: if focused { 1.5 } else { 1.0 },
            radius: 9.0.into(),
        },
        icon: pal().muted,
        placeholder: pal().dim,
        value: pal().text,
        selection: with_alpha(pal().accent, 0.22),
    }
}

fn progress_style(_theme: &Theme) -> progress_bar::Style {
    progress_bar::Style {
        background: pal().card_hi.into(),
        bar: gradient(90.0, pal().accent, pal().violet),
        border: Border {
            color: Color::TRANSPARENT,
            width: 0.0,
            radius: 99.0.into(),
        },
    }
}

fn main() -> iced::Result {
    if !acquire_single_instance() {
        return Ok(());
    }
    ensure_standalone_backend();
    // Resolve + verify backend một lần duy nhất lúc khởi động (cache OnceLock).
    let _ = backend_script();
    crate::tray::start();
    let (w, h, pos) = load_window_geometry();
    let min_w = MIN_WIN_W.min(w as i32).max(320) as f32;
    let min_h = MIN_WIN_H.min(h as i32).max(240) as f32;
    iced::application(App::boot, App::update, App::view)
        .window(iced::window::Settings {
            icon: iced::window::icon::from_file_data(LOGO_ICON_PNG, None).ok(),
            min_size: Some(iced::Size::new(min_w, min_h)),
            ..Default::default()
        })
        .title("Toolbox")
        .window_size((w, h))
        .position(pos)
        .theme(|_: &App| {
            if DARK_MODE.load(Ordering::Relaxed) {
                Theme::Dark
            } else {
                Theme::Light
            }
        })
        .subscription(App::subscription)
        .exit_on_close_request(false)
        .run()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn contrast_lum(c: Color) -> f32 {
        fn ch(v: f32) -> f32 {
            if v <= 0.03928 {
                v / 12.92
            } else {
                ((v + 0.055) / 1.055).powf(2.4)
            }
        }
        0.2126 * ch(c.r) + 0.7152 * ch(c.g) + 0.0722 * ch(c.b)
    }

    fn contrast(a: Color, b: Color) -> f32 {
        let la = contrast_lum(a);
        let lb = contrast_lum(b);
        (la.max(lb) + 0.05) / (la.min(lb) + 0.05)
    }

    #[test]
    fn pick_logical_work_area_handles_negative_and_mixed_dpi() {
        let primary_mon = WinRect {
            left: 0,
            top: 0,
            right: 1920,
            bottom: 1080,
        };
        let primary_work = WinRect {
            left: 0,
            top: 0,
            right: 1920,
            bottom: 1040,
        };
        // Màn hình phụ bên trái @150%: 1920x1080 physical → 1280x720 logical.
        let left_mon = WinRect {
            left: -1280,
            top: 0,
            right: 0,
            bottom: 720,
        };
        let left_work = WinRect {
            left: -1280,
            top: 0,
            right: 0,
            bottom: 680,
        };
        let mons = [(primary_mon, primary_work), (left_mon, left_work)];
        assert_eq!(pick_logical_work_area(-200, 300, &mons), Some(left_work));
        assert_eq!(pick_logical_work_area(500, 300, &mons), Some(primary_work));
        assert_eq!(pick_logical_work_area(-3000, 300, &mons), None);
    }

    #[test]
    fn window_geometry_is_clamped_to_work_area() {
        let work = WinRect {
            left: 0,
            top: 0,
            right: 1536,
            bottom: 825,
        };
        let bad = WinGeom {
            x: -500,
            y: -400,
            w: 4000,
            h: 3000,
        };
        let g = clamp_window_geom(bad, work, MIN_WIN_W, MIN_WIN_H);
        assert_eq!((g.w, g.h), (1516, 777));
        assert!(g.x >= work.left && g.y >= work.top);
        assert!(g.x + g.w as i32 <= work.right);
        assert!(g.y + g.h as i32 <= work.bottom);
        let small = clamp_window_geom(
            WinGeom {
                x: 10000,
                y: 10000,
                w: 200,
                h: 100,
            },
            work,
            MIN_WIN_W,
            MIN_WIN_H,
        );
        assert_eq!((small.w, small.h), (MIN_WIN_W as u32, MIN_WIN_H as u32));
        assert!(small.x + small.w as i32 <= work.right);
        assert!(small.y + small.h as i32 <= work.bottom);
        let r = clamp_window_geom(
            WinGeom {
                x: -7,
                y: -7,
                w: 1536,
                h: 801,
            },
            work,
            MIN_WIN_W,
            MIN_WIN_H,
        );
        assert_eq!((r.x, r.y), (0, 0));
    }

    #[test]
    fn dljob_json_has_no_removed_fields() {
        let job = DlJob {
            id: 0,
            url: "https://x/y".into(),
            mode: "1".into(),
            fmt: "MP3".into(),
            qual: "auto".into(),
            format_id: None,
            label: "MP3".into(),
            playlist: false,
            cookies: false,
            sponsorblock: false,
            subs_chapters: false,
            pot: false,
            sub_langs: "vi.*,en.*".into(),
        };
        let v = job.to_json();
        for k in ["archive", "proxy", "limit_rate"] {
            assert!(v.get(k).is_none(), "unexpected field {k}");
        }
        assert_eq!(v.as_object().unwrap().len(), 13);
        assert_eq!(v["id"], 0);
        let old = json!({"url":"https://old","mode":"2","fmt":"x","qual":"y","label":"z","archive":true,"proxy":"socks5://x","limit_rate":"500K"});
        let parsed = DlJob::from_json(&old).unwrap();
        assert_eq!(parsed.url, "https://old");
        assert_eq!(parsed.id, 0);
        assert_eq!(parsed.sub_langs, "vi.*,en.*");
    }

    #[test]
    fn cleanup_partial_removes_only_recent_partial_files() {
        let dir = std::env::temp_dir().join(format!(
            "toolbox_cleanup_test_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("sub")).unwrap();
        std::fs::write(dir.join("a.part"), b"x").unwrap();
        std::fs::write(dir.join("sub/b.tmp"), b"x").unwrap();
        std::fs::write(dir.join("keep.mp3"), b"x").unwrap();
        let since = SystemTime::now() - Duration::from_secs(5);
        let n = cleanup_partial_files_in(&dir, since);
        assert_eq!(n, 2);
        assert!(!dir.join("a.part").exists());
        assert!(!dir.join("sub/b.tmp").exists());
        assert!(dir.join("keep.mp3").exists());
        let future = SystemTime::now() + Duration::from_secs(60);
        assert_eq!(cleanup_partial_files_in(&dir, future), 0);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn palette_text_contrast_is_accessible() {
        for p in [&LIGHT, &DARK] {
            let pairs = [
                ("text/card", p.text, p.card),
                ("muted/card", p.muted, p.card),
                ("dim/card", p.dim, p.card),
                ("primary/card", p.primary, p.card),
                ("danger/card", p.danger, p.card),
                ("success/card", p.success, p.card),
                ("warn/card", p.warn, p.card),
            ];
            for (name, fg, bg) in pairs {
                let c = contrast(fg, bg);
                assert!(c >= 4.5, "{name} contrast {c:.2}");
            }
            assert!(contrast(Color::WHITE, p.violet) >= 4.5);
            assert!(contrast(Color::WHITE, p.danger_bg) >= 4.5);
            assert!(contrast(p.on_primary, p.primary) >= 4.5);
            let danger_tint = mix(p.card, p.danger, 0.08);
            for (name, fg, bg) in [
                ("accent/card", p.accent, p.card),
                ("dim/sidebar", p.dim, p.sidebar),
                ("dim/card_hi", p.dim, p.card_hi),
                ("danger/tint", p.danger, danger_tint),
            ] {
                let c = contrast(fg, bg);
                assert!(c >= 4.5, "{name} contrast {c:.2}");
            }
        }
        // Icon toast: nền màu trạng thái + chữ trắng (light) / chữ tối (dark).
        for (name, fg, bg) in [
            ("toast icon light success", Color::WHITE, LIGHT.success),
            ("toast icon light warn", Color::WHITE, LIGHT.warn),
            ("toast icon light danger", Color::WHITE, LIGHT.danger),
            ("toast icon light accent", Color::WHITE, LIGHT.accent),
            ("toast icon dark success", DARK.bg_bottom, DARK.success),
            ("toast icon dark warn", DARK.bg_bottom, DARK.warn),
            ("toast icon dark danger", DARK.bg_bottom, DARK.danger),
            ("toast icon dark accent", DARK.bg_bottom, DARK.accent),
            ("undo log dark accent/card", DARK.accent, DARK.card),
            ("undo log light violet/card", LIGHT.violet, LIGHT.card),
        ] {
            let c = contrast(fg, bg);
            assert!(c >= 4.5, "{name} contrast {c:.2}");
        }
    }

    #[test]
    fn palette_search_folds_vietnamese_diacritics() {
        assert_eq!(fold_vi("Tối ưu ĐỀU"), "toi uu deu");
        assert_eq!(fold_vi("Bảng LỆNH"), "bang lenh");
        let res = palette_filter("toi uu");
        assert!(res.iter().any(|c| c.id == "tab3"), "phải tìm thấy tab Sau Cài Win");
        let res2 = palette_filter("CAP NHAT");
        assert!(res2.iter().any(|c| c.id == "check_update"));
        // Rỗng → tối đa PALETTE_ROWS lệnh; luôn có lệnh đóng bảng.
        let all = palette_filter("");
        assert_eq!(all.len(), PALETTE_ROWS);
        assert!(all.iter().any(|c| c.id == "close"), "phải có lệnh đóng bảng");
        assert!(palette_filter("zzz_khong_co_lenh").is_empty());
        // Không trùng id lệnh.
        let mut ids: Vec<&str> = PALETTE_CMDS.iter().map(|c| c.id).collect();
        ids.sort_unstable();
        let before = ids.len();
        ids.dedup();
        assert_eq!(ids.len(), before, "id bảng lệnh không được trùng");
    }

    #[test]
    fn sidebar_widths_are_sane() {
        assert!(SIDEBAR_W_COLLAPSED < SIDEBAR_W);
    }

    #[test]
    fn decode_text_file_handles_bom_encodings() {
        assert_eq!(decode_text_file(b"hello"), "hello");
        assert_eq!(decode_text_file(&[0xEF, 0xBB, 0xBF, b'a']), "a");
        let mut u16le = vec![0xFF, 0xFE];
        for u in "https://a.com/x".encode_utf16() {
            u16le.extend_from_slice(&u.to_le_bytes());
        }
        assert_eq!(decode_text_file(&u16le), "https://a.com/x");
        let mut u32le = vec![0xFF, 0xFE, 0x00, 0x00];
        for ch in "ok".chars() {
            u32le.extend_from_slice(&(ch as u32).to_le_bytes());
        }
        assert_eq!(decode_text_file(&u32le), "ok");
        let mut u32be = vec![0x00, 0x00, 0xFE, 0xFF];
        for ch in "ok".chars() {
            u32be.extend_from_slice(&(ch as u32).to_be_bytes());
        }
        assert_eq!(decode_text_file(&u32be), "ok");
    }

    #[test]
    fn download_errors_are_friendly_and_classified() {
        let e403 = friendly_download_error("HTTP Error 403: Forbidden");
        assert!(e403.contains("Cookie"), "{e403}");
        let e404 = friendly_download_error("HTTP Error 404: Not Found");
        assert!(e404.contains("404"), "{e404}");
        assert!(friendly_download_error("read timed out").contains("mạng"));
        assert!(friendly_download_error("Failed to resolve 'x.invalid' (getaddrinfo failed)").contains("DNS"));
        assert!(friendly_download_error("No space left on device").contains("dung lượng"));
        assert!(friendly_download_error("Ổ đĩa còn quá ít dung lượng (12 MB trống)").contains("dung lượng"));
        assert!(!is_transient_download_error("Ổ đĩa còn quá ít dung lượng (12 MB trống)"));
        assert!(friendly_download_error("SSL: CERTIFICATE_VERIFY_FAILED").contains("SSL"));
        assert!(friendly_download_error("").contains("không rõ"));
        assert!(friendly_download_error("weird backend bug").starts_with("Lỗi tải:"));
        // Lỗi vĩnh viễn → không tự retry; lỗi mạng/5xx/mã thoát chung → có retry.
        assert!(!is_transient_download_error("HTTP Error 403: Forbidden"));
        assert!(!is_transient_download_error("HTTP Error 404: Not Found"));
        assert!(!is_transient_download_error("Unsupported URL"));
        assert!(!is_transient_download_error("No space left on device"));
        assert!(is_transient_download_error("read timed out"));
        assert!(is_transient_download_error("HTTP Error 503: Service Unavailable"));
        assert!(is_transient_download_error("HTTP Error 429: Too Many Requests"));
        assert!(is_transient_download_error("yt-dlp mã thoát 1"));
        // Placeholder yt-dlp không được hiển thị thành "còn Unknown / --:--".
        for p in ["", "Unknown", "--:--", "---b/s", "N/A", "---", "  --:--  "] {
            assert!(is_placeholder_progress_meta(p), "placeholder {p:?}");
        }
        for real in ["1.2MiB/s", "00:10", "04:25"] {
            assert!(!is_placeholder_progress_meta(real), "real {real:?}");
        }
    }

    #[test]
    fn dropped_text_extracts_clean_unique_urls() {
        let txt = "https://a.com/x\n  https://b.com/y  \nhttps://a.com/x\nno link here\n\"https://c.com/z\",\n";
        let urls = extract_urls_from_text(txt);
        assert_eq!(urls, vec!["https://a.com/x", "https://b.com/y", "https://c.com/z"]);
        assert!(extract_urls_from_text("hello world").is_empty());
        // BOM UTF-8 (Notepad) không được làm mất link đầu tiên; giới hạn tối đa 100 link.
        assert_eq!(
            extract_urls_from_text("\u{feff}https://a.com/x\n"),
            vec!["https://a.com/x"]
        );
        let many: String = (0..150).map(|i| format!("https://x.com/{i}\n")).collect();
        assert_eq!(extract_urls_from_text(&many).len(), 100);
        assert_eq!(short_url("https://example.com/abc", 12), "https://exa…");
        assert_eq!(short_url("https://example.com/abc", 40), "https://example.com/abc");
        assert_eq!(short_url("ngắn", 12), "ngắn");
        // Chỉ nhận link http/https thật; "ghichu.txt" không bị coi là URL.
        assert!(!App::is_probable_url("ghichu.txt"));
        assert!(!App::is_probable_url("youtube.com/watch?v=x"));
        assert!(App::is_probable_url("https://youtube.com/watch?v=x"));
        for bad in [
            "http:///a.b",
            "https://.x",
            "https://a..b/c",
            "https://-a.com/x",
            "https://a.com:abc/x",
            "https://user@a.com/x",
        ] {
            assert!(!App::is_probable_url(bad), "bad url {bad}");
        }
        assert!(App::is_probable_url("https://a.com:8080/x"));
        // Unicode làm to_lowercase đổi độ dài (KELVIN SIGN U+212A) không được panic.
        assert!(!App::is_probable_url("https://\u{212A}abc"));
        assert!(!App::is_probable_url("http://\u{212A}"));
    }

    #[test]
    fn sha256_known_vectors() {
        assert_eq!(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }

    #[test]
    fn toast_action_keeps_queue_bounded() {
        let mut app = App::default();
        for i in 0..6 {
            app.toast_action(
                ToastKind::Success,
                format!("T{i}"),
                "body",
                Some(("Mở", Message::Noop)),
            );
        }
        assert_eq!(app.toasts.len(), 4);
        assert!(app.toasts.iter().all(|t| t.action.is_some()));
        // Toast cũ nhất bị loại, toast mới nhất còn lại.
        assert_eq!(app.toasts.last().unwrap().title, "T5");
    }
}
