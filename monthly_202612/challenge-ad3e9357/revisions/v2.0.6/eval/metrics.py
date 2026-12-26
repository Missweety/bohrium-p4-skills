#!/usr/bin/env python3
"""独立复算一次 patent_normalize 的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

STATUS_ENUM = {"ok", "issues", "empty", "failed"}
CLASS_ENUM = {"active", "pending", "lapsed", "expired", "withdrawn", "rejected", "unknown", ""}
NUMBER_RE = re.compile(r"^[A-Z]{2}\d+[A-Z]\d?$")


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
    ap.add_argument("--case")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    fam = load(os.path.join(args.out, "families.json"))
    check("families_json_exists", fam is not None, os.path.join(args.out, "families.json"))
    if fam is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    check("status_enum", fam.get("status") in STATUS_ENUM, "status=%r" % fam.get("status"))

    rows = read_csv(os.path.join(args.out, "normalized.csv"))
    families = fam.get("families") or []
    counts = fam.get("counts") or {}

    check("record_count_matches_csv",
          counts.get("records_total") == len(rows),
          "counts.records_total=%r vs normalized.csv=%d"
          % (counts.get("records_total"), len(rows)))
    check("family_count_matches_list",
          counts.get("families") == len(families),
          "counts.families=%r vs families[]=%d" % (counts.get("families"), len(families)))
    check("members_partition_records",
          sum(f.get("member_count") or 0 for f in families) == len(rows),
          "sum(member_count)=%d vs 记录数=%d"
          % (sum(f.get("member_count") or 0 for f in families), len(rows)))
    check("distinct_publications_le_members",
          all((f.get("distinct_publications") or 0) <= (f.get("member_count") or 0)
              for f in families),
          "违反族=%s" % [f.get("family_id") for f in families
                        if (f.get("distinct_publications") or 0) > (f.get("member_count") or 0)])
    check("family_ids_unique",
          len({f.get("family_id") for f in families}) == len(families),
          "重复族号数=%d" % (len(families) - len({f.get("family_id") for f in families})))

    dup_rows = [r for r in rows if r.get("duplicate_of")]
    check("duplicates_counted",
          counts.get("duplicates") == len(dup_rows),
          "counts.duplicates=%r vs duplicate_of 行数=%d"
          % (counts.get("duplicates"), len(dup_rows)))

    bad_num = [(r.get("record_id"), r.get("normalized"))
               for r in rows if r.get("normalized_valid") == "true"
               and not NUMBER_RE.match(r.get("normalized") or "")]
    check("normalized_format_when_valid", not bad_num,
          "规范化有效但格式不符：%s" % (bad_num[:3] or "无"))
    check("unparsable_kept_not_dropped",
          all(r.get("normalized") for r in rows),
          "normalized 为空的行数=%d" % sum(1 for r in rows if not r.get("normalized")))

    check("every_row_has_locator",
          all(r.get("source_file") and r.get("locator") for r in rows),
          "缺来源定位的行数=%d"
          % sum(1 for r in rows if not (r.get("source_file") and r.get("locator"))))
    check("status_class_enumerated",
          all((r.get("status_class") or "") in CLASS_ENUM for r in rows),
          "非法 status_class=%s" % sorted({r.get("status_class") for r in rows
                                          if (r.get("status_class") or "") not in CLASS_ENUM}))

    issues = fam.get("issues") or []
    issue_csv = read_csv(os.path.join(args.out, "issues.csv"))
    declared = sum(counts.get(k, 0) for k in ("issues_error", "issues_warning", "issues_info"))
    check("issues_count_consistent",
          len(issues) == len(issue_csv) == declared,
          "issues[]=%d, issues.csv=%d, counts 合计=%d"
          % (len(issues), len(issue_csv), declared))
    check("every_issue_has_code_and_detail",
          all(i.get("code") and i.get("detail") for i in issues),
          "缺 code/detail 的条数=%d"
          % sum(1 for i in issues if not (i.get("code") and i.get("detail"))))

    singletons = [f for f in families if f.get("scope") == "singleton"]
    unknown_flagged = {i.get("record_id") for i in issues if i.get("code") == "family_unknown"}
    missing = [m.get("record_id") for f in singletons for m in f.get("members") or []
               if m.get("record_id") not in unknown_flagged]
    check("singleton_declared_as_unknown", not missing,
          "单例但未标 family_unknown：%s" % (missing or "无"))

    result = load(os.path.join(args.out, "result.json"))
    contract = ["case_id", "run_status", "families", "counts", "issues",
                "sources", "uncertainty", "limits", "change_log"]
    if args.case and os.path.exists(args.case):
        contract = (load(args.case, {}) or {}).get("output_contract") or contract
    check("result_contract_filled",
          result is not None and all(k in result for k in contract),
          "result.json 缺失=%s" % ([k for k in contract if k not in (result or {})] or "无"))
    if result:
        check("result_run_status_not_overclaim",
              result.get("run_status") in ("ok", "partial", "blocked", "refused")
              and not (fam.get("status") == "issues" and result.get("run_status") == "ok"),
              "run_status=%r, 入口 status=%r"
              % (result.get("run_status"), fam.get("status")))

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
