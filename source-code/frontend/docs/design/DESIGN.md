# Toolbox Rust UI — Design contract (v3.1.11)

Nguồn cảm hứng: **Swiss Minimalism + quiet chrome** (Linear 2026, Raycast command bar/settings,
Appian “tránh card lồng card”, NN/g progressive disclosure).

## Brief

- **Goal:** frontend Rust native (iced 0.14) sạch, sáng, chuyên nghiệp; Python là engine duy nhất.
- **Audience:** sinh viên / người dùng Windows phổ thông, thao tác nhanh 5 việc: tải media, tải app,
  kích hoạt, tinh chỉnh sau cài Win, đăng ký học VNU.
- **One action:** chọn tab ở sidebar → làm đúng 1 việc ở cột trái → theo dõi Trạng thái / Nhật ký bên phải.
- **Must have:** 5 tab đầy đủ chức năng, tiến độ + log thật, trạng thái Windows/Office thật, xác nhận
  thao tác nguy hiểm rõ ràng, phím tắt + bảng lệnh, drawer Cài đặt, giảm chuyển động.
- **Must avoid:** nhiều màu theo tab, chữ dưới 4.5:1, card lồng card, viền thừa, animation không tôn
  trọng “Giảm chuyển động”, chữ nhấp nháy do reset state khi overlay đổi slot.
- **References:** Linear (sidebar tối/dịu hơn nội dung, pill gọn), Raycast (command bar `Ctrl+K`,
  settings dạng panel, toast góc dưới), Stripe (card phẳng, nhịp 4/8px).

## Tokens (main.rs, `pal()` light/dark)

| Semantic | Light | Dark | Dùng cho |
|---|---|---|---|
| `bg_top → bg_bottom` | `#F8FAFC → #EFF6FF` | `#0B0E18 → #111422` | nền chính |
| `sidebar` | `#F3F6FB` | `#090B15` | thanh bên (dịu hơn card) |
| `card` | `#FFFFFF` | `#121724` | card nội dung |
| `card_hi` | `#E9EEF5` | `#1E2737` | track progress, badge |
| `input` | `#F8FAFC` | `#0B0F1A` | input, panel phụ không viền |
| `border / border_strong` | `#DBEAFE / #93C5FD` | xám-xanh alpha 0.20 / 0.42 | viền mảnh, focus/hover |
| `input_border` | `#7D8FA3` | xám-xanh alpha 0.60 | viền input/checkbox/secondary (≥3:1) |
| `text / muted / dim` | `#0F172A / #47566A / #5B6777` | `#F8FAFC / #CBD5E1 / #94A3B8` | chữ chính / phụ / metadata (≥4.5:1 trên card, sidebar, card_hi) |
| `primary` | `#1E3A8A` | `#93C5FD` | heading, nav active, link |
| `accent` | `#2563EB` | `#60A5FA` | focus, progress, chip bản mới (≥4.5:1 trên card) |
| `violet / violet_deep` | `#7C3AED / #6D28D9` | `#7D4CE6 / #6D28D9` | nút primary/CTA |
| `success / warn / danger` | `#047857 / #B45309 / #B91C1C` | `#4ADE80 / #FBBF24 / #F87171` | trạng thái, log, cảnh báo (danger trên nền tint 8% ≥4.5:1) |
| `scrim` | `#05080F` | `#05080F` | nền mờ sau drawer/palette (alpha 0.32 / 0.55·t) |

## Typography & spacing

- Font hệ thống (Segoe UI trên Windows); heading tab 20–21 bold, card title (label) 11 uppercase bold,
  body 12–13, metadata 11, gợi ý nhỏ 10–11.
- Nhịp 4px: main padding `[16, 22]`, card padding `18`, cột cách `16`, cụm trong card cách `10–14`,
  khoảng cách giữa hàng list `2–4`; radius card 14, panel phụ 10, drawer 0 (sát mép phải), control 9, pill 99.
