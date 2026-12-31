# -*- coding: utf-8 -*-
"""Đóng gói backend Python + runtime Python thành 1 blob nhúng vào Toolbox.exe.

Dùng: python build_bundle.py <source-code-dir> <out.zip> <version> [meta.txt]
Blob gồm: toolbox_backend.py (bản release: DEV_UPDATE_OVERRIDE=False),
runtime/python/**, bundle_manifest.sha256, bundle_version.txt (ghi CUỐI CÙNG).
Các tool nặng (ffmpeg/deno/yt-dlp/aria2c) KHÔNG nhúng — backend tự tải khi cần.
"""

import hashlib
import os
import sys
import zipfile

MARKER = "DEV_UPDATE_OVERRIDE = True"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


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
    backend_text = open(backend, "r", encoding="utf-8").read()
    if MARKER not in backend_text:
        raise SystemExit("missing DEV_UPDATE_OVERRIDE marker in toolbox_backend.py")
    release_backend = backend_text.replace(
        MARKER, "DEV_UPDATE_OVERRIDE = False", 1
    ).encode("utf-8")

    skip_dirs = {"__pycache__"}
    skip_ext = (".pyc", ".pyo")
    files = [("toolbox_backend.py", release_backend)]
    for dp, dns, fns in os.walk(py_root):
        dns[:] = sorted(d for d in dns if d not in skip_dirs)
        for fn in sorted(fns):
            if fn.lower().endswith(skip_ext):
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, sc).replace("\\", "/")
            files.append((rel, open(full, "rb").read()))
    files.sort(key=lambda x: x[0])
    manifest = "".join(
        "%s  %s\n" % (sha256_bytes(data), rel) for rel, data in files
    ).encode("utf-8")

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel, data in files:
            zf.writestr(rel, data)
        zf.writestr("bundle_manifest.sha256", manifest)
        # Ghi version CUỐI CÙNG: giải nén dở dang sẽ không có marker hợp lệ.
        zf.writestr("bundle_version.txt", version)
    if meta_path:
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write("manifest=%s\n" % sha256_bytes(manifest))
            f.write("backend=%s\n" % sha256_bytes(release_backend))
            f.write(
                "python=%s\n" % sha256_bytes(dict(files)["runtime/python/python.exe"])
            )
            f.write("src_backend=%s\n" % sha256_bytes(open(backend, "rb").read()))
            f.write(
                "src_python=%s\n"
                % sha256_bytes(dict(files)["runtime/python/python.exe"])
            )
        mpath = os.path.join(os.path.dirname(meta_path), "backend_bundle.manifest")
        with open(mpath, "wb") as mf:
            mf.write(manifest)


if __name__ == "__main__":
    main()
