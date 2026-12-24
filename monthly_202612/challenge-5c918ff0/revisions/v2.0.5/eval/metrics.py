#!/usr/bin/env python3
"""独立复算一次 merge_records 的输出（不 import 被测脚本），按 eval/rubric.json 给证据。

  python3 eval/metrics.py --out examples/_out/positive [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读、不联网、不修改输出。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

FIELDS = ("doi", "pmid", "title", "authors", "year", "journal", "type")
STATUSES = {"present", "missing", "unknown"}


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", help="case.json，用于核对 result.json 的契约字段")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    merged = load(os.path.join(args.out, "merged.json"))
    check("merged_json_exists", merged is not None, os.path.join(args.out, "merged.json"))
    if merged is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    stats = merged.get("stats") or {}
    check("record_count_closure",
          stats.get("records_valid", 0) + stats.get("records_dropped", 0)
          == stats.get("record_rows_read", -1),
          "stats: valid=%r + dropped=%r == rows=%r"
          % (stats.get("records_valid"), stats.get("records_dropped"),
             stats.get("record_rows_read")))

    records = merged.get("records") or []
    check("clusters_equal_record_list",
          stats.get("clusters") == len(records) and len(records) > 0,
          "stats.clusters=%r vs len(records)=%d" % (stats.get("clusters"), len(records)))
    check("cluster_ids_unique",
          len({r.get("cluster_id") for r in records}) == len(records),
          "records[].cluster_id 重复数=%d"
          % (len(records) - len({r.get("cluster_id") for r in records})))

    bad_status = [(r.get("cluster_id"), f, d.get("status"))
                  for r in records for f, d in (r.get("fields") or {}).items()
                  if d.get("status") not in STATUSES]
    check("field_status_enum", not bad_status, "非法 status：%s" % (bad_status[:3] or "无"))

    bad_src = [(r.get("cluster_id"), f) for r in records
               for f, d in (r.get("fields") or {}).items()
               if d.get("status") == "present"
               and not (d.get("source_db") and d.get("raw_file") and d.get("raw_locator"))]
    check("present_field_has_provenance", not bad_src,
          "present 但缺来源的字段：%s" % (bad_src[:5] or "无"))

    prov = read_csv(os.path.join(args.out, "provenance.csv"))
    present_pairs = {(r.get("cluster_id"), f) for r in records
                     for f, d in (r.get("fields") or {}).items() if d.get("status") == "present"}
    prov_pairs = {(p.get("cluster_id"), p.get("field")) for p in prov
                  if p.get("status") == "present"}
    check("provenance_covers_present_fields", present_pairs <= prov_pairs,
          "缺 provenance 的 (cluster,field)：%s" % (sorted(present_pairs - prov_pairs)[:5] or "无"))

    conflicts = read_csv(os.path.join(args.out, "conflicts.csv"))
    bad_conf = [c for c in conflicts
                if c.get("chosen_normalized") == c.get("other_normalized")]
    check("conflicts_are_real_disagreements", not bad_conf,
          "conflicts.csv 行数=%d，其中未分歧=%d" % (len(conflicts), len(bad_conf)))
    check("conflict_count_matches", stats.get("conflicts") == len(conflicts),
          "stats.conflicts=%r vs conflicts.csv=%d" % (stats.get("conflicts"), len(conflicts)))

    source_dbs = {r.get("source_dbs") and tuple(r["source_dbs"]) for r in records}
    declared = {s.get("source_db") for s in merged.get("source_status") or []}
    gap_dbs = {g.get("source_db") for g in merged.get("gaps") or []}
    flat = {db for tup in source_dbs if tup for db in tup}
    check("every_source_has_status_or_gap", flat <= (declared | gap_dbs),
          "未登记状态也未进 gaps 的库：%s" % (sorted(flat - (declared | gap_dbs)) or "无"))

    dups = read_csv(os.path.join(args.out, "duplicates.csv"))
    check("duplicates_decisions_enumerated",
          all(d.get("decision") in {"merged", "merged_by_fuzzy", "candidate_review", "not_merged"}
              for d in dups),
          "duplicates.csv decision 取值=%s" % sorted({d.get("decision") for d in dups}))

    result = load(os.path.join(args.out, "result.json"))
    contract = []
    if args.case and os.path.exists(args.case):
        case = load(args.case, {}) or {}
        contract = case.get("output_contract") or []
    missing = [f for f in contract if f not in (result or {})]
    check("result_json_filled_per_contract",
          result is not None and result.get("case_id") and not missing,
          "result.json 缺失契约字段：%s" % (missing or "无"))

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
