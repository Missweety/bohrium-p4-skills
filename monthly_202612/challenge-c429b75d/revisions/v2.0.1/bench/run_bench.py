#!/usr/bin/env python3
"""基准：真实入口 vs. 不做系列分离的朴素基线。

  python3 bench/run_bench.py            # 跑全部用例，写 bench_metrics.json 与 bench_report.md

每个用例都在临时目录里真实执行 digitize.py，再与 bench/gold 对照。
基线故意共用同一套坐标标定、但**不区分类别颜色**（把所有非背景墨迹当成一条曲线），
用于说明“按 meta 颜色分离”这一步带来的差距，而不是证明绝对精度。
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime

BENCH = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BENCH)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import figure_frame  # noqa: E402
import input_discovery  # noqa: E402
import meta_schema  # noqa: E402


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def group(rows):
    out = {}
    for r in rows:
        out.setdefault(r["series"], []).append((float(r["x"]), float(r["y"])))
    return out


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


def median(vals):
    s = sorted(vals)
    return s[len(s) // 2] if s else float("nan")


def rel_errors(data, ref):
    errs = {}
    for name, pts in data.items():
        if name not in ref:
            continue
        errs[name] = median([abs(y - interp(ref[name], x)) / max(1e-9, abs(interp(ref[name], x)))
                             for x, y in pts])
    return errs


def max_abs_errors(data, expected):
    bars = sorted(expected.get("bars") or [])
    out = {}
    for name, pts in data.items():
        if len(pts) != len(bars):
            out[name] = float("inf")
            continue
        out[name] = max(max(abs(gx - ex), abs(gy - eh))
                        for (gx, gy), (ex, eh) in zip(sorted(pts), bars))
    return out


def run_entry(case_dir):
    with tempfile.TemporaryDirectory(prefix="bench-entry-") as tmp:
        out_dir = os.path.join(tmp, "out")
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "digitize.py"),
                               case_dir, out_dir], capture_output=True, text=True)
        res_path = os.path.join(out_dir, "result.json")
        res = json.load(open(res_path, encoding="utf-8")) if os.path.exists(res_path) else {}
        csv_path = os.path.join(out_dir, "data.csv")
        rows = read_csv(csv_path) if os.path.exists(csv_path) else []
        return proc, res, group(rows)


def run_baseline(case_dir):
    """朴素基线：同一标定，但不做任何系列分离。"""
    image, meta_path, _ = input_discovery.resolve(case_dir, None)
    meta = meta_schema.load_meta(meta_path)
    im = figure_frame.load_image(image)
    box = figure_frame.detect_frame(im, meta.get("plot_area"))
    cal = figure_frame.Cal(box, meta["x"], meta["y"])
    px = im.load()
    x0, x1 = int(box["left"]) + 2, int(box["right"]) - 1
    y0, y1 = int(box["top"]) + 2, int(box["bottom"]) - 1
    cols = {}
    for x in range(x0, x1):
        for y in range(y0, y1):
            r, g, b = px[x, y]
            if r + g + b > 720:          # 近白背景
                continue
            if max(r, g, b) < 90:        # 坐标框/文字
                continue
            cols.setdefault(x, []).append(y)
    pts = [(cal.x(x), cal.y(median(ys))) for x, ys in sorted(cols.items())]
    return {s["name"]: pts for s in meta["series"]}, meta


def main():
    cases = json.load(open(os.path.join(BENCH, "cases.json"), encoding="utf-8"))["cases"]
    records = []
    t_start = time.time()

    for case in cases:
        case_dir = os.path.abspath(os.path.join(BENCH, case["dir"]))
        gold = case["gold"]
        proc, res, data = run_entry(case_dir)
        status = res.get("status")
        code = (res.get("reason") or {}).get("code")

        rec = {"id": case["id"], "status": status, "code": code,
               "exit": proc.returncode, "series": sorted(data), "points": {}}
        ok = status == gold["status"]
        if gold["status"] == "blocked":
            ok = ok and code == gold["code"]
            rec["check"] = f"blocked:{gold['code']}"
            rec["pass"] = ok
            rec["error"] = None
            rec["baseline_error"] = None
        else:
            want = set(gold["series"])
            series_ok = set(data) == want
            counts = {k: len(v) for k, v in data.items()}
            rec["points"] = counts
            rows_ok = all(counts.get(n, 0) >= gold["min_points"] for n in want)
            ref_path = os.path.join(case_dir, gold["reference"])
            if gold["metric"] == "max_abs_error":
                expected = json.load(open(ref_path, encoding="utf-8"))
                errs = max_abs_errors(data, expected)
                base_errs = max_abs_errors(run_baseline(case_dir)[0], expected)
            else:
                ref = group(read_csv(ref_path))
                errs = rel_errors(data, ref)
                base_errs = rel_errors(run_baseline(case_dir)[0], ref)
            worst = max(errs.values()) if errs else float("inf")
            base_worst = max(base_errs.values()) if base_errs else float("inf")
            rec["error"] = round(worst, 4)
            rec["baseline_error"] = round(base_worst, 4)
            rec["check"] = f"{gold['metric']}<={gold['tol']}"
            rec["pass"] = bool(ok and series_ok and rows_ok and worst <= gold["tol"])
        records.append(rec)

    passed = sum(1 for r in records if r["pass"])
    with_err = [r for r in records if r.get("error") is not None]
    metrics = {
        "benchmark": "curve-digitizer",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "fixtures": "全部为合成图，非真实实验数据",
        "entry": "digitize.py <case目录> <输出目录>",
        "baseline": "同一标定、不区分类别颜色（所有墨迹合并为一条曲线）",
        "cases": records,
        "summary": {
            "passed": passed,
            "total": len(records),
            "elapsed_s": round(time.time() - t_start, 1),
            "mean_error": round(sum(r["error"] for r in with_err) / len(with_err), 4) if with_err else None,
            "mean_baseline_error": round(sum(r["baseline_error"] for r in with_err) / len(with_err), 4) if with_err else None,
        },
    }

    with open(os.path.join(BENCH, "bench_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=1)

    lines = [
        "# 基准报告",
        "",
        f"- 生成时间：{metrics['generated_at']}",
        f"- 用例：{len(records)} 个（**全部为合成图**，不代表真实赛题图）",
        f"- 通过：{passed}/{len(records)}",
        f"- 入口：`{metrics['entry']}`",
        f"- 基线：{metrics['baseline']}",
        "",
        "| 用例 | 状态 | 系列 | 点数 | 误差 | 基线误差 | 判定 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in records:
        pts = ", ".join(f"{k}={v}" for k, v in sorted(r["points"].items())) or "-"
        lines.append(f"| {r['id']} | {r['status']}{('/' + r['code']) if r['code'] else ''} | "
                     f"{', '.join(r['series']) or '-'} | {pts} | "
                     f"{r['error'] if r['error'] is not None else '-'} | "
                     f"{r['baseline_error'] if r['baseline_error'] is not None else '-'} | "
                     f"{'PASS' if r['pass'] else 'FAIL'} |")
    lines += ["", "复现：`python3 bench/run_bench.py`。误差口径：折线/对数为中位相对误差，"
                  "竖棒为最大绝对偏差；基线共用同一坐标标定，仅去掉颜色分离，"
                  "因此差值只反映“按 meta 颜色分离”这一步的作用。"]
    with open(os.path.join(BENCH, "bench_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    for r in records:
        print(f'{"PASS" if r["pass"] else "FAIL"}  {r["id"]:<20} status={r["status"]:<8} '
              f'err={r["error"]} base={r["baseline_error"]}')
    print(f'\n{passed}/{len(records)} 通过；报告已写入 bench/bench_report.md')
    return 0 if passed == len(records) else 1


if __name__ == "__main__":
    sys.exit(main())
