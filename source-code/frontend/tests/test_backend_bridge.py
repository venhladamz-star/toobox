"""Regression tests cho backend Python (toolbox_backend.py) + bridge thường trú.

Chạy (từ frontend/): python -B -X utf8 tests/test_backend_bridge.py
Không cần mạng, không sửa registry thật, không mở app/trình duyệt.
"""

from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import io
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _is_ps_call(argv):
    return bool(argv) and (
        argv[0] == "powershell" or str(argv[0]).lower().endswith("powershell.exe")
    )


SOURCE_ROOT = Path(os.environ.get("TOOLBOX_HOME", HERE.parents[1]))
BACKEND = Path(os.environ.get("TOOLBOX_BACKEND", SOURCE_ROOT / "toolbox_backend.py"))
if not BACKEND.exists():
    raise SystemExit(f"Không tìm thấy backend: {BACKEND}")

PASS: list[str] = []


def ok(name: str, cond: bool, detail: str = "") -> None:
    if not cond:
        raise AssertionError(f"FAIL: {name} {detail}")
    PASS.append(name)
    print(f"  PASS  {name}" + (f" — {detail}" if detail else ""))


def load_backend_module():
    spec = importlib.util.spec_from_file_location("toolbox_backend", BACKEND)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class BridgeSession:
    def __init__(self):
        self.p = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(BACKEND), "--bridge"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self.q: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        for line in self.p.stdout:
            self.q.put(line.rstrip("\r\n"))

    def call(self, cmd, args=None, timeout=90):
        t0 = time.perf_counter()
        req = {"id": 1, "cmd": cmd, "args": args or {}}
        self.p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        lines = []
        while True:
            line = self.q.get(timeout=timeout)
            if line.startswith('{"__bridge_end__"'):
                break
            lines.append(line)
        return (time.perf_counter() - t0) * 1000.0, lines

    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        try:
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


