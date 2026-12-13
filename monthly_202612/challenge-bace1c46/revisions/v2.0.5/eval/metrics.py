#!/usr/bin/env python3
"""独立复算一次 quality_appraise 的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

ORDER = ["low", "some_concerns", "high"]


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

    result = load(os.path.join(args.out, "result.json"))
    check("result_json_exists", result is not None, os.path.join(args.out, "result.json"))
    if result is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    check("status_enum", result.get("status") in ("ok", "partial", "blocked", "refused"),
          "status=%r" % result.get("status"))

    studies = result.get("appraisal") or []
    rows = read_csv(os.path.join(args.out, "appraisal.csv"))
    row_studies = {r.get("study_id") for r in rows}
    check("studies_cover_rows",
          len(studies) == len(row_studies) and len(row_studies) > 0,
          "appraisal=%d vs appraisal.csv 中研究数=%d" % (len(studies), len(row_studies)))

    vocab = (result.get("evidence") or {}).get("vocabulary") or {}
    design_domains = vocab.get("design_domains") or {}
    allowed = set(vocab.get("judgement") or ORDER + ["unclear"])

    bad_design = [s.get("study_id") for s in studies
                  if s.get("design_valid") is not True
                  or set(s.get("applicable_domains") or [])
                  != set(design_domains.get(s.get("design"), []))]
    check("applicable_domains_follow_design", not bad_design,
          "设计或适用域不匹配的研究：%s" % (bad_design or "无"))

    bad_present = [s.get("study_id") for s in studies
                   if not s.get("missing_domains")
                   and set(s.get("present_domains") or [])
                   != set(s.get("applicable_domains") or [])]
    check("no_missing_domain_when_complete", not bad_present,
          "声明无缺失但 present≠applicable：%s" % (bad_present or "无"))

    bad_counts = [s.get("study_id") for s in studies
                  if sum((s.get("counts") or {}).values()) != len(s.get("domains") or [])]
    check("domain_counts_sum", not bad_counts,
          "计数与域条数不符：%s" % (bad_counts or "无"))

    bad_j = [(s.get("study_id"), d.get("domain"), d.get("judgement"))
             for s in studies for d in s.get("domains") or []
             if d.get("judgement") not in allowed]
    check("judgement_in_vocabulary", not bad_j, "非法等级：%s" % (bad_j[:3] or "无"))

    bad_ev = [(s.get("study_id"), d.get("domain")) for s in studies
              for d in s.get("domains") or []
              if d.get("evidence_ok") is not True or not d.get("quote")
              or not d.get("evidence_locator")]
    check("every_rating_has_verified_quote", not bad_ev,
          "缺证据或未通过核验的 rating：%s" % (bad_ev[:3] or "无"))

    overall = result.get("overall") or {}
    bad_overall = []
    for s in studies:
        got = overall.get(s.get("study_id")) or {}
        levels = [d.get("judgement") for d in s.get("domains") or []
                  if d.get("judgement") in ORDER]
        if got.get("overall_source") == "override":
            if not got.get("overall_reason"):
                bad_overall.append((s.get("study_id"), "override 无理由"))
            continue
        expect = max(levels, key=ORDER.index) if levels else None
        if got.get("overall") != expect:
            bad_overall.append((s.get("study_id"), got.get("overall"), expect))
    check("overall_is_worst_domain_or_justified_override", not bad_overall,
          "总体等级不符：%s" % (bad_overall[:3] or "无"))

    check("unclear_never_downgraded_to_low",
          vocab.get("unclear_not_low") is True,
          "vocabulary.unclear_not_low=%r" % vocab.get("unclear_not_low"))

    check("csv_rows_match_input_count",
          len(rows) == (result.get("evidence") or {}).get("inputs", {}).get("row_count"),
          "appraisal.csv=%d vs evidence.inputs.row_count=%r"
          % (len(rows), (result.get("evidence") or {}).get("inputs", {}).get("row_count")))
    check("csv_marks_included_rows",
          all(r.get("included_in_summary") == "True" for r in rows),
          "未计入汇总的行数=%d"
          % sum(1 for r in rows if r.get("included_in_summary") != "True"))

    unresolved = (result.get("contract_mapping") or {}).get("unresolved_fields") or []
    contract = ["case_id", "status", "appraisal", "overall", "issues",
                "uncertainty", "limits", "changes"]
    if args.case and os.path.exists(args.case):
        contract = (load(args.case, {}) or {}).get("output_contract") or contract
    check("contract_fields_present",
          not unresolved and all(result.get(f) is not None for f in contract),
          "缺失契约字段=%s" % [f for f in contract if result.get(f) is None])

    md = os.path.join(args.out, "report.md")
    body = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("report_sections_present",
          all(k in body for k in ("各域判断", "域计数", "人工复核入口")),
          "report.md 段落关键字")

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
