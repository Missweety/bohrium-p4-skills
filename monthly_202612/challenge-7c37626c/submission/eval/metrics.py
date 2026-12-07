#!/usr/bin/env python3
"""按 rubric 独立复算一次公式解析运行的结果，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <out_dir> [--case <input_dir>]

只读 result.json / formula_check.json / quote_check.json，不 import 被测脚本、不联网。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

CONTRACT = ["case_id", "status", "answer", "structured", "evidence", "uncertainty", "limits"]
STATUS_ENUM = {"ok", "success", "partial", "blocked", "refused"}


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="run_case.py 的输出目录")
    ap.add_argument("--case", help="输入目录（可选，用于核对 case_id）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    rp = os.path.join(args.out, "result.json")
    res = load(rp)
    add("result_exists", bool(res), rp + (" 存在" if res else " 缺失或为空"))

    missing = [k for k in CONTRACT if k not in res]
    add("contract_fields", not missing,
        "缺字段=%r status=%r" % (missing, res.get("status")))

    add("status_enum", res.get("status") in STATUS_ENUM,
        "status=%r 允许集合=%r" % (res.get("status"), sorted(STATUS_ENUM)))

    if args.case:
        case = load(os.path.join(args.case, "case.json"))
        add("case_id_echoed", bool(res.get("case_id")) and res.get("case_id") == case.get("case_id"),
            "result.case_id=%r case.case_id=%r" % (res.get("case_id"), case.get("case_id")))

    structured = res.get("structured") or {}
    formulas = structured.get("formulas") or []
    ids = [f.get("id") for f in formulas if isinstance(f, dict)]
    add("formulas_present", bool(formulas),
        "structured.formulas=%d ids=%r" % (len(formulas), ids))
    add("formula_ids_unique", len(ids) == len(set(ids)),
        "重复 id=%r" % [i for i in set(ids) if ids.count(i) > 1])

    bad_latex = [f.get("id") for f in formulas
                 if isinstance(f, dict) and f.get("status") in ("transcribed", "extracted")
                 and not str(f.get("latex") or "").strip()]
    add("transcribed_has_latex", not bad_latex,
        "transcribed/extracted 但 latex 为空=%r" % bad_latex)

    guessed = [f.get("id") for f in formulas
               if isinstance(f, dict) and f.get("status") == "insufficient_evidence"
               and str(f.get("latex") or "").strip()]
    add("insufficient_stays_empty", not guessed,
        "证据不足却填了 latex=%r" % guessed)

    symbols = structured.get("symbols") or []
    bad_sym = [s for s in symbols
               if not str(s.get("symbol") or "").strip() or "unit" not in s]
    add("symbols_wellformed", bool(symbols) and not bad_sym,
        "符号=%d 异常=%r" % (len(symbols), bad_sym[:2]))

    ev = res.get("evidence") or []
    bad_ev = [e for e in ev
              if isinstance(e, dict)
              and (not str(e.get("quote") or "").strip() or not str(e.get("locator") or "").strip())]
    add("evidence_anchored", bool(ev) and not bad_ev,
        "证据条=%d 缺引文或定位=%d" % (len(ev), len(bad_ev)))

    fc = load(os.path.join(args.out, "formula_check.json"))
    add("formula_check_pass", fc.get("verdict") == "pass" and not (fc.get("errors") or []),
        "verdict=%r errors=%r" % (fc.get("verdict"), (fc.get("errors") or [])[:3]))

    qc = load(os.path.join(args.out, "quote_check.json"))
    add("quote_check_pass", qc.get("verdict") == "pass",
        "verdict=%r failed=%r" % (qc.get("verdict"), qc.get("failed")))

    add("status_honest",
        res.get("status") != "partial" or bool(str(res.get("limits") or "").strip()),
        "status=%r limits=%r" % (res.get("status"), str(res.get("limits"))[:100]))

    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                               ("；失败: " + ", ".join(failed)) if failed else ""))
    print(json.dumps({"checks": checks, "all_pass": not failed}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
