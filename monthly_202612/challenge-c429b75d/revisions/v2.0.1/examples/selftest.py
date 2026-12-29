#!/usr/bin/env python3
"""自测：3 正例必须产出可用数据，4 负例必须被拒绝且码正确。

真实执行 scripts/digitize.py，不做 mock；失败即打印实际输出并返回非零。
其中 F1/F2 在临时目录现场构造（缺陷注入），F3/F4 用固定夹具。
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "digitize.py")
OUT = os.path.join(HERE, "_out")
TOL_LINEAR = 0.02   # 纵轴 0–1，绝对误差容差
TOL_LOG = 0.05      # 对数轴用相对误差
TOL_BAR = 0.2


def run(image, meta, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    proc = subprocess.run([sys.executable, ENTRY, image, meta, out_dir],
                          capture_output=True, text=True)
    res_path = os.path.join(out_dir, "result.json")
    result = None
    if os.path.exists(res_path):
        with open(res_path, encoding="utf-8") as f:
            result = json.load(f)
    return proc, result, out_dir


def run_case(case, image, meta):
    return run(os.path.join(HERE, case, image), os.path.join(HERE, case, meta),
               os.path.join(OUT, case))


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def group(rows):
    got = {}
    for r in rows:
        got.setdefault(r["series"], []).append((float(r["x"]), float(r["y"])))
    return got


def interp(ref, x):
    if x <= ref[0][0]:
        return ref[0][1]
    if x >= ref[-1][0]:
        return ref[-1][1]
    lo, hi = 0, len(ref) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if ref[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    x0, y0 = ref[lo]
    x1, y1 = ref[hi]
    if x1 == x0:
        return y0
    w = (x - x0) / (x1 - x0)
    return y0 * (1 - w) + y1 * w


def load_ref(path):
    ref = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref.setdefault(r["series"], []).append((float(r["x"]), float(r["y"])))
    return ref


def median(vals):
    s = sorted(vals)
    return s[len(s) // 2] if s else float("nan")


def common_checks(result, out_dir, problems):
    if result is None:
        problems.append("result.json 未生成")
        return None
    if result.get("status") != "success":
        problems.append(f"status={result.get('status')}，期望 success")
    csv_path = os.path.join(out_dir, "data.csv")
    if not os.path.exists(csv_path):
        problems.append("data.csv 未生成")
        return None
    with open(csv_path, encoding="utf-8") as f:
        header = f.readline().strip()
    if header != "series,x,y":
        problems.append(f"CSV 表头={header!r}，期望 'series,x,y'")
    svg_path = os.path.join(out_dir, "figure.svg")
    if not os.path.exists(svg_path):
        problems.append("figure.svg 未生成")
    else:
        with open(svg_path, encoding="utf-8") as f:
            svg = f.read()
        if "<image" in svg or "data:image" in svg:
            problems.append("figure.svg 内嵌了位图")
        if svg.count("<text") < 4:
            problems.append(f"<text> 仅 {svg.count('<text')} 个，文字可能不可编辑")
        if 'id="layer-data"' not in svg:
            problems.append("figure.svg 缺少 layer-data 分组")
        if "data-series=" not in svg:
            problems.append("figure.svg 没有带 data-series 的矢量数据对象")
    for name in ("verify_report.json", "run.log", "journal.jsonl",
                 "budget.json", "result_snapshot.sha"):
        if not os.path.exists(os.path.join(out_dir, name)):
            problems.append(f"缺少证据文件 {name}")
    return group(load_csv(csv_path))


def check_line():
    proc, result, out_dir = run_case("positive", "chart.png", "meta.json")
    problems = []
    got = common_checks(result, out_dir, problems)
    errs = {}
    if got:
        if set(got) != {"Sample A", "Sample B"}:
            problems.append(f"系列={sorted(got)}，期望 Sample A / Sample B")
        ref = load_ref(os.path.join(HERE, "positive", "reference.csv"))
        for name, pts in got.items():
            if name not in ref:
                continue
            e = [abs(y - interp(ref[name], x)) for x, y in pts]
            errs[name] = median(e)
            if errs[name] > TOL_LINEAR:
                problems.append(f"{name} 中位绝对误差 {errs[name]:.4f} > {TOL_LINEAR}")
    return problems, proc, errs


def check_bar():
    proc, result, out_dir = run_case("positive_bar", "bar.png", "meta.json")
    problems = []
    got = common_checks(result, out_dir, problems)
    if got:
        pts = got.get("Rate") or []
        with open(os.path.join(HERE, "positive_bar", "expected.json"), encoding="utf-8") as f:
            exp = json.load(f)
        if len(pts) != len(exp["bars"]):
            problems.append(f"棒数={len(pts)}，期望 {len(exp['bars'])}")
        else:
            for (gx, gy), (ex, eh) in zip(sorted(pts), sorted(exp["bars"])):
                if abs(gx - ex) > exp["tol"] or abs(gy - eh) > exp["tol"]:
                    problems.append(f"棒 ({gx:.2f},{gy:.2f}) 偏离期望 ({ex},{eh})")
                    break
    return problems, proc, {}


def check_log():
    proc, result, out_dir = run_case("positive_log", "log.png", "meta.json")
    problems = []
    got = common_checks(result, out_dir, problems)
    errs = {}
    if got:
        ref = load_ref(os.path.join(HERE, "positive_log", "reference.csv"))
        for name, pts in got.items():
            e = [abs(y - interp(ref[name], x)) / max(1e-12, interp(ref[name], x))
                 for x, y in pts]
            errs[name] = median(e)
            if errs[name] > TOL_LOG:
                problems.append(f"{name} 中位相对误差 {errs[name]:.3%} > {TOL_LOG:.0%}")
    return problems, proc, errs


def check_negative(case, image, expected_code):
    proc, result, _ = run_case(case, image, "meta.json")
    return _assert_blocked(proc, result, expected_code)


def _assert_blocked(proc, result, expected_code):
    problems = []
    if result is None:
        return ["result.json 未生成（拒绝时也必须留下证据）"], proc
    if result.get("status") != "blocked":
        problems.append(f"status={result.get('status')}，期望 blocked")
    code = (result.get("reason") or {}).get("code")
    if code != expected_code:
        problems.append(f"reason.code={code}，期望 {expected_code}")
    if result.get("outputs"):
        problems.append(f"blocked 时 outputs 应为空，实际 {result.get('outputs')}")
    return problems, proc


def build_injected(tmp):
    """F1: 无坐标框；F2: meta 缺 y 范围。都在临时目录现场构造。"""
    cases = []

    f1 = os.path.join(tmp, "F1_no_frame")
    os.makedirs(f1, exist_ok=True)
    im = Image.new("RGB", (640, 420), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for i in range(500):
        x = 60 + i
        y = int(200 + 80 * (1 if i % 60 < 30 else -1))
        d.point((x, y), fill=(214, 39, 40))
    im.save(os.path.join(f1, "noframe.png"))
    with open(os.path.join(f1, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"chart_type": "line",
                   "x": {"min": 0, "max": 1, "label": "t"},
                   "y": {"min": 0, "max": 1, "label": "v"},
                   "series": [{"name": "A", "color": "#d62728"}]}, f, ensure_ascii=False)
    cases.append(("F1_no_frame", os.path.join(f1, "noframe.png"),
                  os.path.join(f1, "meta.json"), "plot_frame_incomplete"))

    f2 = os.path.join(tmp, "F2_meta_no_y_range")
    os.makedirs(f2, exist_ok=True)
    shutil.copy(os.path.join(HERE, "positive", "chart.png"), os.path.join(f2, "chart.png"))
    with open(os.path.join(HERE, "positive", "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    meta["y"] = {"label": "Signal (a.u.)", "scale": "linear"}
    with open(os.path.join(f2, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    cases.append(("F2_meta_no_y_range", os.path.join(f2, "chart.png"),
                  os.path.join(f2, "meta.json"), "meta_axis_range_missing"))
    return cases


def main():
    if not os.path.exists(os.path.join(HERE, "positive_bar", "bar.png")):
        subprocess.run([sys.executable, os.path.join(HERE, "make_fixtures.py")], check=True)

    failures = 0
    total = 0

    for title, fn in (("正例 · 线性折线（双系列）", check_line),
                      ("正例 · 竖棒图（单系列 4 棒）", check_bar),
                      ("正例 · 对数纵轴", check_log)):
        probs, proc, errs = fn()
        total += 1
        print(f"=== {title} ===")
        print(proc.stdout.strip() or "(stdout 为空)")
        if errs:
            print("中位误差:", {k: round(v, 4) for k, v in errs.items()})
        print("PASS" if not probs else "FAIL " + "; ".join(probs))
        failures += bool(probs)
        print()

    for case, image, code in (("negative_blank", "blank.png", "no_series_pixels"),
                              ("negative_same_color", "same_color.png", "series_color_collision")):
        probs, proc = check_negative(case, image, code)
        total += 1
        print(f"=== 负例 · {case} ===")
        print(proc.stdout.strip() or "(stdout 为空)")
        print("PASS" if not probs else "FAIL " + "; ".join(probs))
        failures += bool(probs)
        print()

    with tempfile.TemporaryDirectory(prefix="inject-") as tmp:
        for name, image, meta, code in build_injected(tmp):
            out_dir = os.path.join(OUT, name)
            proc, result, _ = run(image, meta, out_dir)
            probs, proc = _assert_blocked(proc, result, code)
            total += 1
            print(f"=== 注入缺陷 · {name} ===")
            print(proc.stdout.strip() or "(stdout 为空)")
            print("PASS" if not probs else "FAIL " + "; ".join(probs))
            failures += bool(probs)
            print()

    print(f"结果: {total - failures}/{total} 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
