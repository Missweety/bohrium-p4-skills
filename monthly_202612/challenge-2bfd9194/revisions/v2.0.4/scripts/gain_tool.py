#!/usr/bin/env python3
"""gain_tool.py — 科研资料库的机械指标对照（measure / compare / inject）。

measure: 从 result.json 计算可复算指标（manifest 数、校验失败数、冲突、元数据填充率等）；
compare: 仅在同 case_id 且同 input_fingerprint（输入批次相同）时求差，支持 --claim 一致性校验；
inject : 把 gain 块与计算命令写入 result.json。

仅标准库；只读 result.json，不编造对照数据。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

REQUIRED_FIELDS = ("title", "authors", "year", "doi", "journal", "project", "doc_type", "version")
HIGHER_BETTER = ("ingested", "duplicate_linked", "checks_passed", "metadata_rows",
                 "required_filled", "recovery_entries", "version_chains")
LOWER_BETTER = ("conflicts", "unverified", "checks_failed", "uncertainty_count", "failures_count")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def measure(path):
    result = _load(path)
    library = result.get("library") if isinstance(result.get("library"), list) else []
    metadata = result.get("metadata") if isinstance(result.get("metadata"), list) else []
    checks = result.get("checks") if isinstance(result.get("checks"), dict) else {}
    metrics_map = checks.get("metrics") if isinstance(checks.get("metrics"), dict) else {}
    vr = result.get("version_relations") if isinstance(result.get("version_relations"), dict) else {}
    rec = result.get("recovery") if isinstance(result.get("recovery"), dict) else {}
    fp_rows = sorted((str(r.get("source", "")), str(r.get("sha256", ""))) for r in library if isinstance(r, dict))
    fingerprint = hashlib.sha256(json.dumps(fp_rows, ensure_ascii=False).encode("utf-8")).hexdigest()
    filled = 0
    for m in metadata:
        if not isinstance(m, dict):
            continue
        for f in REQUIRED_FIELDS:
            if m.get(f) not in (None, "", "project_unspecified"):
                filled += 1
    metrics = {
        "manifest_total": len(library),
        "ingested": sum(1 for r in library if isinstance(r, dict) and not r.get("duplicate_of")),
        "duplicate_linked": sum(1 for r in library if isinstance(r, dict) and r.get("duplicate_of")),
        "conflicts": sum(1 for r in library if isinstance(r, dict) and "__conflict" in str(r.get("dest", ""))),
        "unverified": sum(1 for r in library if isinstance(r, dict) and r.get("verified") is False),
        "checks_total": len(metrics_map),
        "checks_passed": sum(1 for v in metrics_map.values() if v),
        "checks_failed": sum(1 for v in metrics_map.values() if not v),
        "metadata_rows": len(metadata),
        "required_filled": filled,
        "required_fill_rate": round(filled / (len(metadata) * len(REQUIRED_FIELDS)), 4)
        if metadata else None,
        "uncertainty_count": len(result.get("uncertainty") or []),
        "failures_count": len(result.get("failures") or []),
        "recovery_entries": len(rec.get("restore_map") or {}),
        "version_chains": len(vr.get("chains") or []),
    }
    return {"source": os.path.abspath(path), "case_id": result.get("case_id"),
            "input_fingerprint": fingerprint, "metrics": metrics,
            "computed_by": "scripts/gain_tool.py measure"}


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
           "same_case_id": same_case, "same_input": same_input,
           "deltas": deltas,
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
    ap = argparse.ArgumentParser(description="资料库机械指标对照（measure/compare/inject）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure"); m.add_argument("result"); m.add_argument("--out", default="")
    c = sub.add_parser("compare"); c.add_argument("baseline"); c.add_argument("candidate")
    c.add_argument("--claim", default=""); c.add_argument("--out", default="")
    i = sub.add_parser("inject"); i.add_argument("result"); i.add_argument("--gain", required=True)
    i.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if a.cmd == "measure":
        doc = measure(a.result)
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
        print("error: gain file must be a JSON object", file=sys.stderr)
        return 2
    block = dict(gain)
    block["computation_commands"] = [
        "python3 scripts/gain_tool.py measure <baseline_result.json> --out base_metrics.json",
        "python3 scripts/gain_tool.py measure <candidate_result.json> --out cand_metrics.json",
        "python3 scripts/gain_tool.py compare base_metrics.json cand_metrics.json --out gain.json",
        "python3 scripts/gain_tool.py inject <candidate_result.json> --gain gain.json",
    ]
    block["control_conditions"] = {"note": "同 case_id 且同 input_fingerprint 才比较；缺失侧记 unknown，不编造"}
    result["gain"] = block
    out_path = a.out or a.result
    open(out_path, "w", encoding="utf-8").write(json.dumps(result, ensure_ascii=False, indent=1))
    print("injected gain into %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
