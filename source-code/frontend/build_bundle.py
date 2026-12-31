# -*- coding: utf-8 -*-
"""Đóng gói backend Python + runtime Python thành 1 blob nhúng vào Toolbox.exe.

Dùng: python build_bundle.py <source-code-dir> <out.zip> <version> [meta.txt]
Blob gồm: toolbox_backend.py, runtime/python/** (bundle_version.txt ghi CUỐI CÙNG).
Các tool nặng (ffmpeg/deno/yt-dlp/aria2c) KHÔNG nhúng — backend tự tải khi cần.
"""

import hashlib
import os
import sys
import zipfile


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if len(sys.argv) not in (4, 5):
        raise SystemExit(
            "usage: build_bundle.py <source-code-dir> <out.zip> <version> [meta.txt]"
        )
    sc, out_zip, version = sys.argv[1], sys.argv[2], sys.argv[3]
    meta_path = sys.argv[4] if len(sys.argv) == 5 else None
    backend = os.path.join(sc, "toolbox_backend.py")
    py_root = os.path.join(sc, "runtime", "python")
    py_exe = os.path.join(py_root, "python.exe")
    if not os.path.isfile(backend) or not os.path.isfile(py_exe):
        raise SystemExit(
            "missing toolbox_backend.py or runtime/python/python.exe under " + sc
        )
    skip_dirs = {"__pycache__"}
    skip_ext = (".pyc", ".pyo")
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(backend, "toolbox_backend.py")
        for dp, dns, fns in os.walk(py_root):
            dns[:] = sorted(d for d in dns if d not in skip_dirs)
            for fn in sorted(fns):
                if fn.lower().endswith(skip_ext):
                    continue
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, sc).replace("\\", "/")
                zf.write(full, rel)
        # Ghi version CUỐI CÙNG: giải nén dở dang sẽ không có marker hợp lệ.
        zf.writestr("bundle_version.txt", version)
    if meta_path:
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write("backend=%s\n" % sha256_file(backend))
            f.write("python=%s\n" % sha256_file(py_exe))


if __name__ == "__main__":
    main()
