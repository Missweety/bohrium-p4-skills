#!/usr/bin/env python3
"""eval/metrics.py —— 从输出 SVG 文本重算文字修正与双语排版维度。

不信任 result.json：重新解析 figure.svg 的每个 <text>，按标签逐行对账
（含 µ / ° / ² / ± 等符号），并比对图形几何与非目标文字是否被动过。

用法：
    python3 eval/metrics.py --case <case.json|目录> --out <输出目录> [--json]
退出码：0 全过 / 1 有未过项或不一致 / 2 用例无法解析。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import checks as checksmod          # noqa: E402
import labels as labelmod           # noqa: E402

REQUIRED_RESULT_FIELDS = ("case_id", "status", "outputs", "checks")


def compare_with_result(outdir: str, results) -> list:
    notes = []
    path = os.path.join(outdir, "result.json")
    if not os.path.isfile(path):
        return ["result.json 缺失：平台无法读取交付元数据"]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as exc:
        return ["result.json 不是合法 JSON: %s" % exc]
    for field in REQUIRED_RESULT_FIELDS:
        if field not in payload:
            notes.append("result.json 缺少必填字段: %s" % field)
    if payload.get("status") == "blocked":
        notes.append("result.json 标记为 blocked: %s"
                     % json.dumps(payload.get("reason"), ensure_ascii=False))
    declared = {item.get("id"): item.get("pass") for item in payload.get("checks", [])}
    for item in results:
        if item["id"] not in declared:
            notes.append("result.json 未登记检查项: %s" % item["id"])
        elif bool(declared[item["id"]]) != bool(item["pass"]):
            notes.append("结论与重算不一致: %s（result.json=%s, 重算=%s）"
                         % (item["id"], declared[item["id"]], item["pass"]))
    for out in payload.get("outputs", []):
        rel_path = out.get("path")
        if rel_path and not os.path.isfile(os.path.join(outdir, rel_path)):
            notes.append("result.json 声明的产物不存在: %s" % rel_path)
    return notes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="重算文字修正与双语排版维度")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    try:
        spec, _, _ = labelmod.load_case(args.case)
    except labelmod.LabelError as exc:
        print("BLOCKED %s: %s" % (exc.code, exc.detail))
        return 2

    results = checksmod.run_checks(spec, args.out)
    notes = compare_with_result(args.out, results)
    passed = [r for r in results if r["pass"]]
    failed = [r for r in results if not r["pass"]]
    ok = not failed and not notes

    if args.json:
        print(json.dumps({"case_id": spec["case_id"], "language_mode": spec["language_mode"],
                          "checks": results, "consistency_notes": notes,
                          "passed": len(passed), "total": len(results),
                          "verdict": "pass" if ok else "fail"}, ensure_ascii=False, indent=2))
    else:
        print("case_id=%s mode=%s" % (spec["case_id"], spec["language_mode"]))
        for item in results:
            print("%s  %-22s [%s] %s" % ("PASS" if item["pass"] else "FAIL",
                                         item["id"], item["dimension"], item["name"]))
            if not item["pass"]:
                print("      evidence: %s" % json.dumps(item["evidence"], ensure_ascii=False)[:600])
        for note in notes:
            print("WARN  %s" % note)
        print("summary: %d/%d checks passed, verdict=%s"
              % (len(passed), len(results), "pass" if ok else "fail"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
