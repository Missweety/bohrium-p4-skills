#!/usr/bin/env python3
"""按 rubric 独立复算一次可行性与创新性评估：不 import 被测脚本，只读产物。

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
REQUIRED = ("case_id", "status", "problem_statement", "scope", "sources", "screening",
            "reason_codes", "evidence_matrix", "novelty", "feasibility", "conflicts",
            "gaps", "uncertainty", "limits", "validation")
STATUS_ENUM = ("ok", "partial", "blocked")
HOST_PREFIX = "/%s/" % "|".join(("Users", "home", "private"))  # 拼出来，避免包内出现主机绝对路径字面量
ABS_PATH = re.compile(r"(" + HOST_PREFIX + r"|[A-Za-z]:\\\\)")
MATRIX_COLS = ("source_id", "title", "year", "comparability", "task", "method",
               "data", "evaluation", "conclusion", "file", "locator")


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

    sources = res.get("sources") or []
    screening = res.get("screening") or []
    add("every_source_screened", len(sources) == len(screening) and bool(screening),
        "%s:sources=%d screening=%d" % (res_path, len(sources), len(screening)))

    codes = res.get("reason_codes") or {}
    outside = [d.get("reason_code") for d in screening if d.get("reason_code") not in codes]
    add("reason_codes_in_dict", bool(codes) and not outside,
        "%s:reason_codes=%d 个，字典外码=%s" % (res_path, len(codes), outside[:3] or "none"))

    matrix = res.get("evidence_matrix") or []
    bad_locator = [m.get("source_id") for m in matrix if not (m.get("file") and m.get("locator"))]
    add("matrix_rows_locator", bool(matrix) and not bad_locator,
        "%s:evidence_matrix=%d 行，缺 file/locator 的=%s"
        % (res_path, len(matrix), bad_locator[:3] or "none"))
    invented = [m.get("source_id") for m in matrix
                if any(m.get(k) in (None, "") for k in ("task", "method", "data", "evaluation", "conclusion"))
                and not (m.get("not_reported") or [])]
    add("matrix_gaps_marked_not_reported", not invented,
        "%s:缺字段却未标 not_reported 的行=%s" % (res_path, invented[:3] or "none"))

    checks_list = (res.get("validation") or {}).get("checks") or []
    failed = [c.get("check") for c in checks_list if not c.get("pass")]
    add("internal_checks_pass", bool(checks_list) and not failed,
        "%s:validation.checks=%d 项，失败=%s" % (res_path, len(checks_list), failed or "无"))

    novelty = res.get("novelty") or []
    bad_novelty = [n for n in novelty if n.get("global_claim") or not n.get("scope")]
    add("novelty_scoped", not bad_novelty,
        "%s:novelty=%d 条，缺 scope 或声称全局首创的=%d"
        % (res_path, len(novelty), len(bad_novelty)))
    add("novelty_not_invented",
        bool(novelty) or any("未自行编造" in str(x) for x in res.get("limits") or []),
        "%s:novelty=%d 条；limits 是否声明未编造创新点=%s"
        % (res_path, len(novelty), any("未自行编造" in str(x) for x in res.get("limits") or [])))

    feas = res.get("feasibility") or {}
    add("feasibility_premises_stated",
        bool(feas.get("conclusion")) and
        (feas.get("conclusion") == "unknown" or bool(feas.get("premises"))),
        "%s:feasibility.conclusion=%r premises=%d"
        % (res_path, feas.get("conclusion"), len(feas.get("premises") or [])))

    if res.get("status") == "blocked":
        add("blocked_explained",
            bool(res.get("limits")) and not matrix and feas.get("conclusion") == "unknown",
            "%s:limits=%d 条, matrix=%d 行, feasibility=%r"
            % (res_path, len(res.get("limits") or []), len(matrix), feas.get("conclusion")))
    else:
        add("partial_has_limits",
            res.get("status") != "partial" or bool(res.get("limits")),
            "%s:status=%s limits=%d 条" % (res_path, res.get("status"), len(res.get("limits") or [])))

    for name in ("report.md", "evidence_matrix.csv", "novelty.csv", "conflicts.csv",
                 "feasibility.csv", "run_manifest.json"):
        add("deliverable_%s" % name, os.path.exists(os.path.join(a.out, name)),
            os.path.join(a.out, name))
    rows = csv_rows(os.path.join(a.out, "evidence_matrix.csv"))
    add("csv_matrix_columns",
        bool(rows) and all(c in rows[0] for c in MATRIX_COLS),
        "%s:evidence_matrix.csv 表头=%s" % (a.out, list(rows[0].keys()) if rows else "空"))
    add("csv_matches_json", len(rows) == len(matrix),
        "%s:evidence_matrix.csv=%d 行 vs json=%d" % (a.out, len(rows), len(matrix)))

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
