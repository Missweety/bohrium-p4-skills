#!/usr/bin/env python3
"""自测：1 正例（4 目标）+ 2 负例（缺字段 / 保真断裂必须回退）。

真实执行 scripts/main.py；负例断言“被拒绝”或“被标为不改”，并检查原因码。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "main.py")
OUT = os.path.join(HERE, "_out")


def run(case_dir):
    out = os.path.join(OUT, case_dir)
    os.makedirs(out, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, ENTRY, os.path.join(HERE, case_dir, "case.json"), "--out", out],
        capture_output=True, text=True)
    path = os.path.join(out, "result.json")
    data = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    return proc, data


def check_positive(result):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}，期望 success")
    reps = {r["target_id"]: r for r in result["result"].get("replacements", [])}
    if set(reps) != {"E01", "E02", "E03", "E04"}:
        problems.append(f"目标集合={sorted(reps)}")

    e01 = reps.get("E01", {})
    if e01.get("verdict") != "replaced":
        problems.append(f"E01 verdict={e01.get('verdict')}，期望 replaced")
    else:
        if "12%" not in e01["after"]:
            problems.append("E01 改写后丢失数值 12%")
        if "值得注意的是" in e01["after"]:
            problems.append("E01 强调导入语未清理")
        if {e["rule_id"] for e in e01["rules"]} != {"A01", "A03"}:
            problems.append(f"E01 规则={[e['rule_id'] for e in e01['rules']]}")
        if e01["fidelity"]["passed"] is not True:
            problems.append("E01 保真核对未通过")

    e02 = reps.get("E02", {})
    if e02.get("verdict") != "replaced" or "42" not in e02.get("after", ""):
        problems.append("E02 未按要求改写或丢失数值 42")
    if e02.get("verdict") == "replaced" and "具有一定的" in e02["after"]:
        problems.append("E02 冗余量词未压缩")

    e03 = reps.get("E03", {})
    if e03.get("verdict") != "no_change" or (e03.get("reason") or {}).get("code") != "no_rule_matched":
        problems.append(f"E03 应原样保留，实际 {e03.get('verdict')}/{(e03.get('reason') or {}).get('code')}")
    if e03.get("after") != e03.get("before"):
        problems.append("E03 声明不改却改动了文本")

    e04 = reps.get("E04", {})
    if (e04.get("reason") or {}).get("code") != "locked_paragraph":
        problems.append(f"E04 锁定段未生效：{(e04.get('reason') or {}).get('code')}")

    for tid, r in reps.items():
        if r["verdict"] == "replaced":
            if r["after"] == r["before"]:
                problems.append(f"{tid} 声明已替换但文本未变（空操作）")
            nums_b = sorted(t for t in r["fidelity"]["before"]["numbers"])
            nums_a = sorted(t for t in r["fidelity"]["after"]["numbers"])
            if nums_b != nums_a:
                problems.append(f"{tid} 数值不守恒 {nums_b} -> {nums_a}")

    edits = result["result"].get("edits", [])
    if len(edits) < 2:
        problems.append(f"edits 仅 {len(edits)} 条")
    for e in edits:
        for key in ("edit_id", "target_id", "rule_id", "before_fragment", "after_fragment", "rationale"):
            if key not in e:
                problems.append(f"edit 缺字段 {key}")
                break
        if e.get("before_fragment") == e.get("after_fragment"):
            problems.append(f"{e.get('edit_id')} 前后片段相同，不是真实改动")
    if len(result["result"].get("fidelity_checklist", [])) != 4:
        problems.append("保真核对表条目数不为 4")
    return problems


def check_no_change(result, code):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") == "blocked":
        return ["应输出不改而非 blocked"]
    reps = result["result"].get("replacements", [])
    if len(reps) != 1:
        problems.append(f"replacements={len(reps)}")
        return problems
    r = reps[0]
    if r.get("verdict") != "no_change":
        problems.append(f"verdict={r.get('verdict')}，期望 no_change")
    if (r.get("reason") or {}).get("code") != code:
        problems.append(f"reason.code={(r.get('reason') or {}).get('code')}，期望 {code}")
    if r.get("after") != r.get("before"):
        problems.append("回退后文本仍被改动")
    if code == "fidelity_break" and "numbers_conserved" not in (r["reason"].get("failed_checks") or []):
        problems.append("未指出数值不守恒")
    return problems


def check_blocked(result, code):
    problems = []
    if result is None:
        return ["blocked 时也必须写出 result.json"]
    if result.get("status") != "blocked":
        problems.append(f"status={result.get('status')}，期望 blocked")
    rs = result.get("reason")
    codes = [r.get("code") for r in rs] if isinstance(rs, list) else [rs.get("code") if rs else None]
    if code not in codes:
        problems.append(f"reason.code={codes}")
    fields = []
    for r in (rs if isinstance(rs, list) else [rs]):
        fields += (r or {}).get("fields") or []
    if "targets[0].target_id" not in fields:
        problems.append(f"未写明缺失字段，实际 {fields}")
    if result["result"].get("replacements"):
        problems.append("blocked 时不得产出替换稿")
    return problems


def main():
    failures = 0

    proc, result = run("positive")
    print("=== 正例 · 4 个目标段替换与保真核对 ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_positive(result)
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_fidelity")
    print("=== 负例 · 改写会使数值不守恒（必须标为不改） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_no_change(result, "fidelity_break")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_missing_field")
    print("=== 负例 · 目标缺 target_id（必须拒绝） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "missing_required_field")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    total = 3
    print(f"结果: {total - failures}/{total} 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
