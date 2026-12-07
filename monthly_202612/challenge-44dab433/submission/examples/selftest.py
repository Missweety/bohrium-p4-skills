#!/usr/bin/env python3
"""自测：1 正例（清 3 处、保 1 句）+ 2 负例（研究记录缺字段 / 有据限定必须保留）。"""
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


def check_positive(result, case_path):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}")
    with open(case_path, encoding="utf-8") as f:
        case = json.load(f)
    src = "\n".join(p["text"] for p in case["draft"]["paragraphs"])
    text = result["result"].get("text", "")

    rules = [e["rule_id"] for e in result["result"]["edits"]]
    for want in ("D01", "D03", "D06"):
        if want not in rules:
            problems.append(f"未触发规则 {want}，实际 {rules}")
    for e in result["result"]["edits"]:
        if not e.get("basis"):
            problems.append(f"{e.get('edit_id')} 缺依据")
        if e["before_fragment"] not in src:
            problems.append(f"{e['edit_id']} 的删除片段无法在原文回查")
        if e["after_fragment"] != "":
            problems.append(f"{e['edit_id']} 期望删除，实际改为「{e['after_fragment']}」")

    for gone in ("局限性", "未测量的混杂因素", "未来仍需要更多大样本研究"):
        if gone in text:
            problems.append(f"冗余表达未清理：{gone}")
    for keep in ("2.4 分", "1.1 分", "样本仅来自单一中心", "未观察到严重不良事件", "不能排除偶然波动"):
        if keep not in text:
            problems.append(f"必要信息丢失：{keep}")

    prot = result["result"].get("protected", [])
    if not prot:
        problems.append("阴性结果句未被登记为保护")
    elif not any("未观察到严重不良事件" in p["sentence"] for p in prot):
        problems.append("保护句集合中没有阴性结果句")
    else:
        for p in prot:
            if not p.get("record_ref"):
                problems.append("保护句缺少研究记录引用")

    paras = {p["para_id"]: p for p in result["result"]["paragraphs"]}
    if paras.get("D3", {}).get("status") != "removed":
        problems.append(f"D3 期望整段删除，实际 {paras.get('D3', {}).get('status')}")
    if paras.get("D1", {}).get("after") != case["draft"]["paragraphs"][0]["text"]:
        problems.append("D1 事实段被改动")

    counts = result["result"].get("counts", {})
    if counts.get("protected", 0) < 1:
        problems.append(f"counts.protected={counts.get('protected')}")
    return problems


def check_blocked(result, code, field):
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
    if field not in fields:
        problems.append(f"未写明缺失字段 {field}，实际 {fields}")
    if result["result"].get("edits"):
        problems.append("blocked 时不得产出改稿")
    return problems


def check_protected(result):
    problems = []
    if result is None:
        return ["result.json 未生成"]
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}")
    if result["result"].get("edits"):
        problems.append(f"有据限定被误删，edits={result['result']['edits']}")
    text = result["result"].get("text", "")
    if "非随机设计" not in text:
        problems.append("必要设计边界被删除")
    prot = result["result"].get("protected", [])
    if not prot:
        problems.append("未登记保护句")
    else:
        refs = [r for p in prot for r in p.get("record_ref", [])]
        if not any(r.get("item") == "非随机设计" for r in refs):
            problems.append(f"保护依据未指向研究记录，实际 {refs}")
    return problems


def main():
    failures = 0

    proc, result = run("positive")
    print("=== 正例 · 清理无据退让并保留阴性结果 ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_positive(result, os.path.join(HERE, "positive", "case.json"))
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_missing_record")
    print("=== 负例 · 研究记录缺 reported_limitations（必须拒绝） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "missing_required_field", "research_record.reported_limitations")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_protected_limitation")
    print("=== 负例 · 有据的设计限制（必须保留，不可删） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_protected(result)
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    print(f"结果: {3 - failures}/3 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
