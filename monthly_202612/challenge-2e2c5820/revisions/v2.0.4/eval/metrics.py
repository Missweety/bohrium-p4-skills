#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 eval/rubric.json 独立复算一次交付，输出 pass/fail 与证据位置。

  python3 eval/metrics.py
  python3 eval/metrics.py --case examples/_out/input/case.json --out examples/_out/positive

只读 result.json 与交付目录里的文件，不 import 被测脚本，不联网。
默认读取 examples/selftest.py 生成的正例输出；退出码 0 = 全部通过。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATUS_ENUM = {"ok", "partial", "blocked"}
VERDICTS = {"feasible", "conditionally_feasible", "not_feasible", "insufficient_evidence"}
CHECKS = []


def add(cid, ok, evidence):
    CHECKS.append({"id": cid, "pass": bool(ok), "evidence": evidence})


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=os.path.join(ROOT, "examples", "_out", "input", "case.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "examples", "_out", "positive"))
    a = ap.parse_args(argv)

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        print("FAIL  result_exists  缺少 %s（先跑 python3 examples/selftest.py）" % res_path)
        print(json.dumps({"checks": [{"id": "result_exists", "pass": False,
                                      "evidence": res_path}], "all_pass": False},
                         ensure_ascii=False, indent=1))
        return 1

    res = load(res_path)
    case = load(a.case) if os.path.exists(a.case) else {}
    oc = case.get("output_contract")
    contract = list(oc.keys()) if isinstance(oc, dict) else list(oc or [])

    add("result_exists", True, "result.json")
    add("case_id_matches", res.get("case_id") == (case.get("case_id") or res.get("case_id")),
        "result.json:case_id=%r / case.json:case_id=%r" % (res.get("case_id"), case.get("case_id")))
    add("status_enum", res.get("status") in STATUS_ENUM, "result.json:status=%r" % (res.get("status"),))
    add("verdict_enum", res.get("verdict") in VERDICTS, "result.json:verdict=%r" % (res.get("verdict"),))

    if contract:
        missing = [k for k in contract if res.get(k) in (None, "", [], {})]
        add("contract_fields", not missing,
            "result.json 缺 %s（契约 %d 项）" % (missing or "无", len(contract)))
    else:
        add("contract_fields", False, "case.json 未声明 output_contract 字段")

    findings = res.get("findings") or []
    add("findings_present", len(findings) > 0, "findings=%d" % len(findings))
    no_loc = [f.get("requirement") for f in findings
              if not (f.get("plan_file") and (f.get("plan_line") or 0) > 0)]
    add("findings_located", bool(findings) and not no_loc,
        "缺方案定位的 finding=%s" % (no_loc or "无"))

    no_action = [f.get("requirement") for f in findings
                 if f.get("status") != "found" and not str(f.get("action") or "").strip()]
    add("findings_action", bool(findings) and not no_action,
        "缺 action 的未落实项=%s" % (no_action or "无"))

    blockers = res.get("blockers") or []
    add("verdict_consistent",
        (res.get("verdict") == "not_feasible") == bool(blockers),
        "blockers=%d / verdict=%r" % (len(blockers), res.get("verdict")))

    conditions = res.get("conditions") or []
    add("conditions_for_blockers", not blockers or bool(conditions),
        "blockers=%d / conditions=%s" % (len(blockers), conditions[:2] or "无"))

    risks = res.get("risks") or []
    thin = [r.get("trigger") for r in risks
            if not (r.get("trigger") and r.get("consequence") and r.get("mitigation"))]
    add("risks_complete", bool(risks) and not thin,
        "risks=%d；缺段=%s" % (len(risks), thin or "无"))

    ev = res.get("evidence_map") or []
    add("evidence_map_quotes",
        bool(ev) and all(e.get("quote") for e in ev) and any((e.get("line") or 0) > 0 for e in ev),
        "evidence_map=%d；有行号的=%d" % (len(ev), sum(1 for e in ev if (e.get("line") or 0) > 0)))

    srcs = res.get("sources") or []
    add("sources_relative", bool(srcs) and all(not str(s).startswith("/") for s in srcs),
        "sources=%s" % (srcs or "无"))

    gone = [n for n in ("findings.csv", "feasibility_report.md")
            if not os.path.exists(os.path.join(a.out, n))]
    add("artifacts_present", not gone, "缺失=%s" % (gone or "无"))

    if res.get("status") == "blocked":
        add("blocked_is_empty", res.get("findings") == []
            and not str(res.get("limits") or "").strip() == "",
            "blocked 时 findings=%d limits=%r" % (len(findings), str(res.get("limits"))[:60]))
    else:
        add("blocked_is_empty", True, "非 blocked，跳过空结论检查")

    width = max(len(c["id"]) for c in CHECKS)
    for c in CHECKS:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in CHECKS if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(CHECKS) - len(failed), len(CHECKS),
                            "；失败: " + ", ".join(failed) if failed else ""))
    print(json.dumps({"checks": CHECKS, "all_pass": not failed}, ensure_ascii=False, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
