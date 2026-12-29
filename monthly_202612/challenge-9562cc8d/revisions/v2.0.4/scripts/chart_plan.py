#!/usr/bin/env python3
"""chart_plan.py - data table -> figure decision plan (stdlib only).

Infers column roles and analysis intent from the real data, then writes
work/chart_plan.json: recommended chart + encoding, rejected chart types with
reasons, axis/unit/scale rules, error-bar definition, colourblind-safe palette,
export specs, and a caption skeleton whose numbers are filled at render time.

Usage:
  python scripts/chart_plan.py --input data.csv --out work --intent auto
Exit 0 always; plan["status"] is pass|review and every caveat is in notes.
"""
import argparse
import csv
import json
import math
import os
import re
import sys
from collections import Counter

PALETTE = [("orange", "#E69F00"), ("skyblue", "#56B4E9"), ("green", "#009E73"),
           ("yellow", "#F0E442"), ("blue", "#0072B2"), ("vermillion", "#D55E00"),
           ("purple", "#CC79A7"), ("grey", "#666666")]
GRAYS = ["#111111", "#4D4D4D", "#808080", "#B3B3B3", "#D9D9D9"]
TIME_HINT = re.compile(r"(date|time|year|month|day|week|日期|时间|年份|月份)", re.I)
ID_HINT = re.compile(r"(^id$|_id$|^id_|编号|序号|sample_?id|subject_?id|patient_?id|样本号|受试者)", re.I)
UNIT_RE = re.compile(r"[\(\[]([^\)\]]{1,12})[\)\]]|_(mg|kg|g|ml|l|mm|cm|m|s|ms|h|k|mol|degc|ppm|pct)$", re.I)
COMPOUND_RE = re.compile(r"_(mg|kg|g|ug|μg|mol|cfu)_(l|ml|m3|kg|g|h|min|s)$", re.I)
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "missing", "nd", "n.d.", "-", "--",
                  "—", "–", "?"}


def is_missing(v):
    return str(v).strip().lower() in MISSING_TOKENS


