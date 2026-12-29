"""生成可编辑 figure.svg：分层结构、文字为 <text>、数据为真实矢量图元。"""
from __future__ import annotations

import math
import re
from xml.sax.saxutils import escape

SIZE = {"width": 780, "height": 540}
MARGIN = {"left": 96, "right": 156, "top": 56, "bottom": 88}


def fmt(v: float) -> str:
    if v == 0:
        return "0"
    if abs(v) >= 1e4 or abs(v) < 1e-3:
        return f"{v:.3e}"
    return f"{v:.6g}"


def hexc(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(c)) for c in rgb[:3])


def slug(name: str) -> str:
    s = re.sub(r"[^0-9A-Za-z_-]+", "-", str(name)).strip("-")
    return s or "series"


def nice_ticks(lo, hi, n=5):
    if hi <= lo:
        return [lo]
    span = hi - lo
    raw = span / max(1, n - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = mag
    for m in (1, 2, 2.5, 5, 10):
        if span / (m * mag) <= n + 2:
            step = m * mag
            break
    out = []
    v = math.ceil(lo / step - 1e-9) * step
    while v <= hi + step * 1e-9:
        out.append(round(v, 10))
        v += step
    return out


def _ticks(axis):
    lo, hi = axis["min"], axis["max"]
    if axis.get("ticks"):
        return [t for t in axis["ticks"] if lo - 1e-9 <= t <= hi + 1e-9]
    if axis["scale"] == "log":
        return [10 ** e for e in range(math.ceil(math.log10(lo)), math.floor(math.log10(hi)) + 1)]
    if axis["scale"] == "frame_ratio":
        return [i / 5 for i in range(6)]
    return nice_ticks(lo, hi)


def build(meta, extracted, src_name, out_path):
    xa, ya = meta["x"], meta["y"]
    pw = SIZE["width"] - MARGIN["left"] - MARGIN["right"]
    ph = SIZE["height"] - MARGIN["top"] - MARGIN["bottom"]

    def sx(v):
        return MARGIN["left"] + (v - xa["min"]) / (xa["max"] - xa["min"]) * pw

    def frac(v):
        if ya["scale"] == "log":
            lo, hi = math.log10(ya["min"]), math.log10(ya["max"])
            return (math.log10(max(v, 1e-12)) - lo) / (hi - lo) if hi != lo else 0.0
        return (v - ya["min"]) / (ya["max"] - ya["min"])

    def sy(v):
        return MARGIN["top"] + (1 - frac(v)) * ph

    head = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE["width"]}" '
        f'height="{SIZE["height"]}" viewBox="0 0 {SIZE["width"]} {SIZE["height"]}" '
        f'font-family="Helvetica, Arial, sans-serif" font-size="13">',
        f"<title>{escape(str(meta.get('title') or 'Reconstructed figure'))}</title>",
        f"<desc>Reconstructed from bitmap {escape(src_name)}; data estimated by pixel "
        f"calibration, not the original measurement record.</desc>",
        f'<rect id="background" x="0" y="0" width="{SIZE["width"]}" '
        f'height="{SIZE["height"]}" fill="#ffffff"/>',
    ]

    axes = [f'<g id="layer-axes">',
            f'<rect x="{MARGIN["left"]:.2f}" y="{MARGIN["top"]:.2f}" width="{pw:.2f}" '
            f'height="{ph:.2f}" fill="none" stroke="#222222" stroke-width="1.4"/>']
    for t in _ticks(xa):
        x = sx(t)
        axes.append(f'<line x1="{x:.2f}" y1="{MARGIN["top"] + ph:.2f}" x2="{x:.2f}" '
                    f'y2="{MARGIN["top"] + ph + 5:.2f}" stroke="#222222" stroke-width="1"/>')
        axes.append(f'<text x="{x:.2f}" y="{MARGIN["top"] + ph + 20:.2f}" '
                    f'text-anchor="middle" fill="#111111">{escape(fmt(t))}</text>')
    for t in _ticks(ya):
        y = sy(t)
        axes.append(f'<line x1="{MARGIN["left"] - 5:.2f}" y1="{y:.2f}" '
                    f'x2="{MARGIN["left"]:.2f}" y2="{y:.2f}" stroke="#222222" stroke-width="1"/>')
        axes.append(f'<text x="{MARGIN["left"] - 9:.2f}" y="{y + 4:.2f}" '
                    f'text-anchor="end" fill="#111111">{escape(fmt(t))}</text>')
    axes.append("</g>")

    labels = ['<g id="layer-labels">',
              f'<text x="{MARGIN["left"] + pw / 2:.2f}" y="{SIZE["height"] - 26:.2f}" '
              f'text-anchor="middle" font-size="14">{escape(str(xa["label"]))}</text>']
    ycx, ycy = 30, MARGIN["top"] + ph / 2
    labels.append(f'<text x="{ycx}" y="{ycy:.2f}" text-anchor="middle" font-size="14" '
                  f'transform="rotate(-90 {ycx} {ycy:.2f})">{escape(str(ya["label"]))}</text>')
    labels.append("</g>")

    colors = {s["name"]: s["color"] for s in meta["series"]}
    data = ['<g id="layer-data">']
    for s in meta["series"]:
        name = s["name"]
        pts = extracted["points"].get(name) or []
        if not pts:
            continue
        color = hexc(colors[name])
        eid = f"data-{slug(name)}"
        if extracted["chart_type"] == "bar":
            xs = [p[0] for p in pts]
            gaps = [b - a for a, b in zip(xs, xs[1:])]
            span = xa["max"] - xa["min"]
            bw_data = (min(gaps) * 0.62) if gaps else span / 12
            bw = bw_data / span * pw
            base_y = sy(ya["min"] if ya["min"] > 0 else 0.0)
            for i, (xv, yv, _w) in enumerate(pts):
                bx = sx(xv) - bw / 2
                by = sy(yv)
                data.append(f'<rect id="{eid}-{i + 1}" x="{bx:.2f}" y="{by:.2f}" '
                            f'width="{bw:.2f}" height="{max(0.0, base_y - by):.2f}" '
                            f'fill="{color}" fill-opacity="0.85" '
                            f'data-series="{escape(name)}" data-x="{fmt(xv)}" data-y="{fmt(yv)}"/>')
        else:
            d = " ".join(("M" if i == 0 else "L") + f"{sx(xv):.2f},{sy(yv):.2f}"
                         for i, (xv, yv) in enumerate(pts))
            data.append(f'<path id="{eid}" d="{d}" fill="none" stroke="{color}" '
                        f'stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" '
                        f'data-series="{escape(name)}" data-points="{len(pts)}"/>')
    data.append("</g>")

    legend = ['<g id="layer-legend">']
    lx = SIZE["width"] - MARGIN["right"] + 22
    ly = MARGIN["top"] + 6
    for s in meta["series"]:
        color = hexc(colors[s["name"]])
        legend.append(f'<rect x="{lx}" y="{ly}" width="13" height="13" fill="{color}"/>')
        legend.append(f'<text x="{lx + 20}" y="{ly + 11}" '
                      f'data-series="{escape(s["name"])}">{escape(s["name"])}</text>')
        ly += 24
    legend.append("</g>")

    svg = "\n".join(head + axes + data + labels + legend + ["</svg>"]) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return {"bytes": len(svg.encode("utf-8")),
            "text_elements": svg.count("<text"),
            "vector_elements": svg.count("data-series="),
            "layers": svg.count('id="layer-')}
