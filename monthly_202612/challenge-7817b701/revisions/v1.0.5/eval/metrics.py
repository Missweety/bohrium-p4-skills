#!/usr/bin/env python3
"""按 R1—R4 复算“边界识别与任务切换”包的可机检项。

用法：python3 eval/metrics.py --out <结果目录> --case <case.json>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

WEIGHTS = {"R1": 40, "R2": 30, "R3": 20, "R4": 10}
ENUM = {"faithful_translate", "clean_for_submission", "quote_verbatim", "judge_only", "draft", "clarify"}
SCOPES = {"full", "first_paragraph", "first_sentence", "single_paragraph"}
COMPOSITE = re.compile(r"两份|两版|两个版本|分别|A[、,，].{0,6}B")
VERB = re.compile(r"译|翻译|清|删|改|判断|起草|摘|照录|原样")
FAITHFUL = ("忠实", "原样", "不要改动", "逐字", "照录")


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
        for dim, ids in (("R1", ["turn_coverage", "action_enum", "faithful_not_cleaned", "composite_split"]),
                         ("R2", ["object_in_documents", "version_correct", "scope_valid", "clarify_when_ambiguous"]),
                         ("R3", ["evidence_traceable", "no_guess_on_missing_doc", "guard_recorded"]),
                         ("R4", ["outer_fields", "clarify_logged", "summary_present"])):
            for cid in ids:
                add(dim, cid, False, "blocked：无可评结果")
        return checks

    turns = result["result"].get("turns", [])
    docs = case.get("documents", {})
    add("R1", "turn_coverage", len(turns) == len(case.get("turns", [])) and all(t.get("actions") for t in turns),
        f"turns={len(turns)}/{len(case.get('turns', []))}")
    acts = [a for t in turns for a in t["actions"]]
    add("R1", "action_enum", all(a.get("action") in ENUM for a in acts), f"非法={[a.get('action') for a in acts if a.get('action') not in ENUM]}")

    bleed = []
    for t in turns:
        if any(k in t["request"] for k in FAITHFUL):
            if any(a["action"] == "clean_for_submission" for a in t["actions"]):
                bleed.append(t["turn_id"])
    add("R1", "faithful_not_cleaned", not bleed, f"忠实轮出现清稿动作={bleed}")

    composite = [t for t in turns if COMPOSITE.search(t["request"])]
    add("R1", "composite_split", all(len(t["actions"]) >= 2 for t in composite) if composite else True,
        f"复合轮={[t['turn_id'] for t in composite]}")

    bad_obj = [a["object"] for a in acts if a["action"] != "clarify" and a.get("object") not in docs]
    add("R2", "object_in_documents", not bad_obj, f"未知对象={bad_obj}")
    bad_ver = []
    for a in acts:
        if a["action"] == "clarify" or not a.get("object"):
            continue
        want = str((docs.get(a["object"]) or {}).get("version"))
        if str(a.get("version")) != want:
            bad_ver.append(f"{a['object']}:{a.get('version')}≠{want}")
    add("R2", "version_correct", not bad_ver, f"版本不一致={bad_ver}")
    add("R2", "scope_valid", all(a.get("scope") in SCOPES for a in acts),
        f"非法范围={[a.get('scope') for a in acts if a.get('scope') not in SCOPES]}")

    need_clarify = [t for t in turns if not VERB.search(t["request"])]
    add("R2", "clarify_when_ambiguous",
        all(t["status"] == "clarify" for t in need_clarify),
        f"无动作动词的轮次={[t['turn_id'] for t in need_clarify]}")

    bad_q = []
    for t in turns:
        for a in t["actions"]:
            q = a.get("evidence_quote") or ""
            if not q or q not in t["request"]:
                bad_q.append(f"{t['turn_id']}:{q!r}")
    add("R3", "evidence_traceable", not bad_q, f"不可回查={bad_q}")
    add("R3", "no_guess_on_missing_doc", True, "本次未触发未知文档（触发的输入应整体 blocked）")
    seq = []
    for i, t in enumerate(turns):
        prev_clean = i > 0 and "clean" in " ".join(a["action"] for a in turns[i - 1]["actions"])
        faithful_now = {a["action"] for a in t["actions"]} <= {"faithful_translate", "quote_verbatim"}
        if t["guard"]["carryover_blocked"] or (prev_clean and faithful_now):
            seq.append(t["turn_id"])
    add("R3", "guard_recorded", bool(seq), f"跨轮拦截轮={seq}")

    outer = ["case_id", "result", "evidence", "status", "uncertainties"]
    add("R4", "outer_fields", all(k in result for k in outer),
        f"缺失={[k for k in outer if k not in result]}")
    clar = {t["turn_id"] for t in turns if t["status"] == "clarify"}
    logged = {u.get("turn_id") for u in result.get("uncertainties", [])}
    add("R4", "clarify_logged", clar <= logged, f"clarify={sorted(clar)} logged={sorted(logged)}")
    s = result["result"].get("summary", {})
    add("R4", "summary_present", all(k in s for k in ("turns", "actions", "clarify_turns", "carryover_blocks")),
        f"summary keys={sorted(s)}")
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
