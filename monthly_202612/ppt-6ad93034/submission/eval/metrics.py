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
STATUS_ENUM = {"success", "partial", "failed"}
BOUNDARY = ("sources", "uncertainty", "change_log")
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
    contract = ((case.get("output_contract") or {}).get("required")
                if isinstance(case.get("output_contract"), dict) else case.get("output_contract")) or []

    add("result_exists", True, "result.json")
    add("case_id_matches", res.get("case_id") == (case.get("case_id") or res.get("case_id")),
        "result.json:case_id=%r / case.json:case_id=%r" % (res.get("case_id"), case.get("case_id")))
    add("status_enum", res.get("status") in STATUS_ENUM, "result.json:status=%r" % (res.get("status"),))

    if isinstance(contract, list) and contract:
        missing = [k for k in contract if res.get(k) in (None, "", [], {})]
        add("contract_fields", not missing,
            "result.json 缺 %s（契约 %d 项）" % (missing or "无", len(contract)))
    else:
        add("contract_fields", False, "case.json 未声明 output_contract.required")

    absent = [k for k in BOUNDARY if k not in res]
    add("boundary_keys", not absent, "result.json 缺边界键=%s" % (absent or "无"))

    slides = res.get("slides") or []
    evmap = res.get("slide_evidence") or []
    add("slide_count_matches",
        isinstance(res.get("slide_count"), int) and res.get("slide_count") == len(slides)
        and len(slides) > 0,
        "slide_count=%r / len(slides)=%d" % (res.get("slide_count"), len(slides)))
    no_ev = [s.get("slide_no") for s in slides if not (s.get("evidence") or [])]
    add("slide_evidence_covers",
        len(evmap) == len(slides) and not no_ev,
        "slide_evidence=%d / 缺证据页=%s" % (len(evmap), no_ev or "无"))

    arts = [x for x in (res.get("artifacts") or []) if isinstance(x, dict)]
    gone = [x.get("path") for x in arts
            if x.get("path") and not os.path.exists(os.path.join(a.out, x["path"]))]
    add("artifacts_exist", bool(arts) and not gone, "artifacts=%s；缺失=%s"
        % ([x.get("path") for x in arts] or "无", gone or "无"))

    render = res.get("render_log") or {}
    rpaths = [render.get(k) for k in ("pptx", "pdf") if render.get(k)]
    rgone = [p for p in rpaths if not os.path.exists(os.path.join(a.out, p))]
    add("render_log_paths", bool(rpaths) and not rgone,
        "render_log.pptx/pdf=%s；缺失=%s" % (rpaths or "无", rgone or "无"))

    rows = [r for r in (res.get("fields") or []) if isinstance(r, dict)]
    bad = []
    for r in rows:
        if r.get("status") == "reported":
            val, quote = str(r.get("value") or ""), str(r.get("quote") or "")
            if not val.strip() or val not in quote:
                bad.append(r.get("field_id"))
    add("field_value_in_quote", bool(rows) and not bad,
        "fields=%d；value 不在 quote 的 reported 行=%s" % (len(rows), bad or "无"))
    add("needs_review_cleared", bool(rows) and not any(r.get("needs_review") for r in rows),
        "needs_review=true 的行=%s" % ([r.get("field_id") for r in rows
                                        if r.get("needs_review")] or "无"))

    audit = res.get("audit") or {}
    unresolved = (res.get("uncertainty") or {}).get("unresolved") or []
    add("status_consistent",
        (audit.get("pass") is True and not unresolved) == (res.get("status") == "success"),
        "audit.pass=%r / unresolved=%s / status=%r"
        % (audit.get("pass"), unresolved, res.get("status")))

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
