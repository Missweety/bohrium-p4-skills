#!/usr/bin/env python3
"""eval/metrics.py —— 从产物重新计算题面评分维度，输出 pass/fail + 证据。

与入口脚本的区别：这里**不信任** result.json 的自述。
它会从 <out>/style_profile.json 重建样式配置，再按产物文件（SVG 属性、PNG 像素）
重算全部检查项，并与 result.json 里登记的结论做一致性比对。

用法：
    python3 eval/metrics.py --case <case.json|目录> --out <输出目录>
    python3 eval/metrics.py --case ... --out ... --json      # 机器可读
退出码：0 全过 / 1 有未通过项或与 result.json 不一致 / 2 参数或环境错误。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import checks as checksmod          # noqa: E402
import spec as specmod              # noqa: E402
import style as stylemod            # noqa: E402

REQUIRED_RESULT_FIELDS = ("case_id", "status", "outputs", "checks")


def recompute(case_path: str, outdir: str, strict_color: bool = False):
    spec, _, _ = specmod.load_case(case_path)
    profile_path = os.path.join(outdir, "style_profile.json")
    profile_source = "recomputed-from-case"
    if os.path.isfile(profile_path):
        profile = stylemod.profile_from_file(profile_path)
        profile_source = "rebuilt-from-style_profile.json"
        spec = stylemod.spec_from_profile(spec, profile)
    else:
        profile = stylemod.resolve_profile(spec)
    results = checksmod.run_checks(spec, profile, outdir, strict_color=strict_color)
    return spec, profile, results, profile_source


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
        notes.append("result.json 标记为 blocked: %s" % json.dumps(payload.get("reason"), ensure_ascii=False))
    declared = {item.get("id"): item.get("pass") for item in payload.get("checks", [])}
    for item in results:
        if item["id"] not in declared:
            notes.append("result.json 未登记检查项: %s" % item["id"])
        elif bool(declared[item["id"]]) != bool(item["pass"]):
            notes.append("检查项结论与重算不一致: %s（result.json=%s, 重算=%s）"
                         % (item["id"], declared[item["id"]], item["pass"]))
    for out in payload.get("outputs", []):
        rel_path = out.get("path")
        if rel_path and not os.path.isfile(os.path.join(outdir, rel_path)):
            notes.append("result.json 声明的产物不存在: %s" % rel_path)
    return notes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="重算系列图风格统一的评分维度")
    parser.add_argument("--case", required=True, help="case.json 或包含它的目录")
    parser.add_argument("--out", required=True, help="入口脚本的输出目录")
    parser.add_argument("--strict-color", action="store_true")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    try:
        spec, profile, results, profile_source = recompute(
            args.case, args.out, strict_color=args.strict_color)
    except specmod.SpecError as exc:
        print("BLOCKED %s: %s" % (exc.code, exc.detail))
        return 2

    notes = compare_with_result(args.out, results)
    passed = [r for r in results if r["pass"]]
    failed = [r for r in results if not r["pass"]]
    ok = not failed and not notes

    if args.json:
        print(json.dumps({
            "case_id": spec["case_id"],
            "profile_source": profile_source,
            "profile_id": profile.get("profile_id"),
            "checks": results,
            "consistency_notes": notes,
            "passed": len(passed),
            "total": len(results),
            "verdict": "pass" if ok else "fail",
        }, ensure_ascii=False, indent=2))
    else:
        print("case_id=%s profile=%s" % (spec["case_id"], profile_source))
        for item in results:
            print("%s  %-26s [%s] %s" % ("PASS" if item["pass"] else "FAIL",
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
