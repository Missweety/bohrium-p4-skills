#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 eval/rubric.json 独立复算一次交付，输出 pass/fail 与证据位置。

  python3 eval/metrics.py
  python3 eval/metrics.py --case examples/_out/input/case.json --out examples/_out/positive

只读 result.json、checklist.json 与交付目录里的文件，不 import 被测脚本，不联网。
默认读取 examples/selftest.py 生成的正例输出；退出码 0 = 全部通过。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATUS_ENUM = {"ok", "partial", "blocked", "refused"}
CHECKS = []


def add(cid, ok, evidence):
    CHECKS.append({"id": cid, "pass": bool(ok), "evidence": evidence})


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {} if default is None else default


def num(x):
    try:
        return float(str(x).replace(",", ".").strip())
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
    case = load(a.case)
    chk = load(os.path.join(a.out, "checklist.json"))
    contract = list((case.get("output_contract") or {}).keys()) if isinstance(
        case.get("output_contract"), dict) else list(case.get("output_contract") or [])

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

    add("checklist_ok", chk.get("ok") is True and not (chk.get("errors") or []),
        "checklist.json:ok=%r errors=%s" % (chk.get("ok"), (chk.get("errors") or [])[:2]))

    plan = res.get("plan") or {}
    steps = plan.get("steps") or []
    basis = res.get("parameter_basis") or []
    names = {p.get("name") for p in basis}
    bad = []
    for s in steps:
        if not (s.get("params") or s.get("parameters")):
            bad.append("%s 无参数绑定" % s.get("id"))
        elif set(s.get("params") or s.get("parameters")) - names:
            bad.append("%s 引用未知参数" % s.get("id"))
        if not str(s.get("readout") or "").strip():
            bad.append("%s 无判读" % s.get("id"))
        if (num(s.get("duration_h")) or 0) <= 0:
            bad.append("%s 无时长" % s.get("id"))
    add("steps_bound", len(steps) >= 5 and not bad,
        "plan.steps=%d；问题=%s" % (len(steps), bad[:3] or "无"))

    vers = res.get("plan_versions") or []
    sig = {(num(v.get("n_per_group")), num(v.get("cost")), num(v.get("hours"))) for v in vers}
    add("versions_distinct", len(vers) >= 3 and len(sig) >= 2,
        "plan_versions=%d；不同(n,cost,hours)组合=%d" % (len(vers), len(sig)))

    rec = res.get("recommendation") or {}
    ids = {v.get("id") for v in vers}
    add("recommendation", rec.get("id") in ids and bool(str(rec.get("sacrifice") or "").strip())
        and bool(str(rec.get("rationale") or "").strip()),
        "recommendation.id=%r / 在版本中=%r / sacrifice=%r"
        % (rec.get("id"), rec.get("id") in ids, str(rec.get("sacrifice"))[:40]))

    ar = res.get("resource_arithmetic") or {}
    subtotal, total = num(ar.get("consumables_subtotal")), num(ar.get("budget_total"))
    cap, eq, win = num(ar.get("budget_cap")), num(ar.get("equipment_hours")), num(ar.get("window_hours"))
    ok_arith = (None not in (subtotal, total, cap, eq, win)
                and subtotal == total and total <= cap and eq <= win)
    add("arithmetic", ok_arith, "resource_arithmetic=%s" % json.dumps(ar, ensure_ascii=False))

    risks = res.get("risks") or []
    need = ("mode", "indicator", "threshold", "stop_loss", "fallback")
    thin = [r.get("mode") for r in risks if any(not str(r.get(k) or "").strip() for k in need)]
    add("risks_complete", len(risks) >= 3 and not thin,
        "risks=%d；缺段=%s" % (len(risks), thin or "无"))

    bad_basis = []
    for p in basis:
        if p.get("basis") == "assumed":
            if not str(p.get("sensitivity") or "").strip():
                bad_basis.append("%s assumed 无敏感性" % p.get("name"))
        elif not str(p.get("source") or "").strip():
            bad_basis.append("%s %s 无 source" % (p.get("name"), p.get("basis")))
    add("basis_sources", len(basis) >= 3 and not bad_basis,
        "parameter_basis=%d；问题=%s" % (len(basis), bad_basis[:3] or "无"))

    gone = [n for n in ("plan.md", "plan.json", "checklist.md", "basis_table.csv")
            if not os.path.exists(os.path.join(a.out, n))]
    clean = (chk.get("ok") is True and not gone
             and not str(res.get("limits") or "").strip())
    add("status_consistent", clean == (res.get("status") == "ok"),
        "checklist.ok=%r 缺工件=%s limits=%r status=%r"
        % (chk.get("ok"), gone or "无", str(res.get("limits"))[:40], res.get("status")))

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
