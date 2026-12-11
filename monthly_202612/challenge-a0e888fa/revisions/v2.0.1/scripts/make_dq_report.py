#!/usr/bin/env python3
"""make_dq_report.py - field-level data quality report + result draft.

Re-reads the ORIGINAL input and the cleaned table, recomputes every number that
appears in the report, and fails the consistency check instead of printing a pretty
report that disagrees with cleaned.csv. Emits dq_report.md and draft.json
(kernel.py emit --draft work/draft.json).

Usage:
  python scripts/make_dq_report.py --input data.csv --out work
Exit 0 even when consistency fails (status=partial); the failure is written out.
"""
import argparse
import csv
import hashlib
import json
import os
import re

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "--", "—", "missing",
           "-999", "-999.0", "-9999", "-99", "#n/a", "无", "缺失", "未检测", "空"}
LOD = {"nd", "n.d.", "未检出", "not detected", "none detected", "lod", "bloq"}


def is_lod(v):
    """Below-LOD markers are their own category and must NOT count as missing."""
    s = str(v).strip().lower()
    return s.startswith("<") or s in LOD


def read_table(path):
    raw = open(path, "rb").read()
    meta = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    try:
        text, meta["encoding"] = raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        text, meta["encoding"] = raw.decode("gb18030", "replace"), "gb18030"
    head = text[:4096]
    meta["delimiter"] = "\t" if head.count("\t") > head.count(",") else ","
    rows = [r for r in csv.reader(text.splitlines(), delimiter=meta["delimiter"]) if any(str(c).strip() for c in r)]
    if not rows:
        return None, None, meta
    # pad short rows like clean_pipeline.py, otherwise a trailing empty field
    # makes the per-column missing counts raise IndexError after cleaning succeeded
    return rows[0], [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]], meta


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def read_dicts(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def audit_logs(out, o_head, o_body, c_head, c_body):
    """Every declared rule/log entry must be traceable to the real tables."""
    rules = read_dicts(os.path.join(out, "rules_table.csv"))
    logs = read_dicts(os.path.join(out, "change_log.csv"))
    derived = lambda n: n.endswith(("_flag", "_lod"))
    rule_fields = {str(r.get("field", "")).strip() for r in rules}
    log_fields = {str(l.get("field", "")).strip() for l in logs}
    cols = {n for n in o_head if not derived(n)}
    uncovered = sorted(f for f in log_fields if f and f not in rule_fields)
    unknown = sorted((rule_fields | log_fields) - cols - {"*"})
    bad_affected = [r for r in rules
                    if str(r.get("affected", "")).strip() and
                    not re.match(r"^\d+$", str(r.get("affected", "")).strip())]
    no_reason = [l for l in logs if not str(l.get("reason", "")).strip()]
    rules_path = os.path.join(out, "rules_table.csv")
    # A header-only rules table is still a present artifact: a table that needed no
    # change must not be downgraded to partial by an empty (but valid) rule list.
    checks = {"rules_table_present": os.path.exists(rules_path),
              "rules_cover_changed_fields": not uncovered,
              "rule_log_fields_exist_in_input": not unknown,
              "rules_affected_is_count": not bad_affected,
              "change_log_has_reason": not no_reason}
    detail = {"rules_rows": len(rules), "log_rows": len(logs),
              "changed_fields_without_rule": uncovered, "unknown_fields": unknown,
              "bad_affected_samples": bad_affected[:5], "no_reason_samples": no_reason[:5]}
    return checks, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    a = ap.parse_args()
    o_head, o_body, o_meta = read_table(a.input)
    c_head, c_body, _ = read_table(os.path.join(a.out, "cleaned.csv"))
    snap = load(os.path.join(a.out, "snapshot.json"), {})
    ometa = load(os.path.join(a.out, "outlier_meta.json"), {})
    anomalies = list(ometa.get("anomalies", []))

    miss_before = {n: sum(1 for r in o_body
                          if str(r[i]).strip().lower() in MISSING and not is_lod(r[i]))
                   for i, n in enumerate(o_head)}
    miss_after = {n: sum(1 for r in c_body if str(r[i]).strip() == "") for i, n in enumerate(c_head)}
    lod = ometa.get("lod_flags", {})
    for n, k in lod.items():
        miss_after[n] = max(0, miss_after.get(n, 0) - k)
    numeric = ometa.get("numeric_columns", [])
    flags = ometa.get("outlier_flags", {})
    rows_in, rows_out = len(o_body), len(c_body)
    removed = snap.get("duplicates_removed", rows_in - rows_out)
    checks = {
        "row_balance": rows_in - removed == rows_out,
        "report_rows_match_table": snap.get("rows_out", rows_out) == rows_out,
        "duplicates_nonnegative": removed >= 0,
        "no_rows_gained": rows_out <= rows_in,
    }
    log_checks, log_detail = audit_logs(a.out, o_head, o_body, c_head, c_body)
    checks.update(log_checks)
    ok = all(checks.values())
    metrics = {"rows_in": rows_in, "rows_out": rows_out, "duplicates_removed": removed,
               "columns_in": len(o_head), "columns_out": len(c_head),
               "missing_before": miss_before, "missing_after": miss_after,
               "outlier_flags": flags, "numeric_columns": numeric, "lod_counts": lod,
               "key": snap.get("key", []), "checks": checks, "consistent": ok,
               "log_detail": log_detail,
               "cleaned_sha256": hashlib.sha256(open(os.path.join(a.out, "cleaned.csv"), "rb").read()).hexdigest()}

    lines = ["# 数据质量报告", "",
             "- 输入 `%s` sha256=`%s`（%s，分隔符 `%s`）" % (os.path.basename(a.input), o_meta["sha256"],
                                                       o_meta["encoding"], o_meta["delimiter"]),
             "- 清洗表 `cleaned.csv` sha256=`%s`" % metrics["cleaned_sha256"][:16],
             "- 行数 %d -> %d（去重删除 %d），列数 %d -> %d" % (rows_in, rows_out, removed, len(o_head), len(c_head)),
             "- 低于检出限（单独标记，不计入缺失）：%s" % (lod or "无"),
              "- 规则/日志自检：规则 %d 行、日志 %d 行、有变更无规则字段 %s、未知字段 %s" % (
                  log_detail["rules_rows"], log_detail["log_rows"],
                  log_detail["changed_fields_without_rule"] or "无", log_detail["unknown_fields"] or "无"),
              "- 一致性自检：%s" % "、".join("%s=%s" % (k, v) for k, v in checks.items()), "",
             "## 字段级问题与处理", "", "| 字段 | 类型 | 缺失(前) | 缺失(后) | 异常标记 | 处理 |",
             "|-|-|-|-|-|-|"]
    for i, name in enumerate(c_head):
        if name.endswith(("_flag", "_lod")):
            continue
        before = miss_before.get(name, "n/a")
        after = miss_after.get(name, 0)
        typ = "numeric" if name in numeric else "text"
        act = "保留；异常值仅标记" if flags.get(name) else ("类型检查后保留" if typ == "numeric" else "保留原值")
        lines.append("| %s | %s | %s | %s | %s | %s |" % (name, typ, before, after, flags.get(name, 0), act))
    lines += ["", "## 规则与日志", "",
              "- 规则表：`rules_table.csv`（每条含 field / rule / action / rationale / affected）",
              "- 变更日志：`change_log.csv`（before/after/原因）；清洗表可回滚副本：`cleaned_unflagged.csv`",
              "- 原始快照：`snapshot.json`（sha256、编码、分隔符、行数）", "", "## 未决与不确定", ""]
    lines += ["- `%s`：%s（%d 处）" % (x["field"], x["handling"], x["count"]) for x in anomalies] or ["- 无未决异常"]
    lines += ["- 缺失值未填补；异常值默认仅标记。是否剔除/填补须由题面规则或数据字典确认，禁止自行决定。",
              "", "> 本报告全部数字由脚本回读 `cleaned.csv` 重算生成，不手写。"]
    open(os.path.join(a.out, "dq_report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

    uncertainty = ["异常值默认仅标记未剔除；如题面要求剔除需给出字段级阈值并重跑",
                   "缺失值未填补：未检测/低于检出限/录入缺失与真 0 不可混同"]
    if not ok:
        uncertainty.insert(0, "行数守恒或报告一致性自检未通过，需人工复核去重规则")
    fields = {"result_table": "cleaned.csv", "cleaned_table": "cleaned.csv", "table": "cleaned.csv",
              "rules_file": "rules_table.csv", "change_log": "change_log.csv",
              "dq_report": "dq_report.md", "report": "dq_report.md",
              "data_snapshot": "snapshot.json", "snapshot": "snapshot.json",
              "metrics": metrics, "anomalies": anomalies, "uncertainty": uncertainty,
              "limits": ("未填补缺失；异常值仅标记不改值；单位换算仅覆盖规则表声明的列" if ok
                         else "；".join(k for k, v in checks.items() if not v) + " 未通过"),
              "code_path": "scripts/clean_pipeline.py",
              "outputs": ["cleaned.csv", "rules_table.csv", "change_log.csv", "dq_report.md",
                          "snapshot.json", "cleaned_unflagged.csv"]}
    json.dump({"status": "ok" if ok else "partial", "fields": fields,
               "sources": [{"path": os.path.basename(a.input), "sha256": o_meta["sha256"]}],
               "changes": [], "uncertainty": uncertainty, "limits": fields["limits"],
               "anomalies": anomalies, "metrics": metrics},
              open(os.path.join(a.out, "draft.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("rows %d->%d consistent=%s report=%s" % (rows_in, rows_out, ok, os.path.join(a.out, "dq_report.md")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
