#!/usr/bin/env python3
"""按 rubric 复算一次 digitize 的输出，给出 pass/fail 与证据位置。

  python3 eval/metrics.py --out <输出目录> --meta <meta.json> [--reference <参考.csv>]

只读：不修改输出，不联网。退出码 0 表示全部通过，1 表示有失败项。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from html import unescape

REQUIRED_RESULT_KEYS = ("status", "outputs", "issues_summary", "checks", "notes")
STATUS_ENUM = ("success", "partial", "blocked")
TOL_REL = 0.03


def fmt(v):
    if v == 0:
        return "0"
    if abs(v) >= 1e4 or abs(v) < 1e-3:
        return f"{v:.3e}"
    return f"{v:.6g}"


def hexc(rgb):
    return "#%02x%02x%02x" % tuple(int(round(c)) for c in rgb[:3])


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows


def check(checks, cid, ok, evidence, dimension):
    checks.append({"id": cid, "pass": bool(ok), "evidence": evidence, "dimension": dimension})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--reference")
    args = ap.parse_args(argv)

    checks = []
    meta = json.load(open(args.meta, encoding="utf-8"))
    series_names = [s.get("name") or s.get("label") for s in
                    (meta.get("series") or meta.get("legend") or [])]

    csv_path = os.path.join(args.out, "data.csv")
    if not os.path.exists(csv_path):
        check(checks, "csv_exists", False, f"缺少 {csv_path}", "D2")
        rows = []
    else:
        rows = read_csv(csv_path)
        header = ",".join(rows[0]) if rows else ""
        check(checks, "csv_header", header.strip() == "series,x,y",
              f"首行={header!r}", "D2")

    data = {}
    bad_numeric = 0
    for r in rows[1:]:
        if len(r) != 3:
            bad_numeric += 1
            continue
        try:
            x, y = float(r[1]), float(r[2])
        except ValueError:
            bad_numeric += 1
            continue
        data.setdefault(r[0], []).append((x, y))

    check(checks, "series_set", set(data) == set(series_names),
          f"csv={sorted(data)} / meta={sorted(series_names)}", "D1")
    check(checks, "rows_numeric", bad_numeric == 0 and bool(data),
          f"非数值行={bad_numeric}, 数据行={sum(len(v) for v in data.values())}", "D2")

    if data:
        mono = all(all(b[0] > a[0] for a, b in zip(pts, pts[1:]))
                   for pts in data.values() if len(pts) > 1)
        check(checks, "x_monotonic", mono, "各系列 x 必须严格递增", "D2")

    ymin, ymax = None, None
    ynode = meta.get("y") or {}
    if "range" in ynode and isinstance(ynode["range"], list):
        ymin, ymax = ynode["range"][:2]
    else:
        ymin, ymax = ynode.get("min"), ynode.get("max")
    if ymin is not None and ymax is not None and data:
        span = abs(ymax - ymin)
        out = sum(1 for pts in data.values() for _, y in pts
                  if y < min(ymin, ymax) - 0.02 * span or y > max(ymin, ymax) + 0.02 * span)
        check(checks, "y_in_range", out == 0, f"越界点={out}, 范围={ymin}..{ymax}", "D2")

    svg_path = os.path.join(args.out, "figure.svg")
    svg = open(svg_path, encoding="utf-8").read() if os.path.exists(svg_path) else ""
    check(checks, "svg_exists", bool(svg), svg_path, "D3")

    texts = [unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S)]
    joined = " | ".join(texts)
    check(checks, "svg_text_count", len(texts) >= 4, f"<text>={len(texts)}", "D4")
    check(checks, "no_bitmap", ("<image" not in svg and "data:image" not in svg),
          "figure.svg 中不得内嵌位图", "D4")
    data_objs = len(re.findall(r"<(?:path|rect)[^>]*data-series=", svg))
    check(checks, "vector_data_objects", data_objs >= len(series_names),
          f"data-series 对象={data_objs}, 系列={len(series_names)}", "D4")

    xlabel = str((meta.get("x") or {}).get("label") or "")
    ylabel = str((meta.get("y") or {}).get("label") or "")
    labels_ok = (not xlabel or xlabel in joined) and (not ylabel or ylabel in joined)
    check(checks, "axis_labels", labels_ok,
          f"x={xlabel!r} y={ylabel!r} 是否出现在 <text> 中", "D3")

    xt = [fmt(t) for t in ((meta.get("x") or {}).get("ticks") or [])]
    if xt:
        hit = sum(1 for t in xt if t in joined)
        check(checks, "tick_labels", hit >= math.ceil(len(xt) * 0.6),
              f"刻度命中 {hit}/{len(xt)}", "D3")

    colors = []
    for s in (meta.get("series") or []):
        c = s.get("color")
        if isinstance(c, str) and c.startswith("#"):
            colors.append(c.lower())
        elif isinstance(c, (list, tuple)) and len(c) == 3:
            colors.append(hexc(c))
    if colors:
        hit = sum(1 for c in colors if c in svg.lower())
        check(checks, "series_colors", hit == len(colors), f"颜色命中 {hit}/{len(colors)}", "D3")

    res_path = os.path.join(args.out, "result.json")
    if os.path.exists(res_path):
        res = json.load(open(res_path, encoding="utf-8"))
        missing = [k for k in REQUIRED_RESULT_KEYS if k not in res]
        check(checks, "result_schema", not missing,
              f"缺字段={missing or '无'}, status={res.get('status')}", "D1")
        check(checks, "result_status_enum", res.get("status") in STATUS_ENUM,
              f"status={res.get('status')}", "D1")
        if res.get("status") == "blocked":
            check(checks, "blocked_has_reason", bool((res.get("reason") or {}).get("code")),
                  "blocked 必须写 reason.code", "D1")
    else:
        check(checks, "result_schema", False, "缺少 result.json", "D1")

    if args.reference and os.path.exists(args.reference) and data:
        ref = {}
        for r in read_csv(args.reference)[1:]:
            try:
                ref.setdefault(r[0], []).append((float(r[1]), float(r[2])))
            except (ValueError, IndexError):
                continue

        def interp(pts, x):
            if x <= pts[0][0]:
                return pts[0][1]
            if x >= pts[-1][0]:
                return pts[-1][1]
            lo, hi = 0, len(pts) - 1
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if pts[mid][0] <= x:
                    lo = mid
                else:
                    hi = mid
            x0, y0 = pts[lo]
            x1, y1 = pts[hi]
            w = (x - x0) / (x1 - x0) if x1 != x0 else 0
            return y0 * (1 - w) + y1 * w

        worst = 0.0
        detail = []
        for name, pts in data.items():
            if name not in ref:
                continue
            errs = [abs(y - interp(ref[name], x)) / max(1e-9, abs(interp(ref[name], x)))
                    for x, y in pts]
            errs.sort()
            med = errs[len(errs) // 2]
            worst = max(worst, med)
            detail.append(f"{name}={med:.3%}")
        check(checks, "reference_accuracy", worst <= TOL_REL,
              f"中位相对误差 {', '.join(detail) or '无可比系列'}（阈值 {TOL_REL:.0%}）", "D2")

    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print(f'{"PASS" if c["pass"] else "FAIL"}  {c["id"]:<{width}}  [{c["dimension"]}]  {c["evidence"]}')
    failed = [c["id"] for c in checks if not c["pass"]]
    print(f'\n{len(checks) - len(failed)}/{len(checks)} 项通过' +
          (f'；失败: {", ".join(failed)}' if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
