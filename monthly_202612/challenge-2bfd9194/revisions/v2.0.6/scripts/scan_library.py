#!/usr/bin/env python3
"""scan_library.py - read-only inventory of a real material tree.

Emits work/inventory.json:
  roots, entries[{source, rel, bytes, sha256, mtime, mode, readable, symlink, special_name,
                  ext, text_readable, archive, member}], duplicates, empty_dirs, unreadable_dirs,
  archives, skipped[{source, reason, bytes}]

Rules: never follows symlinks, never writes into the source tree, expands .zip into work/unpacked
with path-traversal protection, hashes content (streaming), records permission problems.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import zipfile
from datetime import datetime

TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
            ".tex", ".bib", ".rst", ".html", ".htm", ".xml", ".py", ".r", ".rmd"}
DOC_EXT = TEXT_EXT | {".pdf", ".docx", ".xlsx", ".xlsm", ".pptx"}
EXCLUDE_NAMES = {"case.json", "task.md", "config.json", "environment", ".ds_store"}
MAX_HASH_BYTES = 512 * 1024 * 1024


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def case_roots(case, work):
    raw = None
    for key in ("materials", "files", "documents", "inputs", "resources",
                "library_dir", "source_dir", "data_dir", "corpus_dir"):
        for k in case:
            if k.lower().replace("-", "_") == key and case[k]:
                raw = case[k]
                break
        if raw:
            break
    paths = []
    if isinstance(raw, str):
        paths = [raw]
    elif isinstance(raw, list):
        for x in raw:
            if isinstance(x, str):
                paths.append(x)
            elif isinstance(x, dict) and x.get("path"):
                paths.append(x["path"])
    elif isinstance(raw, dict) and raw.get("path"):
        paths = [raw["path"]]
    paths = [p for p in paths if p]
    if not paths:
        for cand in ("/input/materials", "/input/files", "/input/library",
                     "/app/input/materials", "/app/input/files", "input/materials"):
            if os.path.exists(cand):
                paths.append(cand)
    return [os.path.abspath(p) for p in paths if os.path.exists(p)], raw


def expand_zip(path, work):
    archive_key = hashlib.sha256(os.fsencode(os.path.abspath(path))).hexdigest()[:20]
    archive_name = re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(path))
    out_dir = os.path.join(work, "unpacked", f"{archive_key}-{archive_name}")
    os.makedirs(out_dir, exist_ok=True)
    members, rejected = [], []
    try:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                norm = os.path.normpath(name)
                if norm.startswith("..") or os.path.isabs(norm):
                    rejected.append({"member": name, "reason": "path_traversal"})
                    continue
                dest = os.path.join(out_dir, norm)
                if not os.path.abspath(dest).startswith(os.path.abspath(out_dir) + os.sep):
                    rejected.append({"member": name, "reason": "path_traversal"})
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                members.append((dest, name))
    except Exception as exc:  # noqa: BLE001
        rejected.append({"member": "*", "reason": "zip_unreadable:%s" % str(exc)[:80]})
    return out_dir, members, rejected


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="work/case.raw.json")
    ap.add_argument("--work", default="work")
    ap.add_argument("--out", default="work/inventory.json")
    a = ap.parse_args()
    case = json.load(open(a.case, encoding="utf-8")) if os.path.exists(a.case) else {}
    roots, raw = case_roots(case, a.work)

    entries, skipped, empty_dirs, unreadable_dirs, archives = [], [], [], [], []
    seen = set()

    def add_file(path, source_display, archive=None, member=None):
        key = os.path.abspath(path)
        if key in seen:
            return
        seen.add(key)
        name = os.path.basename(path)
        rel_root = next((r for r in roots if key.startswith(r + os.sep) or key == r), None)
        rel = os.path.relpath(key, rel_root) if rel_root else source_display
        if rel == ".":
            rel = name
        if len(roots)>1 and rel_root:
            prefix="root-%03d/" % (roots.index(rel_root)+1)
            rel=prefix+rel
            source_display=prefix+source_display
        st = os.lstat(key)
        ext = os.path.splitext(name)[1].lower()
        rec = {
            "source": source_display, "path": key, "rel": rel,
            "bytes": st.st_size, "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "mode": oct(st.st_mode & 0o777), "ext": ext,
            "readable": os.access(key, os.R_OK),
            "symlink": os.path.islink(key),
            "special_name": bool(re.search(r"[\x00-\x1f]|^[ .]|[ .]$", name)) or len(name) > 150,
            "text_readable": ext in DOC_EXT,
            "archive": archive, "member": member,
        }
        if not rec["readable"]:
            skipped.append({"source": source_display, "reason": "permission_denied", "bytes": st.st_size})
        elif st.st_size > MAX_HASH_BYTES:
            rec["sha256"] = None
            skipped.append({"source": source_display, "reason": "oversize_over_512MB", "bytes": st.st_size})
        else:
            try:
                rec["sha256"] = sha256(key)
            except Exception as exc:  # noqa: BLE001
                rec["sha256"] = None
                skipped.append({"source": source_display, "reason": "hash_failed:%s" % str(exc)[:60],
                                "bytes": st.st_size})
        entries.append(rec)

    for root in roots:
        if os.path.isfile(root):
            if os.path.basename(root).lower() in EXCLUDE_NAMES:
                continue
            add_file(root, root)
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__", "node_modules"})
            for d in list(dirnames):
                p = os.path.join(dirpath, d)
                if os.path.islink(p):
                    skipped.append({"source": p, "reason": "symlink_dir", "bytes": 0})
                    dirnames.remove(d)
            if not dirnames and not filenames and dirpath != root:
                empty_dirs.append(os.path.relpath(dirpath, root))
            if not os.access(dirpath, os.R_OK | os.X_OK):
                unreadable_dirs.append(os.path.relpath(dirpath, root))
                continue
            for n in sorted(filenames):
                p = os.path.join(dirpath, n)
                if n.lower() in EXCLUDE_NAMES or n.startswith("."):
                    continue
                if os.path.islink(p):
                    skipped.append({"source": p, "reason": "symlink", "bytes": 0})
                    continue
                rel = os.path.relpath(p, root)
                if os.path.splitext(n)[1].lower() == ".zip":
                    archives.append({"path": p, "bytes": os.path.getsize(p)})
                    out_dir, members, rejected = expand_zip(p, a.work)
                    for dest, member in members:
                        add_file(dest, "%s::%s" % (p, member), archive=p, member=member)
                    for r in rejected:
                        skipped.append({"source": "%s::%s" % (p, r["member"]), "reason": r["reason"], "bytes": 0})
                    continue
                add_file(p, "%s/%s" % (os.path.basename(root), rel))

    by_hash = {}
    for e in entries:
        if e.get("sha256"):
            by_hash.setdefault(e["sha256"], []).append(e["source"])
    duplicates = [{"sha256": h, "members": v} for h, v in by_hash.items() if len(v) > 1]

    dump({
        "roots": roots, "raw_materials_field": raw,
        "entries": entries, "skipped": skipped,
        "empty_dirs": empty_dirs, "unreadable_dirs": unreadable_dirs,
        "archives": archives, "duplicates": duplicates,
        "counts": {"scanned": len(entries), "skipped": len(skipped),
                   "empty_dirs": len(empty_dirs), "duplicate_groups": len(duplicates)},
    }, a.out)
    print("scanned=%d skipped=%d duplicate_groups=%d roots=%d" %
          (len(entries), len(skipped), len(duplicates), len(roots)))
    for s in skipped[:10]:
        print("  skip", s["reason"], s["source"])
    return 0 if entries else 2


if __name__ == "__main__":
    raise SystemExit(main())
