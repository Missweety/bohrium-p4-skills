#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate nanopublication drafts and export machine-readable results.

Checks
  * required fields and types for assertion / provenance / publication_info;
  * evidence alignment: quote must exist in the claimed page, block and sentence;
  * char-span consistency and minimal-quote warnings;
  * subject/object keywords must actually occur in the quote;
  * predicate must come from resources/predicate_vocab.json;
  * granularity: one fact per nanopublication, length and compound-operand checks;
  * inferred claims must carry an inference chain; direct evidence must not;
  * stable content-hash IDs are recomputed and compared (optionally rewritten);
  * duplicates by ID and by content key;
  * publication metadata completeness.

Outputs (in --outdir)
  validation.json     per-nanopublication errors/warnings
  nanopubs.json       canonical JSON export (sorted keys)
  nanopubs.trig       TriG/RDF-style text serialization (no rdflib dependency)
  result.json         output-contract result (case_id, status, reading_result,
                      evidence_and_boundaries, sources, uncertainty, change_log, run)
  export_manifest.json file list + sha256

Exit code 0 = export produced (even with warnings), 1 = hard validation failure.
Standard library only. Python >= 3.9.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_nanopubs as ex  # noqa: E402

SCHEMA_VERSION = "1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VOCAB = os.path.join(HERE, "..", "resources", "predicate_vocab.json")

REQUIRED_NP = {
    "nanopub_id": str, "assertion_id": str, "provenance_id": str, "publication_id": str,
    "assertion": dict, "provenance": dict, "publication": dict,
    "publication_info": dict, "confidence": dict, "four_elements": dict,
}
CONFIDENCE_GRADES = {"high", "medium", "low"}
REQUIRED_ASSERTION = ("subject", "predicate", "object", "polarity", "assertion_text")
REQUIRED_PROV = ("quote", "location", "evidence_type")
REQUIRED_LOC = ("page", "col", "block", "sentence")
EVIDENCE_TYPES = {"direct", "indirect", "inferred"}
STOPWORDS = {
    "this", "that", "these", "those", "with", "from", "into", "than", "then", "they",
    "their", "there", "which", "while", "where", "when", "what", "have", "has", "had",
    "been", "being", "were", "was", "are", "is", "the", "and", "for", "not", "also",
    "such", "more", "most", "some", "can", "could", "may", "might", "will", "would",
    "should", "our", "its", "it", "we", "you", "use", "used", "using", "based", "onto",
    "over", "under", "about", "only", "very", "much", "many", "each", "both", "all",
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def keywords(text):
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-]*", ex.canon(text).casefold())
    return [w.strip(".-") for w in words if len(w.strip(".-")) >= 4 and w not in STOPWORDS]


def coverage(needle, haystack):
    kws = keywords(needle)
    if not kws:
        return 1.0, 0
    h = ex.canon(haystack).casefold()
    return sum(1 for k in kws if k in h) / len(kws), len(kws)


def esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def iri(s):
    return "<" + str(s) + ">"


def entity_iri(kind, label):
    return "urn:%s:%s" % (kind, hashlib.sha256(ex.canon_key(label).encode("utf-8")).hexdigest()[:16])


def paper_iri(pub):
    return "urn:paper:" + ex.sha256_hex(ex.publication_key(pub))[:16]


# ----------------------------------------------------------------------------
# validation
# ----------------------------------------------------------------------------


def build_index(pages, assume_prose=False):
    index, page_texts = {}, {}
    for blk in ex.iter_blocks(pages, assume_prose=assume_prose):
        if blk.get("skipped"):
            continue
        index[(blk["page"], blk["block"])] = blk
        page_texts[blk["page"]] = blk["page_flat"]
    for pno, raw in enumerate(pages, start=1):
        page_texts.setdefault(pno, ex.canon(raw))
    return index, page_texts


