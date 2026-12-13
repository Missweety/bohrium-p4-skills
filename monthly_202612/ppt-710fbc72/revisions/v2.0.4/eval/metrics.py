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
STATUS_ENUM = {"ok", "partial", "blocked", "refused"}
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
    contract = (oc.get("required") if isinstance(oc, dict) else oc) or []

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

    outline = res.get("deck_outline") or []
    adds = res.get("slide_count")
    add("slide_count_matches", isinstance(adds, int) and adds == len(outline) and adds > 0,
        "slide_count=%r / deck_outline=%d" % (adds, len(outline)))

    sm = res.get("slot_map") or []
    bad = [x.get("slide") for x in sm if not (x.get("layout") or "").strip()]
    add("slot_map_complete", len(sm) == len(outline) and len(sm) > 0 and not bad,
        "slot_map=%d / deck_outline=%d / 缺 layout 页=%s" % (len(sm), len(outline), bad or "无"))

    ev = res.get("evidence_map") or []
    non_title = [s for s in outline if s.get("kind") != "title"]
    pages = {e.get("slide") for e in ev if isinstance(e, dict)}
    uncovered = [s.get("index") for s in non_title if s.get("index") not in pages]
    add("evidence_map_covers", bool(non_title) and not uncovered,
        "evidence_map=%d / 非标题页=%d / 未覆盖=%s" % (len(ev), len(non_title), uncovered or "无"))

    comp = res.get("compliance") or {}
    checks = [c.get("check") for c in (comp.get("checks") or [])]
    add("compliance_checks",
        comp.get("ok") is True and comp.get("errors") == 0
        and "font_floor" in checks and "contrast" in checks,
        "compliance.ok=%r errors=%r checks=%s" % (comp.get("ok"), comp.get("errors"), checks[:4]))

    render = res.get("render_log") or {}
    exports = [e.get("path") for e in (render.get("exports") or [])]
    gone = [p for p in exports if not os.path.exists(os.path.join(a.out, p))]
    add("render_log_exports", bool(exports) and not gone
        and len(render.get("pages") or []) == len(outline),
        "exports=%s；缺失=%s；pages=%d" % (exports or "无", gone or "无",
                                         len(render.get("pages") or [])))

    sc = res.get("self_check") or {}
    add("self_check_ok", sc.get("ok") is True and sc.get("errors") == 0,
        "self_check.ok=%r errors=%r" % (sc.get("ok"), sc.get("errors")))

    tpl = res.get("template") or {}
    size = tpl.get("slide_size") or {}
    add("template_profile", bool(tpl.get("source")) and bool(size.get("w_in")) and bool(size.get("h_in")),
        "template.source=%r slide_size=%r" % (tpl.get("source"), size))

    clean = (comp.get("ok") is True and sc.get("ok") is True and not gone
             and not str(res.get("limits") or "").strip())
    add("status_consistent", clean == (res.get("status") == "ok"),
        "compliance.ok=%r self_check.ok=%r 导出缺失=%s limits=%r status=%r"
        % (comp.get("ok"), sc.get("ok"), gone, str(res.get("limits"))[:40], res.get("status")))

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
