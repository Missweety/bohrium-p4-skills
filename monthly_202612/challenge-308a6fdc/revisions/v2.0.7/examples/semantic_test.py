#!/usr/bin/env python3
"""Same-input semantic regression comparison through the real writing pipeline."""
from pathlib import Path
import argparse, json, subprocess, sys, tempfile

HERE = Path(__file__).resolve()
DEFAULT_SKILL = HERE.parents[1]


def entry(claim="Trial T1 treatment A response was 12 mg/L at 24 h.", value="12", unit="mg/L",
          group="treatment A", metric="response", timepoint="24 h", **extra):
    base = dict(claim=claim, value=value, unit=unit, source_path="trial.md", locator="L1",
                evidence_schema_version=2, subject="Trial T1", group=group,
                metric=metric, timepoint=timepoint, study_id="T1", report_id="primary")
    base.update(extra)
    return base

CASES = [
    ("valid_v2", "Trial T1 treatment A response was 12 mg/L at 24 h.", [entry()], True, {}),
    ("legacy_regression", "Trial T1 treatment A response was 12 mg/L at 24 h.",
     [dict(claim="Treatment A response", value="12", unit="mg/L", source_path="trial.md", locator="L1")], True, {}),
    ("wrong_group", "Trial T1 treatment B response was 12 mg/L at 24 h.",
     [entry(claim="Trial T1 treatment B response was 12 mg/L at 24 h.", group="treatment B")], False, {}),
    ("wrong_metric", "Trial T1 treatment A survival was 12 mg/L at 24 h.",
     [entry(claim="Trial T1 treatment A survival was 12 mg/L at 24 h.", metric="survival")], False, {}),
    ("wrong_timepoint", "Trial T1 treatment A response was 12 mg/L at 48 h.",
     [entry(claim="Trial T1 treatment A response was 12 mg/L at 48 h.", timepoint="48 h")], False, {}),
    ("unit_mismatch", "Trial T1 treatment A response was 12 mg/L at 24 h.",
     [entry(unit="mg")], False, {}),
    ("missing_subject_anchor", "Trial T1 treatment A response was 12 mg/L at 24 h.",
     [entry(subject="")], False, {}),
    ("inference_without_basis", "Trial T1 treatment A response was 12 mg/L at 24 h.",
     [entry(kind="my_inference")], False, {}),
    ("registered_conflict", "Trial T1 treatment A response was 12 mg/L at 24 h; a second report gave 18 mg/L.",
     [entry(fact_key="T1-A-response-24h", conflict_group="CG1"),
      entry(claim="Trial T1 treatment A second report response was 18 mg/L at 24 h.", value="18",
            source_path="second.md", fact_key="T1-A-response-24h", conflict_group="CG1", report_id="followup")],
     True, {"conflicts": [{"conflict_group": "CG1", "status": "unresolved"}]}),
    ("unregistered_conflict", "Trial T1 treatment A response was 12 mg/L at 24 h; a second report gave 18 mg/L.",
     [entry(fact_key="T1-A-response-24h"),
      entry(claim="Trial T1 treatment A second report response was 18 mg/L at 24 h.", value="18",
            source_path="second.md", fact_key="T1-A-response-24h", report_id="followup")], False, {}),
    ("duplicate_study_weight", "Trial T1 treatment A response was 12 mg/L at 24 h.",
     [entry(fact_key="T1-A-response-24h", counted_independently=True),
      entry(source_path="second.md", fact_key="T1-A-response-24h", report_id="followup", counted_independently=True)], False, {}),
]

TEXT_CASES = [
    ("negation_dropped", "Trial T1 treatment A response did not increase; response was 12 mg/L at 24 h.",
     "Trial T1 treatment A response increased to 12 mg/L at 24 h.", False),
    ("uncertainty_dropped", "Trial T1 treatment A response may have improved to 12 mg/L at 24 h.",
     "Trial T1 treatment A response improved to 12 mg/L at 24 h.", False),
    ("condition_dropped", "Under hypoxia, Trial T1 treatment A response was 12 mg/L at 24 h.",
     "Trial T1 treatment A response was 12 mg/L at 24 h.", False),
    ("causality_overstated", "Trial T1 treatment A was associated with response of 12 mg/L at 24 h.",
     "Trial T1 treatment A caused response of 12 mg/L at 24 h.", False),
    ("qualified_regression", "Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.",
     "Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", True),
]
sample="Trial T1 treatment A response was 12 mg/L at 24 h."
TEXT_CASES.extend([
 ("id_collision",sample.replace("T1","T10"),sample,False),
 ("group_collision",sample.replace("treatment A","treatment AB"),sample,False),
 ("setting_swap","In vitro, "+sample,"In vivo, "+sample,False),
 ("setting_valid","In vitro, "+sample,"In vitro, "+sample,True),
 ("limit_swap",sample.replace("12","at most 12"),sample.replace("12","at least 12"),False)])
