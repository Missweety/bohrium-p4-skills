#!/usr/bin/env python3
"""Build a source-only archive and enforce contest resource limits."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
DIST = os.path.join(os.path.dirname(PKG), "dist")
CHALLENGE = os.path.basename(PKG)
TEXT_EXT = {".md", ".py", ".json", ".yaml", ".yml", ".sh", ".txt", ".csv", ".log"}
LIMITS = {"max_text_files": 50, "max_file_bytes": 500 * 1024, "max_total_bytes": 2 * 1024 * 1024}
EXCLUDE_DIRS = {"__pycache__", "_out", "dist", ".git", "artifacts", "iteration", os.path.basename(PKG)}


def version():
    with open(os.path.join(PKG, "SKILL.md"), encoding="utf-8") as handle:
        head = handle.read(1000)
    match = re.search(r"^\s*version:\s*([0-9][\w.\-]*)", head, re.M)
    return match.group(1) if match else "0.0.0"


def walk():
    for dirpath, dirnames, filenames in os.walk(PKG):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith("."))
        for filename in sorted(filenames):
            if filename.startswith(".") or filename.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, filename)
            yield full, os.path.relpath(full, PKG)


def main():
    files = list(walk())
    text_files = [f for f in files if os.path.splitext(f[0])[1].lower() in TEXT_EXT]
    total = sum(os.path.getsize(path) for path, _ in files)
    biggest = max((os.path.getsize(path), rel) for path, rel in files)
    problems = []
    if len(text_files) > LIMITS["max_text_files"]:
        problems.append("text files %d > %d" % (len(text_files), LIMITS["max_text_files"]))
    if biggest[0] > LIMITS["max_file_bytes"]:
        problems.append("file too large: %s" % biggest[1])
    if total > LIMITS["max_total_bytes"]:
        problems.append("source bytes %d exceed limit" % total)
    if problems:
        print(json.dumps({"pass": False, "problems": problems}, ensure_ascii=False))
        return 1
    os.makedirs(DIST, exist_ok=True)
    name = "%s-v%s.zip" % (CHALLENGE, version())
    archive = os.path.join(DIST, name)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as target:
        for full, rel in files:
            target.write(full, rel)
    with open(archive, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    manifest = {"artifact": name, "sha256": digest, "bytes": os.path.getsize(archive),
                "files": len(files), "text_files": len(text_files),
                "largest": {"path": biggest[1], "bytes": biggest[0]},
                "total_source_bytes": total, "limits": LIMITS, "pass": True, "problems": []}
    with open(archive + ".manifest.json", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=1)
    print(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
