# Toolbox backend — Python engine cho frontend Rust (bridge JSON-line thường trú).
# Chỉ chứa logic backend; không còn Tkinter/UI.
import time
import os
import sys
import re
import base64
import socket
import tempfile
import random
import struct
import subprocess
import urllib.request
import zipfile
import shutil
import urllib.parse
import locale
import json
import hashlib
import ctypes
import io

APP_VERSION = "3.2.15"


class DummyStream(io.StringIO):
    def write(self, s):
        return None

    def flush(self):
        return None

    def fileno(self):
        return 1


if sys.stdout is None or not hasattr(sys.stdout, "fileno"):
    sys.stdout = DummyStream()
if sys.stderr is None or not hasattr(sys.stderr, "fileno"):
    sys.stderr = DummyStream()

OFFICE_PATHS = (
    r"C:\Program Files\Microsoft Office",
    r"C:\Program Files (x86)\Microsoft Office",
    r"C:\Program Files\Microsoft Office 15",
)


def find_ospp_vbs():
    """Đường dẫn OSPP.VBS của Office đã cài (nếu có)."""
    for root in OFFICE_PATHS:
        for rel in (("Office16", "OSPP.VBS"), ("root", "Office16", "OSPP.VBS")):
            path = os.path.join(root, *rel)
            if os.path.isfile(path):
                return path
    return ""


def parse_ospp_status(text):
    """Tách LICENSE NAME / LICENSE STATUS / ERROR CODE từ output ospp.vbs."""
    data = {}
    for line in (text or "").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().upper()
        if key in (
            "LICENSE NAME",
            "LICENSE STATUS",
            "ERROR CODE",
            "ERROR DESCRIPTION",
            "SKU ID",
            "PRODUCT ID",
        ):
            data[key.lower().replace(" ", "_")] = value.strip()
    return data


def parse_ospp_licenses(text):
    """Tách output ospp.vbs /dstatus thành nhiều block license (1 block / sản phẩm)."""
    blocks = []
    cur = {}
    fields = (
        "LICENSE NAME",
        "LICENSE STATUS",
        "ERROR CODE",
        "ERROR DESCRIPTION",
        "SKU ID",
        "PRODUCT ID",
    )
    for line in (text or "").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().upper()
        if key == "PRODUCT ID" and cur:
            blocks.append(cur)
            cur = {}
        if key in fields:
            cur[key.lower().replace(" ", "_")] = value.strip()
    if cur:
        blocks.append(cur)
    return blocks


def find_ohook_sppc(office_paths=None, sig_check=None):
    """Tìm sppc.dll do MAS Ohook cài trong thư mục Office.

    Ohook thay sppc.dll bằng bản custom nhỏ (~9 KB, không có chữ ký Microsoft)
    nên OSPP.VBS /dstatus vẫn báo grace expired dù Office đã được kích hoạt.
    Trả đường dẫn sppc.dll Ohook hoặc ''.
    """
    paths = OFFICE_PATHS if office_paths is None else office_paths
    sig_check = sig_check or authenticode_status
    rels = (
        ("root", "vfs", "SystemX86", "sppc.dll"),
        ("root", "vfs", "System64", "sppc.dll"),
        ("root", "vfs", "System", "sppc.dll"),
        ("root", "Office16", "sppc.dll"),
        ("Office16", "sppc.dll"),
    )
    for root in paths:
        for rel in rels:
            cand = os.path.join(root, *rel)
            if not os.path.isfile(cand):
                continue
            try:
                size = os.path.getsize(cand)
            except OSError:
                continue
            if not (0 < size < 60000):
                continue
            try:
                sig = sig_check(cand)
            except Exception:
                sig = "Unknown"
            # Allowlist tường minh: chỉ dll bị thay/không ký mới là Ohook;
            # None/Unknown/UnknownError/status lạ → bỏ qua, không báo kích hoạt giả.
            if sig in ("NotSigned", "HashMismatch"):
                return cand
    return ""


def office_license_status(runner=None):
    """Đọc trạng thái license Office. Không kích hoạt, không sửa gì.

    Nhận diện cả Office kích hoạt bằng Ohook (sppc.dll custom trong thư mục
    Office) — trường hợp này OSPP.VBS /dstatus vẫn báo NOTIFICATIONS/grace
    expired nên nếu chỉ đọc OSPP sẽ báo sai là chưa kích hoạt.
    """
    ohook_path = find_ohook_sppc()
    path = find_ospp_vbs()
    ohook_res = {
        "installed": True,
        "checked": True,
        "activated": True,
        "ohook": True,
        "activation_method": "ohook",
        "ohook_path": ohook_path,
    }
    if not path:
        if ohook_path:
            return ohook_res
        return {"installed": False, "checked": False}
    runner = runner or run_cmd
    try:
        rc, out = runner(["cscript", "//nologo", path, "/dstatus"], timeout=60)
    except Exception as exc:
        if ohook_path:
            return dict(ohook_res, error=str(exc))
        return {"installed": True, "checked": False, "error": str(exc)}
    if rc != 0:
        if ohook_path:
            return dict(ohook_res, error=(out or "")[-200:])
        return {"installed": True, "checked": False, "error": (out or "")[-200:]}
    blocks = parse_ospp_licenses(out)
    licensed = [
        b
        for b in blocks
        if "LICENSED" in (b.get("license_status") or "").upper()
        and b.get("error_code", "") in ("0x00000000", "0")
    ]
    data = (
        licensed[0] if licensed else (blocks[-1] if blocks else parse_ospp_status(out))
    )
    data = dict(data)
    data["activated"] = bool(licensed)
    data["ohook"] = bool(ohook_path)
    data["activation_method"] = (
        "ospp" if licensed else ("ohook" if ohook_path else "none")
    )
    if ohook_path:
        data["activated"] = True
        data["ohook_path"] = ohook_path
    return dict({"installed": True, "checked": True}, **data)


OFFICE_SOURCES = {
    "hs2016": {
        "label": "  TẢI OFFICE 2016 HOME & STUDENT   📥",
        "desc": "Bản nhẹ nhất, chạy mượt máy yếu — Word/Excel/PowerPoint/OneNote cơ bản",
        "name": "Office 2016 Home & Student",
        "file": "Office2016HomeStudent.img",
        "url": (
            "https://officecdn.microsoft.com/db/492350f6-3a01-4f97-"
            "b9c0-c7c6ddf67d60/media/en-us/HomeStudentRetail.img"
        ),
    },
    "hs2019": {
        "label": "  TẢI OFFICE 2019 HOME & STUDENT   📥",
        "desc": "Mới hơn 2016: vẽ tay Ink, hiệu ứng Morph, hàm Excel TEXTJOIN/IFS",
        "name": "Office 2019 Home & Student",
        "file": "Office2019HomeStudent.img",
        "url": (
            "https://officecdn.microsoft.com/db/492350f6-3a01-4f97-"
            "b9c0-c7c6ddf67d60/media/en-us/HomeStudent2019Retail.img"
        ),
    },
    "hs2021": {
        "label": "  TẢI OFFICE 2021 HOME & STUDENT   📥",
        "desc": "Mới hơn 2019: cộng tác thời gian thực, XLOOKUP, giao diện theo Win 11",
        "name": "Office 2021 Home & Student",
        "file": "Office2021HomeStudent.img",
        "url": (
            "https://officecdn.microsoft.com/db/492350f6-3a01-4f97-"
            "b9c0-c7c6ddf67d60/media/en-us/HomeStudent2021Retail.img"
        ),
    },
    "hs2024": {
        "label": "  TẢI OFFICE 2024 HOME   📥",
        "desc": "Mới nhất: giao diện mới, Excel nhanh hơn, kiểm tra trợ năng, ODF 1.4",
        "name": "Office 2024 Home",
        "file": "Office2024Home.img",
        "url": (
            "https://officecdn.microsoft.com/db/492350f6-3a01-4f97-"
            "b9c0-c7c6ddf67d60/media/en-us/Home2024Retail.img"
        ),
    },
}

# ── Tab Tải App: nguồn cài chính thức của 16 phần mềm (đã probe HEAD 200) ──
# kind='direct' → url cố định của hãng
# kind='github' → lấy file mới nhất từ GitHub API (repo hãng tự phát hành)
# kind='page'   → tải trang chính thức rồi regex ra link file
# Thêm app = thêm 1 dict vào danh sách này, giao diện tự hiện thêm dòng tick.
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
APP_SOURCES = [
    # 🌐 Trình duyệt
    {
        "key": "chrome",
        "name": "Google Chrome",
        "group": "browser",
        "kind": "direct",
        "file": "ChromeSetup.msi",
        "url": "https://dl.google.com/chrome/install/googlechromestandaloneenterprise64.msi",
    },
    {
        "key": "firefox",
        "name": "Firefox",
        "group": "browser",
        "kind": "direct",
        "file": "FirefoxSetup.exe",
        "url": "https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=vi",
    },
    {
        "key": "brave",
        "name": "Brave",
        "group": "browser",
        "kind": "direct",
        "file": "BraveBrowserSetup.exe",
        "url": "https://laptop-updates.brave.com/latest/win/x64",
    },
    {
        "key": "coccoc",
        "name": "Cốc Cốc",
        "group": "browser",
        "kind": "direct",
        "file": "CocCocSetup.exe",
        "url": "https://files.coccoc.com/browser/x64/coccoc_standalone_vi.exe",
    },
    # 💬 Nhắn tin
    {
        "key": "zalo",
        "name": "Zalo",
        "group": "chat",
        "kind": "direct",
        "file": "ZaloSetup.exe",
        "headers": {"User-Agent": BROWSER_UA},
        "url": "https://zalo.me/download/zalo-pc",
    },
    {
        "key": "telegram",
        "name": "Telegram",
        "group": "chat",
        "kind": "github",
        "repo": "telegramdesktop/tdesktop",
        "asset": r"^td-setup-win-x64-.*\.exe$",
        "file": "TelegramSetup.exe",
    },
    {
        "key": "discord",
        "name": "Discord",
        "group": "chat",
        "kind": "direct",
        "file": "DiscordSetup.exe",
        "url": "https://discord.com/api/download?platform=win",
    },
    # ⌨ Bộ gõ tiếng Việt
    {
        "key": "evkey",
        "name": "EVKey (bản portable)",
        "group": "input",
        "kind": "github",
        "repo": "lamquangminh/EVKey",
        "asset": r"^EVKey\.zip$",
        "file": "EVKey.zip",
        "zip": True,
        "run": "x64/EVKey64.exe",
    },
    {
        "key": "unikey",
        "name": "UniKey",
        "group": "input",
        "kind": "direct",
        "file": "UniKeySetup.exe",
        "url": "https://sourceforge.net/projects/unikey/files/latest/download",
    },
    # 🛠 Tiện ích
    {
        "key": "ultraviewer",
        "name": "UltraViewer",
        "group": "tools",
        "kind": "page",
        "page": "https://www.ultraviewer.net/en/download.html",
        "pattern": r'href="(UltraViewer[^"]+\.exe)"',
        "file": "UltraViewerSetup.exe",
    },
    {
        "key": "anydesk",
        "name": "AnyDesk",
        "group": "tools",
        "kind": "direct",
        "file": "AnyDesk.exe",
        "url": "https://download.anydesk.com/AnyDesk.exe",
    },
    {
        "key": "7zip",
        "name": "7-Zip",
        "group": "tools",
        "kind": "github",
        "repo": "ip7z/7zip",
        "asset": r"^7z\d+-x64\.exe$",
        "file": "7-Zip-x64.exe",
    },
    {
        "key": "vlc",
        "name": "VLC media player",
        "group": "tools",
        "kind": "page",
        "page": "https://www.videolan.org/vlc/download-windows.html",
        "pattern": r'href="(//get\.videolan\.org/vlc/[\d.]+/win64/vlc-[\d.]+-win64\.exe)"',
        "file": "VLC-x64.exe",
    },
    {
        "key": "notepadpp",
        "name": "Notepad++",
        "group": "tools",
        "kind": "github",
        "repo": "notepad-plus-plus/notepad-plus-plus",
        "asset": r"\.Installer\.x64\.exe$",
        "file": "NotepadPlusPlus-x64.exe",
    },
    {
        "key": "vscode",
        "name": "Visual Studio Code",
        "group": "tools",
        "kind": "direct",
        "file": "VSCodeUserSetup.exe",
        "url": "https://code.visualstudio.com/sha/download?build=stable&os=win32-x64-user",
    },
    {
        "key": "zoom",
        "name": "Zoom Workplace",
        "group": "tools",
        "kind": "direct",
        "file": "ZoomInstallerFull.exe",
        "url": "https://zoom.us/client/latest/ZoomInstallerFull.exe",
    },
]


class AppSourceError(Exception):
    """Không tìm được link tải chính thức — log lý do rồi bỏ qua app này."""


