#!/usr/bin/env python3
"""独立复算一次 coverage_audit 的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

CONTRACT_MIN = ("case_id", "status", "coverage", "misses", "uncertainty", "limits")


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
    ap.add_argument("--case", help="case.json（用于核对契约字段）")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result = load(os.path.join(args.out, "result.json"))
    check("result_json_exists", result is not None, os.path.join(args.out, "result.json"))
    if result is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    check("status_enum", result.get("status") in ("ok", "partial", "blocked", "refused"),
          "status=%r" % result.get("status"))

    refs = result.get("reference_set") or {}
    cov = result.get("coverage") or {}
    expect_denom = (refs.get("total") or 0) - (refs.get("unavailable") or 0)
    check("denominator_recomputed",
          cov.get("denominator") == expect_denom,
          "denominator=%r vs total-unavailable=%r-%r"
          % (cov.get("denominator"), refs.get("total"), refs.get("unavailable")))

    hits, misses, uncertain = cov.get("hits"), cov.get("misses"), cov.get("uncertain")
    check("partition_sums_to_denominator",
          None not in (hits, misses, uncertain)
          and hits + misses + uncertain == cov.get("denominator"),
          "hits(%r)+misses(%r)+uncertain(%r) vs denominator(%r)"
          % (hits, misses, uncertain, cov.get("denominator")))

    recomputed = round(hits / cov["denominator"], 4) if cov.get("denominator") else None
    check("coverage_rate_recomputed",
          cov.get("coverage_rate") == recomputed,
          "coverage_rate=%r vs hits/denominator=%r"
          % (cov.get("coverage_rate"), recomputed))
    check("uncertain_not_counted_as_hit",
          cov.get("uncertain_not_counted_as_hit") is True
          and cov.get("coverage_rate") == recomputed,
          "uncertain_not_counted_as_hit=%r" % cov.get("uncertain_not_counted_as_hit"))

    cov_rows = read_csv(os.path.join(args.out, "coverage.csv"))
    statuses = [r.get("status") for r in cov_rows]
    check("coverage_csv_matches_json",
          len(cov_rows) == cov.get("denominator")
          and statuses == [m.get("status") for m in result.get("matches") or []],
          "coverage.csv 行数=%d statuses=%s" % (len(cov_rows), statuses))

    miss_rows = read_csv(os.path.join(args.out, "misses.csv"))
    check("misses_csv_matches_count",
          len(miss_rows) == (misses or 0)
          and all(r.get("ref_id") in (refs.get("ref_ids") or []) for r in miss_rows),
          "misses.csv 行数=%d vs coverage.misses=%r" % (len(miss_rows), misses))
    check("every_miss_has_category",
          all(r.get("miss_category") and r.get("category_source") for r in miss_rows),
          "缺类别的遗漏=%s" % [r.get("ref_id") for r in miss_rows
                            if not (r.get("miss_category") and r.get("category_source"))])

    supp = result.get("supplemental_search") or {}
    executed = [r for r in supp.get("rounds") or [] if r.get("executed") is True]
    check("supplement_executed_count_consistent",
          supp.get("executed_rounds") == len(executed),
          "executed_rounds=%r vs rounds(executed)=%d"
          % (supp.get("executed_rounds"), len(executed)))
    check("template_only_never_claims_reduction",
          supp.get("template_only") is not True
          or "不得声称遗漏已下降" in (supp.get("marginal_benefit") or ""),
          "template_only=%r marginal_benefit=%r"
          % (supp.get("template_only"), (supp.get("marginal_benefit") or "")[:40]))

    contract = list(CONTRACT_MIN)
    if args.case and os.path.exists(args.case):
        case = load(args.case, {}) or {}
        contract = case.get("output_contract") or contract
    mapping = result.get("contract_mapping") or {}
    unresolved = set(mapping.get("unresolved_fields") or [])
    check("contract_fields_resolved_or_declared",
          all((f in result and result.get(f) is not None) or f in unresolved for f in contract),
          "契约字段缺失且未声明：%s"
          % [f for f in contract if not (result.get(f) is not None or f in unresolved)])
    check("unresolved_fields_are_null",
          all(result.get(f) is None for f in unresolved),
          "unresolved=%s 的实际值=%s"
          % (sorted(unresolved), {f: result.get(f) for f in unresolved}))

    audit = load(os.path.join(args.out, "audit.json"))
    check("audit_inputs_recorded",
          bool(audit) and (audit.get("inputs") or {}).get("reference_file")
          and (audit.get("inputs") or {}).get("hit_count") is not None,
          "audit.inputs=%s" % (audit.get("inputs") if audit else None))

    md = os.path.join(args.out, "report.md")
    body = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("report_sections_present",
          all(k in body for k in ("覆盖率", "遗漏", "补检")), "report.md 关键字")

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
