#!/usr/bin/env python3
"""make_figure.py - render a figure from data + chart_plan.json (numbers come from data).

Every bar/point/line coordinate is computed here from the input table; nothing is
hand-typed. Uses matplotlib when importable, otherwise a stdlib SVG fallback for
bar/line/scatter/histogram. Also writes element_map.json (element -> data ref) and
caption.md (n + statistic + error-bar definition + missing-data note).

Usage:
  python scripts/make_figure.py --input data.csv --plan work/chart_plan.json --out work
Exit 0 on success; figure_meta.json records renderer, sizes and every caveat.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import statistics as st
import sys
from collections import OrderedDict

TCRIT = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
         9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
         16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042}


def tcrit(df):
    if df in TCRIT:
        return TCRIT[df]
    if df > 30:
        return 1.96
    keys = [k for k in TCRIT if k <= df]
    return TCRIT[max(keys)] if keys else TCRIT[1]


def read_table(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        head = fh.read(4096)
        fh.seek(0)
        delim = "\t" if head.count("\t") > head.count(",") else ","
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows:
        return [], []
    # pad short rows the same way chart_plan.read_table does, so a row with a
    # trailing empty field cannot raise IndexError here after planning succeeded
    return rows[0], [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]


def num(v):
    import re, math
    raw=str(v).strip().replace('−','-').replace('％','%')
    if not re.fullmatch(r'[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?(?:[ \t]*%)?',raw):
        return None
    n=float(raw.rstrip('%').replace(',',''))
    return n if math.isfinite(n) else None


def x_coordinates(labels):
    values = [num(x) for x in labels]
    if all(v is not None for v in values) and len(set(values)) == len(labels):
        return values
    return list(range(len(labels)))


def element_csv(entries):
    import io
    stream = io.StringIO(newline="")
    columns = ["element", "source_column", "filter", "n", "value", "unit", "error_bar"]
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(columns)
    for item in entries:
        writer.writerow([item.get(k, "") for k in columns])
    return stream.getvalue()


def aggregate(plan, header, body):
    sel, chart = plan["selected"], plan["recommendation"]["chart"]
    yi = header.index(sel["y"])
    gi = header.index(sel["group"]) if sel.get("group") else None
    xi = header.index(sel["x"]) if sel.get("x") else None
    out = {"chart": chart, "labels": [], "means": [], "sds": [], "ns": [], "points": []}
    if chart in ("bar", "box") and gi is not None:
        buckets = OrderedDict()
        for r in body:
            v = num(r[yi])
            if v is not None:
                buckets.setdefault(r[gi], []).append(v)
        for label, vals in buckets.items():
            out["labels"].append(label)
            out["means"].append(sum(vals) / len(vals))
            out["sds"].append(st.stdev(vals) if len(vals) > 1 else 0.0)
            out["ns"].append(len(vals))
        out["points"] = [{"label": k, "values": v} for k, v in buckets.items()]
    elif chart == "line" and xi is not None:
        xs = sorted({r[xi].strip() for r in body if r[xi].strip()})
        if all(num(x) is not None for x in xs):
            xs.sort(key=num)
        glabels = sorted({r[gi].strip() for r in body}) if gi is not None else [None]
        series = []
        for gl in glabels:
            vals = []
            for xv in xs:
                vs = [num(r[yi]) for r in body
                      if r[xi].strip() == xv and num(r[yi]) is not None
                      and (gi is None or r[gi].strip() == gl)]
                vals.append(sum(vs) / len(vs) if vs else None)
            series.append([gl, vals])
        out.update({"x_labels": xs, "series": series, "labels": xs,
                    "means": [v for _, s in series for v in s if v is not None],
                    "sds": [0.0] * sum(len(s) for _, s in series),
                    "ns": [sum(1 for v in s if v is not None) for _, s in series]})
    elif chart == "scatter" and xi is not None:
        pts = [(num(r[xi]), num(r[yi])) for r in body]
        out["points"] = [(p[0], p[1]) for p in pts if p[0] is not None and p[1] is not None]
    else:
        vals = [v for v in (num(r[yi]) for r in body) if v is not None]
        if not vals:
            return out
        lo, hi = min(vals), max(vals)
        nbins = min(20, max(5, int(len(vals) ** 0.5)))
        w = (hi - lo) / nbins or 1.0
        counts = [0] * nbins
        for v in vals:
            counts[min(nbins - 1, int((v - lo) / w))] += 1
        out.update({"labels": ["%.4g" % (lo + i * w) for i in range(nbins)],
                    "means": counts, "bins": [lo, hi, nbins], "sds": [0.0] * nbins,
                    "ns": [len(vals)] * nbins})
    return out


def errs(plan, agg):
    d = plan["error_bars"]["definition"]
    ng = plan["error_bars"].get("n_by_group") or {}
    if "omitted" in d or (ng and min(ng.values()) < 3):
        return [0.0] * len(agg["means"])
    res = []
    for m, s, n in zip(agg["means"], agg["sds"], agg["ns"]):
        if n < 2:
            res.append(0.0)
        elif d.startswith("mean ± 1 SD"):
            res.append(s)
        elif d.startswith("mean ± 1 SEM"):
            res.append(s / n ** 0.5)
        elif d.startswith("mean ± 95% CI"):
            res.append(tcrit(n - 1) * s / n ** 0.5)
        else:
            res.append(0.0)
    return res


def labels(plan):
    ax, sel = plan["axis"], plan["selected"]

    def with_unit(name, unit):
        if not name:
            return ""
        return name if (not unit or unit.lower() in name.lower()) else "%s (%s)" % (name, unit)

    xname = sel.get("group") if plan["recommendation"]["chart"] in ("bar", "box") else None
    xlabel = with_unit(xname, "") if xname else with_unit(ax["x"]["label"], ax["x"].get("unit", ""))
    return xlabel, with_unit(ax["y"]["label"], ax["y"].get("unit", ""))


def mpl_render(plan, agg, out, png, svg):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    names = {f.name for f in font_manager.fontManager.ttflist}
    cjk = next((c for c in ["Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC", "Heiti SC",
                            "SimHei", "Arial Unicode MS", "WenQuanYi Zen Hei"] if c in names), None)
    if cjk:
        plt.rcParams["font.sans-serif"] = [cjk, "DejaVu Sans"]
    plt.rcParams.update({"axes.unicode_minus": False, "font.size": plan["typography"]["min_font_pt"],
                         "axes.labelsize": plan["typography"]["axis_label_pt"],
                         "savefig.dpi": plan["exports"][0]["dpi"]})
    w = plan["exports"][0]["width_in"]
    fig, ax = plt.subplots(figsize=(w, 0.72 * w))
    xl, yl = labels(plan)
    chart = agg["chart"]
    if chart in ("bar", "box"):
        e = errs(plan, agg)
        ax.bar(range(len(agg["means"])), agg["means"], yerr=e, capsize=2,
               color=plan["palette"]["categorical"][4][1], width=0.62,
               error_kw={"elinewidth": 0.8, "capsize": 2})
        ax.set_xticks(range(len(agg["labels"])))
        ax.set_xticklabels(agg["labels"])
        if all(v >= e0 for v,e0 in zip(agg["means"], e)):
            ax.set_ylim(bottom=0)
    elif chart == "line":
        colors = [c[1] for c in plan["palette"]["categorical"]]
        for j, (gl, vals) in enumerate(agg["series"]):
            pts = [(x, v if v is not None else float("nan")) for x,v in zip(x_coordinates(agg["x_labels"]), vals)]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=colors[j % len(colors)],
                    lw=plan["typography"]["line_width_pt"] * 1.5, marker="o", ms=3, label=gl)
        xs = x_coordinates(agg["x_labels"])
        step = max(1, len(xs) // 8)
        ax.set_xticks(xs[::step])
        ax.set_xticklabels(agg["x_labels"][::step])
        if any(gl for gl, _ in agg["series"]):
            ax.legend(frameon=False, fontsize=6)
    elif chart == "scatter":
        ax.scatter([p[0] for p in agg["points"]], [p[1] for p in agg["points"]],
                   s=9, alpha=0.55, color=plan["palette"]["categorical"][4][1], edgecolors="none")
    else:
        ax.bar(range(len(agg["means"])), agg["means"], color=plan["palette"]["categorical"][4][1], width=1.0)
        step = max(1, len(agg["means"]) // 8)
        ax.set_xticks(range(0, len(agg["means"]), step))
        ax.set_xticklabels(agg["labels"][::step], rotation=0)
    if plan["axis"]["y"]["scale"].startswith("log") and chart == "scatter":
        ax.set_yscale("log")
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(width=0.6, length=2.5)
    fig.tight_layout()
    fig.savefig(os.path.join(out, png), dpi=plan["exports"][0]["dpi"], bbox_inches="tight")
    fig.savefig(os.path.join(out, svg), bbox_inches="tight")
    plt.close(fig)
    return {"renderer": "matplotlib", "cjk_font": cjk}


def svg_render(plan, agg, out, svg):
    W, H, ml, mb, mt, mr = 560, 400, 64, 62, 24, 20
    ys = agg["means"] if agg["means"] else [p[1] for p in agg["points"]]
    from html import escape
    vmin, vmax = min(0, min(ys)*1.12), max(0, max(ys)*1.12)
    if vmin == vmax:
        vmax = 1
    xl, yl = labels(plan)
    def sy(v):
        return H - mb - ((v-vmin) / (vmax-vmin)) * (H - mb - mt)
    xcoords = x_coordinates(agg["x_labels"]) if agg["chart"] == "line" else []
    def sx(i, n):
        if len(xcoords) > 1:
            return ml + (xcoords[i]-xcoords[0])/(xcoords[-1]-xcoords[0]) * (W-ml-mr)
        return ml + (i + 0.5) * (W - ml - mr) / max(n, 1)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif">' % (W, H),
             '<rect width="100%" height="100%" fill="white"/>',
             '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333" stroke-width="1"/>' % (ml, mt, ml, H - mb),
             '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333" stroke-width="1"/>' % (ml, H - mb, W - mr, H - mb)]
    if vmin < 0:
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#555"/>' % (ml, sy(0), W-mr, sy(0)))
    col = plan["palette"]["categorical"][4][1]
    if agg["chart"] == "line":
        colors = [c[1] for c in plan["palette"]["categorical"]]
        n = len(agg["x_labels"])
        for j, (gl, vals) in enumerate(agg["series"]):
            run = []
            for i, value in enumerate(list(vals) + [None]):
                if value is not None:
                    run.append("%.1f,%.1f" % (sx(i, n), sy(value)))
                else:
                    if len(run) >= 2:
                        parts.append('<polyline fill="none" stroke="%s" stroke-width="1.6" points="%s"/>'
                                     % (colors[j % len(colors)], " ".join(run)))
                    run = []
            for i, v in enumerate(vals):
                if v is not None:
                    parts.append('<circle cx="%.1f" cy="%.1f" r="2.6" fill="%s"/>'
                                 % (sx(i, n), sy(v), colors[j % len(colors)]))
        for i in range(0, n, max(1, n // 8)):
            parts.append('<text x="%.1f" y="%d" font-size="9" text-anchor="middle">%s</text>'
                         % (sx(i, n), H - mb + 14, escape(str(agg["x_labels"][i])[:12])))
    elif agg["chart"] == "scatter":
        xs = [p[0] for p in agg["points"]]
        xmin, xmax = min(xs), max(xs)
        for x0, y0 in agg["points"]:
            px = ml + (x0 - xmin) / ((xmax - xmin) or 1) * (W - ml - mr)
            parts.append('<circle cx="%.1f" cy="%.1f" r="2.4" fill="%s" opacity="0.55"/>' % (px, sy(y0), col))
    else:
        n = max(len(ys), 1)
        bw = (W - ml - mr) / n * 0.7
        for i, v in enumerate(ys):
            parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>'
                         % (sx(i, n) - bw / 2, min(sy(v),sy(0)), bw, abs(sy(0)-sy(v)), col))
        step = max(1, n // 8)
        for i in range(0, n, step):
            parts.append('<text x="%.1f" y="%d" font-size="9" text-anchor="middle">%s</text>'
                         % (sx(i, n), H - mb + 14, escape(str(agg["labels"][i])[:12])))
    for frac, v in ((0, vmin), (0.5, (vmin + vmax) / 2), (1, vmax)):
        parts.append('<text x="%d" y="%.1f" font-size="9" text-anchor="end">%.3g</text>' % (ml - 6, H - mb - frac * (H - mb - mt) + 3, v))
    parts.append('<text x="%.1f" y="%d" font-size="10" text-anchor="middle">%s</text>'
                 % ((ml + W - mr) / 2, H - 12, escape(str(xl))))
    parts.append('<text x="14" y="%.1f" font-size="10" transform="rotate(-90 14 %.1f)" text-anchor="middle">%s</text>'
                 % ((mt + H - mb) / 2, (mt + H - mb) / 2, escape(str(yl))))
    parts.append("</svg>")
    with open(os.path.join(out, svg), "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return {"renderer": "stdlib-svg-fallback", "cjk_font": None,
            "note": "matplotlib unavailable: SVG only, no error bars, no PNG"}


def contract_case_id(out):
    path = os.path.join(out, "contract.json")
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8")).get("case_id") or ""
        except (ValueError, OSError):
            return ""
    return ""


def check_caption(caption, plan):
    """Machine-check the four things a standalone caption must state."""
    low = caption.lower()
    yunit = (plan["axis"]["y"].get("unit") or "").strip()
    rows, src = str(plan["rows"]), os.path.basename(plan["input"])
    cc = {
        "has_sample_size": bool(re.search(r"\bn\s*[=＝][^。;；]{0,80}\d", caption)),
        "has_error_bar_definition": any(k in low for k in
                                       ("sd", "sem", "95% ci", "error bars", "omitted",
                                        "误差线", "标准差", "标准误", "未绘制")),
        "has_axis_unit": (yunit.lower() in low) if yunit else ("单位" in caption),
        "has_source_and_rows": (src in caption) and (rows in caption),
        "has_render_spec": bool(re.search(r"\d+\s*dpi|dpi", low))
                            and any(f in low for f in ("png", "svg", "matplotlib", "矢")),
    }
    if not cc["has_axis_unit"]:
        cc["has_axis_unit"] = "单位" in caption or "unit" in low
    return cc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--plan", default="work/chart_plan.json")
    ap.add_argument("--out", default="work")
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    header, body = read_table(a.input)
    agg = aggregate(plan, header, body)
    if not agg["means"] and not agg["points"]:
        os.makedirs(a.out, exist_ok=True)
        blocked_fields = {"figure_svg": "", "figure_png": "", "caption": "", "chart": "",
                          "element_map": [], "code_path": "make_figure.py",
                          "result_table": "", "metrics": {}, "data_snapshot": {},
                          "anomalies": [{"type": "no_plottable_values",
                                         "detail": "按 chart_plan 选择的列在解析后没有可用数值"}]}
        if contract_case_id(a.out):
            blocked_fields["case_id"] = contract_case_id(a.out)
        json.dump({"status": "blocked",
                   "fields": blocked_fields,
                   "uncertainty": ["无可绘制的数值：所有候选列均为空或非数值"],
                   "limits": "未生成图件：输入无可用数值列",
                   "artifacts": {}}, open(os.path.join(a.out, "draft.json"), "w"),
                  ensure_ascii=False, indent=1)
        print("FAIL: no plottable values after parsing; draft marked blocked")
        return 1
    os.makedirs(a.out, exist_ok=True)
    meta = {}
    try:
        meta = mpl_render(plan, agg, a.out, "figure.png", "figure.svg")
    except Exception as exc:  # noqa: BLE001
        meta = svg_render(plan, agg, a.out, "figure.svg")
        meta["matplotlib_error"] = str(exc)[:160]
    ns = plan["statistics"]["n_by_group"]
    n_text = ", ".join("%s = %d" % (k, v) for k, v in ns.items()) if ns else str(plan["statistics"]["n_total"])
    missing = plan.get("caption_notes", plan["notes"])[:3]
    caption = plan["caption_template"].format(
        y_label=labels(plan)[1],
        group_label=plan["selected"].get("group") or "全部样本", stat=plan["statistics"]["metric"],
        n_text=n_text, missing_note=("数据说明：" + "；".join(missing) + "。") if missing else "",
        input=os.path.basename(plan["input"]), rows=plan["rows"],
        dpi=plan["exports"][0]["dpi"], format=meta["renderer"])
    if not (plan["axis"]["y"].get("unit") or "").strip() and "单位" not in caption:
        caption += " 注：源表 %s 列未标注单位。" % plan["selected"]["y"]
    with open(os.path.join(a.out, "caption.md"), "w", encoding="utf-8") as fh:
        fh.write(caption + "\n")
    cc = check_caption(caption, plan)
    caption_problems = [k for k, v in cc.items() if not v]
    emap = []
    if agg["chart"] == "line":
        for gl, vals in agg["series"]:
            for xv, v in zip(agg["x_labels"], vals):
                if v is None:
                    continue
                cnt = sum(1 for r in body if r[header.index(plan["selected"]["x"])].strip() == xv
                          and num(r[header.index(plan["selected"]["y"])]) is not None
                          and (gl is None or r[header.index(plan["selected"]["group"])].strip() == gl))
                emap.append({"element": "line[%s][%s]" % (gl or "all", xv),
                             "source_column": plan["selected"]["y"],
                             "filter": ("group=%s;" % gl if gl else "") + "x=%s" % xv,
                             "n": cnt, "value": round(v, 6), "unit": plan["axis"]["y"]["unit"],
                             "error_bar": 0.0})
    for i, lab in enumerate(agg["labels"] if agg["chart"] != "line" else []):
        emap.append({"element": "%s[%s]" % (agg["chart"], lab),
                     "source_column": plan["selected"]["y"],
                     "filter": "%s == %s" % (plan["selected"].get("group") or plan["selected"].get("x") or "-", lab),
                     "n": agg["ns"][i] if i < len(agg["ns"]) else None,
                     "value": round(agg["means"][i], 6) if i < len(agg["means"]) else None,
                     "unit": plan["axis"]["y"]["unit"],
                     "error_bar": (errs(plan, agg)[i] if agg["chart"] in ("bar", "box") else 0.0)})
    if agg["chart"] == "scatter":
        emap = [{"element": "scatter", "source_column": "%s vs %s" % (plan["selected"]["x"], plan["selected"]["y"]),
                 "filter": "pairwise non-missing", "n": len(agg["points"]), "value": "raw points",
                 "unit": plan["axis"]["y"]["unit"]}]
    with open(os.path.join(a.out, "element_map.json"), "w", encoding="utf-8") as fh:
        json.dump({"figure": "figure.svg", "chart": agg["chart"], "elements": emap,
                   "renderer": meta["renderer"], "unmapped": []}, fh, ensure_ascii=False, indent=1)
    meta.update({"caption_path": "caption.md", "element_map": "element_map.json",
                 "exports": plan["exports"], "status": "ok",
                 "caveats": ([meta["note"]] if meta.get("note") else []) + plan["notes"]})
    with open(os.path.join(a.out, "figure_meta.json"), "w") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    sha1 = hashlib.sha1(open(a.input, "rb").read()).hexdigest()
    emap_csv = element_csv(emap)
    if meta["renderer"] != "matplotlib":
        limits = "matplotlib 不可用：仅输出 SVG，无 PNG 与误差线，见 uncertainty"
    elif caption_problems:
        limits = ("图注机检未通过：缺 %s；成品仍需人工补写图注后才能投稿"
                  % ", ".join(caption_problems))
    else:
        limits = ""
    draft = {"status": "partial" if (meta["renderer"] != "matplotlib" or caption_problems) else "ok",
             "fields": {"figure_svg": "figure.svg",
                        "figure_png": "figure.png" if meta["renderer"] == "matplotlib" else "",
                        "caption": caption, "chart": agg["chart"],
                        "element_map": emap, "code_path": "make_figure.py",
                        "result_table": "figure_elements.csv",
                        "metrics": {"chart": agg["chart"], "intent": plan["intent"],
                                    "n_total": plan["statistics"]["n_total"],
                                    "n_by_group": plan["statistics"]["n_by_group"],
                                    "error_bars": plan["error_bars"]["definition"],
                                    "renderer": meta["renderer"], "dpi": plan["exports"][0]["dpi"],
                                    "exports": plan["exports"], "rejected": plan["rejected"],
                                    "caption_check": cc},
                        "data_snapshot": {"file": os.path.basename(a.input), "sha1": sha1,
                                          "rows": plan["rows"]},
                        "anomalies": plan["notes"]},
             "uncertainty": ([meta["note"]] if meta.get("note") else []) +
                            (["中文字体缺失，PNG 中文可能显示为方框；SVG 文本仍可编辑"] if meta["renderer"] == "matplotlib" and not meta.get("cjk_font") else []) +
                            (["图注缺少机检必填项：%s" % ", ".join(caption_problems)] if caption_problems else []),
             "sources": [{"path": os.path.basename(a.input), "sha1": sha1}],
             "changes": [],
             "limits": limits,
             "artifacts": {"caption.md": caption + "\n",
                           "element_map.json": json.dumps({"elements": emap}, ensure_ascii=False, indent=1),
                           "figure_elements.csv": emap_csv,
                           "figure_meta.json": json.dumps(meta, ensure_ascii=False, indent=1),
                           "chart_plan.json": json.dumps(
                               {k: v for k, v in plan.items() if k != "columns"},
                               ensure_ascii=False, indent=1)}}
    if contract_case_id(a.out):
        draft["fields"]["case_id"] = contract_case_id(a.out)
    with open(os.path.join(a.out, "draft.json"), "w", encoding="utf-8") as fh:
        json.dump(draft, fh, ensure_ascii=False, indent=1)
    print("chart=%s renderer=%s elements=%d -> %s/figure.svg" % (agg["chart"], meta["renderer"], len(emap), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
