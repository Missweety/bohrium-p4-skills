#!/usr/bin/env python3
"""quote_check.py - verify that every quoted evidence fragment is verbatim in the source corpus.

Reading/translation skills must cite原文 rather than paraphrase-and-claim. This checker
normalizes whitespace and common PDF artifacts (soft hyphen, ligatures, line breaks) before
matching, and reports a resolvable line number for each quote.

Usage:
  python3 scripts/quote_check.py --evidence work/evidence.json --corpus work/corpus.txt --out work/quote_check.json
Evidence format: [{"claim": str, "source_path": str, "quote": str, "locator": str}]
Exit 0 when every quote resolves (or evidence list is empty).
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
    # Do not read a positive value inside a signed number, decimal, or longer integer.
    for hit in re.finditer(pattern,text.lower()):
        left,right=text[:hit.start()],text[hit.end():]
        if probe[0].isdigit() and re.search(r"(?:\d[.,]?|[+−-]\s*|\.)$",left):
            continue
        if probe[-1].isdigit() and re.match(r"(?:\d|[.,]\d|[eE][+-]?\d)",right):
            continue
        return left.count("\n")+1
    return None


def resolve(item,sections,corpus,min_len=12):
    q=item.get("quote")
    if not isinstance(q,str) or not norm(q):
        return {"status":"no_quote"}
    declared=item.get("source_path") or item.get("source_file") or ""
    if not isinstance(declared,str):
        return {"status":"bad_source"}
    scope=sections or [("",corpus)]
    if declared.strip():
        if not sections:
            return {"status":"unverified_source"}
        scope=matching_source(declared,sections)
        if len(scope)!=1:
            return {"status":"ambiguous_source" if scope else "source_not_in_corpus"}
    probe=norm(q)
    short=len(probe)<min_len
    hits=[(name,line) for name,body in scope
          if (line:=quote_line(probe,body,whole_line=short)) is not None]
    if len(hits)>1:
        return {"status":"ambiguous_source"}
    if not hits:
        return {"status":"short_quote" if short else "not_verbatim"}
    name,line=hits[0]
    return {"status":"ok","line":line,"resolved_file":name,
            "mode":"whole_line" if short else "verbatim"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-len", type=int, default=12,
                    help="shorter quotes must match a complete source line")
    a = ap.parse_args()

    with open(a.evidence, encoding="utf-8") as fh:
        ev = json.load(fh)
    if isinstance(ev, dict):
        ev = ev.get("evidence",ev.get("evidence_map"))
    if not isinstance(ev,list):
        ev=[None]
    if not os.path.exists(a.corpus):
        print("FAIL: corpus missing:", a.corpus)
        return 1
    corpus_raw = open(a.corpus, encoding="utf-8").read()
    sections = source_sections(corpus_raw)
    results, bad, short = [], 0, 0
    for i, item in enumerate(ev):
        if not isinstance(item, dict):
            results.append({"index": i, "status": "bad_entry"})
            bad += 1
            continue
        entry=resolve(item,sections,corpus_raw,a.min_len)
        entry.update(index=i,claim=item.get("claim"),declared_locator=item.get("locator"),
                     source_path=item.get("source_path"))
        bad+=int(entry["status"]!="ok")
        results.append(entry)

    report = {"total": len(ev), "failed": bad, "results": results,
              "verdict": "pass" if bad == 0 else "review"}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("verdict=%s failed=%d/%d" % (report["verdict"], bad, len(ev)))
    for r in results:
        if r["status"] != "ok":
            print("  !", r["status"], "|", str(r.get("claim"))[:60])
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
