"""按 meta 声明的颜色分离系列，并从像素掩膜恢复数据点。"""
from __future__ import annotations

from figure_frame import Blocked

MAX_POINTS = 800
TOL_BASE = 64
TOL_WIDE = 110


def _dist(a, b) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _median(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return None
    if n % 2:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _collect(px, x0, x1, y0, y1, series, tol, only=None, margin=None):
    """逐像素归到最近的系列颜色；only/margin 用于只补缺失系列时的保守接受。"""
    out = {s["name"]: {} for s in series}
    for x in range(x0, x1):
        for y in range(y0, y1):
            c = px[x, y]
            best, bd, second = None, 1e9, 1e9
            for s in series:
                d = _dist(c, s["color"])
                if d < bd:
                    second = bd
                    bd = d
                    best = s["name"]
                elif d < second:
                    second = d
            if bd > tol or second == bd:
                continue
            if only is not None and best not in only:
                continue
            if margin is not None and second < bd / margin:
                continue
            out[best].setdefault(x, []).append(y)
    return out


def extract(im, box, series, chart_type, tol=TOL_BASE):
    # 颜色过近则无法可靠分离，直接 blocked，不靠位置或顺序硬猜
    for i in range(len(series)):
        for j in range(i + 1, len(series)):
            d = _dist(series[i]["color"], series[j]["color"])
            if d < 12:
                raise Blocked(
                    "series_color_collision",
                    f"系列「{series[i]['name']}」与「{series[j]['name']}」颜色差仅 {d:.1f}，"
                    f"无法从图上可靠分离，拒绝按顺序猜测")
            if d < 40:
                series[i].setdefault("_near", []).append(series[j]["name"])

    px = im.load()
    x0 = int(round(box["left"])) + 2
    x1 = int(round(box["right"])) - 1
    y0 = int(round(box["top"])) + 2
    y1 = int(round(box["bottom"])) - 1

    per_col = _collect(px, x0, x1, y0, y1, series, tol)
    widened = []
    missing = [s["name"] for s in series if not per_col[s["name"]]]
    if missing and len(missing) < len(series):
        # JPEG 压缩或抗锯齿会让实际颜色偏离 meta；仅对缺失系列做一次保守放宽
        alt = _collect(px, x0, x1, y0, y1, series, TOL_WIDE,
                       only=set(missing), margin=0.6)
        for name in missing:
            if alt[name]:
                per_col[name] = alt[name]
                widened.append(name)
        missing = [n for n in missing if not per_col[n]]

    width = max(1, x1 - x0)
    points = {}
    coverage = {}
    for s in series:
        name = s["name"]
        cols = per_col[name]
        coverage[name] = round(len(cols) / width, 3)
        if not cols:
            points[name] = []
        elif chart_type == "bar":
            points[name] = _extract_bars(cols)
        else:
            points[name] = _extract_line(cols, MAX_POINTS)

    missing = [name for name, values in points.items() if not values]
    if len(missing) == len(series):
        raise Blocked(
            "no_series_pixels",
            "在坐标框内没有找到与 meta 声明颜色匹配的像素"
            f"（先按容差 {tol}，再放宽到 {TOL_WIDE} 仍无匹配）；"
            "可能图例颜色与曲线颜色不一致，或该图并非声明类型的二维图")

    return {"points": points, "coverage": coverage, "missing_series": missing,
            "widened_series": widened, "chart_type": chart_type}


def _extract_line(cols, max_points):
    raw = [(x, _median(cols[x])) for x in sorted(cols) if cols[x]]
    if len(raw) <= max_points:
        return raw
    if max_points < 4:
        return [raw[round(j*(len(raw)-1)/max(1,max_points-1))] for j in range(max_points)]
    # Retain measured extrema within each bucket, never synthesize an average x.
    count = (max_points-2)//2
    out = [raw[0]]
    for j in range(count):
        group = raw[1+j*(len(raw)-2)//count:1+(j+1)*(len(raw)-2)//count]
        low = min(group, key=lambda point: point[1])
        high = max(group, key=lambda point: point[1])
        out.extend(sorted({low, high}) if low != high else sorted({group[0], group[-1]}))
    return out + [raw[-1]]


def _extract_bars(cols):
    xs = sorted(cols.keys())
    runs = []
    cur = [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] <= 1:
            cur.append(x)
        else:
            runs.append(cur)
            cur = [x]
    runs.append(cur)

    bars = []
    for run in runs:
        if len(run) < 2:
            continue
        ys = [y for x in run for y in cols[x]]
        bars.append((sum(run) / len(run), min(ys), len(run)))
    return bars
