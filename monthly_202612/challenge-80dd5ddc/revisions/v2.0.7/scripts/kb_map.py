#!/usr/bin/env python3
"""kb_map.py - 知识库盘点 + 重复/版本分组 + 段落级索引（仅标准库，不联网）。

  python scripts/kb_map.py --materials /input/materials --out work/kb

产物 files.csv / versions.json / chunks.json / summary.json。段落定位为 1 基闭区间行号，
可按行号打开文件核对；除文件内容、文件名、mtime 外不做推断。
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kernel import extract, is_unreadable  # noqa: E402  复用共享抽取（pdf/docx/xlsx/md/csv/txt）

HINT_RE = re.compile(r"(?i)(?:[_\-. ]v\d+|rev\d+|第\d+版|20\d{6}|20\d{2}[-_.]\d{2}[-_.]\d{2}"
                     r"|final|draft|submitted|accepted|published|copy)")
NUM_RE = re.compile(r"(?i)(?:v|rev)(\d+)")
DATE_RE = re.compile(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})")


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def version_rank(name):
    m = NUM_RE.search(name)
    if m:
        return int(m.group(1))
    m = DATE_RE.search(name)
    return int("".join(m.groups())) if m else 0


def group_key(rel):
    stem = os.path.splitext(os.path.basename(rel))[0]
    return os.path.join(os.path.dirname(rel),
                        re.sub(r"[_\-. ()]+", "", HINT_RE.sub("", stem)).lower() or stem.lower())


def paragraphs(text, max_chars=1400):
    """按空行切段；超长段再按行切窗，行号区间仍可核对。"""
    blocks, buf, start = [], [], None
    for i, ln in enumerate(text.splitlines(), 1):
        if ln.strip():
            start = start or i
            buf.append((i, ln.strip()))
        elif buf:
            blocks.append((start, buf[-1][0], buf))
            buf, start = [], None
    if buf:
        blocks.append((start, buf[-1][0], buf))
    out = []
    for s, e, items in blocks:
        whole = " ".join(t for _, t in items)
        if len(whole) <= max_chars:
            out.append((s, e, whole, False))
            continue
        cur, size = [], 0
        for ln, t in items:
            if cur and size + len(t) > max_chars:
                out.append((cur[0][0], cur[-1][0], " ".join(x[1] for x in cur), True))
                cur, size = [], 0
            cur.append((ln, t))
            size += len(t) + 1
        if cur:
            out.append((cur[0][0], cur[-1][0], " ".join(x[1] for x in cur), True))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--materials", nargs="+", required=True)
    ap.add_argument("--out", default="work/kb")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    files, chunks = [], []
    for root in a.materials:
        if not os.path.exists(root):
            print("warn: materials path missing:", root)
            continue
        single = os.path.isfile(root)
        walk = [(os.path.dirname(root), [], [os.path.basename(root)])] if single else os.walk(root)
        for dirpath, _, names in walk:
            for n in sorted(names):
                p = dirpath if single else os.path.join(dirpath, n)
                if not os.path.isfile(p) or n.startswith("."):
                    continue
                rel = os.path.relpath(p, os.path.dirname(root) if single else root)
                text = extract(p)
                files.append({"path": p, "rel_path": rel, "bytes": os.path.getsize(p),
                              "ext": os.path.splitext(n)[1].lower(),
                              "sha1": hashlib.sha1(open(p, "rb").read()).hexdigest(),
                              "readable": not is_unreadable(text), "mtime": os.path.getmtime(p),
                              "version_hint": (HINT_RE.search(n).group(0).strip("_-. ").lower()
                                               if HINT_RE.search(n) else ""), "dup_group": ""})
                if is_unreadable(text):
                    continue
                for s, e, body, approx in paragraphs(text):
                    chunks.append({"cid": "C%04d" % (len(chunks) + 1), "file": rel, "path": p,
                                   "start_line": s, "end_line": e, "chars": len(body),
                                   "approx_lines": approx, "text": body})
    by_sha, dups = {}, []
    for f in files:
        by_sha.setdefault(f["sha1"], []).append(f)
    for sha, grp in by_sha.items():
        if len(grp) > 1:
            gid = "DUP%d" % (len(dups) + 1)
            for f in grp:
                f["dup_group"] = gid
            dups.append({"group": gid, "sha1": sha, "files": [f["rel_path"] for f in grp],
                         "note": "字节完全相同；不合并，引用时只引一份并注明副本"})
    by_key, variants = {}, []
    for f in files:
        if not f["dup_group"]:
            by_key.setdefault(group_key(f["rel_path"]), []).append(f)
    for key, grp in by_key.items():
        if len(grp) < 2:
            continue
        ranked = sorted(grp, key=lambda f: (version_rank(f["rel_path"]), f["mtime"]))
        variants.append({"group": "VER%d" % (len(variants) + 1), "key": key,
                         "files": [f["rel_path"] for f in ranked],
                         "latest": ranked[-1]["rel_path"],
                         "superseded": [f["rel_path"] for f in ranked[:-1]],
                         "basis": "文件名版本号/日期优先，其余按 mtime；仅依据文件名与文件时间"})

    with open(os.path.join(a.out, "files.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["rel_path", "bytes", "ext", "sha1", "readable", "mtime",
                                           "version_hint", "dup_group", "path"], extrasaction="ignore")
        w.writeheader()
        w.writerows(files)
    dump({"exact_duplicates": dups, "variant_groups": variants}, os.path.join(a.out, "versions.json"))
    dump(chunks, os.path.join(a.out, "chunks.json"))
    summary = {"materials": a.materials, "files": len(files), "chunks": len(chunks),
               "unreadable": [f["rel_path"] for f in files if not f["readable"]],
               "ext": sorted({f["ext"] for f in files}),
               "exact_duplicate_groups": len(dups), "variant_groups": len(variants)}
    dump(summary, os.path.join(a.out, "summary.json"))
    print("files=%d chunks=%d dup_groups=%d variant_groups=%d unreadable=%d"
          % (len(files), len(chunks), len(dups), len(variants), len(summary["unreadable"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
