"""Integration tests cho các luồng khó (không cần Admin/không đụng hệ thống thật).

Chạy (từ frontend/): python -B -X utf8 tests/test_integration_flows.py
Bao phủ:
  - VNU auto-login qua Edge CDP thật + mock server local (logged_in + bad_credentials)
  - Import bảng lớp HTML (fixture nhiều lớp, trùng lịch, trùng mã HP)
  - EFI list/hide + Windows Update clean với runner giả (kể cả lỗi rename/restart service)
  - App download Phase A+B: zip portable EVKey, exe wizard, msi (mock Popen/startfile)
  - Office download stream + progress với URL local (monkeypatch nguồn + USERPROFILE)
  - EFI bridge stream events
"""

from __future__ import annotations

import importlib.util
import hashlib
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading

# Test dùng mock server local (127.0.0.1) cho VNU — bật cờ loopback tường minh.
os.environ["TOOLBOX_ALLOW_LOCAL_VNU"] = "1"
import time
import urllib.parse
import zipfile
from http.server import (
    BaseHTTPRequestHandler,
    SimpleHTTPRequestHandler,
    ThreadingHTTPServer,
)
from pathlib import Path

HERE = Path(__file__).resolve().parent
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


def load_backend():
    spec = importlib.util.spec_from_file_location("toolbox_backend_it", BACKEND)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def quiet_server(handler_cls):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ── Mock VNU login server (Edge CDP thật) ───────────────────────────────────
class VnuHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        return

    def _send(self, code, body, ctype="text/html; charset=utf-8", location=None):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/dang-nhap"):
            self._send(200, LOGIN_HTML)
        elif self.path.startswith("/dang-ky"):
            self._send(200, HOME_HTML)
        else:
            self._send(404, "not found")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8", "replace")
        form = urllib.parse.parse_qs(body)
        user = (form.get("LoginName") or [""])[0]
        pw = (form.get("Password") or [""])[0]
        if user == "sv001" and pw == "secret":
            self._send(302, "", location="/dang-ky")
        else:
            self._send(
                200,
                LOGIN_HTML.replace(
                    "<!--ERR-->",
                    '<div class="validation-summary-errors">Sai tên truy cập hoặc mật khẩu không đúng</div>',
                ),
            )


LOGIN_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Đăng nhập</title></head><body>
<h1>Đăng nhập hệ thống</h1>
<!--ERR-->
<form method="post" action="/dang-nhap">
  <input id="LoginName" name="LoginName" type="text">
  <input id="Password" name="Password" type="password">
  <input id="CloudfareTurnstileResponse" name="cf" type="hidden" value="">
  <button type="submit">Đăng nhập</button>
</form>
<script>
setTimeout(function(){
  var t=document.querySelector('#CloudfareTurnstileResponse');
  if(t) t.value='mock-token';
}, 500);
</script>
</body></html>"""

HOME_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Trang chủ</title></head><body>
<h1>Xin chào sv001</h1>
<ul><li>Đăng ký môn học</li><li>Xem thời khóa biểu</li></ul>
</body></html>"""


def test_vnu_login(mod):
    print("\n[1] VNU auto-login qua Edge CDP thật (mock server local)")
    ok("Edge tồn tại", bool(mod._vnu_browser_path()[0]), str(mod._vnu_browser_path()))
    srv = quiet_server(VnuHandler)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    orig_profile = mod._vnu_profile_dir
    try:
        for label, pw, expect in (
            ("đúng mật khẩu", "secret", "logged_in"),
            ("sai mật khẩu", "wrong", "bad_credentials"),
        ):
            prof = Path(tempfile.mkdtemp(prefix="vnu_test_profile_"))
            logs: list[str] = []

            # Dùng profile tạm hoàn toàn cô lập, không đụng session VNU của user.
            mod._vnu_profile_dir = lambda temp=False, _p=str(prof): _p
            try:
                res = mod.vnu_auto_login(
                    base + "/dang-nhap",
                    "sv001",
                    pw,
                    log=logs.append,
                    headless=True,
                    keep_open=False,
                    timeout=45,
                )
            finally:
                mod._vnu_profile_dir = orig_profile
            status = (res or {}).get("status")
            ok(
                f"VNU login {label}",
                status == expect,
                f"status={status} detail={(res or {}).get('detail', '')[:80]}",
            )
            # Dọn profile + đảm bảo không còn process Edge nào của profile test
            time.sleep(0.5)
            shutil.rmtree(prof, ignore_errors=True)
            left = []
            try:
                import psutil

                for p in psutil.process_iter(["pid", "name", "cmdline"]):
                    name = (p.info.get("name") or "").lower()
                    cmd = " ".join(p.info.get("cmdline") or [])
                    if "msedge" in name and "vnu_test_profile" in cmd:
                        left.append(p.info.get("pid"))
            except Exception:
                pass
            ok(f"VNU login {label} — Edge test đã đóng", not left, f"pids={left}")
    finally:
        srv.shutdown()
        srv.server_close()


# ── VNU HTML table import thực tế (fixture nhiều lớp) ────────────────────────
VNU_CLASS_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Chọn môn học toàn trường</title></head><body>
<div id="main"><table class="table table-bordered table-hover" id="courses">
<thead><tr>
  <th>STT</th><th>Mã lớp</th><th>Mã học phần</th><th>Tên học phần</th><th>Số TC</th>
  <th>Lịch học</th><th>Phòng học</th><th>Giảng viên</th>
