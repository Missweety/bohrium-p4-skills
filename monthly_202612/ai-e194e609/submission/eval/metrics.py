#!/usr/bin/env python3
"""按体面 R1—R4 复算保真改写包的可机检项。

用法：python3 eval/metrics.py --out <结果目录> --case <case.json>
"""
from __future__ import annotations

import argparse
import json
import os
import sys

WEIGHTS = {"R1": 30, "R2": 25, "R3": 35, "R4": 10}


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
        for dim, ids in (("R1", ["numbers_conserved", "citations_conserved", "modals_conserved", "targets_complete"]),
                         ("R2", ["negations_conserved", "epistemic_not_weakened", "report_verb_kept", "fidelity_passed"]),
                         ("R3", ["real_change", "rule_cited", "goal_recorded", "scope_only_targets"]),
                         ("R4", ["outer_fields", "checklist_per_target", "no_change_reason"])):
            for cid in ids:
                add(dim, cid, False, "blocked：无可评结果")
        return checks

    reps = result.get("result", {}).get("replacements", [])
    edits = result.get("result", {}).get("edits", [])
    checklist = result.get("result", {}).get("fidelity_checklist", [])
    target_ids = {t.get("target_id") for t in case.get("targets", [])}

    add("R1", "numbers_conserved",
        all(c.get("numbers", {}).get("before") == c.get("numbers", {}).get("after") for c in checklist),
        "逐段数值前后对照")
    add("R1", "citations_conserved",
        all(c.get("citations", {}).get("before") == c.get("citations", {}).get("after") for c in checklist),
        "逐段引文前后对照")
    modals_ok = all(ch["ok"] for r in reps for ch in r.get("fidelity", {}).get("checks", [])
                    if ch.get("check_id") == "modals_conserved")
    add("R1", "modals_conserved", modals_ok, "义务情态词守恒")
    add("R1", "targets_complete", {r.get("target_id") for r in reps} == target_ids,
        f"replacements={sorted({r.get('target_id') for r in reps})} targets={sorted(target_ids)}")

    def all_checks_ok(cid):
        vals = [ch["ok"] for r in reps for ch in r.get("fidelity", {}).get("checks", [])
                if ch.get("check_id") == cid]
        return all(vals) if vals else True

    add("R2", "negations_conserved", all_checks_ok("negations_conserved"), "否定词守恒")
    add("R2", "epistemic_not_weakened", all_checks_ok("epistemic_not_weakened"), "认识情态未削弱")
    add("R2", "report_verb_kept", all_checks_ok("report_verb_kept"), "报道动词保留")
    add("R2", "fidelity_passed",
        all(r.get("fidelity", {}).get("passed") for r in reps if r.get("verdict") == "replaced"),
        "replaced 目标保真总检")

    replaced = [r for r in reps if r.get("verdict") == "replaced"]
    add("R3", "real_change", all(r.get("after") != r.get("before") for r in replaced) and bool(replaced),
        f"真实替换 {len(replaced)} 段")
    add("R3", "rule_cited", bool(edits) and all(e.get("rule_id") and e.get("rationale") for e in edits),
        f"edits={len(edits)}")
    add("R3", "goal_recorded", all(r.get("edit_goal") for r in reps), "逐段 edit_goal")
    add("R3", "scope_only_targets", {e.get("target_id") for e in edits} <= target_ids,
        f"edits 目标集合 ⊆ 输入目标集合")

    outer = ["case_id", "result", "evidence", "status", "uncertainties"]
    add("R4", "outer_fields", all(k in result for k in outer), f"缺失={[k for k in outer if k not in result]}")
    add("R4", "checklist_per_target", len(checklist) == len(case.get("targets", [])),
        f"checklist={len(checklist)} targets={len(case.get('targets', []))}")
    add("R4", "no_change_reason",
        all((r.get("reason") or {}).get("code") for r in reps if r.get("verdict") == "no_change"),
        "no_change 均有原因码")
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