class _NoHttpsDowngrade(urllib.request.HTTPRedirectHandler):
    """Chặn redirect HTTPS → HTTP (trừ loopback khi test/dev)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        old = urllib.parse.urlparse(req.full_url)
        new = urllib.parse.urlparse(newurl)
        host = (new.hostname or "").lower()
        if (
            old.scheme == "https"
            and new.scheme != "https"
            and host not in ("127.0.0.1", "localhost", "::1")
        ):
            raise urllib.error.URLError(
                "Chặn redirect HTTPS → HTTP không an toàn: %s" % newurl
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_url(req, timeout=60):
    return urllib.request.build_opener(_NoHttpsDowngrade()).open(req, timeout=timeout)


def _http_get_text(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": BROWSER_UA})
    with _open_url(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def _validate_app_download_url(url, ref_url):
    """URL tải phải là http/https, không downgrade từ trang https, cùng miền nguồn."""
    raw = str(url or "").strip()
    if not raw or "\\" in raw or "@" in raw or any(ord(ch) <= 32 for ch in raw):
        raise AppSourceError("URL tải không hợp lệ: %s" % url)
    try:
        p = urllib.parse.urlparse(raw)
        rp = urllib.parse.urlparse(str(ref_url or ""))
        host = (p.hostname or "").lower()
        ref_host = (rp.hostname or "").lower()
        if p.username is not None or p.password is not None:
            raise ValueError("userinfo")
        _ = p.port
    except Exception:
        raise AppSourceError("URL tải không hợp lệ: %s" % url)
    if p.scheme not in ("http", "https") or not host:
        raise AppSourceError("URL tải không hợp lệ: %s" % url)
    if rp.scheme == "https" and p.scheme != "https":
        raise AppSourceError("URL tải bị hạ cấp khỏi HTTPS: %s" % url)
    if ref_host:
        base = ".".join(ref_host.split(".")[-2:])
        if host != ref_host and host != base and not host.endswith("." + base):
            raise AppSourceError("host tải không nằm trong miền chính thức: %s" % host)
    return url


def resolve_app_url(app, http_get=None):
    """Trả URL tải file cài của app, hoặc raise AppSourceError để bỏ qua app."""
    kind = app.get("kind")
    if kind == "direct":
        return _validate_app_download_url(app["url"], app["url"])
    http_get = http_get or _http_get_text
    if kind == "github":
        try:
            data = json.loads(
                http_get(
                    "https://api.github.com/repos/%s/releases/latest" % app["repo"]
                )
            )
        except Exception as e:
            raise AppSourceError("không gọi được GitHub API: %s" % e)
        ref = "https://github.com/%s" % app["repo"]
        for asset in data.get("assets") or []:
            if re.search(app["asset"], asset.get("name", "")):
                return _validate_app_download_url(asset["browser_download_url"], ref)
        raise AppSourceError("bản phát hành mới nhất không có file phù hợp")
    if kind == "page":
        try:
            html = http_get(app["page"])
        except Exception as e:
            raise AppSourceError("không tải được trang %s: %s" % (app["page"], e))
        m = re.search(app["pattern"], html)
        if not m:
            raise AppSourceError("trang %s không còn chứa link tải" % app["page"])
        resolved = urllib.parse.urljoin(app["page"], m.group(1))
        return _validate_app_download_url(resolved, app["page"])
    raise AppSourceError("kind không hỗ trợ: %s" % kind)


def apps_download_dir():
    """Thư mục riêng chứa file cài: Desktop\\Toolbox Apps."""
    return os.path.join(os.path.expanduser("~"), "Desktop", "Toolbox Apps")


def ffmpeg_zip_top_folders(names):
    """Thứ tự top-folder AN TOÀN trong zip (bỏ '.', '..', ổ đĩa, trailing dot/space)."""
    out, seen = [], set()
    for name in names or []:
        top = str(name).replace("\\", "/").split("/")[0].strip()
        if not top or top in (".", "..") or ":" in top or top.endswith((".", " ")):
            continue
        if top not in seen:
            seen.add(top)
            out.append(top)
    return out


def _fetch_to_file(url, headers, dest, on_chunk=None, timeout=60):
    """Tải streaming về dest QUA FILE .part rồi os.replace() — file dở không bao
    giờ được ghi ra dest (dest cũ giữ nguyên nếu tải hỏng giữa chừng).

    on_chunk(số_byte_vừa_đọc, tổng_byte_hoặc_None). Trả về số byte đã tải.
    """
    _assert_no_reparse(dest)
    req = urllib.request.Request(url, headers=headers or {"User-Agent": BROWSER_UA})
    tmp = dest + ".part"
    _assert_no_reparse(tmp)
    n = 0
    total = None
    try:
        with _open_url(req, timeout=timeout) as resp:
            raw = resp.headers.get("Content-Length")
            total = int(raw) if raw and raw.isdigit() else None
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    n += len(chunk)
                    if on_chunk:
                        on_chunk(len(chunk), total)
        # Server cắt giữa chừng mà http.client không nổ → bắt bằng số byte
        if total is not None and n != total:
            raise IOError("Tải dở: %d/%d byte" % (n, total))
        os.replace(tmp, dest)
        return n
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise


PINNED_YTDLP_SHA256 = "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6"
PINNED_DENO_SHA256 = "428008ea031e5de664a50d321e1f628bde45d6d40d333e861868b1af412340b2"
PINNED_FFMPEG_SHA256 = "67ebae5443a237daddee991149f328a87bc74d977a13ab2ab132b2e4314a1636"
PINNED_YTDLP_VERSION = "2026.12.12"
PINNED_DENO_VERSION = "2.9.10"
_YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/download/%s/yt-dlp.exe" % PINNED_YTDLP_VERSION
_YTDLP_SUMS_URL = (
    "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS"
)
_DENO_ZIP_URL = (
    "https://github.com/denoland/deno/releases/download/v%s/"
    "deno-x86_64-pc-windows-msvc.zip" % PINNED_DENO_VERSION
)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _checksum_for(text, filename):
    """Tìm hash trong file SHA2-256SUMS: '<hex>  <filename>'."""
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
            return parts[0].lower()
    return ""


def verify_ytdlp_checksum(path, sums_text=None, fetch_text=None, target_name=None):
    """Verify SHA-256 của yt-dlp.exe. True/False; raise nếu không lấy được sums."""
    name = target_name or os.path.basename(path)
    if sums_text is None:
        sums_text = (fetch_text or _http_get_text)(_YTDLP_SUMS_URL)
    want = _checksum_for(sums_text, name)
    if not want:
        raise RuntimeError("Không tìm thấy checksum cho %s" % name)
    got = _sha256_file(path)
    return got == want


def github_asset_digest(repo, asset_name, fetch_text=None):
    """SHA-256 digest của GitHub release asset (API trả 'sha256:<hex>')."""
    url = "https://api.github.com/repos/%s/releases/latest" % repo
    data = json.loads((fetch_text or _http_get_text)(url))
    for asset in data.get("assets") or []:
        if asset.get("name") == asset_name:
            digest = (asset.get("digest") or "").lower()
            if digest.startswith("sha256:"):
                return digest.split(":", 1)[1]
    return ""


def authenticode_status(path, runner=None):
    """Trạng thái chữ ký Authenticode: Valid / NotSigned / HashMismatch..."""
    runner = runner or run_cmd
    quoted = str(path).replace("'", "''")
    ps = (
        "Get-AuthenticodeSignature -LiteralPath '%s' | "
        "Select-Object -ExpandProperty Status" % quoted
    )
    rc, out = runner([_PS_EXE, "-NoProfile", "-Command", ps], timeout=30)
    if rc != 0:
        return "Unknown"
    return (
        (out or "").strip().splitlines()[-1].strip()
        if (out or "").strip()
        else "Unknown"
    )


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _tool_sha_path(exe):
    return str(exe) + ".sha256"


def _tool_sha_ok(exe):
    """File tool ph?i kh?p sidecar hash ?? ghi sau l?n t?i ?? x?c minh."""
    exe = str(exe or "")
    if not exe or not os.path.isfile(exe):
        return False
    try:
        _assert_no_reparse(exe)
        sp = _tool_sha_path(exe)
        if not os.path.isfile(sp):
            return False
        _assert_no_reparse(sp)
        want = open(sp, "r", encoding="utf-8").read().strip().lower()
        if len(want) != 64:
            return False
        return _sha256_file(exe).lower() == want
    except Exception:
        return False


def _file_sha_matches(exe, want):
    try:
        if not exe or not os.path.isfile(exe):
            return False
        _assert_no_reparse(exe)
        return _sha256_file(exe).lower() == str(want or "").lower()
    except Exception:
        return False


def _write_tool_sha(exe):
    try:
        _assert_no_reparse(exe)
        actual = _sha256_file(exe).lower()
        sp = _tool_sha_path(exe)
        tmp = sp + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(actual)
        os.replace(tmp, sp)
        return True
    except Exception:
        return False


def deno_version(paths):
    """Chuỗi version nếu deno.exe chạy được, else ''."""
    exe = paths.get("deno")
    if not exe or not os.path.exists(exe) or not _file_sha_matches(exe, PINNED_DENO_SHA256):
        return ""
    try:
        r = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except Exception:
        return ""
    return (
        (r.stdout or "").strip().splitlines()[0]
        if r.returncode == 0 and r.stdout
        else ""
    )


_DENO_SUM_URL = _DENO_ZIP_URL + ".sha256sum"


def verify_deno_zip(path, fetch_text=None):
    """Verify SHA-256 của zip Deno: digest GitHub asset, fallback file .sha256sum.

    Không có checksum ở cả hai nguồn -> False (fail closed).
    """
    try:
        digest = github_asset_digest(
            "denoland/deno",
            "deno-x86_64-pc-windows-msvc.zip",
            fetch_text=fetch_text,
        )
    except Exception:
        digest = ""
    if not digest:
        try:
            text = (fetch_text or _http_get_text)(_DENO_SUM_URL) or ""
            digest = _checksum_for(text, "deno-x86_64-pc-windows-msvc.zip")
            if not digest:
                tok = text.strip().split()
                if tok and len(tok[0]) == 64:
                    digest = tok[0].strip().lower()
        except Exception:
            digest = ""
    if not digest:
        return False
    return _sha256_file(path).lower() == digest.lower()


def ensure_deno(paths, log=None, fetch=None, version=None, extract=None, verify=None):
    """Cài deno.exe cạnh yt-dlp (YouTube EJS). Không ném lỗi ra ngoài."""
    _log = log or (lambda text, tag="n": None)
    version = version or deno_version
    if version(paths):
        return "current"
    fetch = fetch or _fetch_to_file
    verify = verify or verify_deno_zip  # thiếu digest → fail-closed (False)
    tmp_zip = paths["deno"] + ".zip"
    tmp_exe = paths["deno"] + ".new"
    try:
        fetch(_DENO_ZIP_URL, None, tmp_zip, None)
        if not verify(tmp_zip):
            raise RuntimeError("Checksum Deno không khớp")
        if extract:
            extract(tmp_zip, paths["deno"])
        else:
            os.makedirs(os.path.dirname(paths["deno"]), exist_ok=True)
            with zipfile.ZipFile(tmp_zip) as zf:
                with zf.open("deno.exe") as src, open(tmp_exe, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            os.replace(tmp_exe, paths["deno"])
        _write_tool_sha(paths["deno"])
        if version(paths):
            _log("✓ Đã cài Deno cho YouTube.", "ok")
            return "installed"
        _log("✗ Deno tải về nhưng không chạy được.", "danger")
        return "failed"
    except Exception as exc:
        _log("✗ Không cài được Deno: %s" % exc, "danger")
        return "failed"
    finally:
        for leftover in (tmp_zip, tmp_exe):
            try:
                if os.path.exists(leftover):
                    os.remove(leftover)
            except OSError:
                pass


ARIA2_VERSION = "1.37.0"
ARIA2_URL = (
    "https://github.com/aria2/aria2/releases/download/"
    "release-1.37.0/aria2-1.37.0-win-64bit-build1.zip"
)
ARIA2_SHA256 = "be2099c214f63a3cb4954b09a0becd6e2e34660b886d4c898d260febfe9d70c2"


def verify_aria2_file(paths, expected=None):
    """Kiểm tra SHA-256 của aria2c.exe với hash bản chính thức đã ghim."""
    want = (expected or ARIA2_SHA256).lower()
    exe = paths.get("aria2c") or ""
    if not exe or not os.path.isfile(exe):
        return False
    try:
        return _sha256_file(exe).lower() == want
    except Exception:
        return False


def ensure_aria2(paths, log=None, fetch=None):
    """Đảm bảo aria2c.exe đúng SHA-256; thiếu/lệch thì tải lại bản chính thức."""
    log = log or (lambda text, tag="n": None)
    if verify_aria2_file(paths):
        return "current"
    fetch = fetch or _fetch_to_file
    exe = paths.get("aria2c") or ""
    if not exe:
        log("✗ Không xác định được đường dẫn Aria2c.", "danger")
        return "failed"
    tmp_zip = exe + ".zip"
    tmp_exe = exe + ".new"
    try:
        log(
            "🌐 Aria2c thiếu hoặc checksum lệch — đang tải lại bản %s..."
            % ARIA2_VERSION,
            "warn",
        )
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        fetch(ARIA2_URL, None, tmp_zip, None)
        with zipfile.ZipFile(tmp_zip) as zf:
            name = next((n for n in zf.namelist() if n.endswith("aria2c.exe")), None)
            if not name:
                raise RuntimeError("Không thấy aria2c.exe trong zip")
            with zf.open(name) as src, open(tmp_exe, "wb") as dst:
                shutil.copyfileobj(src, dst)
        got = _sha256_file(tmp_exe).lower()
        if got != ARIA2_SHA256:
            raise RuntimeError("SHA-256 aria2c không khớp (%s)" % got[:16])
        os.replace(tmp_exe, exe)
        log("✓ Aria2c %s — checksum SHA-256 khớp." % ARIA2_VERSION, "ok")
        return "installed"
    except Exception as exc:
        log("✗ Không cài được Aria2c: %s" % exc, "danger")
        return "failed"
    finally:
        for tmp in (tmp_zip, tmp_exe):
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass


def _ytdlp_run(cmd, **kw):
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        **kw,
    )


def _ytdlp_version(paths, run):
    """Phiên bản yt-dlp đang có.

    Trả: version (str) | '' = file HỎNG (rc != 0, không chạy được) |
    None = KHÔNG KẾT LUẬN ĐƯỢC (chạy ném exception — có thể chỉ là chậm/treo
    tạm thời, đặc biệt lần đầu PyInstaller giải nén). Phải phân biệt 2 trường
    hợp: nhầm tre timeout thành "hỏng" sẽ tải lại 23MB vô nghĩa mỗi lần mở app.
    """
    try:
        p = run([paths["yt_dlp"], "--version"], timeout=30)
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        # Thiếu file / WinError 193 (không phải exe hợp lệ) / permission → hỏng.
        return ""
    except Exception:
        return None
    if getattr(p, "returncode", 1) != 0:
        return ""
    return (
        (getattr(p, "stdout", "") or "").strip().splitlines()[-1].strip()
        if (getattr(p, "stdout", "") or "").strip()
        else ""
    )


def _install_ytdlp(paths, fetch=None, force=False, verify=None):
    """Tải yt-dlp.exe, VERIFY SHA-256 trước khi thay file đang chạy."""
    fetch = fetch or _fetch_to_file
    # File tải về là yt-dlp.exe.new nhưng tên trong SHA2-256SUMS là yt-dlp.exe.
    verify = verify or (lambda p: verify_ytdlp_checksum(p, target_name="yt-dlp.exe"))
    # Bridge chạy đơn luồng nên không cần lock; vẫn ghi .new + os.replace atomic.
    if force or not os.path.exists(paths["yt_dlp"]):
        os.makedirs(os.path.dirname(paths["yt_dlp"]), exist_ok=True)
        tmp = paths["yt_dlp"] + ".new"
        try:
            fetch(_YTDLP_URL, None, tmp, None)
            if not verify(tmp):
                raise RuntimeError("Checksum yt-dlp không khớp — không thay file cũ")
            os.replace(tmp, paths["yt_dlp"])
            _write_tool_sha(paths["yt_dlp"])
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return True
    return False


def ensure_ytdlp(paths, log=None, run=None, fetch=None):
    """Thiếu/HỎNG thì tải + verify SHA-256 theo GitHub digest; đã chạy được thì giữ nguyên.

    Trả: 'installed' | 'repaired' | 'current' | 'failed' | 'error'.
    Không bao giờ ném ra ngoài — mất mạng chỉ là 'error'/'failed'.
    """

    def _log(msg, tag="n"):
        if log:
            try:
                log(msg, tag)
            except Exception:
                pass

    run = run or _ytdlp_run
    exists = os.path.exists(paths["yt_dlp"])
    ver = _ytdlp_version(paths, run) if exists and _file_sha_matches(paths["yt_dlp"], PINNED_YTDLP_SHA256) else ""
    if ver == "":
        why = (
            "Không tìm thấy yt-dlp.exe"
            if not exists
            else "yt-dlp.exe bị hỏng (không chạy được)"
        )
        _log("⚡ %s — đang tải lại...\n" % why, "warn")
        try:
            _install_ytdlp(paths, fetch, force=exists)
        except Exception as e:
            _log(
                f"✗ Thất bại khi tải yt-dlp: {str(e)}\n Kiểm tra kết nối mạng!\n",
                "danger",
            )
            return "failed"
        if not _file_sha_matches(paths["yt_dlp"], PINNED_YTDLP_SHA256):
            _log("yt-dlp downloaded hash mismatch pinned release.\n", "danger")
            return "failed"
        ver = _ytdlp_version(paths, run)
        if ver is None:
            _log(
                "⚠️ Đã tải yt-dlp nhưng kiểm tra --version quá hạn — dùng bản vừa tải.\n",
                "warn",
            )
            return "installed" if not exists else "repaired"
        if not ver:
            _log("✗ yt-dlp.exe vẫn không chạy được sau khi tải lại.\n", "danger")
            return "failed"
        _log("✓ Đã có yt-dlp %s chạy được!\n" % ver, "ok")
        return "installed" if not exists else "repaired"
    if ver is None:
        # Chậm/treo tạm thời chứ không hỏng: vẫn dùng bản hiện tại, không tải lại.
        _log(
            "⚠️ Không kiểm tra được yt-dlp (chậm khởi động?) — dùng bản hiện tại.\n",
            "warn",
        )
        return "current"

    _log("🌐 Đang kiểm tra phiên bản mới nhất của yt-dlp...\n", "n")
    try:
        data = json.loads(
            _http_get_text(
                "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
                headers={
                    "User-Agent": "Toolbox-updater",
                    "Accept": "application/vnd.github+json",
                },
            )
        )
        latest = str(data.get("tag_name") or "").strip().lstrip("vV")
    except Exception as e:
        _log(f"⚠️ Không kiểm tra được bản yt-dlp mới: {str(e)}\n", "warn")
        return "error"
    if not latest:
        _log("⚠️ Không đọc được phiên bản yt-dlp mới — dùng bản hiện tại.\n", "warn")
        return "error"
    if ver == latest:
        _log("✓ yt-dlp đã ở phiên bản mới nhất!\n", "ok")
        return "current"
    try:
        # Không dùng `yt-dlp -U` (tự ghi đè không verify checksum): tải bản
        # chính thức và đối chiếu SHA2-256SUMS trước khi thay file.
        _install_ytdlp(paths, fetch, force=True)
    except Exception as e:
        _log(f"⚠️ Cập nhật yt-dlp thất bại (giữ bản cũ): {str(e)}\n", "warn")
        return "error"
    new_ver = _ytdlp_version(paths, run)
    if new_ver:
        _log(f"✓ Đã cập nhật yt-dlp lên {new_ver} (đã verify SHA-256).\n", "ok")
        return "updated"
    _log("⚠️ yt-dlp cập nhật xong nhưng không chạy được — kiểm tra lại.\n", "warn")
    return "error"


def download_apps(
    apps, dest_dir, progress_cb=None, log_cb=None, fetch=None, resolve=None
):
    """Tải tuần tự các app đã tick về dest_dir.

    Lỗi 1 app (không tìm ra link / mạng đứt) → ghi log, bỏ qua, vẫn tải app kế.
    Trả {'ok': [key], 'failed': [(key, lý_do)], 'paths': {key: đường_dẫn}}.
    """
    fetch = fetch or _fetch_to_file
    resolve = resolve or resolve_app_url
    log = log_cb or (lambda text, tag="n": None)
    prog = progress_cb or (lambda pct, msg="": None)
    res = {"ok": [], "failed": [], "paths": {}}
    prog(0.0, "")
    if not apps:
        prog(100.0, "")
        return res
    os.makedirs(dest_dir, exist_ok=True)
    done = 0
    total_apps = float(len(apps))
    for app in apps:
        name = app["name"]
        dest = os.path.join(dest_dir, app["file"])
        sidecar = dest + ".sha256"
        # File đã tải đủ từ trước → dùng lại CHỈ khi khớp SHA-256 đã ghi lúc tải;
        # thiếu/sai sidecar → tải lại từ nguồn (fetch ghi .part rồi os.replace nên
        # KHÔNG xoá file cũ trước khi tải xong; offline vẫn giữ được bản đang có).
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            want = ""
            if os.path.isfile(sidecar):
                try:
                    with open(sidecar, "r", encoding="utf-8") as f:
                        want = f.read().strip().lower()
                except Exception:
                    want = ""
            if want and _sha256_file(dest).lower() == want:
                log(
                    "✓ %s — đã có %s, SHA-256 khớp, dùng lại" % (name, app["file"]),
                    "ok",
                )
                res["ok"].append(app["key"])
                res["paths"][app["key"]] = dest
                done += 1
                prog(done / total_apps * 100.0, name)
                continue
            log(
                "⚠ %s — file cũ thiếu/sai SHA-256, tải lại từ nguồn chính thức…"
                % app["file"],
                "warn",
            )
        try:
            url = resolve(app)
        except AppSourceError as e:
            log("❌ %s — %s" % (name, e), "danger")
            res["failed"].append((app["key"], str(e)))
            continue
        state = {"n": 0}

        def on_chunk(nbytes, total, _name=name, _state=state):
            _state["n"] += nbytes
            frac = min(1.0, _state["n"] / float(total)) if total else 0.0
            prog((done + frac) / total_apps * 100.0, _name)

        log("📥 Đang tải %s…" % name, "warn")
        try:
            fetch(url, app.get("headers"), dest, on_chunk)
        except Exception as e:
            # _fetch_to_file ghi .part và tự dọn khi lỗi; KHÔNG xoá dest cũ để
            # offline vẫn giữ được bản cài đang có (chỉ tải lại khi sidecar lệch).
            log("❌ %s — lỗi tải: %s" % (name, e), "danger")
            res["failed"].append((app["key"], str(e)))
            continue
        log("✓ %s — tải xong (%s)" % (name, app["file"]), "ok")
        try:
            with open(sidecar, "w", encoding="utf-8") as f:
                f.write(_sha256_file(dest).lower())
        except Exception:
            pass
        res["ok"].append(app["key"])
        res["paths"][app["key"]] = dest
        done += 1
        prog(done / total_apps * 100.0, name)
    prog(100.0, "")
    return res


# ── Tab "🛠 Sau cài Win": port từ WinCleanTool (F:\one.bat) ─────────────────
# Mọi lệnh đi qua runner injectable được (rc, out) → test không đụng registry thật.
def create_restore_point(desc="Toolbox", timeout=240):
    """Tạo 1 System Restore Point (cần admin). Trả (ok, thông_điệp).

    Windows giới hạn tần suất (≈1 lần/ngày) — lỗi rate-limit KHÔNG chặn batch,
    chỉ báo để người dùng biết.
    """
    ps = (
        "Checkpoint-Computer -Description '%s' -RestorePointType "
        "MODIFY_SETTINGS -ErrorAction Stop" % desc.replace("'", "''")
    )
    rc, out = run_cmd([_PS_EXE, "-NoProfile", "-Command", ps], timeout=timeout)
    if rc == 0:
        return True, 'Đã tạo Restore Point "%s".' % desc
    msg = (out or "").strip()
    low = msg.lower()
    if "limit" in low or "frequen" in low or "0x80042316" in low:
        return True, (
            "Windows giới hạn tần suất Restore Point (≈1 lần/ngày) — "
            "không tạo được ngay lúc này, KHÔNG chặn thao tác."
        )
    return False, "Tạo Restore Point thất bại: %s" % (msg or ("mã lỗi %s" % rc))


def list_restore_points(runner=None):
    """Liệt kê các System Restore Point hiện có (cần Admin).

    Trả list {'seq', 'description', 'time'} mới nhất trước; raise RuntimeError
    nếu thiếu quyền hoặc PowerShell lỗi.
    """
    if runner is None:
        if not _is_admin():
            raise RuntimeError(
                "Cần chạy Toolbox bằng quyền Admin để xem điểm khôi phục."
            )
        runner = run_cmd
    ps = (
        "$ErrorActionPreference='Stop'; "
        "$r = @(Get-ComputerRestorePoint -ErrorAction Stop); "
        "if ($r.Count -eq 0) { '[]'; exit 0 }; "
        "$out = @($r | Sort-Object CreationTime -Descending | ForEach-Object { "
        "$t = ''; "
        "try { $t = $_.ConvertToDateTime($_.CreationTime).ToString('yyyy-MM-dd HH:mm:ss') } "
        "catch { $t = [string]$_.CreationTime }; "
        "[pscustomobject]@{ seq = [int]$_.SequenceNumber; "
        "description = [string]$_.Description; time = $t } }); "
        "ConvertTo-Json -InputObject $out -Compress"
    )
    rc, out = runner(
        [
            _PS_EXE,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps,
        ],
        timeout=60,
    )
    if rc != 0:
        err = (out or "").strip().splitlines()
        first = err[0] if err else "mã thoát %s" % rc
        if "access denied" in first.lower():
            first = "Cần chạy Toolbox bằng quyền Admin để xem điểm khôi phục."
        raise RuntimeError(first[:240])
    text = (out or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except Exception as exc:
        raise RuntimeError("Không đọc được danh sách điểm khôi phục: %s" % exc)
    if isinstance(data, dict):
        data = [data]
    points = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        try:
            seq = int(item.get("seq"))
        except Exception:
            continue
        points.append(
            {
                "seq": seq,
                "description": str(item.get("description") or ""),
                "time": str(item.get("time") or ""),
            }
        )
    return points


def _parse_restore_seq(seq):
    """Validate số thứ tự Restore Point (> 0); ném ValueError nếu sai."""
    try:
        n = int(seq)
    except Exception:
        raise ValueError("Số thứ tự điểm khôi phục không hợp lệ.")
    if n <= 0:
        raise ValueError("Số thứ tự điểm khôi phục không hợp lệ.")
    return n


def restore_to_point(seq, runner=None):
    """Khôi phục hệ thống về System Restore Point `seq` (cần Admin).

    Windows sẽ tự khởi động lại máy để hoàn tất khôi phục.
    """
    n = _parse_restore_seq(seq)
    if runner is None:
        if not _is_admin():
            raise RuntimeError(
                "Cần chạy Toolbox bằng quyền Admin để khôi phục hệ thống."
            )
        runner = run_cmd
    ps = "Restore-Computer -RestorePoint %d -Confirm:$false -ErrorAction Stop" % n
    rc, out = runner(
        [_PS_EXE, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        timeout=180,
    )
    if rc != 0:
        err = (out or "").strip().splitlines()
        first = err[0] if err else "mã thoát %s" % rc
        raise RuntimeError(first[:240])
    return True


def _remove_restore_point_win(seq):
    """Gọi Windows API srclient.dll!SRRemoveRestorePoint(seq); trả mã lỗi (0 = OK)."""
    try:
        dll_path = os.path.join(
            os.environ.get("SystemRoot") or r"C:\Windows", "System32", "srclient.dll"
        )
        _assert_no_reparse(dll_path)
        dll = ctypes.WinDLL(dll_path)
    except Exception as exc:
        raise RuntimeError("Không mở được srclient.dll: %s" % exc)
    try:
        fn = dll.SRRemoveRestorePoint
    except AttributeError:
        raise RuntimeError(
            "Phiên bản Windows này không hỗ trợ xoá điểm khôi phục "
            "(thiếu SRRemoveRestorePoint)."
        )
    fn.argtypes = [ctypes.c_uint32]
    fn.restype = ctypes.c_uint32
    return int(fn(int(seq)))


def delete_restore_point(seq, remover=None):
    """Xoá đúng 1 System Restore Point theo SequenceNumber (cần Admin).

    Dùng Windows API `SRRemoveRestorePoint` (srclient.dll) — chỉ xoá điểm khôi
    phục được chọn, không đụng dữ liệu cá nhân hay các điểm khác.
    Trả (True, thông_điệp).
    """
    n = _parse_restore_seq(seq)
    if remover is None:
        if not _is_admin():
            raise RuntimeError(
                "Cần chạy Toolbox bằng quyền Admin để xoá điểm khôi phục."
            )
        remover = _remove_restore_point_win
    code = remover(n)
    if code is None:
        raise RuntimeError("Không đọc được kết quả xoá điểm khôi phục.")
    code = int(code)
    if code != 0:
        reasons = {
            5: "bị từ chối quyền (cần chạy Admin)",
            87: "số thứ tự không hợp lệ",
            1168: "không tìm thấy điểm khôi phục",
        }
        raise RuntimeError(
            "Không xoá được điểm khôi phục #%d (%s, mã %d)."
            % (n, reasons.get(code, "lỗi Windows"), code)
        )
    return True, "Đã xoá điểm khôi phục #%d." % n


POST_TWEAKS = [
    {
        "id": "hiber",
        "name": "Tắt Hibernate & Fast Startup",
        "default": True,
        "group": "Hệ thống",
    },
    {
        "id": "visfx",
        "name": "Hiệu ứng: bóng cửa sổ + ảnh thu nhỏ + mượt chữ",
        "default": False,
        "group": "Hệ thống",
    },
    {
        "id": "cortana",
        "name": "Tắt Cortana & gợi ý/quảng cáo",
        "default": True,
        "group": "Hệ thống",
    },
    {
        "id": "menu",
        "name": "Tối ưu menu & tắt máy",
        "default": True,
        "group": "Hệ thống",
    },
    {"id": "bg", "name": "Tắt app chạy nền", "default": True, "group": "Hệ thống"},
    # ── WinUtil · Essential (A) ──
    {
        "id": "activity",
        "name": "Tắt Activity History",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "widgets",
        "name": "Gỡ Widgets khỏi taskbar",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "location",
        "name": "Tắt theo dõi vị trí",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "consumer",
        "name": "Tắt Consumer Features (gợi ý app)",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "telemetry",
        "name": "Tắt Telemetry (nâng cao)",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "deliveryopt",
        "name": "Tắt Delivery Optimization",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "wpbt",
        "name": "Tắt WPBT (binary từ firmware)",
        "default": False,
        "group": "WinUtil · Essential",
    },
    {
        "id": "devicemeta",
        "name": "Chặn app đi kèm thiết bị",
        "default": False,
        "group": "WinUtil · Essential",
    },
    # ── WinUtil · Customize Preferences (B) ──
    {
        "id": "darkmode",
        "name": "Dark theme Windows",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "showext",
        "name": "Hiện đuôi file trong Explorer",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "hiddenfiles",
        "name": "Hiện file ẩn",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "bingsearch",
        "name": "Tắt Bing Search trên Start/Search",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "startrecs",
        "name": "Tắt gợi ý Start Menu",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "settingshome",
        "name": "Ẩn trang Home của Settings",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "lockscreen",
        "name": "Tắt màn hình khóa (Lock Screen)",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    {
        "id": "stickykeys",
        "name": "Tắt Sticky Keys (Shift 5 lần)",
        "default": False,
        "group": "WinUtil · Giao diện",
    },
    # ── WinUtil · Advanced (C) ──
    {
        "id": "classicmenu",
        "name": "Menu chuột phải kiểu cũ (Win11)",
        "default": False,
        "group": "WinUtil · Nâng cao",
    },
    {
        "id": "windowsai",
        "name": "Tắt & gỡ Windows AI/Copilot",
        "default": False,
        "group": "WinUtil · Nâng cao",
    },
]

# 8 khóa ContentDeliveryManager trong one.bat (gợi ý/quảng cáo/tips)
_CDM_KEYS = (
    "SubscribedContent-338389Enabled",
    "SystemPaneSuggestionsEnabled",
    "SoftLandingEnabled",
    "RotatingLockScreenOverlayEnabled",
    "SubscribedContent-310093Enabled",
    "SubscribedContent-338388Enabled",
    "SubscribedContent-353694Enabled",
    "SubscribedContent-353696Enabled",
)


def _reg_add(path, name, typ, value):
    return ["reg", "add", path, "/v", name, "/t", typ, "/d", str(value), "/f"]


def _reg_del(path, name):
    return ["reg", "delete", path, "/v", name, "/f"]


def _reg_set(path, name, typ, value):
    if str(value) == "<RemoveEntry>":
        return _reg_del(path, name)
    return _reg_add(path, name, typ, value)


def _reg_ops(items):
    return [("run", _reg_set(p, n, t, v)) for (p, n, t, v) in items]


def _ps_op(script, timeout=120):
    return ("ps", script, timeout)


def run_cmd(argv, timeout=60):
    """Chạy lệnh ẩn cửa sổ, trả (returncode, output gộp stdout+stderr).

    Dùng chung _run_cmd để không lặp logic decode theo locale Windows.
    """
    rc, out, err = _run_cmd(argv, timeout)
    combined = ((out or "") + (err or "")).strip()
    if rc == -1:
        return 1, combined or "Timeout %ss" % timeout
    return rc, combined


# ── Script PowerShell tham khảo từ ChrisTitusTech/winutil ──
_PS_REFRESH = r"""
try {
  $sig = '[DllImport("user32.dll", CharSet = CharSet.Auto)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, IntPtr wParam, string lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);'
  if (-not ("Win32Tb" -as [type])) {
    Add-Type -TypeDefinition ("using System; using System.Runtime.InteropServices; public class Win32Tb { " + $sig + " }")
  }
  $r = [IntPtr]::Zero
  [Win32Tb]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [IntPtr]::Zero, "ImmersiveColorSet", 2, 100, [ref]$r) | Out-Null
} catch {}
exit 0
"""

_PS_WIDGETS = r"""
$ErrorActionPreference = 'SilentlyContinue'
Get-Process *Widget* | Stop-Process -Force
Get-AppxPackage Microsoft.WidgetsPlatformRuntime -AllUsers | Remove-AppxPackage -AllUsers
Get-AppxPackage MicrosoftWindows.Client.WebExperience -AllUsers | Remove-AppxPackage -AllUsers
Get-Process -Name explorer | ForEach-Object { Stop-Process -Id $_.Id -Force }
Start-Sleep -Milliseconds 400
Start-Process "$env:SystemRoot\System32\explorer.exe"
Write-Output "Removed widgets"
exit 0
"""

_PS_HIBER_ON = r"""
& "$env:SystemRoot\System32\powercfg.exe" /hibernate on
exit $LASTEXITCODE
"""

_PS_TELEMETRY_ON = r"""
$ErrorActionPreference = 'Stop'
try { Set-MpPreference -SubmitSamplesConsent 2 -ErrorAction Stop } catch {
  if ($_.Exception.Message -notmatch '\b0x800106ba\b' -and $_.Exception.HResult -ne 0x800106BA) { throw }
}
[Environment]::SetEnvironmentVariable('POWERSHELL_TELEMETRY_OPTOUT', '1', 'Machine')
"""

_PS_TELEMETRY_OFF = r"""
$ErrorActionPreference = 'Stop'
try { Set-MpPreference -SubmitSamplesConsent 1 -ErrorAction Stop } catch {
  if ($_.Exception.Message -notmatch '\b0x800106ba\b' -and $_.Exception.HResult -ne 0x800106BA) { throw }
}
[Environment]::SetEnvironmentVariable('POWERSHELL_TELEMETRY_OPTOUT', '', 'Machine')
"""

_PS_CLASSIC_ON = r"""
$ErrorActionPreference = 'Stop'
$legacy = 'HKCU:\Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}'
$work = 'HKCU:\Software\Classes\CLSID\{51668040-5e31-4023-bbe3-149163bd80f1}'
New-Item -Path (Join-Path $legacy 'InprocServer32') -Force | Out-Null
Set-Item -LiteralPath (Join-Path $legacy 'InprocServer32') -Value ''
if (-not (Test-Path -LiteralPath $work)) {
  New-Item -Path $work -Force | Out-Null
  New-ItemProperty -LiteralPath $work -Name 'ToolboxClassicContextMenu' -Value 1 -PropertyType DWord -Force | Out-Null
  New-Item -Path (Join-Path $work 'InprocServer32') -Force | Out-Null
  Set-Item -LiteralPath (Join-Path $work 'InprocServer32') -Value ''
}
Get-Process -Name explorer -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 400
Start-Process "$env:SystemRoot\System32\explorer.exe"
Write-Output 'Classic context menu enabled'
"""

_PS_CLASSIC_OFF = r"""
$ErrorActionPreference = 'SilentlyContinue'
$legacy = 'HKCU:\Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}'
$work = 'HKCU:\Software\Classes\CLSID\{51668040-5e31-4023-bbe3-149163bd80f1}'
Remove-Item -LiteralPath $legacy -Recurse -Force
$owned = $false
if (Test-Path -LiteralPath $work) {
  $m = (Get-Item -LiteralPath $work).GetValue('ToolboxClassicContextMenu')
  if ($m -is [int] -and $m -eq 1) { $owned = $true }
}
if ($owned) { Remove-Item -LiteralPath $work -Recurse -Force }
Get-Process -Name explorer | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 400
Start-Process "$env:SystemRoot\System32\explorer.exe"
Write-Output 'Classic context menu restored'
"""

_PS_WINAI_ON = r"""
$ErrorActionPreference = 'SilentlyContinue'
try {
  $appx = (Get-AppxPackage MicrosoftWindows.Client.CoreAI).PackageFullName
  $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
  if ($appx) { New-Item "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Appx\AppxAllUserStore\EndOfLife\$sid\$appx" -Force | Out-Null }
  Get-AppxPackage -AllUsers '*Copilot*' | Remove-AppxPackage -AllUsers
  Get-AppxPackage -AllUsers Microsoft.MicrosoftOfficeHub | Remove-AppxPackage -AllUsers
  if ($appx) { Remove-AppxPackage $appx }
  if (Get-Service -Name WSAIFabricSvc -ErrorAction SilentlyContinue) { Set-Service -Name WSAIFabricSvc -StartupType Disabled }
  try { Disable-WindowsOptionalFeature -FeatureName Recall -Online -NoRestart -ErrorAction Stop | Out-Null } catch {}
  Write-Output 'Windows AI disabled/removed'
} catch { Write-Output ('Windows AI warning: ' + $_.Exception.Message) }
exit 0
"""

_PS_WINAI_UNDO = r"""
$ErrorActionPreference = 'SilentlyContinue'
try {
  $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
  $eol = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Appx\AppxAllUserStore\EndOfLife\$sid"
  Get-ChildItem -LiteralPath $eol -ErrorAction SilentlyContinue | Where-Object {
    $_.PSChildName -like '*Client.CoreAI*'
  } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  if (Get-Service -Name WSAIFabricSvc -ErrorAction SilentlyContinue) {
    Set-Service -Name WSAIFabricSvc -StartupType Manual
    Start-Service -Name WSAIFabricSvc -ErrorAction SilentlyContinue
  }
  try {
    Enable-WindowsOptionalFeature -FeatureName Recall -Online -NoRestart -ErrorAction Stop | Out-Null
  } catch {}
  Write-Output 'Windows AI undo: đã khôi phục service/feature; Appx đã gỡ cần cài lại từ Store.'
} catch { Write-Output ('Windows AI undo warning: ' + $_.Exception.Message) }
exit 0
"""

_PS_NTP = r"""
$ErrorActionPreference = 'Stop'
Start-Service w32time -ErrorAction SilentlyContinue
& "$env:SystemRoot\System32\w32tm.exe" /config /update /manualpeerlist:"pool.ntp.org,0x8" /syncfromflags:MANUAL
if ($LASTEXITCODE -ne 0) { throw "w32tm config failed ($LASTEXITCODE)" }
Restart-Service w32time
& "$env:SystemRoot\System32\w32tm.exe" /resync
if ($LASTEXITCODE -ne 0) { Write-Output 'NTP configured (resync skipped)'; exit 0 }
Write-Output 'NTP configured and resynced'
"""

_TWEAK_OPS = {
    # S3: đúng 3 hiệu ứng — Show shadows under windows, Show thumbnails instead of icons, Smooth edges of screen fonts
    "visfx": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
                "VisualFXSetting",
                "REG_DWORD",
                3,
            ),
            (
                r"HKCU\Control Panel\Desktop",
                "UserPreferencesMask",
                "REG_BINARY",
                "9012078010000000",
            ),
            (r"HKCU\Control Panel\Desktop", "FontSmoothing", "REG_SZ", "2"),
            (r"HKCU\Control Panel\Desktop", "FontSmoothingType", "REG_DWORD", 2),
            (r"HKCU\Control Panel\Desktop", "DragFullWindows", "REG_SZ", "0"),
            (r"HKCU\Control Panel\Desktop\WindowMetrics", "MinAnimate", "REG_SZ", "0"),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "IconsOnly",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "ListviewAlphaSelect",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "ListviewShadow",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "TaskbarAnimations",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "TaskbarMn",
                "REG_DWORD",
                0,
            ),
            (r"HKCU\Software\Microsoft\Windows\DWM", "EnableAeroPeek", "REG_DWORD", 0),
            (
                r"HKCU\Software\Microsoft\Windows\DWM",
                "AlwaysHibernateThumbnails",
                "REG_DWORD",
                0,
            ),
        ]
    )
    + [_ps_op(_PS_REFRESH, 30)],
    # A. Essential
    "activity": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\System",
                "EnableActivityFeed",
                "REG_DWORD",
                0,
            ),
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\System",
                "PublishUserActivities",
                "REG_DWORD",
                0,
            ),
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\System",
                "UploadUserActivities",
                "REG_DWORD",
                0,
            ),
        ]
    ),
    "widgets": [_ps_op(_PS_WIDGETS, 120)],
    "location": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location",
                "Value",
                "REG_SZ",
                "Deny",
            ),
            (
                r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Sensor\Overrides\{BFA794E4-F964-4FDB-90F6-51056BFE4B44}",
                "SensorPermissionState",
                "REG_DWORD",
                0,
            ),
            (r"HKLM\SYSTEM\Maps", "AutoUpdateEnabled", "REG_DWORD", 0),
        ]
    ),
    "consumer": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\CloudContent",
                "DisableWindowsConsumerFeatures",
                "REG_DWORD",
                1,
            )
        ]
    ),
    "telemetry": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo",
                "Enabled",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Privacy",
                "TailoredExperiencesWithDiagnosticDataEnabled",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy",
                "HasAccepted",
                "REG_DWORD",
                0,
            ),
            (r"HKCU\Software\Microsoft\Input\TIPC", "Enabled", "REG_DWORD", 0),
            (
                r"HKCU\Software\Microsoft\InputPersonalization",
                "RestrictImplicitInkCollection",
                "REG_DWORD",
                1,
            ),
            (
                r"HKCU\Software\Microsoft\InputPersonalization",
                "RestrictImplicitTextCollection",
                "REG_DWORD",
                1,
            ),
            (
                r"HKCU\Software\Microsoft\InputPersonalization\TrainedDataStore",
                "HarvestContacts",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Personalization\Settings",
                "AcceptedPrivacyPolicy",
                "REG_DWORD",
                0,
            ),
            (
                r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\DataCollection",
                "AllowTelemetry",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "Start_TrackProgs",
                "REG_DWORD",
                0,
            ),
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\System",
                "PublishUserActivities",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Siuf\Rules",
                "NumberOfSIUFInPeriod",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\Software\Microsoft\Siuf\Rules",
                "PeriodInNanoSeconds",
                "REG_QWORD",
                "<RemoveEntry>",
            ),
        ]
    )
    + [_ps_op(_PS_TELEMETRY_ON, 90)],
    "deliveryopt": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization",
                "DODownloadMode",
                "REG_DWORD",
                0,
            )
        ]
    ),
    "wpbt": _reg_ops(
        [
            (
                r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager",
                "DisableWpbtExecution",
                "REG_DWORD",
                1,
            )
        ]
    ),
    "devicemeta": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\Device Metadata",
                "PreventDeviceMetadataFromNetwork",
                "REG_DWORD",
                1,
            )
        ]
    ),
    # B. Giao diện
    "darkmode": _reg_ops(
        [
            (
                r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme",
                "REG_DWORD",
                0,
            ),
            (
                r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "SystemUsesLightTheme",
                "REG_DWORD",
                0,
            ),
        ]
    )
    + [_ps_op(_PS_REFRESH, 30)],
    "showext": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "HideFileExt",
                "REG_DWORD",
                0,
            )
        ]
    ),
    "hiddenfiles": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "Hidden",
                "REG_DWORD",
                1,
            )
        ]
    ),
    "bingsearch": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Search",
                "BingSearchEnabled",
                "REG_DWORD",
                0,
            )
        ]
    ),
    "startrecs": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Microsoft\PolicyManager\current\device\Start",
                "HideRecommendedSection",
                "REG_DWORD",
                1,
            ),
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\Explorer",
                "HideRecommendedSection",
                "REG_DWORD",
                1,
            ),
        ]
    ),
    "settingshome": _reg_ops(
        [
            (
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer",
                "SettingsPageVisibility",
                "REG_SZ",
                "hide:home",
            )
        ]
    ),
    "lockscreen": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Policies\Microsoft\Windows\Personalization",
                "NoLockScreen",
                "REG_DWORD",
                1,
            )
        ]
    ),
    "stickykeys": _reg_ops(
        [(r"HKCU\Control Panel\Accessibility\StickyKeys", "Flags", "REG_DWORD", 506)]
    ),
    # C. Nâng cao
    "classicmenu": [_ps_op(_PS_CLASSIC_ON, 90)],
    "windowsai": _reg_ops(
        [
            (
                r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer",
                "SettingsPageVisibility",
                "REG_SZ",
                "hide:aicomponents",
            ),
            (
                r"HKLM\SOFTWARE\Policies\WindowsNotepad",
                "DisableAIFeatures",
                "REG_DWORD",
                1,
            ),
        ]
    )
    + [_ps_op(_PS_WINAI_ON, 240)],
}

_TWEAK_UNDO_PS = {
    "hiber": _PS_HIBER_ON,
    "telemetry": _PS_TELEMETRY_OFF,
    "darkmode": _PS_REFRESH,
    "visfx": _PS_REFRESH,
    "classicmenu": _PS_CLASSIC_OFF,
    "windowsai": _PS_WINAI_UNDO,
}

# Tweak chỉ chạy script hệ thống, không thể hoàn tác tự động: lưu snapshot rỗng
# để biết đã áp dụng, nhưng undo_tweaks báo rõ thay vì tính là thành công.
_TWEAK_UNUNDOABLE = {
    "widgets": "Widgets đã gỡ khỏi hệ thống — không thể hoàn tác tự động (cần cài lại từ Microsoft Store).",
}

# Hoàn tác một phần: registry/service/feature được khôi phục nhưng Appx đã gỡ
# không thể cài lại offline → báo partial + error để UI không báo thành công trọn vẹn.
_TWEAK_PARTIAL_UNDO = {
    "windowsai": "Đã khôi phục registry/service/feature Windows AI; Appx Copilot/OfficeHub đã gỡ cần cài lại từ Microsoft Store.",
}


def _tweak_ps_timeout(tid):
    """Timeout script undo lấy từ chính op 'ps' trong _TWEAK_OPS (một nguồn sự thật)."""
    for op in _TWEAK_OPS.get(tid, []):
        if op and op[0] == "ps" and len(op) > 2:
            return op[2]
    return 60


_EXPLORER_RESTART_TIDS = {"showext", "hiddenfiles", "startrecs"}


def _explorer_restart(runner=None):
    runner = runner or run_cmd
    script = (
        "Get-Process -Name explorer -ErrorAction SilentlyContinue | ForEach-Object { "
        "Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }; "
        'Start-Sleep -Milliseconds 500; Start-Process "$env:SystemRoot\\System32\\explorer.exe"'
    )
    return runner(
        [_PS_EXE, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        timeout=30,
    )


def tweak_ops(tid):
    """Danh sách op của 1 tweak: ('run', argv) | ('open', exe) | ('ps', script, timeout).
    KeyError nếu id lạ. Khớp từng lệnh với one.bat/WinUtil."""
    if tid == "hiber":
        return [
            ("run", ["powercfg", "/hibernate", "off"]),
            (
                "run",
                _reg_add(
                    r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power",
                    "HiberbootEnabled",
                    "REG_DWORD",
                    0,
                ),
            ),
        ]
    if tid == "cortana":
        ops = [
            (
                "run",
                _reg_add(
                    r"HKLM\SOFTWARE\Policies\Microsoft\Windows\Windows Search",
                    "AllowCortana",
                    "REG_DWORD",
                    0,
                ),
            )
        ]
        cdm = r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
        ops += [("run", _reg_add(cdm, k, "REG_DWORD", 0)) for k in _CDM_KEYS]
        return ops
    if tid == "menu":
        desk = r"HKCU\Control Panel\Desktop"
        return [
            ("run", _reg_add(desk, n, "REG_SZ", v))
            for n, v in (
                ("MenuShowDelay", "0"),
                ("WaitToKillAppTimeout", "2000"),
                ("HungAppTimeout", "1000"),
                ("AutoEndTasks", "1"),
                ("LowLevelHooksTimeout", "1000"),
            )
        ] + [
            (
                "run",
                _reg_add(
                    r"HKLM\SYSTEM\CurrentControlSet\Control",
                    "WaitToKillServiceTimeout",
                    "REG_SZ",
                    5000,
                ),
            )
        ]
    if tid == "bg":
        baa = r"HKCU\Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications"
        pol = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\AppPrivacy"
        return [
            ("run", _reg_add(baa, "GlobalUserDisabled", "REG_DWORD", 1)),
            ("run", _reg_add(baa, "LetAppsRunInBackground", "REG_DWORD", 2)),
            # GPO chính thức "Force deny" (spec T6 yêu cầu HKLM Policies);
            # 2 key HKCU phía trên là kiểu one.bat/Settings
            ("run", _reg_add(pol, "LetAppsRunInBackground", "REG_DWORD", 2)),
        ]
    if tid in _TWEAK_OPS:
        return [op for op in _TWEAK_OPS[tid]]
    raise KeyError(tid)


def _snapshot_dir():
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    path = os.path.join(base, "Toolbox", "tweak_snapshots")
    os.makedirs(path, exist_ok=True)
    return path


def _reg_add_parts(argv):
    """Tách argv 'reg add ...' -> (path, name, type, value) hoặc None."""
    if len(argv) < 9 or str(argv[0]).lower() != "reg" or str(argv[1]).lower() != "add":
        return None
    data = {}
    for i in range(2, len(argv) - 1):
        key = str(argv[i]).lower()
        if key in ("/v", "/t", "/d"):
            data[key] = argv[i + 1]
    if not all(k in data for k in ("/v", "/t", "/d")):
        return None
    return argv[2], data["/v"], data["/t"], data["/d"]


def _parse_reg_op(argv):
    parsed = _reg_add_parts(argv)
    if parsed:
        return parsed
    if (
        len(argv) >= 5
        and str(argv[0]).lower() == "reg"
        and str(argv[1]).lower() == "delete"
    ):
        low = [str(x).lower() for x in argv]
        if "/v" in low:
            i = low.index("/v")
            if i + 1 < len(argv):
                return (argv[2], argv[i + 1], "REG_SZ", "")
    return None


def _reg_query_value(path, name, runner=None):
    """Đọc giá trị registry hiện tại: {'exists', 'type', 'value'}.

    Phân biệt 'không tồn tại' (rc=1, output không phải timeout) với hết giờ
    (exists=None) để snapshot/undo không xoá nhầm giá trị khi lệnh treo.
    """
    runner = runner or run_cmd
    rc, out = runner(["reg", "query", path, "/v", name], timeout=15)
    if rc != 0:
        low = (out or "").lower()
        if low.startswith("timeout") or "timed out" in low or low.startswith("quá hạn"):
            return {"exists": None, "error": "timeout"}
        # Chỉ 'không tồn tại' khi rc=1 và output đúng thông báo not found;
        # Access denied / lỗi khác → None để undo không xoá nhầm giá trị thật.
        not_found = any(
            s in low
            for s in (
                "unable to find",
                "not found",
                "cannot find",
                "không tìm thấy",
                "không tồn tại",
            )
        )
        if rc == 1 and not_found:
            return {"exists": False}
        return {"exists": None, "error": (out or "").strip()[:200]}
    for line in (out or "").splitlines():
        m = re.match(r"^\s*(.+?)\s+(REG_[A-Z_]+)(?:\s+(.*))?$", line)
        if m:
            return {
                "exists": True,
                "type": m.group(2).upper(),
                "value": (m.group(3) or "").strip(),
            }
    # rc=0 nhưng không parse được output (locale/định dạng lạ) → KHÔNG đoán
    # là không tồn tại, tránh undo xoá nhầm giá trị thật.
    return {"exists": None, "error": "không đọc được output reg query"}


def _valid_tweak_id(tid):
    return bool(re.fullmatch(r"[a-z0-9_]{1,32}", str(tid or "")))


def snapshot_tweak(tid, query=None, snap_path=None):
    """Lưu giá trị registry TRƯỚC khi tweak ghi. Trả data (JSON-safe)."""
    if snap_path is None and not _valid_tweak_id(tid):
        raise ValueError("tweak id không hợp lệ")
    entries = []
    for op in tweak_ops(tid):
        if op[0] != "run":
            continue
        parsed = _parse_reg_op(op[1])
        if not parsed:
            continue
        path, name, typ, value = parsed
        old = (query or _reg_query_value)(path, name)
        entries.append(
            {"path": path, "name": name, "type": typ, "value": str(value), "old": old}
        )
    data = {"tid": tid, "created": time.time(), "entries": entries}
    target = os.fspath(snap_path or os.path.join(_snapshot_dir(), "%s.json" % tid))
    existing = None
    if os.path.isfile(target):
        try:
            with open(target, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and isinstance(loaded.get("entries"), list):
                existing = loaded
        except Exception:
            existing = None
    if existing is not None:
        # Giữ nguyên 'old' gốc của lần snapshot đầu; chỉ bổ sung entry còn thiếu.
        old_map = {}
        for e in existing.get("entries") or []:
            if isinstance(e, dict):
                old_map[(str(e.get("path")), str(e.get("name")))] = e
        merged = []
        seen = set()
        for e in entries:
            key = (str(e.get("path")), str(e.get("name")))
            merged.append(old_map.get(key, e))
            seen.add(key)
        for e in existing.get("entries") or []:
            if isinstance(e, dict):
                key = (str(e.get("path")), str(e.get("name")))
                if key not in seen:
                    merged.append(e)
                    seen.add(key)
        entries = merged
        data = {
            "tid": tid,
            "created": existing.get("created", data["created"]),
            "entries": entries,
        }
    if entries or tid in _TWEAK_UNDO_PS or tid in _TWEAK_UNUNDOABLE:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    return data


def has_tweak_snapshot(tid):
    if not _valid_tweak_id(tid):
        return False
    return os.path.isfile(os.path.join(_snapshot_dir(), "%s.json" % tid))


def _reg_delete_is_noop(argv, rc, out):
    """reg delete giá trị vốn không tồn tại (rc=1 + unable to find) coi là no-op OK."""
    if rc == 0:
        return True
    if (
        len(argv) >= 2
        and str(argv[0]).lower() == "reg"
        and str(argv[1]).lower() == "delete"
    ):
        low = (out or "").lower()
        return any(
            s in low
            for s in ("unable to find", "không tìm thấy", "not found", "không tồn tại")
        )
    return False


def undo_tweak(tid, runner=None, snap_path=None):
    """Khôi phục registry từ snapshot + chạy script undo riêng (nếu có). True nếu mọi lệnh rc=0."""
    runner = runner or run_cmd
    if snap_path is None and not _valid_tweak_id(tid):
        return False
    if tid in _TWEAK_UNUNDOABLE:
        return False
    target = snap_path or os.path.join(_snapshot_dir(), "%s.json" % tid)
    if not os.path.isfile(target):
        return False
    with open(target, "r", encoding="utf-8") as f:
        data = json.load(f)
    ok = True
    for entry in reversed(data.get("entries") or []):
        old = entry.get("old") or {}
        # old.exists = None nghĩa là lúc snapshot không đọc được (timeout):
        # không được đoán là "chưa có" rồi xoá nhầm giá trị hiện tại.
        if old.get("exists") is None:
            ok = False
            continue
        if old.get("exists"):
            argv = [
                "reg",
                "add",
                entry["path"],
                "/v",
                entry["name"],
                "/t",
                old.get("type") or entry["type"],
                "/d",
                str(old.get("value", "")),
                "/f",
            ]
        else:
            argv = ["reg", "delete", entry["path"], "/v", entry["name"], "/f"]
        rc, _out = runner(argv, timeout=60)
        if not _reg_delete_is_noop(argv, rc, _out):
            ok = False
    script = _TWEAK_UNDO_PS.get(tid)
    if script:
        rc, _out = runner(
            [
                _PS_EXE,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            timeout=_tweak_ps_timeout(tid),
        )
        if rc != 0:
            ok = False
    return ok


def run_tweak(tid, runner=None, log=None):
    """Chạy 1 tweak. Trả False nếu có lệnh rc != 0 — nhưng vẫn chạy hết op còn lại."""
    runner = runner or run_cmd
    log = log or (lambda text, tag="n": None)
    ok = True
    for op in tweak_ops(tid):
        kind = op[0]
        if kind == "ps":
            script = op[1]
            timeout = op[2] if len(op) > 2 else 120
            rc, out = runner(
                [
                    _PS_EXE,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    script,
                ],
                timeout=timeout,
            )
            if rc == 0:
                log("   ✓ script %s" % tid, "ok")
            else:
                ok = False
                log(
                    "   ❌ script %s rc=%s %s" % (tid, rc, (out or "").strip()[:240]),
                    "danger",
                )
            continue
        argv = op[1]
        timeout = op[2] if len(op) > 2 else 60
        rc, out = runner(argv, timeout=timeout)
        if _reg_delete_is_noop(argv, rc, out):
            log("   ✓ %s" % " ".join(str(x) for x in argv), "ok")
        else:
            ok = False
            log(
                "   ❌ rc=%s %s%s"
                % (rc, " ".join(str(x) for x in argv), (" — " + out) if out else ""),
                "danger",
            )
    return ok


def _clean_temp_dirs(dirs):
    removed = 0
    skipped = 0
    seen = set()
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        norm = os.path.normcase(os.path.abspath(base))
        if norm in seen:
            continue
        seen.add(norm)
        try:
            names = os.listdir(base)
        except Exception:
            continue
        for name in names:
            if name.lower().startswith("remoteipmoproxy_"):
                continue
            path = os.path.join(base, name)
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
                removed += 1
            except Exception:
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                    removed += 1
                except Exception:
                    skipped += 1
    return removed, skipped


def run_tweak_action(aid, runner=None, log=None, temp_dirs=None, spawn=None):
    """Các tác vụ một lần: disk_cleanup, temp_cleanup, ntp_pool, msconfig."""
    runner = runner or run_cmd
    log = log or (lambda text, tag="n": None)
    spawn = spawn or (
        lambda argv: subprocess.Popen(
            _resolve_argv(argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    )
    if aid == "msconfig":
        try:
            spawn(["msconfig.exe"])
            log("   ▶ Đã mở msconfig.", "cyber")
            return True, "Đã mở msconfig."
        except Exception as e:
            log("   ❌ Không mở được msconfig: %s" % e, "danger")
            return False, "Không mở được msconfig: %s" % e
    if aid == "temp_cleanup":
        dirs = (
            temp_dirs
            if temp_dirs is not None
            else [
                os.environ.get("TEMP"),
                os.environ.get("TMP"),
                os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp"),
            ]
        )
        removed, skipped = _clean_temp_dirs(dirs)
        msg = "Đã xoá %d mục trong thư mục tạm%s." % (
            removed,
            (" (%d mục đang mở, bỏ qua)" % skipped) if skipped else "",
        )
        log(msg, "ok")
        return True, msg
    if aid == "ntp_pool":
        log("▶ Cấu hình NTP pool.ntp.org…", "n")
        rc, out = runner(
            [
                _PS_EXE,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                _PS_NTP,
            ],
            timeout=120,
        )
        if rc == 0:
            msg = "Đã cấu hình NTP pool.ntp.org và resync giờ."
            log("✓ " + msg, "ok")
            return True, msg
        msg = "Cấu hình NTP thất bại: %s" % (
            (out or "").strip()[:240] or ("rc=%s" % rc)
        )
        log("❌ " + msg, "danger")
        return False, msg
    if aid == "disk_cleanup":
        log(
            "▶ Dọn WinSxS (DISM StartComponentCleanup /ResetBase) — có thể mất vài phút…",
            "n",
        )
        rc, out = runner(
            [
                "dism.exe",
                "/Online",
                "/Cleanup-Image",
                "/StartComponentCleanup",
                "/ResetBase",
            ],
            timeout=1200,
        )
        ok = rc == 0
        if ok:
            log("✓ DISM dọn WinSxS xong.", "ok")
        else:
            log("❌ DISM lỗi rc=%s %s" % (rc, (out or "").strip()[:240]), "danger")
        try:
            spawn(["cleanmgr.exe", "/d", "C:", "/VERYLOWDISK"])
            log("   ▶ Đã mở Disk Cleanup (cleanmgr /VERYLOWDISK).", "cyber")
        except Exception as e:
            log("   ⚠ Không mở được cleanmgr: %s" % e, "warn")
        msg = "Đã dọn Disk Cleanup/WinSxS." if ok else "Dọn Disk Cleanup lỗi (xem log)."
        return ok, msg
    return False, "Tác vụ không hỗ trợ: %s" % aid


def _bridge_tweak_action(a, emit):
    aid = str(a.get("id") or "")

    def _log(text, tag="n"):
        emit({"event": "line", "text": str(text)})

    try:
        ok, msg = run_tweak_action(aid, log=_log)
        emit({"event": "done", "ok": bool(ok), "error": "" if ok else str(msg)})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def list_efi_partitions(runner=None, sysdrive=None):
    """Quét phân vùng EFI/Recovery đang bị gán ổ letter (trừ ổ hệ thống).
    Trả (ok, items): ok=False nếu PowerShell lỗi/timeout — KHÁC với rỗng thật;
    items = list dict {'letter','type','disk','part'}."""
    runner = runner or run_cmd
    sysdrive = (sysdrive or os.environ.get("SystemDrive", "C:")).rstrip(":").upper()
    if not re.fullmatch(r"[A-Z]", sysdrive):
        sysdrive = "C"
    script = (
        "$ErrorActionPreference='Stop'; Get-Partition -ErrorAction Stop | Where-Object { "
        "$_.DriveLetter -and $_.DriveLetter -ne '%s' -and ( "
        "$_.GptType -eq '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}' -or "
        "$_.GptType -eq '{de94bba4-06d1-4d40-a16a-bfd50179d6ac}' -or "
        "$_.MbrType -eq 39 ) } | ForEach-Object { "
        "'{0}|{1}|Disk {2}|Partition {3}' -f "
        "$_.DriveLetter,$_.Type,$_.DiskNumber,$_.PartitionNumber }"
    ) % sysdrive
    rc, out = runner(
        [_PS_EXE, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        timeout=60,
    )
    if rc != 0:
        return False, []
    items = []
    for line in out.splitlines():
        p = line.strip().split("|")
        if len(p) == 4 and len(p[0]) == 1 and p[0].isalpha():
            items.append(
                {"letter": p[0].upper(), "type": p[1], "disk": p[2], "part": p[3]}
            )
    return True, items


def hide_partitions(items, runner=None, log=None):
    """Gỡ ổ letter của phân vùng EFI/Recovery (mountvol /D) — chỉ ẩn trên
    Explorer, KHÔNG đụng dữ liệu. Trả (n_ok, n_fail)."""
    runner = runner or run_cmd
    log = log or (lambda text, tag="n": None)
    n_ok = n_fail = 0
    for it in items:
        rc, out = runner(["mountvol", "%s:" % it["letter"], "/D"], timeout=30)
        if rc == 0:
            n_ok += 1
            log("   ✓ Đã ẩn ổ %s: (%s)" % (it["letter"], it["type"]), "ok")
        else:
            n_fail += 1
            log(
                "   ❌ Không ẩn được ổ %s: %s" % (it["letter"], out or ("rc=%d" % rc)),
                "danger",
            )
    return n_ok, n_fail


def clean_update_cache(runner=None, log=None, isdir=None, windir=None):
    """Dọn cache Windows Update: stop dịch vụ → rd .old → ren → KHỞI ĐỘNG LẠI.

    Khác bản .bat: ren lỗi được báo FAIL thật (UPDATE_OK của .bat luôn =1 nên
    nhánh FAIL là dead code), và net start LUÔN chạy kể cả khi rename lỗi.
    Trả (ok, msg)."""
    runner = runner or run_cmd
    log = log or (lambda text, tag="n": None)
    isdir = isdir or os.path.isdir
    windir = windir or os.environ.get("windir", r"C:\Windows")
    ok = True
    failed = []
    try:
        log("■ Dừng dịch vụ Windows Update…", "cyber")
        for svc in ("wuauserv", "bits", "cryptsvc"):
            rc, out = runner(["net", "stop", svc, "/y"], timeout=60)
            if rc == 0:
                log("   ✓ Đã dừng %s" % svc, "ok")
            else:
                log(
                    "   ⚠ net stop %s (có thể đã dừng): %s"
                    % (svc, out or ("rc=%d" % rc)),
                    "warn",
                )
        log("■ Xóa/đổi tên thư mục cache…", "cyber")
        folders = (
            (os.path.join(windir, "SoftwareDistribution"), "SoftwareDistribution.old"),
            (os.path.join(windir, "System32", "catroot2"), "catroot2.old"),
        )
        for folder, oldname in folders:
            base = os.path.basename(folder)
            if not isdir(folder):
                log("   ℹ Không có %s — bỏ qua." % base, "n")
                continue
            if isdir(folder + ".old"):
                # Token RIÊNG cho cmd: quote nhúng trong 1 arg ("ren "..." ...") bị
                # cmd.exe parse sai → 'filename... syntax is incorrect' (bug thật)
                rc, out = runner(
                    ["cmd", "/c", "rd", "/s", "/q", folder + ".old"], timeout=300
                )
                if rc != 0:
                    log(
                        "   ⚠ Không xóa được %s cũ: %s"
                        % (oldname, out or ("rc=%d" % rc)),
                        "warn",
                    )
            rc, out = runner(["cmd", "/c", "ren", folder, oldname], timeout=120)
            if rc == 0:
                log("   ✓ Đã đổi tên %s → %s" % (base, oldname), "ok")
            else:
                ok = False
                failed.append(base)
                log(
                    "   ❌ Đổi tên %s THẤT BẠI: %s" % (base, out or ("rc=%d" % rc)),
                    "danger",
                )
    finally:
        # Plan C3.4: KHỞI ĐỘNG LẠI luôn chạy — dù rename lỗi hay runner nổ
        # giữa chừng, services không được phép kẹt STOP.
        log("■ Khởi động lại dịch vụ…", "cyber")
        for svc in ("cryptsvc", "bits", "wuauserv"):
            rc, out = runner(["net", "start", svc], timeout=60)
            if rc == 0:
                log("   ✓ Đã khởi động %s" % svc, "ok")
            else:
                log("   ⚠ net start %s: %s" % (svc, out or ("rc=%d" % rc)), "warn")
    if ok:
        return True, "Dọn Update Cache thành công."
    return False, ("FAIL: không đổi tên được %s (xem log)." % ", ".join(failed))


def get_toolbox_paths():
    exe_dir = (
        os.path.dirname(sys.executable)
        if hasattr(sys, "_MEIPASS")
        else os.path.dirname(os.path.abspath(__file__))
    )
    output_dir = os.path.join(exe_dir, "Toolbox Downloads")
    lib_dir = os.path.join(exe_dir, "important_library")
    os.makedirs(lib_dir, exist_ok=True)
    yt_dlp_path = os.path.join(lib_dir, "yt-dlp.exe")

    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = exe_dir  # KHÔNG dùng CWD — chạy source từ cwd khác sẽ mất resources\aria2c.exe
    aria2c_bundled = os.path.join(base_path, "resources", "aria2c.exe")
    aria2c_path = (
        aria2c_bundled
        if os.path.exists(aria2c_bundled)
        else os.path.join(lib_dir, "aria2c.exe")
    )

    ffmpeg_dir = os.path.join(lib_dir, "ffmpeg")
    ffmpeg_exe = os.path.join(ffmpeg_dir, "bin", "ffmpeg.exe")
    return {
        "base_dir": exe_dir,
        "yt_dlp": yt_dlp_path,
        "deno": os.path.join(lib_dir, "deno.exe"),
        "aria2c": aria2c_path,
        "ffmpeg_dir": ffmpeg_dir,
        "ffmpeg_exe": ffmpeg_exe,
        "output": output_dir,
    }


def get_platform_folder(url):
    # So HOST (netloc) thay vì substring cả URL: 'x.com' in u từng gán max.com/
    # fox.com vào thư mục 'Twitter', 'bili' gán cả sibilant.example.com
    host = url.lower().split("//", 1)[-1].split("/", 1)[0].split("@")[-1].split(":")[0]

    def is_(d):
        return host == d or host.endswith("." + d)

    if is_("youtube.com") or is_("youtu.be"):
        return "YouTube"
    elif is_("facebook.com") or is_("fb.watch"):
        return "Facebook"
    elif is_("tiktok.com"):
        return "TikTok"
    elif is_("instagram.com"):
        return "Instagram"
    elif is_("twitter.com") or is_("x.com"):
        return "Twitter"
    elif is_("soundcloud.com"):
        return "SoundCloud"
    elif is_("zingmp3.vn"):
        return "ZingMP3"
    elif is_("nhaccuatui.com"):
        return "NhacCuaTui"
    elif is_("capcut.com"):
        return "CapCut"
    elif is_("threads.net"):
        return "Threads"
    elif is_("pinterest.com") or is_("pin.it"):
        return "Pinterest"
    elif is_("reddit.com"):
        return "Reddit"
    elif is_("twitch.tv"):
        return "Twitch"
    elif is_("vimeo.com"):
        return "Vimeo"
    elif is_("bilibili.com"):
        return "Bilibili"
    else:
        return "Other"


def parse_ytdlp_json(stdout):
    """Parse output JSON của `yt-dlp -j`.

    Với `--no-playlist` một số extractor vẫn in nhiều object/dòng cảnh báo,
    nên json.loads trực tiếp sẽ lỗi "Extra data". Trả về object JSON hợp lệ
    đầu tiên; nếu không có thì ném ValueError.
    """
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            return obj
    raise ValueError("yt-dlp returned no data")


def sanitize_title(title):
    """Làm sạch tên file: bỏ ký tự cấm Windows, giới hạn 100 ký tự.

    Port từ reclip-main/app.py:78-81.
    """
    safe = (
        "".join(c for c in (title or "") if c not in r'\/:*?"<>|').strip()[:100].strip()
    )
    return safe


def build_quality_options(info):
    """Chọn format tốt nhất cho từng chiều cao, sắp giảm dần.

    Port từ reclip-main/app.py (best_by_height trong route /api/info).
    """
    best_by_height = {}
    for f in info.get("formats") or []:
        height = f.get("height")
        vcodec = (f.get("vcodec") or "none").lower()
        if not height or vcodec == "none":
            continue
        acodec = (f.get("acodec") or "none").lower()
        # Điểm: 2 = H.264 (chạy được ở WMP/VLC/điện thoại), 1 = video-only
        # (khi ghép `id+bestaudio` với progressive sẽ ra 2 track audio)
        score = (2 if vcodec.startswith("avc") else 0) + (1 if acodec == "none" else 0)
        cur = best_by_height.get(height)
        if cur is None:
            best_by_height[height] = (f, score)
            continue
        cur_f, cur_score = cur
        if score > cur_score or (
            score == cur_score and (f.get("tbr") or 0) > (cur_f.get("tbr") or 0)
        ):
            best_by_height[height] = (f, score)
    # MỌI chiều cao đều mời, nhưng chiều cao không có H.264 (YouTube 4K/2K
    # chỉ có VP9/AV01) phải gắn nhãn "(cần VLC)" — WMP phát file VP9 chỉ ra
    # tiếng, người dùng cần biết trước khi chọn.
    options = []
    for h, (f, _) in best_by_height.items():
        avc = (f.get("vcodec") or "").lower().startswith("avc")
        options.append(
            {
                "format_id": f["format_id"],
                "label": f"{h}p" if avc else f"{h}p (cần VLC)",
                "height": h,
            }
        )
    options.sort(key=lambda x: x["height"], reverse=True)
    return options


def _ytdlp_env():
    """Ép yt-dlp xuất UTF-8 kể cả khi console Windows dùng codepage khác."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def probe_video_info(url, yt_dlp_path, timeout=60):
    """Truy vấn metadata + danh sách quality của một link.

    Port từ reclip-main/app.py route /api/info (`yt-dlp --no-playlist -j`).
    Nâng RuntimeError với dòng lỗi CUỐI của stderr (cách báo lỗi của reclip).
    """
    cmd = [yt_dlp_path, "--ignore-config", "--no-playlist", "-j", url]
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=_ytdlp_env(),
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Phân tích link quá {timeout} giây")
    if r.returncode != 0:
        err = (r.stderr or "").strip()
        raise RuntimeError(err.split("\n")[-1] if err else "yt-dlp trả về lỗi không rõ")
    return parse_ytdlp_json(r.stdout)


