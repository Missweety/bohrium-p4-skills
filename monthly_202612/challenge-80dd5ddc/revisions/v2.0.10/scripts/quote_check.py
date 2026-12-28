#!/usr/bin/env python3
"""quote_check.py - verify that every quoted evidence fragment is verbatim in its source file.

Reading/translation skills must cite原文 rather than paraphrase-and-claim. This checker
normalizes whitespace and common PDF artifacts (soft hyphen, ligatures, line breaks) before
matching, scopes each quote to the declared source_path (a quote taken from file A but
attributed to file B is misattribution, not a pass), and reports a resolvable line number.

Usage:
  python scripts/quote_check.py --evidence work/evidence.json --corpus work/corpus.txt --out work/quote_check.json
Evidence format: [{"claim": str, "source_path": str, "quote": str, "locator": str}]
Exit 0 when every quote resolves (or evidence list is empty).
"""
import argparse
import json
import os
import re
import sys

from delivery import digest
from evidence_semantics import audit_support, fact_key

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u00ad": "", "\u2019": "'", "\u201c": '"', "\u201d": '"'}
WS = re.compile(r"\s+")
FILE_MARK = re.compile(r"^===== FILE: (.+?) =====$", re.M)
LOCATOR = re.compile(r"L(\d+)(?:\s*[-–]\s*L?(\d+))?",re.I)


def norm(s):
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    s = WS.sub(" ", s)
    return s.strip().lower()


def sections(corpus_raw):
    """Split corpus.txt into [(path, text)] using kernel's '===== FILE: path =====' markers."""
    parts = FILE_MARK.split(corpus_raw)
    if len(parts) == 1:
        return []
    out = []
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1]
        if body.startswith("\n"):
            body = body[1:]  # marker line's newline is not part of the file's line 1
        out.append((parts[i].strip(), body))
    return out


def file_key(name):
    path = name.strip().replace(chr(92), "/")
    while path.startswith("./"):
        path = path[2:]
    if ".." in path.split("/") or not path or path.endswith("/"):
        return ""
    return path

def same_file(declared, raw):
    d, r = file_key(declared), file_key(raw)
    return bool(d and r) and (d == r or (not d.startswith("/") and r.endswith("/" + d)))

