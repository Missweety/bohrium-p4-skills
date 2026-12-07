#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--out examples/_out/positive/output]
                          [--case examples/_out/positive/case/case.json]
                          [--evidence examples/_out/positive/work/evidence.json]

只读：不 import scripts/*.py，不修改产物，不联网。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive", "output")
FACETS = ("facts", "citation_support", "methods", "statistics", "logic", "academic_norms")
BILATERAL = {"unsupported", "partial_support"}
MIN_QUOTE = 12


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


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

    validation_path = os.path.join(args.out, "validation.json")
    validation = load(validation_path) if os.path.exists(validation_path) else {}
    add("validation_passed",
        validation.get("passed") is True and not validation.get("rejected"),
        "validation.json:passed=%r, rejected=%d"
        % (validation.get("passed"), len(validation.get("rejected") or [])))

    contract = load(case_path)["output_contract"]["fields"] if os.path.exists(case_path) else []
    missing = [k for k in contract if result.get(k) is None]
    add("contract_fields", bool(contract) and not missing,
        "case.json:output_contract.fields=%s；result.json 缺 %s" % (contract, missing or "无"))

    case = load(case_path) if os.path.exists(case_path) else {}
    add("case_id_consistency", result.get("case_id") == case.get("case_id"),
        "case.json:case_id=%r vs result.json:case_id=%r"
        % (case.get("case_id"), result.get("case_id")))

    index = {}
    if os.path.exists(evidence_path):
        for p in load(evidence_path).get("paragraphs") or []:
            index[(p.get("source_id"), p.get("locator"))] = p

    findings = result.get("findings") or []
    short = []
    unbound = []
    for f in findings:
        for e in f.get("evidence") or []:
            q = norm(e.get("quote"))
            if len(q) < MIN_QUOTE:
                short.append("%s:%d 字符" % (f.get("id"), len(q)))
            src = index.get((e.get("source_id"), e.get("locator")))
            if src is None:
                unbound.append("%s:locator 不在 evidence.json" % f.get("id"))
            elif q not in norm(src.get("quote")):
                unbound.append("%s:quote 不是该段原文" % f.get("id"))
            elif e.get("sha256") != src.get("sha256"):
                unbound.append("%s:sha256 不一致" % f.get("id"))
    add("quote_min_length", not short,
        "证据引文归一后必须 ≥%d 字符；不足=%s" % (MIN_QUOTE, short or "无"))
    add("evidence_bound_to_source", not unbound,
        "evidence.json 段落数=%d；未绑定项=%s" % (len(index), unbound or "无"))

    thin = [f.get("id") for f in findings
            if f.get("judgment") in BILATERAL
            and len({e.get("source_id") for e in f.get("evidence") or []}) < 2]
    add("bilateral_evidence", not thin,
        "findings[judgment in %s] 需两侧来源；不足=%s" % (sorted(BILATERAL), thin or "无"))

    covered = {c.get("facet") for c in result.get("checks") or [] if isinstance(c, dict)}
    checked = {c.get("facet") for c in result.get("checks") or []
               if isinstance(c, dict) and c.get("status") == "checked"}
    add("facet_coverage", set(FACETS) <= covered and bool(checked),
        "result.json:checks 覆盖=%s；checked=%s" % (sorted(covered), sorted(checked)))

    snap_path = os.path.join(os.path.dirname(os.path.normpath(args.out)), "result_snapshot.sha")
    if os.path.exists(snap_path):
        recorded = open(snap_path, encoding="utf-8").read().split()[0]
        actual = hashlib.sha256(open(result_path, "rb").read()).hexdigest()
        add("snapshot_hash", recorded == actual,
            "%s=%s vs 实际 %s" % (os.path.basename(snap_path), recorded[:16], actual[:16]))
    else:
        add("snapshot_hash", False, "缺少 %s" % snap_path)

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
