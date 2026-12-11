#!/usr/bin/env python3
"""自测：1 正例（6 候选）+ 2 负例（缺字段 / 锚点不匹配）。

真实执行 scripts/main.py，不做 mock；负例必须被拒绝（status=blocked）并写明原因。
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

EXPECT = {
    "C01-1": "revise",   # 通用开场铺垫
    "C01-2": "revise",   # 强调导入语
    "C01-3": "keep",     # 正式定义 + 数值阈值
    "C01-4": "revise",   # 模糊归属，无引文
    "C01-5": "keep",     # 方法顺序 + 锁定段
    "C01-6": "keep",     # 比较句但有统计量与引文落点
}
CASES = [
    ("正例 · 医学综述候选二元判断", "positive", None),
    ("负例 · 候选缺 candidate_id", "negative_missing_field", "missing_required_field"),
    ("负例 · 候选文本无法逐字定位", "negative_anchor_mismatch", "candidate_anchor_not_found"),
]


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


def check_positive(case, result):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}，期望 success")
    js = result.get("result", {}).get("judgments", [])
    got = {j["candidate_id"]: j["verdict"] for j in js}
    if set(got) != set(EXPECT):
        problems.append(f"候选集合={sorted(got)}，期望 {sorted(EXPECT)}")
    for cid, want in EXPECT.items():
        if got.get(cid) != want:
            problems.append(f"{cid} 判为 {got.get(cid)}，期望 {want}")
    for j in js:
        if j["verdict"] == "revise":
            if j.get("boundary", {}).get("type") != "clean_only" or not j["boundary"].get("items"):
                problems.append(f"{j['candidate_id']} 修改项未写明必须保留的内容")
        else:
            if j.get("boundary", {}).get("type") != "protect" or not j["boundary"].get("items"):
                problems.append(f"{j['candidate_id']} 保留项未写明保护对象")
        if not j.get("evidence", {}).get("basis"):
            problems.append(f"{j['candidate_id']} 缺少可回查依据")
        if j.get("text_unchanged") is not True:
            problems.append(f"{j['candidate_id']} 未声明未改写原文")
    # 不改写原文：judgments 内不得出现 after / replacement 字段
    for j in js:
        for banned in ("after", "replacement", "rewritten"):
            if banned in j:
                problems.append(f"{j['candidate_id']} 出现改写字段 {banned}")
    if result.get("result", {}).get("edits") != []:
        problems.append("本题不改写原文，edits 应为空数组")

    # 证据必须能在原稿逐字回查
    paras = {}
    with open(os.path.join(HERE, case, "case.json"), encoding="utf-8") as f:
        src = json.load(f)
    for p in src["manuscript"]:
        paras[p["para_id"]] = p["text"]
    for e in result.get("evidence", []):
        if e["quote"] not in paras.get(e["para_id"], ""):
            problems.append(f"{e['candidate_id']} 的引文无法在原稿定位")
        start, end = e["char_span"]
        if paras[e["para_id"]][start:end] != e["quote"]:
            problems.append(f"{e['candidate_id']} 的字符区间与引文不一致")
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
        problems.append(f"reason.code={codes}，期望包含 {code}")
    if result.get("result", {}).get("judgments"):
        problems.append("blocked 时不得产出判断")
    if code == "missing_required_field":
        fields = [r.get("fields") for r in (rs if isinstance(rs, list) else [rs])]
        flat = [x for f in fields if f for x in f]
        if "candidates[0].candidate_id" not in flat:
            problems.append(f"未写明缺失字段，实际 {flat}")
    return problems


def main():
    failures = 0
    for title, case, code in CASES:
        proc, result = run(case)
        print(f"=== {title} ===")
        print((proc.stdout or "").strip() or "(stdout 为空)")
        problems = check_positive(case, result) if code is None else check_blocked(result, code)
        print("PASS" if not problems else "FAIL " + "; ".join(problems))
        failures += bool(problems)
        print()
    total = len(CASES)
    print(f"结果: {total - failures}/{total} 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
