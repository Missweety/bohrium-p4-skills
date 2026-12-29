#!/usr/bin/env python3
"""figure.svg 机检：分层、可编辑性、与 data.csv/meta 的一致性。

  python3 scripts/svg_verify.py --svg out/figure.svg --csv out/data.csv \
      --meta meta.json --out out/verify_report.json

纯标准库。任一 fail 级检查不通过则退出码 2，并把报告留给调用方嵌入 result.json。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from html import unescape
from xml.etree import ElementTree as ET

NS = "{http://www.w3.org/2000/svg}"


def _tag(el):
    return el.tag.split("}")[-1]


def _fmt(v):
    if v == 0:
        return "0"
    if abs(v) >= 1e4 or abs(v) < 1e-3:
        return f"{v:.3e}"
    return f"{v:.6g}"


def inspect(svg_path, csv_path, meta_path):
    checks = []

    def add(cid, ok, evidence, level="fail"):
        checks.append({"id": cid, "pass": bool(ok), "level": level if not ok else "pass",
                       "evidence": evidence})

    try:
        root = ET.parse(svg_path).getroot()
    except (ET.ParseError, OSError) as e:
        add("svg_parsable", False, f"XML 解析失败: {e}")
        return checks

    all_el = list(root.iter())
    layers = [el.get("id") for el in all_el
              if _tag(el) == "g" and (el.get("id") or "").startswith("layer-")]
    add("layers", len(layers) >= 3, f"分层={layers}")
    add("no_bitmap", not any(_tag(el) == "image" for el in all_el)
        and "data:image" not in ET.tostring(root, encoding="unicode"),
        "不得含 <image> 或 data:image")

    texts = [unescape("".join(el.itertext())) for el in all_el if _tag(el) in ("text", "tspan")]
    add("text_editable", len(texts) >= 4, f"<text>/<tspan>={len(texts)}，均为文本节点")

    ids = [el.get("id") for el in all_el if el.get("id")]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    add("ids_unique", not dup, f"重复 id={dup or '无'}，id 总数={len(ids)}")

    data_els = [el for el in all_el
                if _tag(el) in ("path", "rect") and el.get("data-series")]
    add("data_objects", bool(data_els), f"带 data-series 的 path/rect={len(data_els)}")

    rows = []
    try:
        with open(csv_path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        add("csv_readable", False, f"读不到 {csv_path}")

    csv_series = {r["series"] for r in rows}
    svg_series = {el.get("data-series") for el in data_els}
    add("series_consistent", csv_series == svg_series,
        f"csv={sorted(csv_series)} / svg={sorted(svg_series)}")

    meta = {}
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, json.JSONDecodeError):
        add("meta_readable", False, f"读不到 {meta_path}")

    joined = " | ".join(texts)
    xl = str(((meta.get("x") or {}).get("label")) or "")
    yl = str(((meta.get("y") or {}).get("label")) or "")
    add("axis_labels", (not xl or xl in joined) and (not yl or yl in joined),
        f"x={xl!r} y={yl!r}", level="warn")

    ticks = ((meta.get("x") or {}).get("ticks") or [])
    if ticks:
        hit = sum(1 for t in ticks if _fmt(t) in joined)
        add("tick_coverage", hit >= max(1, int(len(ticks) * 0.6)),
            f"刻度命中 {hit}/{len(ticks)}", level="warn")

    # 点数一致：折线用 data-points，竖棒用 rect 数
    counts = {}
    for el in data_els:
        name = el.get("data-series")
        if _tag(el) == "rect":
            counts[name] = counts.get(name, 0) + 1
        elif el.get("data-points"):
            counts[name] = int(el.get("data-points"))
    csv_counts = {}
    for r in rows:
        csv_counts[r["series"]] = csv_counts.get(r["series"], 0) + 1
    mismatch = {k: (v, csv_counts.get(k)) for k, v in counts.items()
                if csv_counts.get(k) != v}
    add("point_counts", not mismatch, f"svg/csv 点数={mismatch or '一致'}")

    return checks


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    checks = inspect(args.svg, args.csv, args.meta)
    failed = [c for c in checks if not c["pass"] and c["level"] == "fail"]
    warned = [c for c in checks if not c["pass"] and c["level"] == "warn"]
    report = {"checks": checks,
              "failed": [c["id"] for c in failed],
              "warned": [c["id"] for c in warned],
              "pass": not failed}
    for c in checks:
        print(f'{"PASS" if c["pass"] else c["level"].upper():<4}  {c["id"]:<18} {c["evidence"]}')
    print(f'\n{len(checks) - len(failed) - len(warned)}/{len(checks)} 通过'
          + (f'；fail={report["failed"]}' if failed else "")
          + (f'；warn={report["warned"]}' if warned else ""))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
