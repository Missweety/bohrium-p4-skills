#!/usr/bin/env python3
"""plan_layout.py - deterministic destination plan for each real file.

Rules: {project}/{year}/{doc_type}/{filename} unless the case supplies a template.
Exact content duplicates are linked to one destination instead of copied twice.
Name collisions between different content become __conflictN. Nothing is moved or overwritten.
"""
import argparse
import hashlib
import json
import os
import re

DEFAULT_TEMPLATE = "{project}/{year}/{doc_type}/{filename}"
BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def safe_name(name):
    stem, ext = os.path.splitext(name)
    stem = BAD_CHARS.sub("_", stem).strip(" .") or "unnamed"
    if len(stem) > 180:
        # Stable 8-hex content fingerprint; builtin hash() is salted per process and
        # made reruns plan a different destination for the same file.
        stem = stem[:171] + "_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return stem + ext


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="work/inventory.json")
    ap.add_argument("--metadata", default="work/metadata.json")
    ap.add_argument("--contract", default="work/contract.json")
    ap.add_argument("--out", default="work/plan.json")
    a = ap.parse_args()
    inv = load(a.inventory)
    meta = load(a.metadata) if os.path.exists(a.metadata) else {"metadata": [], "conflicts": []}
    contract = load(a.contract) if os.path.exists(a.contract) else {}

    template = contract.get("directory_template") or DEFAULT_TEMPLATE
    if not isinstance(template, str) or not template.strip():
        template = DEFAULT_TEMPLATE
    for placeholder in re.findall(r"{(\w+)}", template):
        if placeholder not in {"project", "year", "doc_type", "ext", "basename", "filename"}:
            template = DEFAULT_TEMPLATE
            break

    meta_by_rel = {m.get("dest"): m for m in meta.get("metadata", [])}
    entries = sorted([e for e in inv.get("entries", []) if e.get("sha256") and e.get("readable")],
                     key=lambda x: x.get("rel", ""))

    first_by_hash = {}
    used = {}
    items = []
    for e in entries:
        m = meta_by_rel.get(e.get("rel"), {})
        name = safe_name(os.path.basename(e["path"]))
        doc_type = m.get("doc_type") or "other"
        project = m.get("project") or "project_unspecified"
        year = str(m.get("year") or "year_unknown")
        if not re.fullmatch(r"\d{4}", year):
            year = "year_unknown"
        version = m.get("version")
        stem, ext = os.path.splitext(name)
        if version and version.lower() not in stem.lower():
            stem = "%s__%s" % (stem, re.sub(r"[^A-Za-z0-9._-]", "", str(version)))
        filename = stem + ext

        rel_dir = template.format(project=project, year=year, doc_type=doc_type,
                                  ext=ext.lstrip("."), basename=stem, filename=filename)
        rel_dir = re.sub(r"/+", "/", rel_dir).lstrip("/")
        if not rel_dir or rel_dir.startswith(".."):
            rel_dir = "unfiled/" + filename
        dest_dir = os.path.dirname(rel_dir)

        item = {
            "source": e.get("source"), "source_path": e.get("path"), "rel": e.get("rel"),
            "sha256": e.get("sha256"), "bytes": e.get("bytes"),
            "doc_type": doc_type, "project": project, "year": year, "version": version,
            "dest_dir": dest_dir, "action": "ingest", "reason": None,
        }

        dup_of = first_by_hash.get(e["sha256"])
        if dup_of:
            item["action"] = "duplicate_link"
            item["dest"] = dup_of
            item["reason"] = "exact_sha256_duplicate"
            items.append(item)
            continue

        dest = rel_dir
        n = 2
        while dest in used and used[dest] != e["sha256"]:
            s2, x2 = os.path.splitext(rel_dir)
            dest = "%s__conflict%d%s" % (s2, n, x2)
            n += 1
        used[dest] = e["sha256"]
        first_by_hash[e["sha256"]] = dest
        item["dest"] = dest
        items.append(item)

    counts = {"planned": len(items), "ingest": sum(1 for i in items if i["action"] == "ingest"),
              "duplicate_link": sum(1 for i in items if i["action"] == "duplicate_link"),
              "conflict_renames": sum(1 for i in items if "__conflict" in (i.get("dest") or ""))}
    dump({"template": template, "items": items, "counts": counts,
          "duplicate_groups": inv.get("duplicates", []),
          "source_skipped": inv.get("skipped", [])}, a.out)
    print("plan items=%d ingest=%d duplicate_link=%d conflicts=%d" %
          (counts["planned"], counts["ingest"], counts["duplicate_link"], counts["conflict_renames"]))
    return 0 if items else 2


if __name__ == "__main__":
    raise SystemExit(main())
