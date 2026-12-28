#!/usr/bin/env python3
"""Same-input v2 field/claim tests through review_fields and audit_result."""
from pathlib import Path
import argparse, json, subprocess, sys, tempfile

DEFAULT = Path(__file__).resolve().parents[1]
SOURCE = "Trial T1 treatment A response was 12 mg/L at 24 h."


def verdict(claim=SOURCE, quote=SOURCE, **extra):
    base = dict(status="reported", value="12", unit="mg/L", statistic="response",
                experimental_condition="24 h", comparator=None, paragraph_id="p.1/sec.1/sent.1",
                quote=quote, evidence_schema_version=2, claim=claim, subject="Trial T1",
                group="treatment A", metric="response", timepoint="24 h", study_id="T1", report_id="R1")
    base.update(extra); return base

CASES = [
    ("valid_v2", verdict(), True),
    ("legacy_regression", dict(status="reported", value="130", unit="units", paragraph_id="p.2", quote="The measured yield was 130 units."), True),
    ("wrong_group", verdict(claim="Trial T1 treatment B response was 12 mg/L at 24 h.", group="treatment B"), False),
    ("wrong_metric", verdict(claim="Trial T1 treatment A survival was 12 mg/L at 24 h.", metric="survival", statistic="survival"), False),
    ("unit_prefix_mismatch", verdict(unit="mg"), False),
    ("statistic_mismatch", verdict(statistic="survival"), False),
    ("condition_metadata_mismatch", verdict(experimental_condition="48 h"), False),
    ("comparator_mismatch", verdict(comparator="treatment B"), False),
    ("negation_dropped", verdict(claim="Trial T1 treatment A response increased to 12 mg/L at 24 h.", quote="Trial T1 treatment A response did not increase; response was 12 mg/L at 24 h."), False),
    ("uncertainty_dropped", verdict(claim="Trial T1 treatment A response improved to 12 mg/L at 24 h.", quote="Trial T1 treatment A response may have improved to 12 mg/L at 24 h."), False),
    ("condition_dropped", verdict(quote="Under hypoxia, Trial T1 treatment A response was 12 mg/L at 24 h."), False),
    ("qualified_regression", verdict(claim="Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", quote="Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", experimental_condition="hypoxia", condition="hypoxia"), True),
    ("causality_overstated", verdict(claim="Trial T1 treatment A caused response of 12 mg/L at 24 h.", quote="Trial T1 treatment A was associated with response of 12 mg/L at 24 h."), False),
    ("missing_claim", verdict(claim=""), False),
    ("missing_subject", verdict(subject=""), False),
    ("nonfinite", verdict(value="1e999"), False),
]


def run(skill, label, artifacts):
    details = []
    for name, item, expected in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            quote = item.get("quote") or SOURCE
            doc = dict(text=quote + "\f" + "The measured yield was 130 units.",
                       units=[dict(id="sec.1", text=quote), dict(id="sec.2", text="The measured yield was 130 units.")])
            original = dict(field_id="response", status="extraction_failed", needs_review=True, value=None)
            result = dict(status="partial", fields=[original], parsed=dict(fields=[original]), sources=[],
                          uncertainty={"unresolved": ["response"], "notes": []}, change_log=[])
            for filename, obj in (("doc.json", doc), ("verdicts.json", {"fields": {"response": item}}), ("result.json", result)):
                (root / filename).write_text(json.dumps(obj), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-B", skill / "scripts/review_fields.py", "--doc", root / "doc.json",
                "--result", root / "result.json", "--verdicts", root / "verdicts.json", "--out", root / "updated.json",
                "--no-audit"], capture_output=True, text=True, timeout=30)
            updated = json.loads((root / "updated.json").read_text(encoding="utf-8"))
            row = updated["fields"][0]
            if expected:
                ok = proc.returncode == 0 and row["status"] == "reported" and not row["needs_review"]
                if item.get("evidence_schema_version") == 2:
                    ok = ok and row.get("claim") == item.get("claim") and row.get("subject") == item.get("subject")
            else:
                ok = proc.returncode != 0 and row == original
            details.append({"case": name, "expected_accept": expected, "exit": proc.returncode,
                            "status": row["status"], "pass": ok})
            dest = artifacts / label / name; dest.mkdir(parents=True, exist_ok=True)
            (dest / "result.json").write_text(json.dumps(updated, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "stdout.txt").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    # A v2 row modified after write-back must also fail the independent audit.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); doc = dict(text=SOURCE, units=[dict(id="sec.1", text=SOURCE)])
        bad = verdict(); bad["claim"] = "Trial T1 treatment A response did not change at 12 mg/L at 24 h."
        result = dict(status="success", fields=[bad], sources=[], uncertainty={"unresolved": []}, change_log=[])
        (root / "doc.json").write_text(json.dumps(doc), encoding="utf-8"); (root / "result.json").write_text(json.dumps(result), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", skill / "scripts/audit_result.py", "--doc", root / "doc.json",
            "--result", root / "result.json", "--out", root / "audit.json"], capture_output=True, text=True, timeout=30)
        report = json.loads((root / "audit.json").read_text(encoding="utf-8"))
        ok = proc.returncode != 0 and any(c.get("id") == "A11" and not c.get("pass") for c in report.get("checks", []))
        details.append({"case": "post_write_tamper", "expected_accept": False, "exit": proc.returncode, "pass": ok})
    failed = [d["case"] for d in details if not d["pass"]]
    report = {"label": label, "passed": len(details)-len(failed), "total": len(details), "failed": failed, "cases": details}
    artifacts.mkdir(parents=True, exist_ok=True); (artifacts / (label + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(label, "%d/%d" % (report["passed"], report["total"]), "failed:", failed)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--skill-dir", type=Path, default=DEFAULT); ap.add_argument("--label", default="candidate")
    ap.add_argument("--artifacts", type=Path, default=DEFAULT / "artifacts/semantic"); a = ap.parse_args()
    return run(a.skill_dir.resolve(), a.label, a.artifacts.resolve())

if __name__ == "__main__": sys.exit(main())
