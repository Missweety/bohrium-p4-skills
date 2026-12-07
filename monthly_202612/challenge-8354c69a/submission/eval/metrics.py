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

    fields = res.get("output_contract_fields") or {}
    if contract:
        missing = [k for k in contract if k not in fields]
        add("contract_fields", not missing,
            "output_contract_fields 缺 %s（契约 %d 项）" % (missing or "无", len(contract)))
    else:
        add("contract_fields", bool(fields), "case.json 未声明 output_contract")

    metrics = res.get("metrics") or []
    no_src = [m.get("id") for m in metrics
              if not (m.get("source") and (m.get("rows") or m.get("row")))]
    add("metrics_located", bool(metrics) and not no_src,
        "metrics=%d；缺定位=%s" % (len(metrics), no_src or "无"))

    anoms = res.get("anomalies") or []
    bad_a = [x.get("source") for x in anoms
             if not (x.get("source") and (x.get("row") or 0) > 0 and x.get("threshold"))]
    add("anomalies_located", bool(anoms) and not bad_a,
        "anomalies=%d；不可回查=%s" % (len(anoms), bad_a or "无"))

    causes = res.get("causes") or []
    add("causes_support", bool(causes) and all(c.get("support") for c in causes),
        "causes=%d" % len(causes))

    trend = res.get("trend") or []
    add("trend_numbers", bool(trend) and any(any(ch.isdigit() for ch in str(t)) for t in trend),
        "trend 条数=%d" % len(trend))

    ver = res.get("verification") or []
    add("verification_steps", len(ver) >= 2, "verification=%d" % len(ver))

    checks = (res.get("validation") or {}).get("checks") or []
    bad_c = [c.get("check") for c in checks if c.get("pass") is not True]
    add("validation_checks", len(checks) >= 4 and not bad_c,
        "checks=%d；失败=%s" % (len(checks), bad_c or "无"))

    arts = res.get("artifacts") or {}
    names = ["curve_summary.csv", "anomaly_list.csv", "report.md"]
    gone = [n for n in names
            if not os.path.exists(os.path.join(a.out, arts.get(n) or n))]
    add("artifacts_exist", not gone, "缺失=%s" % (gone or "无"))

    unc = res.get("uncertainty") or []
    add("uncertainty_noted", bool(unc), "uncertainty=%d 条" % len(unc))

    if res.get("status") == "blocked":
        add("blocked_consistent",
            not any("斜率" in str(t) for t in trend) and bool(unc),
            "blocked 时 trend=%s" % (trend[:1] or "空"))
    else:
        add("blocked_consistent", True, "非 blocked，跳过")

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
