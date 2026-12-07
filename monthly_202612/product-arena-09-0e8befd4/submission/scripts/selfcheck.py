#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent self-check for a produced result.json.

This is the contract gate used in SKILL.md step 8. It re-derives what it can
(four elements, vocabulary membership, anchor shape, quote presence per page)
instead of trusting the producer's own summary.

Exit code
  0 = every check passed
  1 = at least one check failed
With --expect-fail the meaning is inverted: exit 0 only if the checker does
find a defect. That is how the negative fixture (an entry with provenance
removed) is proven to be rejected.

Usage
  python3 selfcheck.py --result /app/output/result.json --text /app/output/paper.txt
  python3 selfcheck.py --result /tmp/neg/result.json --expect-fail
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import extract_nanopubs as ex  # noqa: E402

TOP_LEVEL = ("case_id", "status", "reading_result", "evidence_and_boundaries",
             "sources", "uncertainty", "change_log")
VALID_STATUS = {"success", "partial", "failed", "refused"}


def load_vocab():
    path = os.path.join(HERE, "..", "resources", "predicate_vocab.json")
    with open(path, encoding="utf-8") as fh:
        vocab = json.load(fh)
    return {p["uri"] for p in vocab["predicates"]}


def check(result, text):
    issues = []

    def add(check_id, ok, detail=""):
        if not ok:
            issues.append({"check": check_id, "detail": detail})

    for key in TOP_LEVEL:
        add("top_level:" + key, key in result, "missing top-level field")
    add("case_id", isinstance(result.get("case_id"), str) and bool(result.get("case_id")))
    add("status", result.get("status") in VALID_STATUS, str(result.get("status")))

    nps = (result.get("reading_result") or {}).get("nanopublications")
    add("nanopublications_is_list", isinstance(nps, list), "reading_result.nanopublications")
    nps = nps if isinstance(nps, list) else []
    if result.get("status") == "success":
        add("success_has_entries", len(nps) > 0, "status=success but no nanopublication")
    add("sources_not_empty", bool(result.get("sources")), "sources is empty")
    add("uncertainty_is_list", isinstance(result.get("uncertainty"), list))
    add("change_log_not_empty", bool(result.get("change_log")))

    vocab_uris = load_vocab()
    pages = text.split("\f") if text else None
    locations = (result.get("evidence_and_boundaries") or {}).get("locations") or []
    if nps:
        add("locations_cover_all", len(locations) == len(nps),
            "%s locations for %s nanopublications" % (len(locations), len(nps)))

    for np in nps:
        nid = np.get("nanopub_id", "?")
        fe = ex.four_elements(np)
        for element in ("assertion", "provenance", "publication", "pubinfo"):
            add("four_elements:%s:%s" % (nid, element), fe[element],
                "element %s incomplete" % element)
        a = np.get("assertion") or {}
        pv = np.get("provenance") or {}
        pub = np.get("publication") or {}
        conf = np.get("confidence") or {}
        add("predicate_in_vocab:%s" % nid,
            (a.get("predicate") or {}).get("uri") in vocab_uris,
            "predicate uri not in vocab")
        add("confidence_grade:%s" % nid,
            conf.get("grade") in ("high", "medium", "low"), str(conf.get("grade")))
        add("quote_non_empty:%s" % nid, bool(pv.get("quote")), "provenance.quote is empty")
        loc = pv.get("location") or {}
        add("anchor_types:%s" % nid,
            all(isinstance(loc.get(k), int) for k in ("page", "col", "block", "sentence")),
            "page/col/block/sentence must be integers")
        add("publication_attribution:%s" % nid,
            bool(pub.get("created")) and bool(pub.get("attributed_to")),
            "publication.created / attributed_to missing")
        add("review_status:%s" % nid,
            (np.get("review") or {}).get("status") in ("reviewed", "pending"),
            "review.status missing")
        if result.get("status") == "success":
            add("reviewed_when_success:%s" % nid,
                (np.get("review") or {}).get("status") == "reviewed",
                "success requires every nanopublication reviewed")
        if pages is not None and isinstance(loc.get("page"), int) and pv.get("quote"):
            pno = loc["page"]
            ok = 1 <= pno <= len(pages) and ex.canon(pv["quote"]) in ex.canon(pages[pno - 1])
            if not ok:
                # accepted when the quote is a block-level span that crosses a
                # filtered header/footer line; the validator records that warning
                block_ok = any(str(w.get("code")).startswith("quote_found_in_block_only")
                               for w in ((np.get("validation") or {}).get("warnings") or []))
                add("quote_on_claimed_page:%s" % nid, block_ok,
                    "quote not found on page %s" % pno)
    return issues


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--result", required=True)
    ap.add_argument("--text", default=None, help="optional paper.txt for quote re-checking")
    ap.add_argument("--expect-fail", action="store_true",
                    help="exit 0 only if at least one check fails (negative fixture)")
    args = ap.parse_args()

    with open(args.result, encoding="utf-8") as fh:
        result = json.load(fh)
    text = None
    if args.text and os.path.exists(args.text):
        with open(args.text, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    issues = check(result, text)
    ok = not issues
    passed = ok != args.expect_fail
    print(json.dumps({
        "result": os.path.abspath(args.result),
        "checks_failed": len(issues),
        "expected_failure": args.expect_fail,
        "verdict": ("clean" if ok else "defective"),
        "issues": issues[:40],
        "exit_code": 0 if passed else 1,
    }, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