def read_table(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        head = fh.read(4096)
        fh.seek(0)
        delim = "\t" if head.count("\t") > head.count(",") else ","
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows:
        return [], []
    return rows[0], [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]


def to_num(v):
    import re, math
    raw=str(v).strip().replace('−','-').replace('％','%')
    if not re.fullmatch(r'[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?(?:[ \t]*%)?',raw):
        return None
    n=float(raw.rstrip('%').replace(',',''))
    return n if math.isfinite(n) else None


def is_date(v):
    return bool(re.match(r"^\d{4}([-/]\d{1,2}){0,2}", str(v).strip()))


def parse_unit(name):
    s = str(name)
    m = COMPOUND_RE.search(s)
    if m:
        return m.group(1) + "/" + m.group(2).upper() if m.group(2).lower() == "l" else m.group(1) + "/" + m.group(2)
    m = UNIT_RE.search(s)
    if not m:
        return ""
    return (m.group(1) or m.group(2) or "").strip()


def profile(header, body):
    cols, n = {}, len(body)
    for i, name in enumerate(header):
        vals = [r[i].strip() for r in body]
        non = [v for v in vals if not is_missing(v)]
        nums = [x for x in (to_num(v) for v in non) if x is not None]
        dates = sum(1 for v in non if is_date(v))
        if not non:
            typ = "empty"
        elif len(nums) == len(non):
            typ = "numeric"
        elif dates >= 0.8 * len(non):
            typ = "time"
        else:
            typ = "text"
        role = "text"
        if typ == "numeric":
            role = "measure"
            if TIME_HINT.search(name) is not None:
                role = "time"
        elif typ == "time":
            role = "time"
        if typ in ("text", "numeric") and len(set(non)) == len(non) and len(non) == n and n > 0:
            if typ == "text" or ID_HINT.search(str(name)):
                role = "id"
        if role in ("text",) and 2 <= len(set(non)) <= 12:
            role = "group"
        cols[name] = {"type": typ, "role": role, "n": n, "non_null": len(non),
                      "missing_rate": round(1 - len(non) / max(n, 1), 4),
                      "unique": len(set(non)), "unit": parse_unit(name),
                      "values": vals}
    return cols


def pick(cols, want, fallback_types=()):
    for name, info in cols.items():
        if info["role"] == want:
            return name
    for name, info in cols.items():
        if info["type"] in fallback_types:
            return name
    return None


def decide(intent, cols, x, y, group, body, x_explicit=False):
    notes, rejected = [], []
    k = cols[group]["unique"] if group else 0
    if intent == "auto":
        if x_explicit and x and cols[x]["role"] == "time" and y:
            intent = "trend"
        elif group and y:
            intent = "compare"
        elif x and y and cols[x]["type"] == "numeric":
            intent = "relationship"
        elif y:
            intent = "distribution"
        else:
            intent = "compare"
        notes.append("intent resolved from data as %s; pass --intent to override" % intent)

    if intent == "compare":
        chart = "bar" if k >= 2 else "histogram"
        enc = {"position": {"x": group, "y": y}, "mark": "bar (mean)", "color": "single hue",
               "facet": None}
        rejected += [("pie", "饼图用角度编码，k=%d 时小类差异被面积/角度夸大，不可跨类比较" % k),
                     ("dual axis", "双轴让两条曲线的交点成为视觉假象，读数无共同尺度")]
        if intent == "compare" and k > 8:
            notes.append("categories=%d > 8: facet or top-k + documented 'Other' bucket" % k)
        if k < 2:
            notes.append("no usable group column: compare falls back to a single-series histogram")
    elif intent == "trend":
        chart = "line"
        enc = {"position": {"x": x, "y": y}, "mark": "line + point", "color": group or "single hue",
               "facet": None}
        rejected += [("bar", "时间序列用并列柱会让不等间隔的时间看起来等距，趋势被误读"),
                     ("area", "堆叠面积把中间系列基线抬高，个体变化不可读")]
    elif intent == "relationship":
        chart = "scatter"
        enc = {"position": {"x": x, "y": y}, "mark": "point", "color": group or "single hue",
               "facet": None}
        rejected += [("dual axis", "两个量纲不同应分面或用标准化，不是叠在同一 y 轴"),
                     ("bubble size", "面积编码难精确读数，且易夸大差异")]
    elif intent == "composition":
        chart = "stacked bar (100%)"
        enc = {"position": {"x": group, "y": y}, "mark": "stacked bar", "color": "categorical",
               "facet": None}
        rejected += [("pie", "构成比较需可加总，角度难对齐；3 类以上用 100% 堆叠条"),
                     ("3-D", "3D 透视让后方面积失真，读数不可复现")]
    else:
        chart = "histogram"
        enc = {"position": {"x": y, "y": "count"}, "mark": "bar (bins)", "color": "single hue",
               "facet": None}
        rejected += [("pie", "连续分布不能切成类别"),
                     ("line", "未经聚合的原始值连线暗示不存在的顺序关系")]

    rejected += [("truncated y-axis", "柱长代表数值，基线不为 0 会按比例放大差异"),
                 ("rainbow colormap", "彩虹色阶亮度非单调，灰度打印与色觉障碍不可辨")]

    scale, ylog = "linear", False
    if y:
        nums = [x for x in (to_num(v) for v in cols[y]["values"]) if x is not None]
        if nums and min(nums) > 0 and max(nums) / min(nums) > 1000 and intent != "compare":
            ylog = True
            scale = "log10 (all values > 0; ticks at 1-2-5 decades)"
            notes.append("dynamic range %.0fx: log axis proposed, label it explicitly" % (max(nums) / min(nums)))
    return intent, chart, enc, rejected, scale, ylog, notes, k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--intent", default="auto",
                    choices=["auto", "compare", "distribution", "trend", "relationship", "composition"])
    ap.add_argument("--x")
    ap.add_argument("--y")
    ap.add_argument("--group")
    ap.add_argument("--error", default="ci95", choices=["sd", "se", "ci95", "none"])
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--width-in", type=float, default=3.5)
    a = ap.parse_args()

    header, body = read_table(a.input)
    if not header:
        print("FAIL: empty input")
        return 1
    cols = profile(header, body)
    y = a.y or pick(cols, "measure")
    x = a.x or pick(cols, "time")
    group = a.group or pick(cols, "group")
    if not y:
        print("FAIL: no numeric measure column; nothing to plot")
        return 1
    if group == y:
        group = next((c for c, i in cols.items() if i["role"] == "group" and c != y), None)

    intent, chart, enc, rejected, scale, ylog, notes, k = decide(
        a.intent, cols, x, y, group, body, x_explicit=bool(a.x))
    if a.intent == "distribution":
        x, group = None, group
    notes += ["column %s missing_rate=%s" % (c, cols[c]["missing_rate"])
              for c in cols if cols[c]["missing_rate"] > 0.05]
    notes += ["column %s constant" % c for c in cols if cols[c]["unique"] == 1 and cols[c]["non_null"]]

    n_by_group = {}
    if group:
        gi_, yi_ = header.index(group), header.index(y)
        cnt = Counter(r[gi_] for r in body if to_num(r[yi_]) is not None)
        n_by_group = {k2: v for k2, v in cnt.items()}
    err = {"definition": {"sd": "mean ± 1 SD", "se": "mean ± 1 SEM (SD/√n)",
                          "ci95": "mean ± 95% CI (t, df=n-1)", "none": "no error bars"}[a.error],
           "scope": "between-replicate variability, not between-group significance",
           "n_by_group": n_by_group,
           "rule": "n<3 per group -> omit error bars and say so in the caption"}
    if n_by_group and min(n_by_group.values()) < 3:
        err["definition"] = "omitted (n<3 in at least one group)"
        notes.append("a group has n<3: error bars omitted, not fabricated")

    width_px = int(round(a.width_in * a.dpi))
    axis_x = group if (chart in ("bar", "box") and group) else x
    plan = {
        "input": os.path.abspath(a.input), "rows": len(body), "intent": intent,
        "status": "review" if notes else "pass",
        "columns": {c: {k2: v for k2, v in i.items() if k2 != "values"} for c, i in cols.items()},
        "selected": {"x": x, "y": y, "group": group},
        "recommendation": {"chart": chart, "encoding": enc,
                           "why": "intent=%s, categories=%d, y=%s" % (intent, k, y)},
        "rejected": [{"chart": c, "reason": r} for c, r in rejected],
        "axis": {"x": {"label": axis_x, "unit": cols[axis_x]["unit"] if axis_x else "", "scale": "linear (time axis)" if axis_x == x and x else "categorical"},
                 "y": {"label": y, "unit": cols[y]["unit"], "scale": scale},
                 "bar_baseline": "0 (mandatory for bar/stacked bar)" if "bar" in chart else "n/a"},
        "error_bars": err,
        "palette": {"categorical": PALETTE, "grayscale_order": GRAYS,
                    "rule": "max 8 categories; beyond that facet or top-k"},
        "typography": {"min_font_pt": 7, "axis_label_pt": 8, "tick_pt": 7, "line_width_pt": 0.8,
                       "note": "single-column 3.5 in; text must stay legible after scaling"},
        "exports": [{"path": "figure.png", "format": "png", "dpi": a.dpi,
                     "width_px": width_px, "width_in": a.width_in},
                    {"path": "figure.svg", "format": "svg", "note": "vector text editable"}],
        "statistics": {"metric": err["definition"],
                       "n_total": len(body), "n_by_group": n_by_group},
        "caption_template": ("图 1. {y_label} 按 {group_label} 分组（{stat}；各组 n = {n_text}）。"
                             "{missing_note}图表由 make_figure.py 依据 chart_plan.json 从 {input} 的 "
                             "{rows} 行数据生成，{dpi} dpi/{format}。"),
        "notes": notes,
        "caption_notes": [n for n in notes if n.startswith("column ") or "categories=" in n
                          or "n<3" in n or "omitted" in n],
    }
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "chart_plan.json"), "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)
    print("intent=%s chart=%s y=%s group=%s rows=%d notes=%d"
          % (intent, chart, y, group, len(body), len(notes)))
    for n in notes[:8]:
        print("  ~", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
