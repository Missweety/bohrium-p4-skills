#!/usr/bin/env python3
"""按 rubric 独立复算一次综述/趋势结果：不 import 被测脚本，只读产物。

  python3 eval/metrics.py
  python3 eval/metrics.py --out OUT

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
REQUIRED = ("case_id", "status", "mode", "research_product", "evidence_matrix",
            "screening", "counts", "checks", "uncertainty", "limits")
STATUS_ENUM = ("ok", "success", "partial", "blocked")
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
    add("partial_has_limits",
        res.get("status") != "partial" or bool((res.get("limits") or "").strip()),
        "%s:status=%s limits=%r" % (res_path, res.get("status"), (res.get("limits") or "")[:120]))

    matrix = res.get("evidence_matrix") or []
    bad = [m.get("source_id") for m in matrix
           if not (m.get("source_id") and m.get("file") and m.get("title"))]
    add("matrix_rows_locatable", bool(matrix) and not bad,
        "%s:evidence_matrix=%d 行，缺 source_id/file/title 的=%s"
        % (res_path, len(matrix), bad[:3] or "none"))
    add("matrix_rows_have_year_flag",
        all("has_year" in m and "has_fulltext" in m for m in matrix) if matrix else False,
        "%s:evidence_matrix 行是否都带 has_year/has_fulltext=%s"
        % (res_path, all("has_year" in m for m in matrix)))

    screening = res.get("screening") or {}
    counts = res.get("counts") or {}
    included = screening.get("included") or []
    excluded = screening.get("excluded") or []
    add("screening_closure",
        counts.get("included") == len(included) == len(matrix),
        "%s:counts.included=%s screening.included=%d matrix=%d"
        % (res_path, counts.get("included"), len(included), len(matrix)))
    add("exclusion_has_reason",
        all((e.get("reasons") or e.get("reason")) for e in excluded) if excluded else True,
        "%s:screening.excluded=%d 条，缺 reasons 的=%d"
        % (res_path, len(excluded),
           sum(1 for e in excluded if not (e.get("reasons") or e.get("reason")))))
    add("criteria_recorded", bool(screening.get("criteria")),
        "%s:screening.criteria=%s" % (res_path, sorted((screening.get("criteria") or {}).keys())))

    quoted = [(m, q) for m in matrix for q in (m.get("quotes") or [])]
    bad_quote = []
    for m, q in quoted:
        text = ""
        try:
            with open(m.get("file") or "", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            bad_quote.append(m.get("source_id"))
            continue
        if not q.get("quote") or q["quote"].strip() not in text:
            bad_quote.append(m.get("source_id"))
    add("quotes_verbatim", not bad_quote,
        "%s:evidence_matrix 引文条数=%d，与源文件不匹配的=%s（抽取式结果为 0 条）"
        % (res_path, len(quoted), bad_quote[:3] or "none"))

    metrics = (res.get("checks") or {}).get("metrics") or {}
    add("internal_checks_all_true", bool(metrics) and all(metrics.values()),
        "%s:checks.metrics 失败项=%s" % (res_path, [k for k, v in metrics.items() if not v] or "无"))

    for name in ("report.md", "matrix.csv", "screening.csv"):
        add("deliverable_%s" % name, os.path.exists(os.path.join(a.out, name)),
            os.path.join(a.out, name))
    add("matrix_csv_rows_match",
        len(csv_rows(os.path.join(a.out, "matrix.csv"))) == len(matrix),
        "%s:matrix.csv=%d 行 vs result.json evidence_matrix=%d"
        % (a.out, len(csv_rows(os.path.join(a.out, "matrix.csv"))), len(matrix)))

    rq = res.get("research_product") or {}
    add("question_echoed", bool(rq.get("question")),
        "%s:research_product.question=%r" % (res_path, rq.get("question")))
    add("no_invented_trends",
        res.get("mode") != "review" or not rq.get("trends"),
        "%s:mode=%r research_product.trends=%r" % (res_path, res.get("mode"), rq.get("trends")))

    authored = {k: v for k, v in res.items() if k not in ("sources", "evidence_matrix")}
    hits = ABS_PATH.findall(json.dumps(authored, ensure_ascii=False))
    add("no_absolute_host_paths", not hits,
        "%s（排除 sources/evidence_matrix 的输入路径回显）中主机绝对路径前缀=%s"
        % (res_path, sorted(set(hits)) or "none"))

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
