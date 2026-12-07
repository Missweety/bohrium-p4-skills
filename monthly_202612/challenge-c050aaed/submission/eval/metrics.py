#!/usr/bin/env python3
"""按 rubric 独立复算一次批注沉淀结果：不 import 被测脚本，只读产物。

  python3 eval/metrics.py
  python3 eval/metrics.py --out OUT --case CASE.json

退出码：全部通过 0，否则 1。evidence 给出文件路径 + 字段名。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive")
DEFAULT_CASE = os.path.join(ROOT, "examples", "case.json")
STATUS_ENUM = ("ok", "partial", "blocked")
HOST_PREFIX = "/%s/" % "|".join(("Users", "home", "private"))  # 拼出来，避免包内出现主机绝对路径字面量
ABS_PATH = re.compile(r"(" + HOST_PREFIX + r"|[A-Za-z]:\\\\)")


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--case", default=DEFAULT_CASE)
    a = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        add("result_exists", False, "%s 不存在（先跑 python3 examples/selftest.py）" % res_path)
        return report(checks)
    res = load(res_path)
    case = load(a.case, {}) or {}
    required = (case.get("output_contract") or {}).get("required") or []

    missing = [k for k in required if k not in res]
    add("contract_required_present", not missing,
        "%s:output_contract.required 缺字段=%s（%s）"
        % (a.case, missing or "无", res_path))
    add("status_enum", res.get("status") in STATUS_ENUM,
        "%s:status=%r" % (res_path, res.get("status")))

    anns = res.get("annotations") or []
    bad_locator = [a_.get("annotation_id") for a_ in anns
                   if not (a_.get("doc_id") and (a_.get("page") or a_.get("source_ref")))]
    add("annotations_have_locator", bool(anns) and not bad_locator,
        "%s:annotations=%d 条，缺 doc_id/page/source_ref 的=%s"
        % (res_path, len(anns), bad_locator[:3] or "none"))
    bad_type = [a_.get("annotation_id") for a_ in anns if not a_.get("type")]
    add("annotations_have_type", not bad_type,
        "%s:annotations[].type 缺失=%s" % (res_path, bad_type[:3] or "none"))

    fabricated = [a_.get("annotation_id") for a_ in anns
                  if (a_.get("anchor") or {}).get("status") == "exact"
                  and (a_.get("anchor") or {}).get("start") is None]
    add("exact_anchor_has_char_range", not fabricated,
        "%s:annotations[].anchor.status=exact 但无 start 的=%s" % (res_path, fabricated[:3] or "none"))

    aq = res.get("anchor_quality") or {}
    counts = aq.get("counts") or {}
    total_with_quote = sum(counts.values())
    add("anchor_counts_consistent", total_with_quote == aq.get("with_quote"),
        "%s:anchor_quality.counts 合计=%d, with_quote=%s"
        % (res_path, total_with_quote, aq.get("with_quote")))

    notes = res.get("notes") or []
    unsupported = [n.get("note_id") for n in notes
                   if not (n.get("support") or n.get("annotation_ids"))]
    add("notes_have_support", bool(notes) and not unsupported,
        "%s:notes=%d 条，无支撑的=%s" % (res_path, len(notes), unsupported[:3] or "none"))
    fake_support = [n.get("note_id") for n in notes for s in n.get("support") or []
                    if not (s.get("annotation_id") and (s.get("page") or s.get("anchor_status")))]
    add("support_rows_locatable", not fake_support,
        "%s:notes[].support 缺 annotation_id/page 的=%s" % (res_path, fake_support[:3] or "none"))

    links = res.get("links") or []
    bad_links = [l for l in links if l.get("accepted") and not (l.get("basis") or l.get("reason"))]
    add("accepted_links_have_basis", not bad_links,
        "%s:links=%d 条，接受但无依据的=%d" % (res_path, len(links), len(bad_links)))

    sres = res.get("search_results") or []
    bad_hits = [r for r in sres if not (r.get("note_id") and r.get("query"))]
    add("search_results_locatable", bool(sres) and not bad_hits,
        "%s:search_results=%d 条，缺 note_id/query 的=%d" % (res_path, len(sres), len(bad_hits)))

    checks_list = (res.get("validation") or {}).get("checks") or []
    failed = [c.get("check") for c in checks_list if not c.get("pass")]
    add("internal_checks_pass", checks_list and not failed,
        "%s:validation.checks 失败项=%s" % (res_path, failed or "无"))
    add("no_silent_drop_check_present",
        any(c.get("check") == "no_silent_drop" for c in checks_list),
        "%s:validation.checks 是否含 no_silent_drop=%s"
        % (res_path, any(c.get("check") == "no_silent_drop" for c in checks_list)))

    reached = (res.get("failures_recovery") or {}).get("skipped") or []
    add("skipped_rows_have_reason",
        all((s.get("reason") or s.get("recovery")) for s in reached) if reached else True,
        "%s:failures_recovery.skipped=%d 条，缺 reason 的=%d"
        % (res_path, len(reached), sum(1 for s in reached if not (s.get("reason") or s.get("recovery")))))

    ann_csv = csv_rows(os.path.join(a.out, "annotations.csv"))
    note_csv = csv_rows(os.path.join(a.out, "notes.csv"))
    add("csv_matches_json", len(ann_csv) == len(anns) and len(note_csv) == len(notes),
        "%s:annotations.csv=%d 行 vs json %d；notes.csv=%d 行 vs json %d"
        % (a.out, len(ann_csv), len(anns), len(note_csv), len(notes)))

    blob = json.dumps(res, ensure_ascii=False)
    hits = ABS_PATH.findall(blob)
    add("no_absolute_host_paths", not hits,
        "%s 中出现的主机绝对路径前缀=%s" % (res_path, sorted(set(hits)) or "none"))

    add("partial_matches_needs_review",
        (res.get("status") == "partial") == bool((aq.get("needs_review") or 0) > 0),
        "%s:status=%s, anchor_quality.needs_review=%s"
        % (res_path, res.get("status"), aq.get("needs_review")))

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
