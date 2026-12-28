#!/usr/bin/env python3
"""Same-input claim/evidence and final-delivery tests for cited KB QA."""
from pathlib import Path
import argparse, json, subprocess, sys, tempfile

DEFAULT_SKILL = Path(__file__).resolve().parents[1]
SOURCE = "Trial T1 treatment A response was 12 mg/L at 24 h."


def ev(claim=SOURCE, quote=SOURCE, source="trial.md", value="12", group="treatment A", metric="response", timepoint="24 h", **extra):
    base = dict(claim=claim, quote=quote, source_path=source, locator="L1", value=value,
                evidence_schema_version=2, subject="Trial T1", group=group, metric=metric,
                timepoint=timepoint, study_id="T1", report_id=source)
    base.update(extra)
    return base

MIXED="Trial T1 treatment A response was 18 mg/L at 24 h; Trial T1 treatment B response was 12 mg/L at 24 h."
LEFT=SOURCE.replace("12 mg","18 mg")
CASES = [
    ("same_clause", [ev(claim=LEFT,quote=MIXED,value="18")], LEFT, True),
    ("borrowed_result", [ev(quote=MIXED)], SOURCE, False),
    ("trial_substring", [ev(quote=SOURCE.replace("T1 ","T10 "))], SOURCE, False),
    ("group_substring", [ev(quote=SOURCE.replace("treatment A ","treatment AB "))], SOURCE, False),
    ("valid_v2", [ev()], SOURCE, True),
    ("legacy_regression", [dict(claim="Treatment A response was 12 mg/L", quote=SOURCE, source_path="trial.md", locator="L1")], SOURCE, True),
    ("wrong_group", [ev(claim="Trial T1 treatment B response was 12 mg/L at 24 h.", group="treatment B")], "Trial T1 treatment B response was 12 mg/L at 24 h.", False),
    ("wrong_metric", [ev(claim="Trial T1 treatment A survival was 12 mg/L at 24 h.", metric="survival")], "Trial T1 treatment A survival was 12 mg/L at 24 h.", False),
    ("negation_dropped", [ev(claim="Trial T1 treatment A response increased to 12 mg/L at 24 h.", quote="Trial T1 treatment A response did not increase; response was 12 mg/L at 24 h.")], "Trial T1 treatment A response increased to 12 mg/L at 24 h.", False),
    ("uncertainty_dropped", [ev(claim="Trial T1 treatment A response improved to 12 mg/L at 24 h.", quote="Trial T1 treatment A response may have improved to 12 mg/L at 24 h.")], "Trial T1 treatment A response improved to 12 mg/L at 24 h.", False),
    ("condition_dropped", [ev(claim=SOURCE, quote="Under hypoxia, Trial T1 treatment A response was 12 mg/L at 24 h.")], SOURCE, False),
    ("qualified_regression", [ev(claim="Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", quote="Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", condition="hypoxia")], "Under hypoxia, Trial T1 treatment A response may increase to 12 mg/L at 24 h.", True),
    ("causality_overstated", [ev(claim="Trial T1 treatment A caused response of 12 mg/L at 24 h.", quote="Trial T1 treatment A was associated with response of 12 mg/L at 24 h.")], "Trial T1 treatment A caused response of 12 mg/L at 24 h.", False),
    ("inference_without_basis", [ev(kind="my_inference")], SOURCE, False),
    ("missing_subject_anchor", [ev(subject="")], SOURCE, False),
    ("unregistered_conflict", [ev(fact_key="T1-A-response"), ev(claim="Trial T1 treatment A second report response was 18 mg/L at 24 h.", quote="Trial T1 treatment A second report response was 18 mg/L at 24 h.", source="second.md", value="18", fact_key="T1-A-response")], SOURCE + " A second report gave 18 mg/L.", False),
    ("registered_conflict", [ev(fact_key="T1-A-response", conflict_group="CG1"), ev(claim="Trial T1 treatment A second report response was 18 mg/L at 24 h.", quote="Trial T1 treatment A second report response was 18 mg/L at 24 h.", source="second.md", value="18", fact_key="T1-A-response", conflict_group="CG1")], SOURCE + " A second report gave 18 mg/L.", True),
    ("duplicate_study_weight", [ev(fact_key="T1-A-response", counted_independently=True), ev(source="second.md", fact_key="T1-A-response", counted_independently=True)], SOURCE, False),
    ("not_covered", [], "not covered: the supplied library has no eligible evidence for the requested facet.", True),
]


