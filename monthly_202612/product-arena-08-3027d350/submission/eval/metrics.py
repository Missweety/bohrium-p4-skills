#!/usr/bin/env python3
"""独立复算一次文档结构恢复的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive [--case examples/fixture/case.json]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

LOC = re.compile(r"^p(\d+):L(\d+)-L(\d+)$")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--case")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    sec = load(os.path.join(args.out, "sections.json"))
    check("sections_json_exists", sec is not None, os.path.join(args.out, "sections.json"))
    if sec is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    stats = sec.get("stats") or {}
    blocks = sec.get("blocks") or []
    sections = sec.get("sections") or []

    check("documents_and_pages_counted",
          stats.get("documents", 0) >= 1 and stats.get("pages", 0) >= 1,
          "stats.documents=%r pages=%r" % (stats.get("documents"), stats.get("pages")))
    check("block_counts_sum",
          sum((stats.get("block_counts") or {}).values()) == len(blocks),
          "block_counts=%s vs blocks=%d" % (stats.get("block_counts"), len(blocks)))
    check("block_ids_sequential",
          [b.get("block_id") for b in blocks]
          == ["B%04d" % i for i in range(1, len(blocks) + 1)],
          "block_id 首尾=%s..%s"
          % (blocks[0].get("block_id") if blocks else None,
             blocks[-1].get("block_id") if blocks else None))

    bad_loc = [b.get("block_id") for b in blocks
               if not LOC.match(b.get("lines") or "")
               or int(LOC.match(b["lines"]).group(2)) > int(LOC.match(b["lines"]).group(3))]
    check("locator_well_formed", not bad_loc, "异常行号块：%s" % (bad_loc[:3] or "无"))

    page_lines = {}
    for b in blocks:
        m = LOC.match(b.get("lines") or "")
        if m:
            page_lines.setdefault(b.get("file"), {})[int(m.group(1))] = max(
                page_lines.setdefault(b.get("file"), {}).get(int(m.group(1)), 0),
                int(m.group(3)))
    check("line_range_within_page_bounds",
          all(LOC.match(b["lines"]) and int(LOC.match(b["lines"]).group(3))
              <= page_lines.get(b["file"], {}).get(int(LOC.match(b["lines"]).group(1)), 10 ** 9)
              for b in blocks),
          "各页最长行=%s" % page_lines)

    check("section_levels_not_jumping",
          all(b.get("level", 1) - a.get("level", 1) <= 1 for a, b in zip(sections, sections[1:]))
          and all(s.get("level", 0) >= 1 for s in sections),
          "levels=%s" % [s.get("level") for s in sections])
    check("heading_blocks_all_assigned",
          all(b.get("section") for b in blocks if b.get("type") == "heading"),
          "未归章的 heading 块数=%d"
          % sum(1 for b in blocks if b.get("type") == "heading" and not b.get("section")))
    check("section_block_counts_match",
          all(s.get("blocks") == sum(1 for b in blocks if b.get("section") == s.get("section_id"))
              for s in sections),
          "章节 blocks 与块归属不一致的节数=%d"
          % sum(1 for s in sections
                if s.get("blocks") != sum(1 for b in blocks
                                          if b.get("section") == s.get("section_id"))))
    check("captions_kept_verbatim",
          all(b.get("text") for b in blocks if b.get("type") == "caption"),
          "caption 数=%d" % sum(1 for b in blocks if b.get("type") == "caption"))
    check("no_absolute_paths",
          not any((b.get("file") or "").startswith("/") for b in blocks)
          and not any((s.get("file") or "").startswith("/") for s in sections),
          "绝对路径样例=%s"
          % ([b.get("file") for b in blocks if (b.get("file") or "").startswith("/")][:2] or "无"))

    loc_rows = read_csv(os.path.join(args.out, "locator_table.csv"))
    check("locator_table_covers_blocks",
          len(loc_rows) == len(blocks) and all(r.get("block_id") for r in loc_rows),
          "locator_table.csv=%d vs blocks=%d" % (len(loc_rows), len(blocks)))

    check("reading_order_risk_declared",
          stats.get("reading_order_risk") in ("low", "medium", "high"),
          "reading_order_risk=%r" % stats.get("reading_order_risk"))

    result = load(os.path.join(args.out, "result.json"))
    contract = ["case_id", "status", "answer", "structure", "evidence",
                "uncertainty", "limits"]
    if args.case and os.path.exists(args.case):
        contract = (load(args.case, {}) or {}).get("output_contract") or contract
    check("result_contract_filled",
          result is not None and all(k in result for k in contract),
          "result.json 缺失=%s" % ([k for k in contract if k not in (result or {})] or "无"))
    if result:
        check("evidence_has_locator",
              all(e.get("locator") and e.get("quote") for e in result.get("evidence") or []),
              "evidence 条数=%d" % len(result.get("evidence") or []))

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
