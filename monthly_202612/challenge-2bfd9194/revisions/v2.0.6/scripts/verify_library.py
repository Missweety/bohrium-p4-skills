#!/usr/bin/env python3
"""verify_library.py - machine-check the ingest: closure, hashes, provenance, rollback, idempotency.

Writes work/checks.json with per-check items and a boolean metrics map.
Exit 0 even when a check fails (the failure is recorded, not hidden); run_case uses metrics
to decide status=ok/partial.
"""
import argparse
import hashlib
import json
import os
import re


def load(path, default=None):
    if not os.path.exists(path):
        return default if default is not None else {}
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="work/inventory.json")
    ap.add_argument("--plan", default="work/plan.json")
    ap.add_argument("--metadata", default="work/metadata.json")
    ap.add_argument("--manifest", default="work/manifest.json")
    ap.add_argument("--operations", default="work/operations.json")
    ap.add_argument("--versions", default="work/versions.json")
    ap.add_argument("--library", default="/app/output/library")
    ap.add_argument("--out", default="work/checks.json")
    ap.add_argument("--rollback", default="work/rollback.sh")
    a = ap.parse_args()
    inv = load(a.inventory)
    plan = load(a.plan)
    meta = load(a.metadata)
    manifest = load(a.manifest).get("library", [])
    ops = load(a.operations)
    items = []

    def add(name, ok, detail):
        items.append({"name": name, "ok": bool(ok), "detail": detail})

    planned = len(plan.get("items", []))
    scanned = len(inv.get("entries", []))
    unplannable = [e for e in inv.get("entries", []) if not e.get("sha256") or not e.get("readable")]
    add("count_closure", scanned == planned + len(unplannable),
        "scanned=%d planned=%d unplannable=%d skipped_records=%d"
        % (scanned, planned, len(unplannable), len(inv.get("skipped", []))))

    verified = all(r.get("verified") for r in manifest)
    add("all_copies_verified", verified and bool(manifest),
        "verified=%d/%d" % (sum(1 for r in manifest if r.get("verified")), len(manifest)))

    hash_bad, missing = [], []
    for r in manifest:
        p = os.path.join(a.library, r["dest"])
        if not os.path.exists(p):
            missing.append(r["dest"])
        elif not r.get("duplicate_of") and sha256(p) != r.get("sha256"):
            hash_bad.append(r["dest"])
    add("manifest_files_exist", not missing, "missing=%s" % (missing[:5] or "none"))
    add("recomputed_hash_match", not hash_bad, "mismatch=%s" % (hash_bad[:5] or "none"))

    # duplicate_of consistency: dangling target, content mismatch, self/different cycles
    by_dest = {}
    for r in manifest:
        by_dest.setdefault(r.get("dest"), []).append(r)
    dup_problems = []
    dup_graph = {}
    for r in manifest:
        target = r.get("duplicate_of")
        if not target:
            continue
        dest = r.get("dest")
        if target not in by_dest:
            dup_problems.append("%s->dangling:%s" % (dest, target))
            continue
        if target == dest:
            canon = [x for x in by_dest.get(dest, []) if not x.get("duplicate_of")]
            if not canon:
                dup_problems.append("%s->self_without_canonical" % dest)
            elif all(x.get("sha256") != r.get("sha256") for x in canon):
                dup_problems.append("%s->content_differs:%s" % (dest, target))
        else:
            if all(x.get("sha256") != r.get("sha256") for x in by_dest.get(target, [])):
                dup_problems.append("%s->content_differs:%s" % (dest, target))
            dup_graph[dest] = target
    # cycle detection for explicit dest->target links
    for start in list(dup_graph):
        seen, cur = set(), start
        while cur in dup_graph:
            if cur in seen:
                dup_problems.append("%s->cycle" % start)
                break
            seen.add(cur)
            cur = dup_graph[cur]
    add("duplicate_links_valid", not dup_problems,
        "problems=%s" % (dup_problems[:8] or "none"))

    # version chain consistency (supersedes targets exist, acyclic, not identical-content)
    ver_doc = load(a.versions, {})
    ver_problems = []
    chain_nodes = {}
    for chain in ver_doc.get("version_relations", {}).get("chains", []) or []:
        members = chain.get("order", [])
        sup = chain.get("supersedes") or {}
        for m in members:
            if m not in by_dest:
                ver_problems.append("member_not_in_manifest:%s" % m)
        for key, target in sup.items():
            chain_nodes[key] = target
            if key not in by_dest:
                ver_problems.append("supersedes_key_not_in_manifest:%s" % key)
            if target is None:
                continue
            if target not in by_dest:
                ver_problems.append("supersedes_dangling:%s->%s" % (key, target))
                continue
            if target == key:
                ver_problems.append("supersedes_self:%s" % key)
            elif by_dest[target][0].get("sha256") == by_dest[key][0].get("sha256"):
                ver_problems.append("supersedes_identical_content:%s->%s" % (key, target))
    for start in list(chain_nodes):
        seen, cur = set(), start
        while cur in chain_nodes and chain_nodes.get(cur) is not None:
            if cur in seen:
                ver_problems.append("supersedes_cycle:%s" % start)
                break
            seen.add(cur)
            cur = chain_nodes[cur]
    add("version_chain_valid", not ver_problems,
        "problems=%s" % (ver_problems[:8] or "none"))

    on_disk = set()
    for dirpath, _, names in os.walk(a.library):
        for n in names:
            on_disk.add(os.path.relpath(os.path.join(dirpath, n), a.library).replace(os.sep, "/"))
    expected = {r["dest"] for r in manifest if not r.get("duplicate_of")}
    add("no_unlisted_files", on_disk == expected,
        "on_disk=%d expected=%d extra=%s" % (len(on_disk), len(expected), sorted(on_disk - expected)[:5]))

    rel_to_dest = {}
    for it in plan.get("items", []):
        if it.get("action") == "ingest":
            rel_to_dest[it.get("rel")] = it.get("dest")
        elif it.get("action") == "duplicate_link":
            rel_to_dest[it.get("rel")] = it.get("dest")
    meta_dests = {rel_to_dest.get(m.get("dest"), m.get("dest")) for m in meta.get("metadata", [])}
    add("metadata_rows_match", expected <= meta_dests,
        "metadata=%d ingested=%d missing=%s" % (len(meta_dests), len(expected), sorted(expected - meta_dests)[:5]))

    bad_prov = []
    for m in meta.get("metadata", []):
        srcs = m.get("field_sources") or {}
        for field in ("title", "authors", "year", "doi", "journal", "project", "doc_type", "version"):
            if m.get(field) not in (None, "", "project_unspecified") and field not in srcs:
                bad_prov.append("%s:%s" % (m.get("dest"), field))
    add("metadata_provenance", not bad_prov, "fields_without_source=%s" % (bad_prov[:8] or "none"))

    bad_year = [m.get("dest") for m in meta.get("metadata", [])
                if m.get("year") is not None and not re.fullmatch(r"\d{4}", str(m.get("year")))]
    add("year_format_or_null", not bad_year, "invalid_year=%s" % (bad_year[:5] or "none"))

    rollback = ""
    if os.path.exists(a.rollback):
        rollback = open(a.rollback, encoding="utf-8").read()
    uncovered = [d for d in expected if d not in rollback]
    add("rollback_covers_ingested", not uncovered, "uncovered=%s" % (uncovered[:5] or "none"))

    src_bad = []
    for e in inv.get("entries", []):
        if e.get("sha256") and os.path.exists(e.get("path", "")):
            try:
                if sha256(e["path"]) != e["sha256"]:
                    src_bad.append(e.get("source"))
            except Exception:  # noqa: BLE001
                src_bad.append(e.get("source"))
    add("sources_untouched", not src_bad, "changed_sources=%s" % (src_bad[:5] or "none"))

    lib_abs = os.path.abspath(a.library)
    roots = [os.path.abspath(r) for r in inv.get("roots", []) if r]
    overlaps_source = any(lib_abs == r or lib_abs.startswith(r + os.sep) or r.startswith(lib_abs + os.sep)
                          for r in roots)
    add("library_inside_output",
        os.path.basename(lib_abs) == "library" and not overlaps_source,
        "%s (overlaps_source=%s)" % (lib_abs, overlaps_source))
    c = ops.get("counts", {})
    add("operations_count_match",
        c.get("ingested", 0) + c.get("skipped", 0) + c.get("duplicate_linked", 0) >= scanned,
        json.dumps(c, ensure_ascii=False))
    add("conflicts_have_records",
        all(any(o.get("dest") == r["dest"] and o.get("reason") in
                ("dest_hash_mismatch", "planned_name_collision")
                for o in ops.get("operations", []))
            for r in manifest if "__conflict" in r["dest"]),
        "conflict_rows=%d" % sum(1 for r in manifest if "__conflict" in r["dest"]))

    metrics = {i["name"]: i["ok"] for i in items}
    dump({"items": items, "metrics": metrics,
          "summary": {"all_ok": all(metrics.values()),
                      "failed": [k for k, v in metrics.items() if not v],
                      "counts": {"manifest": len(manifest), "scanned": scanned,
                                 "planned": planned, "skipped_records": len(inv.get("skipped", []))}}}, a.out)
    print("checks %d/%d pass" % (sum(1 for v in metrics.values() if v), len(metrics)))
    for i in items:
        if not i["ok"]:
            print("  FAIL", i["name"], "-", i["detail"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
