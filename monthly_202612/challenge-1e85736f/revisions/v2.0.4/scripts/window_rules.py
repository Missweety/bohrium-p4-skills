#!/usr/bin/env python3
"""window_rules.py - window classification policy for a subscription snapshot.

Pure functions: given one clustered work, the window and the previous snapshot, decide whether it
is an increment, a backfill (late-indexed) or suppressed, and why. No IO, no network.
"""
from window_io import iso_fill

CHANGE_RULES = [("retract", "retraction"), ("erratum", "correction"),
                ("correction", "correction"), ("addendum", "correction")]


def classify(rec, start, end, base_keys, base_sig, first_run):
    """Return (bucket, change_type, payload); bucket in increment/backfill/suppress.

    payload is a suppression reason (string) or a why_new dict with field/window/keys/source.
    """
    p, new_keys = rec["_date"], [k for k in rec["all_keys"] if k not in base_keys]
    base_has = [k for k in rec["all_keys"] if k in base_keys]
    if not p:
        return "suppress", None, "no_date"
    if iso_fill(p) >= end:
        return "suppress", None, "future_date(%s)" % iso_fill(p)
    # Old snapshots used a title-only hash. A stable DOI/arXiv signature is sufficient
    # when the only new keys are derived from the more specific author identity.
    stable_id = any(k.startswith(("doi:", "arxiv:")) for k in base_has)
    only_metadata = stable_id and all(k.startswith("title:") for k in new_keys)
    if base_has and (not new_keys or only_metadata) and base_sig.get(base_has[0]) == rec["sig"]:
        return "suppress", None, "seen_before"
    evidence = {"field": rec["_date_field"], "window": "[%s, %s)" % (start, end),
                "baseline_keys": base_has, "new_keys": new_keys, "source_file": rec["source_file"]}
    if iso_fill(p) < start:
        if base_has:
            return "suppress", None, "seen_before(out_of_window)"
        return "backfill", "backfill", dict(
            evidence, reason="first_indexed_in_window_but_published_before")
    pubtype = (rec["pub_type"] + " " + rec["update_to"]).lower()
    change = next((v for k, v in CHANGE_RULES if k in pubtype), "new")
    if base_has and change == "new":
        change = "version_update"
    if first_run:
        change = "first_seen"
    return "increment", change, dict(
        evidence, reason="version_changed" if base_has else "key_absent_in_snapshot")
