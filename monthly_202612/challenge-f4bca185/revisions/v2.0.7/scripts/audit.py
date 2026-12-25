#!/usr/bin/env python3
"""audit.py — 清洗产物的独立一致性机检（纯标准库）。

核对：输入哈希、产物齐全、行级闭包、规则编号合法、换算公式、待确认计数、状态与待确认一致。
用法:
  python3 scripts/audit.py --case <case_dir> --out <out_dir> [--json report.json]
退出码: 0 通过, 1 失败, 2 用法/读取错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

VALID_RULES = {"R-%03d" % i for i in range(1, 15)}
FORMULA_RULES = {"R-005", "R-006", "R-007", "R-008", "R-009"}


def _read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def audit(case_dir, out_dir):
    errors, checks = [], []

    def ck(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append("%s: %s" % (name, detail))

    case_path = os.path.join(case_dir, "case.json")
    try:
        with open(case_path, "rb") as fh:
            raw = fh.read()
        case = json.loads(raw.decode("utf-8"))
        input_sha = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": ["case_unreadable: %s" % exc], "checks": [],
                "input_sha256": None}
    ck("input_sha256", bool(input_sha), input_sha)
    ck("case_id_present", bool(case.get("case_id")), str(case.get("case_id")))

    required = ("clean_table.json", "changes.jsonl", "pending.json", "result.json", "report.md")
    missing = [n for n in required if not os.path.exists(os.path.join(out_dir, n))]
    ck("artifacts_present", not missing, "missing=%s" % missing)

    result = _read_json(os.path.join(out_dir, "result.json"))
    ck("case_id_matches", result.get("case_id") == case.get("case_id"),
       "%r vs %r" % (result.get("case_id"), case.get("case_id")))
    status = result.get("status")
    ck("status_valid", status in ("success", "partial", "blocked"), str(status))
    if status == "blocked":
        return {"ok": not errors, "errors": errors, "checks": checks, "input_sha256": input_sha}

    clean = _read_json(os.path.join(out_dir, "clean_table.json"))
    pending = _read_json(os.path.join(out_dir, "pending.json"))
    changes = []
    with open(os.path.join(out_dir, "changes.jsonl"), encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            if line.strip():
                try:
                    changes.append(json.loads(line))
                except ValueError as exc:
                    errors.append("changes.jsonl line %d invalid: %s" % (i, exc))

    input_rows = case.get("rows") if isinstance(case.get("rows"), list) else []
    input_ids = [r.get("row_id") for r in input_rows if isinstance(r, dict)]
    out_rows = clean.get("rows") if isinstance(clean.get("rows"), list) else []
    out_ids = [r.get("row_id") for r in out_rows if isinstance(r, dict)]
    ck("row_closure", sorted(out_ids) == sorted(input_ids),
       "in=%d out=%d missing=%s extra=%s" % (
           len(input_ids), len(out_ids),
           sorted(set(input_ids) - set(out_ids))[:5], sorted(set(out_ids) - set(input_ids))[:5]))
    summary = result.get("summary") or {}
    ck("rows_count_matches", summary.get("rows_in") == len(input_ids)
       and summary.get("rows_out") == len(out_ids),
       "summary in/out=%s/%s actual=%d/%d" % (summary.get("rows_in"), summary.get("rows_out"),
                                               len(input_ids), len(out_ids)))

    fields = case.get("fields") if isinstance(case.get("fields"), list) else []
    want_cols = [f.get("name") for f in fields if isinstance(f, dict)]
    got_cols = clean.get("columns") if isinstance(clean.get("columns"), list) else []
    allowed_extra = {"row_id", "source_id"} | set(case.get("key_fields") or [])
    missing_cols = [c for c in want_cols if c not in got_cols]
    extra_cols = [c for c in got_cols if c not in want_cols and c not in allowed_extra]
    ck("columns_match_fields", not missing_cols and not extra_cols,
       "missing=%s unexpected=%s" % (missing_cols, extra_cols))

    bad_rule, bad_row, bad_formula = [], [], []
    in_ids_set = set(input_ids)
    for c in changes:
        if c.get("rule_id") not in VALID_RULES:
            bad_rule.append(c.get("rule_id"))
        if c.get("row_id") not in in_ids_set:
            bad_row.append(c.get("row_id"))
        if c.get("rule_id") in FORMULA_RULES and c.get("after") not in (None, "") \
                and str(c.get("before")) != str(c.get("after")) and not str(c.get("formula") or "").strip():
            bad_formula.append("%s/%s" % (c.get("row_id"), c.get("field")))
    ck("change_rule_ids_valid", not bad_rule, "invalid=%s" % bad_rule[:8])
    ck("change_row_ids_exist", not bad_row, "unknown=%s" % bad_row[:8])
    ck("conversion_formula_present", not bad_formula, "missing=%s" % bad_formula[:8])
    ck("changes_count_matches", summary.get("changes") == len(changes),
       "summary=%s actual=%d" % (summary.get("changes"), len(changes)))

    p_items = pending.get("items") if isinstance(pending.get("items"), list) else []
    ck("pending_count_matches", summary.get("pending") == len(p_items)
       and pending.get("count") == len(p_items),
       "summary=%s pending.count=%s actual=%d" % (summary.get("pending"), pending.get("count"), len(p_items)))
    by_code = pending.get("by_code") if isinstance(pending.get("by_code"), dict) else {}
    ck("pending_by_code_sums", sum(by_code.values()) == len(p_items),
       "sum=%d items=%d" % (sum(by_code.values()), len(p_items)))
    bad_pending = [p.get("row_id") for p in p_items if p.get("row_id") not in in_ids_set]
    ck("pending_rows_exist", not bad_pending, "unknown=%s" % bad_pending[:8])
    ck("pending_items_have_detail",
       all(str(p.get("code") or "").strip() and str(p.get("detail") or "").strip()
           and str(p.get("action") or "").strip() for p in p_items),
       "incomplete pending items")
    ck("status_consistent_with_pending",
       (status == "success") == (len(p_items) == 0),
       "status=%s pending=%d" % (status, len(p_items)))
    return {"ok": not errors, "errors": errors, "checks": checks, "input_sha256": input_sha}


def main(argv=None):
    ap = argparse.ArgumentParser(description="清洗产物一致性机检")
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    rep = audit(a.case, a.out)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": rep["ok"], "failed": [c["name"] for c in rep["checks"] if not c["ok"]]},
                     ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