def run(skill, label, artifacts):
    details = []
    for name, evidence, answer, expected_ok in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); materials = root / "materials"; work = root / "work"; out = root / "output"
            materials.mkdir(); work.mkdir()
            quote = evidence[0]["quote"] if evidence else SOURCE
            (materials / "trial.md").write_text(quote + "\n", encoding="utf-8")
            second = SOURCE if name == "duplicate_study_weight" else "Trial T1 treatment A second report response was 18 mg/L at 24 h."
            (materials / "second.md").write_text(second + "\n", encoding="utf-8")
            case = {"case_id": name, "question": "response by trial group and time", "materials": ["materials"],
                    "output_contract": ["answer", "evidence", "uncertainty", "limits"]}
            (root / "case.json").write_text(json.dumps(case), encoding="utf-8")
            subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "init", "--case", root / "case.json", "--out", work], capture_output=True, timeout=30)
            subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "index", "--materials", materials, "--out", work], capture_output=True, timeout=30)
            subprocess.run([sys.executable, "-B", skill / "scripts/kb_map.py", "--materials", materials, "--out", work / "kb"], capture_output=True, timeout=30)
            (work / "quotes.json").write_text(json.dumps(evidence), encoding="utf-8")
            qc = subprocess.run([sys.executable, "-B", skill / "scripts/quote_check.py", "--evidence", work / "quotes.json",
                "--corpus", work / "corpus.txt", "--out", work / "quote_check.json"], capture_output=True, text=True, timeout=30)
            (work / "answer_text.txt").write_text(answer, encoding="utf-8")
            subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "verify", "--text", work / "answer_text.txt",
                "--evidence-dir", work, "--out", work], capture_output=True, timeout=30)
            (work / "search_log.json").write_text(json.dumps([{"facet": "response", "query": "response", "empty": not evidence}]), encoding="utf-8")
            draft = {"status": "ok", "limits": "", "fields": {"answer": answer, "evidence": evidence,
                "uncertainty": [], "limits": ""}, "artifacts": {"answer.md": answer + "\n"}}
            (work / "draft.json").write_text(json.dumps(draft), encoding="utf-8")
            emit = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "emit", "--draft", work / "draft.json",
                "--contract-dir", work, "--out", out], cwd=work, capture_output=True, text=True, timeout=30)
            check = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "check", "--contract-dir", work,
                "--out", out], cwd=work, capture_output=True, text=True, timeout=30)
            qcr = json.loads((work / "quote_check.json").read_text(encoding="utf-8"))
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            complete = all((out / f).exists() for f in ("answer.md", "quote_check.json", "claims.json", "files.csv", "versions.json", "search_log.json"))
            if expected_ok:
                ok = qcr["verdict"] == "pass" and result["status"] in {"ok", "success"} and complete and check.returncode == 0
            else:
                ok = qcr["verdict"] != "pass" and qc.returncode != 0 and result["status"] == "partial" and emit.returncode != 0 and complete
            details.append({"case": name, "expected_ok": expected_ok, "quote_verdict": qcr["verdict"],
                "status": result["status"], "complete": complete, "emit_exit": emit.returncode,
                "check_exit": check.returncode, "pass": ok})
            dest = artifacts / label / name; dest.mkdir(parents=True, exist_ok=True)
            (dest / "quote_check.json").write_text(json.dumps(qcr, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            (dest / "answer.md").write_text(answer + "\n", encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); empty = root / "empty"; empty.mkdir()
        p = subprocess.run([sys.executable, "-B", skill / "scripts/kernel.py", "index", "--materials", empty, "--out", root / "work"], capture_output=True, timeout=30)
        data = json.loads((root / "work/evidence.json").read_text(encoding="utf-8"))
        ok = p.returncode != 0 and data.get("status") == "blocked"
        details.append({"case": "missing_material", "pass": ok, "status": data.get("status")})
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); (root / "quotes.json").write_text("{broken", encoding="utf-8"); (root / "corpus.txt").write_text(SOURCE, encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", skill / "scripts/quote_check.py", "--evidence", root / "quotes.json",
            "--corpus", root / "corpus.txt", "--out", root / "quote_check.json"], capture_output=True, timeout=30)
        report_path = root / "quote_check.json"
        data = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
        ok = p.returncode != 0 and data.get("verdict") == "review" and "invalid evidence input" in data.get("error", "")
        details.append({"case": "malformed_evidence", "pass": ok, "status": data.get("verdict")})
    failed = [d["case"] for d in details if not d["pass"]]
    report = {"label": label, "passed": len(details)-len(failed), "total": len(details), "failed": failed, "cases": details}
    artifacts.mkdir(parents=True, exist_ok=True)
    (artifacts / (label + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(label, "%d/%d" % (report["passed"], report["total"]), "failed:", failed)
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--skill-dir", type=Path, default=DEFAULT_SKILL)
    ap.add_argument("--label", default="candidate"); ap.add_argument("--artifacts", type=Path, default=DEFAULT_SKILL / "artifacts/semantic")
    a = ap.parse_args(); return run(a.skill_dir.resolve(), a.label, a.artifacts.resolve())

if __name__ == "__main__": sys.exit(main())