</tr></thead><tbody>
<tr><td>1</td><td>INT1001-1</td><td>INT1001</td><td>Nhập môn lập trình</td><td>3</td><td>T3(5-6)</td><td>101</td><td>GV. Nguyễn Văn A</td></tr>
<tr><td>2</td><td>INT1001-2</td><td>INT1001</td><td>Nhập môn lập trình</td><td>3</td><td>T5(1-2)</td><td>102</td><td>GV. Trần Thị B</td></tr>
<tr><td>3</td><td>MAT1002-1</td><td>MAT1002</td><td>Giải tích 1</td><td>4</td><td>T3(6-7)</td><td>201</td><td>GV. Lê Văn C</td></tr>
</tbody></table></div></body></html>"""


def test_vnu_import(mod):
    print("\n[2] VNU import bảng lớp HTML")
    recs, warns = mod.vnu_parse_class_table(VNU_CLASS_HTML)
    ok("parse đủ 3 lớp", len(recs) == 3, f"n={len(recs)} warns={warns}")
    ok(
        "parse đúng cột",
        recs[0]["code"] == "INT1001-1"
        and recs[0]["course"] == "INT1001"
        and recs[0]["name"] == "Nhập môn lập trình"
        and recs[0]["credits"] == 3.0
        and recs[0]["room"] == "101"
        and "Nguyễn Văn A" in recs[0]["teacher"]
        and recs[0]["sessions"] == [(3, frozenset({5, 6}))],
        str(recs[0]),
    )
    ok("tổng tín chỉ", mod.vnu_total_credits(recs) == 10.0)
    conflicts = mod.vnu_find_conflicts(recs)
    ok(
        "phát hiện trùng lịch T3 tiết 6",
        len(conflicts) == 1
        and conflicts[0]["weekday"] == 3
        and conflicts[0]["periods"] == frozenset({6}),
        str(conflicts),
    )
    dups = mod.vnu_find_duplicate_courses(recs)
    ok(
        "phát hiện trùng mã HP INT1001",
        len(dups) == 1
        and dups[0]["course"] == "INT1001"
        and set(dups[0]["codes"]) == {"INT1001-1", "INT1001-2"},
    )
    grid = mod.vnu_weekly_grid(recs)
    ok(
        "lưới tuần",
        grid[(3, 5)][0]["code"] == "INT1001-1"
        and grid[(3, 6)]
        and grid[(5, 1)][0]["code"] == "INT1001-2",
    )
    report = mod.vnu_format_report(recs) + "\n\n" + mod.vnu_format_week_grid(recs)
    ok(
        "report có tổng kết",
        "Đã chọn 3 lớp" in report and "10 tín chỉ" in report and "INT1001" in report,
    )
    # stream handler _bridge_vnu_import
    events = []
    with tempfile.TemporaryDirectory() as td:
        hp = Path(td) / "banglop.html"
        hp.write_text(VNU_CLASS_HTML, encoding="utf-8")
        mod._bridge_vnu_import({"path": str(hp)}, events.append)
    ev_done = events[-1]
    rep = next((e for e in events if e.get("event") == "report"), None)
    ok(
        "_bridge_vnu_import stream",
        ev_done.get("event") == "done"
        and ev_done.get("ok") is True
        and rep
        and rep.get("count") == 3
        and "Đã chọn 3 lớp" in rep.get("text", ""),
    )
    # file rỗng → lỗi thân thiện
    events = []
    with tempfile.TemporaryDirectory() as td:
        hp = Path(td) / "empty.html"
        hp.write_text("<html><body>Không có bảng</body></html>", encoding="utf-8")
        mod._bridge_vnu_import({"path": str(hp)}, events.append)
    ok(
        "_bridge_vnu_import file rỗng",
        events[-1].get("ok") is False
        and "Không đọc được lớp nào" in events[-1].get("error", ""),
    )


# ── EFI + Windows Update (mock runner) ───────────────────────────────────────
def test_system_mocks(mod):
    print("\n[3] EFI & Windows Update — logic với runner giả")
    calls = []

    def fake_scan_runner(argv, timeout=60):
        calls.append(argv)
        if "-Command" not in argv:
            return (1, "bad")
        return (0, "E|EFI|Disk 0|Partition 1\nR|Recovery|Disk 0|Partition 4\nrac\n")

    ok_scan, items = mod.list_efi_partitions(runner=fake_scan_runner, sysdrive="C:")
    ok(
        "list_efi_partitions parse",
        ok_scan
        and len(items) == 2
        and items[0]
        == {"letter": "E", "type": "EFI", "disk": "Disk 0", "part": "Partition 1"},
        str(items),
    )
    ok(
        "list_efi_partitions rc!=0 → False",
        mod.list_efi_partitions(runner=lambda a, timeout=60: (1, "")) == (False, []),
    )

    hide_calls = []

    def fake_hide_runner(argv, timeout=30):
        hide_calls.append(argv)
        return (0, "ok") if argv[1] == "E:" else (1, "denied")

    logs = []
    n_ok, n_fail = mod.hide_partitions(
        items, runner=fake_hide_runner, log=lambda t, tag="n": logs.append((t, tag))
    )
    ok(
        "hide_partitions (1 ok, 1 fail)",
        (n_ok, n_fail) == (1, 1)
        and hide_calls == [["mountvol", "E:", "/D"], ["mountvol", "R:", "/D"]]
        and any("Không ẩn được ổ R" in t for t, _ in logs),
    )

    wu_calls = []

    def fake_wu_runner(argv, timeout=60):
        wu_calls.append(argv)
        return (0, "ok")

    wu_logs = []
    ok_wu, msg = mod.clean_update_cache(
        runner=fake_wu_runner,
        log=lambda t, tag="n": wu_logs.append((t, tag)),
        isdir=lambda p: p.endswith("SoftwareDistribution") or p.endswith("catroot2"),
        windir=r"C:\WinTest",
    )
    names = [c[:3] for c in wu_calls]
    ok(
        "clean_update_cache thành công",
        ok_wu
        and "thành công" in msg
        and names
        == [
            ["net", "stop", "wuauserv"],
            ["net", "stop", "bits"],
            ["net", "stop", "cryptsvc"],
            ["cmd", "/c", "ren"],
            ["cmd", "/c", "ren"],
            ["net", "start", "cryptsvc"],
            ["net", "start", "bits"],
            ["net", "start", "wuauserv"],
        ],
        f"{len(wu_calls)} lệnh",
    )
    ok(
        "clean_update_cache không có .old → không rd",
        not any(c[:3] == ["cmd", "/c", "rd"] for c in wu_calls),
    )
    wu_calls.clear()
    ok_wu_old, _ = mod.clean_update_cache(
        runner=fake_wu_runner,
        isdir=lambda p: True,
        windir=r"C:\WinTest",
    )
    rd_idx = [i for i, c in enumerate(wu_calls) if c[:3] == ["cmd", "/c", "rd"]]
    ren_idx = [i for i, c in enumerate(wu_calls) if c[:3] == ["cmd", "/c", "ren"]]
    ok(
        "clean_update_cache có .old → rd trước ren",
        ok_wu_old
        and len(rd_idx) == 2
        and len(ren_idx) == 2
        and rd_idx[0] < ren_idx[0] < rd_idx[1] < ren_idx[1],
    )

    def fake_wu_runner_fail(argv, timeout=60):
        wu_calls.append(argv)
        if argv[:3] == ["cmd", "/c", "ren"]:
            return (1, "file in use")
        return (0, "ok")

    wu_calls.clear()
    ok_wu2, msg2 = mod.clean_update_cache(
        runner=fake_wu_runner_fail,
        isdir=lambda p: True,
        windir=r"C:\WinTest",
    )
    starts = [c for c in wu_calls if c[:2] == ["net", "start"]]
    ok(
        "clean_update_cache rename lỗi vẫn start lại service",
        (not ok_wu2) and "FAIL" in msg2 and len(starts) == 3,
        msg2,
    )

    # _bridge_efi với mock list/hide
    orig_list, orig_hide = mod.list_efi_partitions, mod.hide_partitions
    ev: list[dict] = []
    try:
        mod.list_efi_partitions = lambda: (True, items)
        mod.hide_partitions = lambda its, log=None: (2, 0)
        mod._bridge_efi(ev.append, True)
    finally:
        mod.list_efi_partitions, mod.hide_partitions = orig_list, orig_hide
    ok(
        "_bridge_efi stream hide",
        ev[-1].get("event") == "done"
        and ev[-1].get("ok") is True
        and ev[-1].get("hidden") == 2
        and any("Đã ẩn 2/2" in e.get("text", "") for e in ev),
    )


# ── App download + Phase B install (mock HTTP + mock Popen/startfile) ────────
def test_app_install(mod):
    print("\n[4] App download + Phase B (mock HTTP, Popen, startfile)")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        www = root / "www"
        www.mkdir()
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("x64/EVKey64.exe", b"MZfake-portable")
        (www / "EVKey.zip").write_bytes(zbuf.getvalue())
        (www / "TestApp.exe").write_bytes(b"MZfake-installer")
        (www / "TestApp.msi").write_bytes(b"MSIfake")

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(www), **kw)

            def log_message(self, *_a):
                return

        srv = quiet_server(Handler)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        dest = root / "apps"
        apps = [
            {
                "key": "evkey",
                "name": "EVKey (test)",
                "group": "input",
                "kind": "direct",
                "file": "EVKey.zip",
                "url": base + "/EVKey.zip",
                "zip": True,
                "run": "x64/EVKey64.exe",
            },
            {
                "key": "exeapp",
                "name": "ExeApp",
                "group": "tools",
                "kind": "direct",
                "file": "TestApp.exe",
                "url": base + "/TestApp.exe",
            },
            {
                "key": "msiapp",
                "name": "MsiApp",
                "group": "tools",
                "kind": "direct",
                "file": "TestApp.msi",
                "url": base + "/TestApp.msi",
            },
        ]
        orig = (
            mod.APP_SOURCES,
            mod.apps_download_dir,
            mod.os.startfile,
            mod.authenticode_status,
            mod.subprocess.Popen,
        )
        started, popened = [], []

        class FakeProc:
            def __init__(self, args, *a, **kw):
                popened.append(args)

            def wait(self, timeout=None):
                return 0

        try:
            mod.APP_SOURCES = apps
            mod.apps_download_dir = lambda: str(dest)
            mod.os.startfile = lambda p: started.append(p)
            mod.authenticode_status = lambda p: "Valid"
            mod.subprocess.Popen = lambda args, *a, **kw: FakeProc(args, *a, **kw)
            events = []
            mod._bridge_app_download(
                {"keys": ["evkey", "exeapp", "msiapp"]}, events.append
            )
            # Chữ ký không Valid → tuyệt đối không chạy installer/portable.
            mod.authenticode_status = lambda p: "HashMismatch"
            started_before = list(started)
            popened_before = list(popened)
            events_bad = []
            mod._bridge_app_download(
                {"keys": ["evkey", "exeapp", "msiapp"]}, events_bad.append
            )
            # Lỗi mở installer ở Phase B phải tính vào failed (không báo ok=true).
            mod.authenticode_status = lambda p: "Valid"

            def _popen_boom(*a, **kw):
                raise OSError("boom-installer")

            mod.subprocess.Popen = _popen_boom
            events_err = []
            mod._bridge_app_download({"keys": ["exeapp"]}, events_err.append)
        finally:
            (
                mod.APP_SOURCES,
                mod.apps_download_dir,
                mod.os.startfile,
                mod.authenticode_status,
                mod.subprocess.Popen,
            ) = orig
            srv.shutdown()
            srv.server_close()
        done_bad = events_bad[-1]
        ok(
            "app_download chặn installer/portable khi chữ ký không Valid",
            done_bad.get("event") == "done"
            and done_bad.get("ok") is False
            and done_bad.get("failed_count") == 3
            and started == started_before
            and popened == popened_before,
            str(done_bad),
        )
        done_err = events_err[-1]
        ok(
            "app_download lỗi mở installer Phase B → failed, không ok=true",
            done_err.get("event") == "done"
            and done_err.get("ok") is False
            and done_err.get("ok_count") == 0
            and done_err.get("failed_count") == 1
            and "boom-installer" in done_err.get("error", ""),
            str(done_err),
        )
        done = events[-1]
        ok(
            "app_download done ok",
            done.get("event") == "done"
            and done.get("ok") is True
            and done.get("ok_count") == 3,
            str(done),
        )
        target = str(dest / "evkey" / "x64" / "EVKey64.exe")
        ok(
            "EVKey zip giải nén + mở đúng file",
            (dest / "evkey" / "x64" / "EVKey64.exe").exists() and started == [target],
            f"started={started}",
        )
        ok(
            "installer exe chạy trực tiếp, msi qua msiexec",
            len(popened) == 2
            and popened[0] == [str(dest / "TestApp.exe")]
            and len(popened[1]) == 3
            and os.path.basename(popened[1][0]).lower() == "msiexec.exe"
            and popened[1][1:] == ["/i", str(dest / "TestApp.msi")],
            str(popened),
        )
        ok(
            "log Phase B có đủ",
            any("portable" in e.get("text", "") for e in events)
            and any("Mở cài đặt ExeApp" in e.get("text", "") for e in events)
            and any("File cài nằm ở" in e.get("text", "") for e in events),
        )

        # Lỗi 1 app không chặn app khác
        with tempfile.TemporaryDirectory() as td2:
            root2 = Path(td2)
            www2 = root2 / "www"
            www2.mkdir()
            (www2 / "Good.exe").write_bytes(b"MZgood")

            class Handler2(SimpleHTTPRequestHandler):
                def __init__(self, *a, **kw):
                    super().__init__(*a, directory=str(www2), **kw)

                def log_message(self, *_a):
                    return

            srv2 = quiet_server(Handler2)
            base2 = f"http://127.0.0.1:{srv2.server_address[1]}"
            apps2 = [
                {
                    "key": "bad",
                    "name": "Bad",
                    "group": "tools",
                    "kind": "direct",
                    "file": "Missing.exe",
                    "url": base2 + "/Missing.exe",
                },
                {
                    "key": "good",
                    "name": "Good",
                    "group": "tools",
                    "kind": "direct",
                    "file": "Good.exe",
                    "url": base2 + "/Good.exe",
                },
            ]
            dest2 = root2 / "apps"
            orig = (
                mod.APP_SOURCES,
                mod.apps_download_dir,
                mod.authenticode_status,
                mod.subprocess.Popen,
            )
            popened2 = []

            class FakeProc2:
                def __init__(self, args, *a, **kw):
                    popened2.append(args)

                def wait(self, timeout=None):
                    return 0

            try:
                mod.APP_SOURCES = apps2
                mod.apps_download_dir = lambda: str(dest2)
                mod.authenticode_status = lambda p: "Valid"
                mod.subprocess.Popen = lambda args, *a, **kw: FakeProc2(args, *a, **kw)
                ev2 = []
                mod._bridge_app_download({"keys": ["bad", "good"]}, ev2.append)
            finally:
                (
                    mod.APP_SOURCES,
                    mod.apps_download_dir,
                    mod.authenticode_status,
                    mod.subprocess.Popen,
                ) = orig
                srv2.shutdown()
                srv2.server_close()
            ok(
                "app lỗi 1 cái không dừng app khác",
                ev2[-1].get("ok") is False
                and ev2[-1].get("ok_count") == 1
                and ev2[-1].get("failed_count") == 1
                and popened2 == [[str(dest2 / "Good.exe")]],
                str(ev2[-1]),
            )


# ── Office download stream ───────────────────────────────────────────────────
def test_office_download(mod):
    print("\n[5] Office download stream (mock HTTP + USERPROFILE tạm)")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        www = root / "www"
        www.mkdir()
        payload = os.urandom(70000)
        (www / "OfficeTest.img").write_bytes(payload)

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(www), **kw)

            def log_message(self, *_a):
                return

        srv = quiet_server(Handler)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        (root / "Desktop").mkdir()
        orig_sources = mod.OFFICE_SOURCES
        orig_profile = os.environ.get("USERPROFILE")
        try:
            mod.OFFICE_SOURCES = dict(orig_sources)
            mod.OFFICE_SOURCES["test"] = {
                "key": "test",
                "name": "Office Test",
                "file": "OfficeTest.img",
                "url": base + "/OfficeTest.img",
            }
            os.environ["USERPROFILE"] = str(root)
            events = []
            mod._bridge_office_download("test", events.append)
        finally:
            mod.OFFICE_SOURCES = orig_sources
            if orig_profile is None:
                os.environ.pop("USERPROFILE", None)
            else:
                os.environ["USERPROFILE"] = orig_profile
            srv.shutdown()
            srv.server_close()
        dest = root / "Desktop" / "OfficeTest.img"
        prog = [e["pct"] for e in events if e.get("event") == "progress"]
        ok(
            "office_download file đúng byte",
            dest.exists() and dest.read_bytes() == payload,
        )
        ok(
            "office_download stream progress + done",
            events[-1].get("event") == "done"
            and events[-1].get("ok") is True
            and events[-1].get("path") == str(dest)
            and prog
            and prog[-1] == 100.0,
            f"progress_events={len(prog)}",
        )
        # Không để lại .part
        ok(
            "office_download không sót .part",
            not list((root / "Desktop").glob("*.part")),
        )


def test_vnu_selectors(mod):
    print("\n[1b] VNU selector hợp đồng (JS ↔ trang đăng nhập)")
    js_login = mod.vnu_build_login_script('sv"01', 'p\\w"d')
    ok(
        "login script chứa selector form VNU",
        "#LoginName" in js_login
        and "#Password" in js_login
        and "#CloudfareTurnstileResponse" in js_login
        and 'sv\\"01' in js_login
        and 'p\\\\w\\"d' in js_login,
        js_login[:160],
    )
    js_state = mod._vnu_state_script()
    for sel in (
        "#LoginName",
        "#CloudfareTurnstileResponse",
        ".validation-summary-errors",
        ".field-validation-error",
        ".text-danger",
        ".alert-danger",
        "#ErrorMessage",
        "đăng ký môn học",
    ):
        if sel not in js_state:
            ok(f"state script chứa selector {sel}", False)
    ok("state script chứa đủ selector VNU", True)
    ok(
        "mock login HTML khớp selector JS",
        'id="LoginName"' in LOGIN_HTML
        and 'id="Password"' in LOGIN_HTML
        and 'id="CloudfareTurnstileResponse"' in LOGIN_HTML
        and "<!--ERR-->" in LOGIN_HTML
        and "Đăng ký môn học" in HOME_HTML,
    )
    cases = [
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                "readyState": "complete",
                "hasLoginForm": True,
                "token": "tok",
            },
            "ready",
        ),
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                "readyState": "complete",
                "hasLoginForm": True,
                "token": "",
            },
            "need_captcha",
        ),
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-ky",
                "readyState": "complete",
                "hasLoginForm": False,
                "hasMenu": True,
            },
            "logged_in",
        ),
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                "readyState": "complete",
                "hasLoginForm": True,
                "error": "Sai tên truy cập hoặc mật khẩu không đúng",
            },
            "bad_credentials",
        ),
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                "readyState": "complete",
                "hasLoginForm": True,
                "error": "Hệ thống đang bảo trì",
            },
            "unknown",
        ),
        (
            {
                "url": "https://dangkyhoc.vnu.edu.vn/dang-nhap",
                "readyState": "loading",
                "hasLoginForm": True,
            },
            "unknown",
        ),
    ]
    bad = [
        (s, want, mod.vnu_classify_login_state(s)[0])
        for s, want in cases
        if mod.vnu_classify_login_state(s)[0] != want
    ]
    ok("vnu_classify_login_state đủ nhánh", not bad, str(bad))
    ok(
        "reuse session khi redirect menu",
        mod.vnu_should_reuse_session(cases[2][0]) is True
        and mod.vnu_should_reuse_session(cases[0][0]) is False,
    )


def test_update(mod):
    print("\n[8] App self-update: manifest + SHA-256 + staging script")
    prev_ov = os.environ.get("TOOLBOX_ALLOW_UPDATE_OVERRIDE")
    os.environ["TOOLBOX_ALLOW_UPDATE_OVERRIDE"] = "1"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        www = root / "www"
        www.mkdir()
        payload = b"MZ-fake-new-toolbox-version"
        sha = hashlib.sha256(payload).hexdigest()
        (www / "Toolbox-9.9.9.exe").write_bytes(payload)

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(www), **kw)

            def log_message(self, *_a):
                return

        srv = quiet_server(Handler)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        orig_verify_sig = mod.verify_update_signature
        orig_verify_pkg = mod.verify_package_signature
        mod.verify_update_signature = lambda *a, **k: (
            True,
            {"status": "Valid", "thumbprint": "TEST", "subject": "test"},
        )
        mod.verify_package_signature = lambda *a, **k: (
            True,
            mod.DEFAULT_UPDATE_SIGNER,
        )
        try:
            (www / "manifest.json").write_text(
                json.dumps(
                    {
                        "version": "9.9.9",
                        "url": base + "/Toolbox-9.9.9.exe",
                        "sha256": sha,
                        "notes": "test",
                    }
                ),
                encoding="utf-8",
            )
            (www / "same.json").write_text(
                json.dumps(
                    {
                        "version": mod.APP_VERSION,
                        "url": base + "/Toolbox-9.9.9.exe",
                        "sha256": sha,
                    }
                ),
                encoding="utf-8",
            )
            (www / "bad.json").write_text(
                json.dumps(
                    {
                        "version": "9.9.9",
                        "url": base + "/Toolbox-9.9.9.exe",
                        "sha256": "00" * 32,
                    }
                ),
                encoding="utf-8",
            )
            info = mod.check_update(base + "/manifest.json", mod.APP_VERSION)
            ok(
                "check_update phát hiện bản mới",
                info["available"] is True and info["latest"] == "9.9.9",
                str(info),
            )
            info_same = mod.check_update(base + "/same.json", mod.APP_VERSION)
            ok("check_update bản mới nhất", info_same["available"] is False)
            ev = []
            mod._bridge_dispatch_stream(
                "app_update", {"url": base + "/manifest.json", "pid": 999999}, ev.append
            )
            done = ev[-1]
            ok(
                "app_update stage + verify SHA-256",
                done.get("ok") is True
                and done.get("updated") is True
                and done.get("latest") == "9.9.9"
                and os.path.isfile(done.get("script", ""))
                and Path(
                    mod.os.path.join(os.path.dirname(done["script"]), "Toolbox-new.exe")
                ).read_bytes()
                == payload,
                str(done),
            )
            script_text = Path(done["script"]).read_text(
                encoding="ascii", errors="replace"
            )
            ok(
                "script update chờ PID thoát rồi move + start",
                "999999" in script_text
                and "move /Y" in script_text
                and 'start ""' in script_text
                and done.get("target", "").endswith("Toolbox.exe"),
            )
            ev2 = []
            mod._bridge_dispatch_stream(
                "app_update", {"url": base + "/bad.json", "pid": 999999}, ev2.append
            )
            ok(
                "app_update từ chối SHA-256 sai",
                ev2[-1].get("ok") is False and "SHA-256" in ev2[-1].get("error", ""),
                str(ev2[-1]),
            )
            ev3 = []
            mod._bridge_dispatch_stream(
                "app_update", {"url": base + "/same.json", "pid": 999999}, ev3.append
            )
            ok(
                "app_update đã mới nhất → không tải",
                ev3[-1].get("ok") is True and ev3[-1].get("updated") is False,
                str(ev3[-1]),
            )
            # GitHub Releases API: tag_name + assets[].digest sha256
            (www / "gh_release.json").write_text(
                json.dumps(
                    {
                        "tag_name": "v9.9.9",
                        "name": "Toolbox v9.9.9",
                        "body": "release notes",
                        "assets": [
                            {
                                "name": "notes.txt",
                                "browser_download_url": base + "/notes",
                            },
                            {
                                "name": "Toolbox.exe",
                                "browser_download_url": base + "/Toolbox-9.9.9.exe",
                                "digest": "sha256:" + sha,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (www / "gh_no_asset.json").write_text(
                json.dumps({"tag_name": "v9.9.9", "assets": []}), encoding="utf-8"
            )
            info_gh = mod.check_update(base + "/gh_release.json", mod.APP_VERSION)
            ok(
                "check_update đọc GitHub Release (tag_name + digest)",
                info_gh["available"] is True
                and info_gh["latest"] == "9.9.9"
                and info_gh["url"] == base + "/Toolbox-9.9.9.exe"
                and info_gh["sha256"] == sha
                and info_gh["notes"] == "release notes",
                str(info_gh),
            )
            ev_gh = []
            mod._bridge_dispatch_stream(
                "app_update",
                {"url": base + "/gh_release.json", "pid": 999999},
                ev_gh.append,
            )
            ok(
                "app_update tải & verify asset từ GitHub Release",
                ev_gh[-1].get("ok") is True
                and ev_gh[-1].get("updated") is True
                and ev_gh[-1].get("latest") == "9.9.9",
                str(ev_gh[-1]),
            )
            try:
                mod.check_update(base + "/gh_no_asset.json", mod.APP_VERSION)
                raised = False
            except Exception as exc:
                raised = "Toolbox.exe" in str(exc)
            ok("GitHub Release thiếu asset → báo lỗi rõ", raised)
            ok(
                "URL trang repo GitHub tự đổi sang API releases/latest",
                mod._normalize_update_url("https://github.com/venhladamz-star/toobox")
                == "https://api.github.com/repos/venhladamz-star/toobox/releases/latest",
            )
            ok(
                "URL mặc định trỏ GitHub Releases của repo",
                "api.github.com/repos/venhladamz-star/toobox/releases/latest"
                in mod.DEFAULT_UPDATE_URL,
            )
            ok(
                "script exe-only có backup .bak + rollback khi bản mới không chạy",
                "Toolbox.exe.bak" in script_text
                and "copy /Y" in script_text
                and "Get-Process -Name" in script_text
                and "$_.Path -eq" in script_text,
            )
            # ── Gói cập nhật nhiều file (Toolbox-update.zip) ──
            exe_bytes = b"MZ-pkg-exe"
            src_in = b"# backend v9\n"
            readme_in = b"readme"
            pkg_buf = io.BytesIO()
            with zipfile.ZipFile(pkg_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("Toolbox.exe", exe_bytes)
                zf.writestr("source-code/toolbox_backend.py", src_in)
                zf.writestr("source-code/README.md", readme_in)
                zf.writestr("checksums.sha256.sig", "dGVzdA==")
                zf.writestr("signer.cer", b"test-cert")
                zf.writestr(
                    "checksums.sha256",
                    "%s  Toolbox.exe\n%s  source-code/toolbox_backend.py\n%s  source-code/README.md\n"
                    % (
                        hashlib.sha256(exe_bytes).hexdigest(),
                        hashlib.sha256(src_in).hexdigest(),
                        hashlib.sha256(readme_in).hexdigest(),
                    ),
                )
            pkg_bytes = pkg_buf.getvalue()
            (www / "Toolbox-update.zip").write_bytes(pkg_bytes)
            pkg_sha = hashlib.sha256(pkg_bytes).hexdigest()
            (www / "gh_pkg.json").write_text(
                json.dumps(
                    {
                        "tag_name": "v9.9.9",
                        "body": "pkg",
                        "assets": [
                            {
                                "name": "Toolbox-update.zip",
                                "browser_download_url": base + "/Toolbox-update.zip",
                                "digest": "sha256:" + pkg_sha,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            info_pkg = mod.check_update(base + "/gh_pkg.json", mod.APP_VERSION)
            ok(
                "check_update nhận gói Toolbox-update.zip",
                info_pkg.get("package_sha256") == pkg_sha
                and info_pkg.get("package_url", "").endswith("Toolbox-update.zip"),
                str(info_pkg),
            )
            ev_pkg = []
            mod._bridge_dispatch_stream(
                "app_update",
                {"url": base + "/gh_pkg.json", "pid": 999999},
                ev_pkg.append,
            )
            done_pkg = ev_pkg[-1]
            script_pkg = (
                Path(done_pkg["script"]).read_text(encoding="ascii", errors="replace")
                if done_pkg.get("script")
                else ""
            )
            staged_src = (
                Path(done_pkg["script"]).parent
                / "pkg"
                / "source-code"
                / "toolbox_backend.py"
            )
            ok(
                "app_update gói nhiều file: verify + robocopy + giải nén source-code",
                done_pkg.get("ok") is True
                and done_pkg.get("updated") is True
                and done_pkg.get("mode") == "package"
                and "robocopy" in script_pkg
                and "source-code" in script_pkg
                and "SRC_BACKUP_OK" in script_pkg
                and "SRC_HAD_OLD" in script_pkg
                and "SRC_APPLIED" in script_pkg
                and "TARGET_NEW" in script_pkg
                and ":rollback_fail" in script_pkg
                and "%%" not in script_pkg
                and 'if "%BAK_OK%"=="1" if errorlevel 1 goto rollback_fail'
                in script_pkg
                and "/MIR" not in script_pkg
                and "set SRC_APPLIED=1" in script_pkg
                and "BAK_OK" in script_pkg
                and "(goto) 2>nul" in script_pkg
                and staged_src.is_file()
                and staged_src.read_bytes() == src_in,
                str(done_pkg)[:200],
            )
            # Gói bị sửa nội dung bên trong → checksum sai
            bad_buf = io.BytesIO()
            with zipfile.ZipFile(bad_buf, "w") as zf:
                zf.writestr("source-code/x.txt", b"tampered")
                zf.writestr("checksums.sha256.sig", "dGVzdA==")
                zf.writestr("signer.cer", b"test-cert")
                zf.writestr("checksums.sha256", "%s  source-code/x.txt\n" % ("00" * 32))
            (www / "Toolbox-update.zip").write_bytes(bad_buf.getvalue())
            bad_sha = hashlib.sha256(bad_buf.getvalue()).hexdigest()
            (www / "gh_pkg_bad.json").write_text(
                json.dumps(
                    {
                        "tag_name": "v9.9.9",
                        "assets": [
                            {
                                "name": "Toolbox-update.zip",
                                "browser_download_url": base + "/Toolbox-update.zip",
                                "digest": "sha256:" + bad_sha,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            ev_bad = []
            mod._bridge_dispatch_stream(
                "app_update",
                {"url": base + "/gh_pkg_bad.json", "pid": 999999},
                ev_bad.append,
            )
            ok(
                "gói cập nhật bị sửa file bên trong → từ chối",
                ev_bad[-1].get("ok") is False
                and "Checksum" in ev_bad[-1].get("error", ""),
                str(ev_bad[-1]),
            )
            # Path traversal trong zip
            trav_buf = io.BytesIO()
            trav_data = b"evil"
            with zipfile.ZipFile(trav_buf, "w") as zf:
                zf.writestr("../evil.txt", trav_data)
                zf.writestr("checksums.sha256.sig", "dGVzdA==")
                zf.writestr("signer.cer", b"test-cert")
                zf.writestr(
                    "checksums.sha256",
                    "%s  ../evil.txt\n" % hashlib.sha256(trav_data).hexdigest(),
                )
            (www / "Toolbox-update.zip").write_bytes(trav_buf.getvalue())
            trav_sha = hashlib.sha256(trav_buf.getvalue()).hexdigest()
            (www / "gh_pkg_trav.json").write_text(
                json.dumps(
                    {
                        "tag_name": "v9.9.9",
                        "assets": [
                            {
                                "name": "Toolbox-update.zip",
                                "browser_download_url": base + "/Toolbox-update.zip",
                                "digest": "sha256:" + trav_sha,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            ev_trav = []
            mod._bridge_dispatch_stream(
                "app_update",
                {"url": base + "/gh_pkg_trav.json", "pid": 999999},
                ev_trav.append,
            )
            ok(
                "gói cập nhật chặn path traversal",
                ev_trav[-1].get("ok") is False
                and "không an toàn" in ev_trav[-1].get("error", ""),
                str(ev_trav[-1]),
            )
            # Xác minh chữ ký publisher ghim (inject runner)
            sig_good = "UnknownError|aabbcc|CN=Toolbox Local Code Signing"
            ok_sig, _ = orig_verify_sig(
                "dummy.exe",
                "AABBCC",
                runner=lambda argv, timeout=30: (0, sig_good),
            )
            ok(
                "verify_update_signature chấp nhận cert ghim (self-signed)",
                ok_sig is True,
            )
            bad_cert, _ = orig_verify_sig(
                "dummy.exe",
                "AABBCC",
                runner=lambda argv, timeout=30: (
                    0,
                    "UnknownError|DEADBEEF|CN=Toolbox Local Code Signing",
                ),
            )
            ok(
                "verify_update_signature từ chối cert lạ (dù cùng subject)",
                bad_cert is False,
            )
            unsigned, _ = orig_verify_sig(
                "dummy.exe",
                "AABBCC",
                runner=lambda argv, timeout=30: (0, "NotSigned||"),
            )
            ok("verify_update_signature từ chối file không ký", unsigned is False)
            tampered_sig, _ = orig_verify_sig(
                "dummy.exe",
                "AABBCC",
                runner=lambda argv, timeout=30: (
                    0,
                    "HashMismatch|AABBCC|CN=Toolbox",
                ),
            )
            ok("verify_update_signature từ chối HashMismatch", tampered_sig is False)
            fake_exe = root / "unsigned.exe"
            fake_exe.write_bytes(b"MZ not signed")
            real_sig_ok, _ = orig_verify_sig(str(fake_exe))
            ok(
                "verify_update_signature thực tế từ chối exe không ký",
                real_sig_ok is False,
            )
            # ── yt-dlp: cập nhật bằng tải + verify SHA2-256SUMS (KHÔNG dùng -U) ──
            calls = {"fetch": 0, "ver": "2025.01.01", "u_called": False}
            fake_yt = root / "yt-dlp.exe"
            fake_yt.write_bytes(b"old-yt")
            mod._write_tool_sha(fake_yt)
            orig_http = mod._http_get_text
            orig_pin_yt = mod.PINNED_YTDLP_SHA256
            mod.PINNED_YTDLP_SHA256 = hashlib.sha256(b"old-yt").hexdigest()
            try:

                def fake_http(url, headers=None):
                    if "api.github.com" in url:
                        return json.dumps({"tag_name": "2026.12.12"})
                    if "SHA2-256SUMS" in url:
                        return (
                            "%s  yt-dlp.exe\n" % hashlib.sha256(b"new-yt").hexdigest()
                        )
                    raise RuntimeError("unexpected url " + url)

                def fake_fetch(url, headers, dest, on_chunk=None, timeout=60):
                    calls["fetch"] += 1
                    Path(dest).write_bytes(b"new-yt")
                    mod.PINNED_YTDLP_SHA256 = hashlib.sha256(b"new-yt").hexdigest()
                    calls["ver"] = "2026.12.12"
                    return 6

                def fake_run(argv, timeout=60):
                    if "-U" in argv:
                        calls["u_called"] = True
                    if argv and argv[-1] == "--version":
                        return subprocess.CompletedProcess(
                            argv, 0, stdout=calls["ver"] + "\n", stderr=""
                        )
                    return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

                mod._http_get_text = fake_http
                logs = []
                res = mod.ensure_ytdlp(
                    {"yt_dlp": str(fake_yt)},
                    log=lambda m, tag="n": logs.append(m),
                    run=fake_run,
                    fetch=fake_fetch,
                )
                ok(
                    "ensure_ytdlp cập nhật bằng tải + verify SHA-256 (không gọi -U)",
                    res == "updated"
                    and calls["fetch"] == 1
                    and not calls["u_called"]
                    and fake_yt.read_bytes() == b"new-yt"
                    and any("SHA-256" in x for x in logs),
                    str((res, calls, logs)),
                )
                # checksum sai → giữ bản cũ, không thay file
                fake_yt.write_bytes(b"old-yt2")
                mod._write_tool_sha(fake_yt)
                mod.PINNED_YTDLP_SHA256 = hashlib.sha256(b"old-yt2").hexdigest()
                calls["ver"] = "2025.01.01"

                def fake_http_bad(url, headers=None):
                    if "api.github.com" in url:
                        return json.dumps({"tag_name": "2026.12.12"})
                    if "SHA2-256SUMS" in url:
                        return "%s  yt-dlp.exe\n" % ("00" * 32)
                    raise RuntimeError("unexpected")

                mod._http_get_text = fake_http_bad
                logs2 = []
                res2 = mod.ensure_ytdlp(
                    {"yt_dlp": str(fake_yt)},
                    log=lambda m, tag="n": logs2.append(m),
                    run=fake_run,
                    fetch=fake_fetch,
                )
                ok(
                    "ensure_ytdlp checksum sai → giữ bản cũ",
                    res2 == "error"
                    and fake_yt.read_bytes() == b"old-yt2"
                    and any("thất bại" in x for x in logs2),
                    str((res2, logs2)),
                )
            finally:
                mod._http_get_text = orig_http
                mod.PINNED_YTDLP_SHA256 = orig_pin_yt
        finally:
            mod.verify_update_signature = orig_verify_sig
            mod.verify_package_signature = orig_verify_pkg
            # Dọn file staged trong %TEMP%\ToolboxUpdate
            for upd in Path(tempfile.gettempdir()).glob("ToolboxUpdate*"):
                if upd.is_dir():
                    shutil.rmtree(upd, ignore_errors=True)
            if prev_ov is None:
                os.environ.pop("TOOLBOX_ALLOW_UPDATE_OVERRIDE", None)
            else:
                os.environ["TOOLBOX_ALLOW_UPDATE_OVERRIDE"] = prev_ov
            srv.shutdown()
            srv.server_close()


def test_download_options(mod):
    print("\n[7] Download options: playlist / cookies / SponsorBlock / subs / PO token")
    with tempfile.TemporaryDirectory() as td:
        paths = dict(mod.get_toolbox_paths())
        paths["output"] = td
        paths["base_dir"] = td
        plug = Path(td) / "important_library" / "yt-dlp-plugins"
        plug.mkdir(parents=True)
        (plug / "dummy.txt").write_text("plugin", encoding="utf-8")
        captured = {"cmd": None, "cookie_calls": 0}
        orig = (
            mod.get_toolbox_paths,
            mod.ensure_ytdlp,
            mod.deno_version,
            mod.download_ffmpeg_auto_redirect,
            mod._apply_tiktok_cookie_redirect,
            mod.subprocess.Popen,
        )

        class FakePopen:
            def __init__(self, cmdline, *a, **kw):
                captured["cmd"] = cmdline
                self.stdout = iter(
                    [
                        "TB| 42.5%| 1.2MiB/s| 00:10",
                        "TOOLBOX_FILE: C:\\out\\video.mp4",
                    ]
                )

            def wait(self, timeout=None):
                return 0

            def poll(self):
                return 0

        def fake_cookie(app, cmd):
            captured["cookie_calls"] += 1
            cmd.extend(["--cookies-from-browser", "edge"])

        try:
            mod.get_toolbox_paths = lambda: paths
            mod.ensure_ytdlp = lambda *a, **k: "current"
            mod.deno_version = lambda p: "deno 2.9.10"
            mod.download_ffmpeg_auto_redirect = lambda adapter, p: True
            mod._apply_tiktok_cookie_redirect = fake_cookie
            mod.subprocess.Popen = FakePopen
            events = []
            mod._bridge_download(
                {
                    "url": "https://www.youtube.com/playlist?list=PLtest",
                    "mode": "2",
                    "fmt": mod.DEFAULT_DL_AUDIO,
                    "qual": mod.DL_VIDEO_QUALITIES[0],
                    "format_id": "137",
                    "playlist": True,
                    "cookies": True,
                    "sponsorblock": True,
                    "subs_chapters": True,
                    "pot": True,
                    "sub_langs": "ja.*,en.*",
                },
                events.append,
            )
        finally:
            (
                mod.get_toolbox_paths,
                mod.ensure_ytdlp,
                mod.deno_version,
                mod.download_ffmpeg_auto_redirect,
                mod._apply_tiktok_cookie_redirect,
                mod.subprocess.Popen,
            ) = orig
        cmd = captured["cmd"] or []
        ok(
            "download_start stream done ok",
            events[-1].get("event") == "done"
            and events[-1].get("ok") is True
            and events[-1].get("file") == r"C:\out\video.mp4",
            str(events[-1]),
        )
        prog = [e for e in events if e.get("event") == "progress"]
        ok(
            "download_start parse TB| pct/speed/eta + file",
            any(
                e.get("pct") == 42.5
                and e.get("speed") == "1.2MiB/s"
                and e.get("eta") == "00:10"
                for e in prog
            ),
            str(prog[:3]),
        )
        ok(
            "playlist bỏ --no-playlist + template có playlist_index",
            "--no-playlist" not in cmd and any("playlist_index" in x for x in cmd),
        )
        ok(
            "cookies-from-browser được thêm",
            captured["cookie_calls"] == 1
            and "--cookies-from-browser" in cmd
            and "edge" in cmd,
        )
        ok(
            "SponsorBlock remove + embed chapters",
            "--sponsorblock-remove" in cmd
            and cmd[cmd.index("--sponsorblock-remove") + 1]
            == "sponsor,selfpromo,interaction"
            and "--embed-chapters" in cmd,
        )
        ok(
            "phụ đề + chapters flags (ngôn ngữ tùy chọn)",
            "--write-subs" in cmd
            and "--write-auto-subs" in cmd
            and cmd[cmd.index("--sub-langs") + 1] == "ja.*,en.*"
            and "--convert-subs" in cmd
            and "srt" in cmd
            and "--embed-subs" in cmd
            and cmd.count("--embed-chapters") == 1,
        )
        ok(
            "đã bỏ hẳn flags proxy/limit-rate/download-archive khỏi backend",
            "--proxy" not in cmd
            and "--limit-rate" not in cmd
            and "--download-archive" not in cmd,
        )
        ok(
            "PO Token optional flags",
            "--plugin-dirs" in cmd
            and cmd[cmd.index("--plugin-dirs") + 1].endswith("yt-dlp-plugins")
            and "--extractor-args" in cmd
            and cmd[cmd.index("--extractor-args") + 1] == "youtube:fetch_pot=always",
        )


def test_wrappers(mod):
    print("\n[6] Bridge wrappers: VNU login mapping + MAS guards")
    orig_auto = mod.vnu_auto_login
    seen = {}

    def fake_ok(url, user, pw, log=None, headless=False, keep_open=True, timeout=180):
        seen.update(url=url, user=user, pw=pw, keep_open=keep_open)
        if log:
            log("Đang mở trang đăng nhập...")
        return {"status": "logged_in", "detail": ""}

    try:
        mod.vnu_auto_login = fake_ok
        ev = []
        mod._bridge_vnu_login(
            {"url": "http://127.0.0.1/login", "user": "sv001", "pw": "secret"},
            ev.append,
        )
        ok(
            "_bridge_vnu_login logged_in",
            ev[-1] == {"event": "done", "ok": True, "status": "logged_in", "error": ""}
            and seen.get("keep_open") is True
            and seen.get("user") == "sv001",
            str(ev[-1]),
        )

        def fake_bad(
            url, user, pw, log=None, headless=False, keep_open=True, timeout=180
        ):
            return {"status": "bad_credentials", "detail": "Sai mật khẩu"}

        mod.vnu_auto_login = fake_bad
        ev2 = []
        mod._bridge_vnu_login(
            {"url": "http://127.0.0.1/login", "user": "sv001", "pw": "wrong"},
            ev2.append,
        )
        ok(
            "_bridge_vnu_login bad_credentials",
            ev2[-1].get("ok") is False
            and ev2[-1].get("status") == "bad_credentials"
            and "Sai mật khẩu" in ev2[-1].get("error", ""),
            str(ev2[-1]),
        )
    finally:
        mod.vnu_auto_login = orig_auto

    ev3 = []
    mod._bridge_vnu_login(
        {"url": "http://127.0.0.1/login", "user": "", "pw": ""}, ev3.append
    )
    ok(
        "_bridge_vnu_login thiếu tài khoản",
        ev3[-1].get("ok") is False and "Thiếu" in ev3[-1].get("error", ""),
    )

    ev4 = []
    mod._bridge_mas("invalid", ev4.append)
    ok(
        "_bridge_mas kind sai",
        ev4[-1].get("ok") is False and "kind" in ev4[-1].get("error", ""),
    )

    orig_paths = mod.OFFICE_PATHS
    try:
        mod.OFFICE_PATHS = ()
        ev5 = []
        mod._bridge_mas("office", ev5.append)
        ok(
            "_bridge_mas chặn Office khi chưa cài",
            ev5[-1].get("ok") is False and "Office" in ev5[-1].get("error", ""),
            str(ev5[-1]),
        )
    finally:
        mod.OFFICE_PATHS = orig_paths

    orig_list_rp, orig_restore_rp, orig_del_rp = (
        mod.list_restore_points,
        mod.restore_to_point,
        mod.delete_restore_point,
    )
    try:
        mod.list_restore_points = lambda: [
            {
                "seq": 12,
                "description": "Trước khi cài driver",
                "time": "2026-12-30 09:00:00",
            }
        ]
        r = mod.bridge_handle({"cmd": "restore_points"})
        ok(
            "bridge restore_points trả danh sách",
            len(r.get("points", [])) == 1 and r["points"][0]["seq"] == 12,
            str(r),
        )
        mod.list_restore_points = lambda: (_ for _ in ()).throw(
            RuntimeError("Cần chạy Toolbox bằng quyền Admin")
        )
        r2 = mod.bridge_handle({"cmd": "restore_points"})
        ok(
            "bridge restore_points báo lỗi quyền",
            r2.get("points") == [] and "Admin" in r2.get("error", ""),
            str(r2),
        )
        got_seq = []
        mod.restore_to_point = lambda seq: got_seq.append(seq) or True
        ev = []
        mod._bridge_dispatch_stream("restore_point_apply", {"seq": 12}, ev.append)
        ok(
            "bridge restore_point_apply stream",
            got_seq == [12]
            and ev[-1].get("event") == "done"
            and ev[-1].get("ok") is True
            and ev[-1].get("seq") == 12,
            str(ev[-1]),
        )
        mod.restore_to_point = lambda seq: (_ for _ in ()).throw(
            RuntimeError("Cần quyền Admin")
        )
        ev2 = []
        mod._bridge_dispatch_stream("restore_point_apply", {"seq": 12}, ev2.append)
        ok(
            "bridge restore_point_apply lỗi",
            ev2[-1].get("ok") is False and "Admin" in ev2[-1].get("error", ""),
            str(ev2[-1]),
        )
        got_del = []
        mod.delete_restore_point = lambda seq: (
            got_del.append(seq) or (True, "Đã xoá điểm khôi phục #%s." % seq)
        )
        rd = mod.bridge_handle({"cmd": "delete_restore_point", "args": {"seq": 12}})
        ok(
            "bridge delete_restore_point xoá đúng seq",
            got_del == [12] and rd.get("ok") is True and "#12" in rd.get("message", ""),
            str(rd),
        )
        mod.delete_restore_point = lambda seq: (_ for _ in ()).throw(
            RuntimeError("Cần chạy Toolbox bằng quyền Admin")
        )
        rd2 = mod.bridge_handle({"cmd": "delete_restore_point", "args": {"seq": 12}})
        ok(
            "bridge delete_restore_point báo lỗi quyền",
            rd2.get("ok") is False and "Admin" in rd2.get("error", ""),
            str(rd2),
        )
        orig_check_update = mod.check_update
        try:
            mod.check_update = lambda *a, **k: {
                "current": mod.APP_VERSION,
                "latest": "9.9.9",
                "available": True,
                "url": "http://x/Toolbox.exe",
                "sha256": "ab" * 32,
                "notes": "ghi chú bản mới",
            }
            ru = mod.bridge_handle({"cmd": "check_update_info"})
            ok(
                "bridge check_update_info trả info + notes",
                ru.get("info", {}).get("latest") == "9.9.9"
                and ru["info"]["available"] is True
                and ru["info"]["notes"] == "ghi chú bản mới",
                str(ru),
            )
            mod.check_update = lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("mất mạng")
            )
            ru2 = mod.bridge_handle({"cmd": "check_update_info"})
            ok(
                "bridge check_update_info báo lỗi mềm",
                "info" not in ru2 and "mất mạng" in ru2.get("error", ""),
                str(ru2),
            )
        finally:
            mod.check_update = orig_check_update
    finally:
        mod.list_restore_points, mod.restore_to_point, mod.delete_restore_point = (
            orig_list_rp,
            orig_restore_rp,
            orig_del_rp,
        )


def main():
    print(f"Backend: {BACKEND}")
    mod = load_backend()
    test_vnu_login(mod)
    test_vnu_selectors(mod)
    test_vnu_import(mod)
    test_system_mocks(mod)
    test_app_install(mod)
    test_office_download(mod)
    test_update(mod)
    test_download_options(mod)
    test_wrappers(mod)
    print(f"\nALL PASS ({len(PASS)} integration tests)")


if __name__ == "__main__":
    main()
