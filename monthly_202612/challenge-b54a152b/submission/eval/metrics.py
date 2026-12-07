#!/usr/bin/env python3
"""按 R1—R4 复算讨论起草包的可机检项。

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


def check(result, case, out_dir):
    checks = []

    def add(dim, cid, ok, detail):
        checks.append({"dim": dim, "id": cid, "ok": bool(ok), "detail": detail})

    if result.get("status") == "blocked":
        for dim, ids in (("R1", ["no_forbidden", "unverified_not_defect", "no_unfounded_hedge"]),
                         ("R2", ["limitations_present", "negative_present", "numbers_preserved"]),
                         ("R3", ["claims_traced", "no_invented_numbers", "strength_kept"]),
                         ("R4", ["within_range", "structure", "draft_file"])):
            for cid in ids:
                add(dim, cid, False, "blocked：无可评结果")
        return checks

    text = result["result"].get("text", "")
    ledger = result["result"].get("claim_ledger", [])
    sc = result["result"].get("self_check", {})
    counts = result["result"].get("counts", {})

    add("R1", "no_forbidden", not sc.get("forbidden_phrases_found"),
        f"命中={sc.get('forbidden_phrases_found')}")
    unv = [l for l in ledger if l.get("type") == "unverified"]
    ok_unv = all("未作评估" in l["sentence"] and "尚待" in l["sentence"]
                 and "本研究发现" not in l["sentence"] for l in unv)
    add("R1", "unverified_not_defect", ok_unv, f"unverified={len(unv)}")
    add("R1", "no_unfounded_hedge", not sc.get("forbidden_phrases_found"), "禁用清单为空")

    def rec_text(l):
        return l.get("record_text") or ""

    lims = [l for l in ledger if l.get("type") == "limitation"]
    add("R2", "limitations_present", all(rec_text(l) and rec_text(l) in text for l in lims) and bool(lims),
        f"limitations={len(lims)}")
    negs = [l for l in ledger if l.get("type") == "negative"]
    add("R2", "negative_present", all(rec_text(l) and rec_text(l) in text for l in negs) if negs else True,
        f"negative={len(negs)}")
    missing_nums = []
    for l in ledger:
        if l.get("type") in ("finding", "negative", "limitation"):
            for n in NUM.findall(rec_text(l)):
                if n not in text:
                    missing_nums.append(f"{l['item_id']}:{n}")
    add("R2", "numbers_preserved", not missing_nums, f"未保留的记录数值={missing_nums}")

    facts = [l for l in ledger if l.get("type") in ("finding", "negative", "limitation")]
    add("R3", "claims_traced", all(l.get("record_ref") for l in facts), f"事实类={len(facts)}")
    add("R3", "no_invented_numbers", not sc.get("invented_numbers"),
        f"记录外数字={sc.get('invented_numbers')}")
    add("R3", "strength_kept", not re.search(r"充分证明|证实|必然|普遍适用", text), "无抬高力度措辞")

    add("R4", "within_range", bool(counts.get("within_range")), f"counts={counts.get('chars')} 范围={counts.get('word_range')}")
    add("R4", "structure", bool(result["result"].get("paragraphs")), f"段落={len(result['result'].get('paragraphs', []))}")
    draft = os.path.join(out_dir, "draft.md")
    same = os.path.exists(draft) and open(draft, encoding="utf-8").read().strip() == text.strip()
    add("R4", "draft_file", same, f"draft.md 存在={os.path.exists(draft)}")
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", required=True)
    args = ap.parse_args()

    result = load(os.path.join(args.out, "result.json"))
    case = read_case(args.case)
    checks = check(result, case, args.out)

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
