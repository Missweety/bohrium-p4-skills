#!/usr/bin/env python3
"""Table-header, missing-cell and finite-number tests via real run_case."""
from pathlib import Path
import argparse, json, subprocess, sys, tempfile
DEFAULT = Path(__file__).resolve().parents[1]

CASES = [
    ("normal", "Dose (uM),Viability (%),SEM (%)\n10,64.3,3.8\n", "reported"),
    ("zero_boundary", "Dose (uM),Viability (%)\n10,0\n", "reported"),
    ("duplicate_header", "Dose (uM),Viability (%),Viability (%)\n10,64.3,99.0\n", "extraction_failed"),
    ("short_row", "Dose (uM),Viability (%),SEM (%)\n10\n", "not_reported"),
    ("nan_cell", "Dose (uM),Viability (%)\n10,NaN\n", "extraction_failed"),
    ("overflow_cell", "Dose (uM),Viability (%)\n10,1e999\n", "extraction_failed"),
    ("ambiguous_x_axis", "Dose (uM),Time (h),Viability (%)\n10,24,64.3\n", "extraction_failed"),
]


def first_field(node):
    if isinstance(node, dict):
        if node.get("field_id") == "f_value" and "status" in node: return node
        for value in node.values():
            found = first_field(value)
            if found: return found
    elif isinstance(node, list):
        for value in node:
            found = first_field(value)
            if found: return found
    return None


def run(skill, label, artifacts):
    details = []
    for name, table, expected in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); inp = root / "input"; out = root / "out"; work = root / "work"; inp.mkdir()
            case = {"case_id": name, "output_contract": {"required": ["case_id", "status", "parsed", "fields", "evidence", "coverage"]}}
            fields = {"fields": [{"field_id": "f_value", "description": "Viability value at dose 10"}]}
            (inp / "case.json").write_text(json.dumps(case), encoding="utf-8"); (inp / "target-fields.json").write_text(json.dumps(fields), encoding="utf-8")
            (inp / "paper.md").write_text("# Synthetic table fixture\n\nThe supplied table is the only result source.\n", encoding="utf-8")
            (inp / "table.csv").write_text(table, encoding="utf-8")
            proc = subprocess.run([sys.executable, "-B", skill / "scripts/run_case.py", "--input", inp, "--output", out, "--work", work], capture_output=True, text=True, timeout=60)
            result = json.loads((out / "result.json").read_text(encoding="utf-8")); row = first_field(result) or {}
            tables = (result.get("parsed") or {}).get("tables") or []; table_data = tables[0] if tables else {}
            ok = proc.returncode == 0 and row.get("status") == expected and bool(tables)
            if name in {"normal", "zero_boundary"}:
                ok = ok and row.get("value") in {"64.3", "0"} and row.get("unit") == "%"
            if name == "duplicate_header":
                values = ((table_data.get("rows") or [{}])[0].get("values") or {})
                ok = ok and bool(table_data.get("header_issues")) and "Viability [column 3]" in values and len(values) == 3
            if name == "short_row":
                values = ((table_data.get("rows") or [{}])[0].get("values") or {})
                ok = ok and values.get("Viability", {}).get("missing") is True and values.get("SEM", {}).get("missing") is True
            details.append({"case": name, "expected": expected, "status": row.get("status"), "value": row.get("value"), "pass": ok})
            dest = artifacts / label / name; dest.mkdir(parents=True, exist_ok=True)
            (dest / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "stdout.txt").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    failed = [d["case"] for d in details if not d["pass"]]
    report = {"label": label, "passed": len(details)-len(failed), "total": len(details), "failed": failed, "cases": details}
    artifacts.mkdir(parents=True, exist_ok=True); (artifacts / (label + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(label, "%d/%d" % (report["passed"], report["total"]), "failed:", failed)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--skill-dir", type=Path, default=DEFAULT); ap.add_argument("--label", default="candidate")
    ap.add_argument("--artifacts", type=Path, default=DEFAULT / "artifacts/table_boundary"); a = ap.parse_args()
    return run(a.skill_dir.resolve(), a.label, a.artifacts.resolve())
if __name__ == "__main__": sys.exit(main())