def spans_in(text, probe):
    """Map a whitespace-normalized probe back to a 1-based line in the raw file text."""
    hay = text
    for k, v in LIGATURES.items():
        hay = hay.replace(k, v)
    hay = hay.lower()
    pattern = re.escape(probe).replace(re.escape(" "), r"\s+")
    return [(hay.count("\n",0,m.start())+1,hay.count("\n",0,m.end())+1) for m in re.finditer(pattern,hay)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-len", type=int, default=12,
                    help="quotes shorter than this require review")
    a = ap.parse_args()

    try:
        with open(a.evidence, encoding="utf-8") as fh:
            ev = json.load(fh)
    except (OSError, ValueError) as exc:
        report = {"total": 0, "failed": 1, "results": [], "verdict": "review", "error": "invalid evidence input: %s" % exc}
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        print("FAIL:", report["error"])
        return 2
    if isinstance(ev, dict):
        ev = ev.get("evidence", [])
    if not isinstance(ev, list) or any(not isinstance(item, dict) for item in ev):
        report = {"total": len(ev) if isinstance(ev, list) else 0, "failed": 1, "results": [],
                  "verdict": "review", "error": "evidence must be a list of objects"}
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        print("FAIL:", report["error"])
        return 2
    if not os.path.exists(a.corpus):
        print("FAIL: corpus missing:", a.corpus)
        return 1
    corpus_raw = open(a.corpus, encoding="utf-8").read()
    corpus = norm(corpus_raw)
    parts = sections(corpus_raw)
    raw_only = not parts  # corpus without FILE markers: fall back to corpus-wide matching

    results, bad = [], 0
    for i, item in enumerate(ev):
        q = (item.get("quote") or "").strip()
        if not q:
            results.append({"index": i, "claim": item.get("claim"), "status": "no_quote"})
            bad += 1
            continue
        probe = norm(q)
        if len(probe) < a.min_len:
            results.append({"index": i, "status": "short_quote", "length": len(probe)})
            bad += 1
            continue
        declared = (item.get("source_path") or "").strip()
        scoped = [p for p in parts if same_file(declared, p[0])] if declared and not raw_only else []
        if declared and not scoped and not raw_only:
            results.append({"index": i, "claim": item.get("claim"),
                            "status": "source_not_in_corpus", "quote": q[:120],
                            "source_path": declared})
            bad += 1
            continue
        if len(scoped) > 1 and "/" in file_key(declared):
            exact = [entry for entry in scoped if file_key(entry[0]) == file_key(declared)]
            if exact:
                scoped = exact
        if len(scoped) > 1:
            results.append({"index": i, "claim": item.get("claim"), "status": "ambiguous_source",
                            "source_path": declared, "candidates": [path for path, _ in scoped]})
            bad += 1
            continue

        scope = scoped if scoped else ([("", corpus_raw)] if raw_only else parts)
        spans=[(path,start,end,len(body.splitlines())) for path,body in scope for start,end in spans_in(body,probe)]
        hits=[(p,lo) for p,lo,hi,n in spans]
        if not declared and parts:
            results.append({"index":i,"status":"missing_source","claim":item.get("claim")})
            bad+=1
            continue
        if not hits:
            status = "not_verbatim"
            if scope is not parts and probe in corpus:
                status = "source_mismatch"  # verbatim somewhere, but not in the declared file
            results.append({"index": i, "claim": item.get("claim"), "status": status,
                            "quote": q[:120], "source_path": declared})
            bad += 1
            continue
        loc=str(item.get("locator") or "").strip()
        m=LOCATOR.fullmatch(loc)
        path, resolved_line = hits[0]
        locator_ok = None
        status = "ok"
        if not m and (not loc or re.match(r"^[Ll][0-9]",loc)):
            status="locator_mismatch"
            locator_ok=False
            bad+=1
        if m:
            start = int(m.group(1))
            end = int(m.group(2) or start)
            match = next(((file, line) for file,line,last,n in spans if 1<=start<=line<=last<=end<=n), None)
            locator_ok = match is not None
            if match is None:
                status = "locator_mismatch"
                bad += 1
            else:
                path, resolved_line = match
        support_issues = audit_support(item, q)
        if support_issues:
            status = "claim_not_supported"
            bad += 1
        results.append({"index": i, "claim": item.get("claim"), "status": status,
                        "line": resolved_line, "resolved_file": path,
                        "end_line":next(last for file,line,last,n in spans if file==path and line==resolved_line),
                        "declared_source": declared, "declared_locator": item.get("locator"),
                        "locator_ok": locator_ok,
                        "support_status": "literal_consistency_failed" if support_issues else "literal_consistency_passed",
                        "support_issues": support_issues})

    conflicts = []
    fact_groups = {}
    study_reports = {}
    for i, item in enumerate(ev):
        if not isinstance(item, dict):
            continue
        try:
            strict = int(item.get("evidence_schema_version") or 0) >= 2
        except (TypeError, ValueError):
            strict = False
        key = fact_key(item) if strict else ""
        value = str(item["value"] if item.get("value") is not None and item.get("value")!="" else item.get("stance") or "").strip()
        if key and value:
            fact_groups.setdefault(key, []).append((i, item, value))
        study_id = str(item.get("study_id") or "").strip()
        report_id = str(item.get("report_id") or item.get("source_path") or "").strip()
        if study_id and report_id:
            study_reports.setdefault(study_id, {})[report_id] = item
    for key, entries in fact_groups.items():
        values = {value for _, _, value in entries}
        if len(values) < 2:
            continue
        groups = {str(item.get("conflict_group") or "") for _, item, _ in entries if item.get("conflict_group")}
        record = {"fact_key": key, "values": sorted(values), "entries": [i for i, _, _ in entries]}
        conflicts.append(record)
        if len(groups) != 1 or not all(str(item.get("conflict_group") or "").strip() for _,item,_ in entries):
            bad += 1
            record["status"] = "conflict_group_required"
        else:
            record["status"] = "registered"
    non_independent = []
    for study_id, reports in sorted(study_reports.items()):
        if len(reports) < 2:
            continue
        non_independent.append({"study_id": study_id, "reports": sorted(reports), "independent_study_count": 1})
        if any(item.get("counted_independently") is True for item in reports.values()):
            bad += 1
            non_independent[-1]["status"] = "independent_count_forbidden"
        else:
            non_independent[-1]["status"] = "count_once"

    report = {"evidence_digest": digest(ev), "corpus_digest":digest(corpus_raw), "total": len(ev), "failed": bad, "results": results,
              "conflicts": conflicts, "non_independent_reports": non_independent,
              "verdict": "pass" if bad == 0 else "review"}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("verdict=%s failed=%d/%d" % (report["verdict"], bad, len(ev)))
    for r in results:
        if r["status"] != "ok":
            print("  !", r["status"], "|", str(r.get("claim"))[:60])
        elif r.get("locator_ok") is False:
            print("  ~ locator_mismatch |", str(r.get("claim"))[:60],
                  "declared", r.get("declared_locator"), "resolved L%d" % r["line"])
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
