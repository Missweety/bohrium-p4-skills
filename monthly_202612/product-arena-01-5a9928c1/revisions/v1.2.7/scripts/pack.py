#!/usr/bin/env python3
"""打包并核对资源上限：生成 dist/<challenge>-<version>.zip 与清单（含 sha256）。

  python3 scripts/pack.py

只打包包内文件；排除 __pycache__、_out、dist 与隐藏文件。
上限按题面：文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
DIST = os.path.join(os.path.dirname(PKG), "dist")
CHALLENGE = "product-arena-01-5a9928c1"
TEXT_EXT = {".md", ".py", ".json", ".yaml", ".yml", ".sh", ".txt", ".csv", ".log"}
LIMITS = {"max_text_files": 50, "max_file_bytes": 500 * 1024, "max_total_bytes": 2 * 1024 * 1024}
EXCLUDE_DIRS = {"__pycache__", "_out", "dist", ".git", "artifacts", "iteration", os.path.basename(PKG)}


def version():
    with open(os.path.join(PKG, "SKILL.md"), encoding="utf-8") as f:
        head = f.read(600)
    m = re.search(r"^version:\s*([0-9][\w.\-]*)", head, re.M)
    return m.group(1) if m else "0.0.0"


def walk():
    for dirpath, dirnames, filenames in os.walk(PKG):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if fn.startswith(".") or fn.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, fn)
            yield full, os.path.relpath(full, PKG)


def main():
    files = list(walk())
    text_files = [f for f in files if os.path.splitext(f[0])[1].lower() in TEXT_EXT]
    total = sum(os.path.getsize(p) for p, _ in files)
    biggest = max((os.path.getsize(p), rel) for p, rel in files)
    problems = []
    if len(text_files) > LIMITS["max_text_files"]:
        problems.append(f"文本文件 {len(text_files)} > {LIMITS['max_text_files']}")
    if biggest[0] > LIMITS["max_file_bytes"]:
        problems.append(f"单文件 {biggest[1]} = {biggest[0]}B 超限")
    if total > LIMITS["max_total_bytes"]:
        problems.append(f"总大小 {total}B 超限")

    if problems:
        print(json.dumps({"pass": False, "problems": problems}, ensure_ascii=False))
        return 1

    os.makedirs(DIST, exist_ok=True)
    name = "%s-v%s.zip" % (CHALLENGE, version())
    zip_path = os.path.join(DIST, name)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in files:
            info = zipfile.ZipInfo(rel)
            info.create_system = 3
            info.external_attr = (0o100755 if os.stat(full).st_mode & 0o111 else 0o100644) << 16
            with open(full, "rb") as source:
                z.writestr(info, source.read(), compress_type=zipfile.ZIP_DEFLATED)

    with open(zip_path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()

    manifest = {
        "artifact": name,
        "sha256": digest,
        "bytes": os.path.getsize(zip_path),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "files": len(files),
        "text_files": len(text_files),
        "largest": {"path": biggest[1], "bytes": biggest[0]},
        "total_source_bytes": total,
        "limits": LIMITS,
        "pass": not problems,
        "problems": problems,
    }
    with open(zip_path + ".manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(json.dumps({k: manifest[k] for k in
                      ("artifact", "sha256", "bytes", "files", "text_files",
                       "largest", "pass", "problems")}, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
