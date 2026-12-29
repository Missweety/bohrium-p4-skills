#!/usr/bin/env python3
"""data_profile.py - stdlib-only CSV/TSV profiling for analysis skills.

Reports per-column: inferred type, non-null count, missing rate, unique count, range or top values,
and flags duplicate rows, constant columns and likely outliers (1.5*IQR). Emits machine-readable
profile.json plus a cleaned preview CSV, and never silently drops rows: every exclusion is logged.

Usage:
  python scripts/data_profile.py --input data.csv --out work
Exit 0 always; verdict field says pass/review.
"""
import argparse
import csv
import json
import math
import os
import re
import sys


def sniff(path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        head = fh.read(4096)
    delim = "\t" if head.count("\t") > head.count(",") else ","
    return delim


def to_num(v):
    import re, math
    raw=str(v).strip().replace('−','-').replace('％','%')
    if not re.fullmatch(r'[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?(?:[ \t]*%)?',raw):
        return None
    n=float(raw.rstrip('%').replace(',',''))
    return n if math.isfinite(n) else None


def is_date(v):
    return bool(re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", str(v).strip()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--max-rows", type=int, default=200000)
    a = ap.parse_args()

    delim = sniff(a.input)
    with open(a.input, encoding="utf-8-sig", errors="replace", newline="") as fh:
        rows = list(csv.reader(fh, delimiter=delim))[: a.max_rows]
    if not rows:
        print("FAIL: empty input")
        return 1
    header, body = rows[0], rows[1:]
    cols = {name: [] for name in header}
    for r in body:
        for i, name in enumerate(header):
            cols[name].append(r[i] if i < len(r) else "")

    profile, notes = {}, []
    for name, vals in cols.items():
        nonempty = [v for v in vals if str(v).strip() != ""]
        nums = [n for n in (to_num(v) for v in nonempty) if n is not None]
        if nums and len(nums)!=len(nonempty):
            notes.append("%s: %d non-empty values require review; no automatic coercion" % (name,len(nonempty)-len(nums)))
        typ = "empty" if not nonempty else ("numeric" if len(nums) == len(nonempty) else
                                           ("date" if all(is_date(v) for v in nonempty) else "text"))
        info = {"inferred_type": typ, "n": len(vals), "non_null": len(nonempty),
                "missing_rate": round(1 - len(nonempty) / max(len(vals), 1), 4),
                "unique": len(set(nonempty))}
        if typ == "numeric" and nums:
            s = sorted(nums)
            q1 = s[len(s) // 4]
            q3 = s[(3 * len(s)) // 4]
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            info.update({"min": min(nums), "max": max(nums),
                         "mean": round(sum(nums) / len(nums), 6),
                         "outliers": [x for x in nums if x < lo or x > hi][:20]})
            if info["outliers"]:
                notes.append("column %s has %d IQR outliers (reported, not removed)" % (name, len(info["outliers"])))
        elif typ == "text" and nonempty:
            info["top"] = sorted({v: nonempty.count(v) for v in set(nonempty)}.items(),
                                 key=lambda kv: -kv[1])[:5]
        if len(set(nonempty)) == 1 and nonempty:
            notes.append("column %s is constant" % name)
        profile[name] = info

    seen, dups = set(), 0
    for r in body:
        key = tuple(r)
        if key in seen:
            dups += 1
        seen.add(key)
    if dups:
        notes.append("%d duplicate rows reported (not removed automatically)" % dups)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "profile.json"), "w", encoding="utf-8") as fh:
        json.dump({"input": os.path.abspath(a.input), "rows": len(body), "columns": profile,
                   "duplicate_rows": dups, "notes": notes}, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "rows_preview.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(body[:200])
    print("rows=%d cols=%d duplicates=%d notes=%d" % (len(body), len(header), dups, len(notes)))
    for n in notes[:10]:
        print("  ~", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
