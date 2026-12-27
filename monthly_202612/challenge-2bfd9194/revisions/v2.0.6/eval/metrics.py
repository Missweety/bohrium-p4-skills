#!/usr/bin/env python3
"""按 rubric 独立复算一次落库结果：不 import 被测脚本，只读磁盘与产物。

  python3 eval/metrics.py                     # 默认用 examples/_out/positive
  python3 eval/metrics.py --out OUT --materials MATERIALS_DIR

退出码：全部通过 0，否则 1。evidence 一律给出文件路径 + 字段名。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive")

REQUIRED_RESULT_KEYS = ("case_id", "status", "library", "metadata", "version_relations",
                        "operation_evidence", "failures", "checks")
STATUS_ENUM = ("ok", "success", "partial", "blocked")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--materials", default=None,
                    help="可选的合成/真实材料根目录，用于独立复核源文件未被改写")
    a = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        add("result_exists", False, "%s 不存在（先跑 python3 examples/selftest.py）" % res_path)
        return report(checks)
    res = read_json(res_path)

    missing = [k for k in REQUIRED_RESULT_KEYS if k not in res]
    add("result_schema", not missing,
        "result.json 缺字段=%s" % (missing or "无"))
    add("status_enum", res.get("status") in STATUS_ENUM,
        "result.json:status=%r" % res.get("status"))

    lib = res.get("library") or []
    add("library_nonempty", bool(lib), "result.json:library 行数=%d" % len(lib))

    lib_root = os.path.join(a.out, "library")
    on_disk = set()
    for dirpath, _, names in os.walk(lib_root):
        for n in names:
            on_disk.add(os.path.relpath(os.path.join(dirpath, n), lib_root).replace(os.sep, "/"))
    ingested = {r.get("dest") for r in lib if not r.get("duplicate_of")}
    add("library_matches_disk", on_disk == ingested,
        "%s/library: on_disk=%d, result.library 非副本行=%d, 差集=%s"
        % (lib_root, len(on_disk), len(ingested), sorted(on_disk ^ ingested)[:4]))

    hash_bad, absent = [], []
    for r in lib:
        p = os.path.join(lib_root, r.get("dest") or "")
        if not os.path.exists(p):
            absent.append(r.get("dest"))
        elif not r.get("duplicate_of") and sha256(p) != r.get("sha256"):
            hash_bad.append(r.get("dest"))
    add("copies_verified_by_recompute", not absent and not hash_bad,
        "library/: 缺失=%s, 哈希不符=%s" % (absent[:3] or "none", hash_bad[:3] or "none"))

    manifest_path = os.path.join(a.out, "manifest.csv")
    header = []
    rows = []
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
            header = list(rows[0].keys()) if rows else []
    add("manifest_csv_contract",
        os.path.exists(manifest_path) and {"dest", "source", "sha256", "verified"} <= set(header),
        "%s 表头=%s 行数=%d" % (manifest_path, header, len(rows)))
    add("manifest_rows_equal_library", len(rows) == len(lib),
        "manifest.csv 行数=%d vs result.json:library=%d" % (len(rows), len(lib)))

    ops_path = os.path.join(a.out, "operations.jsonl")
    ops, bad_ops = [], 0
    if os.path.exists(ops_path):
        with open(ops_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    ops.append(json.loads(line))
                except ValueError:
                    bad_ops += 1
    add("operations_jsonl_parsable", bool(ops) and bad_ops == 0,
        "%s 事件=%d 坏行=%d" % (ops_path, len(ops), bad_ops))
    add("operations_have_result",
        all(o.get("op") and o.get("dest") and o.get("result") for o in ops) if ops else False,
        "operations.jsonl: 缺 op/dest/result 的事件=%d"
        % sum(1 for o in ops if not (o.get("op") and o.get("dest") and o.get("result"))))

    rollback = ""
    rb_path = os.path.join(a.out, "rollback.sh")
    if os.path.exists(rb_path):
        rollback = open(rb_path, encoding="utf-8").read()
    uncovered = [d for d in ingested if d not in rollback]
    add("rollback_covers_ingested", not uncovered,
        "%s 未覆盖=%s" % (rb_path, uncovered[:4] or "none"))

    meta = res.get("metadata") or []
    # result.json 的 metadata[].dest 用的是**源目录相对路径**（extract_metadata 的 rel），
    # 与 library[].dest（落库路径）不是同一套命名；这里按 manifest.csv 的 source 反推源相对路径。
    src_rels = set()
    for row in rows:
        src = (row.get("source") or "").replace("\\", "/")
        src_rels.add(src.split("/", 1)[1] if "/" in src else src)
    meta_dests = {m.get("dest") for m in meta}
    add("metadata_rows_cover_sources", src_rels <= meta_dests,
        "result.json:metadata=%d；manifest.csv 源文件=%d；未覆盖=%s"
        % (len(meta), len(src_rels), sorted(src_rels - meta_dests)[:4] or "none"))

    bad_prov, bad_year = [], []
    for m in meta:
        srcs = set((m.get("field_sources") or {}).keys())
        for field in ("title", "authors", "year", "doi", "journal", "project", "doc_type", "version"):
            if m.get(field) not in (None, "", "project_unspecified") and field not in srcs:
                bad_prov.append("%s:%s" % (m.get("dest"), field))
        if m.get("year") is not None and not (str(m.get("year")).isdigit()
                                             and len(str(m.get("year"))) == 4):
            bad_year.append(m.get("dest"))
    add("metadata_provenance", not bad_prov,
        "result.json:metadata[].field_sources 缺来源字段=%s" % (bad_prov[:5] or "none"))
    add("metadata_year_format", not bad_year,
        "result.json:metadata[].year 非法=%s" % (bad_year[:5] or "none"))

    vr = res.get("version_relations") or {}
    groups = vr.get("groups") or []
    add("version_relations_shape",
        isinstance(groups, list) and all(g.get("group_id") and g.get("basis") for g in groups),
        "result.json:version_relations.groups=%d，basis 缺失=%d"
        % (len(groups), sum(1 for g in groups if not g.get("basis"))))
    dup = [r for r in lib if r.get("duplicate_of")]
    add("duplicates_recorded_not_copied", bool(dup) and all(r.get("verified") for r in dup),
        "result.json:library duplicate_of 行=%d" % len(dup))

    metrics = (res.get("checks") or {}).get("metrics") or {}
    add("internal_checks_all_true", bool(metrics) and all(metrics.values()),
        "result.json:checks.metrics 失败项=%s" % ([k for k, v in metrics.items() if not v] or "无"))

    if a.materials:
        src_bad = []
        for r in lib:
            if r.get("duplicate_of"):
                continue
            src = r.get("source") or ""
            rel = src.split("/", 1)[1] if "/" in src else os.path.basename(src)
            p = os.path.join(a.materials, rel)
            if not os.path.exists(p) or sha256(p) != r.get("sha256"):
                src_bad.append(rel)
        add("sources_untouched", not src_bad,
            "materials/ 中原文件与 manifest 哈希不符=%s" % (src_bad[:4] or "none"))

    return report(checks)


def report(checks):
    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: %s" % ", ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