- Panel phụ dùng nền `input` **không viền**; hàng hành động/checkbox phẳng, không box từng dòng.

## Layout (cửa sổ 980×620 tối thiểu; mặc định ~1160×675)

- **Sidebar** rộng 232px (thu gọn 76px, spring `iced_anim` 240ms): logo + tên + version + nút thu gọn;
  pill điều hướng 01–05 (active nền `hover_blue`, badge nhẹ, không viền); footer 2 hàng nút
  (Giao diện/Cài đặt · Cập nhật/Ẩn tray) + gợi ý `Ctrl+K`/`Ctrl+B`. Bản thu gọn: badge 01–05 +
  4 nút chữ ngắn Lệnh / Tối-Sáng / Cài / Ẩn.
- **Header:** tiêu đề tab 21 bold + mô tả 11; bên phải chỉ chip trạng thái (Backend, quyền, bản mới)
  và nút Chạy Admin khi chưa elevated.
- **Nội dung:** 2 cột `8:4` (trái cuộn, phải card Trạng thái + Nhật ký cuộn dọc; ở 980×620
  nút thao tác/hàng đợi/lịch sử xuống dòng riêng để không tràn ngang ~190px). Tab Sau Cài Win:
  card **Tối ưu an toàn** (1 nút + Hoàn tác + checkbox Restore Point + ghi chú 23 mục 2 cột gọn)
  và card **Công cụ** (hàng phẳng + Điểm khôi phục). Tab Tải Nhạc/Video: ghi chú & thuật ngữ **ẩn
  mặc định**, nút “Ghi chú & thuật ngữ (9 mục)” ngay dưới card nguồn tải.
- **Overlay (stack 4 slot cố định `[base, settings, toast, palette]`):**
  - **Cài đặt:** drawer phải 380px, backdrop mờ 32%, đóng bằng nút / `Esc` / click nền.
  - **Toast:** stack góc dưới-phải, trượt vào 220ms, tự ẩn 5.2s (có nút hành động), tối đa 4, nút ✕.
  - **Bảng lệnh `Ctrl+K`:** overlay giữa 560px, mở bằng spring, tự focus input, lọc không dấu tiếng
    Việt, `↑/↓` chọn, `Enter` chạy, `Esc` đóng; slot cố định để không mất focus khi toast ẩn/hiện.
  - **Skeleton:** shimmer khi backend chưa ping xong (`boot_ready = false`), tự tắt khi xong.

## Motion tokens

| Token | Giá trị | Dùng cho |
|---|---|---|
| `MOTION_FAST_MS` | 120ms | hover/press nút (spring `iced_anim::widget::button`) |
| `MOTION_BASE_MS` | 180ms | crossfade + trượt tab (ease-out cubic, 10px) |
| `MOTION_SLOW_MS` | 260ms | spring mở bảng lệnh (damping ~0.85) |
| sidebar spring | 240ms, damping 0.92 | thu gọn/mở rộng 232 ↔ 76px |
| toast | 220ms vào / 350ms mờ cuối | trượt từ phải 46px |
| skeleton | sin 5.5 rad/s | nhịp sáng tối thanh placeholder |

- `Giảm chuyển động` (Cài đặt, lưu `settings.json`) → mọi mode chuyển `Motion::INSTANT`, iced_anim
  `disabled(true)`, crossfade t = 1 tức thì.
- Không animation chạy khi nghỉ: subscription `motion_tick` chỉ bật khi skeleton/toast/focus chờ,
  `watch` chỉ bật khi `tray_close = true`, `tick` chỉ khi đang bận.

## Component states