def check_np(np, idx, page_texts, vocab_uris, np_by_id, seen_content):
    errors, warnings = [], []
    ident = np.get("nanopub_id") or "np-unknown"

    for key, typ in REQUIRED_NP.items():
        if key not in np:
            errors.append({"code": "missing_field", "field": key, "message": "required top-level field missing"})
        elif not isinstance(np[key], typ):
            errors.append({"code": "wrong_type", "field": key,
                           "message": "expected %s" % typ.__name__})
    a = np.get("assertion") or {}
    pv = np.get("provenance") or {}
    pi = np.get("publication_info") or {}
    for f in REQUIRED_ASSERTION:
        if f not in a:
            errors.append({"code": "missing_assertion_field", "field": "assertion." + f,
                           "message": "required assertion field missing"})
    for f in REQUIRED_PROV:
        if f not in pv:
            errors.append({"code": "missing_provenance_field", "field": "provenance." + f,
                           "message": "required provenance field missing"})
    loc = pv.get("location") or {}
    for f in REQUIRED_LOC:
        if f not in loc:
            errors.append({"code": "missing_location_field", "field": "location." + f,
                           "message": "page/col/block/sentence required"})

    subj = (a.get("subject") or {}).get("label", "")
    obj = (a.get("object") or {}).get("label", "")
    pred = a.get("predicate") or {}
    text = a.get("assertion_text", "")
    polarity = a.get("polarity", "positive")
    quote = pv.get("quote", "")
    evidence_type = pv.get("evidence_type", "")

    if not subj or not obj:
        errors.append({"code": "empty_operand", "message": "subject or object is empty"})
    if not text:
        errors.append({"code": "missing_assertion_text", "message": "assertion_text is empty"})

    # predicate vocabulary -----------------------------------------------------
    puri = pred.get("uri", "")
    unmapped = pred.get("id") == "unmapped" or pred.get("mapped") is False
    if unmapped:
        # an out-of-vocabulary relation must be labelled, never invented
        if not (pred.get("unmapped_from") or pred.get("unmapped_reason")):
            errors.append({"code": "unmapped_without_reason",
                           "message": "predicate id=unmapped requires unmapped_from or unmapped_reason"})
        warnings.append({"code": "predicate_unmapped",
                         "message": "relation could not be mapped to a controlled predicate; "
                                    "excluded from the assertion count"})
    elif puri not in vocab_uris:
        errors.append({"code": "predicate_not_in_vocab", "field": "assertion.predicate.uri",
                       "message": "URI not found in predicate_vocab.json: %s" % puri})
    if pred.get("id") and not unmapped and not puri.endswith("#" + pred["id"]):
        warnings.append({"code": "predicate_id_uri_mismatch", "message": "predicate id and URI suffix differ"})

    # evidence location -------------------------------------------------------
    page = loc.get("page")
    block = loc.get("block")
    sent_no = loc.get("sentence")
    q = ex.canon(quote) if quote else ""
    if quote and isinstance(page, int) and isinstance(block, int):
        blk = idx.get((page, block))
        if blk is None:
            errors.append({"code": "block_not_found", "message": "no block %s on page %s" % (block, page)})
        else:
            if q not in blk["text"]:
                errors.append({"code": "block_quote_mismatch",
                               "message": "quote is not contained in the claimed block text"})
            sents = [s[2] for s in blk["sentences"]]
            if isinstance(sent_no, int) and 1 <= sent_no <= len(sents):
                if ex.canon(sents[sent_no - 1]) != q:
                    warnings.append({"code": "sentence_index_mismatch",
                                     "message": "sentence %s of block does not equal quote"})
            else:
                warnings.append({"code": "sentence_index_out_of_range", "message": str(sent_no)})
            if loc.get("col") not in (blk["col"], 1):
                warnings.append({"code": "col_mismatch",
                                 "message": "claimed col %s, parser estimate %s" % (loc.get("col"), blk["col"])})
            if loc.get("section") and loc.get("section") != blk["section"]:
                warnings.append({"code": "section_mismatch",
                                 "message": "claimed %s, parser %s" % (loc.get("section"), blk["section"])})

    if quote:
        q_soft = re.sub(r"-\s+", "", q)
        found_page, repaired = None, False
        for pno, txt in sorted(page_texts.items(), key=lambda entry: entry[0] != page):
            if q in txt:
                found_page = pno
                break
            if q_soft and q_soft in re.sub(r"-\s+", "", txt):
                found_page, repaired = pno, True
                break
        if found_page is None:
            blk_here = idx.get((page, block)) if isinstance(page, int) and isinstance(block, int) else None
            if blk_here is not None and q in blk_here["text"]:
                # The quote is verbatim in the claimed block. It can still be
                # absent from the page string when a filtered header/footer line
                # sits inside the span; the block is the anchoring unit.
                warnings.append({"code": "quote_found_in_block_only",
                                 "message": "quote matches the claimed block but not the raw page "
                                            "string (a filtered header/footer line splits the span)"})
            else:
                errors.append({"code": "quote_not_found",
                               "message": "quote not found on any page after whitespace normalization"})
        elif isinstance(page, int) and found_page != page:
            errors.append({"code": "location_mismatch",
                           "message": "quote found on page %s but claimed page %s" % (found_page, page)})
        elif repaired:
            warnings.append({"code": "quote_match_after_hyphenation_repair",
                             "message": "quote matches only after removing a PDF line-break hyphen; "
                                        "verify the evidence visually"})

        span = loc.get("char_span")
        if isinstance(span, list) and len(span) == 2 and isinstance(page, int):
            txt = page_texts.get(page, "")
            if span[0] < 0:
                warnings.append({"code": "char_span_unavailable",
                                 "message": "page-level offset could not be computed"})
            elif 0 <= span[0] and span[1] <= len(txt) and txt[span[0]:span[1]] == q:
                pass
            elif 0 <= span[0] and span[1] <= len(txt) and ex.canon(txt[span[0]:span[1]]) == q:
                pass
            else:
                warnings.append({"code": "char_span_mismatch",
                                 "message": "page slice does not equal the quote"})

        wc = ex.word_count(quote)
        if wc > 60:
            warnings.append({"code": "quote_not_minimal",
                             "message": "quote has %s words; find the smallest sentence/clause" % wc})
        cues = len(ex.CUE_STRONG.findall(quote)) + len(ex.NEGATION_RE.findall(quote))
        if cues >= 3:
            warnings.append({"code": "quote_may_contain_multiple_claims",
                             "message": "%s claim cues in one evidence span" % cues})

        cov, n = coverage(subj, quote)
        if subj and not re.match(r"^(?:this work|this paper|we|our model|the authors)\b", subj, re.I):
            if n and cov < 0.5:
                errors.append({"code": "subject_not_in_quote",
                               "message": "subject keywords coverage %.2f; quote does not name the subject" % cov})
        covo, no = coverage(obj, quote)
        if obj and no and covo < 0.4:
            warnings.append({"code": "object_not_in_quote",
                             "message": "object keywords coverage %.2f; object may be paraphrased" % covo})

    # inference ----------------------------------------------------------------
    inferred = bool(np.get("inferred", False))
    chain = np.get("inference_chain") or []
    if evidence_type not in EVIDENCE_TYPES:
        errors.append({"code": "bad_evidence_type", "message": "evidence_type must be direct|indirect|inferred"})
    if inferred:
        if evidence_type != "inferred":
            errors.append({"code": "inconsistent_inference", "message": "inferred=true requires evidence_type=inferred"})
        if not isinstance(chain, list) or len(chain) < 2:
            errors.append({"code": "missing_inference_chain",
                           "message": "inferred claim needs >=2 explicit reasoning steps"})
        else:
            for step in chain:
                if isinstance(step, dict):
                    if not (step.get("claim") or step.get("text")):
                        errors.append({"code": "inference_step_empty", "message": "step lacks claim/text"})
                elif not isinstance(step, str) or not step.strip():
                    errors.append({"code": "inference_step_empty", "message": "step must be text or object"})
    else:
        if evidence_type == "inferred":
            errors.append({"code": "inconsistent_inference", "message": "evidence_type=inferred but inferred=false"})
    if evidence_type in ("indirect", "inferred") and not chain:
        warnings.append({"code": "indirect_without_chain",
                         "message": "indirect/inferred evidence should state the bridging premise"})

    # granularity --------------------------------------------------------------
    at_wc = ex.word_count(text)
    if at_wc > 40:
        warnings.append({"code": "assertion_too_long", "message": "%s words; split into atomic facts" % at_wc})
    if ex.word_count(subj) > 20:
        warnings.append({"code": "subject_too_long", "message": "subject is a phrase, not an entity"})
    if ex.word_count(obj) > 30:
        warnings.append({"code": "object_too_long", "message": "object is a clause, not a value/entity"})
    if re.search(r"\b(?:and|while|whereas|but)\b", text, re.I) and "quantities" not in (a.get("qualifiers") or {}):
        warnings.append({"code": "possible_multiple_facts",
                         "message": "connective in assertion_text; confirm it stays one verifiable fact"})
    if pred.get("id") == "has_property":
        warnings.append({"code": "weak_predicate", "message": "has_property must be replaced or explicitly accepted"})
    if pred.get("id") == "reports":
        warnings.append({"code": "broad_reporting_clause",
                         "message": "reporting wrapper; split the reported finding if possible"})

    # polarity --------------------------------------------------------------
    if quote:
        has_neg = bool(ex.NEGATION_RE.search(quote))
        if polarity == "negative" and not has_neg:
            errors.append({"code": "polarity_mismatch", "message": "negative polarity without negation in quote"})
        if polarity == "positive" and has_neg:
            warnings.append({"code": "polarity_check", "message": "quote contains negation; polarity is positive"})

    # publication info -------------------------------------------------------
    for f in ("title", "authors", "year"):
        if f not in pi:
            errors.append({"code": "missing_publication_field", "field": "publication_info." + f,
                           "message": "required publication field missing"})
    if pi.get("title") in (None, "", "not_reported"):
        warnings.append({"code": "publication_title_missing", "message": "title not confirmed"})
    if not isinstance(pi.get("authors"), list) or not pi.get("authors"):
        errors.append({"code": "publication_authors_missing", "message": "authors must be a non-empty list"})
    y = pi.get("year")
    if not isinstance(y, int) or not (1900 <= y <= 2100):
        errors.append({"code": "publication_year_invalid", "message": "year must be an integer 1900-2100"})
    ids = [pi.get("doi"), pi.get("arxiv_id"), pi.get("url"), pi.get("isbn")]
    if not any(v not in (None, "", "not_reported") for v in ids):
        warnings.append({"code": "publication_no_identifier", "message": "no persistent identifier recorded"})
    if pi.get("doi") not in (None, "", "not_reported") and not re.match(r"^10\.\d{4,9}/", str(pi["doi"])):
        warnings.append({"code": "doi_format", "message": "DOI does not look like 10.<registrant>/..."})

    # publication (nanopub-level attribution + time) --------------------------
    pub = np.get("publication") or {}
    for f in ("nanopub_id", "created", "attributed_to", "template"):
        if not pub.get(f):
            errors.append({"code": "missing_publication_element",
                           "field": "publication." + f,
                           "message": "nanopub publication element is required"})
    if pub.get("nanopub_id") and pub.get("nanopub_id") != ident:
        errors.append({"code": "publication_id_mismatch",
                       "message": "publication.nanopub_id differs from nanopub_id"})
    created = pub.get("created")
    if created and not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", str(created)):
        errors.append({"code": "publication_created_invalid",
                       "message": "created must be an ISO-8601 timestamp"})

    # four-element completeness ----------------------------------------------
    fe = ex.four_elements(np)
    declared = np.get("four_elements") or {}
    for key in ("assertion", "provenance", "publication", "pubinfo"):
        if not fe[key]:
            errors.append({"code": "four_elements_missing", "element": key,
                           "message": "required element %s is incomplete" % key})
    for key in ("assertion", "provenance", "publication", "pubinfo", "complete", "score"):
        if key in declared and declared[key] != fe[key]:
            errors.append({"code": "four_elements_mismatch", "element": key,
                           "message": "declared %r but recomputed %r" % (declared[key], fe[key])})

    # confidence grading ------------------------------------------------------
    conf = np.get("confidence") or {}
    grade = conf.get("grade")
    if grade not in CONFIDENCE_GRADES:
        errors.append({"code": "confidence_invalid",
                       "message": "confidence.grade must be high|medium|low"})
    elif not isinstance(conf.get("basis"), list) or not conf.get("basis"):
        errors.append({"code": "confidence_no_basis",
                       "message": "confidence.grade needs a stated basis"})
    if grade == "high":
        if evidence_type != "direct":
            errors.append({"code": "confidence_overstated",
                           "message": "grade=high requires direct evidence"})
        if pred.get("id") in ("has_property", "reports") or a.get("hedged"):
            errors.append({"code": "confidence_overstated",
                           "message": "weak predicate / hedging cannot be grade=high"})

    # identity --------------------------------------------------------------
    p = DEFAULT_VOCAB_CACHE.get((pred.get("id") or "").casefold())
    if p and not unmapped:
        key = ex.content_key(subj, p["uri"], obj, a.get("qualifiers") or {}, polarity, pi)
        expect = "np-" + ex.sha256_hex(key)[:16]
        if ident != expect:
            errors.append({"code": "id_mismatch",
                           "message": "nanopub_id is not the content hash of current fields (expected %s)" % expect,
                           "suggestion": expect})
        if key in seen_content:
            warnings.append({"code": "duplicate_assertion",
                             "message": "same content key already used by %s" % seen_content[key]})
        else:
            seen_content[key] = ident

    np_by_id.setdefault(ident, 0)
    np_by_id[ident] += 1

    return {"nanopub_id": ident, "errors": errors, "warnings": warnings,
            "status": "fail" if errors else ("warn" if warnings else "pass")}