# Nhãn trong dropdown = hợp đồng với build_download_cmd (nó dò chuỗi con), nên
# để 1 chỗ. FLAC/WAV từ nguồn lossy KHÔNG thể "chất lượng gốc" → ghi rõ.
DEFAULT_DL_AUDIO = "MP3 - 320 kbps (Tốt nhất)"
DL_AUDIO_FORMATS = (
    DEFAULT_DL_AUDIO,
    "Nhạc gốc (Opus/M4A — không chuyển mã)",
    "MP3 - 192 kbps (Khuyên dùng)",
    "FLAC (từ nguồn lossy — không tốt hơn gốc)",
    "WAV (từ nguồn lossy — file rất nặng)",
)
_DL_AUDIO_FORMAT_BY_KEY = {x.replace("—", "-"): x for x in DL_AUDIO_FORMATS}
DL_VIDEO_QUALITIES = (
    "Tự động (Cao nhất)",
    "4K (Ultra HD — cần VLC)",
    "2K (Quad HD — cần VLC)",
    "1080p (Full HD)",
    "720p (HD)",
    "480p (SD)",
)


def build_download_cmd(
    paths,
    url,
    output_template,
    mode,
    fmt_str,
    qual_str,
    has_ffmpeg,
    aria2c_exists=False,
    format_id=None,
    extra_args=None,
    no_playlist=True,
):
    """Dựng lệnh yt-dlp cho tab Tải Nhạc/Video.

    Phần CHỌN ĐỊNH DẠNG lấy theo reclip-main/app.py (run_download):
      - audio  -> `-x --audio-format <fmt>`
      - video  -> `-f <id>+bestaudio/best --merge-output-format mp4`
    Phần TIẾN ĐỘ/thư mục/aria2c/ffmpeg giữ nguyên của toolbox.
    """
    cmd = [
        paths["yt_dlp"],
        "--ignore-config",
        "--newline",
        "--no-warnings",
        "--windows-filenames",
        "--no-mtime",
        "--retries",
        "10",
        "--fragment-retries",
        "10",
        "--file-access-retries",
        "30",
        "-o",
        output_template,
        # Máy đọc: progress-template ổn định hơn parse stdout thường (README
        # yt-dlp khuyến nghị). `--no-simulate` bắt buộc vì --print mặc định
        # kéo theo simulate -> sẽ KHÔNG tải thật.
        "--progress-template",
        "download:TB|%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
        "--print",
        "after_move:TOOLBOX_FILE:%(filepath)s",
        "--no-simulate",
    ]
    if no_playlist:
        cmd += ["--no-playlist"]
    if aria2c_exists:
        cmd += [
            "--downloader",
            paths["aria2c"],
            "--downloader-args",
            "aria2c:-x 16 -s 16 -j 16 -k 1M",
        ]
    else:
        cmd += ["--concurrent-fragments", "8"]
    if has_ffmpeg:
        cmd += ["--ffmpeg-location", paths["ffmpeg_exe"]]

    if mode == "1":
        if "Nhạc gốc" in fmt_str:
            # KHÔNG chuyển mã: lấy NGUYÊN stream audio gốc (YouTube là Opus ~160k
            # — tốt hơn hẳn MP3 320 chuyển mã từ chính nó). Không `-x` = không
            # re-encode, đúng nghĩa "chất lượng cao nhất".
            cmd += ["-f", "bestaudio/best"]
            if has_ffmpeg:
                # Không có FFmpeg thì lấy nguyên stream, không embed metadata.
                cmd += ["--embed-metadata"]
        else:
            if "FLAC" in fmt_str:
                audio_fmt, audio_q = "flac", "0"
            elif "WAV" in fmt_str:
                audio_fmt, audio_q = "wav", "0"
            elif "192" in fmt_str:
                # VBR 5 ≈ 130kbps không giống nhãn "192 kbps" — yt-dlp nhận cả bitrate
                audio_fmt, audio_q = "mp3", "192K"
            else:
                audio_fmt, audio_q = "mp3", "320K"
            cmd += ["-x", "--audio-format", audio_fmt, "--audio-quality", audio_q]
            if audio_fmt in ("mp3", "flac"):
                cmd += ["--embed-thumbnail", "--add-metadata"]
    else:
        # File phải phát được ở MỌI trình phát. YouTube ưu tiên VP9/Opus, còn
        # --merge-output-format mp4 chỉ đổi CONTAINER (không transcode) → sinh ra
        # .mp4 chứa VP9/Opus bị Windows Media Player từ chối ("không hỗ trợ định
        # dạng"). Ép H.264 (avc1) + AAC (mp4a) trước, hạ dần nếu site không có.
        if format_id:
            video_f = (
                f"{format_id}+bestaudio[acodec^=mp4a]/"
                f"{format_id}+bestaudio/{format_id}/best"
            )
        else:
            video_f = (
                "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
                "bestvideo[vcodec^=avc1]+bestaudio/"
                "bestvideo+bestaudio/best[ext=mp4]/best"
            )
            for token, height in (
                ("4K", 2160),
                ("2K", 1440),
                ("1080p", 1080),
                ("720p", 720),
                ("480p", 480),
            ):
                if token in qual_str:
                    # Không lọc height trên bestaudio: audio-only không có key
                    # height → bị loại hết, chain rơi xuống nhánh hỏng
                    video_f = (
                        f"bestvideo[vcodec^=avc1][height<={height}]"
                        f"+bestaudio[acodec^=mp4a]/"
                        f"bestvideo[vcodec^=avc1][height<={height}]+bestaudio/"
                        f"bestvideo[height<={height}]+bestaudio/"
                        f"best[ext=mp4][height<={height}]/best[height<={height}]"
                    )
                    break
        cmd += ["-f", video_f, "--merge-output-format", "mp4"]

    cmd += list(extra_args or [])
    cmd.append(url)
    return cmd