for name, source, claim, expected in TEXT_CASES:
    e = entry(claim=claim)
    if name.startswith("condition") or name == "qualified_regression":
        e["condition"] = "hypoxia"
    CASES.append((name, source, [e], expected, {}))


def run(skill, label, artifact_root):
    passed, details = [], []
    for name, default_source, entries, expected_ok, plan_extra in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); work = root / "work"; out = root / "output"; materials = root / "materials"
            materials.mkdir()
            source = default_source if name in {c[0] for c in TEXT_CASES} else "Trial T1 treatment A response was 12 mg/L at 24 h."
            (materials / "trial.md").write_text(source + "\n", encoding="utf-8")
            (materials / "second.md").write_text((source if name == "duplicate_study_weight" else "Trial T1 treatment A second report response was 18 mg/L at 24 h.") + "\n", encoding="utf-8")
            (root / "case.json").write_text(json.dumps({"case_id": name, "task": "write results",
                "materials": ["materials"], "output_contract": ["manuscript", "source_map"]}), encoding="utf-8")
            claim = str(entries[0]["claim"])
            if name in {"registered_conflict", "unregistered_conflict"}:
                claim = "Trial T1 treatment A response was 12 mg/L at 24 h; a second report gave 18 mg/L."
            plan = {"case_id": name, "status": "ok", "source_map": entries,
                    "sections": [{"heading": "Results", "paragraphs": [claim]}], **plan_extra}
            (root / "draft.json").write_text(json.dumps(plan), encoding="utf-8")
            commands = [
                ["init", "--case", root / "case.json", "--out", work],
                ["index", "--materials", materials, "--out", work],
                ["build", "--draft", root / "draft.json", "--out", work],
                ["verify", "--text", work / "manuscript.md", "--evidence-dir", work, "--out", work],
            ]
            codes = []
            for argv in commands:
                p = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", *map(str, argv)], capture_output=True, text=True, timeout=30)
                codes.append(p.returncode)
            audit = subprocess.run([sys.executable, "-B", skill / "scripts/section_audit.py", "--draft", work / "manuscript.md",
                "--map", work / "source_map.json", "--corpus", work / "corpus.txt", "--plan", root / "draft.json",
                "--out", work / "audit.json"], capture_output=True, text=True, timeout=30)
            emitted = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "emit", "--draft", root / "draft.json",
                "--contract-dir", work, "--work-dir", work, "--out", out], capture_output=True, text=True, timeout=30)
            checked = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "check", "--out", out,
                "--contract-dir", work], capture_output=True, text=True, timeout=30)
            audit_data = json.loads((work / "audit.json").read_text(encoding="utf-8"))
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            manuscript_exists = (out / "manuscript.md").stat().st_size > 20
            actual_ok = audit_data["verdict"] != "fail" and result["status"] in {"ok", "success"}
            ok = actual_ok == expected_ok and manuscript_exists and all(c == 0 for c in codes)
            if expected_ok:
                ok = ok and checked.returncode == 0
            else:
                ok = ok and result["status"] == "partial" and audit.returncode == 1
            details.append({"case": name, "expected_ok": expected_ok, "actual_ok": actual_ok,
                "audit": audit_data["verdict"], "semantic_problems": audit_data.get("semantic_problems", []),
                "status": result["status"], "check_exit": checked.returncode, "pass": ok})
            if ok:
                passed.append(name)
            dest = artifact_root / label / name; dest.mkdir(parents=True, exist_ok=True)
            (dest / "audit.json").write_text(json.dumps(audit_data, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "manuscript.md").write_text((out / "manuscript.md").read_text(encoding="utf-8"), encoding="utf-8")
    # Missing-material behavior through the real index entry.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); work = root / "work"; empty = root / "empty"; empty.mkdir()
        p = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "index", "--materials", empty, "--out", work], capture_output=True, text=True, timeout=30)
        ev = json.loads((work / "evidence.json").read_text(encoding="utf-8"))
        ok = p.returncode == 1 and ev.get("status") == "blocked"
        # Both versions must refuse to invent a manuscript or numeric claims.
        ok = ok and not (work / "manuscript.md").exists()
        details.append({"case": "empty_material_dir", "pass": ok, "observed": "empty manifest; no manuscript"})
        if ok:
            passed.append("empty_material_dir")
    failed = [d["case"] for d in details if not d["pass"]]
    report = {"label": label, "skill": str(skill), "passed": len(passed), "total": len(details), "failed": failed, "cases": details}
    artifact_root.mkdir(parents=True, exist_ok=True)
    (artifact_root / (label + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(label, "%d/%d" % (len(passed), len(details)), "failed:", failed)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-dir", type=Path, default=DEFAULT_SKILL)
    ap.add_argument("--label", default="candidate")
    ap.add_argument("--artifacts", type=Path, default=DEFAULT_SKILL / "artifacts/semantic")
    a = ap.parse_args()
    return run(a.skill_dir.resolve(), a.label, a.artifacts.resolve())

if __name__ == "__main__":
    sys.exit(main())
