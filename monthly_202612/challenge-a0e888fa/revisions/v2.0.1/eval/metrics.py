#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--dir examples/_out/positive]

只读：不 import scripts/*.py，不修改产物，不联网。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIR = os.path.join(ROOT, "examples", "_out", "positive")
SENTINELS = {"-999", "-999.0", "-9999", "na", "n/a", "nan", "null", "none", "-", "--", "missing"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    header = rows[0] if rows else []
    return header, [r + [""] * (len(header) - len(r)) for r in rows[1:]]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    base = os.path.normpath(args.dir)
    out = os.path.join(base, "output")
    work = os.path.join(base, "work")
    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        add("result_present", False, "缺少 %s" % result_path)
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    result = load(result_path)

    add("result_status", result.get("status") == "ok",
        "result.json:status=%r（期望 ok）" % result.get("status"))

    contract = load(os.path.join(work, "contract.json")).get("contract") or {}
    names = contract.get("fields") if isinstance(contract, dict) else None
    names = names if isinstance(names, list) else []
    missing = [n for n in names if result.get(n) is None]
    add("contract_fields", bool(names) and not missing,
        "work/contract.json:fields=%s；result.json 缺 %s" % (names, missing or "无"))

    add("case_id_consistency", result.get("case_id") == "synth-dq-001",
        "result.json:case_id=%r（夹具 case_id=synth-dq-001）" % result.get("case_id"))

    cleaned_path = os.path.join(out, "cleaned.csv")
    snapshot_path = os.path.join(out, "snapshot.json")
    log_path = os.path.join(out, "change_log.csv")
    rules_path = os.path.join(out, "rules_table.csv")
    for name, path in (("cleaned.csv", cleaned_path), ("snapshot.json", snapshot_path),
                       ("change_log.csv", log_path), ("rules_table.csv", rules_path)):
        if not os.path.exists(path):
            add("%s_present" % name.split(".")[0], False, "缺少 %s" % path)
    if not all(os.path.exists(p) for p in (cleaned_path, snapshot_path)):
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    header, rows = read_csv(cleaned_path)
    snapshot = load(snapshot_path)
    log_header, log_rows = read_csv(log_path) if os.path.exists(log_path) else ([], [])
    rule_header, rule_rows = read_csv(rules_path) if os.path.exists(rules_path) else ([], [])

    dedupe = [r for r in log_rows if r and r[0] == "dedupe"]
    rows_in, rows_out = snapshot.get("rows_in"), snapshot.get("rows_out")
    add("row_balance",
        isinstance(rows_in, int) and isinstance(rows_out, int)
        and rows_in - len(dedupe) == rows_out == len(rows),
        "snapshot.rows_in=%r, rows_out=%r；change_log dedupe 行=%d；cleaned.csv 实读=%d"
        % (rows_in, rows_out, len(dedupe), len(rows)))

    metrics = result.get("metrics") or {}
    vcol = header.index("value") if "value" in header else None
    empty_values = sum(1 for r in rows if vcol is not None and not str(r[vcol]).strip())
    add("missing_after_matches_table",
        vcol is not None and (metrics.get("missing_after") or {}).get("value") == empty_values,
        "metrics.missing_after.value=%r vs cleaned.csv value 空单元格=%d"
        % ((metrics.get("missing_after") or {}).get("value"), empty_values))

    leftovers = [(i + 2, c) for i, r in enumerate(rows) for c in r
                 if str(c).strip().lower() in SENTINELS]
    add("no_missing_sentinels", not leftovers,
        "cleaned.csv 中残留缺失哨兵=%s" % (leftovers[:5] or "无"))

    flag_col = "value_flag" if "value_flag" in header else None
    flagged = sum(1 for r in rows if flag_col
                  and str(r[header.index(flag_col)]).strip() not in ("", "0"))
    add("outlier_flag_present",
        flag_col is not None and flagged >= 1
        and (metrics.get("outlier_flags") or {}).get("value") == flagged,
        "cleaned.csv value_flag 非 0 共 %d 行；metrics.outlier_flags.value=%r"
        % (flagged, (metrics.get("outlier_flags") or {}).get("value")))

    bad_log = [r for r in log_rows if len(r) < 6 or not r[5].strip() or not r[3].strip() or not r[4].strip()]
    add("change_log_has_reason", not bad_log,
        "change_log.csv 行数=%d，缺 reason/before/after 的行=%d" % (len(log_rows), len(bad_log)))

    changed = {r[1] for r in log_rows if len(r) > 1 and r[1].strip()}
    ruled = {r[1] for r in rule_rows if len(r) > 1 and r[1].strip()}
    uncovered = sorted(changed - ruled)
    add("rules_cover_changed_fields", not uncovered,
        "change_log 涉及字段=%s；rules_table 覆盖=%s；未覆盖=%s"
        % (sorted(changed), sorted(ruled), uncovered or "无"))

    report_path = os.path.join(out, "dq_report.md")
    text = open(report_path, encoding="utf-8").read() if os.path.exists(report_path) else ""
    needle = "行数 %s -> %s" % (rows_in, rows_out)
    add("report_matches_table", needle in text,
        "dq_report.md 含 %r（文件%s）" % (needle, "存在" if text else "缺失"))

    source = os.path.join(base, "case", "data.csv")
    if os.path.exists(source):
        actual = hashlib.sha256(open(source, "rb").read()).hexdigest()
        add("snapshot_hash", actual == snapshot.get("sha256"),
            "case/data.csv 实际 %s vs snapshot.sha256 %s" % (actual[:16], str(snapshot.get("sha256"))[:16]))
    else:
        add("snapshot_hash", False, "缺少 %s" % source)

    rollback = os.path.join(out, "cleaned_unflagged.csv")
    if os.path.exists(rollback):
        rb_header, rb_rows = read_csv(rollback)
        add("rollback_copy", len(rb_rows) == len(rows),
            "cleaned_unflagged.csv 行数=%d vs cleaned.csv=%d" % (len(rb_rows), len(rows)))
    else:
        add("rollback_copy", False, "缺少 %s" % rollback)

    snap = os.path.join(base, "result_snapshot.sha")
    if os.path.exists(snap):
        recorded = open(snap, encoding="utf-8").read().split()[0]
        actual = hashlib.sha256(open(result_path, "rb").read()).hexdigest()
        add("result_snapshot_hash", recorded == actual,
            "result_snapshot.sha=%s vs 实际 %s" % (recorded[:16], actual[:16]))
    else:
        add("result_snapshot_hash", False, "缺少 %s" % snap)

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
