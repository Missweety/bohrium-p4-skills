#!/usr/bin/env python3
"""按 R1—R4 复算“去除冗余防御性表达”包的可机检项。

用法：python3 eval/metrics.py --out <结果目录> --case <case.json>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

WEIGHTS = {"R1": 40, "R2": 30, "R3": 20, "R4": 10}
NUM = re.compile(r"\d+(?:\.\d+)?")
BAD_PUNCT = re.compile(r"[，,]{2,}|[。！？；][，,]|[，,][。！？；]")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_case(path):
    if os.path.isdir(path):
        for name in ("case.json", "input.json"):
            p = os.path.join(path, name)
            if os.path.exists(p):
                return load(p)
    return load(path)


def check(result, case):
    checks = []

    def add(dim, cid, ok, detail):
        checks.append({"dim": dim, "id": cid, "ok": bool(ok), "detail": detail})

    if result.get("status") == "blocked":
        for dim, ids in (("R1", ["edits_present", "fragment_traceable", "rule_cited", "no_same_root_dup"]),
                         ("R2", ["numbers_preserved", "limitations_kept", "negative_kept", "protected_logged"]),
                         ("R3", ["record_check_written", "no_fabrication", "cleanup_ok"]),
                         ("R4", ["text_complete", "paragraph_status", "outer_fields"])):
            for cid in ids:
                add(dim, cid, False, "blocked：无可评结果")
        return checks

    edits = result["result"].get("edits", [])
    prot = result["result"].get("protected", [])
    text = result["result"].get("text", "")
    src = "\n".join(p["text"] for p in case["draft"]["paragraphs"])

    add("R1", "edits_present", bool(edits) or any("未发现可安全清理" in (u.get("note") or "")
                                                  for u in result.get("uncertainties", [])),
        f"edits={len(edits)}")
    bad = [e["edit_id"] for e in edits if e.get("before_fragment") not in src]
    add("R1", "fragment_traceable", not bad, f"不可回查={bad}")
    add("R1", "rule_cited", all(e.get("rule_id") and e.get("basis") for e in edits), f"edits={len(edits)}")
    frags = [e.get("before_fragment") for e in edits]
    add("R1", "no_same_root_dup", len(frags) == len(set(frags)), f"重复片段={len(frags) - len(set(frags))}")

    src_nums, out_nums = set(NUM.findall(src)), set(NUM.findall(text))
    add("R2", "numbers_preserved", src_nums <= out_nums, f"原稿={sorted(src_nums)} 修订={sorted(out_nums)}")

    rec = case["research_record"]
    lims = [x for x in rec.get("reported_limitations", []) if x in src]
    lost = [x for x in lims if x not in text]
    add("R2", "limitations_kept", not lost, f"原文出现但修订稿缺失={lost}")
    negs = [x for x in rec.get("negative_findings", []) if x in src]
    lost_n = [x for x in negs if x not in text]
    add("R2", "negative_kept", not lost_n, f"缺失={lost_n}")
    add("R2", "protected_logged", bool(prot) and all(p.get("record_ref") for p in prot),
        f"protected={len(prot)}")

    add("R3", "record_check_written", all(e.get("record_check") for e in edits), "逐条核对结论")
    # 修订句应为原句删减（去标点后为原句子序列）
    def is_subsequence(a, b):
        it = iter(b)
        return all(ch in it for ch in a)

    bad_fab = []
    for p in result["result"].get("paragraphs", []):
        a = re.sub(r"\s", "", p.get("after", ""))
        b = re.sub(r"\s", "", p.get("before", ""))
        if a and not is_subsequence(a, b):
            bad_fab.append(p["para_id"])
    add("R3", "no_fabrication", not bad_fab, f"疑似新增内容={bad_fab}")
    add("R3", "cleanup_ok", not BAD_PUNCT.search(text), "无残留重复标点")

    add("R4", "text_complete", bool(text.strip()), f"字符数={len(text)}")
    ok_status = all((p.get("status") == "removed") == (p.get("after") == "")
                    for p in result["result"].get("paragraphs", []))
    add("R4", "paragraph_status", ok_status, "status 与 after 一致")
    outer = ["case_id", "result", "evidence", "status", "uncertainties"]
    add("R4", "outer_fields", all(k in result for k in outer),
        f"缺失={[k for k in outer if k not in result]}")
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", required=True)
    args = ap.parse_args()

    out = args.out
    if os.path.isdir(out):
        out = os.path.join(out, "result.json")
    result = load(out)
    case = read_case(args.case)
    checks = check(result, case)

    scores, total = {}, 0.0
    for dim in ("R1", "R2", "R3", "R4"):
        sub = [c for c in checks if c["dim"] == dim]
        ratio = sum(1 for c in sub if c["ok"]) / len(sub) if sub else 0.0
        scores[dim] = round(WEIGHTS[dim] * ratio, 2)
        total += scores[dim]
        for c in sub:
            print(f"[{'PASS' if c['ok'] else 'FAIL'}] {dim}.{c['id']}: {c['detail']}")

    print()
    print(json.dumps({"scores": scores, "R": round(total, 2), "status": result.get("status")},
                     ensure_ascii=False, indent=2))
    return 1 if any(not c["ok"] for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
