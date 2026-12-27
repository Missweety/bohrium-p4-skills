#!/usr/bin/env python3
"""quote_check.py - verify that every quoted evidence fragment is verbatim in the source corpus.

Reading/translation skills must cite原文 rather than paraphrase-and-claim. This checker
normalizes whitespace and common PDF artifacts (soft hyphen, ligatures, line breaks) before
matching, and reports a resolvable line number for each quote.

Usage:
  python3 scripts/quote_check.py --evidence work/quotes.json --corpus work/corpus.txt --out work/quote_check.json
Evidence format: [{"claim": str, "source_path": str, "quote": str, "locator": str}]
Exit 0 only when the list is non-empty and every quote resolves.
"""
import argparse
import json
import os
import re
import sys

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u00ad": "", "\u2019": "'", "\u201c": '"', "\u201d": '"'}
WS = re.compile(r"\s+")


def norm(s):
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    s = WS.sub(" ", s)
    return s.strip().lower()


def load_evidence(path):
    """Accept a bare list or {"evidence"|"quotes"|"items": [...]}. Bad JSON must not crash."""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SystemExit("FAIL: evidence file is not valid JSON: %s (%s)" % (path, exc))
    if isinstance(data, dict):
        for k in ("evidence", "quotes", "items"):
            if isinstance(data.get(k), list):
                return data[k]
        return []
    return data if isinstance(data, list) else []


def segment_ids(path):
    """Segment ids from bilingual.json so quote coverage can be checked."""
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return []
    body = data.get("segments", data) if isinstance(data, dict) else data
    if isinstance(body, dict):
        return [str(v.get("id", k)) for k, v in body.items() if isinstance(v, dict)]
    if isinstance(body, list):
        return [str(s.get("id")) for s in body if isinstance(s, dict) and s.get("id")]
    return []

FILE_HEADER = re.compile(r"^===== FILE: (.+?) =====$", re.M)


def source_sections(raw):
    markers = list(FILE_HEADER.finditer(raw))
    return [(m.group(1).strip(), raw[m.end()+1:markers[i+1].start() if i+1 < len(markers) else len(raw)])
            for i, m in enumerate(markers)]


def path_key(path):
    return path.replace("\\", "/").strip().removeprefix("./")


def matching_source(declared, sources):
    key = path_key(declared)
    return [(path, content) for path, content in sources
            if path_key(path) == key or path_key(path).endswith("/" + key)]


def quote_line(probe, text, whole_line=False):
    if not probe:
        return None
    if whole_line:
        return next((i for i, raw in enumerate(text.splitlines(), 1) if norm(raw) == probe), None)
    for original, replacement in LIGATURES.items():
        text = text.replace(original, replacement)
    pattern = r"\s+".join(re.escape(word) for word in probe.split(" "))
    hit = re.search(pattern, text.lower())
    return text.count("\n", 0, hit.start()) + 1 if hit else None



def resolve_quote(scope, probe, locator):
    """Disambiguate files before interpreting file-local, 1-based lines."""
    hits = [(path, body, line) for path, body in scope
            if (line := quote_line(probe, body)) is not None]
    if not hits:
        return None, "not_verbatim"
    if len(hits) != 1:
        return None, "ambiguous_source"
    path, body, first = hits[0]
    loc = str(locator or "").strip()
    if not re.match(r"^L[0-9]", loc, re.I):
        return (path, first), None
    match = re.fullmatch(r"L([0-9]{1,9})(?:\s*[-–]\s*L?([0-9]{1,9}))?", loc, re.I)
    if not match:
        return None, "invalid_line_locator"
    start, end = int(match[1]), int(match[2] or match[1])
    lines = body.split("\n")
    if lines[-1] == "":
        lines.pop()
    if not 1 <= start <= end <= len(lines):
        return None, "invalid_line_locator"
    line = quote_line(probe, "\n".join(lines[start-1:end]))
    if line is None:
        return None, "line_mismatch"
    return (path, start + line - 1), None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bilingual", default="",
                    help="optional bilingual.json; fails the run when a segment has no quote")
    ap.add_argument("--min-len", type=int, default=12,
                    help="quotes shorter than this cannot prove verbatim text and are flagged")

    a = ap.parse_args()

    ev = load_evidence(a.evidence)
    if not os.path.exists(a.corpus):
        print("FAIL: corpus missing:", a.corpus)
        return 1
    corpus_raw = open(a.corpus, encoding="utf-8").read()
    sections = source_sections(corpus_raw)

    results, bad, short = [], 0, 0
    for i, item in enumerate(ev):
        if not isinstance(item, dict):
            results.append({"index": i, "status": "bad_entry", "quote": str(item)[:120]})
            bad += 1
            continue
        q = item.get("quote")
        if not isinstance(q, str) or not q.strip():
            results.append({"index": i, "claim": item.get("claim"), "status": "no_quote"})
            bad += 1
            continue
        probe = norm(q)
        is_short = len(probe) < a.min_len
        if is_short:
            short += 1
        declared = item.get("source_path")
        scope = sections or [("", corpus_raw)]
        if isinstance(declared, str) and declared.strip() and sections:
            scope = matching_source(declared, sections)
            if len(scope) != 1:
                results.append({"index": i, "claim": item.get("claim"), "source_path": declared,
                                "status": "ambiguous_source" if scope else "source_not_in_corpus"})
                bad += 1
                continue
        hit, error = resolve_quote(scope, probe, item.get("locator"))
        if error:
            results.append({"index": i, "claim": item.get("claim"), "status": error,
                            "quote": q[:120], "length": len(probe), "source_path": declared,
                            "declared_locator": item.get("locator")})
            bad += 1
            continue
        resolved_source, line = hit
        entry = {"index": i, "claim": item.get("claim"), "status": "ok",
                 "line": line, "resolved_file": resolved_source, "declared_locator": item.get("locator")}
        if is_short:
            entry["short"] = True
        results.append(entry)

    ids = segment_ids(a.bilingual)
    claims = " ".join(str(ev[item["index"]].get("claim") or ev[item["index"]].get("id") or "")
                      for item in results if item["status"] == "ok" and not item.get("short"))
    uncovered = [i for i in ids
                 if not re.search(r"(?<![A-Za-z0-9])" + re.escape(i) + r"(?![A-Za-z0-9])", claims)]
    notes = []
    if not ev:
        # Zero quotes used to report "pass 0/0": nothing was actually verified.
        notes.append("no quotes supplied: verbatim check did not run")
    if ids and uncovered:
        notes.append("%d/%d segments have no quote: %s"
                     % (len(uncovered), len(ids), ", ".join(uncovered[:10])))
    if short:
        notes.append("%d quotes shorter than %d chars cannot prove verbatim reuse"
                     % (short, a.min_len))

    code_bad = bad + len(uncovered) + (1 if not ev else 0) + (1 if short else 0)
    report = {"total": len(ev), "failed": bad, "results": results,
              "segments_total": len(ids), "segments_quoted": len(ids) - len(uncovered) if ids else 0,
              "segments_uncovered": uncovered[:50], "short_quotes": short, "notes": notes,
              "verdict": "pass" if code_bad == 0 else "review"}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("verdict=%s failed=%d/%d segments_quoted=%s/%s"
          % (report["verdict"], bad, len(ev), report["segments_quoted"], len(ids)))
    for n in notes:
        print("  ~", n)
    for r in results:
        if r["status"] != "ok":
            print("  !", r["status"], "|", str(r.get("claim"))[:60])
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