def parse_tb_progress_line(line):
    """Parse dòng `TB|pct|speed|eta` do build_download_cmd phát ra.

    Trả (pct, speed, eta); pct mặc định 0.0 nếu không đọc được.
    """
    s = str(line or "").strip()
    if s.startswith("TB|"):
        s = s[3:]
    parts = s.split("|")
    try:
        pct = float(parts[0].strip().rstrip("%"))
    except Exception:
        pct = 0.0
    speed = parts[1].strip() if len(parts) > 1 else ""
    eta = parts[2].strip() if len(parts) > 2 else ""
    return pct, speed, eta


FFMPEG_ZIP_URL = (
    "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/"
    "autobuild-2026-12-29-21-23/ffmpeg-N-131176-g79dde473d1-win64-gpl.zip"
)
FFMPEG_ZIP_SHA256 = "85e2f7a01b1f4df5304402f861c0582270b6264a57a639147acdb291bc2c75b3"


def _ffmpeg_remote_etag(timeout=10):
    """ETag của bản FFmpeg mới nhất (HEAD siêu nhẹ). Ném ra ngoài nếu mạng lỗi."""
    req = urllib.request.Request(
        FFMPEG_ZIP_URL,
        method="HEAD",
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    with _open_url(req, timeout=timeout) as resp:
        return (resp.headers.get("ETag") or "").strip()


def _ffmpeg_local_etag(paths):
    """ETag đã ghi lại sau lần tải trước ('' nếu chưa có)."""
    version_file = os.path.join(paths["ffmpeg_dir"], "ffmpeg_version.txt")
    try:
        with open(version_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def _ffmpeg_sha_path(paths):
    return os.path.join(paths["ffmpeg_dir"], "ffmpeg_sha256.txt")


def _ffmpeg_sha_ok(paths):
    """Kiểm tra SHA-256 của ffmpeg.exe với hash đã ghi sau lần tải/cập nhật."""
    exe = paths.get("ffmpeg_exe") or ""
    if not exe or not os.path.isfile(exe):
        return False
    try:
        _assert_no_reparse(exe)
        actual = _sha256_file(exe).lower()
    except Exception:
        return False
    # Pin cung theo ban release (khong tin sidecar trong thu muc nguoi dung).
    return actual == PINNED_FFMPEG_SHA256.lower()


def _ffmpeg_write_sha(paths):
    try:
        actual = _sha256_file(paths["ffmpeg_exe"]).lower()
        os.makedirs(paths["ffmpeg_dir"], exist_ok=True)
        with open(_ffmpeg_sha_path(paths), "w", encoding="utf-8") as f:
            f.write(actual)
        return actual
    except Exception:
        return ""


def download_ffmpeg_auto_redirect(app, paths):
    version_file = os.path.join(paths["ffmpeg_dir"], "ffmpeg_version.txt")
    local_etag = _ffmpeg_local_etag(paths)

    app._log_to_dl_console("🌐 Đang kiểm tra phiên bản mới nhất của FFmpeg...\n", "n")
    url = FFMPEG_ZIP_URL

    # Gửi yêu cầu HEAD siêu nhẹ tới GitHub để kiểm tra ETag / ngày chỉnh sửa cuối cùng
    remote_etag = ""
    try:
        remote_etag = _ffmpeg_remote_etag()
    except Exception as e:
        app._log_to_dl_console(
            f"⚠️ Không thể kết nối kiểm tra bản cập nhật FFmpeg: {str(e)}\n", "warn"
        )
        # Offline: chỉ dùng bản hiện có nếu vẫn khớp SHA-256 (fail-closed, không TOFU).
        if os.path.exists(paths["ffmpeg_exe"]) and _ffmpeg_sha_ok(paths):
            app._log_to_dl_console(
                "✓ Sử dụng phiên bản FFmpeg hiện tại offline (SHA-256 khớp).\n", "ok"
            )
            return True
        app._log_to_dl_console(
            "⚠️ FFmpeg hiện có thiếu/sai SHA-256 — không dùng (cần mạng để tải lại bản chuẩn).\n",
            "warn",
        )
        return False

    # Nếu ETag khớp + file exe có thật + SHA-256 khớp thì bỏ qua không tải lại
    if (
        os.path.exists(paths["ffmpeg_exe"])
        and remote_etag
        and local_etag == remote_etag
        and _ffmpeg_sha_ok(paths)
    ):
        app._log_to_dl_console(
            "✓ FFmpeg đã ở phiên bản mới nhất (SHA-256 khớp)!\n", "ok"
        )
        return True

    # Tiến hành tải mới hoặc cập nhật lên bản mới hơn
    if os.path.exists(paths["ffmpeg_exe"]):
        if remote_etag and local_etag == remote_etag:
            app._log_to_dl_console(
                "⚠️ Checksum FFmpeg thiếu/lệch — đang tải lại bản chuẩn...\n", "warn"
            )
        else:
            app._log_to_dl_console(
                "⚡ Phát hiện phiên bản FFmpeg mới hơn! Đang tự động cập nhật...\n",
                "warn",
            )
    else:
        app._log_to_dl_console(
            "⚠️ Thiếu bộ giải mã FFmpeg! Đang tự động tải...\n", "warn"
        )

    zip_path = os.path.join(os.path.dirname(paths["ffmpeg_dir"]), "ffmpeg_temp.zip")
    try:
        app._log_to_dl_console("  🌐 Đang kết nối tới server (timeout 120s)...\n", "n")
        # atomic (.part → replace) + verify số byte: zip dở không bao giờ tới tay
        # giải nén. Progress ghi qua _log_to_dl_console (tự marshal) — KHÔNG
        # root.after từ luồng tải (RuntimeError "main thread is not in main loop").
        st = {"dl": 0, "last_pct": -1, "total_mb": 0.0, "logged": False}

        def _on_chunk(n, total):
            st["dl"] += n
            if total and not st["logged"]:
                st["logged"] = True
                st["total_mb"] = total / 1024 / 1024
                app._log_to_dl_console(
                    f"  📦 Kích thước: {st['total_mb']:.1f} MB — Bắt đầu tải...\n", "n"
                )
            if total:
                pct = int(st["dl"] / total * 100)
                if pct >= st["last_pct"] + 10:
                    st["last_pct"] = pct
                    app._log_to_dl_console(
                        f"  ↳ {st['dl'] / 1048576:.1f}/{st['total_mb']:.1f} MB ({pct}%)\n",
                        "n",
                    )

        _fetch_to_file(
            url,
            {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            zip_path,
            _on_chunk,
            timeout=120,
        )
        # Xác minh SHA-256 của zip theo GitHub release asset digest (nếu có).
        try:
            expected_zip = FFMPEG_ZIP_SHA256
        except Exception as exc:
            expected_zip = ""
            app._log_to_dl_console(
                "  ⚠ Không lấy được digest GitHub cho FFmpeg zip: %s\n" % exc, "warn"
            )
        if expected_zip:
            actual_zip = _sha256_file(zip_path).lower()
            if actual_zip != expected_zip.lower():
                raise RuntimeError(
                    "SHA-256 FFmpeg zip không khớp GitHub digest (%s)" % actual_zip[:16]
                )
            app._log_to_dl_console(
                "  ✓ Đã xác minh SHA-256 FFmpeg zip theo GitHub digest.\n", "ok"
            )
        else:
            raise RuntimeError(
                "GitHub không trả SHA-256 cho gói FFmpeg — từ chối giải nén file chưa xác minh."
            )
        app._log_to_dl_console("  ✓ Tải xong! Đang giải nén...\n", "ok")
        os.makedirs(os.path.join(paths["ffmpeg_dir"], "bin"), exist_ok=True)
        moved = False
        tmp_dst = paths["ffmpeg_exe"] + ".new"
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            extract_root = os.path.dirname(paths["ffmpeg_dir"])
            top_folders = ffmpeg_zip_top_folders(zip_ref.namelist())
            for entry in zip_ref.namelist():
                if entry.replace("\\", "/").rsplit("/", 1)[-1].lower() != "ffmpeg.exe":
                    continue
                zip_ref.extract(entry, extract_root)
                src = os.path.join(extract_root, entry)
                if os.path.isfile(src):
                    try:
                        os.replace(src, tmp_dst)
                    except OSError:
                        shutil.move(src, tmp_dst)
                    os.replace(tmp_dst, paths["ffmpeg_exe"])
                    moved = True
                break
        if not moved:
            raise RuntimeError("Gói FFmpeg đã xác minh nhưng thiếu entry ffmpeg.exe")
        # Zip FFmpeg có thể có NHIỀU thư mục con; xoá tất cả, không phải
        # list(set)[0] (thứ tự set không deterministic -> sót rác).
        for folder in top_folders:
            leftover = os.path.join(extract_root, folder)
            # Không xoá nhầm chính thư mục ffmpeg đang cài nếu zip có top-folder trùng tên.
            if os.path.normcase(os.path.abspath(leftover)) == os.path.normcase(
                os.path.abspath(paths["ffmpeg_dir"])
            ):
                continue
            if os.path.exists(leftover):
                shutil.rmtree(leftover, ignore_errors=True)
        if os.path.exists(zip_path):
            os.remove(zip_path)

        ff_sha = _ffmpeg_write_sha(paths)
        if not ff_sha:
            raise RuntimeError("Không ghi được SHA-256 FFmpeg sau khi giải nén")
        app._log_to_dl_console(
            "  ✓ Đã ghi SHA-256 FFmpeg (%s...) để kiểm tra các lần sau.\n"
            % ff_sha[:12],
            "ok",
        )

        # Ghi lại ETag mới để dùng cho những lần kiểm tra sau
        if remote_etag:
            try:
                with open(version_file, "w", encoding="utf-8") as f:
                    f.write(remote_etag)
            except Exception:
                pass

        app._log_to_dl_console("✓ Cài đặt FFmpeg thành công!\n", "ok")
    except Exception as e:
        app._log_to_dl_console(f"⚠️ Lỗi khi tải cập nhật FFmpeg: {str(e)}\n", "warn")
        for leftover in (zip_path, paths["ffmpeg_exe"] + ".new"):
            if os.path.exists(leftover):
                try:
                    os.remove(leftover)
                except Exception:
                    pass
        # Tải lỗi: chỉ dùng bản cũ nếu khớp SHA-256 đã xác minh trước đó.
        if os.path.exists(paths["ffmpeg_exe"]) and _ffmpeg_sha_ok(paths):
            app._log_to_dl_console(
                "✓ Vẫn sử dụng bộ giải mã FFmpeg hiện có (SHA-256 khớp).\n", "ok"
            )
            return True
        app._log_to_dl_console(
            "⚠️ Không có FFmpeg hợp lệ (thiếu/sai SHA-256) — bỏ qua tải FFmpeg.\n",
            "warn",
        )
        return False
    else:
        return True


def _apply_tiktok_cookie_redirect(app, cmd):
    app._log_to_dl_console("🔑 Đang lấy cookie từ trình duyệt đã cài...\n", "n")
    localappdata = os.environ.get("LOCALAPPDATA", "")
    appdata = os.environ.get("APPDATA", "")
    browsers = {
        "chrome": {
            "path": os.path.join(localappdata, "Google", "Chrome", "User Data"),
            "exe": "chrome.exe",
        },
        "edge": {
            "path": os.path.join(localappdata, "Microsoft", "Edge", "User Data"),
            "exe": "msedge.exe",
        },
        "brave": {
            "path": os.path.join(
                localappdata, "BraveSoftware", "Brave-Browser", "User Data"
            ),
            "exe": "brave.exe",
        },
        "firefox": {
            "path": os.path.join(appdata, "Mozilla", "Firefox", "Profiles"),
            "exe": "firefox.exe",
        },
        "opera": {
            "path": os.path.join(appdata, "Opera Software", "Opera Stable"),
            "exe": "opera.exe",
        },
    }
    installed_browsers = [
        b for b, info in browsers.items() if os.path.exists(info["path"])
    ]
    if not installed_browsers:
        return None
    else:
        rc, tasklist_raw, _ = _run_cmd(["tasklist", "/NH"])
        if rc != 0:
            tasklist_raw = ""
        tasklist = tasklist_raw.lower()
        selected_browser = None
        for b in installed_browsers:
            if browsers[b]["exe"] in tasklist:
                selected_browser = b
                break
        if not selected_browser:
            selected_browser = installed_browsers[0]
        cmd.extend(["--cookies-from-browser", selected_browser])
        app._log_to_dl_console(
            f"✓ Sử dụng cấu hình kết nối từ trình duyệt: {selected_browser.capitalize()}\n",
            "ok",
        )


def _run_cmd(args, timeout=25):
    args = _resolve_argv(list(args))
    enc = locale.getpreferredencoding(False)
    try:
        exe_name = os.path.basename(str(args[0])).lower() if args else ""
        low_args = [str(x).lower() for x in args]
        if (
            exe_name in ("powershell", "powershell.exe", "pwsh", "pwsh.exe")
            and "-command" in low_args
        ):
            idx = low_args.index("-command")
            if idx + 1 < len(args):
                # Console output của PowerShell mặc định theo OEM codepage; ép UTF-8
                # để mô tả Restore Point/tiếng Việt không bị biến thành '?'.
                args[idx + 1] = (
                    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
                    + str(args[idx + 1])
                )
            enc = "utf-8"
        r = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding=enc,
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return (r.returncode, r.stdout, r.stderr)
    except subprocess.TimeoutExpired:
        return ((-1), "", "Timeout")
    except Exception as e:
        return ((-1), "", str(e))


# Regex của bảng lịch VNU — giữ đúng pattern đã dùng trước khi dọn dead code.
_VNU_DAY_RE = re.compile(r"T\s*([1-7])", re.IGNORECASE)
_VNU_RANGE_RE = re.compile(r"(\d{1,2})\s*[-~]\s*(\d{1,2})")
_VNU_NUM_RE = re.compile(r"(?<!\d)\d{1,2}(?!\d)")
_VNU_CODE_RE = re.compile(r"^[A-Z]{2,5}\d{2,5}\.[A-Z0-9]{1,4}$")
_VNU_COURSE_RE = re.compile(r"^[A-Z]{2,5}\d{3,5}$")
_VNU_HAS_DAY_RE = re.compile(r"T\s*[1-7]\s*[\(:]")
_VNU_ROOM_RE = re.compile(r"^(?:[A-Z]{1,3}\.\d{1,4}[A-Z]?|[A-Z]\d{1,4}[A-Z]?)$")


def _vnu_norm(text):
    """Bỏ dấu + lowercase + bỏ khoảng trắng, để so khớp header không dấu."""
    import unicodedata

    s = unicodedata.normalize("NFD", str(text or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("đ", "d")
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


def vnu_parse_schedule_text(text):
    """'T3(5-6) T5(1-2)' -> [(3, frozenset({5,6})), (5, frozenset({1,2}))].

    Mỗi phần tử là (thứ trong tuần 1-7, tập tiết). Tiết ngoài 1..12 bị bỏ qua.
    """
    if not text:
        return []
    s = str(text).replace("–", "-").replace("—", "-").replace("−", "-")
    s = s.replace(" ", " ")
    marks = [(m.start(), m.end(), int(m.group(1))) for m in _VNU_DAY_RE.finditer(s)]
    if not marks:
        return []
    out = []
    for i, (_pos, endpos, day) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(s)
        seg = s[endpos:end]
        if "(" in seg:
            seg = seg[seg.index("(") :]
        periods = set()
        consumed = set()
        for m in _VNU_RANGE_RE.finditer(seg):
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                a, b = b, a
            if 1 <= a <= 12 and 1 <= b <= 12:
                periods.update(range(a, b + 1))
            consumed.update(range(m.start(), m.end()))
        rest = "".join(ch for idx, ch in enumerate(seg) if idx not in consumed)
        for m in _VNU_NUM_RE.finditer(rest):
            p = int(m.group(0))
            if 1 <= p <= 12:
                periods.add(p)
        if periods:
            out.append((day, frozenset(periods)))
    return out


def _vnu_html_rows(html):
    """Tách mọi <tr> thành list ô (td/th) — dùng html.parser của thư viện chuẩn."""
    from html.parser import HTMLParser

    class _Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.rows = []
            self._row = None
            self._cell = None
            self._skip = 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style"):
                self._skip += 1
            elif tag == "tr":
                self._row = []
            elif tag in ("td", "th"):
                self._cell = []
            elif tag == "br" and self._cell is not None:
                self._cell.append(" ")

        def handle_endtag(self, tag):
            if tag in ("script", "style"):
                self._skip = max(0, self._skip - 1)
            elif tag in ("td", "th"):
                if self._cell is None:
                    return
                txt = re.sub(r"\s+", " ", "".join(self._cell)).strip()
                if self._row is None:
                    self._row = []
                self._row.append(txt)
                self._cell = None
            elif tag == "tr":
                if self._row and any(c for c in self._row):
                    self.rows.append(self._row)
                self._row = None

        def handle_data(self, data):
            if self._skip or self._cell is None:
                return
            self._cell.append(data)

    p = _Parser()
    try:
        p.feed(html or "")
    except Exception:
        pass
    return p.rows


def _vnu_match_columns(header):
    """Đoán vị trí cột từ header -> {role: index}."""
    norm = [_vnu_norm(h) for h in header]

    def find(pred, used):
        for i, t in enumerate(norm):
            if i in used:
                continue
            if pred(t):
                used.add(i)
                return i
        return None

    used = set()
    colmap = {}

    def put(role, idx):
        if idx is not None:
            colmap[role] = idx

    put("code", find(lambda t: "malop" in t, used))
    put(
        "course",
        find(lambda t: "mahocphan" in t or t == "mahp" or "mahocphuon" in t, used),
    )
    put(
        "name",
        find(
            lambda t: (
                t.startswith("tenhocphan")
                or t.startswith("tenmon")
                or t == "ten"
                or "tenhocphuon" in t
            ),
            used,
        ),
    )
    put(
        "credits",
        find(
            lambda t: t in ("tc", "tinchi", "sotc", "tinchiyeu") or "tinchi" in t, used
        ),
    )
    put(
        "schedule",
        find(
            lambda t: (
                "lichhoc" in t
                or "thoikhocabieu" in t
                or t == "tkb"
                or t.startswith("lich")
            ),
            used,
        ),
    )
    put("room", find(lambda t: "phong" in t, used))
    put("teacher", find(lambda t: "giangvien" in t or t == "gv" or "canbo" in t, used))
    return colmap


def _vnu_credits(text):
    nums = re.findall(r"\d+(?:\.\d+)?", str(text or ""))
    if not nums:
        return 0.0
    try:
        return float(sum(float(n) for n in nums))
    except ValueError:
        return 0.0


def _vnu_record_from_row(row, colmap):
    def cell(role):
        i = colmap.get(role)
        if i is None or i >= len(row):
            return ""
        return row[i].strip()

    code = cell("code")
    course = cell("course")
    name = cell("name")
    credits = cell("credits")
    sched = cell("schedule")
    room = cell("room")
    teacher = cell("teacher")

    # Không nhận diện được header -> đoán theo pattern trong từng ô
    claimed = {code, course, sched}
    for c in row:
        c = (c or "").strip()
        if not c:
            continue
        if not code and _VNU_CODE_RE.match(c):
            code = c
            claimed.add(c)
        elif not course and _VNU_COURSE_RE.match(c):
            course = c
            claimed.add(c)
        elif not sched and _VNU_HAS_DAY_RE.search(c):
            sched = c
            claimed.add(c)
        elif not credits and re.fullmatch(r"\d+(?:\s*\+\s*\d+)*", c):
            credits = c
            claimed.add(c)

    if not name:
        for c in row:
            c = (c or "").strip()
            if (
                c
                and c not in claimed
                and not _VNU_ROOM_RE.match(c)
                and not re.fullmatch(r"[\d\s+]+", c)
            ):
                name = c
                break
    if not room:
        for c in row:
            c = (c or "").strip()
            if c and c not in claimed and _VNU_ROOM_RE.match(c):
                room = c
                break
    if not teacher:
        for c in row:
            c = (c or "").strip()
            low = _vnu_norm(c)
            if c and c not in claimed and (low.startswith("gv") or "giangvien" in low):
                teacher = c
                break

    if not code and not course:
        return None

    return {
        "code": code,
        "course": course,
        "name": name,
        "credits": _vnu_credits(credits),
        "schedule_raw": sched,
        "sessions": vnu_parse_schedule_text(sched),
        "room": room,
        "teacher": teacher,
    }


def vnu_parse_class_table(html):
    """Parse bảng lớp học phần (HTML lưu từ trang đăng ký) -> (records, warnings)."""
    rows = _vnu_html_rows(html)
    warnings = []
    if not rows:
        return [], [
            "Không tìm thấy bảng nào trong file. Hãy lưu đúng trang có bảng lớp học phần."
        ]

    header = None
    body = rows
    for i, r in enumerate(rows[:6]):
        joined = " ".join(_vnu_norm(c) for c in r)
        if "malop" in joined or "mahocphan" in joined:
            header = r
            body = rows[i + 1 :]
            break

    colmap = _vnu_match_columns(header) if header else {}
    if header and "schedule" not in colmap:
        warnings.append(
            'Không tìm thấy cột "Lịch học" trong bảng — kiểm tra lại file đã lưu.'
        )

    records = []
    for r in body:
        rec = _vnu_record_from_row(r, colmap)
        if rec:
            records.append(rec)
    if not records:
        warnings.append("Đọc được bảng nhưng không tìm thấy dòng lớp học phần nào.")
    return records, warnings


def vnu_find_conflicts(classes):
    """Trùng giờ giữa các lớp -> [{'a','b','weekday','periods'}]."""
    merged = {}
    for i in range(len(classes)):
        for j in range(i + 1, len(classes)):
            a, b = classes[i], classes[j]
            for da, pa in a.get("sessions", []):
                for db, pb in b.get("sessions", []):
                    if da != db:
                        continue
                    common = pa & pb
                    if not common:
                        continue
                    key = (a.get("code", ""), b.get("code", ""))
                    slot = merged.setdefault(key, {})
                    slot[da] = slot.get(da, set()) | set(common)
    out = []
    for (ca, cb), slots in merged.items():
        for wd in sorted(slots):
            out.append(
                {"a": ca, "b": cb, "weekday": wd, "periods": frozenset(slots[wd])}
            )
    return out


def vnu_find_duplicate_courses(classes):
    """Đăng ký 2 lớp cho cùng 1 học phần -> bị hủy kết quả -> [{'course','codes'}]."""
    by = {}
    for r in classes:
        course = (r.get("course") or "").strip().upper()
        if not course:
            continue
        by.setdefault(course, []).append(r.get("code", ""))
    return [
        {"course": c, "codes": list(codes)} for c, codes in by.items() if len(codes) > 1
    ]


def vnu_total_credits(classes):
    return float(sum(float(r.get("credits") or 0) for r in classes))


def vnu_weekly_grid(classes):
    """Lưới tuần: {(thứ, tiết): [dòng lớp]}."""
    grid = {}
    for r in classes:
        for wd, periods in r.get("sessions", []):
            for p in periods:
                grid.setdefault((wd, p), []).append(r)
    return grid


# ==== VNU-UET: auto-login qua Chrome DevTools Protocol ====
# Dùng Microsoft Edge ĐÃ CÀI (không bundle Playwright/Chromium ~150MB), điều khiển
# bằng WebSocket tự viết (0 dependency mới).
# RANH GIỚI: tool CHỈ điền form + đăng nhập. KHÔNG tick lớp, KHÔNG bấm "Ghi nhận"
# -> người dùng tự thao tác phần đăng ký (nhà trường có cơ chế tự nhận diện
# "Tool đăng ký" và xử lý kỷ luật).
_VNU_BROWSER_CANDIDATES = [
    (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "Microsoft Edge"),
    (r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", "Microsoft Edge"),
]
_VNU_ERR_PATTERNS = [
    r"sai tên truy cập[^.\n]*",
    r"sai mật khẩu[^.\n]*",
    r"mật khẩu[^.\n]*không đúng[^.\n]*",
    r"tài khoản[^.\n]*không tồn tại[^.\n]*",
    r"đăng nhập không đúng[^.\n]*",
]


def _vnu_ws_pong(payload=b""):
    """Pong PHẢI echo application data của ping (RFC 6455 §5.5.3)."""
    data = payload or b""
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return bytes([0x8A, 0x80 | len(data)]) + mask + masked


def _vnu_ws_frame(payload):
    """Frame WebSocket client->server (luôn masked, binary/text)."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
        opcode = 0x1
    else:
        opcode = 0x2
    n = len(payload)
    header = bytearray([0x80 | opcode])
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header += struct.pack(">H", n)
    else:
        header.append(0x80 | 127)
        header += struct.pack(">Q", n)
    mask = os.urandom(4)
    header += mask
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return bytes(header) + masked


def _vnu_ws_parse(buf):
    """Tách 1 frame từ buffer -> (opcode, payload, so_byte_dung)."""
    if len(buf) < 2:
        raise ValueError("frame qua ngan")
    b0, b1 = buf[0], buf[1]
    fin = b0 & 0x80
    opcode = b0 & 0x0F
    length = b1 & 0x7F
    masked = b1 & 0x80
    off = 2
    if length == 126:
        if len(buf) < off + 2:
            raise ValueError("frame qua ngan")
        length = struct.unpack(">H", buf[off : off + 2])[0]
        off += 2
    elif length == 127:
        if len(buf) < off + 8:
            raise ValueError("frame qua ngan")
        length = struct.unpack(">Q", buf[off : off + 8])[0]
        off += 8
    if masked:
        if len(buf) < off + 4:
            raise ValueError("frame qua ngan")
        mask = buf[off : off + 4]
        off += 4
    if len(buf) < off + length:
        raise ValueError("frame qua ngan")
    data = buf[off : off + length]
    if masked:
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    off += length
    if not fin:
        # khung tiếp diễn -> gộp vào payload cuối
        _more_op, more, used = _vnu_ws_parse(buf[off:])
        return opcode, data + more, off + used
    return opcode, data, off


class _VnuWS:
    """Client WebSocket tối giản (handshake + frame text/binary)."""

    def __init__(self, url, timeout=20, expected_port=None):
        p = urllib.parse.urlparse(str(url or ""))
        host = (p.hostname or "").lower()
        try:
            port = int(p.port or 0)
        except Exception:
            port = 0
        if p.scheme != "ws" or host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("chi ho tro ws:// loopback, nhan %r" % url)
        if expected_port is not None and port != int(expected_port):
            raise ValueError(
                "WebSocket port %s khong khop CDP port %s" % (port, expected_port)
            )
        if not port:
            raise ValueError("WebSocket thieu port")
        path = p.path or "/"
        if p.query:
            path += "?" + p.query
        hostport = "%s:%d" % (host, port)
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key)
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket: ket noi bi dong khi bat tay")
            buf += chunk
        head, _, self._buf = buf.partition(b"\r\n\r\n")
        lines = head.split(b"\r\n")
        if b"101" not in lines[0]:
            raise RuntimeError("WebSocket: bat tay that bai: %r" % lines[0])
        # RFC 6455: Sec-WebSocket-Accept = base64(SHA1(key + GUID)).
        want_accept = base64.b64encode(
            hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
            ).digest()
        ).decode("ascii")
        got_accept = ""
        for ln in lines[1:]:
            if b":" in ln:
                k, v = ln.split(b":", 1)
                if k.strip().lower() == b"sec-websocket-accept":
                    got_accept = v.strip().decode("ascii", "replace")
        if got_accept != want_accept:
            raise RuntimeError("WebSocket: Sec-WebSocket-Accept khong hop le")

    def send(self, text):
        self.sock.sendall(_vnu_ws_frame(text))

    def recv(self):
        while True:
            try:
                opcode, data, used = _vnu_ws_parse(self._buf)
            except ValueError:
                chunk = self.sock.recv(65536)
                if not chunk:
                    raise RuntimeError("WebSocket: ket noi bi dong")
                self._buf += chunk
                continue
            self._buf = self._buf[used:]
            if opcode == 0x8:
                raise RuntimeError("WebSocket: server dong ket noi")
            if opcode == 0x9:
                self.sock.sendall(_vnu_ws_pong(data))
                continue
            if opcode == 0xA:
                continue
            return data.decode("utf-8", "replace")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class _VnuCDP:
    """Gọi lệnh Chrome DevTools Protocol + tự bấm OK popup confirm()."""

    def __init__(self, ws):
        self.ws = ws
        self._id = 0
        self._dialogs = []  # popup confirm() chờ xử lý SAU khi lấy response cha
        self._ignored_ids = (
            set()
        )  # id của lệnh fire-and-forget, không phải response cha

    def _accept_dialogs(self):
        """Bấm OK popup mà KHÔNG đọc socket (đọc là nuốt response của lời gọi cha)."""
        while self._dialogs:
            self._dialogs.pop(0)
            self._id += 1
            self._ignored_ids.add(self._id)
            try:
                self.ws.send(
                    json.dumps(
                        {
                            "id": self._id,
                            "method": "Page.handleJavaScriptDialog",
                            "params": {"accept": True},
                        }
                    )
                )
            except Exception:
                pass

    def call(self, method, params=None, timeout=30):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                raw = self.ws.recv()
            except Exception:
                break
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if msg.get("method") == "Page.javascriptDialogOpening":
                # Chỉ xếp hàng; gọi call() đệ quy ở đây sẽ đọc mất response của
                # chính lời gọi đang chờ (đã đo: Runtime.evaluate timeout 30s).
                self._dialogs.append(msg)
                continue
            if msg.get("id") in self._ignored_ids:
                self._ignored_ids.discard(msg.get("id"))
                continue
            if msg.get("id") == mid:
                self._accept_dialogs()
                if "error" in msg:
                    raise RuntimeError("CDP %s: %s" % (method, msg.get("error")))
                return msg.get("result", {})
        raise RuntimeError("CDP %s: het thoi gian" % method)

    def evaluate(self, expr, timeout=30):
        res = self.call(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
            timeout,
        )
        if res.get("exceptionDetails"):
            raise RuntimeError("JS loi: %s" % res["exceptionDetails"])
        return res.get("result", {}).get("value")


def _vnu_browser_path():
    """Tìm Microsoft Edge đã cài (bản 64-bit trước, rồi bản 32-bit/per-user)."""
    cands = list(_VNU_BROWSER_CANDIDATES)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cands.append(
            (
                os.path.join(local, r"Microsoft\Edge\Application\msedge.exe"),
                "Microsoft Edge",
            )
        )
    for path, name in cands:
        if os.path.exists(path):
            return path, name
    return None, None


def _vnu_free_port():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def _vnu_cdp_port(profile):
    """Nếu Edge đang chạy với profile cố định, cờ --remote-debugging-port mới
    bị bỏ qua; phải đọc lại port từ <profile>/DevToolsActivePort."""
    try:
        path = os.path.join(profile, "DevToolsActivePort")
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                value = (f.readline() or "").strip()
            if value.isdigit() and 1 <= int(value) <= 65535:
                # File có thể là của lần chạy cũ (Edge đã tắt). Chỉ tin khi
                # cổng đó còn đang listen — tức là browser vẫn mở profile này.
                probe = socket.socket()
                probe.settimeout(0.25)
                try:
                    alive = probe.connect_ex(("127.0.0.1", int(value))) == 0
                finally:
                    probe.close()
                if alive:
                    return int(value)
    except Exception:
        pass
    return _vnu_free_port()


def _vnu_cdp_targets(port, timeout=8):
    # Bỏ qua proxy hệ thống (HTTP_PROXY) cho endpoint CDP loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:%d/json/list" % port, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def vnu_build_login_script(user, pw):
    """JS điền form đăng nhập (escape JSON để an toàn)."""
    return (
        "(function(){"
        "function setv(sel,val){var el=document.querySelector(sel);"
        "if(!el){return 'thieu:'+sel;}"
        "el.focus();el.value=val;"
        "el.dispatchEvent(new Event('input',{bubbles:true}));"
        "el.dispatchEvent(new Event('change',{bubbles:true}));"
        "return 'ok';}"
        "var tok=document.querySelector('#CloudfareTurnstileResponse');"
        "var eu=document.querySelector('#LoginName');"
        "var ep=document.querySelector('#Password');"
        "return JSON.stringify({"
        "user:setv('#LoginName',%s),"
        "pass:setv('#Password',%s),"
        "uv:eu?(eu.value||''):'',"
        "pv:ep?(ep.value||''):'',"
        "token:tok?(tok.value||''):''"
        "});})()" % (json.dumps(user or ""), json.dumps(pw or ""))
    )


def _vnu_state_script():
    """JS báo trạng thái trang đăng nhập (form? token? lỗi? menu đã đăng nhập?)."""
    return (
        "(function(){"
        "var f=document.querySelector('#LoginName');"
        "var tok=document.querySelector('#CloudfareTurnstileResponse');"
        "var body=document.body?document.body.innerText:'';"
        "var err='';"
        "var sels=['.validation-summary-errors','.field-validation-error','.text-danger',"
        "'.alert-danger','#ErrorMessage','.validation-summary-errors li'];"
        "for(var i=0;i<sels.length;i++){var el=document.querySelector(sels[i]);"
        "if(el&&el.innerText&&el.innerText.trim()){err=el.innerText.trim();break;}}"
        "if(!err&&body){"
        "var m=body.match(/[^.\\n]*(sai tên truy cập|sai mật khẩu|mật khẩu[^.\\n]*không đúng|"
        "tài khoản[^.\\n]*không tồn tại|đăng nhập không đúng)[^.\\n]*/i);"
        "if(m){err=m[0].trim();}}"
        "var low=body.toLowerCase();"
        "var hasMenu=(low.indexOf('đăng ký môn học')>=0)||"
        "(low.indexOf('in đăng ký học')>=0)||(low.indexOf('đăng ký học ngành')>=0);"
        "return JSON.stringify({"
        "url:location.href,title:document.title,"
        "readyState:document.readyState,"
        "hasLoginForm:!!f,"
        "hasMenu:hasMenu,"
        "token:tok?(tok.value||''):'',"
        "snippet:body.slice(0,200),"
        "error:err});})()"
    )


def _vnu_url_allowed(url):
    """Chỉ cho phép HTTPS thuộc vnu.edu.vn; loopback chỉ khi bật cờ test."""
    raw = str(url or "").strip()
    if not raw:
        return False
    # Chặn backslash (browser coi là '/'), ký tự điều khiển/khoảng trắng,
    # userinfo '@' (tránh https://evil.com\@vnu.edu.vn bị urlparse hiểu nhầm host).
    if "\\" in raw or "@" in raw or any(ord(ch) <= 32 for ch in raw):
        return False
    try:
        p = urllib.parse.urlparse(raw)
        host = (p.hostname or "").lower()
        if p.username is not None or p.password is not None:
            return False
        _ = p.port  # port sai (chữ/âm) sẽ ném ValueError
    except Exception:
        return False
    if p.scheme == "https" and (host == "vnu.edu.vn" or host.endswith(".vnu.edu.vn")):
        return True
    if (
        _dev_flags_allowed()
        and os.environ.get("TOOLBOX_ALLOW_LOCAL_VNU") == "1"
        and p.scheme in ("http", "https")
        and host in ("127.0.0.1", "localhost", "::1")
    ):
        return True
    return False


def _vnu_url_intermediate(url):
    """Trang trung gian của trình duyệt (about:blank/edge://newtab…) khi chưa commit."""
    try:
        p = urllib.parse.urlparse(str(url or "").strip())
        return p.scheme.lower() in (
            "about",
            "edge",
            "edge-error",
            "chrome",
            "chrome-error",
            "devtools",
        )
    except Exception:
        return False


def vnu_classify_login_state(state):
    """Trạng thái trang -> (status, chi tiết).

    'logged_in' CHỈ khi thấy tín hiệu dương (menu 'Đăng ký môn học'). Trang lỗi
    cũng không có form đăng nhập, nên coi "không có form" là đã đăng nhập là sai
    (đã gặp thật: tài khoản sai vẫn bị báo đăng nhập thành công).
    """
    state = state or {}
    err = (state.get("error") or "").strip()
    if err:
        # Captcha/maintenance/validation không phải sai mật khẩu. Gán nhầm ở đây
        # từng làm tool báo "sai mật khẩu" rồi DỪNG retry (mất cả cảnh báo 20p).
        if any(re.search(pat, err, re.I) for pat in _VNU_ERR_PATTERNS):
            return "bad_credentials", err
        return "unknown", err
    if "url" not in state:
        return "unknown", ""
    raw_u = str(state.get("url") or "").strip()
    if raw_u and _vnu_url_intermediate(raw_u):
        return "unknown", ""
    if raw_u and not _vnu_url_allowed(raw_u):
        return "blocked_domain", ""
    if state.get("readyState") == "loading":
        return "unknown", ""
    url = (state.get("url") or "").lower()
    looks_login = "dang-nhap" in url or "/login" in url or "login.asp" in url
    if state.get("hasLoginForm"):
        if (state.get("token") or "").strip():
            return "ready", ""
        return "need_captcha", ""
    if state.get("hasMenu"):
        return "logged_in", ""
    if looks_login:
        return "need_captcha", ""
    return "unknown", (state.get("snippet") or "")


def vnu_should_reuse_session(state):
    """Cookie còn sống -> trang /dang-nhap redirect thẳng vào menu, KHÔNG có
    form. Phải nhận diện đây là 'đã đăng nhập' thay vì chờ form tới 90 giây."""
    return vnu_classify_login_state(state or {})[0] == "logged_in"


def _vnu_kill_browser(profile_dir):
    """Đóng đúng browser ta mở (không đụng browser khác của user)."""
    try:
        import psutil
    except Exception:
        return
    if not profile_dir:
        return []
    needle = os.path.normcase(os.path.abspath(profile_dir))
    killed = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            hit = False
            for arg in p.info.get("cmdline") or []:
                a = str(arg)
                if a.lower().startswith("--user-data-dir="):
                    val = a.split("=", 1)[1].strip().strip('"')
                    if os.path.normcase(os.path.abspath(val)) == needle:
                        hit = True
                        break
            if hit:
                p.terminate()
                killed.append(p)
        except Exception:
            pass
    return killed  # để _vnu_clear_session đợi chúng thoát hẳn


_VNU_SESSION_MINUTES = 20  # phiên đăng ký của nhà trường (phút)
_VNU_SUBMIT_BACKOFF = (3, 5, 8)  # giây giữa các lần gửi lại (không dồn dập)


def _vnu_profile_dir(temp=False):
    """Thư mục profile Edge — MẶC ĐỊNH CỐ ĐỊNH để giữ session đăng nhập.

    Vì sao cố định (thay vì random mỗi lần như trước): profile random = không
    cookie, không history, và với website mỗi lần là "một trình duyệt trắng mới"
    -> phải đăng nhập lại từ đầu, gặp lại Turnstile, dễ bị coi là lạ. Giữ 1
    profile thì lần sau đã có session là KHÔNG cần đăng nhập lại — đúng cách các
    tool đăng ký phổ biến làm (bám vào session sẵn có của người dùng).

    KHÔNG dùng `tempfile.mkdtemp`: nó tạo thư mục với DACL "protected" chỉ có
    SYSTEM / Administrators / OWNER RIGHTS (không có ACE cho tài khoản user).
    Edge tự hạ quyền xuống mức user khi cha là tiến trình Admin -> không được
    cấp quyền -> `Lock file can not be created! Error code: 5` -> Edge thoát,
    tool báo "Khong ket noi duoc DevTools". Đã đo trên máy thật: cùng máy, cùng
    cờ dòng lệnh, thư mục mkdtemp = FAIL, thư mục `os.makedirs` = Edge lên OK.
    `temp=True` chỉ dùng cho test/probe (thư mục ngẫu nhiên trong Temp).
    """
    if temp:
        for _ in range(20):
            path = os.path.join(
                tempfile.gettempdir(), "vnu_browser_%s" % os.urandom(6).hex()
            )
            try:
                os.makedirs(path)
                return path
            except FileExistsError:
                continue
        raise RuntimeError("khong tao duoc thu muc profile")
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    path = os.path.join(base, "Toolbox", "vnu_profile")
    os.makedirs(path, exist_ok=True)  # ACL kế thừa bình thường (không mkdtemp)
    return path


def _vnu_clear_attrs(path):
    """Bỏ thuộc tính read-only/hidden/system để xoá được.

    Edge đặt read-only cho nhiều file trong profile (đo thật: `Lockfile`), nên
    `shutil.rmtree` mặc định sẽ báo PermissionError dù thư mục trống.
    """
    for dirpath, dirnames, filenames in os.walk(path):
        for name in list(dirnames) + list(filenames):
            try:
                os.chmod(os.path.join(dirpath, name), 0o700)
            except Exception:
                pass
    try:
        os.chmod(path, 0o700)
    except Exception:
        pass


def _vnu_purge_temp_profiles(root=None, keep=None):
    """Xoá các profile TẠM `vnu_browser_*` còn sót trong Temp. Trả số đã xoá.

    Trước đây mỗi lần chạy tạo 1 thư mục profile trong Temp và không bao giờ
    xoá (đo được: còn sót 2 thư mục từ 20-Oct). Chỉ xoá đúng tiền tố của tool —
    mọi thư mục khác trong Temp không bị đụng tới.

    Không xoá được (browser còn mở, hoặc thư mục cũ có ACL chỉ Admin như đã gặp)
    thì bỏ qua — lần sau dọn tiếp; hàm không bao giờ ném lỗi ra ngoài.
    """
    root = root or tempfile.gettempdir()
    keep_n = os.path.normcase(os.path.normpath(keep)) if keep else None
    removed = 0
    try:
        names = os.listdir(root)
    except Exception:
        return 0
    for name in names:
        if not name.startswith("vnu_browser_"):
            continue
        path = os.path.join(root, name)
        if keep_n and os.path.normcase(os.path.normpath(path)) == keep_n:
            continue
        _vnu_clear_attrs(path)
        try:
            shutil.rmtree(path)
        except Exception:
            pass
        if not os.path.isdir(path):
            removed += 1
    return removed


def _vnu_session_stamp_path(profile):
    """File ghi thời điểm đăng nhập thành công gần nhất (nằm trong profile)."""
    return os.path.join(profile, "last_login.txt")


def vnu_note_login(profile, now=None):
    """Ghi lại thời điểm vừa đăng nhập thành công."""
    try:
        with open(_vnu_session_stamp_path(profile), "w", encoding="utf-8") as f:
            f.write(str(int(now if now is not None else time.time())))
        return True
    except Exception:
        return False


def vnu_recent_login_warning(profile, now=None, window=_VNU_SESSION_MINUTES * 60):
    """Cảnh báo nếu VỪA đăng nhập trong `window` giây (None nếu không).

    Trường chỉ cho 1 phiên: đăng nhập lần 2 ngay có thể giết phiên đang mở
    (đây là kiểu "bị đá ra" hay gặp), nên nhắc trước khi làm.
    """
    try:
        with open(_vnu_session_stamp_path(profile), "r", encoding="utf-8") as f:
            last = int(float((f.read() or "0").strip() or 0))
    except Exception:
        return None
    if not last:
        return None
    now = now if now is not None else time.time()
    left = window - (now - last)
    if left <= 0:
        return None
    return (
        "Vừa đăng nhập %d phút trước — phiên đăng ký của trường chỉ %d phút. "
        "Đăng nhập lại ngay có thể làm mất phiên đang mở (bị đá ra)."
        % (max(0, int((now - last) // 60)), max(1, int(window // 60)))
    )


def _vnu_has_session(profile):
    """Profile đã có cookie đăng nhập chưa (để biết có thể dùng lại session)."""
    for rel in (
        ("Default", "Cookies"),
        ("Default", "Network", "Cookies"),
        ("Default", "Login Data"),
    ):
        path = os.path.join(profile, *rel)
        try:
            if os.path.exists(path) and os.path.getsize(path) > 0:
                return True
        except OSError:
            continue
    return False


def vnu_pace(attempt, rng=None):
    """Số giây chờ trước lần gửi form thứ `attempt` (0 = lần đầu).

    Lần đầu 0.4–1.2 giây ngẫu nhiên (người thật không bấm ngay khi trang vừa
    hiện); các lần sau backoff 3/5/8 giây — không dồn dập gửi lại liên tục.
    """
    if attempt <= 0:
        return round(0.4 + 0.8 * float((rng or random.random)()), 2)
    return float(_VNU_SUBMIT_BACKOFF[min(attempt - 1, len(_VNU_SUBMIT_BACKOFF) - 1)])


def _vnu_clear_session(profile=None):
    """Xoá phiên đã lưu. Trả True khi thư mục profile đã xoá sạch."""
    profile = profile or _vnu_profile_dir()
    if os.path.isdir(profile):
        # terminate() là async: phải ĐỢI browser thoát rồi mới rmtree, nếu không
        # Edge còn giữ Lockfile/Cookies -> xoá một nửa mà vẫn báo thành công.
        killed = _vnu_kill_browser(profile) or []
        for p in killed:
            try:
                p.wait(timeout=3)
            except Exception:
                pass
        for _ in range(8):
            _vnu_clear_attrs(profile)
            shutil.rmtree(profile, ignore_errors=True)
            if not os.path.isdir(profile):
                break
            time.sleep(0.25)
    _vnu_purge_temp_profiles()
    # Trả True khi thư mục profile đã xoá sạch (kể cả trước đó chưa có cookie).
    return not os.path.isdir(profile)


def _vnu_launch_browser(exe, args, log=None, admin=False):
    """Mở trình duyệt ĐÃ CÀI (Edge). `admin` chỉ để log cho biết quyền hiện tại.

    Edge tự xử lý chuyện chạy dưới quyền Admin (nó tự hạ quyền), nên tool chỉ
    cần Popen trực tiếp. Điều kiện thật sự để Edge lên được là **thư mục
    profile phải có ACL kế thừa** - xem `_vnu_profile_dir`.
    """
    if log and admin:
        log("Toolbox dang chay quyen Admin; Edge se tu ha quyen khi mo.")
    return subprocess.Popen(
        [exe] + args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


_VNU_SUBMIT_MAX = 3  # số lần thử gửi form (máy chủ quá tải lúc cao điểm)

# Anti-bot 2026 đọc `navigator.webdriver` (mặc định = true khi mở Edge bằng
# --remote-debugging-port). Xoá khỏi Navigator.prototype TRƯỚC khi trang đăng
# nhập load (inject bằng Page.addScriptToEvaluateOnNewDocument rồi mới navigate).
# Trả undefined (không phải false — false là dấu vết patch).
_VNU_STEALTH_JS = (
    '(function(){try{Object.defineProperty(Navigator.prototype,"webdriver",'
    "{get:undefined,configurable:true});}catch(e){}})()"
)


def vnu_login_action(status, filled_ok, submits, max_submits=_VNU_SUBMIT_MAX):
    """Máy trạng thái đăng nhập -> (hành động, chi tiết).

    'fill'      : trang vừa reload -> điền lại tên truy cập/mật khẩu
    'wait_token': đã điền, đang chờ Turnstile (có thể cần bạn tick 1 lần)
    'submit'    : đủ điền + có token -> gửi form
    'wait'      : trang đang tải / chưa rõ
    'done'      : xong (đã đăng nhập hoặc sai thông tin)
    'give_up'   : đã thử gửi nhiều lần mà máy chủ không nhận
    """
    if status in ("logged_in", "bad_credentials"):
        return "done", ""
    if status == "ready":
        if not filled_ok:
            return "fill", ""
        if submits >= max_submits:
            return "give_up", ""
        return "submit", ""
    if status == "need_captcha":
        if not filled_ok:
            return "fill", ""
        return "wait_token", ""
    if status == "unknown":
        if submits >= max_submits:
            return "give_up", ""
        return "wait", ""
    return "wait", ""


def vnu_auto_login(
    url, user, pw, log=None, headless=False, keep_open=True, timeout=180
):
    """Điền form + đăng nhập vào trang đăng ký học. Trả về dict kết quả.

    KHÔNG đăng ký học phần - người dùng tự tick và bấm "Ghi nhận".
    """

    def _log(msg):
        if log:
            try:
                log(msg)
            except Exception:
                pass

    exe, name = _vnu_browser_path()
    if not exe:
        return {
            "status": "no_browser",
            "detail": "Khong tim thay Microsoft Edge tren may.",
        }
    _log("Dung trinh duyet: %s" % name)

    profile = _vnu_profile_dir()
    port = _vnu_cdp_port(profile)
    # Dọn profile tạm còn sót của các lần chạy trước (không đụng profile cố định)
    _vnu_purge_temp_profiles(keep=profile)
    if _vnu_has_session(profile):
        _log(
            "Đã có phiên đăng nhập lưu sẵn — thử dùng lại, không đăng nhập lại từ đầu."
        )
    _warn_recent = vnu_recent_login_warning(profile)
    if _warn_recent:
        _log("⚠️ %s" % _warn_recent)
    args = [
        "--remote-debugging-port=%d" % port,
        "--user-data-dir=%s" % profile,
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1280,900",
    ]
    if headless:
        args.append("--headless=new")
    # KHÔNG đưa URL vào lenh khoi tao: trang se load TRUOC khi CDP ket noi duoc
    # va inject script an webdriver = vo nghia. Moi trang rong, inject xong moi
    # Page.navigate (xem _VNU_STEALTH_JS).

    proc = None
    try:
        proc = _vnu_launch_browser(exe, args, log=_log, admin=_is_admin())
    except Exception as exc:
        return {"status": "launch_failed", "detail": str(exc)}

    target = None
    deadline = time.time() + 45
    while time.time() < deadline:
        try:
            targets = _vnu_cdp_targets(port)
        except Exception:
            targets = []
        for t in targets:
            if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                target = t
                break
        if target:
            break
        time.sleep(0.5)
    if not target:
        _vnu_kill_browser(profile)
        return {
            "status": "cdp_failed",
            "detail": "Khong ket noi duoc DevTools cua trinh duyet.",
        }

    cdp = None
    try:
        cdp = _VnuCDP(_VnuWS(target["webSocketDebuggerUrl"], expected_port=port))
        try:
            cdp.call("Page.enable", timeout=10)
        except Exception:
            pass
        # An navigator.webdriver TRUOC khi trang dang nhap load (anti-bot doc no)
        try:
            cdp.call(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": _VNU_STEALTH_JS},
                timeout=10,
            )
        except Exception:
            pass
        try:
            cdp.call("Page.navigate", {"url": url}, timeout=30)
        except Exception:
            try:
                cdp.evaluate("location.href = %s" % json.dumps(url), timeout=15)
            except Exception:
                pass
        _log("Đang mở trang đăng nhập...")
        # (1) CHỜ FORM XUẤT HIỆN - giờ cao điểm trang có thể mở rất chậm
        deadline_form = time.time() + 90
        has_form = False
        while time.time() < deadline_form:
            try:
                raw = cdp.evaluate(_vnu_state_script(), timeout=15)
                state = json.loads(raw) if raw else {}
            except Exception:
                time.sleep(0.5)
                continue
            _u0 = str(state.get("url") or "").strip()
            if _u0 and not _vnu_url_allowed(_u0) and not _vnu_url_intermediate(_u0):
                _log(
                    "Trang đăng nhập chuyển hướng ra ngoài vnu.edu.vn — dừng để bảo vệ mật khẩu."
                )
                return {
                    "status": "blocked_domain",
                    "detail": "Trang đăng nhập chuyển hướng ra ngoài vnu.edu.vn — đã dừng để bảo vệ mật khẩu.",
                    "port": port,
                    "profile": profile,
                }
            if vnu_should_reuse_session(state):
                vnu_note_login(profile)
                _log(
                    "Đã có phiên đăng nhập — dùng lại cookie, không nhập lại mật khẩu."
                )
                return {
                    "status": "logged_in",
                    "detail": "Đã đăng nhập sẵn (dùng lại phiên).",
                    "port": port,
                    "profile": profile,
                }
            if state.get("hasLoginForm"):
                has_form = True
                break
            time.sleep(0.5)
        if not has_form:
            _log("Không thấy form đăng nhập trên trang (máy chủ có thể đang quá tải).")
            return {
                "status": "no_form",
                "detail": "Không thấy form đăng nhập.",
                "port": port,
                "profile": profile,
            }

        status, detail = "unknown", ""
        captcha_prompt_at = 0.0
        captcha_focus_done = False
        submits = 0
        filled = False
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                raw = cdp.evaluate(_vnu_state_script(), timeout=20)
                state = json.loads(raw) if raw else {}
            except Exception:
                time.sleep(1)
                continue
            _u1 = str(state.get("url") or "").strip()
            if _u1 and not _vnu_url_allowed(_u1) and not _vnu_url_intermediate(_u1):
                status = "blocked_domain"
            else:
                status, detail = vnu_classify_login_state(state)
            if status == "blocked_domain":
                _log(
                    "Trang đăng nhập chuyển hướng ra ngoài vnu.edu.vn — dừng để bảo vệ mật khẩu."
                )
                return {
                    "status": "blocked_domain",
                    "detail": "Trang đăng nhập chuyển hướng ra ngoài vnu.edu.vn — đã dừng để bảo vệ mật khẩu.",
                    "port": port,
                    "profile": profile,
                }
            action, _msg = vnu_login_action(status, filled, submits)
            if action == "done":
                if status == "bad_credentials":
                    _log("Sai tên truy cập hoặc mật khẩu: %s" % detail)
                    return {
                        "status": "bad_credentials",
                        "detail": detail,
                        "port": port,
                        "profile": profile,
                    }
                _log(
                    "ĐĂNG NHẬP THÀNH CÔNG. Chuyển sang cửa sổ trình duyệt và tự "
                    "đăng ký học phần. Lưu ý: phiên chỉ dành 20 phút, sau khi bấm "
                    '"Ghi nhận" phải chờ 30 phút mới đăng nhập lại được.'
                )
                vnu_note_login(profile)  # để lần sau cảnh báo nếu vừa login lại
                return {
                    "status": "logged_in",
                    "detail": "",
                    "port": port,
                    "profile": profile,
                }
            if action == "give_up":
                _log(
                    "Máy chủ phản hồi lỗi nhiều lần (%d lần thử). Hãy thử lại sau "
                    "khi giờ cao điểm qua." % submits
                )
                return {
                    "status": "server_busy",
                    "detail": detail or "máy chủ quá tải",
                    "port": port,
                    "profile": profile,
                }
            if action == "fill":
                # Trang vừa reload (sai mật khẩu / server lỗi) -> điền lại
                try:
                    raw = cdp.evaluate(vnu_build_login_script(user, pw), timeout=20)
                    info = json.loads(raw) if raw else {}
                except Exception:
                    info = {}
                if info.get("uv") == user and info.get("pv") == pw:
                    filled = True
                else:
                    time.sleep(1)
                continue
            if action == "wait_token":
                if not filled:
                    continue
                now = time.time()
                if now - captcha_prompt_at > 10:
                    captcha_prompt_at = now
                    _log(
                        "Đang chờ captcha (Turnstile). Nếu hiện ô checkbox, hãy "
                        "tick 1 lần trong cửa sổ trình duyệt (tool đã đưa cửa "
                        "sổ lên trước)."
                    )
                    if not captcha_focus_done:
                        # chỉ đưa cửa sổ lên trước 1 lần, tránh giật focus liên tục
                        captcha_focus_done = True
                        try:
                            cdp.call("Page.bringToFront", timeout=5)
                        except Exception:
                            pass
                    try:
                        cdp.evaluate(
                            "(function(){var w=document.querySelector('#cf-turnstile')"
                            "||document.querySelector('[data-sitekey]');"
                            "if(w){w.scrollIntoView({block:'center'});"
                            "w.style.outline='3px solid #4F46E5';"
                            "w.style.outlineOffset='4px';}return 'ok';})()",
                            timeout=10,
                        )
                    except Exception:
                        pass
                time.sleep(1)
                continue
            if action == "submit":
                if submits == 0:
                    _log("Đã có captcha. Gửi đăng nhập...")
                else:
                    _log(
                        "Máy chủ chậm, thử đăng nhập lại lần %d/%d..."
                        % (submits + 1, _VNU_SUBMIT_MAX)
                    )
                try:
                    # Pacing như người thật: lần đầu 0.4-1.2s, lần sau backoff
                    # 3/5/8s — không dồn dập gửi lại (kiểu bot dễ bị chặn).
                    time.sleep(vnu_pace(submits))
                    cdp.evaluate(
                        "(function(){var f=document.querySelector('form');"
                        "if(!f){return 'noform';}"
                        "if(f.requestSubmit){f.requestSubmit();return 'ok';}"
                        "f.submit();return 'ok';})()",
                        timeout=15,
                    )
                except Exception as exc:
                    _log("Lỗi khi gửi form: %s" % exc)
                submits += 1
                filled = False  # trang có thể reload -> phải điền lại nếu cần
                time.sleep(2)
                continue
            # 'wait' -> trang đang tải / chưa rõ
            time.sleep(1)
        _log("Hết thời gian chờ. Trang vẫn chưa đăng nhập được.")
        return {"status": "timeout", "detail": detail, "port": port, "profile": profile}
    except Exception as exc:
        _log("Loi: %s" % exc)
        return {"status": "error", "detail": str(exc), "port": port, "profile": profile}
    finally:
        if cdp is not None:
            try:
                cdp.ws.close()
            except Exception:
                pass
        if not keep_open:
            _vnu_kill_browser(profile)
            _vnu_purge_temp_profiles(keep=profile)
            if proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        else:
            _log("Trinh duyet giu ngang de ban tu dang ky. Dong cua so khi xong.")


_VNU_WEEKDAY_NAMES = {
    2: "Thứ 2",
    3: "Thứ 3",
    4: "Thứ 4",
    5: "Thứ 5",
    6: "Thứ 6",
    7: "Thứ 7",
}


def vnu_format_report(classes):
    """Báo cáo kế hoạch (text thuần): tổng TC + cảnh báo trùng mã HP + trùng lịch."""
    lines = [
        "Đã chọn %d lớp — tổng %g tín chỉ" % (len(classes), vnu_total_credits(classes))
    ]
    dups = vnu_find_duplicate_courses(classes)
    if dups:
        lines.append("")
        lines.append(
            "⚠ TRÙNG MÃ HỌC PHẦN (đăng ký 2 lớp cùng học phần sẽ bị HỦY kết quả):"
        )
        for d in dups:
            lines.append("  • %s → %s" % (d["course"], ", ".join(d["codes"])))
    conflicts = vnu_find_conflicts(classes)
    if conflicts:
        lines.append("")
        lines.append("⚠ TRÙNG LỊCH:")
        for c in conflicts:
            lines.append(
                "  • %s ↔ %s: %s tiết %s"
                % (
                    c["a"],
                    c["b"],
                    _VNU_WEEKDAY_NAMES.get(c["weekday"], "Thứ %s" % c["weekday"]),
                    ",".join(str(p) for p in sorted(c["periods"])),
                )
            )
    if classes:
        lines.append("")
        lines.append("LỚP ĐÃ CHỌN")
        for r in classes:
            lines.append(
                "  %-14s %-10s %-30s %3gTC  %-16s %s"
                % (
                    r.get("code", ""),
                    r.get("course", ""),
                    (r.get("name") or "")[:30],
                    r.get("credits") or 0,
                    r.get("schedule_raw", ""),
                    r.get("room", ""),
                )
            )
    return "\n".join(lines)


def vnu_format_week_grid(classes):
    """Lưới lịch tuần dạng text: cột = thứ 2..7, hàng = tiết 1..12."""
    grid = vnu_weekly_grid(classes)
    days = [2, 3, 4, 5, 6, 7]
    out = ["Tiết  " + "".join(_VNU_WEEKDAY_NAMES[d].ljust(24) for d in days)]
    for p in range(1, 13):
        row = "%-6s" % p
        for d in days:
            codes = ",".join(c.get("code", "") for c in grid.get((d, p), []))
            row += codes[:23].ljust(24)
        out.append(row.rstrip())
    return "\n".join(out)


def _is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


# ── Bridge JSON-line cho frontend Rust ─────────────────────────────────────
def _bridge_emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _bridge_emit_for(req_id):
    """Bọc emit để mọi event mang đúng id request (chống response cũ lọt sang lệnh mới)."""

    def emit(obj):
        if req_id is not None and isinstance(obj, dict) and "id" not in obj:
            obj = dict(obj)
            obj["id"] = req_id
        _bridge_emit(obj)

    return emit


def _system32_exe(*parts):
    """Đường dẫn exe hệ thống trong %SystemRoot%\\System32 (tránh PATH hijack)."""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    cand = os.path.join(root, "System32", *parts)
    if not os.path.isfile(cand):
        raise RuntimeError("Không tìm thấy %s trong System32" % parts[-1])
    return cand


_PS_EXE = _system32_exe("WindowsPowerShell", "v1.0", "powershell.exe")


def _path_is_reparse(path):
    try:
        fn = ctypes.windll.kernel32.GetFileAttributesW
        fn.restype = ctypes.c_uint32
        fn.argtypes = [ctypes.c_wchar_p]
        attrs = fn(str(path))
        return attrs != 0xFFFFFFFF and bool(attrs & 0x400)
    except Exception:
        return True


def _assert_no_reparse(path):
    """Fail-closed nếu bất kỳ thành phần tồn tại nào của path là reparse point."""
    p = os.path.abspath(str(path))
    drive, rest = os.path.splitdrive(p)
    cur = drive + os.sep
    for part in rest.strip("\\/").split("\\"):
        if not part:
            continue
        cur = os.path.join(cur, part)
        if os.path.lexists(cur) and _path_is_reparse(cur):
            raise RuntimeError(
                "Đường dẫn chứa reparse point/journal không an toàn: %s" % cur
            )


_SYS_TOOLS = {
    "cscript",
    "cscript.exe",
    "reg",
    "reg.exe",
    "tasklist",
    "tasklist.exe",
    "msconfig",
    "msconfig.exe",
    "dism",
    "dism.exe",
    "cleanmgr",
    "cleanmgr.exe",
    "cmd",
    "cmd.exe",
    "mountvol",
    "mountvol.exe",
    "net",
    "net.exe",
    "taskkill",
    "taskkill.exe",
    "w32tm",
    "w32tm.exe",
    "schtasks",
    "schtasks.exe",
    "sc",
    "sc.exe",
    "netsh",
    "netsh.exe",
    "fsutil",
    "fsutil.exe",
    "bcdedit",
    "bcdedit.exe",
    "robocopy",
    "robocopy.exe",
    "takeown",
    "takeown.exe",
    "powercfg",
    "powercfg.exe",
    "msiexec",
    "msiexec.exe",
    "icacls",
    "icacls.exe",
    "chkdsk",
    "chkdsk.exe",
    "sfc",
    "sfc.exe",
}


def _resolve_argv(argv):
    """Thay t?n tool h? th?ng b?ng ???ng d?n System32 fail-closed (kh?ng tin PATH)."""
    if not argv:
        return argv
    first = str(argv[0])
    low = os.path.basename(first).lower()
    if low in ("powershell", "powershell.exe"):
        exe = _system32_exe("WindowsPowerShell", "v1.0", "powershell.exe")
    elif low in _SYS_TOOLS:
        exe = _system32_exe(low if low.endswith(".exe") else low + ".exe")
    else:
        return argv
    if os.path.abspath(first).lower() == os.path.abspath(exe).lower():
        return argv
    return [exe] + list(argv[1:])


def _bridge_no_window():
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


MAS_SCRIPT_URL = "https://get.activated.win"
# Script MAS hiện tại (wrapper PowerShell tải MAS_AIO.cmd từ commit ghim của massgravel).
# Script đổi bản -> hash lệch -> fail-closed, chỉ chạy script đã xác minh SHA-256.
MAS_SCRIPT_SHA256 = "30ff8608863bd4d1a3bd2f5907ac1cfd9e88a89ba3ff4847fd6e6951f9cab7b7"
# Base64 trong command line PowerShell: ~24KB script -> ~32K ký tự (giới hạn CreateProcess).
MAS_SCRIPT_MAX_BYTES = 24000


def _verify_mas_script(data):
    got = hashlib.sha256(data or b"").hexdigest().lower()
    return got == MAS_SCRIPT_SHA256.lower(), got


def _bridge_mas(kind, emit):
    sw = {"win": "/HWID", "office": "/Ohook", "both": "/HWID /Ohook"}.get(kind)
    if not sw:
        emit({"event": "done", "ok": False, "error": "kind không hợp lệ"})
        return
    if kind in ("office", "both") and not any(os.path.exists(p) for p in OFFICE_PATHS):
        emit(
            {"event": "line", "text": "Chưa cài Office — hãy tải và cài Office trước."}
        )
        emit({"event": "done", "ok": False, "error": "Office chưa được cài"})
        return
    try:
        req = urllib.request.Request(
            MAS_SCRIPT_URL,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with _open_url(req, timeout=30) as resp:
            data = resp.read(MAS_SCRIPT_MAX_BYTES + 1)
        if len(data) > MAS_SCRIPT_MAX_BYTES:
            raise RuntimeError("Script MAS vượt quá kích thước cho phép.")
        ok, got = _verify_mas_script(data)
        if not ok:
            raise RuntimeError(
                "Script MAS đã thay đổi (SHA-256 %s không khớp bản ghim). "
                "Cập nhật Toolbox để dùng bản mới." % got[:12]
            )
    except Exception as exc:
        emit({"event": "line", "text": "✕ " + str(exc)})
        emit({"event": "done", "ok": False, "error": str(exc)})
        return
    try:
        emit(
            {
                "event": "line",
                "text": "Đã xác minh SHA-256 script MAS — chạy powershell %s" % sw,
            }
        )
        # Không ghi ra file tạm rồi mở lại theo path (tránh TOCTOU): truyền nội dung
        # đã verify qua base64 trong command line tới PowerShell System32.
        enc = base64.b64encode(data).decode("ascii")
        ps_cmd = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
            "$s=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('%s')); "
            "& ([ScriptBlock]::Create($s)) %s" % (enc, sw)
        )
        p = subprocess.run(
            [
                _system32_exe("WindowsPowerShell", "v1.0", "powershell.exe"),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_cmd,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            creationflags=_bridge_no_window(),
        )
        for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines():
            if ln.strip():
                emit({"event": "line", "text": ln.strip()[:240]})
        if p.returncode == 0:
            emit({"event": "done", "ok": True})
        else:
            emit({"event": "done", "ok": False, "error": "mã thoát %s" % p.returncode})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_office_download(kind, emit):
    src = OFFICE_SOURCES.get(kind)
    if not src:
        emit({"event": "done", "ok": False, "error": "kind Office không hợp lệ"})
        return
    dest = os.path.join(os.path.expanduser("~"), "Desktop", src["file"])
    st = {"dl": 0, "last": -1}

    def on_chunk(n, total):
        st["dl"] += n
        if total:
            pct = min(st["dl"] * 100 // total, 99)
            if pct != st["last"]:
                st["last"] = pct
                emit({"event": "progress", "pct": float(pct)})

    emit({"event": "line", "text": "Đang tải %s về Desktop…" % src["name"]})
    try:
        _fetch_to_file(src["url"], None, dest, on_chunk)
        emit({"event": "progress", "pct": 100.0})
        emit({"event": "line", "text": "Đã tải xong: " + dest})
        emit({"event": "done", "ok": True, "path": dest})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


class _BridgeAppAdapter:
    """Adapter để tái dùng các hàm vốn nhận App (log/progress) từ bridge."""

    def __init__(self, emit):
        self._emit = emit

    def _log_to_dl_console(self, text, tag="n"):
        self._emit({"event": "line", "text": str(text).rstrip()})


def _kill_process_tree(proc):
    """Kill cả cây tiến trình (yt-dlp + ffmpeg/aria2c, installer + con) trên Windows."""
    if proc is None:
        return
    pid = getattr(proc, "pid", None)
    try:
        killed = False
        if os.name == "nt" and pid:
            r = subprocess.run(
                [_system32_exe("taskkill.exe"), "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                creationflags=_bridge_no_window(),
            )
            killed = r.returncode == 0
        if not killed:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def _bridge_download(a, emit):
    paths = get_toolbox_paths()
    url = str(a.get("url", "")).strip()
    if not url:
        emit({"event": "done", "ok": False, "error": "Thiếu URL"})
        return
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    mode = str(a.get("mode", "1"))
    fmt = a.get("fmt") or DEFAULT_DL_AUDIO
    # Chuẩn hoá nhãn audio (chấp nhận cả '-'/'—' từ queue cũ) về đúng
    # DL_AUDIO_FORMATS — hợp đồng duy nhất với build_download_cmd.
    fmt = _DL_AUDIO_FORMAT_BY_KEY.get(str(fmt).replace("—", "-"), DEFAULT_DL_AUDIO)
    qual = a.get("qual") or DL_VIDEO_QUALITIES[0]
    adapter = _BridgeAppAdapter(emit)
    low = url.lower()
    try:
        os.makedirs(paths["output"], exist_ok=True)
        # Preflight giống bản gốc: yt-dlp (thiếu/hỏng → tải + verify SHA-256,
        # có rồi → -U), Deno cho YouTube, FFmpeg (ETag/lazy), cảnh báo Aria2c.
        adapter._log_to_dl_console("Đang kiểm tra hệ thống...", "cyber")
        if ensure_ytdlp(paths, log=adapter._log_to_dl_console) == "failed":
            emit(
                {
                    "event": "done",
                    "ok": False,
                    "error": "Không cài/cập nhật được yt-dlp",
                }
            )
            return
        if ("youtube.com" in low or "youtu.be" in low) and not deno_version(paths):
            adapter._log_to_dl_console(
                "YouTube cần Deno (JS runtime). Đang cài lần đầu...", "warn"
            )
            ensure_deno(paths, log=adapter._log_to_dl_console)
        aria2_ok = verify_aria2_file(paths)
        if not aria2_ok:
            adapter._log_to_dl_console(
                "Aria2c thiếu hoặc checksum lệch — kiểm tra/cài lại bản chính thức...",
                "warn",
            )
            ensure_aria2(paths, log=adapter._log_to_dl_console)
            aria2_ok = verify_aria2_file(paths)
            if not aria2_ok:
                adapter._log_to_dl_console(
                    "Không có Aria2c hợp lệ — dùng bộ tải thường.", "warn"
                )
        else:
            adapter._log_to_dl_console("✓ Aria2c SHA-256 khớp.", "ok")
        folder = os.path.join(paths["output"], get_platform_folder(url))
        os.makedirs(folder, exist_ok=True)
        try:
            free_b = shutil.disk_usage(folder).free
            adapter._log_to_dl_console(
                "Dung lượng trống: %.1f GB." % (free_b / (1024.0**3)), "n"
            )
            if free_b < 300 * 1024 * 1024:
                emit(
                    {
                        "event": "done",
                        "ok": False,
                        "error": "Ổ đĩa còn quá ít dung lượng (%.0f MB trống)"
                        % (free_b / (1024.0 * 1024.0)),
                    }
                )
                return
        except Exception:
            pass
        adapter._log_to_dl_console("Kiểm tra bộ giải mã FFmpeg...", "n")
        has_ffmpeg = download_ffmpeg_auto_redirect(adapter, paths)
        playlist = bool(a.get("playlist"))
        want_cookies = bool(a.get("cookies"))
        sponsor = bool(a.get("sponsorblock"))
        subs_chapters = bool(a.get("subs_chapters"))
        want_pot = bool(a.get("pot"))
        extra = []
        if os.path.exists(paths.get("deno", "")):
            extra += ["--js-runtimes", "deno:" + paths["deno"]]
        if "tiktok.com" in low or want_cookies:
            _apply_tiktok_cookie_redirect(adapter, extra)
        if playlist:
            adapter._log_to_dl_console("📃 Chế độ tải cả playlist đang bật.", "n")
        if sponsor:
            extra += [
                "--sponsorblock-remove",
                "sponsor,selfpromo,interaction",
                "--embed-chapters",
            ]
        sub_langs = str(a.get("sub_langs") or "vi.*,en.*").strip() or "vi.*,en.*"
        if not re.match(r"^[A-Za-z0-9.*,_\-]+$", sub_langs):
            adapter._log_to_dl_console(
                "⚠ Ngôn ngữ phụ đề không hợp lệ — dùng mặc định vi.*,en.*.", "warn"
            )
            sub_langs = "vi.*,en.*"
        if subs_chapters:
            if not sponsor:
                extra += ["--embed-chapters"]
            if mode == "2":
                extra += [
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-langs",
                    sub_langs,
                    "--convert-subs",
                    "srt",
                    "--embed-subs",
                ]
            adapter._log_to_dl_console(
                "📝 Đã bật phụ đề (%s) + chapters cho video." % sub_langs
                if mode == "2"
                else "📝 Đã bật chapters.",
                "n",
            )
        if want_pot and _is_admin():
            adapter._log_to_dl_console(
                "? PO Token: b? qua plugin trong th? m?c ng??i d?ng khi ch?y Admin.",
                "warn",
            )
            want_pot = False
        if want_pot:
            plugin_dir = os.path.join(
                paths.get("base_dir", ""), "important_library", "yt-dlp-plugins"
            )
            if os.path.isdir(plugin_dir) and os.listdir(plugin_dir):
                extra += ["--plugin-dirs", plugin_dir]
                extra += ["--extractor-args", "youtube:fetch_pot=always"]
                adapter._log_to_dl_console(
                    "🔑 PO Token: dùng plugin trong important_library/yt-dlp-plugins.",
                    "n",
                )
            else:
                adapter._log_to_dl_console(
                    "⚠ PO Token bật nhưng chưa có plugin trong important_library/yt-dlp-plugins — bỏ qua.",
                    "warn",
                )
        template = (
            "%(playlist_index)02d - %(title)s.%(ext)s"
            if playlist
            else "%(title)s.%(ext)s"
        )
        cmdline = build_download_cmd(
            paths,
            url,
            os.path.join(folder, template),
            mode,
            fmt,
            qual,
            has_ffmpeg,
            aria2c_exists=aria2_ok,
            format_id=(a.get("format_id") if mode == "2" else None),
            extra_args=extra,
            no_playlist=not playlist,
        )
        emit({"event": "line", "text": "Nguồn: " + url})
        out_file = ""
        p = None
        try:
            p = subprocess.Popen(
                cmdline,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=_ytdlp_env(),
                creationflags=_bridge_no_window(),
            )
            for raw in p.stdout:
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("TB|"):
                    pct, speed, eta = parse_tb_progress_line(line)
                    emit(
                        {
                            "event": "progress",
                            "pct": pct,
                            "speed": speed,
                            "eta": eta,
                        }
                    )
                elif line.startswith("TOOLBOX_FILE:"):
                    out_file = line.split(":", 1)[1].strip()
                else:
                    emit({"event": "line", "text": line[:300]})
            rc = p.wait()
        finally:
            # Lỗi giữa chừng (emit/huỷ/exception) → kill cả cây, không để yt-dlp/ffmpeg mồ côi.
            if p is not None and getattr(p, "poll", lambda: 0)() is None:
                _kill_process_tree(p)
        if rc == 0:
            emit({"event": "progress", "pct": 100.0})
            emit({"event": "line", "text": "Hoàn tất: " + (out_file or folder)})
            emit({"event": "done", "ok": True, "file": out_file, "folder": folder})
        else:
            emit({"event": "done", "ok": False, "error": "yt-dlp mã thoát %s" % rc})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_app_download(a, emit):
    keys = a.get("keys") or []
    apps = [x for x in APP_SOURCES if x["key"] in keys]
    if not apps:
        emit({"event": "done", "ok": False, "error": "Chưa chọn app nào"})
        return
    dest = apps_download_dir()

    def on_log(text, tag="n"):
        emit({"event": "line", "text": str(text)})

    def on_prog(pct, msg=""):
        emit({"event": "progress", "pct": float(pct), "label": str(msg or "")})

    try:
        # Phase A — tải tuần tự (lỗi 1 app không dừng app khác).
        res = download_apps(apps, dest, progress_cb=on_prog, log_cb=on_log)
        # Phase B — mở/cài lần lượt giống _run_app_batch_impl bản gốc.
        names = {x["key"]: x["name"] for x in APP_SOURCES}
        # Duyệt bản sao: nhánh chữ ký không hợp lệ có thể xoá key khỏi res["ok"].
        for key in list(res["ok"]):
            app = next(x for x in APP_SOURCES if x["key"] == key)
            path = res["paths"][key]
            if app.get("zip"):
                # Portable (EVKey): giải nén vào thư mục tạm, verify chữ ký TRƯỚC
                # khi đưa vào thư mục chính thức và mở (không extract thẳng file lạ).
                tmpdir = ""
                try:
                    _assert_no_reparse(dest)
                    xdir = os.path.join(dest, app["key"])
                    _assert_no_reparse(xdir)
                    tmpdir = tempfile.mkdtemp(prefix=app["key"] + "_", dir=dest)
                    _assert_no_reparse(tmpdir)
                    with zipfile.ZipFile(path) as zf:
                        infos = zf.infolist()
                        if len(infos) > 200:
                            raise RuntimeError("Gói portable có quá nhiều file.")
                        if (
                            sum(i.file_size for i in infos if not i.is_dir())
                            > 200 * 1024 * 1024
                        ):
                            raise RuntimeError(
                                "Gói portable giải nén quá lớn (>200MB)."
                            )
                        for info in infos:
                            rel = _safe_rel_path(info.filename)
                            if not rel:
                                raise RuntimeError(
                                    "Gói portable chứa đường dẫn không an toàn: %s"
                                    % info.filename
                                )
                            dest_i = os.path.join(tmpdir, *rel.split("/"))
                            if info.is_dir():
                                os.makedirs(dest_i, exist_ok=True)
                                _assert_no_reparse(dest_i)
                            else:
                                os.makedirs(os.path.dirname(dest_i), exist_ok=True)
                                _assert_no_reparse(dest_i)
                                with open(dest_i, "wb") as out_f:
                                    out_f.write(zf.read(info))
                    rel_run = app["run"].replace("/", os.sep)
                    target_tmp = os.path.join(tmpdir, rel_run)
                    sig = authenticode_status(target_tmp)
                    if sig != "Valid":
                        on_log(
                            "❌ %s — chữ ký số bản portable không hợp lệ (%s) — không mở."
                            % (app["name"], sig),
                            "danger",
                        )
                        res["failed"].append(
                            (app["key"], "chữ ký số không hợp lệ (%s)" % sig)
                        )
                        if app["key"] in res["ok"]:
                            res["ok"].remove(app["key"])
                        continue
                    # Đổi tên bản cũ sang tên tạm rồi mới thay bản mới; nếu replace
                    # lỗi thì khôi phục bản cũ (không xoá dở dang bản portable cũ).
                    old_dir = ""
                    _assert_no_reparse(xdir)
                    if os.path.isdir(xdir):
                        old_dir = xdir + ".old-" + os.urandom(3).hex()
                        os.replace(xdir, old_dir)
                    try:
                        os.replace(tmpdir, xdir)
                    except Exception:
                        if (
                            old_dir
                            and os.path.isdir(old_dir)
                            and not os.path.exists(xdir)
                        ):
                            os.replace(old_dir, xdir)
                        raise
                    tmpdir = ""
                    if old_dir:
                        shutil.rmtree(old_dir, ignore_errors=True)
                    target = os.path.join(xdir, rel_run)
                    on_log(
                        "• %s là bản portable — giải nén và mở trực tiếp (không có wizard)."
                        % app["name"],
                        "n",
                    )
                    os.startfile(target)
                    on_log("✓ Đã mở %s." % app["name"], "ok")
                except Exception as exc:
                    on_log(
                        "❌ %s - không mở được bản portable: %s" % (app["name"], exc),
                        "danger",
                    )
                    res["failed"].append((app["key"], str(exc)))
                    if app["key"] in res["ok"]:
                        res["ok"].remove(app["key"])
                finally:
                    if tmpdir and os.path.isdir(tmpdir):
                        shutil.rmtree(tmpdir, ignore_errors=True)
                continue
            on_log(
                "▶ Mở cài đặt %s — bấm Next trong cửa sổ vừa hiện." % app["name"],
                "cyber",
            )
            try:
                sig = authenticode_status(path)
                if sig != "Valid":
                    on_log(
                        "❌ %s — chữ ký số bộ cài không hợp lệ (%s) — không chạy."
                        % (app["name"], sig),
                        "danger",
                    )
                    res["failed"].append(
                        (app["key"], "chữ ký số không hợp lệ (%s)" % sig)
                    )
                    if app["key"] in res["ok"]:
                        res["ok"].remove(app["key"])
                    continue
                cmd = (
                    [_system32_exe("msiexec.exe"), "/i", path]
                    if path.lower().endswith(".msi")
                    else [path]
                )
                # Không cho installer thừa hưởng pipe stdout/stderr của bridge:
                # nếu installer treo, bridge vẫn không bị giữ pipe và dễ dọn hơn.
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                try:
                    proc.wait(timeout=900)
                except subprocess.TimeoutExpired:
                    _kill_process_tree(proc)
                    raise TimeoutError(
                        "Bộ cài %s chạy quá 900 giây — đã dừng để không treo ứng dụng."
                        % app["name"]
                    )
                rc_inst = getattr(proc, "returncode", 0)
                if rc_inst not in (0, 3010, 1641):
                    raise RuntimeError(
                        "Bộ cài %s thoát mã %s (có thể người dùng huỷ hoặc lỗi)."
                        % (app["name"], rc_inst)
                    )
                on_log("✓ Đã dùng trình cài %s — sang app kế." % app["name"], "ok")
            except Exception as exc:
                on_log(
                    "❌ %s - không mở được bản cài: %s" % (app["name"], exc), "danger"
                )
                res["failed"].append((app["key"], str(exc)))
                if app["key"] in res["ok"]:
                    res["ok"].remove(app["key"])
        failed = res.get("failed") or []
        for key, reason in failed:
            on_log("❌ %s - %s" % (names.get(key, key), reason), "danger")
        emit({"event": "line", "text": "File cài nằm ở: %s" % dest})
        emit(
            {
                "event": "done",
                "ok": not failed,
                "ok_count": len(res.get("ok") or []),
                "failed_count": len(failed),
                "error": ("; ".join(str(x[1]) for x in failed[:3]) if failed else ""),
            }
        )
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_vnu_login(a, emit):
    url = str(a.get("url") or "https://dangkyhoc.vnu.edu.vn/dang-nhap").strip()
    user = str(a.get("user", "")).strip()
    pw = str(a.get("pw", ""))
    if not _vnu_url_allowed(url):
        emit(
            {
                "event": "done",
                "ok": False,
                "error": "URL đăng nhập phải là HTTPS thuộc vnu.edu.vn (http/https hợp lệ)",
            }
        )
        return
    if not user or not pw:
        emit({"event": "done", "ok": False, "error": "Thiếu tài khoản hoặc mật khẩu"})
        return

    def log(text):
        emit({"event": "line", "text": str(text)})

    try:
        res = vnu_auto_login(
            url, user, pw, log=log, headless=False, keep_open=True, timeout=180
        )
        status = (res or {}).get("status", "error")
        ok = status == "logged_in"
        emit(
            {
                "event": "done",
                "ok": ok,
                "status": status,
                "error": "" if ok else str((res or {}).get("detail") or status),
            }
        )
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _read_text_auto(path):
    """Doc file text nhan UTF-8/UTF-16/UTF-32 co BOM."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xff\xfe\x00\x00"):
        return raw[4:].decode("utf-32-le", "replace")
    if raw.startswith(b"\x00\x00\xfe\xff"):
        return raw[4:].decode("utf-32-be", "replace")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "replace")
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8", "replace")


def _bridge_vnu_import(a, emit):
    path = a.get("path") or ""
    if not path or not os.path.exists(path):
        emit({"event": "done", "ok": False, "error": "Không tìm thấy file HTML"})
        return
    try:
        if os.path.getsize(path) > 10 * 1024 * 1024:
            emit(
                {
                    "event": "done",
                    "ok": False,
                    "error": "File HTML quá lớn (>10 MB) — hãy lưu lại trang hoặc dùng file nhỏ hơn.",
                }
            )
            return
        html = _read_text_auto(path)
        records, warnings = vnu_parse_class_table(html)
        if len(records) > 5000:
            warnings.append("File có hơn 5000 lớp — chỉ đọc 5000 lớp đầu.")
            records = records[:5000]
        for w in warnings:
            emit({"event": "line", "text": str(w)})
        if not records:
            emit(
                {
                    "event": "done",
                    "ok": False,
                    "error": "Không đọc được lớp nào từ file này. "
                    'Mở trang "Chọn môn học toàn trường", Ctrl+S lưu HTML rồi thử lại.',
                }
            )
            return
        report = vnu_format_report(records) + "\n\n" + vnu_format_week_grid(records)
        emit({"event": "report", "text": report, "count": len(records)})
        emit(
            {
                "event": "line",
                "text": "Đã đọc %d lớp từ %s" % (len(records), os.path.basename(path)),
            }
        )
        emit({"event": "done", "ok": True})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_efi(emit, hide):
    try:
        ok, items = list_efi_partitions()
        if not ok:
            emit(
                {
                    "event": "done",
                    "ok": False,
                    "error": "Không quét được phân vùng (PowerShell lỗi)",
                }
            )
            return
        if not items:
            emit(
                {
                    "event": "line",
                    "text": "Không có phân vùng EFI/Recovery nào đang gắn ổ đĩa.",
                }
            )
            emit({"event": "done", "ok": True})
            return
        for i, it in enumerate(items, 1):
            emit(
                {
                    "event": "line",
                    "text": "[%d] ổ %s: (%s - %s, %s)"
                    % (i, it["letter"], it["type"], it["disk"], it["part"]),
                }
            )
        if not hide:
            emit({"event": "done", "ok": True, "count": len(items)})
            return
        n_ok, n_fail = hide_partitions(
            items, log=lambda text, tag="n": emit({"event": "line", "text": str(text)})
        )
        emit({"event": "line", "text": "Đã ẩn %d/%d ổ." % (n_ok, len(items))})
        emit({"event": "done", "ok": n_fail == 0, "hidden": n_ok, "failed": n_fail})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_wu_clean(emit):
    try:
        ok, msg = clean_update_cache(
            log=lambda text, tag="n": emit({"event": "line", "text": str(text)})
        )
        emit({"event": "done", "ok": bool(ok), "error": "" if ok else str(msg)})
    except Exception as exc:
        emit({"event": "done", "ok": False, "error": str(exc)})


def _parse_version(v):
    parts = []
    for tok in str(v or "").strip().lstrip("vV").split("."):
        try:
            parts.append(int("".join(ch for ch in tok if ch.isdigit()) or "0"))
        except Exception:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


DEFAULT_UPDATE_URL = (
    "https://api.github.com/repos/venhladamz-star/toobox/releases/latest"
)


def _validate_remote_url(url, label="URL cập nhật"):
    """Bắt buộc HTTPS cho URL cập nhật; chỉ nới HTTP cho loopback khi test/dev."""
    u = str(url or "").strip()
    try:
        p = urllib.parse.urlparse(u)
        host = (p.hostname or "").lower()
    except Exception:
        raise RuntimeError("%s không hợp lệ." % label)
    if p.scheme == "https" and p.netloc:
        return u
    if p.scheme == "http" and host in ("127.0.0.1", "localhost", "::1"):
        return u
    raise RuntimeError(
        "%s phải là HTTPS (chỉ cho phép HTTP localhost khi test/dev)." % label
    )


def _normalize_update_url(url):
    """Chấp nhận URL trang repo GitHub -> API release mới nhất; bắt buộc HTTPS."""
    url = str(url or "").strip()
    m = re.match(
        r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s]+?)(?:\.git)?/?$",
        url,
        re.I,
    )
    if m:
        return "https://api.github.com/repos/%s/%s/releases/latest" % (
            m.group(1),
            m.group(2),
        )
    return _validate_remote_url(url, "URL cập nhật")


# build_bundle.py thay True -> False khi nhúng backend vào Toolbox.exe (release).
# Nhờ vậy bản release không thể bị override URL/signer dù đặt biến môi trường.
DEV_UPDATE_OVERRIDE = True


def _dev_flags_allowed():
    """True chỉ khi backend chạy từ source dev (không phải bundle/portable release)."""
    if not DEV_UPDATE_OVERRIDE:
        return False
    if os.path.isfile(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "RELEASE_BUILD")
    ):
        return False
    return True


def _update_override_allowed():
    """Chỉ test/dev (chạy từ source) + env mới được ghi đè URL/signer."""
    return _dev_flags_allowed() and (
        os.environ.get("TOOLBOX_ALLOW_UPDATE_OVERRIDE") == "1"
    )


def _update_manifest_url(a=None):
    url = ""
    # Release: không đọc env/tham số/update_url.txt trong vùng người dùng ghi được
    # (tránh kẻ khác trỏ manifest cập nhật sang nguồn giả). Chỉ test/dev mới override.
    if _update_override_allowed():
        url = str(os.environ.get("TOOLBOX_UPDATE_URL", "") or "").strip()
        if not url and a:
            url = str(a.get("url") or "").strip()
        if not url:
            cfg = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "update_url.txt"
            )
            try:
                with open(cfg, "r", encoding="utf-8-sig") as f:
                    url = f.read().strip()
            except Exception:
                url = ""
    if not url:
        url = DEFAULT_UPDATE_URL
    return _normalize_update_url(url)


DEFAULT_UPDATE_SIGNER = "42B64D779D31232B98CC942FC2A11927FF5833AB"


def _update_signer():
    """Thumbprint chứng thư được phép ký bản cập nhật (release: hằng ghim)."""
    thumb = ""
    if _update_override_allowed():
        thumb = str(os.environ.get("TOOLBOX_UPDATE_SIGNER", "") or "").strip()
        if not thumb:
            cfg = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "update_signer.txt"
            )
            try:
                with open(cfg, "r", encoding="utf-8-sig") as f:
                    thumb = f.read().strip()
            except Exception:
                thumb = ""
    return (thumb or DEFAULT_UPDATE_SIGNER).upper()


def update_signature_info(path, runner=None):
    """Đọc Authenticode: {'status', 'thumbprint', 'subject', 'signed'}."""
    runner = runner or run_cmd
    quoted = str(path).replace("'", "''")
    ps = (
        "$s = Get-AuthenticodeSignature -LiteralPath '%s'; "
        "Write-Output ('{0}|{1}|{2}' -f $s.Status, $s.SignerCertificate.Thumbprint, $s.SignerCertificate.Subject)"
        % quoted
    )
    rc, out = runner(
        [
            _system32_exe("WindowsPowerShell", "v1.0", "powershell.exe"),
            "-NoProfile",
            "-Command",
            ps,
        ],
        timeout=30,
    )
    line = ""
    for raw in (out or "").strip().splitlines():
        if raw.strip():
            line = raw.strip()
    if rc != 0 or not line:
        return {"status": "Unknown", "thumbprint": "", "subject": "", "signed": False}
    parts = line.split("|", 2)
    status = parts[0].strip() if len(parts) > 0 else "Unknown"
    thumb = (parts[1].strip() if len(parts) > 1 else "").upper()
    subject = parts[2].strip() if len(parts) > 2 else ""
    if thumb in ("", "NONE"):
        thumb = ""
    signed = status not in ("NotSigned", "Unknown", "") and bool(thumb)
    return {"status": status, "thumbprint": thumb, "subject": subject, "signed": signed}


def verify_update_signature(path, expected=None, runner=None):
    """(ok, info|thông báo lỗi): chữ ký hợp lệ về mật mã + khớp publisher đã ghim.

    Chấp nhận Valid, hoặc UnknownError/NotTrusted (cert self-signed chưa cài
    root tin cậy) MIỄN LÀ thumbprint chứng thư khớp publisher đã ghim.
    """
    info = update_signature_info(path, runner)
    if not info.get("signed"):
        return False, "Bản cập nhật không có chữ ký Authenticode hợp lệ."
    if info.get("status") not in ("Valid", "UnknownError", "NotTrusted"):
        return False, "Chữ ký Authenticode không hợp lệ (%s)." % info.get("status")
    want = str(expected or _update_signer() or "").strip().upper()
    if want and str(info.get("thumbprint", "")).upper() != want:
        return (
            False,
            "Chứng thư ký không khớp publisher đã ghim (%s)."
            % str(info.get("thumbprint", ""))[:12],
        )
    return True, info


def verify_package_signature(checksums_bytes, sig_b64, cert_der, expected=None):
    """Xác minh chữ ký RSA-SHA256 của checksums.sha256 bằng cert trong gói.

    Trả (ok, thumbprint). Cert phải khớp thumbprint publisher đã ghim
    (`_update_signer()`); nhờ vậy kẻ chiếm repo không thể thay backend Python
    dù vẫn giữ được Toolbox.exe đã ký.
    """
    try:
        sig = base64.b64decode(str(sig_b64 or "").strip(), validate=True)
        if not sig or not cert_der:
            return False, ""
        with tempfile.TemporaryDirectory(prefix="tb_sig_") as td:
            p_data = os.path.join(td, "checksums.sha256")
            p_sig = os.path.join(td, "sig.b64")
            p_cert = os.path.join(td, "signer.cer")
            with open(p_data, "wb") as f:
                f.write(checksums_bytes)
            with open(p_sig, "w", encoding="ascii") as f:
                f.write(str(sig_b64).strip())
            with open(p_cert, "wb") as f:
                f.write(cert_der)
            ps = (
                "$ErrorActionPreference='Stop'; "
                "$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2('%s'); "
                "$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($cert); "
                "$data = [IO.File]::ReadAllBytes('%s'); "
                "$sig = [Convert]::FromBase64String((Get-Content -Raw '%s')); "
                "$ok = $rsa.VerifyData($data, $sig, "
                "[System.Security.Cryptography.HashAlgorithmName]::SHA256, "
                "[System.Security.Cryptography.RSASignaturePadding]::Pkcs1); "
                "Write-Output ($cert.Thumbprint + '|' + $ok)"
                % (
                    p_cert.replace("'", "''"),
                    p_data.replace("'", "''"),
                    p_sig.replace("'", "''"),
                )
            )
            rc, out, _err = _run_cmd(
                [
                    _system32_exe("WindowsPowerShell", "v1.0", "powershell.exe"),
                    "-NoProfile",
                    "-Command",
                    ps,
                ],
                timeout=30,
            )
            if rc != 0:
                return False, ""
            line = ""
            for raw in (out or "").splitlines():
                if "|" in raw:
                    line = raw.strip()
            if "|" not in line:
                return False, ""
            thumb, ok_s = line.rsplit("|", 1)
            thumb = thumb.strip().upper()
            want = str(expected or _update_signer() or "").strip().upper()
            ok = ok_s.strip().lower() == "true" and bool(want) and thumb == want
            return ok, thumb
    except Exception:
        return False, ""


def _update_from_github_release(data):
    """Bóc {latest, url, sha256, notes, [package_url, package_sha256]} từ GitHub API."""
    latest = str(data.get("tag_name") or "").strip().lstrip("vV")
    notes = str(data.get("body") or data.get("name") or "").strip()
    assets = [x for x in (data.get("assets") or []) if isinstance(x, dict)]
    exe = None
    pkg = None
    for asset in assets:
        name = str(asset.get("name") or "").lower()
        digest = str(asset.get("digest") or "").strip().lower()
        sha = digest.split(":", 1)[1].strip() if digest.startswith("sha256:") else ""
        url = str(asset.get("browser_download_url") or "").strip()
        if name == "toolbox-update.zip":
            pkg = (url, sha)
        elif name == "toolbox.exe":
            exe = (url, sha)
    if exe is None:
        for asset in assets:
            name = str(asset.get("name") or "").lower()
            if name.endswith(".exe"):
                digest = str(asset.get("digest") or "").strip().lower()
                exe = (
                    str(asset.get("browser_download_url") or "").strip(),
                    digest.split(":", 1)[1].strip()
                    if digest.startswith("sha256:")
                    else "",
                )
                break
    out = {"latest": latest, "notes": notes}
    if exe and exe[0] and exe[1]:
        out["url"], out["sha256"] = exe
    if pkg and pkg[0] and pkg[1]:
        out["package_url"], out["package_sha256"] = pkg
    if not latest or not (("url" in out) or ("package_url" in out)):
        raise RuntimeError(
            "Release GitHub thiếu asset Toolbox.exe/Toolbox-update.zip có digest sha256."
        )
    return out


def _parse_github_expanded_assets(html, owner, repo, tag):
    """Bóc assets + digest từ trang HTML expanded_assets của GitHub Releases.

    Dùng khi API ẩn danh bị rate limit 60 req/giờ (HTTP 403) — trang web GitHub
    không bị giới hạn đó và vẫn hiển thị digest sha256 của từng asset.
    """
    owners = (owner, repo, tag)
    if not all(owners) or any(
        not re.fullmatch(r"[A-Za-z0-9._-]+", str(x)) for x in owners
    ):
        raise RuntimeError("Thông tin repo/tag GitHub không hợp lệ.")
    assets = []
    seen = set()
    for m in re.finditer(
        r'aria-label="Copy to clipboard digest for ([^"]+)"[^>]*?value="sha256:([0-9a-fA-F]{64})"',
        html or "",
    ):
        name = m.group(1).strip()
        digest = "sha256:" + m.group(2).lower()
        if name in seen:
            continue
        seen.add(name)
        assets.append(
            {
                "name": name,
                "browser_download_url": "https://github.com/%s/%s/releases/download/%s/%s"
                % (owner, repo, tag, urllib.parse.quote(name)),
                "digest": digest,
            }
        )
    return {"tag_name": tag, "name": "Toolbox " + tag, "body": "", "assets": assets}


def _github_release_via_html(owner, repo, timeout=10):
    """Fallback không dùng API: đọc /releases/latest rồi trang expanded_assets."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "text/html,application/xhtml+xml",
    }
    latest_url = "https://github.com/%s/%s/releases/latest" % (owner, repo)
    req = urllib.request.Request(latest_url, headers=headers)
    with _open_url(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        resp.read()
    m = re.search(r"/releases/tag/([^/?#]+)", final_url or "")
    if not m:
        raise RuntimeError("Không xác định được tag bản mới nhất từ GitHub.")
    tag = urllib.parse.unquote(m.group(1)).strip()
    exp_url = "https://github.com/%s/%s/releases/expanded_assets/%s" % (
        owner,
        repo,
        urllib.parse.quote(tag),
    )
    req2 = urllib.request.Request(exp_url, headers=headers)
    with _open_url(req2, timeout=timeout) as resp2:
        html = resp2.read().decode("utf-8", "replace")
    data = _parse_github_expanded_assets(html, owner, repo, tag)
    if not data["assets"]:
        raise RuntimeError("Trang release GitHub không có digest sha256 của asset.")
    return data


def check_update(manifest_url=None, current_version=None, timeout=10):
    """Đọc thông tin bản mới nhất từ GitHub Releases API (mặc định) hoặc manifest JSON.

    Nếu GitHub API ẩn danh bị rate limit (403/429), tự fallback sang trang HTML
    GitHub Releases (lấy tag + digest sha256 của asset), không cần token.
    """
    manifest_url = _normalize_update_url(manifest_url or _update_manifest_url() or "")
    if not manifest_url:
        raise RuntimeError("URL cập nhật không hợp lệ.")
    headers = {"User-Agent": "Toolbox-updater"}
    if "api.github.com" in manifest_url.lower():
        headers["Accept"] = "application/vnd.github+json"
    data = None
    api_exc = None
    try:
        req = urllib.request.Request(manifest_url, headers=headers)
        with _open_url(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        api_exc = exc
        m = re.search(
            r"api\.github\.com/repos/([^/]+)/([^/]+)/releases/latest",
            manifest_url,
            re.I,
        )
        if not m:
            raise
        try:
            data = _github_release_via_html(m.group(1), m.group(2), timeout=timeout)
        except Exception:
            raise api_exc
    if not isinstance(data, dict):
        raise RuntimeError("Dữ liệu cập nhật không hợp lệ.")
    if "tag_name" in data and "assets" in data:
        parsed = _update_from_github_release(data)
    else:
        parsed = {
            "latest": str(data.get("version") or "").strip(),
            "notes": str(data.get("notes") or ""),
            "url": str(data.get("url") or "").strip(),
            "sha256": str(data.get("sha256") or "").strip().lower(),
        }
        pu = str(data.get("package_url") or "").strip()
        ps = str(data.get("package_sha256") or "").strip().lower()
        if pu and ps:
            parsed["package_url"], parsed["package_sha256"] = pu, ps
    latest = parsed.get("latest", "")
    url = parsed.get("url", "")
    sha = parsed.get("sha256", "")
    pkg_url = parsed.get("package_url", "")
    pkg_sha = parsed.get("package_sha256", "")
    if not latest or not ((url and sha) or (pkg_url and pkg_sha)):
        raise RuntimeError("Thông tin cập nhật thiếu version/url/sha256.")
    cur = str(current_version or APP_VERSION)
    res = {
        "current": cur,
        "latest": latest,
        "available": _parse_version(latest) > _parse_version(cur),
        "url": url,
        "sha256": sha,
        "notes": parsed.get("notes", ""),
    }
    if pkg_url and pkg_sha:
        res["package_url"] = pkg_url
        res["package_sha256"] = pkg_sha
    return res


def _check_pe_exe(path):
    with open(path, "rb") as f:
        if f.read(2) != b"MZ":
            raise RuntimeError(
                "File cập nhật không phải file thực thi Windows hợp lệ (thiếu MZ)."
            )


def _safe_rel_path(name):
    norm = str(name or "").replace("\\", "/")
    if not norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return ""
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if not parts:
        return ""
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    for p in parts:
        # Chặn '..', Windows trailing dot/space, ký tự cấm/ADS, tên thiết bị.
        if (
            p == ".."
            or p.endswith((".", " "))
            or any(ch in p for ch in ':"<>|?*')
            or any(ord(ch) < 32 for ch in p)
        ):
            return ""
        base = p.rstrip(" .").split(".", 1)[0].strip(" ").upper()
        if base in reserved or re.fullmatch(r"(COM|LPT)[0-9¹²³]", base):
            return ""
    return "/".join(parts)


def _stage_update_package(pkg_url, pkg_sha, upd_dir):
    """Tải + verify gói zip nhiều file (checksums.sha256 bên trong, chữ ký exe)."""
    zip_path = os.path.join(upd_dir, "package.zip")
    _fetch_to_file(
        pkg_url, {"User-Agent": "Toolbox-updater"}, zip_path, None, timeout=600
    )
    got = _sha256_file(zip_path).lower()
    if got != pkg_sha.lower():
        try:
            os.remove(zip_path)
        except OSError:
            pass
        raise RuntimeError("SHA-256 gói cập nhật không khớp (%s)" % got[:16])
    _assert_no_reparse(upd_dir)
    pkg_dir = os.path.join(upd_dir, "pkg")
    if os.path.isdir(pkg_dir):
        shutil.rmtree(pkg_dir, ignore_errors=True)
    os.makedirs(pkg_dir, exist_ok=True)
    _assert_no_reparse(pkg_dir)
    try:
        zf = zipfile.ZipFile(zip_path)
    except Exception as exc:
        raise RuntimeError("Gói cập nhật không phải ZIP hợp lệ: %s" % exc)
    with zf:
        infos = zf.infolist()
        if len(infos) > 200:
            raise RuntimeError("Gói cập nhật có quá nhiều file (%d)." % len(infos))
        total_unpacked = sum(i.file_size for i in infos if not i.is_dir())
        if total_unpacked > 200 * 1024 * 1024:
            raise RuntimeError(
                "Gói cập nhật giải nén quá lớn (%.1f MB)."
                % (total_unpacked / 1024 / 1024)
            )
        names = [n for n in zf.namelist() if not n.endswith("/")]
        for required in (
            "checksums.sha256",
            "checksums.sha256.sig",
            "signer.cer",
        ):
            if required not in names:
                raise RuntimeError("Gói cập nhật thiếu %s." % required)
        checksums_bytes = zf.read("checksums.sha256")
        sig_b64 = zf.read("checksums.sha256.sig").decode("ascii", "replace")
        cert_der = zf.read("signer.cer")
        sig_ok, thumb = verify_package_signature(checksums_bytes, sig_b64, cert_der)
        if not sig_ok:
            raise RuntimeError(
                "Chữ ký gói cập nhật không hợp lệ hoặc sai publisher (%s)."
                % (thumb[:12] or "không xác minh được")
            )
        sums_text = checksums_bytes.decode("utf-8", "replace")
        listed = {}
        for line in sums_text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                rel = _safe_rel_path(parts[1].lstrip("*"))
                if rel:
                    listed[rel] = parts[0].lower()
        meta_names = {"checksums.sha256", "checksums.sha256.sig", "signer.cer"}
        payload = [n for n in names if n not in meta_names]
        if not payload:
            raise RuntimeError("Gói cập nhật rỗng.")
        for name in payload:
            rel = _safe_rel_path(name)
            if not rel:
                raise RuntimeError(
                    "Gói cập nhật chứa đường dẫn không an toàn: %s" % name
                )
        if not listed:
            raise RuntimeError("checksums.sha256 rỗng hoặc sai định dạng.")
        for name in payload:
            rel = _safe_rel_path(name)
            if rel not in listed:
                raise RuntimeError("File trong gói thiếu checksum: %s" % rel)
        for name in payload:
            rel = _safe_rel_path(name)
            data = zf.read(name)
            if hashlib.sha256(data).hexdigest() != listed[rel]:
                raise RuntimeError("Checksum file trong gói sai: %s" % rel)
            dest = os.path.join(pkg_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            _assert_no_reparse(os.path.dirname(dest))
            _assert_no_reparse(dest)
            with open(dest, "wb") as f:
                f.write(data)
    exe = os.path.join(pkg_dir, "Toolbox.exe")
    if not os.path.isfile(exe):
        raise RuntimeError(
            "Gói cập nhật phải chứa Toolbox.exe đã ký (không chấp nhận gói chỉ có source-code)."
        )
    _check_pe_exe(exe)
    ok, info = verify_update_signature(exe)
    if not ok:
        raise RuntimeError(str(info))
    return pkg_dir, got


def _update_verify_ps(target):
    """Lệnh PowerShell kiểm đúng exe đích VÀ python bridge con đã chạy."""
    proc_name = os.path.splitext(os.path.basename(target))[0].replace("'", "''")
    target_ps = target.replace("'", "''")
    return (
        "$p = Get-Process -Name '%s' -ErrorAction SilentlyContinue | "
        "Where-Object { $_.Path -eq '%s' } | Sort-Object StartTime -Descending | "
        "Select-Object -First 1; if ($p -and (Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -eq 'python.exe' -and $_.ParentProcessId -eq $p.Id "
        "-and $_.CommandLine -like '*toolbox_backend.py*' })) { exit 0 } else { exit 1 }"
        % (proc_name, target_ps)
    )


def _update_kill_ps(target):
    """D?ng exe ??ch (v? to?n b? c?y ti?n tr?nh con) tr??c khi rollback."""
    proc_name = os.path.splitext(os.path.basename(target))[0].replace("'", "''")
    target_ps = target.replace("'", "''")
    return (
        "$p = Get-Process -Name '%s' -ErrorAction SilentlyContinue | "
        "Where-Object { $_.Path -eq '%s' } | Sort-Object StartTime -Descending | "
        "Select-Object -First 1; if ($p) { $all = Get-CimInstance Win32_Process; "
        "$ids = @($p.Id); $changed = $true; while ($changed) { $changed = $false; "
        "foreach ($proc in $all) { if (($ids -contains $proc.ParentProcessId) -and "
        "($ids -notcontains $proc.ProcessId)) { $ids += $proc.ProcessId; $changed = $true } } }; "
        "foreach ($id in $ids) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue; "
        "Wait-Process -Id $id -Timeout 5 -ErrorAction SilentlyContinue }; "
        "Start-Sleep -Milliseconds 500 }" % (proc_name, target_ps)
    )


PS_SYSTEM = r'"%SystemRoot%\\System32\\WindowsPowerShell\v1.0\powershell.exe"'


def stage_update(manifest, pid=None, upd_dir=None):
    """Tải bản mới, verify SHA-256 + chữ ký, tạo script thay file (có backup/rollback)."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    target = ""
    env_exe = str(os.environ.get("TOOLBOX_EXE_PATH") or "").strip()
    if env_exe:
        cand = os.path.abspath(env_exe)
        if os.path.isabs(cand) and cand.lower().endswith(".exe"):
            target = cand
    if not target:
        target = os.path.abspath(os.path.join(base_dir, "..", "Toolbox.exe"))
    # Thư mục random mỗi lần (không dùng chung %TEMP%\ToolboxUpdate cố định)
    # để giảm TOCTOU; frontend kiểm tra hash script trước khi chạy.
    if upd_dir is None:
        upd_dir = tempfile.mkdtemp(prefix="ToolboxUpdate-", dir=tempfile.gettempdir())
    else:
        os.makedirs(upd_dir, exist_ok=True)
    for _p in (target, upd_dir, base_dir):
        if "%" in _p:
            raise RuntimeError(
                "Đường dẫn cài đặt chứa ký tự '%' không hỗ trợ cập nhật an toàn."
            )
    script = os.path.join(upd_dir, "apply_update.cmd")
    wait_block = ""
    if pid is not None:
        try:
            pid_num = int(pid)
        except (TypeError, ValueError):
            raise RuntimeError("PID tiến trình cũ không hợp lệ.")
        if pid_num <= 0:
            raise RuntimeError("PID tiến trình cũ phải > 0.")
        wait_block = (
            "set /a WB_WAIT=0\r\n"
            ":wait\r\n"
            "set /a WB_WAIT+=1\r\n"
            "if %WB_WAIT% GTR 60 goto wait_done\r\n"
            f'"%SystemRoot%\\System32\\tasklist.exe" /FI "PID eq {pid_num}" 2>nul | "%SystemRoot%\\System32\\find.exe" "{pid_num}" >nul\r\n'
            "if not errorlevel 1 (\r\n"
            '  "%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul\r\n'
            "  goto wait\r\n"
            ")\r\n"
            ":wait_done\r\n"
        )
    pkg_url = str(manifest.get("package_url") or "").strip()
    pkg_sha = str(manifest.get("package_sha256") or "").strip().lower()
    if pkg_url and pkg_sha:
        pkg_url = _validate_remote_url(pkg_url, "URL gói cập nhật")
        pkg_dir, got = _stage_update_package(pkg_url, pkg_sha, upd_dir)
        new_exe = os.path.join(pkg_dir, "Toolbox.exe")
        pkg_src = os.path.join(pkg_dir, "source-code")
        # source-code đang chạy (portable: <exe_dir>\source-code; exe đơn lẻ:
        # %LOCALAPPDATA%\Toolbox\source-code) — luôn cập nhật đúng thư mục này.
        src_dst = base_dir
        src_bak = base_dir.rstrip("\\/") + ".bak"
        have_src = os.path.isdir(pkg_src)
        cleanup_lines = [
            'if exist "%s" rmdir /S /Q "%s" 2>nul' % (pkg_dir, pkg_dir),
            'if exist "%s" del /Q "%s" 2>nul'
            % (
                os.path.join(upd_dir, "package.zip"),
                os.path.join(upd_dir, "package.zip"),
            ),
        ]
        lines = [
            "@echo off",
            '"%SystemRoot%\\System32\\chcp.com" 65001 >nul',
            "setlocal",
            '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
        ]
        if wait_block:
            lines.extend(wait_block.rstrip("\r\n").split("\r\n"))
        lines += [
            "set SRC_BACKUP_OK=0",
            "set SRC_HAD_OLD=0",
            "set SRC_APPLIED=0",
            "set BAK_OK=0",
            "set TARGET_NEW=0",
            # Xoá .bak cũ trước khi backup: nếu copy backup lỗi thì rollback
            # không được phép khôi phục nhầm bản .bak từ lần cập nhật trước.
            'if exist "%s.bak" del /Q "%s.bak"' % (target, target),
            'if not exist "%s" goto no_bak_exe' % target,
            'copy /Y "%s" "%s.bak" >nul' % (target, target),
            "if errorlevel 1 goto rollback",
            "set BAK_OK=1",
            ":no_bak_exe",
        ]
        if have_src:
            # Không backup dữ liệu người dùng/tools nặng: chỉ backup phần mã nguồn
            # mà gói cập nhật có thể ghi đè; rollback dùng /E nên không xoá dữ liệu khác.
            xd = " ".join(
                '"%s"' % os.path.join(src_dst, d)
                for d in ("Toolbox Downloads", "important_library", "logs")
            )
            xf = " ".join(
                '"%s"' % f
                for f in (
                    "settings.json",
                    "queue.json",
                    "history.json",
                    "ui_theme.txt",
                    "toolbox.log",
                )
            )
            lines += [
                'if not exist "%s" goto no_bak_src' % src_dst,
                "set SRC_HAD_OLD=1",
                'if exist "%s" rmdir /S /Q "%s"' % (src_bak, src_bak),
                '"%%SystemRoot%%\\System32\\robocopy.exe" "%s" "%s" /E /XD %s /XF %s /NFL /NDL /NJH /NJS /NP >nul'
                % (src_dst, src_bak, xd, xf),
                "if errorlevel 8 goto rollback",
                "set SRC_BACKUP_OK=1",
                ":no_bak_src",
            ]
        lines += [
            'copy /Y "%s" "%s" >nul' % (new_exe, target),
            "if errorlevel 1 goto rollback",
            "set TARGET_NEW=1",
        ]
        if have_src:
            lines += [
                "set SRC_APPLIED=1",
                '"%%SystemRoot%%\\System32\\robocopy.exe" "%s" "%s" /E /IS /IT /XD %s /XF %s /NFL /NDL /NJH /NJS /NP >nul'
                % (pkg_src, src_dst, xd, xf),
                "if errorlevel 8 goto rollback",
            ]
        verify_lines = [
            'start "" "%s"' % target,
            "set /a START_TRY=0",
            ":verify_start",
            '%s -NoProfile -Command "%s" >nul 2>&1'
            % (PS_SYSTEM, _update_verify_ps(target)),
            "if not errorlevel 1 goto verify_ok",
            "set /a START_TRY+=1",
            "if %START_TRY% GEQ 30 goto rollback",
            '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
            "goto verify_start",
            ":verify_ok",
            'del /Q "%s.bak" 2>nul' % target,
        ]
        lines += verify_lines
        lines += cleanup_lines
        if have_src:
            # Cập nhật thành công → không giữ bản sao source-code.bak đầy đủ trong thư mục cài.
            lines.append('if exist "%s" rmdir /S /Q "%s" 2>nul' % (src_bak, src_bak))
        # Tự xoá script kiểu `(goto)` để cmd không báo "batch file cannot be found"
        # (del "%~f0" rồi còn dòng sau làm cmd trả mã 1).
        lines += [
            '(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul',
            ":rollback",
        ]
        lines += [
            # Dừng bản mới đang chạy (kèm python con) trước khi khôi phục .bak,
            # nếu không copy sẽ fail do file bị khoá.
            '%s -NoProfile -Command "%s" >nul 2>&1'
            % (PS_SYSTEM, _update_kill_ps(target)),
            '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
            'if "%%BAK_OK%%"=="1" if exist "%s.bak" copy /Y "%s.bak" "%s" >nul'
            % (target, target, target),
            'if "%BAK_OK%"=="1" if errorlevel 1 goto rollback_fail',
            'if "%%BAK_OK%%"=="0" if "%%TARGET_NEW%%"=="1" del /Q "%s" 2>nul' % target,
            'if "%%BAK_OK%%"=="0" if "%%TARGET_NEW%%"=="1" if exist "%s" goto rollback_fail'
            % target,
            'if "%%BAK_OK%%"=="0" if exist "%s.bak" del /Q "%s.bak"' % (target, target),
        ]
        if have_src:
            lines += [
                # Chỉ khôi phục / xoá source-code khi script ĐÃ thực sự bắt đầu
                # ghi đè (SRC_APPLIED=1). Restore lỗi thì GIỮ source-code.bak
                # và KHÔNG khởi động lại; dùng /E (không /MIR).
                'if not "%SRC_APPLIED%"=="1" goto rb_clean_bak',
                'if "%SRC_BACKUP_OK%"=="1" goto rb_restore_src',
                'if "%%SRC_HAD_OLD%%"=="0" if exist "%s" rmdir /S /Q "%s"'
                % (src_dst, src_dst),
                "goto rb_clean_bak",
                ":rb_restore_src",
                '"%%SystemRoot%%\\System32\\robocopy.exe" "%s" "%s" /E /IS /IT /NFL /NDL /NJH /NJS /NP >nul'
                % (src_bak, src_dst),
                "if errorlevel 8 goto rollback_fail",
                ":rb_clean_bak",
                'if exist "%s" rmdir /S /Q "%s"' % (src_bak, src_bak),
            ]
        lines += cleanup_lines
        lines += [
            'if not exist "%s" goto rollback_fail' % target,
            'start "" "%s"' % target,
            '(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul',
            ":rollback_fail",
        ]
        lines += cleanup_lines
        lines += ['(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul']
        body = "\r\n".join(lines) + "\r\n"
        # UTF-8 + chcp 65001 để đường dẫn có dấu tiếng Việt không bị thay '?'.
        with open(script, "w", encoding="utf-8", newline="") as f:
            f.write(body)
        return {
            "ok": True,
            "script": script,
            "script_sha256": _sha256_file(script).lower(),
            "upd_dir": upd_dir,
            "target": target,
            "tmp_exe": new_exe,
            "pkg_dir": pkg_dir,
            "latest": manifest.get("latest", ""),
            "sha256": got,
            "mode": "package",
        }
    url = str(manifest.get("url") or "").strip()
    want = str(manifest.get("sha256") or "").strip().lower()
    if not url or not want:
        raise RuntimeError("Thiếu url/sha256 của bản cập nhật.")
    url = _validate_remote_url(url, "URL bản cập nhật")
    tmp_exe = os.path.join(upd_dir, "Toolbox-new.exe")
    _fetch_to_file(url, {"User-Agent": "Toolbox-updater"}, tmp_exe, None, timeout=300)
    got = _sha256_file(tmp_exe).lower()
    if got != want:
        try:
            os.remove(tmp_exe)
        except OSError:
            pass
        raise RuntimeError("SHA-256 bản cập nhật không khớp (%s)" % got[:16])
    try:
        _check_pe_exe(tmp_exe)
        sig_ok, sig_info = verify_update_signature(tmp_exe)
        if not sig_ok:
            raise RuntimeError(str(sig_info))
    except Exception:
        try:
            os.remove(tmp_exe)
        except OSError:
            pass
        raise
    lines = [
        "@echo off",
        '"%SystemRoot%\\System32\\chcp.com" 65001 >nul',
        "setlocal",
        '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
    ]
    if wait_block:
        lines.extend(wait_block.rstrip("\r\n").split("\r\n"))
    lines += [
        "set BAK_OK=0",
        "set TARGET_NEW=0",
        'if exist "%s.bak" del /Q "%s.bak"' % (target, target),
        'if not exist "%s" goto no_bak_exe' % target,
        'copy /Y "%s" "%s.bak" >nul' % (target, target),
        "if errorlevel 1 goto rollback",
        "set BAK_OK=1",
        ":no_bak_exe",
        'move /Y "%s" "%s" >nul' % (tmp_exe, target),
        "if errorlevel 1 goto rollback",
        "set TARGET_NEW=1",
        'start "" "%s"' % target,
        "set /a START_TRY=0",
        ":verify_start",
        '%s -NoProfile -Command "%s" >nul 2>&1'
        % (PS_SYSTEM, _update_verify_ps(target)),
        "if not errorlevel 1 goto verify_ok",
        "set /a START_TRY+=1",
        "if %START_TRY% GEQ 30 goto rollback",
        '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
        "goto verify_start",
        ":verify_ok",
        'del /Q "%s" 2>nul' % tmp_exe,
        'del /Q "%s.bak" 2>nul' % target,
        '(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul',
        ":rollback",
        '%s -NoProfile -Command "%s" >nul 2>&1' % (PS_SYSTEM, _update_kill_ps(target)),
        '"%SystemRoot%\\System32\\ping.exe" -n 2 127.0.0.1 >nul',
        'if "%%BAK_OK%%"=="1" if exist "%s.bak" copy /Y "%s.bak" "%s" >nul'
        % (target, target, target),
        'if "%BAK_OK%"=="1" if errorlevel 1 goto rollback_fail',
        'if "%%BAK_OK%%"=="0" if "%%TARGET_NEW%%"=="1" del /Q "%s" 2>nul' % target,
        'if "%%BAK_OK%%"=="0" if "%%TARGET_NEW%%"=="1" if exist "%s" goto rollback_fail'
        % target,
        'if "%%BAK_OK%%"=="0" if exist "%s.bak" del /Q "%s.bak"' % (target, target),
        'del /Q "%s" 2>nul' % tmp_exe,
        'if not exist "%s" goto rollback_fail' % target,
        'start "" "%s"' % target,
        '(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul',
        ":rollback_fail",
        'del /Q "%s" 2>nul' % tmp_exe,
        '(goto) 2>nul & del "%~f0" >nul 2>&1 & rmdir /S /Q "%~dp0" 2>nul',
    ]
    body = "\r\n".join(lines) + "\r\n"
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(body)
    return {
        "ok": True,
        "script": script,
        "script_sha256": _sha256_file(script).lower(),
        "upd_dir": upd_dir,
        "target": target,
        "tmp_exe": tmp_exe,
        "latest": manifest.get("latest", ""),
        "sha256": got,
        "mode": "exe",
    }


def _bridge_update(a, emit):
    upd_dir = None
    try:
        manifest_url = _update_manifest_url(a)
        if not manifest_url:
            raise RuntimeError(
                "Chưa cấu hình URL cập nhật (thêm source-code/update_url.txt hoặc biến TOOLBOX_UPDATE_URL)."
            )
        info = check_update(manifest_url, APP_VERSION)
        if not info.get("available"):
            emit(
                {
                    "event": "line",
                    "text": "✓ Đã là bản mới nhất (v%s)." % info.get("current"),
                }
            )
            emit(
                {
                    "event": "done",
                    "ok": True,
                    "updated": False,
                    "latest": info.get("latest"),
                }
            )
            return
        emit(
            {
                "event": "line",
                "text": "⬆ Có bản mới v%s (đang dùng v%s) — đang tải bản cập nhật..."
                % (info.get("latest"), info.get("current")),
            }
        )
        upd_dir = tempfile.mkdtemp(prefix="ToolboxUpdate-", dir=tempfile.gettempdir())
        staged = stage_update(info, pid=a.get("pid"), upd_dir=upd_dir)
        emit(
            {
                "event": "line",
                "text": "✓ Đã tải & xác minh SHA-256 + chữ ký bản v%s. App sẽ khởi động lại sau khi thoát."
                % staged.get("latest"),
            }
        )
        emit(
            {
                "event": "done",
                "ok": True,
                "updated": True,
                "latest": info.get("latest"),
                "script": staged.get("script"),
                "script_sha256": staged.get("script_sha256"),
                "upd_dir": staged.get("upd_dir"),
                "target": staged.get("target"),
                "mode": staged.get("mode", "exe"),
            }
        )
    except Exception as exc:
        # Chỉ dọn đúng thư mục stage của lượt update này, không xoá thư mục
        # cùng prefix của tiến trình/lượt khác trong %TEMP%.
        if upd_dir:
            shutil.rmtree(upd_dir, ignore_errors=True)
        emit({"event": "done", "ok": False, "error": str(exc)})


def _bridge_dispatch_stream(cmd, a, emit):
    if cmd == "tweak_action":
        _bridge_tweak_action(a, emit)
    elif cmd == "download_start":
        _bridge_download(a, emit)
    elif cmd == "app_download":
        _bridge_app_download(a, emit)
    elif cmd == "activate":
        _bridge_mas(str(a.get("kind", "win")), emit)
    elif cmd == "office_download":
        _bridge_office_download(str(a.get("kind", "hs2024")), emit)
    elif cmd == "vnu_login":
        _bridge_vnu_login(a, emit)
    elif cmd == "vnu_import_table":
        _bridge_vnu_import(a, emit)
    elif cmd == "efi_scan":
        _bridge_efi(emit, False)
    elif cmd == "efi_hide":
        _bridge_efi(emit, True)
    elif cmd == "wu_clean":
        _bridge_wu_clean(emit)
    elif cmd == "restore_point":
        try:
            ok, msg = create_restore_point()
            emit({"event": "line", "text": msg})
            emit(
                {
                    "event": "done",
                    "ok": bool(ok),
                    "error": "" if ok else str(msg or "Không tạo được Restore Point"),
                }
            )
        except Exception as exc:
            emit({"event": "done", "ok": False, "error": str(exc)})
    elif cmd == "restore_point_apply":
        try:
            seq = a.get("seq")
            restore_to_point(seq)
            emit(
                {
                    "event": "line",
                    "text": "Đã gửi yêu cầu khôi phục về điểm #%s. Máy sẽ khởi động lại để hoàn tất."
                    % seq,
                }
            )
            emit({"event": "done", "ok": True, "seq": seq})
        except Exception as exc:
            emit({"event": "done", "ok": False, "error": str(exc)})
    elif cmd == "app_update":
        _bridge_update(a, emit)
    else:
        emit(
            {"event": "done", "ok": False, "error": "stream cmd không hợp lệ: %s" % cmd}
        )


def bridge_handle(req):
    cmd = req.get("cmd")
    a = req.get("args") or {}
    if cmd == "ping":
        return {"ok": True, "version": APP_VERSION, "admin": bool(_is_admin())}
    if cmd == "apps":
        return {
            "apps": [
                {"key": x["key"], "name": x["name"], "group": x.get("group", "")}
                for x in APP_SOURCES
            ]
        }
    if cmd == "tweaks":
        return {
            "tweaks": [
                {
                    "id": t["id"],
                    "name": t["name"],
                    "default": t.get("default", False),
                    "group": t.get("group", ""),
                }
                for t in POST_TWEAKS
            ]
        }
    if cmd == "office_status":
        return office_license_status()
    if cmd == "windows_status":
        try:
            # slmgr /xpr tra loi trong ~0.2s (PowerShell WMI mat ~20s tren may cham).
            slmgr = os.path.join(
                os.environ.get("SystemRoot", "C:\\Windows"), "System32", "slmgr.vbs"
            )
            rc, out, _err = _run_cmd(["cscript", "//nologo", slmgr, "/xpr"], timeout=20)
            low = (out or "").lower()
            if rc == 0 and "activ" in low:
                activated = ("not activated" not in low) and (
                    "permanently activated" in low
                    or "is activated" in low
                    or "activated." in low
                )
                return {"activated": activated, "checked": True}
            # Fallback: WMI (cham nhung chinh xac, khong phu thuoc ngon ngu)
            rc, out, _err = _run_cmd(
                [
                    _PS_EXE,
                    "-NoProfile",
                    "-Command",
                    "(Get-WmiObject SoftwareLicensingProduct "
                    '-Filter "LicenseStatus=1 AND PartialProductKey IS NOT NULL").Name',
                ],
                timeout=45,
            )
            return {"activated": bool(rc == 0 and out.strip()), "checked": rc == 0}
        except Exception as exc:
            return {"activated": False, "checked": False, "error": str(exc)}
    if cmd == "office_sources":
        return {
            "sources": [
                {"key": k, "name": v["name"], "file": v["file"], "url": v["url"]}
                for k, v in OFFICE_SOURCES.items()
            ]
        }
    if cmd == "run_tweaks":
        ids = a.get("ids") or []
        if not ids:
            return {"results": [], "ok": False, "error": "Chưa chọn tweak nào"}
        rp = {"ok": True, "message": ""}
        if a.get("restore_point"):
            try:
                ok_rp, msg_rp = create_restore_point(
                    "Toolbox trước %d tweak" % len(ids)
                )
                rp = {"ok": bool(ok_rp), "message": str(msg_rp)}
            except Exception as exc:
                rp = {"ok": False, "message": str(exc)}
        out = []
        for tid in ids:
            try:
                snap = snapshot_tweak(tid)
                out.append(
                    {
                        "id": tid,
                        "ok": bool(run_tweak(tid)),
                        "snapshot": len(snap.get("entries") or []),
                    }
                )
            except Exception as exc:
                out.append({"id": tid, "ok": False, "error": str(exc)})
        if any(x.get("ok") and x.get("id") in _EXPLORER_RESTART_TIDS for x in out):
            _explorer_restart()
        return {
            "results": out,
            "ok": all(x.get("ok") for x in out),
            "restore_point": rp,
        }
    if cmd == "undo_tweaks":
        ids = a.get("ids") or []
        available = [tid for tid in ids if has_tweak_snapshot(tid)]
        if not available:
            return {
                "results": [],
                "ok": False,
                "error": "Không có snapshot cho tweak nào đã chọn — "
                "chưa từng áp dụng hoặc tweak không ghi registry.",
            }
        out = []
        for tid in available:
            if tid in _TWEAK_UNUNDOABLE:
                out.append({"id": tid, "ok": False, "error": _TWEAK_UNUNDOABLE[tid]})
                continue
            try:
                ok_u = bool(undo_tweak(tid))
                if ok_u and tid in _TWEAK_PARTIAL_UNDO:
                    out.append(
                        {
                            "id": tid,
                            "ok": False,
                            "partial": True,
                            "error": _TWEAK_PARTIAL_UNDO[tid],
                        }
                    )
                else:
                    out.append({"id": tid, "ok": ok_u})
            except Exception as exc:
                out.append({"id": tid, "ok": False, "error": str(exc)})
        if any(x.get("ok") and x.get("id") in _EXPLORER_RESTART_TIDS for x in out):
            _explorer_restart()
        return {"results": out, "ok": all(x.get("ok") for x in out)}
    if cmd == "probe":
        url = str(a.get("url", "")).strip()
        if not url:
            return {"error": "Thiếu URL"}
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        paths = get_toolbox_paths()
        try:
            # Chỉ cài/cập nhật yt-dlp khi thiếu hoặc hỏng ("" = hỏng);
            # None = timeout/không kết luận được → dùng bản hiện tại, không cài lại.
            if (
                not os.path.exists(paths["yt_dlp"])
                or _ytdlp_version(paths, _ytdlp_run) == ""
            ):
                ensure_ytdlp(paths)
            info = probe_video_info(
                url, paths["yt_dlp"], timeout=int(a.get("timeout", 60))
            )
            options = build_quality_options(info)
            return {
                "title": sanitize_title(str(info.get("title") or "")),
                "uploader": str(info.get("uploader") or ""),
                "duration": info.get("duration") or 0,
                "options": options,
            }
        except Exception as exc:
            return {"error": str(exc)}
    if cmd == "vnu_parse":
        slots = vnu_parse_schedule_text(a.get("text", ""))
        return {
            "slots": [{"day": d, "periods": sorted(p)} for d, p in slots],
            "report": "Đã parse %d lịch" % len(slots),
        }
    if cmd == "vnu_clear_session":
        try:
            return {"ok": bool(_vnu_clear_session())}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if cmd == "open_path":
        raw_target = str(a.get("path", ""))
        # Frontend mở thư mục tải trực tiếp bằng ShellExecute; backend chỉ
        # còn phục vụ thư mục ứng dụng (Desktop\Toolbox Apps).
        if raw_target not in ("apps", "apps_dir"):
            return {
                "ok": False,
                "error": "Chỉ mở được thư mục ứng dụng (allowlist).",
            }
        target = apps_download_dir()
        try:
            os.makedirs(target, exist_ok=True)
        except Exception:
            pass
        if not target or not os.path.isdir(target):
            return {"ok": False, "error": "Thư mục không tồn tại"}
        try:
            os.startfile(target)
            return {"ok": True, "path": target}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if cmd == "restore_points":
        try:
            return {"points": list_restore_points()}
        except Exception as exc:
            return {"points": [], "error": str(exc)}
    if cmd == "delete_restore_point":
        try:
            _ok, msg = delete_restore_point(a.get("seq"))
            return {"ok": True, "message": msg}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if cmd == "check_update_info":
        try:
            return {"info": check_update()}
        except Exception as exc:
            return {"error": str(exc)}
    if cmd == "vnu_open_url":
        url = str(a.get("url") or "https://dangkyhoc.vnu.edu.vn/dang-nhap").strip()
        if not _vnu_url_allowed(url):
            return {
                "ok": False,
                "error": "Chỉ mở được URL HTTPS thuộc vnu.edu.vn (http/https hợp lệ).",
            }
        try:
            os.startfile(url)
            return {"ok": True, "url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    return {"error": "unknown cmd: %s" % cmd}


def bridge_main():
    # Tiến trình thường trú: đọc nhiều request trên stdin, trả lời từng dòng,
    # kết thúc mỗi request bằng sentinel {"__bridge_end__": true} để frontend
    # biết đã xong mà không cần spawn lại Python.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    stream_cmds = {
        "download_start",
        "app_download",
        "activate",
        "office_download",
        "vnu_login",
        "vnu_import_table",
        "efi_scan",
        "efi_hide",
        "wu_clean",
        "restore_point",
        "restore_point_apply",
        "app_update",
        "tweak_action",
    }
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            cmd = req.get("cmd")
            if cmd in stream_cmds:
                emit_req = _bridge_emit_for(req_id)
                try:
                    _bridge_dispatch_stream(cmd, req.get("args") or {}, emit_req)
                except Exception as exc:
                    emit_req({"event": "done", "ok": False, "error": str(exc)})
            else:
                out = {"id": req_id, "ok": True, "data": bridge_handle(req)}
                sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            try:
                sys.stdout.write(
                    json.dumps(
                        {"id": req_id, "ok": False, "error": str(exc)},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                sys.stdout.flush()
            except Exception:
                break
        finally:
            try:
                sys.stdout.write(
                    json.dumps({"__bridge_end__": True, "id": req_id}) + "\n"
                )
                sys.stdout.flush()
            except Exception:
                break


if __name__ == "__main__":
    if "--bridge" in sys.argv:
        bridge_main()
        sys.exit(0)
    print(
        "Toolbox backend %s — dùng qua giao diện Rust: python -X utf8 toolbox_backend.py --bridge"
        % APP_VERSION
    )
    sys.exit(2)