def main():
    print(f"Backend: {BACKEND}")
    mod = load_backend_module()

    # ── 1. Pure functions ────────────────────────────────────────────────
    print("\n[1] Pure functions")
    ok("APP_VERSION", mod.APP_VERSION == "3.2.15", mod.APP_VERSION)
    ok(
        "constants audio",
        len(mod.DL_AUDIO_FORMATS) == 5 and len(mod.DL_VIDEO_QUALITIES) == 6,
    )
    ok("APP_SOURCES = 16", len(mod.APP_SOURCES) == 16)
    ok(
        "POST_TWEAKS = 23 (đã lược bỏ các tweak Win11/ít dùng)",
        len(mod.POST_TWEAKS) == 23
        and [t["id"] for t in mod.POST_TWEAKS]
        == [
            "hiber",
            "visfx",
            "cortana",
            "menu",
            "bg",
            "activity",
            "widgets",
            "location",
            "consumer",
            "telemetry",
            "deliveryopt",
            "wpbt",
            "devicemeta",
            "darkmode",
            "showext",
            "hiddenfiles",
            "bingsearch",
            "startrecs",
            "settingshome",
            "lockscreen",
            "stickykeys",
            "classicmenu",
            "windowsai",
        ]
        and not any(
            t["id"]
            in (
                "efi",
                "msconfig",
                "explorerdisc",
                "endtask",
                "startlayout",
                "storesearch",
                "taskbaralign",
                "taskbarsearch",
                "taskview",
                "numlock",
                "scrollbars",
                "mouseaccel",
                "windowsnap",
                "gamemode",
                "longpaths",
                "explorerhome",
                "searchindex",
                "teredo",
            )
            for t in mod.POST_TWEAKS
        ),
    )
    ok(
        "mọi tweak đều có ops hợp lệ",
        all(len(mod.tweak_ops(t["id"])) >= 1 for t in mod.POST_TWEAKS),
    )
    ok(
        "OFFICE_SOURCES = 4",
        sorted(mod.OFFICE_SOURCES) == ["hs2016", "hs2019", "hs2021", "hs2024"],
    )
    slots = mod.vnu_parse_schedule_text("T3(5-6) T5(1-2)")
    ok(
        "vnu_parse_schedule_text",
        slots == [(3, frozenset({5, 6})), (5, frozenset({1, 2}))],
    )
    ok("sanitize_title", mod.sanitize_title('a/b:c*?d"e<f>g|h') == "abcdefgh")
    opts = mod.build_quality_options(
        {
            "formats": [
                {
                    "format_id": "137",
                    "height": 1080,
                    "vcodec": "avc1.640028",
                    "acodec": "none",
                    "tbr": 4000,
                },
                {
                    "format_id": "248",
                    "height": 1080,
                    "vcodec": "vp9",
                    "acodec": "none",
                    "tbr": 3000,
                },
                {
                    "format_id": "18",
                    "height": 360,
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "tbr": 500,
                },
                {
                    "format_id": "140",
                    "height": None,
                    "vcodec": "none",
                    "acodec": "mp4a",
                },
            ]
        }
    )
    ok(
        "build_quality_options",
        opts
        == [
            {"format_id": "137", "label": "1080p", "height": 1080},
            {"format_id": "18", "label": "360p", "height": 360},
        ],
        str(opts),
    )
    pct_p, speed_p, eta_p = mod.parse_tb_progress_line("TB| 42.5%| 1.2MiB/s| 00:10")
    ok(
        "parse_tb_progress_line tách pct/speed/eta",
        pct_p == 42.5 and speed_p == "1.2MiB/s" and eta_p == "00:10",
        str((pct_p, speed_p, eta_p)),
    )
    parsed = mod.parse_ospp_status(
        "LICENSE NAME: Office 19\nLICENSE STATUS: ---NOTIFICATIONS---\n"
        "ERROR CODE: 0xC004F009\nERROR DESCRIPTION: The grace period expired.\n"
    )
    ok(
        "parse_ospp_status",
        parsed["license_status"] == "---NOTIFICATIONS---"
        and parsed["error_code"] == "0xC004F009",
    )
    multi = (
        "PRODUCT ID: a\nLICENSE NAME: Expired\nLICENSE STATUS: ---NOTIFICATIONS---\n"
        "ERROR CODE: 0xC004F009\n"
        "PRODUCT ID: b\nLICENSE NAME: Office 21\nLICENSE STATUS: ---LICENSED---\n"
        "ERROR CODE: 0x00000000\n"
    )
    ok("parse_ospp_licenses nhiều block", len(mod.parse_ospp_licenses(multi)) == 2)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        fake = root / "root" / "vfs" / "SystemX86" / "sppc.dll"
        fake.parent.mkdir(parents=True)
        fake.write_bytes(b"MZ" + b"\0" * 9000)
        ok(
            "find_ohook_sppc phát hiện sppc.dll custom",
            mod.find_ohook_sppc([str(root)], sig_check=lambda _p: "NotSigned")
            == str(fake),
        )
        ok(
            "find_ohook_sppc bỏ qua file có chữ ký Valid",
            mod.find_ohook_sppc([str(root)], sig_check=lambda _p: "Valid") == "",
        )
    orig_ohook, orig_ospp = mod.find_ohook_sppc, mod.find_ospp_vbs
    try:
        mod.find_ohook_sppc = lambda *a, **k: r"C:\fake\sppc.dll"
        mod.find_ospp_vbs = lambda: r"C:\fake\OSPP.VBS"
        st_ohook = mod.office_license_status(
            runner=lambda argv, timeout=60: (
                0,
                "PRODUCT ID: x\nLICENSE NAME: Office 19\n"
                "LICENSE STATUS: ---NOTIFICATIONS---\nERROR CODE: 0xC004F009\n",
            )
        )
        ok(
            "office Ohook vẫn tính đã kích hoạt",
            st_ohook["activated"] is True
            and st_ohook["activation_method"] == "ohook"
            and st_ohook["ohook"] is True,
        )
        mod.find_ohook_sppc = lambda *a, **k: ""
        st_multi = mod.office_license_status(runner=lambda argv, timeout=60: (0, multi))
        ok(
            "office chọn block LICENSED khi có nhiều license",
            st_multi["activated"] is True
            and st_multi["license_name"] == "Office 21"
            and st_multi["activation_method"] == "ospp",
        )
    finally:
        mod.find_ohook_sppc, mod.find_ospp_vbs = orig_ohook, orig_ospp

    # build_download_cmd golden-ish
    paths = mod.get_toolbox_paths()
    cmd_mp3 = mod.build_download_cmd(
        paths,
        "https://x",
        r"C:\out\%(title)s.%(ext)s",
        "1",
        "MP3 - 320 kbps (Tốt nhất)",
        "Tự động (Cao nhất)",
        True,
    )
    ok(
        "build_download_cmd mp3",
        "--audio-format" in cmd_mp3
        and cmd_mp3[cmd_mp3.index("--audio-format") + 1] == "mp3"
        and "--audio-quality" in cmd_mp3
        and cmd_mp3[-1] == "https://x",
    )
    cmd_pl = mod.build_download_cmd(
        paths,
        "https://x",
        r"C:\out\%(playlist_index)02d - %(title)s.%(ext)s",
        "1",
        mod.DEFAULT_DL_AUDIO,
        mod.DL_VIDEO_QUALITIES[0],
        True,
        no_playlist=False,
    )
    ok(
        "build_download_cmd bật playlist bỏ --no-playlist",
        "--no-playlist" in cmd_mp3 and "--no-playlist" not in cmd_pl,
    )
    cmd_vid = mod.build_download_cmd(
        paths,
        "https://x",
        r"C:\out\%(title)s.%(ext)s",
        "2",
        "MP3 - 320 kbps (Tốt nhất)",
        "1080p (Full HD)",
        True,
        format_id="137",
    )
    ok(
        "build_download_cmd video format_id",
        "137+bestaudio" in cmd_vid[cmd_vid.index("-f") + 1]
        and "--merge-output-format" in cmd_vid,
    )
    cmd_orig = mod.build_download_cmd(
        paths,
        "https://x",
        r"C:\out\%(title)s.%(ext)s",
        "1",
        "Nhạc gốc (Opus/M4A — không chuyển mã)",
        "Tự động (Cao nhất)",
        True,
    )
    ok(
        "build_download_cmd nhạc gốc",
        "-f" in cmd_orig and "bestaudio/best" in cmd_orig and "-x" not in cmd_orig,
    )

    # tweak_ops + snapshot/undo với runner giả
    ok("tweak_ops menu = 6", len(mod.tweak_ops("menu")) == 6)
    ok(
        "tweak_ops others + visfx 3 hiệu ứng",
        len(mod.tweak_ops("hiber")) == 2
        and len(mod.tweak_ops("cortana")) == 9
        and len(mod.tweak_ops("visfx")) == 14
        and any(
            op[0] == "run"
            and "UserPreferencesMask" in op[1]
            and "9012078010000000" in op[1]
            for op in mod.tweak_ops("visfx")
        )
        and any(
            op[0] == "run" and "IconsOnly" in op[1] for op in mod.tweak_ops("visfx")
        )
        and any(
            op[0] == "run" and "FontSmoothing" in op[1] for op in mod.tweak_ops("visfx")
        ),
    )
    for removed_id in ("efi", "msconfig", "storesearch", "teredo"):
        try:
            mod.tweak_ops(removed_id)
            ok("tweak_ops đã xoá " + removed_id, False)
            break
        except KeyError:
            pass
    else:
        ok("tweak_ops đã xoá các id không còn dùng", True)
    calls = []

    def fake_runner(argv, timeout=60):
        calls.append(argv)
        return (0, "ok")

    def fake_query(path, name):
        return {"exists": True, "type": "REG_SZ", "value": "400"}

    with tempfile.TemporaryDirectory() as td:
        snap = Path(td) / "menu.json"
        data = mod.snapshot_tweak("menu", query=fake_query, snap_path=snap)
        entries = data.get("entries") or []
        ok(
            "snapshot_tweak",
            snap.exists() and len(entries) >= 1,
            f"entries={len(entries)}",
        )
        calls.clear()
        ok(
            "undo_tweak (fake)",
            mod.undo_tweak("menu", runner=fake_runner, snap_path=snap) is True
            and len(calls) == 6
            and all(c[:2] == ["reg", "add"] for c in calls),
        )
        calls.clear()
        ok(
            "run_tweak (fake)",
            mod.run_tweak("menu", runner=fake_runner) is True and len(calls) == 6,
        )

        # WinUtil tweaks: snapshot reg delete + PowerShell undo + script op
        calls.clear()
        snap_tel = Path(td) / "telemetry.json"
        data_tel = mod.snapshot_tweak(
            "telemetry",
            query=lambda p, n: {"exists": False},
            snap_path=snap_tel,
        )
        tel_entries = data_tel.get("entries") or []
        ok(
            "telemetry snapshot gồm 13 registry + PeriodInNanoSeconds (reg delete)",
            snap_tel.exists()
            and len(tel_entries) == 13
            and any(e["name"] == "PeriodInNanoSeconds" for e in tel_entries),
            f"entries={len(tel_entries)}",
        )
        ok(
            "undo telemetry chạy registry + PowerShell undo",
            mod.undo_tweak("telemetry", runner=fake_runner, snap_path=snap_tel) is True
            and any(c[:2] == ["reg", "delete"] for c in calls)
            and any(_is_ps_call(c) for c in calls),
        )
        calls.clear()
        snap_cls = Path(td) / "classicmenu.json"
        data_cls = mod.snapshot_tweak("classicmenu", snap_path=snap_cls)
        ok(
            "classicmenu snapshot không registry nhưng vẫn có file undo",
            snap_cls.exists() and data_cls["entries"] == [],
        )
        ok(
            "undo classicmenu chạy script PowerShell",
            mod.undo_tweak("classicmenu", runner=fake_runner, snap_path=snap_cls)
            is True
            and len(calls) == 1
            and _is_ps_call(calls[0]),
        )
        calls.clear()
        ok(
            "run_tweak script op (classicmenu)",
            mod.run_tweak("classicmenu", runner=fake_runner) is True
            and len(calls) == 1
            and _is_ps_call(calls[0])
            and "86ca1aa0" in " ".join(calls[0]),
        )
        calls.clear()
        snap_vfx = Path(td) / "visfx.json"
        data_vfx = mod.snapshot_tweak(
            "visfx",
            query=lambda p, n: {"exists": True, "type": "REG_SZ", "value": "old"},
            snap_path=snap_vfx,
        )
        ok(
            "visfx snapshot 13 registry + undo khôi phục",
            snap_vfx.exists()
            and len(data_vfx["entries"]) == 13
            and mod.undo_tweak("visfx", runner=fake_runner, snap_path=snap_vfx) is True
            and len(calls) == 14  # 13 reg add + 1 powershell refresh
            and _is_ps_call(calls[-1]),
            f"calls={len(calls)}",
        )
        calls.clear()
        snap_w = Path(td) / "widgets.json"
        mod.snapshot_tweak("widgets", snap_path=snap_w)
        ok(
            "widgets có snapshot đánh dấu nhưng undo báo False (không thể hoàn tác)",
            snap_w.exists()
            and mod.undo_tweak("widgets", runner=fake_runner, snap_path=snap_w) is False
            and calls == [],
        )
        calls.clear()
        snap_ai = Path(td) / "windowsai.json"
        mod.snapshot_tweak(
            "windowsai",
            query=lambda p, n: {"exists": False},
            snap_path=snap_ai,
        )
        ai_cmd = " ".join(calls[0]) if calls else ""
        calls.clear()
        ai_ok = mod.undo_tweak("windowsai", runner=fake_runner, snap_path=snap_ai)
        ai_ps = [" ".join(c) for c in calls if c and _is_ps_call(c)]
        ok(
            "undo windowsai chạy script khôi phục service/feature",
            ai_ok is True
            and any(
                "WSAIFabricSvc" in x and "Enable-WindowsOptionalFeature" in x
                for x in ai_ps
            ),
            ai_cmd[:80],
        )
        orig_undo_fn = mod.undo_tweak
        orig_has_snap = mod.has_tweak_snapshot
        try:
            mod.has_tweak_snapshot = lambda tid: tid == "windowsai"
            mod.undo_tweak = lambda tid: True
            br_ai = mod.bridge_handle(
                {"cmd": "undo_tweaks", "args": {"ids": ["windowsai"]}}
            )
        finally:
            mod.undo_tweak = orig_undo_fn
            mod.has_tweak_snapshot = orig_has_snap
        ok(
            "undo_tweaks báo windowsai là hoàn tác một phần (không ok=true)",
            br_ai.get("ok") is False
            and br_ai["results"][0].get("ok") is False
            and br_ai["results"][0].get("partial") is True
            and "Store" in br_ai["results"][0].get("error", ""),
            str(br_ai),
        )
        snap_t = Path(td) / "timeout.json"
        snap_t.write_text(
            json.dumps(
                {
                    "tid": "menu",
                    "entries": [
                        {
                            "path": r"HKCU\Software\ToolboxTest",
                            "name": "Y",
                            "type": "REG_SZ",
                            "value": "v",
                            "old": {"exists": None, "error": "timeout"},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        calls.clear()
        timeout_ok = mod.undo_tweak("menu", runner=fake_runner, snap_path=snap_t)
        ok(
            "undo old.exists=None (timeout) → không reg delete",
            timeout_ok is False and calls == [],
            str(calls),
        )
        snap_hib = Path(td) / "hiber.json"
        mod.snapshot_tweak(
            "hiber",
            query=lambda p, n: {"exists": True, "type": "REG_DWORD", "value": "1"},
            snap_path=snap_hib,
        )
        calls.clear()
        hib_ok = mod.undo_tweak("hiber", runner=fake_runner, snap_path=snap_hib)
        hib_ps = [" ".join(c) for c in calls if c and _is_ps_call(c)]
        ok(
            "undo hiber bật lại powercfg /hibernate on",
            hib_ok is True and any("/hibernate on" in x for x in hib_ps),
            str(hib_ps),
        )
        ok(
            "reg delete giá trị vắng mặt (rc=1 unable to find) là no-op OK",
            mod._reg_delete_is_noop(
                ["reg", "delete", r"HKCU\X", "/v", "Y", "/f"],
                1,
                "ERROR: The system was unable to find the specified registry key or value.",
            )
            is True,
        )
        ok(
            "verify_package_signature từ chối chữ ký/cert rác",
            mod.verify_package_signature(b"x", "!!!not-base64!!!", b"bad")
            == (False, ""),
        )
        ok(
            "_ytdlp_version FileNotFoundError/OSError → '' (hỏng, không phải None)",
            mod._ytdlp_version(
                {"yt_dlp": str(Path(td) / "missing-ytdlp.exe")},
                lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()),
            )
            == ""
            and mod._ytdlp_version(
                {"yt_dlp": str(Path(td) / "missing-ytdlp.exe")},
                lambda *a, **k: (_ for _ in ()).throw(OSError(193, "bad exe")),
            )
            == "",
        )
        ok(
            "_safe_rel_path chặn tên thiết bị/ký tự cấm",
            all(
                mod._safe_rel_path(x) == ""
                for x in [
                    "CON",
                    "CON .txt",
                    "conin$",
                    "CONOUT$",
                    "COM1",
                    "LPT¹",
                    "a<b",
                    'a"b',
                ]
            ),
        )
        ok(
            "vnu_classify_login_state chặn URL ngoài vnu.edu.vn",
            mod.vnu_classify_login_state(
                {
                    "url": "https://evil.example/login",
                    "readyState": "complete",
                    "hasLoginForm": True,
                    "token": "tok",
                }
            )[0]
            == "blocked_domain",
        )
        vu_bad = mod.bridge_handle(
            {"cmd": "vnu_open_url", "args": {"url": "https://evil.example/x"}}
        )
        vu_http = mod.bridge_handle(
            {"cmd": "vnu_open_url", "args": {"url": "http://dangkyhoc.vnu.edu.vn/x"}}
        )
        ok(
            "vnu_open_url chỉ cho HTTPS *.vnu.edu.vn",
            vu_bad.get("ok") is False and vu_http.get("ok") is False,
            str((vu_bad, vu_http)),
        )
        ok(
            "_vnu_url_allowed chặn backslash/userinfo/control/port xấu",
            all(
                mod._vnu_url_allowed(x) is False
                for x in [
                    "https://evil.com\\@vnu.edu.vn/x",
                    "https://vnu.edu.vn@evil.com/x",
                    "https://vnu.edu.vn:bad/x",
                    "https://vnu.edu.vn/\x01",
                    "https://evil.com/vnu.edu.vn",
                ]
            ),
        )
        ok(
            "VNU about:blank/edge:// là trạng thái trung gian (không blocked oan)",
            mod.vnu_classify_login_state(
                {
                    "url": "about:blank",
                    "readyState": "loading",
                    "hasLoginForm": False,
                }
            )[0]
            == "unknown"
            and mod.vnu_classify_login_state(
                {
                    "url": "edge://newtab/",
                    "readyState": "complete",
                    "hasLoginForm": False,
                }
            )[0]
            == "unknown",
        )
        denied = mod._reg_query_value(
            r"HKCU\Software\ToolboxTest",
            "X",
            runner=lambda argv, timeout=60: (1, "ERROR: Access is denied."),
        )
        ok(
            "_reg_query_value Access denied → exists None (không đoán không tồn tại)",
            denied.get("exists") is None,
            str(denied),
        )
        weird = mod._reg_query_value(
            r"HKCU\Software\ToolboxTest",
            "X",
            runner=lambda argv, timeout=60: (0, "unexpected output"),
        )
        ok(
            "_reg_query_value rc=0 không parse được → exists None",
            weird.get("exists") is None,
            str(weird),
        )
        ok(
            "VNU chrome-error/edge-error là trạng thái trung gian",
            mod.vnu_classify_login_state(
                {"url": "chrome-error://chromewebdata/", "readyState": "complete"}
            )[0]
            == "unknown"
            and mod.vnu_classify_login_state(
                {"url": "edge-error://edgewebdata/", "readyState": "complete"}
            )[0]
            == "unknown",
        )
        ok(
            "VNU captcha/validation không bị báo nhầm bad_credentials",
            mod.vnu_classify_login_state(
                {
                    "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                    "error": "Mã xác thực không hợp lệ",
                }
            )[0]
            == "unknown"
            and mod.vnu_classify_login_state(
                {
                    "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                    "error": "Sai tên truy cập hoặc mật khẩu không đúng",
                }
            )[0]
            == "bad_credentials",
        )
        prev_ov = os.environ.get("TOOLBOX_ALLOW_UPDATE_OVERRIDE")
        prev_u = os.environ.get("TOOLBOX_UPDATE_URL")
        prev_s = os.environ.get("TOOLBOX_UPDATE_SIGNER")
        try:
            os.environ.pop("TOOLBOX_ALLOW_UPDATE_OVERRIDE", None)
            os.environ["TOOLBOX_UPDATE_URL"] = "https://evil.example/update.json"
            os.environ["TOOLBOX_UPDATE_SIGNER"] = "DEADBEEF"
            ok(
                "override URL/signer bị bỏ qua ở bản release",
                mod._update_manifest_url() == mod.DEFAULT_UPDATE_URL
                and mod._update_signer() == mod.DEFAULT_UPDATE_SIGNER.upper(),
            )
            os.environ["TOOLBOX_ALLOW_UPDATE_OVERRIDE"] = "1"
            ok(
                "override URL/signer chỉ hoạt động khi bật cờ test",
                mod._update_manifest_url() == "https://evil.example/update.json"
                and mod._update_signer() == "DEADBEEF",
            )
            orig_dev = mod.DEV_UPDATE_OVERRIDE
            try:
                mod.DEV_UPDATE_OVERRIDE = False
                ok(
                    "bundle release DEV_UPDATE_OVERRIDE=False bỏ qua env override",
                    mod._update_override_allowed() is False
                    and mod._update_manifest_url() == mod.DEFAULT_UPDATE_URL
                    and mod._update_signer() == mod.DEFAULT_UPDATE_SIGNER.upper(),
                )
            finally:
                mod.DEV_UPDATE_OVERRIDE = orig_dev
        finally:
            if prev_ov is None:
                os.environ.pop("TOOLBOX_ALLOW_UPDATE_OVERRIDE", None)
            else:
                os.environ["TOOLBOX_ALLOW_UPDATE_OVERRIDE"] = prev_ov
            if prev_u is None:
                os.environ.pop("TOOLBOX_UPDATE_URL", None)
            else:
                os.environ["TOOLBOX_UPDATE_URL"] = prev_u
            if prev_s is None:
                os.environ.pop("TOOLBOX_UPDATE_SIGNER", None)
            else:
                os.environ["TOOLBOX_UPDATE_SIGNER"] = prev_s
        good_mas = b"demo mas script"
        orig_mas_sha = mod.MAS_SCRIPT_SHA256
        try:
            mod.MAS_SCRIPT_SHA256 = hashlib.sha256(good_mas).hexdigest()
            ok(
                "verify_mas_script fail-closed theo SHA-256",
                mod._verify_mas_script(good_mas)[0] is True
                and mod._verify_mas_script(good_mas + b"!")[0] is False
                and mod._verify_mas_script(b"")[0] is False,
            )
        finally:
            mod.MAS_SCRIPT_SHA256 = orig_mas_sha
        ok(
            "MAS_SCRIPT_SHA256 là hash sha256 64 hex",
            len(mod.MAS_SCRIPT_SHA256) == 64
            and all(c in "0123456789abcdef" for c in mod.MAS_SCRIPT_SHA256),
        )
        h1 = "a" * 64
        h2 = "b" * 64
        sample_html = (
            '<clipboard-copy aria-label="Copy to clipboard digest for Toolbox.exe" '
            'type="button" value="sha256:%s">'
            '<clipboard-copy aria-label="Copy to clipboard digest for Toolbox-update.zip" '
            'type="button" value="sha256:%s">'
        ) % (h1, h2)
        parsed_html = mod._update_from_github_release(
            mod._parse_github_expanded_assets(
                sample_html, "venhladamz-star", "toobox", "v9.9.9"
            )
        )
        ok(
            "fallback GitHub HTML parse đúng tag + digest asset",
            parsed_html["latest"] == "9.9.9"
            and parsed_html["sha256"] == h1
            and parsed_html["package_sha256"] == h2
            and parsed_html["url"].endswith("/v9.9.9/Toolbox.exe"),
            str(parsed_html),
        )
        argv_ps = mod._resolve_argv(["powershell", "-NoProfile", "-Command", "x"])
        argv_reg = mod._resolve_argv(["reg", "query", "HKCU\\Software"])
        argv_other = mod._resolve_argv(["notepad.exe", "a.txt"])
        ok(
            "_resolve_argv ??a tool h? th?ng v? System32, gi? nguy?n tool kh?c",
            argv_ps[0].lower().endswith("powershell.exe")
            and "system32" in argv_ps[0].lower()
            and argv_reg[0].lower().endswith("reg.exe")
            and "system32" in argv_reg[0].lower()
            and argv_other == ["notepad.exe", "a.txt"],
            str((argv_ps[:1], argv_reg[:1], argv_other[:1])),
        )
        with tempfile.TemporaryDirectory() as td_ar:
            p_ar = Path(td_ar) / "x.txt"
            p_ar.write_text("ok", encoding="utf-8")
            mod._assert_no_reparse(p_ar)
            ok("_assert_no_reparse cho ph?p ???ng d?n th??ng", True)
        with tempfile.TemporaryDirectory() as td_bom:
            p_bom = Path(td_bom) / "bom.html"
            p_bom.write_bytes(b"\xff\xfe" + "Xin ch\u00e0o".encode("utf-16-le"))
            p_bom32 = Path(td_bom) / "bom32.html"
            p_bom32.write_bytes(
                b"\xff\xfe\x00\x00" + "Xin ch\u00e0o".encode("utf-32-le")
            )
            ok(
                "_read_text_auto doc UTF-16/UTF-32 BOM",
                mod._read_text_auto(p_bom) == "Xin ch\u00e0o"
                and mod._read_text_auto(p_bom32) == "Xin ch\u00e0o",
            )
        app_url_bad = False
        try:
            mod._validate_app_download_url(
                "https://evil.com\\@www.videolan.org/x.exe",
                "https://www.videolan.org/vlc/",
            )
        except mod.AppSourceError:
            app_url_bad = True
        ok(
            "_validate_app_download_url chặn backslash/userinfo",
            app_url_bad,
        )
        snap_keep = Path(td) / "keep.json"
        mod.snapshot_tweak(
            "menu",
            query=lambda p, n: {"exists": True, "type": "REG_SZ", "value": "first"},
            snap_path=snap_keep,
        )
        mod.snapshot_tweak(
            "menu",
            query=lambda p, n: {"exists": True, "type": "REG_SZ", "value": "second"},
            snap_path=snap_keep,
        )
        kept = json.loads(snap_keep.read_text(encoding="utf-8"))
        ok(
            "snapshot_tweak giữ old gốc khi apply lần 2",
            bool(kept.get("entries"))
            and all(e["old"].get("value") == "first" for e in kept["entries"]),
        )
        act_ops = [op[1] for op in mod.tweak_ops("activity") if op[0] == "run"]
        ok(
            "activity tweak đặt EnableActivityFeed=0",
            any(
                "EnableActivityFeed" in a and "/d" in a and a[a.index("/d") + 1] == "0"
                for a in act_ops
            ),
            str(act_ops[:2]),
        )
        oh_dir = Path(td) / "ohook"
        (oh_dir / "Office16").mkdir(parents=True)
        (oh_dir / "Office16" / "sppc.dll").write_bytes(b"MZ" + b"x" * 100)
        ok(
            "find_ohook_sppc bỏ qua None/Unknown (allowlist NotSigned/HashMismatch)",
            mod.find_ohook_sppc([str(oh_dir)], sig_check=lambda _p: None) == ""
            and mod.find_ohook_sppc([str(oh_dir)], sig_check=lambda _p: "Unknown")
            == "",
        )
        http_bad = False
        try:
            mod._validate_remote_url("http://example.com/update.json")
        except RuntimeError:
            http_bad = True
        ok(
            "_validate_remote_url chặn http ngoài loopback, cho https",
            http_bad
            and mod._validate_remote_url("https://example.com/update.json")
            == "https://example.com/update.json",
        )
        ddir = Path(td) / "download_apps_keep"
        ddir.mkdir()
        old_file = ddir / "Test.exe"
        old_file.write_bytes(b"old-installer")
        (ddir / "Test.exe.sha256").write_text("00" * 32, encoding="utf-8")

        def fail_fetch(*a, **k):
            raise IOError("mat mang")

        res_keep = mod.download_apps(
            [{"key": "t", "name": "Test", "file": "Test.exe"}],
            str(ddir),
            fetch=fail_fetch,
            resolve=lambda app: "https://example.com/Test.exe",
        )
        ok(
            "download_apps lỗi tải giữ lại file cũ (không xoá dest)",
            old_file.read_bytes() == b"old-installer"
            and bool(res_keep.get("failed"))
            and not res_keep.get("ok"),
            str(res_keep),
        )

    # WinUtil actions: temp cleanup, NTP, disk cleanup (runner/spawn giả)
    with tempfile.TemporaryDirectory() as td:
        Path(td, "a.tmp").write_text("x", encoding="utf-8")
        Path(td, "sub").mkdir()
        Path(td, "sub", "b.bin").write_text("x", encoding="utf-8")
        Path(td, "remoteIpMoProxy_keep.dll").write_text("x", encoding="utf-8")
        ok_a, msg_a = mod.run_tweak_action("temp_cleanup", temp_dirs=[td])
        ok(
            "temp_cleanup xoá file tạm, giữ remoteIpMoProxy_*",
            ok_a is True
            and not Path(td, "a.tmp").exists()
            and not Path(td, "sub").exists()
            and Path(td, "remoteIpMoProxy_keep.dll").exists()
            and "2" in msg_a,
            msg_a,
        )
    action_calls = []

    def fake_action_runner(argv, timeout=60):
        action_calls.append((argv, timeout))
        return (0, "ok")

    ok_ntp, msg_ntp = mod.run_tweak_action("ntp_pool", runner=fake_action_runner)
    ok(
        "ntp_pool gọi w32tm pool.ntp.org",
        ok_ntp is True and any("pool.ntp.org" in " ".join(a[0]) for a in action_calls),
        str(action_calls),
    )
    spawned = []
    action_calls.clear()
    ok_disk, _ = mod.run_tweak_action(
        "disk_cleanup",
        runner=fake_action_runner,
        spawn=lambda argv: spawned.append(argv),
    )
    ok(
        "disk_cleanup chạy DISM ResetBase + mở cleanmgr",
        ok_disk is True
        and any("StartComponentCleanup" in " ".join(a[0]) for a in action_calls)
        and spawned == [["cleanmgr.exe", "/d", "C:", "/VERYLOWDISK"]],
        str((action_calls, spawned)),
    )
    ms_spawn = []
    ok_ms, _ = mod.run_tweak_action(
        "msconfig", spawn=lambda argv: ms_spawn.append(argv)
    )
    ok(
        "msconfig action mở msconfig.exe",
        ok_ms is True and ms_spawn == [["msconfig.exe"]],
        str(ms_spawn),
    )
    ev_act = []
    orig_run_action = mod.run_tweak_action
    try:
        mod.run_tweak_action = lambda aid, log=None, **k: (
            log("✓ demo", "ok") if log else None,
            (True, "demo ok"),
        )[1]
        mod._bridge_dispatch_stream("tweak_action", {"id": "ntp_pool"}, ev_act.append)
    finally:
        mod.run_tweak_action = orig_run_action
    ok(
        "bridge stream tweak_action phát line + done",
        ev_act
        and ev_act[0].get("event") == "line"
        and ev_act[-1].get("event") == "done"
        and ev_act[-1].get("ok") is True,
        str(ev_act),
    )

    # System Restore: list + apply (runner giả, không đụng hệ thống thật)
    rp_calls = []

    def fake_rp_runner(argv, timeout=60):
        rp_calls.append(argv)
        return (
            0,
            json.dumps(
                [
                    {
                        "seq": 12,
                        "description": "Trước khi cài driver",
                        "time": "2026-12-30 09:00:00",
                    },
                    {
                        "seq": 11,
                        "description": "Toolbox",
                        "time": "2026-12-29 08:00:00",
                    },
                ]
            ),
        )

    pts = mod.list_restore_points(runner=fake_rp_runner)
    ok(
        "list_restore_points parse",
        len(pts) == 2
        and pts[0]["seq"] == 12
        and pts[0]["description"] == "Trước khi cài driver"
        and pts[1]["seq"] == 11
        and "Get-ComputerRestorePoint" in " ".join(rp_calls[0]),
    )
    ok(
        "list_restore_points rỗng",
        mod.list_restore_points(runner=lambda a, timeout=60: (0, "[]")) == [],
    )
    ok(
        "list_restore_points 1 object",
        len(
            mod.list_restore_points(
                runner=lambda a, timeout=60: (
                    0,
                    json.dumps({"seq": 5, "description": "X", "time": "T"}),
                )
            )
        )
        == 1,
    )
    try:
        mod.list_restore_points(runner=lambda a, timeout=60: (1, "Access denied"))
        ok("list_restore_points báo lỗi quyền", False)
    except RuntimeError as exc:
        ok("list_restore_points báo lỗi quyền", "Admin" in str(exc), str(exc))
    restore_calls = []

    def fake_restore_runner(argv, timeout=60):
        restore_calls.append(argv)
        return (0, "")

    ok(
        "restore_to_point command",
        mod.restore_to_point("12", runner=fake_restore_runner) is True,
    )
    ok(
        "restore_to_point gọi Restore-Computer đúng seq",
        "Restore-Computer -RestorePoint 12 -Confirm:$false"
        in " ".join(restore_calls[0]),
    )
    bad_ok = True
    for bad in (0, "abc", -1):
        try:
            mod.restore_to_point(bad, runner=fake_restore_runner)
            bad_ok = False
        except ValueError:
            pass
    ok("restore_to_point chặn seq không hợp lệ", bad_ok)
    orig_is_admin = mod._is_admin
    try:
        mod._is_admin = lambda: False
        try:
            mod.restore_to_point(1)
            ok("restore_to_point(yêu cầu Admin)", False)
        except RuntimeError as exc:
            ok("restore_to_point yêu cầu Admin", "Admin" in str(exc), str(exc))
    finally:
        mod._is_admin = orig_is_admin
    del_calls = []

    def fake_remover(seq):
        del_calls.append(seq)
        return 0

    d_ok, d_msg = mod.delete_restore_point(7, remover=fake_remover)
    ok(
        "delete_restore_point gọi SRRemoveRestorePoint đúng seq",
        d_ok is True and "#7" in d_msg and del_calls == [7],
        str((d_ok, d_msg, del_calls)),
    )
    for bad in (0, "abc", -3):
        try:
            mod.delete_restore_point(bad, remover=fake_remover)
            ok("delete_restore_point chặn seq không hợp lệ", False)
        except ValueError:
            ok("delete_restore_point chặn seq không hợp lệ", True)
            break
    try:
        mod.delete_restore_point(7, remover=lambda seq: 5)
        ok("delete_restore_point báo lỗi quyền", False)
    except RuntimeError as exc:
        ok("delete_restore_point báo lỗi quyền", "Admin" in str(exc), str(exc))
    try:
        mod.delete_restore_point(7, remover=lambda seq: 1168)
        ok("delete_restore_point mã Windows lỗi", False)
    except RuntimeError as exc:
        ok(
            "delete_restore_point mã Windows lỗi",
            "không tìm thấy" in str(exc) and "1168" in str(exc),
            str(exc),
        )
    try:
        mod.delete_restore_point(7, remover=lambda seq: None)
        ok("delete_restore_point kết quả rỗng → lỗi", False)
    except RuntimeError as exc:
        ok("delete_restore_point kết quả rỗng → lỗi", True, str(exc))
    # srclient.dll phải export SRRemoveRestorePoint (kiểm tra không gọi hàm)
    try:
        _dll = ctypes.WinDLL("srclient.dll")
        _fn = _dll.SRRemoveRestorePoint
        has_fn = _fn is not None
    except Exception:
        has_fn = False
    ok("srclient.dll export SRRemoveRestorePoint", has_fn)
    try:
        mod._is_admin = lambda: False
        try:
            mod.delete_restore_point(1)
            ok("delete_restore_point(yêu cầu Admin)", False)
        except RuntimeError as exc:
            ok("delete_restore_point(yêu cầu Admin)", "Admin" in str(exc), str(exc))
    finally:
        mod._is_admin = orig_is_admin

    # Checksum aria2c / ffmpeg (không phụ thuộc file aria2c cài sẵn trên máy)
    ok(
        "aria2c hash ghim hợp lệ + thiếu file → False",
        bool(re.fullmatch(r"[0-9a-f]{64}", mod.ARIA2_SHA256))
        and mod.verify_aria2_file(
            {
                "aria2c": os.path.join(
                    tempfile.gettempdir(), "toolbox-definitely-missing-aria2c.exe"
                )
            }
        )
        is False,
    )
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = tmp / "aria2c.exe"
        payload = b"MZaria2-test-bytes"
        want = hashlib.sha256(payload).hexdigest()
        exe.write_bytes(payload)
        ok(
            "verify_aria2_file khớp hash tùy chỉnh",
            mod.verify_aria2_file({"aria2c": str(exe)}, expected=want) is True,
        )
        ok(
            "verify_aria2_file lệch hash",
            mod.verify_aria2_file({"aria2c": str(exe)}, expected="00" * 32) is False,
        )
        orig_sha = mod.ARIA2_SHA256
        try:
            mod.ARIA2_SHA256 = want
            zip_bytes = io.BytesIO()
            with zipfile.ZipFile(zip_bytes, "w") as zf:
                zf.writestr("x/aria2c.exe", payload)

            def fake_fetch(url, headers, dest, cb=None, timeout=60):
                Path(dest).write_bytes(zip_bytes.getvalue())

            bad = tmp / "bad"
            bad.mkdir()
            (bad / "aria2c.exe").write_bytes(b"broken")
            paths_t = {"aria2c": str(bad / "aria2c.exe")}
            st = mod.ensure_aria2(
                paths_t, log=lambda t, tag="n": None, fetch=fake_fetch
            )
            ok(
                "ensure_aria2 tải lại khi checksum lệch",
                st == "installed" and (bad / "aria2c.exe").read_bytes() == payload,
            )
        finally:
            mod.ARIA2_SHA256 = orig_sha
        fdir = tmp / "ffmpeg"
        fdir.mkdir()
        fbin = fdir / "bin"
        fbin.mkdir()
        fexe = fbin / "ffmpeg.exe"
        fdata = b"fake-ffmpeg-bytes"
        fexe.write_bytes(fdata)
        paths_f = {"ffmpeg_dir": str(fdir), "ffmpeg_exe": str(fexe)}
        ok(
            "_ffmpeg_sha_ok thiếu hash → fail-closed (không TOFU)",
            mod._ffmpeg_sha_ok(paths_f) is False
            and not (fdir / "ffmpeg_sha256.txt").exists(),
        )
        mod._ffmpeg_write_sha(paths_f)
        orig_pin_ff = mod.PINNED_FFMPEG_SHA256
        mod.PINNED_FFMPEG_SHA256 = hashlib.sha256(fdata).hexdigest()
        ok(
            "_ffmpeg_sha_ok khớp sau khi ghi hash đã xác minh",
            mod._ffmpeg_sha_ok(paths_f) is True,
        )
        mod.PINNED_FFMPEG_SHA256 = orig_pin_ff
        fexe.write_bytes(b"tampered")
        ok("_ffmpeg_sha_ok phát hiện file bị sửa", mod._ffmpeg_sha_ok(paths_f) is False)

        # FFmpeg zip đã xác minh nhưng thiếu entry ffmpeg.exe → fail-closed.
        fdir_b = tmp / "ffmpeg_bad"
        (fdir_b / "bin").mkdir(parents=True)
        old_fexe = fdir_b / "bin" / "ffmpeg.exe"
        old_fexe.write_bytes(b"old-ffmpeg")
        paths_b = {"ffmpeg_dir": str(fdir_b), "ffmpeg_exe": str(old_fexe)}
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("ffmpeg-master/bin/ffprobe.exe", b"probe-only")
        zbytes = zbuf.getvalue()
        orig_ff = (
            mod._ffmpeg_remote_etag,
            mod._fetch_to_file,
            mod.github_asset_digest,
            mod.FFMPEG_ZIP_SHA256,
        )

        class _FakeAdapter:
            def _log_to_dl_console(self, text, tag="n"):
                return None

        def fake_ff_fetch(url, headers, dest, on_chunk=None, timeout=60):
            Path(dest).write_bytes(zbytes)
            return len(zbytes)

        try:
            mod._ffmpeg_remote_etag = lambda *a, **k: "etag-new"
            mod._fetch_to_file = fake_ff_fetch
            mod.github_asset_digest = lambda *a, **k: hashlib.sha256(zbytes).hexdigest()
            mod.FFMPEG_ZIP_SHA256 = hashlib.sha256(zbytes).hexdigest()
            ff_res = mod.download_ffmpeg_auto_redirect(_FakeAdapter(), paths_b)
        finally:
            (
                mod._ffmpeg_remote_etag,
                mod._fetch_to_file,
                mod.github_asset_digest,
                mod.FFMPEG_ZIP_SHA256,
            ) = orig_ff
        ok(
            "FFmpeg zip thiếu ffmpeg.exe → fail-closed, không ghi SHA giả",
            ff_res is False
            and old_fexe.read_bytes() == b"old-ffmpeg"
            and not (fdir_b / "ffmpeg_sha256.txt").exists(),
            str((ff_res, old_fexe.read_bytes()[:20])),
        )

        # ensure_deno verify lỗi → xoá file .zip tạm.
        deno_exe = tmp / "deno.exe"

        def fake_deno_fetch(url, headers, dest, on_chunk=None, timeout=60):
            Path(dest).write_bytes(b"bad-deno-zip")

        deno_st = mod.ensure_deno(
            {"deno": str(deno_exe)},
            fetch=fake_deno_fetch,
            verify=lambda p: False,
            version=lambda p: "",
        )
        ok(
            "ensure_deno verify lỗi → xoá .zip/.new tạm",
            deno_st == "failed"
            and not Path(str(deno_exe) + ".zip").exists()
            and not Path(str(deno_exe) + ".new").exists(),
            deno_st,
        )

        reg_timeout = mod._reg_query_value(
            r"HKCU\Software\ToolboxTest",
            "X",
            runner=lambda argv, timeout=60: (1, "Timeout 15s"),
        )
        ok(
            "_reg_query_value timeout → exists None (không đoán là không tồn tại)",
            reg_timeout.get("exists") is None,
            str(reg_timeout),
        )

        page_app = {
            "kind": "page",
            "page": "https://www.videolan.org/vlc/download-windows.html",
            "pattern": r'href="([^"]+)"',
        }
        host_blocked = False
        try:
            mod.resolve_app_url(
                page_app, http_get=lambda u: '<a href="https://evil.example/x.exe">'
            )
        except mod.AppSourceError as exc:
            host_blocked = "miền" in str(exc)
        good_url = mod.resolve_app_url(
            page_app,
            http_get=lambda u: '<a href="//get.videolan.org/vlc/3.0/win64/vlc.exe">',
        )
        ok(
            "resolve_app_url chặn host lạ sau scrape, cho phép subdomain chính thức",
            host_blocked
            and good_url == "https://get.videolan.org/vlc/3.0/win64/vlc.exe",
            f"{host_blocked} {good_url}",
        )

        yp = tmp / "yt-dlp.exe"
        yp.write_bytes(b"x")
        mod._write_tool_sha(yp)
        orig_pin_yt = mod.PINNED_YTDLP_SHA256
        mod.PINNED_YTDLP_SHA256 = hashlib.sha256(b"x").hexdigest()
        fetch_calls = []

        def run_timeout(*_a, **_k):
            raise subprocess.TimeoutExpired("yt-dlp", 30)

        st_t = mod.ensure_ytdlp(
            {"yt_dlp": str(yp)},
            log=lambda *a, **k: None,
            run=run_timeout,
            fetch=lambda *a, **k: fetch_calls.append(1),
        )
        ok(
            "ensure_ytdlp timeout --version → dùng bản hiện tại, không tải lại",
            st_t == "current" and not fetch_calls,
            st_t,
        )
        ev_u = []
        mod._bridge_vnu_login(
            {"url": "file:///C:/Windows/System32/calc.exe", "user": "u", "pw": "p"},
            ev_u.append,
        )
        ok(
            "vnu_login chặn URL không phải http/https",
            bool(ev_u)
            and ev_u[-1].get("ok") is False
            and "http" in ev_u[-1].get("error", ""),
            str(ev_u[-1]) if ev_u else "",
        )
        rc_ps, out_ps, _err_ps = mod._run_cmd(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Write-Output 'Điểm khôi phục tiếng Việt'",
            ],
            timeout=30,
        )
        ok(
            "_run_cmd PowerShell ép UTF-8 (tiếng Việt không thành '?')",
            rc_ps == 0 and "Điểm khôi phục tiếng Việt" in (out_ps or ""),
            repr((rc_ps, out_ps)),
        )

    # ── 2. Bridge thường trú: nhiều request trên 1 tiến trình ─────────────
    print("\n[2] Persistent bridge protocol")
    br = BridgeSession()
    try:
        ms1, lines1 = br.call("ping")
        v = json.loads(lines1[0])
        ok(
            "ping #1",
            v["ok"]
            and v["data"]["version"] == "3.2.15"
            and isinstance(v["data"]["admin"], bool),
            f"{ms1:.0f} ms",
        )
        ms2, lines2 = br.call("ping")
        v2 = json.loads(lines2[0])
        ok(
            "ping #2 (tái sử dụng tiến trình)",
            v2["data"] == v["data"] and ms2 < 100.0,
            f"{ms2:.1f} ms",
        )
        _, lines = br.call("apps")
        apps = json.loads(lines[0])["data"]["apps"]
        ok(
            "apps",
            len(apps) == 16 and all({"key", "name", "group"} <= set(a) for a in apps),
        )
        _, lines = br.call("tweaks")
        tweaks = json.loads(lines[0])["data"]["tweaks"]
        ok(
            "tweaks",
            len(tweaks) == 23
            and tweaks[0]["id"] == "hiber"
            and tweaks[0]["default"] is True
            and all("group" in t for t in tweaks),
        )
        _, lines = br.call("office_sources")
        srcs = json.loads(lines[0])["data"]["sources"]
        ok(
            "office_sources",
            len(srcs) == 4
            and all(
                s["url"].startswith("https://officecdn.microsoft.com/") for s in srcs
            ),
        )
        _, lines = br.call("office_status")
        st = json.loads(lines[0])["data"]
        ok(
            "office_status",
            isinstance(st.get("installed"), bool)
            and isinstance(st.get("checked"), bool),
        )
        ms_w, lines = br.call("windows_status")
        wst = json.loads(lines[0])["data"]
        ok(
            "windows_status",
            isinstance(wst.get("activated"), bool)
            and isinstance(wst.get("checked"), bool),
            f"{ms_w:.0f} ms · checked={wst.get('checked')}",
        )
        _, lines = br.call("vnu_parse", {"text": "T3(5-6) T5(1-2)"})
        rep = json.loads(lines[0])["data"]
        ok("vnu_parse bridge", len(rep["slots"]) == 2 and "2" in rep["report"])
        _, lines = br.call("unknown_cmd")
        u = json.loads(lines[0])
        ok("unknown cmd handled", u["ok"] is True and "error" in u["data"])
        _, lines = br.call("open_path", {"path": ""})
        op = json.loads(lines[0])["data"]
        ok("open_path empty → error", op["ok"] is False)
        _, lines = br.call("open_path", {"path": r"C:\khong-ton-tai-xyz-12345"})
        op2 = json.loads(lines[0])["data"]
        ok("open_path ngoài allowlist → từ chối", op2["ok"] is False)
        _, lines = br.call(
            "vnu_open_url", {"url": "file:///C:/Windows/System32/calc.exe"}
        )
        vu = json.loads(lines[0])["data"]
        ok("vnu_open_url chặn scheme lạ (chỉ http/https)", vu["ok"] is False)
        ms_e, lines = br.call("efi_scan")
        ev = [json.loads(x) for x in lines]
        ok(
            "efi_scan stream + sentinel",
            ev[-1]["event"] == "done" and ev[-1]["ok"] is True,
            f"{ms_e:.0f} ms",
        )
        # stream command lỗi có kiểm soát
        _, lines = br.call("download_start", {"url": ""})
        ev = [json.loads(x) for x in lines]
        ok(
            "download_start thiếu URL",
            ev[-1]["event"] == "done" and ev[-1]["ok"] is False,
        )
        # process vẫn sống sau stream lỗi
        _, lines = br.call("ping")
        ok("bridge sống sau lỗi", json.loads(lines[0])["ok"] is True)
        # VNU import file HTML fixture
        html = """<html><body><table>
        <tr><th>Mã lớp</th><th>Mã HP</th><th>Tên HP</th><th>Số TC</th><th>Thứ</th><th>Tiết</th><th>Phòng</th></tr>
        <tr><td>INT1001-1</td><td>INT1001</td><td>Nhập môn</td><td>3</td><td>T3(5-6)</td><td>5-6</td><td>101</td></tr>
        </table></body></html>"""
        with tempfile.TemporaryDirectory() as td:
            hp = Path(td) / "banglop.html"
            hp.write_text(html, encoding="utf-8")
            _, lines = br.call("vnu_import_table", {"path": str(hp)})
            evs = [json.loads(x) for x in lines]
            ok(
                "vnu_import_table stream",
                any(e.get("event") == "report" for e in evs)
                and evs[-1].get("event") == "done",
            )
    finally:
        br.close()
    ok("bridge thoát sạch khi đóng stdin", br.p.returncode == 0, str(br.p.returncode))

    # ── 3. CLI không Tkinter ─────────────────────────────────────────────
    print("\n[3] Backend không còn Tkinter")
    r = subprocess.run(
        [sys.executable, "-X", "utf8", str(BACKEND)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    ok("CLI không --bridge trả hướng dẫn", r.returncode == 2 and "3.2.15" in r.stdout)
    src = BACKEND.read_text(encoding="utf-8")
    ok("không còn import tkinter", "tkinter" not in src)
    ok(
        "không còn class App (Tk UI)",
        not re.search(r"^class App\b", src, re.M),
    )

    print(f"\nALL PASS ({len(PASS)} tests)")


if __name__ == "__main__":
    main()
