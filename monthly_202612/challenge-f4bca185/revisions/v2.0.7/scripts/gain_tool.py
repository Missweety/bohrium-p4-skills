#!/usr/bin/env python3
"""gain_tool.py — 文献表清洗的机械指标对照（measure / compare / inject）。

measure RESULT.json --case CASE_DIR : 计算指标与输入指纹（case.json 的 sha256）；
compare BASE_METRICS CAND_METRICS [--claim C] : 同 case_id 且同 input_fingerprint 才求差；
inject RESULT.json --gain GAIN.json : 写入 gain 块与计算命令。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HIGHER_BETTER = ("duplicates_merged", "rules_hit_total")
LOWER_BETTER = ("pending", "conflicts", "unmapped_fields_count", "missing_value_pending")


def _load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def measure(result_path, case_dir=""):
    result = _load(result_path)
    summary = result.get("summary") or {}
    by_code = summary.get("pending_by_code") or {}
    rules_hit = sum(int(r.get("hits") or 0) for r in (result.get("rules_applied") or [])
                    if isinstance(r, dict))
    metrics = {
        "rows_in": summary.get("rows_in"),
        "rows_out": summary.get("rows_out"),
        "changes": summary.get("changes"),
        "pending": summary.get("pending"),
        "conflicts": summary.get("conflicts"),
        "duplicates_merged": summary.get("duplicates_merged"),
        "unmapped_fields_count": len(summary.get("unmapped_fields") or []),
        "missing_value_pending": int(by_code.get("missing_value") or 0),
        "rules_hit_total": rules_hit,
    }
    fingerprint = None
    if case_dir:
        cp = os.path.join(case_dir, "case.json") if os.path.isdir(case_dir) else case_dir
        try:
            with open(cp, "rb") as fh:
                fingerprint = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            fingerprint = None
    return {"source": os.path.abspath(result_path), "case_id": result.get("case_id"),
            "input_fingerprint": fingerprint, "status": result.get("status"),
            "metrics": metrics, "computed_by": "scripts/gain_tool.py measure"}


def compare(base_doc, cand_doc, claim=None):
    deltas, unknown = {}, []
    improved = regressed = 0
    bm, cm = base_doc.get("metrics") or {}, cand_doc.get("metrics") or {}
    for key in sorted(set(bm) | set(cm)):
        b, c = bm.get(key), cm.get(key)
        if isinstance(b, bool) or isinstance(c, bool) or not isinstance(b, (int, float)) \
                or not isinstance(c, (int, float)):
            if b != c:
                deltas[key] = {"baseline": b, "candidate": c, "delta": None, "direction": "changed"}
            unknown.append(key)
            continue
        delta = c - b
        if key in LOWER_BETTER:
            direction = "improved" if delta < 0 else ("regressed" if delta > 0 else "equal")
        elif key in HIGHER_BETTER:
            direction = "improved" if delta > 0 else ("regressed" if delta < 0 else "equal")
        else:
            direction = "changed" if delta else "equal"
        deltas[key] = {"baseline": b, "candidate": c, "delta": delta, "direction": direction}
        if direction == "improved":
            improved += 1
        elif direction == "regressed":
            regressed += 1
    same_case = (base_doc.get("case_id") == cand_doc.get("case_id")
                 if base_doc.get("case_id") and cand_doc.get("case_id") else None)
    same_input = (base_doc.get("input_fingerprint") == cand_doc.get("input_fingerprint")
                  if base_doc.get("input_fingerprint") and cand_doc.get("input_fingerprint") else None)
    if same_case is False or same_input is False:
        verdict = "input_mismatch"
    elif improved and not regressed:
        verdict = "improved"
    elif regressed and not improved:
        verdict = "regressed"
    elif improved and regressed:
        verdict = "mixed"
    elif any(d.get("delta") not in (0, None) for d in deltas.values()):
        verdict = "changed"
    else:
        verdict = "equal"
    out = {"baseline": base_doc.get("source"), "candidate": cand_doc.get("source"),
           "case_id": cand_doc.get("case_id") or base_doc.get("case_id"),
           "same_case_id": same_case, "same_input": same_input, "deltas": deltas,
           "summary": {"improved": improved, "regressed": regressed, "verdict": verdict,
                       "unknown_metrics": unknown},
           "computed_by": "scripts/gain_tool.py compare"}
    if isinstance(claim, dict):
        mismatches = []
        for key, claimed in claim.items():
            got = (deltas.get(key) or {}).get("delta")
            try:
                if got is None or claimed is None or abs(float(claimed) - float(got)) > 1e-6:
                    mismatches.append({"metric": key, "claimed": claimed, "measured": got})
            except (TypeError, ValueError):
                mismatches.append({"metric": key, "claimed": claimed, "measured": got})
        out["claim_check"] = {"claimed": claim, "mismatches": mismatches, "consistent": not mismatches}
        if mismatches:
            out["summary"]["verdict"] = "claim_mismatch"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="文献表清洗指标对照")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure"); m.add_argument("result"); m.add_argument("--case", default=""); m.add_argument("--out", default="")
    c = sub.add_parser("compare"); c.add_argument("baseline"); c.add_argument("candidate"); c.add_argument("--claim", default=""); c.add_argument("--out", default="")
    i = sub.add_parser("inject"); i.add_argument("result"); i.add_argument("--gain", required=True); i.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if a.cmd == "measure":
        doc = measure(a.result, a.case)
        text = json.dumps(doc, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(text)
        else:
            print(text)
        return 0
    if a.cmd == "compare":
        doc = compare(_load(a.baseline), _load(a.candidate), _load(a.claim) if a.claim else None)
        text = json.dumps(doc, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(text)
        else:
            print(text)
        return 1 if doc["summary"]["verdict"] in ("claim_mismatch", "input_mismatch") else 0
    result = _load(a.result)
    gain = _load(a.gain)
    if not isinstance(gain, dict):
        print("error: gain must be a JSON object", file=sys.stderr)
        return 2
    block = dict(gain)
    block["computation_commands"] = [
        "python3 scripts/gain_tool.py measure <baseline_result.json> --case <case_dir> --out base_metrics.json",
        "python3 scripts/gain_tool.py measure <candidate_result.json> --case <case_dir> --out cand_metrics.json",
        "python3 scripts/gain_tool.py compare base_metrics.json cand_metrics.json --out gain.json",
        "python3 scripts/gain_tool.py inject <candidate_result.json> --gain gain.json",
    ]
    block["control_conditions"] = {"note": "同 case_id 且同 input_fingerprint（case.json 哈希）才比较；缺失侧记 unknown"}
    result["gain"] = block
    out_path = a.out or a.result
    open(out_path, "w", encoding="utf-8").write(json.dumps(result, ensure_ascii=False, indent=1))
    print("injected gain into %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
