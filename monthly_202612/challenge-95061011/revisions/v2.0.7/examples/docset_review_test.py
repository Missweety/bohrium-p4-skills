#!/usr/bin/env python3
"""Candidate-only docset routing checks for the real review_fields CLI."""
from pathlib import Path
import json, subprocess, sys, tempfile
ROOT = Path(__file__).resolve().parents[1]
A = "The measured yield was 130 units in synthetic document A."
B = "The measured yield was 97 units in synthetic document B."
docset = {"documents": [
    {"source_document_id": "DOC-A", "doc": {"text": A, "units": [{"id": "sec.1", "text": A}]}},
    {"source_document_id": "DOC-B", "doc": {"text": B, "units": [{"id": "sec.1", "text": B}]}},
]}
cases = [
    ("correct_source", {"status": "reported", "value": "130", "quote": A, "paragraph_id": "p.1", "source_document_id": "DOC-A"}, True),
    ("wrong_source", {"status": "reported", "value": "130", "quote": A, "paragraph_id": "p.1", "source_document_id": "DOC-B"}, False),
    ("missing_source", {"status": "reported", "value": "130", "quote": A, "paragraph_id": "p.1"}, False),
    ("unknown_source", {"status": "reported", "value": "130", "quote": A, "paragraph_id": "p.1", "source_document_id": "DOC-X"}, False),
    ("cross_document_conflict", {"status": "source_conflict", "source_document_id": "DOC-A", "conflicts": [
        {"quote": A, "paragraph_id": "p.1", "source_document_id": "DOC-A"},
        {"quote": B, "paragraph_id": "p.1", "source_document_id": "DOC-B"}]}, True),
]
failed = []
for name, verdict, expected in cases:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); row = {"field_id": "yield", "status": "extraction_failed", "needs_review": True, "value": None}
        for filename, obj in (("docset.json", docset), ("verdicts.json", {"fields": {"yield": verdict}}), ("result.json", {"fields": [row]})):
            (root / filename).write_text(json.dumps(obj), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", ROOT / "scripts/review_fields.py", "--docset", root / "docset.json",
            "--result", root / "result.json", "--verdicts", root / "verdicts.json", "--out", root / "updated.json", "--no-audit"], capture_output=True, text=True, timeout=30)
        ok = (proc.returncode == 0) == expected
        if not ok: failed.append(name)
print(len(cases)-len(failed), "/", len(cases), "failed:", failed)
sys.exit(int(bool(failed)))
