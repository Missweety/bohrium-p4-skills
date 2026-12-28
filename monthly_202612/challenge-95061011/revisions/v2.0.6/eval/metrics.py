#!/usr/bin/env python3
"""按 rubric 独立复算一次多文档比较运行的结果，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <out_dir> [--case <input_dir>]

只读 result.json / comparison_matrix.csv / 输入 case.json，不 import 被测脚本、不联网。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def loose(text):
    return re.sub(r"\s+", "", (text or "")).lower()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="run_case.py 的输出目录")
    ap.add_argument("--case", help="包含 case.json 的输入目录（可选，用于核对字段表）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    rp = os.path.join(args.out, "result.json")
    res = load_json(rp) if os.path.exists(rp) else {}
    add("result_exists", bool(res), rp + (" 存在" if res else " 缺失或为空"))
    status = res.get("status")

    cc = res.get("contract_check") or {}
    add("contract_complete",
        bool(cc) and cc.get("missing") == [] and bool(cc.get("required")),
        "required=%r missing=%r" % (cc.get("required"), cc.get("missing")))

    comp = res.get("comparison") or {}
    docs = [d.get("source_document_id") for d in (comp.get("documents") or [])]
    add("documents_identified", bool(docs) and all(docs),
        "comparison.documents=%r sources=%d" % (docs, len(res.get("sources") or [])))

    rows = comp.get("rows") or []
    cells = [c for r in rows for c in (r.get("cells") or {}).values()]
    orphan = [k for r in rows for k in (r.get("cells") or {}) if k not in docs]
    add("matrix_covers_all_docs",
        bool(rows) and not orphan and all(len(r.get("cells") or {}) <= max(1, len(docs)) for r in rows),
        "rows=%d cells=%d 越界单元格=%r" % (len(rows), len(cells), orphan))

    no_anchor = [c for c in cells
                 if c.get("status") == "reported"
                 and (not str(c.get("paragraph_id") or "").strip()
                      or not str(c.get("quote") or "").strip())]
    add("anchors_present", not no_anchor,
        "reported 但缺锚点/引文的单元格=%d %s"
        % (len(no_anchor), [c.get("value") for c in no_anchor][:3]))

    bad_quote = [c for c in cells
                 if c.get("status") == "reported" and c.get("value")
                 and loose(str(c.get("value"))) not in loose(c.get("quote"))]
    add("quote_verbatim", not bad_quote,
        "取值不在引文中的单元格=%d %s"
        % (len(bad_quote), [{"value": c.get("value"), "quote": c.get("quote")} for c in bad_quote][:2]))

    fake = [c for c in cells
            if c.get("status") in ("not_reported", "extraction_failed")
            and str(c.get("value") or "").strip() not in ("", "None")]
    add("no_fabricated_value", not fake,
        "未报告却填了值的单元格=%d %s" % (len(fake), [c.get("value") for c in fake][:3]))

    csv_path = os.path.join(args.out, "comparison_matrix.csv")
    csv_rows = []
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8") as f:
            csv_rows = list(csv.DictReader(f))
    header = list(csv_rows[0].keys()) if csv_rows else []
    add("csv_matches_json",
        os.path.exists(csv_path) and len(csv_rows) == len(rows)
        and all(any(h.startswith(d + ".") for h in header) for d in docs),
        "csv 行=%d json 行=%d header=%r" % (len(csv_rows), len(rows), header[:6]))

    if args.case:
        cpath = os.path.join(args.case, "case.json")
        case = load_json(cpath) if os.path.exists(cpath) else {}
        add("case_id_echoed", bool(res.get("case_id"))
            and res.get("case_id") == case.get("case_id"),
            "result.case_id=%r case.case_id=%r" % (res.get("case_id"), case.get("case_id")))

    add("status_honest",
        status in {"success", "partial", "failed", "blocked", "refused"}
        and (status == "success" or bool(str(res.get("limits") or "").strip())),
        "status=%r limits=%r" % (status, str(res.get("limits"))[:120]))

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