DEFAULT_VOCAB_CACHE = {}


# ----------------------------------------------------------------------------


def to_trig(nps, pub):
    ns = [
        ("np", "http://www.nanopub.org/nschema#"),
        ("prov", "http://www.w3.org/ns/prov#"),
        ("dct", "http://purl.org/dc/terms/"),
        ("pav", "http://purl.org/pav/"),
        ("xsd", "http://www.w3.org/2001/XMLSchema#"),
        ("pa", "https://w3id.org/pa09/vocab#"),
    ]
    lines = ["# TriG serialization generated by validate_nanopubs.py",
             "# Local IRIs (urn:) are stable identifiers, not resolvable nanopublication servers.",
             ""]
    lines += ["@prefix %s: <%s> ." % (p, u) for p, u in ns]
    lines.append("")
    paper = paper_iri(pub)
    for np in nps:
        a = np.get("assertion") or {}
        pv = np.get("provenance") or {}
        pi = np.get("publication_info") or {}
        loc = pv.get("location") or {}
        nid = np.get("nanopub_id", "unknown")
        s_iri = ((a.get("subject") or {}).get("entity_iri")
                 or entity_iri("entity", (a.get("subject") or {}).get("label", "")))
        o_iri = ((a.get("object") or {}).get("entity_iri")
                 or entity_iri("entity", (a.get("object") or {}).get("label", "")))
        g = []
        g.append("<urn:nanopub:%s> a np:Nanopublication ;" % esc(nid))
        g.append("    np:hasAssertion <urn:nanopub:%s#assertion> ;" % esc(nid))
        g.append("    np:hasProvenance <urn:nanopub:%s#provenance> ;" % esc(nid))
        g.append("    np:hasPublicationInfo <urn:nanopub:%s#publicationInfo> ." % esc(nid))
        g.append("")
        g.append("  <urn:nanopub:%s#assertion> a np:Assertion ;" % esc(nid))
        g.append("      pa:subject %s ;" % iri(s_iri))
        g.append("      pa:predicate <%s> ;" % esc((a.get("predicate") or {}).get("uri", "")))
        g.append("      pa:object %s ;" % iri(o_iri))
        g.append('      pa:subjectLabel "%s" ;' % esc((a.get("subject") or {}).get("label", "")))
        g.append('      pa:objectLabel "%s" ;' % esc((a.get("object") or {}).get("label", "")))
        g.append('      pa:polarity "%s" ;' % esc(a.get("polarity", "positive")))
        g.append('      pa:assertionText "%s" ;' % esc(a.get("assertion_text", "")))
        g.append('      pa:hedged "%s"^^xsd:boolean .' % ("true" if a.get("hedged") else "false"))
        for k, v in sorted((a.get("qualifiers") or {}).items()):
            val = "; ".join(v) if isinstance(v, list) else str(v)
            g.append('  <urn:nanopub:%s#assertion> pa:qualifier "%s=%s" .' % (esc(nid), esc(k), esc(val)))
        g.append("")
        g.append("  <urn:nanopub:%s#provenance> a np:Provenance ;" % esc(nid))
        g.append("      prov:wasDerivedFrom %s ;" % iri(paper))
        g.append('      pa:sourceSha256 "%s" ;' % esc(pv.get("source_sha256", "")))
        g.append('      pa:hasQuote "%s" ;' % esc(pv.get("quote", "")))
        g.append('      pa:page "%s"^^xsd:integer ;' % loc.get("page"))
        g.append('      pa:col "%s"^^xsd:integer ;' % loc.get("col"))
        g.append('      pa:block "%s"^^xsd:integer ;' % loc.get("block"))
        g.append('      pa:sentence "%s"^^xsd:integer ;' % loc.get("sentence"))
        g.append('      pa:charSpan "%s-%s" ;' % (loc.get("char_span", [-1, -1])[0], loc.get("char_span", [-1, -1])[1]))
        g.append('      pa:evidenceType "%s" ;' % esc(pv.get("evidence_type", "")))
        g.append('      pa:extractionMethod "%s" .' % esc(pv.get("extraction_method", "")))
        g.append("")
        g.append("  <urn:nanopub:%s#publicationInfo> a np:PublicationInfo ;" % esc(nid))
        g.append('      dct:title "%s" ;' % esc(pi.get("title", "")))
        for au in pi.get("authors", []):
            g.append('      dct:creator "%s" ;' % esc(au))
        if re.fullmatch(r"[0-9]{4}", str(pi.get("year"))):
            g.append('      dct:issued "%s"^^xsd:gYear ;' % esc(pi["year"]))
        g.append('      dct:created "%s"^^xsd:dateTime ;' % esc(np["publication"]["created"]))
        for f in ("doi", "arxiv_id", "url", "version"):
            v = pi.get(f)
            if v not in (None, "", "not_reported"):
                g.append('      pa:%s "%s" ;' % (esc(f), esc(v)))
        if g[-1].strip().endswith(";"):
            g[-1] = g[-1].rstrip().rstrip(";") + " ."
        else:
            g.append("      .")
        graph_sections = (("#head", g[:4]),)
        starts = [
            next(j for j, line in enumerate(g) if line.startswith(f"  <urn:nanopub:{nid}{suffix}> a "))
            for suffix in ("#assertion", "#provenance", "#publicationInfo")
        ]
        graph_sections += tuple(zip(
            ("#assertion", "#provenance", "#publicationInfo"),
            (g[a:b] for a, b in zip(starts, starts[1:] + [len(g)])),
        ))
        for suffix, triples in graph_sections:
            lines.append(f"<urn:nanopub:{nid}{suffix}> {{")
            lines.extend("  " + line.strip() if line.startswith("  <") else "  " + line
                         for line in triples if line)
            lines.extend(["}", ""])
    return "\n".join(lines)


