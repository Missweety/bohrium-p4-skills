#!/usr/bin/env python3
"""按 rubric 独立复算一次证据综述结果：不 import 被测脚本，只读产物。

  python3 eval/metrics.py
  python3 eval/metrics.py --out OUT

退出码：全部通过 0，否则 1。evidence 给出文件路径 + 字段名。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive")
REQUIRED = ("case_id", "status", "answer", "evidence", "uncertainty", "limits")
STATUS_ENUM = ("ok", "partial", "blocked", "refused")
TAG = re.compile(r"E\d+[a-z]?")
HOST_PREFIX = "/%s/" % "|".join(("Users", "home", "private"))  # 拼出来，避免包内出现主机绝对路径字面量
ABS_PATH = re.compile(r"(" + HOST_PREFIX + r"|[A-Za-z]:\\\\)")


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        add("result_exists", False, "%s 不存在（先跑 python3 examples/selftest.py）" % res_path)
        return report(checks)
    res = load(res_path)

    missing = [k for k in REQUIRED if k not in res]
    add("result_schema", not missing, "%s 缺字段=%s" % (res_path, missing or "无"))
    add("status_enum", res.get("status") in STATUS_ENUM,
        "%s:status=%r" % (res_path, res.get("status")))
    answer = res.get("answer") or ""
    add("answer_is_synthesis_length", len(answer) >= 120,
        "%s:answer 长度=%d（综述体要求 ≥120）" % (res_path, len(answer)))
    add("answer_carries_anchors", bool(TAG.findall(answer)),
        "%s:answer 中的 [E..] 锚点=%s" % (res_path, TAG.findall(answer)[:5] or "none"))

    evidence = res.get("evidence") or []
    field_missing = [e for e in evidence
                     if not all(e.get(k) for k in ("claim_id", "source_path", "locator", "quote"))]
    add("evidence_rows_complete", bool(evidence) and not field_missing,
        "%s:evidence=%d 条，缺字段的=%d" % (res_path, len(evidence), len(field_missing)))

    rank = load(os.path.join(a.out, "evidence_rank.json"), {}) or {}
    known = {str(r.get("id")) for r in rank.get("ranked") or [] if r.get("id")}
    eids = {str(e.get("claim_id")) for e in evidence}
    add("evidence_ids_in_rank", bool(known) and eids <= known,
        "%s:evidence[].claim_id 不在 evidence_rank.ranked 中的=%s"
        % (res_path, sorted(eids - known)[:4] or "none"))
    unknown_tags = [t for t in set(TAG.findall(answer)) if known and t not in known]
    add("answer_tags_resolvable", not unknown_tags,
        "%s:answer 中无法解析的锚点=%s" % (res_path, unknown_tags[:4] or "none"))

    qc = load(os.path.join(a.out, "quote_check.json"), {}) or {}
    add("quote_check_pass", qc.get("verdict") == "pass" and qc.get("failed") == 0,
        "%s:quote_check.verdict=%s failed=%s"
        % (os.path.join(a.out, "quote_check.json"), qc.get("verdict"), qc.get("failed")))

    audit = load(os.path.join(a.out, "report_audit.json"), {}) or {}
    add("report_audit_pass", audit.get("verdict") == "pass" and not audit.get("errors"),
        "%s:report_audit.verdict=%s errors=%s"
        % (os.path.join(a.out, "report_audit.json"), audit.get("verdict"),
           (audit.get("errors") or [])[:3] or "none"))
    add("report_audit_sections_complete", len(audit.get("sections_found") or []) == 8,
        "%s:report_audit.sections_found=%s"
        % (os.path.join(a.out, "report_audit.json"), len(audit.get("sections_found") or [])))

    gaps = [str(g) for g in rank.get("gaps") or []]
    blob = answer + " " + json.dumps(res.get("uncertainty") or [], ensure_ascii=False)
    unreported = [g for g in gaps if g not in blob]
    add("gaps_declared", not unreported,
        "%s:evidence_rank.gaps=%s 未在 answer/uncertainty 中出现的=%s"
        % (os.path.join(a.out, "evidence_rank.json"), gaps or "none", unreported or "none"))

    add("partial_has_uncertainty_and_limits",
        res.get("status") != "partial" or
        (bool(res.get("uncertainty")) and bool((res.get("limits") or "").strip())),
        "%s:status=%s, uncertainty=%d 条, limits 非空=%s"
        % (res_path, res.get("status"), len(res.get("uncertainty") or []),
           bool((res.get("limits") or "").strip())))

    hits = ABS_PATH.findall(json.dumps(res, ensure_ascii=False))
    add("no_absolute_host_paths", not hits,
        "%s 中出现的主机绝对路径前缀=%s" % (res_path, sorted(set(hits)) or "none"))

    return report(checks)


def report(checks):
    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: %s" % ", ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
