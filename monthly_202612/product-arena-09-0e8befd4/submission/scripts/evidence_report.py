"""Emit reviewable assertion–source rows and potential polarity conflicts."""
import html
import json
from pathlib import Path


def write_evidence(result, output):
    entries = result["reading_result"]["nanopublications"]
    rows = []
    groups = {}
    for entry in entries:
        a, p = entry["assertion"], entry["provenance"]
        validation = entry.get("validation") or {}
        location = p["location"]
        row = {
            "id": entry["nanopub_id"], "assertion": a["assertion_text"],
            "quote": p["quote"], "location": location,
            "source_file": p["source_file"], "source_sha256": p["source_sha256"],
            "confidence": entry["confidence"], "polarity": a["polarity"],
            "qualifiers": a.get("qualifiers") or {},
            "machine_review": validation.get("status"), "errors": validation.get("errors") or [],
        }
        rows.append(row)
        if not row["errors"]:
            key = (p["source_sha256"], a["subject"]["entity_iri"], a["predicate"]["uri"],
                   a["object"]["entity_iri"], json.dumps(row["qualifiers"], sort_keys=True))
            groups.setdefault(key, {}).setdefault(a["polarity"], []).append(row["id"])
    conflicts = [
        {"kind": "opposite_polarity_same_scope", "positive_ids": values["positive"],
         "negative_ids": values["negative"], "status": "requires_review"}
        for values in groups.values() if {"positive", "negative"} <= values.keys()
    ]
    result["evidence_and_boundaries"]["conflicts"] = conflicts
    if conflicts and result["status"] == "success":
        result["status"] = "partial"
        result["status_reason"] = "opposite-polarity claims require source review"
    root = Path(output)
    (root / "evidence_ledger.json").write_text(
        json.dumps({"case_id": result["case_id"], "rows": rows, "conflicts": conflicts},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    lines = ["# 断言与原文对照", "", "| ID | 断言 | 证据 | 页／块／句 | 校验 |",
             "| --- | --- | --- | --- | --- |"]
    for row in rows:
        loc = row["location"]
        page_marker = "/".join(str(loc.get(k, "?")) for k in ("page", "block", "sentence"))
        cells = (row["id"], row["assertion"], row["quote"], page_marker, row["machine_review"])
        lines.append("| " + " | ".join(
            html.escape(str(value)).replace("|", "&#124;").replace("\n", " ") for value in cells
        ) + " |")
    (root / "assertion-source-table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    result["artifacts"] += ["evidence_ledger.json", "assertion-source-table.md"]