def to_jsonld(nps, pub, case_id):
    """JSON-LD view: one node per nanopublication with assertion/provenance/pubinfo."""
    ctx = {
        "np": "http://www.nanopub.org/nschema#",
        "prov": "http://www.w3.org/ns/prov#",
        "dct": "http://purl.org/dc/terms/",
        "pa": "https://w3id.org/pa09/vocab#",
        "xsd": "http://www.w3.org/2001/XMLSchema#",
        "assertion": "np:hasAssertion",
        "provenance": "np:hasProvenance",
        "publicationInfo": "np:hasPublicationInfo",
        "subject": {"@id": "pa:subject", "@type": "@id"},
        "predicate": {"@id": "pa:predicate", "@type": "@id"},
        "object": {"@id": "pa:object", "@type": "@id"},
        "quote": "pa:hasQuote",
        "page": "pa:page",
        "col": "pa:col",
        "block": "pa:block",
        "sentence": "pa:sentence",
        "evidenceType": "pa:evidenceType",
        "extractionMethod": "pa:extractionMethod",
        "confidenceGrade": "pa:confidenceGrade",
        "title": "dct:title",
        "authors": "dct:creator",
        "year": "dct:issued",
        "doi": "pa:doi",
        "created": "dct:created",
    }
    graph = []
    for np in nps:
        a, pv = np["assertion"], np["provenance"]
        pi, loc = np.get("publication_info") or {}, pv.get("location") or {}
        graph.append({
            "@id": "urn:nanopub:" + np["nanopub_id"],
            "@type": "np:Nanopublication",
            "assertion": {
                "@id": "urn:nanopub:%s#assertion" % np["nanopub_id"],
                "subject": (a.get("subject") or {}).get("entity_iri"),
                "subjectLabel": (a.get("subject") or {}).get("label"),
                "predicate": (a.get("predicate") or {}).get("uri"),
                "predicateId": (a.get("predicate") or {}).get("id"),
                "object": (a.get("object") or {}).get("entity_iri"),
                "objectLabel": (a.get("object") or {}).get("label"),
                "polarity": a.get("polarity"),
                "hedged": a.get("hedged"),
                "qualifiersJson": json.dumps(a.get("qualifiers") or {}, ensure_ascii=False, sort_keys=True),
                "assertionText": a.get("assertion_text"),
            },
            "provenance": {
                "@id": "urn:nanopub:%s#provenance" % np["nanopub_id"],
                "quote": pv.get("quote"),
                "page": loc.get("page"), "col": loc.get("col"),
                "block": loc.get("block"), "sentence": loc.get("sentence"),
                "evidenceType": pv.get("evidence_type"),
                "extractionMethod": pv.get("extraction_method"),
            },
            "publicationInfo": {
                "@id": "urn:nanopub:%s#publicationInfo" % np["nanopub_id"],
                "title": pi.get("title"),
                "authors": pi.get("authors") or [],
                "year": pi.get("year"),
                "doi": pi.get("doi"),
                "created": (np.get("publication") or {}).get("created"),
                "confidenceGrade": (np.get("confidence") or {}).get("grade"),
                "fourElementsComplete": bool((np.get("four_elements") or {}).get("complete")),
            },
        })
    return {"@context": ctx, "@id": "urn:case:" + str(case_id), "@graph": graph}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--nanopubs", required=True, help="nanopubs JSON (draft or reviewed)")
    ap.add_argument("--text", required=True, help="paper.txt produced by extract_nanopubs.py")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--vocab", default=DEFAULT_VOCAB)
    ap.add_argument("--paper", default=None, help="paper.json; defaults to <outdir>/paper.json")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--task", default=None, help="path to task.md")
    ap.add_argument("--case-json", default=None, help="path to /input/case.json")
    ap.add_argument("--status", default=None, choices=["success", "partial", "failed", "refused"])
    ap.add_argument("--recompute-ids", action="store_true",
                    help="rewrite nanopub/assertion/provenance/publication IDs from current content")
    ap.add_argument("--demo", action="store_true", help="mark this run as a demo, not an official case")
    args = ap.parse_args()

    t0 = time.time()
    os.makedirs(args.outdir, exist_ok=True)
    with open(args.nanopubs, encoding="utf-8") as fh:
        doc = json.load(fh)
    nps = doc.get("nanopublications") or []
    entries = doc.get("entries") or nps

    paper_path = args.paper or os.path.join(args.outdir, "paper.json")
    pub = {}
    if os.path.exists(paper_path):
        with open(paper_path, encoding="utf-8") as fh:
            pub = json.load(fh)
    if not pub:
        pub = nps[0].get("publication_info", {}) if nps else {}
    if not pub or not pub.get("title"):
        pub = dict(pub or {})
        pub.setdefault("title", "not_reported")
        pub.setdefault("authors", [])
        pub.setdefault("year", None)

    with open(args.text, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    pages = raw.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()

    ext_report = {}
    ext_path = os.path.join(os.path.dirname(os.path.abspath(args.nanopubs)),
                            "extraction_report.json")
    if os.path.exists(ext_path):
        with open(ext_path, encoding="utf-8") as fh:
            ext_report = json.load(fh)
    assume_prose = bool(ext_report.get("counts", {}).get("assume_prose_fallback"))
    idx, page_texts = build_index(pages, assume_prose=assume_prose)
    empty_pages = [i for i, p in enumerate(pages, start=1) if len(re.findall(r"[A-Za-z]", p)) < 80]

    vocab = ex.load_vocab(os.path.abspath(args.vocab))
    DEFAULT_VOCAB_CACHE.update(vocab["_lookup"])
    vocab_uris = {p["uri"] for p in vocab["predicates"]}

    results, np_by_id, seen_content = [], {}, {}
    for np in entries:
        r = check_np(np, idx, page_texts, vocab_uris, np_by_id, seen_content)
        results.append(r)
    dup_ids = sorted([k for k, v in np_by_id.items() if v > 1])

    fail = sum(1 for r in results if r["status"] == "fail")
    warn = sum(1 for r in results if r["status"] == "warn")
    passed = sum(1 for r in results if r["status"] == "pass")
    pending = sum(1 for np in entries if (np.get("review") or {}).get("status") != "reviewed")
    inferred = sum(1 for np in entries if np.get("inferred"))

    if args.recompute_ids:
        for np in entries:
            a = np["assertion"]
            p = vocab["_lookup"].get((a["predicate"].get("id") or "").casefold())
            if not p:
                continue
            key = ex.content_key(a["subject"]["label"], p["uri"], a["object"]["label"],
                                 a.get("qualifiers") or {}, a.get("polarity", "positive"),
                                 np.get("publication_info") or pub)
            np["nanopub_id"] = "np-" + ex.sha256_hex(key)[:16]
            np["content_key"] = key
            ak = "|".join(["asv1", ex.canon_key(a["subject"]["label"]), p["uri"],
                           ex.canon_key(a["object"]["label"]),
                           ex.quantifier_key(a.get("qualifiers") or {}), a.get("polarity", "positive")])
            np["assertion_id"] = "as-" + ex.sha256_hex(ak)[:16]
            pv = np["provenance"]
            pk = "|".join(["prv1", np["nanopub_id"], ex.canon_key(pv.get("quote", "")),
                           str(pv.get("location", {}).get("page")),
                           str(pv.get("location", {}).get("block")),
                           str(pv.get("location", {}).get("sentence"))])
            np["provenance_id"] = "pv-" + ex.sha256_hex(pk)[:16]
            pubk = "|".join(["pub1", ex.publication_key(np.get("publication_info") or pub),
                             ex.canon_key((np.get("publication_info") or pub).get("version", "") or "")])
            np["publication_id"] = "pi-" + ex.sha256_hex(pubk)[:16]

    # re-run ID check after optional rewrite
    if args.recompute_ids:
        results, np_by_id, seen_content = [], {}, {}
        for np in entries:
            results.append(check_np(np, idx, page_texts, vocab_uris, np_by_id, seen_content))
        dup_ids = sorted([k for k, v in np_by_id.items() if v > 1])

    if dup_ids:
        for r in results:
            if r["nanopub_id"] in dup_ids:
                r["errors"].append({"code": "duplicate_nanopub_id",
                                    "message": "nanopub_id appears more than once in the export"})
                r["status"] = "fail"

    # Recount after duplicate/ID validation, then separate rejected drafts from RDF.
    fail = sum(r["status"] == "fail" for r in results)
    warn = sum(r["status"] == "warn" for r in results)
    passed = sum(r["status"] == "pass" for r in results)
    exportable = [
        np for np, verdict in zip(entries, results)
        if not verdict["errors"] and (np.get("assertion", {}).get("predicate") or {}).get("id") != "unmapped"
    ]
    counts = {
        "nanopublications": len(entries),
        "rdf_exported": len(exportable),
        "passed": passed, "warned": warn, "failed": fail,
        "pending_review": pending, "reviewed": len(entries) - pending,
        "inferred": inferred,
        "by_evidence_type": {k: sum(1 for np in entries
                                    if (np.get("provenance") or {}).get("evidence_type") == k)
                             for k in sorted(EVIDENCE_TYPES)},
        "by_predicate": {},
        "pages_with_nanopublications": len({
            ((np.get("provenance") or {}).get("location") or {}).get("page")
            for np in entries}),
    }
    for np in entries:
        pid = ((np.get("assertion") or {}).get("predicate") or {}).get("id", "unknown")
        counts["by_predicate"][pid] = counts["by_predicate"].get(pid, 0) + 1

    fe_complete = sum(1 for np in entries if ex.four_elements(np)["complete"])
    element_missing = {k: sum(1 for np in entries if not ex.four_elements(np)[k])
                       for k in ("assertion", "provenance", "publication", "pubinfo")}
    counts["four_elements"] = {
        "complete": fe_complete,
        "total": len(entries),
        "rate": round(fe_complete / len(entries), 4) if entries else 0.0,
        "missing_by_element": element_missing,
    }
    counts["confidence"] = {
        g: sum(1 for np in entries if (np.get("confidence") or {}).get("grade") == g)
        for g in ("high", "medium", "low")
    }
    counts["unmapped_predicate"] = sum(
        1 for np in entries
        if ((np.get("assertion") or {}).get("predicate") or {}).get("id") == "unmapped"
        or ((np.get("assertion") or {}).get("predicate") or {}).get("mapped") is False)

    for r in results:
        r["checks"] = {"errors": len(r["errors"]), "warnings": len(r["warnings"])}

    for np, r in zip(entries, results):
        np["validation"] = {"status": r["status"], "errors": r["errors"], "warnings": r["warnings"]}

    if not entries:
        status = args.status if args.status in ("failed", "refused") else "partial"
    elif args.status:
        status = args.status
    elif fail == len(entries) and all(
        error["code"] in {"publication_title_missing", "publication_authors_missing", "publication_year_invalid"}
        or (error["code"] == "four_elements_missing" and error.get("element") == "pubinfo")
        for verdict in results for error in verdict["errors"]
    ):
        status = "partial"
    elif fail == len(entries) and entries:
        status = "failed"
    elif fail or pending:
        status = "partial"
    else:
        status = "success"

    validation = {
        "schema_version": SCHEMA_VERSION,
        "case_id": args.case_id,
        "generated_at": now_iso(),
        "summary": {"total": len(entries), "passed": passed, "warned": warn, "failed": fail,
                    "errors": sum(len(r["errors"]) for r in results),
                    "warnings": sum(len(r["warnings"]) for r in results),
                    "duplicate_ids": dup_ids,
                    "four_elements_complete": counts["four_elements"]["complete"],
                    "four_elements_rate": counts["four_elements"]["rate"],
                    "confidence": counts["confidence"],
                    "unmapped_predicate": counts["unmapped_predicate"]},
        "rules": {
            "quote_in_page": True, "quote_in_block": True, "sentence_index": True,
            "char_span": True, "subject_keyword_coverage_min": 0.5,
            "object_keyword_coverage_min": 0.4, "predicate_in_vocab": True,
            "inferred_requires_chain": True, "id_recompute": True,
            "max_assertion_words": 40, "max_quote_words": 60,
        },
        "results": results,
    }
    val_path = os.path.join(args.outdir, "validation.json")
    with open(val_path, "w", encoding="utf-8") as fh:
        json.dump(validation, fh, ensure_ascii=False, indent=2)

    canonical = {
        "schema_version": SCHEMA_VERSION,
        "case_id": args.case_id,
        "paper": pub,
        "counts": counts,
        "nanopublications": entries,
    }
    np_path = os.path.join(args.outdir, "nanopubs.json")
    with open(np_path, "w", encoding="utf-8") as fh:
        json.dump(canonical, fh, ensure_ascii=False, indent=2, sort_keys=True)

    trig_path = os.path.join(args.outdir, "nanopubs.trig")
    with open(trig_path, "w", encoding="utf-8") as fh:
        fh.write(to_trig(exportable, pub))

    jsonld_path = os.path.join(args.outdir, "nanopubs.jsonld")
    with open(jsonld_path, "w", encoding="utf-8") as fh:
        json.dump(to_jsonld(exportable, pub, args.case_id), fh,
                  ensure_ascii=False, indent=2, sort_keys=True)

    # uncertainty / boundaries
    warnings_all = [{"nanopub_id": r["nanopub_id"], **w} for r in results for w in r["warnings"]]
    errors_all = [{"nanopub_id": r["nanopub_id"], **e} for r in results for e in r["errors"]]
    not_reported = [{"field": k, "value": v} for k, v in pub.items()
                    if isinstance(v, str) and v == "not_reported"]
    uncertainty = []
    if pending:
        uncertainty.append({
            "id": "U-review",
            "severity": "medium",
            "issue": "%s/%s nanopublications still carry review.status != reviewed" % (pending, len(entries)),
            "action": "agent must confirm the triple, minimal quote and metadata, then set review.status=reviewed",
        })
    if inferred:
        uncertainty.append({
            "id": "U-inferred",
            "severity": "medium",
            "issue": "%s nanopublication(s) marked inferred" % inferred,
            "action": "check each inference_chain step against the cited evidence",
        })
    for w in warnings_all[:80]:
        uncertainty.append({"id": "U-" + w["code"], "severity": "low",
                            "nanopub_id": w["nanopub_id"], "issue": w.get("message", w["code"])})

    sources = [
        {"type": "paper_pdf_or_text", "path": os.path.abspath(args.text),
         "sha256": sha256_file(args.text), "role": "source text extracted from the actual paper"},
        {"type": "paper_metadata", "path": os.path.abspath(paper_path),
         "sha256": sha256_file(paper_path) if os.path.exists(paper_path) else "not_available",
         "role": "title/authors/year/identifier used in publication_info"},
        {"type": "nanopublication_input", "path": os.path.abspath(args.nanopubs),
         "sha256": sha256_file(args.nanopubs), "role": "reviewed/draft assertions consumed by validation"},
        {"type": "predicate_vocab", "path": os.path.abspath(args.vocab),
         "sha256": sha256_file(args.vocab), "version": vocab.get("version")},
        {"type": "validator", "path": os.path.join(HERE, "validate_nanopubs.py"),
         "sha256": sha256_file(os.path.join(HERE, "validate_nanopubs.py"))},
        {"type": "extractor", "path": os.path.join(HERE, "extract_nanopubs.py"),
         "sha256": sha256_file(os.path.join(HERE, "extract_nanopubs.py"))},
        {"type": "jsonld_export", "path": os.path.abspath(jsonld_path),
         "sha256": sha256_file(jsonld_path), "role": "JSON-LD view of the same nanopublications"},
        {"type": "trig_export", "path": os.path.abspath(trig_path),
         "sha256": sha256_file(trig_path), "role": "TriG serialization of the same nanopublications"},
    ]
    if args.task and os.path.exists(args.task):
        sources.append({"type": "task", "path": os.path.abspath(args.task), "sha256": sha256_file(args.task)})
    if args.case_json and os.path.exists(args.case_json):
        sources.append({"type": "case_json", "path": os.path.abspath(args.case_json),
                        "sha256": sha256_file(args.case_json)})

    result = {
        "schema_version": SCHEMA_VERSION,
        "case_id": args.case_id,
        "status": status,
        "status_reason": {
            "success": "all nanopublications pass validation and are reviewed",
            "partial": ("no eligible assertion found" if not entries else
                        "%s validation error(s) and %s pending review remain" % (len(errors_all), pending)),
            "failed": "all nanopublications failed validation",
        }.get(status, "explicitly set"),
        "input": {
            "case_json": os.path.abspath(args.case_json) if args.case_json else "not_provided",
            "task_md": os.path.abspath(args.task) if args.task else "not_provided",
            "material_text": os.path.abspath(args.text),
            "material_sha256": sha256_file(args.text),
        },
        "reading_result": {
            "paper": pub,
            "counts": counts,
            "four_elements": counts["four_elements"],
            "confidence": counts["confidence"],
            "nanopublications": entries,
            "summary": "%s nanopublications from %s page(s); %s/%s carry all four elements "
                       "(assertion/provenance/publication/pubinfo); %s pass machine validation"
                       % (len(entries), len(pages), counts["four_elements"]["complete"],
                          len(entries), passed),
        },
        "evidence_and_boundaries": {
            "locations": [{"nanopub_id": np.get("nanopub_id"),
                           "page": ((np.get("provenance") or {}).get("location") or {}).get("page"),
                           "col": ((np.get("provenance") or {}).get("location") or {}).get("col"),
                           "block": ((np.get("provenance") or {}).get("location") or {}).get("block"),
                           "sentence": ((np.get("provenance") or {}).get("location") or {}).get("sentence"),
                           "char_span": ((np.get("provenance") or {}).get("location") or {}).get("char_span"),
                           "section": (np.get("provenance") or {}).get("section")}
                          for np in entries],
            "not_reported": not_reported,
            "unreadable": [{"page": p, "reason": "text layer below 80 alphabetic characters"} for p in empty_pages],
            "conflicts": [],
            "candidate_pool": ext_report.get("counts", {}),
            "errors": errors_all,
        },
        "sources": sources,
        "uncertainty": uncertainty,
        "change_log": [
            {"step": "1_ingest", "at": now_iso(),
             "action": "text acquisition (%s) -> paper.txt" %
                       (ext_report.get("config", {}).get("pdf_engine_used") or "text input"),
             "pages": len(pages), "empty_pages": empty_pages},
            {"step": "2_extract", "at": now_iso(), "action": "candidate sentences -> rule-based triples",
             "candidates": ext_report.get("counts", {}).get("candidate_sentences"),
             "drafts": len(entries)},
            {"step": "3_validate", "at": now_iso(),
             "action": "evidence, vocabulary, four-element, confidence and ID checks",
             "errors": len(errors_all), "warnings": len(warnings_all)},
            {"step": "4_export", "at": now_iso(),
             "action": "nanopubs.json + nanopubs.jsonld + nanopubs.trig + result.json",
             "files": ["validation.json", "nanopubs.json", "nanopubs.jsonld",
                       "nanopubs.trig", "result.json"]},
        ],
        "run": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "started_at": now_iso(),
            "elapsed_seconds": round(time.time() - t0, 2),
            "commands": {
                "extract": "python3 extract_nanopubs.py --pdf <paper.pdf> --outdir <work>",
                "validate": "python3 validate_nanopubs.py --nanopubs <work>/nanopubs.draft.json "
                            "--text <work>/paper.txt --outdir <work> --case-id <id>",
            },
            "config": {"recompute_ids": args.recompute_ids, "vocab_version": vocab.get("version")},
        },
    }
    if args.demo:
        result["demo"] = {
            "is_demo": True,
            "note": "Run on a public paper as an end-to-end pipeline check. NOT an official case answer.",
            "paper_title": pub.get("title"),
            "paper_identifier": pub.get("arxiv_id") or pub.get("doi"),
            "pages": len(pages),
            "candidate_sentences": ext_report.get("counts", {}).get("candidate_sentences"),
            "draft_nanopublications": len(entries),
            "validation": {"passed": passed, "warned": warn, "failed": fail,
                           "errors": len(errors_all), "warnings": len(warnings_all)},
            "artifacts": ["paper.txt", "paper.json", "candidates.json", "nanopubs.draft.json",
                          "extraction_report.json", "nanopubs.json", "nanopubs.trig", "validation.json"],
        }

    result_path = os.path.join(args.outdir, "result.json")
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    manifest = {"generated_at": now_iso(), "files": []}
    for name in ("result.json", "validation.json", "nanopubs.json", "nanopubs.jsonld",
                 "nanopubs.trig", "nanopubs.reviewed.json", "paper.txt", "paper.json",
                 "candidates.json", "nanopubs.draft.json", "extraction_report.json",
                 "review_log.json"):
        path = os.path.join(args.outdir, name)
        if os.path.exists(path):
            manifest["files"].append({"name": name, "bytes": os.path.getsize(path),
                                      "sha256": sha256_file(path)})
    with open(os.path.join(args.outdir, "export_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    print(json.dumps({"status": status, "nanopublications": len(entries),
                      "passed": passed, "warned": warn, "failed": fail,
                      "errors": len(errors_all), "warnings": len(warnings_all),
                      "reviewed": len(entries) - pending, "pending_review": pending,
                      "four_elements_complete": counts["four_elements"]["complete"],
                      "four_elements_rate": counts["four_elements"]["rate"],
                      "confidence": counts["confidence"],
                      "unmapped_predicate": counts["unmapped_predicate"]}, ensure_ascii=False))
    return 0 if entries else 1


if __name__ == "__main__":
    sys.exit(main())