| Component | Default | Hover | Pressed | Disabled |
|---|---|---|---|---|
| Primary | bg `violet`, trắng | `violet_deep` | tối hơn 15% | `card_hi` |
| Secondary (nhỏ) | bg `hover_neutral`, viền `input_border`, chữ `primary` | bg `hover_blue`, viền `accent` | bg `border` | `card_hi` |
| Pill chọn | bg `violet`, trắng | — | — | — |
| Pill chưa chọn | bg `card`, viền `border` | bg `hover_blue`, viền `border_strong` | — | — |
| Nav item | trong suốt, chữ `muted` | bg `hover_neutral` | active: bg `hover_blue`, chữ `primary` bold, không viền |
| Input | bg `input`, viền `input_border` | — | focus: bg `card`, viền `accent` 1.5px | — |
| Checkbox | bg `card`, viền `input_border` | bg `hover_blue`, viền `accent` | checked: bg `primary` | bg `card_hi`, viền `border`, chữ/icon `dim` |
| Palette item | trong suốt | bg `hover_neutral` | chọn: bg `hover_blue`, viền `border_strong` | — |

Trạng thái không chỉ dựa vào màu: dot + nhãn chữ (“Đã kích hoạt” / “Chưa kích hoạt” / “Không kiểm tra được”).

## Tải file & phản hồi (v3.1.11)

- **Nhập link:** ô URL + nút Dán + chip **CLIPBOARD** (gợi ý link, có nút “Dùng link này” / ✕) + kéo-thả file
  `.txt/.list/.urls` chứa danh sách link (banner “Thả file .txt…” khi hover file).
- **Lỗi & thử lại:** lỗi tạm thời (mạng/5xx/429/timeout, mã thoát chung) tự thử lại tối đa 2 lần
  1.5s → 3s, hiển thị đếm ngược; lỗi vĩnh viễn (400/401/403/404/410/unsupported/hết dung lượng) dừng ngay, hiện
  banner “LỖI TẢI GẦN NHẤT” + nút Thử lại/Bỏ qua và toast lỗi có nút Thử lại.
- **Trung tâm hoạt động (panel Trạng thái):** job đang tải (label + URL), progress, hàng đợi có
  nhãn “đang chờ” + ↑/↓/✕, lịch sử có trạng thái Xong/Đã huỷ/Lỗi + nút **Mở** file + ↻ tải lại;
  empty state hướng dẫn khi chưa có lịch sử.
- **Toast & notification:** toast cho phản hồi ngắn (xong/lỗi/cảnh báo, tự ẩn 5.2s, có nút hành
  động như Mở thư mục / Thử lại, không cướp focus); notification hệ thống (balloon) chỉ khi cửa
  sổ ẩn/thu nhỏ.
- **Tray menu:** Mở Toolbox · Mở thư mục tải · Thoát.

## Phím tắt (hiển thị trong drawer Cài đặt + gợi ý sidebar)

- `Ctrl+K` bảng lệnh · `Ctrl+B` thu gọn/mở sidebar · `Ctrl+D` sáng/tối · `Ctrl+1…5` chuyển tab ·
  `Ctrl+S` lưu log · `Esc` đóng palette/drawer/huỷ xác nhận.

## Logo

- Mark: ô bo góc gradient `#3B82F6 → #7C3AED`, chữ **T** trắng, sparkle 4 cánh `#FDE68A`.
- Assets: `logo-512.png` (gốc), `logo-256.png` (icon cửa sổ + resource exe), `logo-128.png` (sidebar
  32px khi thu gọn / 34px khi mở rộng, `ContentFit::Contain`), `logo.ico` (winresource trong `build.rs`).

## Do / Don't

- Dùng `pal()` trong `main.rs`, không thêm hex rời trong component.
- Không dùng emoji làm icon; ký hiệu ✓ ✕ ⚠ ▶ • ↻ ↩ ❌ ⬆ ⏳ ⏸ « » ■ ↑ ↓ ! i là glyph đơn đã kiểm tra render.
- Không thêm màu theo tab; nhấn mạnh bằng `violet` (CTA) hoặc `primary` (heading/nav).
- Không thêm lớp vào giữa stack overlay mà làm đổi index của palette (reset focus text_input).
- Mọi thay đổi UI phải giữ test contrast WCAG AA trong `cargo test`.
