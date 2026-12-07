#!/usr/bin/env python3
"""自测：1 正例（6 条提纲 → 3 段正文）+ 2 负例（缺字数范围 / 引用不存在的记录条目）。"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "main.py")
OUT = os.path.join(HERE, "_out")
FORBIDDEN = ["可能存在其他未测量的混杂因素", "可能不具有普适性", "由于各种原因",
             "受限于客观条件", "众所周知", "在所有情况下"]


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
    return proc, data, out


def check_positive(result, out_dir):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}")
    text = result["result"].get("text", "")
    ledger = result["result"].get("claim_ledger", [])
    if len(ledger) != 6:
        problems.append(f"claim_ledger={len(ledger)}，期望 6")
    ids = {l["item_id"] for l in ledger}
    if ids != {"O1", "O2", "O3", "O4", "O5", "O6"}:
        problems.append(f"条目集合={sorted(ids)}")

    # 事实必须逐字进正文
    for frag in ("下降 2.4 分", "92%", "无显著差异", "单一中心", "多中心队列"):
        if frag not in text:
            problems.append(f"正文缺少事实片段：{frag}")

    # 待核实项不得写成发现
    unv = [l for l in ledger if l["type"] == "unverified"]
    if not unv:
        problems.append("缺 unverified 条目")
    for l in unv:
        if "未作评估" not in l["sentence"] or "尚待" not in l["sentence"]:
            problems.append(f"待核实项未按“未评估/尚待验证”表述：{l['sentence']}")
        if "本研究发现" in l["sentence"]:
            problems.append("待核实项被写成研究发现")

    found = [f for f in FORBIDDEN if f in text]
    if found:
        problems.append(f"正文出现禁用套话：{found}")

    sc = result["result"].get("self_check", {})
    if sc.get("forbidden_phrases_found"):
        problems.append("self_check 未清空禁用套话")
    if sc.get("invented_numbers"):
        problems.append(f"正文出现记录外数字：{sc['invented_numbers']}")
    if not sc.get("unverified_not_claimed_as_finding"):
        problems.append("self_check 未识别待核实项被写成发现")

    counts = result["result"].get("counts", {})
    lo, hi = counts.get("word_range", [0, 0])
    if not (lo <= counts.get("compact_chars", -1) <= hi):
        problems.append(f"字数 {counts.get('compact_chars')} 不在 {lo}-{hi}")
    if counts.get("paragraphs", 0) != 3:
        problems.append(f"段落数={counts.get('paragraphs')}，期望 3")

    # 每个论断都能回到提纲条目
    for l in ledger:
        if l["type"] in ("finding", "negative", "limitation") and not l.get("record_ref"):
            problems.append(f"{l['item_id']} 缺 record_ref")
        if not l.get("sentence"):
            problems.append(f"{l['item_id']} 缺渲染句")

    draft = os.path.join(out_dir, "draft.md")
    if not os.path.exists(draft):
        problems.append("未输出 draft.md")
    else:
        content = open(draft, encoding="utf-8").read()
        if content.strip() != text.strip():
            problems.append("draft.md 与 result.text 不一致")
    return problems


def check_blocked(result, code, needle):
    problems = []
    if result is None:
        return ["blocked 时也必须写出 result.json"]
    if result.get("status") != "blocked":
        problems.append(f"status={result.get('status')}")
    rs = result.get("reason")
    rs = rs if isinstance(rs, list) else [rs]
    if code not in [r.get("code") for r in rs if r]:
        problems.append(f"reason.code={[r.get('code') for r in rs if r]}")
    blob = json.dumps(result, ensure_ascii=False)
    if needle not in blob:
        problems.append(f"未指出具体缺项：{needle}")
    if result["result"].get("text"):
        problems.append("blocked 时不得产出正文")
    return problems


def main():
    failures = 0

    proc, result, out = run("positive")
    print("=== 正例 · 提纲 → 讨论正文（事实/限制/待验证/建议分区） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_positive(result, out)
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result, out = run("negative_missing_range")
    print("=== 负例 · 缺 style.word_range（必须拒绝） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "missing_required_field", "style.word_range")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result, out = run("negative_unknown_ref")
    print("=== 负例 · 提纲引用记录中不存在的 F9（必须拒绝） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "unknown_source_ref", "F9")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    print(f"结果: {3 - failures}/3 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
