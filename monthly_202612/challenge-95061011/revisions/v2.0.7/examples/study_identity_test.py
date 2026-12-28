#!/usr/bin/env python3
"""Study/report identity tests through the real multidoc run_case entry."""
from pathlib import Path
import argparse, json, subprocess, sys, tempfile
DEFAULT = Path(__file__).resolve().parents[1]

CASES = [
    ("same_study_two_reports", ["S1", "S1"], 1, 1, "complete"),
    ("two_independent_studies", ["S1", "S2"], 2, 0, "complete"),
    ("mapping_incomplete", ["S1", None], None, 0, "incomplete"),
]


def run(skill, label, artifacts):
    details = []
    for name, studies, expected_count, expected_dups, mapping in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); inp = root / "input"; out = root / "out"; work = root / "work"; inp.mkdir()
            case = {"case_id": name, "output_contract": {"required": ["case_id", "status", "fields", "comparison", "sources", "uncertainty", "change_log"]}}
            fields = {"fields": [{"field_id": "removal_efficiency", "description": "removal efficiency percent"}]}
            docs = [{"source_document_id": "DOC-A", "file": "docA.md", "study_id": studies[0], "report_id": "R1"},
                    {"source_document_id": "DOC-B", "file": "docB.md", "study_id": studies[1], "report_id": "R2"}]
            workorder = {"workorder_id": name, "research_question": "synthetic comparison", "documents": docs,
                         "comparability_checks": ["task"]}
            (inp / "case.json").write_text(json.dumps(case), encoding="utf-8"); (inp / "target-fields.json").write_text(json.dumps(fields), encoding="utf-8")
            (inp / "comparison-workorder.json").write_text(json.dumps(workorder), encoding="utf-8")
            (inp / "docA.md").write_text("The removal efficiency was 91.2 % at room temperature in synthetic report R1.\n", encoding="utf-8")
            (inp / "docB.md").write_text("The removal efficiency was 78.4 % at room temperature in synthetic report R2.\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, "-B", skill / "scripts/run_case.py", "--input", inp, "--output", out, "--work", work], capture_output=True, text=True, timeout=60)
            result = json.loads((out / "result.json").read_text(encoding="utf-8")); comp = result.get("comparison") or {}
            independence = comp.get("independence") or {}
            dups = independence.get("duplicate_report_groups") or []
            ok = proc.returncode == 0 and independence.get("study_mapping") == mapping and independence.get("independent_studies") == expected_count and len(dups) == expected_dups
            if name == "same_study_two_reports":
                scopes = {c.get("scope") for c in comp.get("conflicts") or []}
                ok = ok and dups and dups[0]["study_id"] == "S1" and "same_study_reports" in scopes
            csv_path = out / "comparison_matrix.csv"
            ok = ok and csv_path.exists() and "DOC-A.study_id" in csv_path.read_text(encoding="utf-8").splitlines()[0]
            details.append({"case": name, "pass": ok, "independence": independence, "status": result.get("status")})
            dest = artifacts / label / name; dest.mkdir(parents=True, exist_ok=True)
            (dest / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            if csv_path.exists(): (dest / "comparison_matrix.csv").write_text(csv_path.read_text(encoding="utf-8"), encoding="utf-8")
    failed = [d["case"] for d in details if not d["pass"]]
    report = {"label": label, "passed": len(details)-len(failed), "total": len(details), "failed": failed, "cases": details}
    artifacts.mkdir(parents=True, exist_ok=True); (artifacts / (label + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(label, "%d/%d" % (report["passed"], report["total"]), "failed:", failed)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--skill-dir", type=Path, default=DEFAULT); ap.add_argument("--label", default="candidate")
    ap.add_argument("--artifacts", type=Path, default=DEFAULT / "artifacts/study_identity"); a = ap.parse_args()
    return run(a.skill_dir.resolve(), a.label, a.artifacts.resolve())
if __name__ == "__main__": sys.exit(main())
