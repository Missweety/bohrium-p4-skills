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


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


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

    if contract:
        missing = [k for k in contract if res.get(k) in (None, "", [], {})]
        add("contract_fields", not missing,
            "result.json 缺 %s（契约 %d 项）" % (missing or "无", len(contract)))
    else:
        add("contract_fields", False, "case.json 未声明 output_contract 字段")

    plan = res.get("parameter_plan") or []
    out_of = [p.get("parameter") for p in plan if p.get("in_domain") is not True]
    add("plan_in_domain", bool(plan) and not out_of,
        "parameter_plan=%d；越界=%s" % (len(plan), out_of or "无"))
    need = ("parameter", "suggested", "min", "max", "step", "unit", "in_domain")
    thin = [p.get("parameter") for p in plan if any(p.get(k) in (None, "") for k in need)]
    add("plan_fields", bool(plan) and not thin, "缺字段的参数=%s" % (thin or "无"))

    dom = res.get("feasible_domain") or []
    no_src = [d.get("parameter") for d in dom
              if not (d.get("source") and (d.get("line") or 0) > 0)]
    add("domain_sourced", bool(dom) and not no_src,
        "feasible_domain=%d；缺定位=%s" % (len(dom), no_src or "无"))

    rec = res.get("recommendation") or {}
    add("recommendation", bool(rec.get("plan_id")) and bool(str(rec.get("rationale") or "").strip()),
        "plan_id=%r rationale=%r" % (rec.get("plan_id"), str(rec.get("rationale"))[:60]))

    cost = res.get("cost_model") or {}
    cpr, hours = num(cost.get("estimated_cost_per_run")), num(cost.get("estimated_total_hours"))
    up = num((cost.get("unit_price") or {}).get("amount"))
    hr = num((cost.get("hourly_rate") or {}).get("amount"))
    dur = num(cost.get("duration_hours"))
    ok_arith = None not in (cpr, hours, up, hr, dur) and abs(cpr - (up + hours * hr)) < 0.01 \
        and hours == dur
    add("cost_arithmetic", ok_arith,
        "cost=run %r / unit=%r + %r×%r = %r" % (cpr, up, hours, hr, (up or 0) + (hours or 0) * (hr or 0)))

    val = res.get("validation") or {}
    results = {c.get("check"): c.get("result") for c in (val.get("checks") or [])}
    add("validation_pass",
        results.get("参数是否落在可行域") == "PASS"
        and results.get("成本与时长复算") == "PASS"
        and val.get("arithmetic_recomputed") is True,
        "checks=%s / arithmetic_recomputed=%r" % (results, val.get("arithmetic_recomputed")))

    sp = res.get("search_plan") or {}
    add("search_plan", bool(sp.get("method")) and bool(sp.get("initial_points"))
        and bool(sp.get("stop_criteria")),
        "method=%r points=%r stops=%d" % (str(sp.get("method"))[:20], sp.get("initial_points"),
                                          len(sp.get("stop_criteria") or [])))

    ev = res.get("evidence_map") or []
    add("evidence_located", bool(ev) and all((e.get("line") or 0) > 0 and e.get("quote") for e in ev),
        "evidence_map=%d；带行号=%d" % (len(ev), sum(1 for e in ev if (e.get("line") or 0) > 0)))

    srcs = res.get("sources") or []
    add("sources_relative", bool(srcs) and all(not str(s).startswith("/") for s in srcs),
        "sources=%s" % (srcs or "无"))

    gone = [n for n in ("parameter_plan.csv", "optimization_report.md")
            if not os.path.exists(os.path.join(a.out, n))]
    add("artifacts_present", not gone, "缺失=%s" % (gone or "无"))

    if res.get("status") == "blocked":
        add("blocked_no_advice", not plan and rec.get("choice") != "candidate_plan",
            "blocked 时 parameter_plan=%d choice=%r" % (len(plan), rec.get("choice")))
    else:
        add("blocked_no_advice", True, "非 blocked，跳过")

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
