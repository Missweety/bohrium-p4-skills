#!/usr/bin/env python3
"""按 eval/rubric.json 复算可机检的 R1—R4，并打印逐项证据。

用法：python3 eval/metrics.py --out <结果目录> --case <case.json>
只报告可定位事实；语义正确性不在本脚本的判断范围内。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

WEIGHTS = {"R1": 50, "R2": 25, "R3": 15, "R4": 10}
BANNED_REWRITE_KEYS = ("after", "replacement", "rewritten")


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
        for dim, ids in (("R1", ["coverage", "binary", "counts"]),
                         ("R2", ["function", "basis", "traceable"]),
                         ("R3", ["boundary_type", "boundary_items", "no_rewrite"]),
                         ("R4", ["outer_fields", "handling_prefix", "scope_respected"])):
            for cid in ids:
                add(dim, cid, False, "blocked：无可评结果")
        return checks

    js = result.get("result", {}).get("judgments", [])
    cand_ids = [c.get("candidate_id") for c in case.get("candidates", []) if isinstance(c, dict)]
    got_ids = [j.get("candidate_id") for j in js]
    add("R1", "coverage", sorted(got_ids) == sorted(cand_ids) and len(set(got_ids)) == len(got_ids),
        f"judgments={len(got_ids)} candidates={len(cand_ids)} 去重后={len(set(got_ids))}")
    verdicts = {j.get("verdict") for j in js}
    add("R1", "binary", verdicts <= {"revise", "keep"} and bool(verdicts), f"verdicts={sorted(verdicts)}")
    counts = result.get("result", {}).get("counts", {})
    add("R1", "counts", counts.get("total") == len(js)
        and counts.get("revise") == sum(1 for j in js if j.get("verdict") == "revise"),
        f"counts={counts} 实际 revise={sum(1 for j in js if j.get('verdict') == 'revise')}")

    funcs = [j.get("context_function", "") for j in js]
    add("R2", "function", all(isinstance(f, str) and len(f) >= 8 for f in funcs),
        f"过短功能描述={sum(1 for f in funcs if len(f or '') < 8)}")
    add("R2", "basis", all(j.get("evidence", {}).get("basis") for j in js), "逐条 basis 非空")

    paras = {p["para_id"]: p["text"] for p in case.get("manuscript", [])}
    bad = []
    for e in result.get("evidence", []):
        text = paras.get(e.get("para_id"), "")
        if e.get("quote") not in text:
            bad.append(f"{e.get('candidate_id')}:quote_not_found")
            continue
        s, t = e.get("char_span", [0, 0])
        if text[s:t] != e.get("quote"):
            bad.append(f"{e.get('candidate_id')}:span_mismatch")
    add("R2", "traceable", not bad and bool(result.get("evidence")), f"异常={bad}")

    type_ok = all((j.get("verdict") == "revise" and j.get("boundary", {}).get("type") == "clean_only")
                  or (j.get("verdict") == "keep" and j.get("boundary", {}).get("type") == "protect")
                  for j in js)
    add("R3", "boundary_type", type_ok, "revise→clean_only / keep→protect")
    add("R3", "boundary_items", all(j.get("boundary", {}).get("items") for j in js), "逐条 boundary.items 非空")
    has_rewrite = any(k in j for j in js for k in BANNED_REWRITE_KEYS)
    add("R3", "no_rewrite", result.get("result", {}).get("edits") == [] and not has_rewrite,
        f"edits={result.get('result', {}).get('edits')} 改写字段={has_rewrite}")

    outer = ["case_id", "result", "evidence", "status", "uncertainties"]
    add("R4", "outer_fields", all(k in result for k in outer),
        f"缺失={[k for k in outer if k not in result]}")
    prefix_ok = all((j.get("verdict") == "revise" and str(j.get("handling", "")).startswith("修改："))
                    or (j.get("verdict") == "keep" and str(j.get("handling", "")).startswith("保留："))
                    for j in js)
    add("R4", "handling_prefix", prefix_ok, "revise→修改： / keep→保留：")
    add("R4", "scope_respected", len(js) == len(cand_ids), f"judgments={len(js)} candidates={len(cand_ids)}")
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", required=True)
    args = ap.parse_args()

    out_dir = args.out
    if os.path.isdir(out_dir):
        out_dir = os.path.join(out_dir, "result.json")
    result = load(out_dir)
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
    print(json.dumps({"scores": scores, "R": round(total, 2),
                      "status": result.get("status")}, ensure_ascii=False, indent=2))
    failed = [c for c in checks if not c["ok"]]
    if failed:
        print(f"未通过检查 {len(failed)} 项", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
