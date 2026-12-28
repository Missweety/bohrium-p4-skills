#!/usr/bin/env python3
"""Deterministic metadata and claim checks for reviewed field rows."""
import re
from evidence_semantics import audit_support, normalized


def is_v2(row):
    try:
        return int(row.get("evidence_schema_version") or 0) >= 2
    except (TypeError, ValueError):
        return False


def field_issues(row):
    """Return high-confidence inconsistencies for one reviewed field row.

    Table units may come from an explicitly supplied header_quote.  Other metadata
    must be verbatim in the evidence text; no semantic paraphrase is guessed.
    """
    issues = []
    quote = str(row.get("quote") or "")
    evidence = quote + " " + str(row.get("header_quote") or "")
    for key in ("unit", "statistic", "experimental_condition", "comparator"):
        value = row.get(key)
        if value in (None, ""):
            continue
        needle = normalized(str(value))
        if key == "unit":
            found = bool(re.search(r"(?<![a-z0-9/])" + re.escape(needle) + r"(?![a-z0-9/])", normalized(evidence)))
        else:
            found = needle in normalized(evidence)
        if not found:
            issues.append("metadata_not_in_evidence:" + key)
    if is_v2(row):
        if not str(row.get("claim") or "").strip():
            issues.append("missing_claim")
        issues.extend(audit_support(row, quote))
    return issues
