#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--dir examples/_out/positive]

只读：不 import scripts/evidence.py，不修改产物，不联网。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIR = os.path.join(ROOT, "examples", "_out", "positive")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    base = os.path.normpath(args.dir)
    evidence_path = os.path.join(base, "evidence.json")
    review_path = os.path.join(base, "review.json")
    check_path = os.path.join(base, "quote-check.json")
    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    for name, path in (("evidence.json", evidence_path), ("review.json", review_path),
                       ("quote-check.json", check_path)):
        add("%s_present" % name.replace(".json", "").replace("-", "_"), os.path.exists(path), path)
    if not os.path.exists(evidence_path):
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    evidence = load(evidence_path)
    docs = {d.get("file"): d for d in evidence.get("documents") or []}
    indexed = bool(docs) and all(d.get("file") and "sha256" in d and "status" in d
                                 for d in docs.values())
    add("evidence_schema", indexed,
        "evidence.json:documents=%d，每项含 file/sha256/status=%s"
        % (len(docs), indexed))

    doc = docs.get("manuscript.md") or {}
    units = {k: u for u in doc.get("units") or []
             for k in ("line",) if u.get(k) is not None}
    add("manuscript_indexed",
        doc.get("status") == "ok" and len(units) >= 1,
        "evidence.json:documents[manuscript.md].status=%r, units=%d"
        % (doc.get("status"), len(units)))

    review = load(review_path) if os.path.exists(review_path) else {}
    findings = review.get("findings") or []
    add("review_has_findings", bool(findings),
        "review.json:findings=%d 条" % len(findings))

    missing_units = [f.get("id") for f in findings for key in ("claim_location", "evidence_location")
                     if not any(u in (f.get(key) or {}) for u in ("page", "paragraph", "line"))]
    add("locator_unit_present", not missing_units,
        "review.json:findings[].*_location 必须含 page/paragraph/line；缺=%s" % (missing_units or "无"))

    recomputed = []
    unit_text = {u.get("line"): norm(u.get("text")) for u in doc.get("units") or []}
    for f in findings:
        for key in ("claim", "evidence"):
            loc = (f.get(key + "_location") or {}).get("line")
            quote = norm(f.get(key + "_quote"))
            if loc is None or not quote or quote not in (unit_text.get(loc) or ""):
                recomputed.append("%s:%s" % (f.get("id"), key))
    add("quote_literal_recompute", not recomputed,
        "独立重算：quote 是否为该行原文子串；不匹配=%s" % (recomputed or "无"))

    out = load(check_path) if os.path.exists(check_path) else {}
    add("quote_check_status", out.get("status") == "ok",
        "quote-check.json:status=%r（期望 ok）" % out.get("status"))
    per = out.get("checks") or []
    add("all_quotes_matched",
        bool(per) and all(c.get("matched") or c.get("accepted_unverified") for c in per),
        "quote-check.json:checks=%d, matched=%d"
        % (len(per), sum(1 for c in per if c.get("matched"))))
    add("no_unverified_bypass", out.get("unverified_accepted") == 0,
        "quote-check.json:unverified_accepted=%r（期望 0）" % out.get("unverified_accepted"))

    source = os.path.join(base, "case", "manuscript.md")
    if os.path.exists(source) and doc.get("sha256"):
        actual = hashlib.sha256(open(source, "rb").read()).hexdigest()
        add("source_hash_recompute", actual == doc.get("sha256"),
            "case/manuscript.md 实际 %s vs evidence %s" % (actual[:16], str(doc.get("sha256"))[:16]))
    else:
        add("source_hash_recompute", False, "缺少 %s 或未记录 sha256" % source)

    snap = os.path.join(base, "result_snapshot.sha")
    if os.path.exists(snap) and os.path.exists(check_path):
        recorded = open(snap, encoding="utf-8").read().split()[0]
        actual = hashlib.sha256(open(check_path, "rb").read()).hexdigest()
        add("snapshot_hash", recorded == actual,
            "result_snapshot.sha=%s vs 实际 %s" % (recorded[:16], actual[:16]))
    else:
        add("snapshot_hash", False, "缺少 %s" % snap)

    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    all_pass = not failed
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: " + ", ".join(failed) if failed else ""))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
