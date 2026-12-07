#!/usr/bin/env python3
"""独立复算一次 run_case 的输出（不 import 被测脚本），按 eval/rubric.json 给 pass/fail + 证据。

  python3 eval/metrics.py --out examples/_out/positive \
      [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读，不修改输出，不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

STATUS_ENUM = ("ok", "success", "partial", "blocked", "refused")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="run_case.py 的输出目录")
    ap.add_argument("--case", help="本次运行的 case.json（用于核对 known_relevant 分母）")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    rp = os.path.join(args.out, "result.json")
    res = load(rp)
    check("result_json_exists", res is not None, rp)
    if res is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    check("status_enum", res.get("status") in STATUS_ENUM,
          "result.json:status=%r" % res.get("status"))
    check("case_id_present", bool(res.get("case_id")), "result.json:case_id=%r" % res.get("case_id"))

    ranked = res.get("ranked_candidates") or []
    dedup = res.get("dedup_summary") or {}
    merged = dedup.get("merged_records")
    check("ranked_count_equals_merged",
          merged is not None and len(ranked) == merged,
          "ranked_candidates=%d vs dedup_summary.merged_records=%r" % (len(ranked), merged))

    bad_loc = [r.get("title") for r in ranked
               if not (r.get("source") or {}).get("file") or not (r.get("source") or {}).get("row")]
    check("every_ranked_has_locator", not bad_loc,
          "缺 source.file/row 的条目：%s" % (bad_loc[:5] or "无"))

    bad_score = [r.get("title") for r in ranked
                 if abs(sum((r.get("score_parts") or {}).values()) - r.get("score", 0)) >= 1e-6]
    check("score_decomposable", not bad_score,
          "score_parts 之和≠score 的条目：%s" % (bad_score[:5] or "无"))

    considered = [r["rank"] for r in ranked if r.get("decision") != "exclude"]
    excluded = [r["rank"] for r in ranked if r.get("decision") == "exclude"]
    layered = (not considered or not excluded or max(considered) < min(excluded))
    check("rank_layered_by_decision", layered,
          "保留/待定最大 rank=%s，排除最小 rank=%s"
          % (max(considered) if considered else "n/a", min(excluded) if excluded else "n/a"))

    dedup_ok = (dedup.get("input_records") or 0) >= (dedup.get("merged_records") or 0) > 0
    check("dedup_count_consistent", dedup_ok,
          "input_records=%r, merged_records=%r"
          % (dedup.get("input_records"), dedup.get("merged_records")))

    recall = res.get("recall_check") or {}
    if args.case and os.path.exists(args.case):
        case = load(args.case, {}) or {}
        known = case.get("known_relevant") or case.get("screening_criteria", {}).get("known_relevant") or []
        if isinstance(known, str):
            known = [known]
        if known:
            expect = round((recall.get("hit_at_k") or 0) / len(known), 3)
            check("recall_denominator_from_known",
                  recall.get("recall_at_k") is not None
                  and abs((recall.get("recall_at_k") or 0) - expect) < 1e-9,
                  "recall_at_k=%r, hit_at_k=%r / known_total=%d"
                  % (recall.get("recall_at_k"), recall.get("hit_at_k"), len(known)))
        else:
            check("recall_denominator_from_known", recall.get("recall_at_k") is None,
                  "题面未给 known_relevant，recall_at_k 应为 null，实际 %r"
                  % recall.get("recall_at_k"))

    csv_path = os.path.join(args.out, "ranked_candidates.csv")
    rows = []
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    check("ranked_csv_matches_json",
          len(rows) == len(ranked) and (not rows or set(rows[0]) >=
                                       {"rank", "decision", "score", "title"}),
          "ranked_candidates.csv 行数=%d, 列=%s" % (len(rows), list(rows[0]) if rows else []))

    md = os.path.join(args.out, "screening_report.md")
    body = ""
    if os.path.exists(md):
        with open(md, encoding="utf-8") as fh:
            body = fh.read()
    check("report_has_review_sections",
          all(k in body for k in ("结论", "排序", "复核口径")),
          "screening_report.md 段落关键字")

    validation = (res.get("validation") or {}).get("checks") or []
    check("validation_all_pass",
          bool(validation) and all(c.get("pass") for c in validation),
          "result.json:validation.checks 共 %d 项，失败=%s"
          % (len(validation), [c.get("check") for c in validation if not c.get("pass")]))

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
