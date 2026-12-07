#!/usr/bin/env python3
"""按 rubric 独立复算一次文献库整理结果：不 import 被测脚本，只读磁盘与产物。

  python3 eval/metrics.py                 # 默认复算 examples/_out/positive
  python3 eval/metrics.py --out OUT --source SRC

退出码：全部通过 0，否则 1。evidence 给出文件路径 + 字段名。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive")
LIB = "library"
HELPERS = {"index.json", "inventory.json", "operations.json", "relations.json",
           "queries.json", "skipped.json", "tree.json"}
REQUIRED = ("case_id", "status", "files", "tree", "duplicates", "relations", "skipped")
STATUS_ENUM = ("ok", "partial", "blocked")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--source", default=None, help="可选：源目录，用于独立核对源文件未被删除/改写")
    a = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        add("result_exists", False, "%s 不存在（先跑 python3 examples/selftest.py）" % res_path)
        return report(checks)
    res = load(res_path)
    lib = os.path.join(a.out, LIB)

    missing = [k for k in REQUIRED if k not in res]
    add("result_schema", not missing, "%s 缺顶层字段=%s" % (res_path, missing or "无"))
    add("status_enum", res.get("status") in STATUS_ENUM,
        "%s:status=%r" % (res_path, res.get("status")))
    add("status_not_partial_without_reason",
        res.get("status") != "partial" or bool(res.get("uncertainty") or res.get("skipped")),
        "%s:status=%s, uncertainty=%d 条, skipped=%d 条"
        % (res_path, res.get("status"), len(res.get("uncertainty") or []), len(res.get("skipped") or [])))

    files = res.get("files") or []
    add("files_nonempty", bool(files), "%s:files 条数=%d" % (res_path, len(files)))

    absent, hash_bad = [], []
    for f in files:
        target = f.get("target") or ""
        p = os.path.join(lib, target)
        if not target or not os.path.exists(p):
            absent.append(target)
        elif sha256(p) != f.get("sha256"):
            hash_bad.append(target)
    add("files_exist_and_hash_match", not absent and not hash_bad,
        "%s/files[]: 缺失=%s, 哈希不符=%s" % (res_path, absent[:3] or "none", hash_bad[:3] or "none"))

    on_disk = set()
    for dirpath, dirnames, names in os.walk(lib):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]  # .library-cache 为内部缓存
        for n in names:
            if dirpath == lib and n in HELPERS:
                continue
            on_disk.add(os.path.relpath(os.path.join(dirpath, n), lib).replace(os.sep, "/"))
    indexed = {f.get("target") for f in files}
    add("no_unindexed_files", on_disk == indexed,
        "%s 与 %s/files[].target 差集=%s" % (lib, res_path, sorted(on_disk ^ indexed)[:4]))

    index = load(os.path.join(lib, "index.json"), {}) or {}
    add("index_coverage_complete", (index.get("coverage") or {}).get("unplanned") == 0,
        "%s/coverage.unplanned=%s" % (os.path.join(lib, "index.json"),
                                      (index.get("coverage") or {}).get("unplanned")))

    rel = load(os.path.join(lib, "relations.json"), {}) or {}
    groups = rel.get("relations") or []
    bad_basis = [g for g in groups if not (g.get("type") and g.get("members"))]
    add("relations_shape", not bad_basis and bool(groups),
        "%s:relations 组数=%d, 缺 type/members 的组=%d"
        % (os.path.join(lib, "relations.json"), len(groups), len(bad_basis)))
    byte_groups = [g for g in groups if g.get("type") == "byte_identical"]
    members_alive = all(os.path.exists(os.path.join(lib, m.get("target") or ""))
                        for g in byte_groups for m in g.get("members") or [])
    add("duplicates_never_deleted", bool(byte_groups) and members_alive,
        "%s:byte_identical 组=%d, 成员文件都在磁盘=%s"
        % (os.path.join(lib, "relations.json"), len(byte_groups), members_alive))
    add("duplicates_auto_delete_false",
        all(g.get("auto_delete") in (False, None) for g in groups),
        "%s:出现 auto_delete=true 的组=%d"
        % (os.path.join(lib, "relations.json"), sum(1 for g in groups if g.get("auto_delete") is True)))

    skipped = res.get("skipped") or []
    add("skipped_have_reason",
        all(s.get("reason") or s.get("reason_code") for s in skipped) if skipped else True,
        "%s:skipped=%d 条, 缺 reason 的=%d"
        % (res_path, len(skipped), sum(1 for s in skipped if not (s.get("reason") or s.get("reason_code")))))

    queries = load(os.path.join(lib, "queries.json"), {}) or {}
    qs = queries.get("queries") or []
    hits = [h for q in qs for h in q.get("hits") or []]
    add("queries_have_locator",
        all(h.get("target") and h.get("locator") for h in hits),
        "%s:命中=%d 条, 缺 target/locator 的=%d"
        % (os.path.join(lib, "queries.json"), len(hits),
           sum(1 for h in hits if not (h.get("target") and h.get("locator")))))

    ops = load(os.path.join(lib, "operations.json"), {}) or {}
    op_rows = ops.get("operations") or ops.get("items") or []
    add("operations_recorded", bool(op_rows) and all(
        (o.get("source") and o.get("target")) or (o.get("op") and o.get("target")) for o in op_rows),
        "%s:记录=%d 条" % (os.path.join(lib, "operations.json"), len(op_rows)))

    if a.source:
        src_missing = []
        for f in files:
            src = f.get("source")
            if src and not os.path.exists(os.path.join(a.source, src)):
                src_missing.append(src)
        add("sources_retained", not src_missing,
            "%s 中被删除的源文件=%s" % (a.source, src_missing[:4] or "none"))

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
