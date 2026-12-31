# -*- coding: utf-8 -*-
"""Đóng gói backend Python + runtime Python thành 1 blob nhúng vào Toolbox.exe.

Dùng: python build_bundle.py <source-code-dir> <out.zip> <version>
Blob gồm: toolbox_backend.py, runtime/python/**, bundle_version.txt.
Các tool nặng (ffmpeg/deno/yt-dlp/aria2c) KHÔNG nhúng — backend tự tải khi cần.
"""

import os
import sys
import zipfile


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: build_bundle.py <source-code-dir> <out.zip> <version>")
    sc, out_zip, version = sys.argv[1], sys.argv[2], sys.argv[3]
    backend = os.path.join(sc, "toolbox_backend.py")
    py_root = os.path.join(sc, "runtime", "python")
    if not os.path.isfile(backend) or not os.path.isdir(py_root):
        raise SystemExit("missing toolbox_backend.py or runtime/python under " + sc)
    skip_dirs = {"__pycache__"}
    skip_ext = (".pyc", ".pyo")
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(backend, "toolbox_backend.py")
        zf.writestr("bundle_version.txt", version)
        for dp, dns, fns in os.walk(py_root):
            dns[:] = sorted(d for d in dns if d not in skip_dirs)
            for fn in sorted(fns):
                if fn.lower().endswith(skip_ext):
                    continue
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, sc).replace("\\", "/")
                zf.write(full, rel)


if __name__ == "__main__":
    main()
