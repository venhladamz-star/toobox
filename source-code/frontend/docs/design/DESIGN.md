# Toolbox Rust UI — Design contract

Nguồn: `ui-ux-pro-max --design-system "desktop utility toolbox light clean colorful"`
→ **Swiss Minimalism**, palette **"Knowledge blue + link purple + clean white"**.
Skill đã dùng: `design-router` → `ui-ux-pro-max` (direction + tokens) → `design-system` (token layers/states).

## Brief

- **Goal:** thay UI Tkinter bằng frontend Rust native (iced 0.14) sạch, sáng, chuyên nghiệp; Python vẫn là engine.
- **Audience:** sinh viên / người dùng Windows phổ thông, cần thao tác nhanh 5 việc: tải media, tải app, kích hoạt, tinh chỉnh sau cài Win, đăng ký học VNU.
- **One action:** chọn tab ở sidebar → làm đúng 1 việc ở cột trái → theo dõi kết quả ở panel "Trạng thái / Nhật ký" bên phải.
- **Must have:** 5 tab đầy đủ chức năng, tiến độ + log thật, trạng thái Windows/Office thật, xác nhận admin rõ ràng.
- **Must avoid:** gradient rực rỡ kiểu toy, nhiều màu ngẫu nhiên theo tab, chữ mờ dưới 4.5:1.
- **References:** Linear / Stripe light dashboard (nền sáng, 1 khối màu đậm làm neo thị giác, card trắng viền mảnh).
- **Approver:** chủ dự án (user).

## Tokens (primitive → semantic)

| Semantic | Hex | Dùng cho |
|---|---|---|
| `bg` | `#F8FAFC` → `#EFF6FF` | nền chính (gradient rất nhẹ) |
| `surface` / `card` | `#FFFFFF` | sidebar, card |
| `muted` | `#E9EEF5` | track progress, nền phụ |
| `field` | `#F8FAFC` | input, row, inner card |
| `border` | `#DBEAFE` | viền card, divider (xanh nhạt) |
| `border-strong` | `#93C5FD` | viền focus/hover (blue-300) |
| `control-border` | `#7D8FA3` | viền input/checkbox/secondary button (≥3:1 trên trắng) |
| `ink` | `#0F172A` | chữ chính (17:1 trên trắng) |
| `muted-fg` | `#475569` | chữ phụ (7.4:1) |
| `dim` | `#64748B` | metadata nhỏ (4.8:1) |
| `primary` | `#1E3A8A` | heading, nav active, hero navy |
| `secondary` | `#3B82F6` | accent xanh, progress bar |
| `accent / CTA` | `#7C3AED` | nút primary, pill đang chọn (trắng trên tím 5.9:1) |
| `accent-hover` | `#6D28D9` | hover CTA |
| `success` | `#047857` | trạng thái đã kích hoạt / log ✓ |
| `warn` | `#B45309` | chưa kiểm tra / cảnh báo |
| `danger` | `#DC2626` | lỗi, chưa kích hoạt |

Hero header: gradient `#1E3A8A → #302E82`, chữ trắng, chip trắng mờ 12%.
Không còn màu riêng cho từng tab; mọi tab dùng chung hệ token ở trên.

## Typography & spacing

- Font hệ thống (ưu tiên Outfit / Work Sans nếu bundle sau); heading 25–26 bold, card title 14–15 bold,
  eyebrow 10 uppercase bold, body 12–13, log 12 line-height 1.4.
- Padding: main 18–22, card 20, inner row [9, 11], gap cột 14–16; radius card 14, control 8–10, pill 9.

## Component states

| Component | Default | Hover | Pressed | Disabled |
|---|---|---|---|---|
| Primary button | bg `#7C3AED`, trắng | `#6D28D9` | tối hơn 15% | `#E9EEF5`, chữ trắng |
| Secondary button | bg `#F1F5F9`, viền `#7D8FA3`, chữ `#1E3A8A` | bg `#EFF6FF`, viền `#3B82F6` | bg `#DBEAFE`, viền `#1E3A8A` | `#E9EEF5` |
| Pill chọn | bg `#7C3AED`, trắng | — | — | — |
| Pill chưa chọn | trắng, viền `#DBEAFE` | bg `#EFF6FF`, viền `#93C5FD` | — | — |
| Input | bg `#F8FAFC`, viền `#7D8FA3` | — | focus: bg trắng, viền `#3B82F6` 1.5px | — |
| Checkbox | trắng, viền `#7D8FA3` | bg `#EFF6FF`, viền `#3B82F6` | checked: `#1E3A8A`, icon trắng | — |
| Nav item | trong suốt, chữ `#475569` | bg `#F1F5F9` | active: bg `#EFF6FF`, viền `#93C5FD`, chữ `#1E3A8A` | — |

Trạng thái không chỉ dựa vào màu: có dot + nhãn chữ ("Đã kích hoạt" / "Chưa kích hoạt" / "Không kiểm tra được").

## Layout

Sidebar cố định 232px (logo + 5 nav + card ENGINE) | main: hero header (navy, tiêu đề + chips) |
2 cột: trái `FillPortion(8)` scrollable (card nội dung), phải `FillPortion(4)` card Trạng thái + Nhật ký.
Cửa sổ mặc định 1160×675 logical, co giãn; Windows 1920×1080 @125% đã test.

## Logo

- Mark: ô bo góc gradient `#3B82F6 → #7C3AED`, chữ **T** trắng bo góc, sparkle 4 cánh `#FDE68A` góc trên-phải.
- Assets: `assets/logo-512.png` (gốc), `logo-256.png` (icon cửa sổ + resource exe), `logo-128.png` (sidebar), `logo.ico` (Windows exe icon, nhúng qua `build.rs` + `winresource`).
- Sidebar hiển thị 38×38 logical, giữ tỉ lệ (`ContentFit::Contain`).

## Do / Don't

- Dùng token trong `main.rs` (khối `const` trên cùng), không thêm hex rời trong component.
- Không dùng emoji làm icon; ký hiệu ✓ ✕ ⚠ ▶ là glyph đơn, đã kiểm tra render.
- Không thêm màu theo tab; muốn nhấn mạnh dùng `accent` (tím) hoặc `primary` (navy).
