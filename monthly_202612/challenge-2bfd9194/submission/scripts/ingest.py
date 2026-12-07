#!/usr/bin/env python3
"""ingest.py - copy planned files into the library, verify hashes, write the audit trail.

Never moves or deletes source files. Never overwrites an existing different file.
Outputs: library/**, manifest.csv, metadata.csv, operations.jsonl, skipped.csv, rollback.sh,
         versions.json, tree.json, summary.json (plus machine-readable manifest.json).
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
from datetime import datetime

VERSION_TOKEN = re.compile(r"(?:^|[_\-\s(])(v\d+(?:\.\d+)?|final|draft|revised|revision|修订|终稿|副本|copy)(?:$|[_\-\s).])", re.I)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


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


def norm_stem(name):
    stem = os.path.splitext(name)[0]
    return VERSION_TOKEN.sub("_", stem).strip("_ -.").lower()


def version_key(item):
    m = VERSION_TOKEN.search(os.path.basename(item.get("dest") or ""))
    token = m.group(1).lower() if m else ""
    num = re.search(r"v?(\d+(?:\.\d+)?)", token)
    return (1 if m else 0, float(num.group(1)) if num else 0.0, item.get("mtime") or "")


def build_versions(items, meta_by_dest):
    groups, chains = [], []
    by_hash = {}
    for it in items:
        if it["action"] == "ingest":
            by_hash.setdefault(it["sha256"], []).append(it)
    gi = 0
    for h, members in by_hash.items():
        if len(members) > 1:
            gi += 1
            groups.append({"group_id": "G%d" % gi, "kind": "exact_duplicate",
                           "members": [m["dest"] for m in members], "basis": ["sha256"]})
    variants = {}
    for it in items:
        if it["action"] != "ingest":
            continue
        key = norm_stem(os.path.basename(it["dest"]))
        if key:
            variants.setdefault(key, []).append(it)
    for key, members in variants.items():
        if len(members) < 2:
            continue
        gi += 1
        groups.append({"group_id": "G%d" % gi, "kind": "name_variant",
                       "members": [m["dest"] for m in members],
                       "basis": ["normalized_name"]})
        ordered = sorted(members, key=version_key)
        chain = {"stem": key, "order": [m["dest"] for m in ordered], "supersedes": {},
                 "basis": "version_token_then_mtime"}
        has_token = [bool(VERSION_TOKEN.search(os.path.basename(m["dest"]))) for m in ordered]
        if not any(has_token):
            chain["basis"] = "insufficient_evidence"
            for a, b in zip(ordered, ordered[1:]):
                chain["supersedes"][b["dest"]] = None
        else:
            for a, b in zip(ordered, ordered[1:]):
                chain["supersedes"][b["dest"]] = a["dest"]
        chains.append(chain)
    return {"groups": groups, "chains": chains}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="work/plan.json")
    ap.add_argument("--metadata", default="work/metadata.json")
    ap.add_argument("--inventory", default="work/inventory.json")
    ap.add_argument("--work", default="work")
    ap.add_argument("--out", default="/app/output")
    a = ap.parse_args()
    plan = load(a.plan)
    meta = load(a.metadata) if os.path.exists(a.metadata) else {"metadata": []}
    inv = load(a.inventory) if os.path.exists(a.inventory) else {"entries": [], "skipped": []}
    meta_by_rel = {m.get("dest"): m for m in meta.get("metadata", [])}
    mtime_by_rel = {e.get("rel"): e.get("mtime") for e in inv.get("entries", [])}

    lib_root = os.path.join(a.out, "library")
    os.makedirs(lib_root, exist_ok=True)
    operations, manifest, meta_rows, skipped = [], [], [], []
    now = datetime.now().astimezone().isoformat(timespec="seconds")

    for s in inv.get("skipped", []):
        skipped.append({"source": s.get("source"), "reason": s.get("reason"), "bytes": s.get("bytes")})

    for item in plan.get("items", []):
        rel = item.get("rel")
        m = meta_by_rel.get(rel, {})
        if item["action"] == "duplicate_link":
            operations.append({"op": "duplicate_link", "source": item.get("source"),
                               "dest": item.get("dest"), "sha256": item["sha256"],
                               "bytes": item.get("bytes"), "at": now, "result": "linked_not_copied"})
            manifest.append({"dest": item.get("dest"), "source": item.get("source"),
                             "sha256": item["sha256"], "bytes": item.get("bytes"),
                             "doc_type": item.get("doc_type"), "project": item.get("project"),
                             "year": item.get("year"), "version": item.get("version"),
                             "verified": True, "duplicate_of": item.get("dest")})
            continue

        dest_rel = item.get("dest")
        dest_abs = os.path.join(lib_root, dest_rel)
        src = item.get("source_path")
        action, verified, reason = "ingest", True, None
        if "__conflict" in dest_rel:
            action, reason = "conflict_renamed", "planned_name_collision"
        try:
            os.makedirs(os.path.dirname(dest_abs), exist_ok=True)
            if os.path.exists(dest_abs):
                if sha256(dest_abs) == item["sha256"]:
                    action = "already_present"
                    reason = reason or "same_sha256_exists"
                else:
                    stem, ext = os.path.splitext(dest_rel)
                    n = 2
                    while os.path.exists(os.path.join(lib_root, "%s__conflict%d%s" % (stem, n, ext))):
                        n += 1
                    dest_rel = "%s__conflict%d%s" % (stem, n, ext)
                    dest_abs = os.path.join(lib_root, dest_rel)
                    action, reason = "conflict_renamed", "dest_hash_mismatch"
                    shutil.copy2(src, dest_abs)
            else:
                shutil.copy2(src, dest_abs)
            copied = sha256(dest_abs)
            verified = copied == item["sha256"]
            if not verified:
                reason = "hash_mismatch_after_copy"
            operations.append({"op": action, "source": item.get("source"), "dest": dest_rel,
                               "sha256": copied, "source_sha256": item["sha256"],
                               "bytes": os.path.getsize(dest_abs), "at": now,
                               "result": "ok" if verified else "failed", "reason": reason})
        except Exception as exc:  # noqa: BLE001
            verified = False
            reason = "copy_failed:%s" % str(exc)[:80]
            skipped.append({"source": item.get("source"), "reason": reason, "bytes": item.get("bytes")})
            operations.append({"op": "ingest", "source": item.get("source"), "dest": dest_rel,
                               "at": now, "result": "failed", "reason": reason})
            continue

        manifest.append({"dest": dest_rel, "source": item.get("source"), "sha256": item["sha256"],
                         "bytes": item.get("bytes"), "doc_type": item.get("doc_type"),
                         "project": item.get("project"), "year": item.get("year"),
                         "version": item.get("version"), "verified": verified,
                         "duplicate_of": None})
        meta_rows.append({
            "dest": dest_rel,
            "title": m.get("title"), "authors": m.get("authors"), "year": m.get("year"),
            "doi": m.get("doi"), "journal": m.get("journal"), "project": m.get("project"),
            "doc_type": m.get("doc_type") or item.get("doc_type"), "version": m.get("version"),
            "tags": m.get("tags"),
            "field_sources": json.dumps(m.get("field_sources") or {}, ensure_ascii=False),
            "confidence": m.get("confidence"), "missing_fields": ",".join(m.get("missing_fields") or []),
            "conflicts": json.dumps(m.get("conflicts") or [], ensure_ascii=False),
        })

    # version relations need mtime for tie-breaks
    for it in plan.get("items", []):
        it["mtime"] = mtime_by_rel.get(it.get("rel"))
    versions = build_versions(plan.get("items", []), {r["dest"]: r for r in meta_rows})

    tree = {}
    for row in manifest:
        parts = row["dest"].split("/")
        for i in range(1, len(parts)):
            node = "/".join(parts[:i])
            tree.setdefault(node, [])
            child = parts[i] if i == 1 else parts[i]
            if child not in tree[node]:
                tree[node].append(child)

    # rollback: only removes copies created in this run, never sources
    lines = ["#!/bin/sh", "# Generated by research-library-intake. Removes only copies under output/library.",
             'BASE="$(cd "$(dirname "$0")" && pwd)"', 'test -d "$BASE/library" || exit 0']
    for row in manifest:
        if row.get("verified") and not row.get("duplicate_of"):
            lines.append('rm -f "$BASE/library/%s"' % row["dest"].replace('"', '\\"'))
    lines.append('echo "rollback done: %d copies removed (sources untouched)"' % len(manifest))
    rollback = os.path.join(a.work, "rollback.sh")
    os.makedirs(a.work, exist_ok=True)
    with open(rollback, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(rollback, 0o755)

    with open(os.path.join(a.work, "manifest.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(manifest[0].keys()) if manifest else
                           ["dest", "source", "sha256", "bytes", "verified"])
        w.writeheader()
        w.writerows(manifest)
    with open(os.path.join(a.work, "metadata.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(meta_rows[0].keys()) if meta_rows else
                           ["dest", "title", "authors", "year", "doi", "journal", "project"])
        w.writeheader()
        w.writerows(meta_rows)
    with open(os.path.join(a.work, "skipped.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["source", "reason", "bytes"])
        w.writeheader()
        w.writerows(skipped)
    with open(os.path.join(a.work, "operations.jsonl"), "w", encoding="utf-8") as fh:
        for op in operations:
            fh.write(json.dumps(op, ensure_ascii=False) + "\n")

    counts = {
        "scanned": len(inv.get("entries", [])), "planned": len(plan.get("items", [])),
        "ingested": sum(1 for r in manifest if not r.get("duplicate_of")),
        "duplicate_linked": sum(1 for r in manifest if r.get("duplicate_of")),
        "skipped": len(skipped), "conflicts": sum(1 for r in manifest if "__conflict" in r["dest"]),
    }
    dump({"library": manifest}, os.path.join(a.work, "manifest.json"))
    dump({"operations": operations, "counts": counts,
          "rollback": "rollback.sh",
          "recovery": {"rollback_script": "rollback.sh",
                       "restore_map": {row["dest"]: row["source"] for row in manifest
                                       if not row.get("duplicate_of")},
                       "note": "delete only copies under output/library; sources were never moved"}},
         os.path.join(a.work, "operations.json"))
    dump({"version_relations": versions}, os.path.join(a.work, "versions.json"))
    dump(tree, os.path.join(a.work, "tree.json"))
    dump({"skipped": skipped}, os.path.join(a.work, "skipped.json"))

    unverified = [r["dest"] for r in manifest if not r.get("verified")]
    missing_meta = sum(1 for r in meta_rows if not r.get("title"))
    conflict_meta = len(meta.get("conflicts") or [])
    status = "ok" if (not skipped and not unverified and counts["conflicts"] == 0) else "partial"
    limits = []
    if skipped:
        limits.append("%d 个文件未入库：%s" % (len(skipped), ", ".join(sorted({s["reason"] for s in skipped}))))
    if unverified:
        limits.append("复制后哈希不符：%s" % ", ".join(unverified[:5]))
    if counts["conflicts"]:
        limits.append("%d 个同名不同内容目标已加 __conflictN，需人工确认命名" % counts["conflicts"])
    if missing_meta:
        limits.append("%d 件缺少标题字段，未推断" % missing_meta)
    if conflict_meta:
        limits.append("%d 个字段存在来源冲突，已并列记录" % conflict_meta)
    notes = []
    if inv.get("empty_dirs"):
        notes.append("%d 个空目录未入库" % len(inv["empty_dirs"]))
    if inv.get("unreadable_dirs"):
        notes.append("%d 个无权限目录未遍历" % len(inv["unreadable_dirs"]))
    if inv.get("archives"):
        notes.append("%d 个压缩包已展开，逐成员入库" % len(inv["archives"]))
    dump({"status": status, "limits": "；".join(limits) if limits else "无已知限制",
          "uncertainty": notes + (["版本链仅在存在版本标记时给出"] if versions["chains"] else []),
          "sources": [{"path": p, "kind": "materials_root"} for p in inv.get("roots", [])] +
                     [{"path": t.get("path"), "kind": "sidecar_table", "rows": t.get("rows")}
                      for t in meta.get("sidecars", [])],
          "changes": [{"at": now, "action": "library_ingest", "counts": counts,
                       "note": "copy only; source tree untouched"}]},
         os.path.join(a.work, "summary.json"))
    print("ingested=%d duplicate_linked=%d skipped=%d conflicts=%d status=%s" %
          (counts["ingested"], counts["duplicate_linked"], counts["skipped"], counts["conflicts"], status))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
