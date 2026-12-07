"""Run synthetic positive and negative tests through the real CLI."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = (ROOT / "examples/synthetic-paper.txt").read_text(encoding="utf-8")


def invoke(script, *args):
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script),
                    *map(str, args)], check=True, capture_output=True, text=True)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run(root, tag, material):
    inputs = root / f"{tag}-input"
    inputs.mkdir()
    (inputs / "case.json").write_text(json.dumps({
        "case_id": tag, "output_contract": ["assertions", "evidence", "run_status"],
    }))
    source = inputs / "paper.txt"
    if material is not None:
        source.write_text(material, encoding="utf-8")
    out = root / f"{tag}-out"
    invoke("run_case.py", "--input", inputs, "--out", out,
           "--work", root / f"{tag}-work", "--created", "2026-12-01T00:00:00Z", "--demo")
    return out, read(out / "result.json"), source


def main(root):
    out, result, source = run(root, "synthetic", EXAMPLE)
    assert result["status"] == "success", result["status_reason"]
    entries = result["assertions"]
    assert len(entries) == 4
    assert result["output_contract"]["missing"] == []
    ledger = read(out / "evidence_ledger.json")
    assert len(ledger["rows"]) == len(entries)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert all(row["source_sha256"] == digest for row in ledger["rows"])
    tentative = next(x for x in entries if x["assertion"]["hedged"])
    assert tentative["assertion"]["qualifiers"]["modality"] == ["may"]
    assert "may reduce" in tentative["assertion"]["assertion_text"]
    graphs = set(re.findall(r"^<(urn:nanopub:[^>]+)> \{$",
                            (out / "nanopubs.trig").read_text(), re.M))
    assert len(graphs) == 4 * len(entries)
    assert len(read(out / "nanopubs.jsonld")["@graph"]) == len(entries)
    invoke("selfcheck.py", "--result", out / "result.json", "--text", out / "paper.txt")
    print("PASS: four assertions, modal scope, original digest, JSON-LD and TriG graph labels")

    _, repeated, _ = run(root, "rerun", EXAMPLE)
    ids = [x["nanopub_id"] for x in entries]
    assert ids == [x["nanopub_id"] for x in repeated["assertions"]]
    print("PASS: stable IDs across separate runs")

    draft = read(out / "nanopubs.reviewed.json")
    rejected = draft["nanopublications"][0]
    rejected["provenance"]["quote"] = "A sentence absent from the entire source."
    corrupt = out / "tampered.json"
    corrupt.write_text(json.dumps(draft), encoding="utf-8")
    audit_out = root / "tampered-out"
    invoke("validate_nanopubs.py", "--nanopubs", corrupt, "--text", out / "paper.txt",
           "--paper", out / "paper.json", "--case-id", "tampered", "--outdir", audit_out)
    checks = read(audit_out / "validation.json")["results"]
    row = next(x for x in checks if x["nanopub_id"] == rejected["nanopub_id"])
    assert "quote_not_found" in {error["code"] for error in row["errors"]}
    assert rejected["nanopub_id"] not in (audit_out / "nanopubs.trig").read_text()
    print("PASS: fabricated quote rejected and excluded from RDF")

    _, partial, _ = run(root, "metadata-gap", EXAMPLE.replace("Year: 2024\n", ""))
    assert partial["status"] == "partial" and partial["assertions"]
    assert not partial["reading_result"]["paper"]["year"]
    print("PASS: missing year remains unknown and candidate evidence survives")

    _, empty, _ = run(root, "no-claims", "Abstract\nThis document is a table of contents for the appendix.")
    assert empty["status"] == "partial" and not empty["assertions"]
    _, missing, _ = run(root, "no-paper", None)
    assert missing["status"] == "failed" and missing["case_id"] == "no-paper"
    assert missing["output_contract"]["missing"] == []
    print("PASS: no eligible claim and missing material yield different, contract-aware statuses")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        main(Path(directory))
