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

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u00ad": "", "\u2019": "'", "\u201c": '"', "\u201d": '"'}
WS = re.compile(r"\s+")
FILE_MARK = re.compile(r"^===== FILE: (.+?) =====$", re.M)
LOCATOR = re.compile(r"L(\d+)(?:\s*-\s*(\d+))?")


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


def same_file(declared, raw):
    d = declared.replace("\\", "/").strip().lstrip("./")
    r = raw.replace("\\", "/").strip().lstrip("./")
    return bool(d) and (d == r or r.endswith("/" + d) or d.endswith("/" + r)
                        or os.path.basename(r) == os.path.basename(d))


def line_in(text, probe):
    """Map a whitespace-normalized probe back to a 1-based line in the raw file text."""
    hay = text
    for k, v in LIGATURES.items():
        hay = hay.replace(k, v)
    hay = hay.lower()
    pattern = re.escape(probe).replace(re.escape(" "), r"\s+")
    m = re.search(pattern, hay)
    if not m:
        return None
    return text.count("\n", 0, m.start()) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-len", type=int, default=12,
                    help="quotes shorter than this are matched with their first N chars")
    a = ap.parse_args()

    with open(a.evidence, encoding="utf-8") as fh:
        ev = json.load(fh)
    if isinstance(ev, dict):
        ev = ev.get("evidence", [])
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
            probe = probe[:a.min_len]
        declared = (item.get("source_path") or "").strip()
        scoped = [p for p in parts if same_file(declared, p[0])] if declared and not raw_only else []
        if declared and not scoped and not raw_only:
            results.append({"index": i, "claim": item.get("claim"),
                            "status": "source_not_in_corpus", "quote": q[:120],
                            "source_path": declared})
            bad += 1
            continue
        scope = scoped if scoped else ([("", corpus_raw)] if raw_only else parts)
        hit = None
        for path, body in scope:
            line = line_in(body, probe)
            if line is not None:
                hit = {"resolved_file": path, "line": line}
                break
        if hit is None:
            status = "not_verbatim"
            if scope is not parts and probe in corpus:
                status = "source_mismatch"  # verbatim somewhere, but not in the declared file
            results.append({"index": i, "claim": item.get("claim"), "status": status,
                            "quote": q[:120], "source_path": declared})
            bad += 1
            continue
        m = LOCATOR.search(item.get("locator") or "")
        resolved_line = hit["line"]
        locator_ok = None
        if m:
            start = int(m.group(1))
            end = int(m.group(2) or start)
            locator_ok = start <= resolved_line <= end
        results.append({"index": i, "claim": item.get("claim"), "status": "ok",
                        "line": resolved_line, "resolved_file": hit["resolved_file"],
                        "declared_source": declared, "declared_locator": item.get("locator"),
                        "locator_ok": locator_ok})

    report = {"total": len(ev), "failed": bad, "results": results,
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
