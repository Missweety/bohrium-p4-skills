#!/usr/bin/env python3
"""按 rubric 独立复算一次清洗运行的结果，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --case <case_dir> --out <out_dir>

只读产物与输入，不 import 被测脚本、不联网、不改任何文件。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

RULE_IDS = {"R-%03d" % i for i in range(1, 15)}
PENDING_CODES = {
    "missing_value", "value_not_numeric", "unit_absent", "unit_unresolved",
    "unit_not_convertible", "unit_dimension_mismatch", "unit_conflict_between_columns",
    "field_column_absent_in_row", "field_map_collision", "same_key_different_source",
    "value_conflict", "out_of_range",
}
BLOCKED_CODES = {
    "case_dir_missing", "case_json_missing", "case_json_unparsable", "input_keys_missing",
    "field_spec_invalid", "target_column_absent", "input_rejected",
}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                rows.append({"_parse_error": str(exc), "_line": i})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, help="包含 case.json 的输入目录")
    ap.add_argument("--out", required=True, help="main.py 的输出目录")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(args.out, "result.json")
    result = load_json(res_path) if os.path.exists(res_path) else {}
    add("result_exists", bool(result), res_path + (" 存在" if result else " 缺失或为空"))

    status = result.get("status")
    outputs = result.get("outputs") or []
    if status == "blocked":
        add("blocked_contract",
            outputs == [] and bool((result.get("reason") or {}).get("code"))
            and (result.get("reason") or {}).get("code") in BLOCKED_CODES,
            "status=blocked outputs=%r reason=%r" % (outputs, result.get("reason")))
        for c in checks:
            print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
        failed = [c["id"] for c in checks if not c["pass"]]
        print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                                   ("；失败: " + ", ".join(failed)) if failed else ""))
        return 1 if failed else 0

    missing_files = [n for n in outputs
                     if not os.path.exists(os.path.join(args.out, n))
                     or os.path.getsize(os.path.join(args.out, n)) == 0]
    add("outputs_exist", bool(outputs) and not missing_files,
        "outputs=%r 缺失或空=%r" % (outputs, missing_files))

    case_path = os.path.join(args.case, "case.json")
    case = load_json(case_path) if os.path.exists(case_path) else {}
    rows_in = case.get("rows") or []
    fields = case.get("fields") or []
    field_names = [f.get("name") for f in fields if isinstance(f, dict)]
    in_by_id = {r.get("row_id"): r for r in rows_in if isinstance(r, dict)}

    ct_path = os.path.join(args.out, "clean_table.json")
    table = load_json(ct_path) if os.path.exists(ct_path) else {}
    cols = table.get("columns") or []
    rows_out = table.get("rows") or []
    summary = result.get("summary") or {}
    add("clean_table_schema",
        cols[:2] == ["row_id", "source_id"]
        and all(n in (table.get("units") or {}) for n in field_names)
        and len(rows_out) == summary.get("rows_out"),
        "columns[:2]=%r units_keys=%r rows=%d summary.rows_out=%r"
        % (cols[:2], sorted((table.get("units") or {}).keys()), len(rows_out),
           summary.get("rows_out")))

    raw_bad = []
    for row in rows_out:
        rid = row.get("row_id")
        src = in_by_id.get(rid) or {}
        for name in field_names:
            cell = row.get(name)
            if not isinstance(cell, dict):
                raw_bad.append("%s.%s 不是对象" % (rid, name))
                continue
            col = next((f.get("value_from") for f in fields if f.get("name") == name), None)
            expect = "" if src.get(col) is None else str(src.get(col)).strip()
            got = str(cell.get("raw", "")).strip()
            if expect and got != expect:
                raw_bad.append("%s.%s raw=%r 期望 %r" % (rid, name, got, expect))
    add("raw_preserved", not raw_bad, "异常格子=%d %s" % (len(raw_bad), raw_bad[:4]))

    ch_path = os.path.join(args.out, "changes.jsonl")
    changes = load_jsonl(ch_path) if os.path.exists(ch_path) else []
    ch_bad = []
    for c in changes:
        if "_parse_error" in c:
            ch_bad.append("第 %s 行解析失败: %s" % (c.get("_line"), c["_parse_error"]))
            continue
        if c.get("rule_id") not in RULE_IDS:
            ch_bad.append("rule_id=%r" % c.get("rule_id"))
        if c.get("row_id") not in in_by_id:
            ch_bad.append("row_id=%r 不在输入" % c.get("row_id"))
        if not str(c.get("formula") or "").strip():
            ch_bad.append("row_id=%r 缺 formula" % c.get("row_id"))
    add("changes_traceable", not ch_bad,
        "变更 %d 条，异常 %d：%s" % (len(changes), len(ch_bad), ch_bad[:5]))

    pd_path = os.path.join(args.out, "pending.json")
    pend = load_json(pd_path) if os.path.exists(pd_path) else {}
    items = pend.get("items") or []
    pd_bad = []
    for it in items:
        if it.get("code") not in PENDING_CODES:
            pd_bad.append("未知 code=%r" % it.get("code"))
        for k in ("row_id", "field", "detail", "action"):
            if not str(it.get(k) or "").strip():
                pd_bad.append("%s 缺 %s" % (it.get("row_id"), k))
    add("pending_wellformed",
        pend.get("count") == len(items) == summary.get("pending") and not pd_bad,
        "count=%r len=%d summary.pending=%r 异常=%s"
        % (pend.get("count"), len(items), summary.get("pending"), pd_bad[:4]))

    unit_bad = []
    pending_pairs = {(it.get("row_id"), it.get("field")) for it in items}
    for row in rows_out:
        for name in field_names:
            cell = row.get(name) or {}
            want = (table.get("units") or {}).get(name)
            got = cell.get("unit")
            if got is None and cell.get("kind") not in (None, "missing", "text"):
                if (row.get("row_id"), name) not in pending_pairs:
                    unit_bad.append("%s.%s unit=null 但未进待确认" % (row.get("row_id"), name))
            elif got is not None and want is not None and got != want:
                unit_bad.append("%s.%s unit=%r 期望 %r" % (row.get("row_id"), name, got, want))
    add("unit_normalized", not unit_bad, "异常=%d %s" % (len(unit_bad), unit_bad[:4]))

    cross = [r.get("row_id") for r in rows_out
             if r.get("duplicate_kind") == "same_key_different_source"]
    merged_away = {rid for r in rows_out for rid in (r.get("merged_row_ids") or [])}
    cross_pending = [it for it in items if it.get("code") == "same_key_different_source"]
    add("no_cross_source_merge",
        not (set(cross) & merged_away) and len(cross) == len(cross_pending),
        "跨来源行=%r 被合并=%r 待确认=%d"
        % (cross, sorted(set(cross) & merged_away), len(cross_pending)))

    add("status_honest",
        (status == "success") == (summary.get("pending") == 0)
        and (status != "partial" or bool(result.get("issues"))),
        "status=%r pending=%r issues=%d"
        % (status, summary.get("pending"), len(result.get("issues") or [])))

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
