#!/usr/bin/env python3
"""生成自测夹具：2 个线性正例（折线/竖棒）+ 1 个对数正例 + 2 个负例。

全部为合成数据，不是真实实验数据，也不声称对应任何真实插图。
"""
from __future__ import annotations

import csv
import json
import math
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
BOX = (60, 40, 580, 360)  # left, top, right, bottom
SIZE = (640, 420)
X_MIN, X_MAX, Y_MIN, Y_MAX = 0.0, 10.0, 0.0, 1.0

LINE_META = {
    "title": "Synthetic demo chart (not real data)",
    "chart_type": "line",
    "x": {"min": X_MIN, "max": X_MAX, "label": "Time (s)", "scale": "linear",
          "ticks": [0, 2, 4, 6, 8, 10]},
    "y": {"min": Y_MIN, "max": Y_MAX, "label": "Signal (a.u.)", "scale": "linear",
          "ticks": [0, 0.2, 0.4, 0.6, 0.8, 1]},
    "series": [
        {"name": "Sample A", "color": "#d62728", "type": "line"},
        {"name": "Sample B", "color": "#1f77b4", "type": "line"},
    ],
}


def f_a(x):
    return 0.5 + 0.35 * math.sin(2 * math.pi * x / 5.0)


def f_b(x):
    return 0.9 * math.exp(-0.25 * x) + 0.05


def px_x(x, xmin=X_MIN, xmax=X_MAX):
    l, _, r, _ = BOX
    return l + (x - xmin) / (xmax - xmin) * (r - l)


def px_y(y, ymin, ymax, log=False):
    _, t, _, b = BOX
    if log:
        lo, hi = math.log10(ymin), math.log10(ymax)
        f = (math.log10(y) - lo) / (hi - lo)
    else:
        f = (y - ymin) / (ymax - ymin)
    return b - f * (b - t)


def draw_frame(d):
    l, t, r, b = BOX
    d.rectangle([l, t, r, b], outline=(34, 34, 34), width=2)


def draw_line_series(d, fn, color, ymin, ymax, log=False):
    pts = []
    for i in range(561):
        x = X_MIN + (X_MAX - X_MIN) * i / 560.0
        pts.append((px_x(x), px_y(fn(x), ymin, ymax, log)))
    d.line(pts, fill=color, width=2)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def write_reference(path, series):
    """series: [(name, fn, n)]，按解析值写参考表。"""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["series", "x", "y"])
        for name, fn, n in series:
            for i in range(n + 1):
                x = X_MIN + (X_MAX - X_MIN) * i / n
                w.writerow([name, f"{x:.6g}", f"{fn(x):.6g}"])


def main():
    for d in ("positive", "positive_bar", "positive_log",
              "negative_blank", "negative_same_color"):
        os.makedirs(os.path.join(HERE, d), exist_ok=True)

    # 1) 线性折线，双系列
    im = Image.new("RGB", SIZE, (255, 255, 255))
    d = ImageDraw.Draw(im)
    draw_frame(d)
    draw_line_series(d, f_a, (214, 39, 40), Y_MIN, Y_MAX)
    draw_line_series(d, f_b, (31, 119, 180), Y_MIN, Y_MAX)
    im.save(os.path.join(HERE, "positive", "chart.png"))
    write_json(os.path.join(HERE, "positive", "meta.json"), LINE_META)
    write_reference(os.path.join(HERE, "positive", "reference.csv"),
                    [("Sample A", f_a, 200), ("Sample B", f_b, 200)])

    # 2) 竖棒图，单系列 4 根
    bar_meta = {
        "title": "Synthetic bar chart (not real data)",
        "chart_type": "bar",
        "x": {"min": 0, "max": 5, "label": "Group", "scale": "linear", "ticks": [0, 1, 2, 3, 4, 5]},
        "y": {"min": 0, "max": 10, "label": "Rate (%)", "scale": "linear", "ticks": [0, 2, 4, 6, 8, 10]},
        "series": [{"name": "Rate", "color": "#2ca02c", "type": "bar"}],
    }
    bars = [(0.5, 3.0), (1.5, 5.5), (2.5, 8.0), (3.5, 6.5)]
    im = Image.new("RGB", SIZE, (255, 255, 255))
    d = ImageDraw.Draw(im)
    draw_frame(d)
    for x, h in bars:
        cx = px_x(x, 0, 5)
        top = px_y(h, 0, 10)
        base = px_y(0, 0, 10)
        d.rectangle([cx - 18, top, cx + 18, base - 1], fill=(44, 160, 44))
    im.save(os.path.join(HERE, "positive_bar", "bar.png"))
    write_json(os.path.join(HERE, "positive_bar", "meta.json"), bar_meta)
    with open(os.path.join(HERE, "positive_bar", "expected.json"), "w", encoding="utf-8") as f:
        json.dump({"bars": bars, "tol": 0.2}, f)

    # 3) 对数纵轴，单系列
    def f_log(x):
        return 10 ** (2 + 0.7 * math.sin(2 * math.pi * x / 5.0))

    log_meta = {
        "title": "Synthetic log-axis chart (not real data)",
        "chart_type": "line",
        "x": {"min": X_MIN, "max": X_MAX, "label": "Time (s)", "scale": "linear"},
        "y": {"min": 10, "max": 1000, "label": "Counts", "scale": "log"},
        "series": [{"name": "Counts", "color": "#9467bd", "type": "line"}],
    }
    im = Image.new("RGB", SIZE, (255, 255, 255))
    d = ImageDraw.Draw(im)
    draw_frame(d)
    draw_line_series(d, f_log, (148, 103, 189), 10, 1000, log=True)
    im.save(os.path.join(HERE, "positive_log", "log.png"))
    write_json(os.path.join(HERE, "positive_log", "meta.json"), log_meta)
    write_reference(os.path.join(HERE, "positive_log", "reference.csv"),
                    [("Counts", f_log, 200)])

    # 4) 负例：空图
    im = Image.new("RGB", SIZE, (255, 255, 255))
    d = ImageDraw.Draw(im)
    draw_frame(d)
    im.save(os.path.join(HERE, "negative_blank", "blank.png"))
    write_json(os.path.join(HERE, "negative_blank", "meta.json"), LINE_META)

    # 5) 负例：两系列同色
    im = Image.new("RGB", SIZE, (255, 255, 255))
    d = ImageDraw.Draw(im)
    draw_frame(d)
    draw_line_series(d, f_a, (214, 39, 40), Y_MIN, Y_MAX)
    draw_line_series(d, f_b, (214, 39, 40), Y_MIN, Y_MAX)
    im.save(os.path.join(HERE, "negative_same_color", "same_color.png"))
    same = json.loads(json.dumps(LINE_META))
    for s in same["series"]:
        s["color"] = "#d62728"
    write_json(os.path.join(HERE, "negative_same_color", "meta.json"), same)

    print("fixtures written to", HERE)


if __name__ == "__main__":
    main()
