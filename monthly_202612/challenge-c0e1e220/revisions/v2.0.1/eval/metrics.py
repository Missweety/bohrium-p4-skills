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
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIR = os.path.join(ROOT, "examples", "_out", "positive")
FORBIDDEN = ("完全相同", "无差异", "处理无效", "证明无效")
TOL_MEAN = 0.02
TOL_SD = 0.01


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def to_num(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    base = os.path.normpath(args.dir)
    out = os.path.join(base, "output")
    work = os.path.join(base, "work")
    source = os.path.join(base, "case", "data.csv")
    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        add("result_present", False, "缺少 %s" % result_path)
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    result = load(result_path)
    metrics = result.get("metrics") or {}

    add("result_status", result.get("status") == "ok",
        "result.json:status=%r（期望 ok）" % result.get("status"))

    contract = load(os.path.join(work, "contract.json")).get("contract") or {}
    names = contract.get("fields") if isinstance(contract, dict) else None
    names = names if isinstance(names, list) else []
    missing = [n for n in names if result.get(n) is None]
    add("contract_fields", bool(names) and not missing,
        "work/contract.json:fields=%s；result.json 缺 %s" % (names, missing or "无"))

    add("case_id_consistency", result.get("case_id") == "synth-stat-001",
        "result.json:case_id=%r（夹具 case_id=synth-stat-001）" % result.get("case_id"))

    table_path = os.path.join(out, "stat_results.csv")
    report_path = os.path.join(out, "report.md")
    for name, path in (("stat_results.csv", table_path), ("report.md", report_path),
                       ("stat_report.json", os.path.join(out, "stat_report.json"))):
        add("%s_present" % name.replace(".", "_"), os.path.exists(path), path)
    if not (os.path.exists(table_path) and os.path.exists(source)):
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    with open(table_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    with open(source, encoding="utf-8-sig", newline="") as f:
        raw = list(csv.DictReader(f))
    values = {}
    for r in raw:
        v = to_num(r.get("biomass"))
        if v is not None:
            values.setdefault(r.get("treatment", ""), []).append(v)
    total = sum(len(v) for v in values.values())
    table_n = sum(int(r["n"]) for r in rows if str(r.get("n", "")).strip().isdigit())
    add("n_total_matches_source",
        metrics.get("n_total") == total == table_n,
        "metrics.n_total=%r；源表可解析观测=%d；stat_results.csv Σn=%d"
        % (metrics.get("n_total"), total, table_n))

    bad = []
    for r in rows:
        group = r.get("group")
        if group not in values:
            bad.append("%s: 组不在源表" % group)
            continue
        vals = values[group]
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1) if len(vals) > 1 else 0.0
        if abs(float(r["mean"]) - mean) > TOL_MEAN:
            bad.append("%s: mean %s vs 重算 %.4f" % (group, r["mean"], mean))
        if abs(float(r["sd"]) - var ** 0.5) > TOL_SD:
            bad.append("%s: sd %s vs 重算 %.4f" % (group, r["sd"], var ** 0.5))
        if int(r["n"]) != len(vals):
            bad.append("%s: n %s vs 重算 %d" % (group, r["n"], len(vals)))
    add("descriptives_recompute", not bad,
        "stat_results.csv 逐组用源表重算 mean/sd/n；不一致=%s" % (bad or "无"))

    add("method_recorded", bool(str(metrics.get("method") or "").strip()),
        "metrics.method=%r" % metrics.get("method"))
    effect = metrics.get("effect_size")
    add("effect_size_present", bool(effect),
        "metrics.effect_size=%r（多组需 η²/ω²/ε² 之一）" % (effect,))
    add("report_numbers_traced", (metrics.get("checks") or {}).get("report_numbers_traced") is True,
        "metrics.checks.report_numbers_traced=%r" % (metrics.get("checks") or {}).get("report_numbers_traced"))

    text = open(report_path, encoding="utf-8").read() if os.path.exists(report_path) else ""
    hits = [w for w in FORBIDDEN
            if any(w in line and "≠" not in line and "不等于" not in line
                   for line in text.splitlines())]
    add("no_forbidden_phrasing", not hits,
        "report.md 出现禁止句式=%s（以“≠/不等于”作否定说明的行不算）" % (hits or "无"))
    add("p_value_format", "p=0.000" not in text and "p = 0.000" not in text,
        "report.md 不得出现 p=0.000（实际%s出现）" % ("未" if "p=0.000" not in text else ""))

    add("anomalies_field_present", isinstance(result.get("anomalies"), list),
        "result.json:anomalies 类型=%s" % type(result.get("anomalies")).__name__)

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
