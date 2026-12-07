#!/usr/bin/env python3
"""独立复算一次图表/表格解析的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive [--input examples]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

ANCHOR = re.compile(r"^p\.\d+/(sec|tab|fig|cap)\.\d+(/[a-z]+\.\d+)?$")
NUM = re.compile(r"-?\d+(?:\.\d+)?")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--input", help="材料目录（用于复算表格行数与数值）")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result = load(os.path.join(args.out, "result.json"))
    check("result_json_exists", result is not None, os.path.join(args.out, "result.json"))
    if result is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    check("status_enum", result.get("status") in ("success", "partial", "failed", "blocked"),
          "status=%r" % result.get("status"))
    required = ((result.get("contract_check") or {}).get("required")
                or ["parsed", "evidence", "coverage", "status"])
    check("required_fields_present",
          all(result.get(f) is not None for f in required)
          and not (result.get("contract_check") or {}).get("missing"),
          "required=%s, missing=%s"
          % (required, (result.get("contract_check") or {}).get("missing")))

    cov = result.get("coverage") or {}
    parsed = result.get("parsed") or {}
    table = (parsed.get("tables") or [{}])[0]

    if args.input:
        csv_path = os.path.join(args.input, "table_dose.csv")
        if os.path.exists(csv_path):
            with open(csv_path, encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            numeric = 0
            for row in rows:
                for key, value in row.items():
                    if key and "Dose" not in key and "Viability" not in key and "SEM" not in key:
                        continue
                    if NUM.fullmatch((value or "").strip()):
                        numeric += 1
            check("table_rows_recomputed",
                  cov.get("table_rows") == len(rows),
                  "coverage.table_rows=%r vs 材料行数=%d" % (cov.get("table_rows"), len(rows)))
            check("table_numeric_values_recomputed",
                  cov.get("table_numeric_values") == numeric,
                  "coverage.table_numeric_values=%r vs 复算=%d"
                  % (cov.get("table_numeric_values"), numeric))

    roles = [h.get("role") for h in table.get("header") or []]
    check("header_roles_enumerated",
          roles and all(r in ("x_axis", "y_axis", "error", "significance", "series",
                              "category", "other", None) for r in roles),
          "roles=%s" % roles)

    evidence = result.get("evidence") or []
    bad_anchor = [e.get("anchor") for e in evidence
                  if not ANCHOR.match(e.get("anchor") or "")]
    check("anchors_well_formed", not bad_anchor, "异常锚点=%s" % (bad_anchor[:3] or "无"))
    check("quotes_non_empty",
          bool(evidence) and all((e.get("quote") or "").strip() for e in evidence),
          "空引文条数=%d" % sum(1 for e in evidence if not (e.get("quote") or "").strip()))

    audit = result.get("audit") or {}
    achecks = {c.get("id"): c for c in audit.get("checks") or []}
    check("audit_pass", audit.get("pass") is True and not audit.get("errors"),
          "pass=%r errors=%r" % (audit.get("pass"), audit.get("errors")))
    for cid, name in (("A3", "anchors_resolve"), ("A4", "quotes_verbatim"),
                      ("A5", "numbers_traceable"), ("A6", "status_honest")):
        c = achecks.get(cid) or {}
        check(name, c.get("pass") is True,
              "%s pass=%r checked=%r failures=%r"
              % (cid, c.get("pass"), c.get("checked"), c.get("failures")))

    check("image_pixels_not_faked",
          not (cov.get("images") == 0 and cov.get("image_pixels_read") not in (None, 0)),
          "images=%r image_pixels_read=%r"
          % (cov.get("images"), cov.get("image_pixels_read")))
    check("tier_declared",
          cov.get("tier") in ("plain-text", "pdf-text", "ocr", "image", "no-text-document"),
          "tier=%r" % cov.get("tier"))
    check("no_absolute_paths",
          ("/" + "Users" + "/") not in json.dumps(result, ensure_ascii=False),
          "result.json 是否含本机家目录绝对路径")

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
