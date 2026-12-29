"""result.json 组装与写出。

字段为最小集：status / outputs / issues_summary / checks / notes。
官方未公布 result.json 的字段定义，本文件不声称与官方一致，见 references/result-schema.md。
"""
from __future__ import annotations

import json

ISSUE_TYPES = ("meta_warning", "series_missing", "low_coverage", "near_color",
               "frame_from_meta", "data_out_of_range", "other")

STATUSES = ("success", "partial", "blocked")

# 官方字段未确认：换契约时只改这张表 + write()，其余逻辑不动
FIELD_MAP = {
    "status": "status",
    "reason": "reason",
    "outputs": "outputs",
    "issues_summary": "issues_summary",
    "issues": "issues",
    "checks": "checks",
    "notes": "notes",
    "detected": "detected",
}


def issue(type_, severity, detail, evidence=""):
    if type_ not in ISSUE_TYPES:
        type_ = "other"
    if severity not in ("info", "warn", "error"):
        severity = "warn"
    return {"type": type_, "severity": severity, "detail": detail, "evidence": evidence}


def summarize(issues):
    by_type = {}
    by_sev = {}
    for it in issues:
        by_type[it["type"]] = by_type.get(it["type"], 0) + 1
        by_sev[it["severity"]] = by_sev.get(it["severity"], 0) + 1
    return {"total": len(issues), "by_type": by_type, "by_severity": by_sev}


def write(path, status, reason, outputs, issues, checks, notes, detected):
    if status not in STATUSES:
        status = "partial"
    source = {
        "status": status,
        "reason": reason,
        "outputs": outputs,
        "issues_summary": summarize(issues),
        "issues": issues,
        "checks": checks,
        "notes": notes,
        "detected": detected,
    }
    payload = {FIELD_MAP[k]: v for k, v in source.items()}
    payload["schema_note"] = "字段未经官方样例确认；status 取值 success/partial/blocked 为本包约定"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    return payload
