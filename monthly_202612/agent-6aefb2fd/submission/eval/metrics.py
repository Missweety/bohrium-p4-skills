#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--dir examples/_out/positive]

只读：不 import scripts/pipeline.py，不修改产物，不联网。
Welch t 的 difference/se/df/t 由本脚本从源 CSV 重新计算，不复用入口代码。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIR = os.path.join(ROOT, "examples", "_out", "positive")
ARTIFACTS = ("report.md", "figure.png", "results-table.csv", "statistics.json",
             "change-log.json", "cleaned.csv", "snapshot.json")
TOL = 1e-6


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def welch(g1, g2):
    n1, n2 = len(g1), len(g2)
    m1, m2 = sum(g1) / n1, sum(g2) / n2
    v1 = sum((x - m1) ** 2 for x in g1) / (n1 - 1)
    v2 = sum((x - m2) ** 2 for x in g2) / (n2 - 1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    diff = m1 - m2
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    return diff, se, df, diff / se


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    base = os.path.normpath(args.dir)
    out = os.path.join(base, "output")
    source = os.path.join(base, "input", "case", "data.csv")
    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        add("result_present", False, "缺少 %s" % result_path)
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    result = load(result_path)

    add("result_status", result.get("status") == "success",
        "result.json:status=%r（期望 success）" % result.get("status"))

    case_path = os.path.join(base, "input", "case", "case.json")
    contract = load(case_path).get("output_contract", {}).get("fields", []) if os.path.exists(case_path) else []
    missing = [k for k in contract if result.get(k) is None]
    add("contract_fields", bool(contract) and not missing,
        "case.json:output_contract.fields=%s；result.json 缺 %s" % (contract, missing or "无"))
    add("case_id_consistency", result.get("case_id") == "synth-ms-001",
        "result.json:case_id=%r（夹具 case_id=synth-ms-001）" % result.get("case_id"))

    absent = [n for n in ARTIFACTS if not os.path.exists(os.path.join(out, n))]
    add("artifacts_present", not absent,
        "产出目录缺=%s（应有 %d 个）" % (absent or "无", len(ARTIFACTS)))

    png = os.path.join(out, "figure.png")
    if os.path.exists(png):
        with open(png, "rb") as f:
            magic = f.read(8)
        add("figure_png_valid", magic == b"\x89PNG\r\n\x1a\n" and os.path.getsize(png) > 4096,
            "figure.png=%d 字节，PNG 签名=%s" % (os.path.getsize(png), magic == b"\x89PNG\r\n\x1a\n"))
    else:
        add("figure_png_valid", False, "缺少 %s" % png)

    stats = result.get("statistics") or {}
    ok_recompute = False
    evidence = "缺少 statistics 或源数据"
    if os.path.exists(source) and stats:
        groups = {}
        with open(source, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    groups.setdefault(row.get("treatment", ""), []).append(float(row.get("biomass")))
                except (TypeError, ValueError):
                    continue
        names = stats.get("groups") or []
        if len(names) == 2 and all(groups.get(n) for n in names):
            diff, se, df, t = welch(groups[names[0]], groups[names[1]])
            same = (abs(diff - stats.get("difference", 0)) <= TOL
                    and abs(se - stats.get("se", 0)) <= TOL
                    and abs(df - stats.get("df", 0)) <= TOL * 10
                    and abs(t - stats.get("t", 0)) <= TOL * 10)
            ok_recompute = same
            evidence = ("源表重算 diff=%.6f se=%.6f df=%.4f t=%.4f；"
                        "记录 diff=%r se=%r df=%r t=%r"
                        % (diff, se, df, t, stats.get("difference"), stats.get("se"),
                           stats.get("df"), stats.get("t")))
        else:
            evidence = "statistics.groups 与源表分组不匹配（groups=%r）" % (names,)
    add("statistics_recompute", ok_recompute, evidence)

    ci = stats.get("ci95") or []
    add("ci_contains_estimate",
        len(ci) == 2 and ci[0] < ci[1] and ci[0] <= stats.get("difference", 0) <= ci[1],
        "ci95=%r，difference=%r" % (ci, stats.get("difference")))

    p = stats.get("p", -1)
    ci_excludes_zero = len(ci) == 2 and (ci[0] > 0 or ci[1] < 0)
    add("p_consistent_with_ci",
        0 <= p <= 1 and ((p < 0.05) == ci_excludes_zero),
        "p=%r；ci95=%r（区间是否不含 0=%s）" % (p, ci, ci_excludes_zero))

    table = os.path.join(out, "results-table.csv")
    if os.path.exists(table):
        with open(table, encoding="utf-8-sig", newline="") as f:
            rows = {r.get("metric"): r.get("value") for r in csv.DictReader(f)}
        add("results_table_traceable",
            rows.get("method") == "Welch t" and rows.get("n") == str(stats.get("n")),
            "results-table.csv:method=%r, n=%r（statistics.n=%r）"
            % (rows.get("method"), rows.get("n"), stats.get("n")))
    else:
        add("results_table_traceable", False, "缺少 %s" % table)

    report = os.path.join(out, "report.md")
    text = open(report, encoding="utf-8").read() if os.path.exists(report) else ""
    add("report_mentions_method", "Welch" in text and "p" in text.lower(),
        "report.md=%d 字符，含 Welch=%s" % (len(text), "Welch" in text))

    snapshot = os.path.join(out, "snapshot.json")
    if os.path.exists(snapshot) and os.path.exists(source):
        digest = hashlib.sha256(open(source, "rb").read()).hexdigest()
        add("snapshot_hash", digest in json.dumps(load(snapshot)),
            "源数据 sha256=%s 是否记录在 snapshot.json=%s"
            % (digest[:16], digest in json.dumps(load(snapshot))))
    else:
        add("snapshot_hash", False, "缺少 snapshot.json 或源数据")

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
