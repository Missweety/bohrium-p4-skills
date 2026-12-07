#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--out examples/_out/positive/output]
                          [--case examples/_out/positive/case/case.json]
                          [--evidence examples/_out/positive/work/evidence.json]

只读：不 import scripts/audit.py，不修改产物，不联网。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive", "output")
FACETS = ("facts", "citation_support", "methods", "statistics", "logic", "academic_norms")
JUDGMENTS = {"confirmed_error", "evidence_gap", "recommendation", "supported",
             "partial_support", "unsupported", "unable_to_determine"}
SEVERITIES = {"major", "minor", "informational"}
BILATERAL = {"unsupported", "partial_support"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--case", default=os.path.join(DEFAULT_OUT, "..", "case", "case.json"))
    ap.add_argument("--evidence", default=os.path.join(DEFAULT_OUT, "..", "work", "evidence.json"))
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result_path = os.path.join(args.out, "result.json")
    if not os.path.exists(result_path):
        add("result_present", False, "缺少 %s" % result_path)
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    add("result_present", True, result_path)
    result = load(result_path)
    case_path = os.path.normpath(args.case)
    evidence_path = os.path.normpath(args.evidence)

    add("result_status", result.get("status") == "success",
        "result.json:status=%r（期望 success）" % result.get("status"))

    contract = load(case_path)["output_contract"]["fields"] if os.path.exists(case_path) else []
    missing = [k for k in contract if result.get(k) is None]
    add("contract_fields", not missing and bool(contract),
        "case.json:output_contract.fields=%s；result.json 缺 %s" % (contract, missing or "无"))

    if os.path.exists(case_path):
        case = load(case_path)
        add("case_id_consistency", result.get("case_id") == case.get("case_id"),
            "case.json:case_id=%r vs result.json:case_id=%r"
            % (case.get("case_id"), result.get("case_id")))
    else:
        add("case_id_consistency", False, "缺少 %s" % case_path)

    findings = result.get("findings") or []
    bad_enum = [f.get("id") for f in findings
                if f.get("judgment") not in JUDGMENTS or f.get("severity") not in SEVERITIES]
    add("finding_enums", not bad_enum,
        "result.json:findings[].judgment/severity 非法项=%s（共 %d 条）" % (bad_enum or "无", len(findings)))

    index = {}
    if os.path.exists(evidence_path):
        for p in load(evidence_path).get("paragraphs") or []:
            index[(p.get("source_id"), p.get("locator"))] = p
    unbound = []
    for f in findings:
        for e in f.get("evidence") or []:
            src = index.get((e.get("source_id"), e.get("locator")))
            if src is None:
                unbound.append("%s:locator 不在 evidence.json" % f.get("id"))
            elif str(e.get("quote") or "") not in str(src.get("quote") or ""):
                unbound.append("%s:quote 不是该段原文" % f.get("id"))
            elif e.get("sha256") != src.get("sha256"):
                unbound.append("%s:sha256 与索引不一致" % f.get("id"))
    add("evidence_bound_to_source", not unbound,
        "evidence.json 段落数=%d；未绑定项=%s" % (len(index), unbound or "无"))

    thin = []
    for f in findings:
        if f.get("judgment") in BILATERAL:
            ids = {e.get("source_id") for e in f.get("evidence") or []}
            if len(ids) < 2:
                thin.append(f.get("id"))
    add("bilateral_evidence", not thin,
        "findings[judgment in %s] 需两侧来源；不足=%s" % (sorted(BILATERAL), thin or "无"))

    covered = {c.get("facet") for c in result.get("checks") or [] if isinstance(c, dict)}
    checked = {c.get("facet") for c in result.get("checks") or []
               if isinstance(c, dict) and c.get("status") == "checked"}
    add("facet_coverage",
        set(FACETS) <= covered and bool(checked),
        "result.json:checks 覆盖=%s；checked=%s" % (sorted(covered), sorted(checked)))

    snap_path = os.path.join(os.path.dirname(os.path.normpath(args.out)), "result_snapshot.sha")
    if os.path.exists(snap_path):
        recorded = open(snap_path, encoding="utf-8").read().split()[0]
        actual = hashlib.sha256(open(result_path, "rb").read()).hexdigest()
        add("snapshot_hash", recorded == actual,
            "%s=%s vs 实际 %s" % (os.path.basename(snap_path), recorded[:16], actual[:16]))
    else:
        add("snapshot_hash", False, "缺少 %s" % snap_path)

    leaked = [f.get("id") for f in findings
              if str(f.get("id") or "").startswith(("AUTO-CIT-", "CIT-", "NUM-", "SOURCE-META-"))
              or "需语义确认" in str(f.get("basis") or "")]
    add("no_unconfirmed_candidate", not leaked,
        "result.json:findings 残留自动候选=%s" % (leaked or "无"))

    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    all_pass = not failed
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: " + ", ".join(failed) if failed else ""))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
