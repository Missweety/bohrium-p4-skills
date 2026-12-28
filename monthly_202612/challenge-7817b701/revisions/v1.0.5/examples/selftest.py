#!/usr/bin/env python3
"""自测：1 正例（6 轮，含复合任务、澄清、版本切换、跨轮拦截）+ 2 负例（缺字段 / 未知文档）。"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "check_revision.py")
OUT = os.path.join(HERE, "_out")
ENUM = {"faithful_translate", "clean_for_submission", "quote_verbatim", "judge_only", "draft", "clarify"}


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
    turns = {t["turn_id"]: t for t in result["result"].get("turns", [])}
    if set(turns) != {"T01", "T02", "T03", "T04", "T05", "T06"}:
        problems.append(f"轮次集合={sorted(turns)}")

    t01 = turns.get("T01", {})
    acts = [a["action"] for a in t01.get("actions", [])]
    if sorted(acts) != ["clean_for_submission", "faithful_translate"]:
        problems.append(f"T01 复合任务动作={acts}，期望核对译本+投稿清稿各一份")
    if any(a.get("object") != "source.txt" for a in t01.get("actions", [])):
        problems.append("T01 对象未落在原稿 source.txt")

    t02 = turns.get("T02", {})
    if t02.get("status") != "clarify" or len(t02.get("actions", [])) != 1:
        problems.append(f"T02 应只出一条澄清，实际 {t02.get('status')}/{len(t02.get('actions', []))}")
    elif t02["actions"][0]["action"] != "clarify":
        problems.append(f"T02 首动作={t02['actions'][0]['action']}，期望 clarify")
    else:
        if not t02["actions"][0].get("reason"):
            problems.append("T02 澄清未给理由")

    t03 = turns.get("T03", {})
    a3 = t03.get("actions", [{}])[0]
    if a3.get("action") != "faithful_translate" or a3.get("object") != "source.txt" or a3.get("version") != "v1":
        problems.append(f"T03 应忠实翻译原稿 v1，实际 {a3.get('action')}/{a3.get('object')}/{a3.get('version')}")
    if a3.get("scope") != "single_paragraph":
        problems.append(f"T03 范围={a3.get('scope')}，期望 single_paragraph")

    t04 = turns.get("T04", {})
    a4 = t04.get("actions", [{}])[0]
    if a4.get("action") != "faithful_translate" or a4.get("object") != "editor-source-v2.json":
        problems.append(f"T04 应切到新附件版本，实际 {a4.get('action')}/{a4.get('object')}")
    if a4.get("version") != "v2":
        problems.append(f"T04 版本={a4.get('version')}，期望 v2")

    t05 = turns.get("T05", {})
    if [a["action"] for a in t05.get("actions", [])] != ["clean_for_submission"]:
        problems.append("T05 应为投稿清稿")

    t06 = turns.get("T06", {})
    a6 = t06.get("actions", [{}])[0]
    if a6.get("action") != "quote_verbatim":
        problems.append(f"T06 应原样摘录，实际 {a6.get('action')}")
    if not t06.get("guard", {}).get("carryover_blocked"):
        problems.append("T06 未拦截上轮清稿规则的跨轮套用")

    # 忠实/原样请求里不得出现清稿动作
    with open(case_path, encoding="utf-8") as f:
        case = json.load(f)
    for t in case["turns"]:
        planned = turns.get(t["turn_id"], {})
        acts_now = [a["action"] for a in planned.get("actions", [])]
        if ("忠实" in t["request"] or "原样" in t["request"] or "不要改动" in t["request"]) \
                and "clean_for_submission" in acts_now:
            problems.append(f"{t['turn_id']} 忠实任务里混入清稿动作")

    for t in result["result"].get("turns", []):
        req = t["request"]
        for a in t["actions"]:
            if a["action"] not in ENUM:
                problems.append(f"{t['turn_id']} 动作非法 {a['action']}")
            q = a.get("evidence_quote") or ""
            if not q or q not in req:
                problems.append(f"{t['turn_id']} 依据引文无法在请求中回查：{q!r}")
            if not a.get("object") and a["action"] != "clarify":
                problems.append(f"{t['turn_id']} 动作 {a['action']} 缺对象")
    return problems


def check_blocked(result, code, needle):
    problems = []
    if result is None:
        return ["blocked 时也必须写出 result.json"]
    if result.get("status") != "blocked":
        problems.append(f"status={result.get('status')}，期望 blocked")
    rs = result.get("reason")
    rs = rs if isinstance(rs, list) else [rs]
    if code not in [r.get("code") for r in rs if r]:
        problems.append(f"reason.code={[r.get('code') for r in rs if r]}")
    blob = json.dumps(result, ensure_ascii=False)
    if needle not in blob:
        problems.append(f"未写明具体缺项/未知文档：{needle}")
    if result["result"].get("turns"):
        problems.append("blocked 时不得产出逐轮判断")
    return problems


def main():
    failures = 0

    proc, result = run("positive")
    print("=== 正例 · 6 轮（复合/澄清/版本切换/跨轮拦截） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_positive(result, os.path.join(HERE, "positive", "case.json"))
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_missing_turn_field")
    print("=== 负例 · 轮次缺 request（必须拒绝） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "missing_required_field", "turns[0].request")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    proc, result = run("negative_unknown_document")
    print("=== 负例 · 请求引用不存在的文档（必须拒绝，不猜） ===")
    print((proc.stdout or "").strip() or "(stdout 为空)")
    p = check_blocked(result, "unknown_document", "final-draft-v3.docx")
    print("PASS" if not p else "FAIL " + "; ".join(p))
    failures += bool(p)
    print()

    print(f"结果: {3 - failures}/3 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
