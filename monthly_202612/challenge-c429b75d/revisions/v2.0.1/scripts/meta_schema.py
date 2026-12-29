"""meta.json 容错解析：官方未公布字段名，用别名表映射到内部结构。

设计原则：
- 缺关键信息显式报 MetaError，不猜默认值。
- 所有推断与降级写进 warnings，供 result.json 复核。
"""
from __future__ import annotations

import json
import math
import re

NAMED_COLORS = {
    "red": (214, 39, 40), "blue": (31, 119, 180), "green": (44, 160, 44),
    "orange": (255, 127, 14), "purple": (148, 103, 189), "brown": (140, 86, 75),
    "pink": (227, 119, 194), "gray": (127, 127, 127), "grey": (127, 127, 127),
    "olive": (188, 189, 34), "cyan": (23, 190, 207), "magenta": (255, 0, 255),
    "black": (0, 0, 0), "navy": (0, 0, 128), "teal": (0, 128, 128),
    "crimson": (220, 20, 60), "gold": (255, 215, 0), "violet": (238, 130, 238),
}

AXIS_NODE_KEYS = {
    "x": ("x", "x_axis", "xAxis", "xaxis", "axis_x", "horizontal_axis"),
    "y": ("y", "y_axis", "yAxis", "yaxis", "axis_y", "vertical_axis"),
}


class MetaError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _pick(scope, names):
    if not isinstance(scope, dict):
        return None
    for n in names:
        v = scope.get(n)
        if v is not None:
            return v
    return None


def _parse_num(v) -> float:
    if isinstance(v, bool):
        raise ValueError("bool is not a number")
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        if re.fullmatch(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s):
            return float(s)
    raise ValueError(f"not a number: {v!r}")


def _num(v):
    try:
        x = _parse_num(v)
    except OverflowError as error:
        raise ValueError("numeric overflow") from error
    if not math.isfinite(x):
        raise ValueError("nonfinite number")
    return x


def channels(parts):
    values = []
    try:
        for part in parts[:3]:
            pct = isinstance(part, str) and part.endswith("%")
            val = _num(part[:-1] if pct else part)
            if not 0 <= val <= (100 if pct else 255):
                raise ValueError
            values.append(round(val * 255 / 100 if pct else val))
    except (TypeError, ValueError):
        raise MetaError("meta_series_color_invalid", f"颜色分量超出范围或非数值 {parts!r}")
    return tuple(values)


def parse_color(v):
    if isinstance(v, str):
        s = v.strip().lower()
        if s.startswith("#"):
            h = s[1:]
            if len(h) == 3:
                h = "".join(c * 2 for c in h)
            if re.fullmatch(r"[0-9a-f]{6}", h):
                return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        m = re.fullmatch(r"rgba?\(([^)]*)\)", s)
        if m:
            parts = [p.strip() for p in m.group(1).split(",")]
            if len(parts) >= 3:
                return channels(parts)
        if s in NAMED_COLORS:
            return NAMED_COLORS[s]
        if re.fullmatch(r"[0-9a-f]{6}", s):
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        try:
            return channels(v)
        except (TypeError, ValueError):
            pass
    if isinstance(v, dict):
        for k in ("hex", "rgb", "value", "color", "colour"):
            if k in v:
                return parse_color(v[k])
    raise MetaError("meta_series_color_invalid", f"无法解析颜色 {v!r}")


def _norm_scale(s) -> str:
    if s is None:
        return "linear"
    t = str(s).strip().lower()
    if t in {"symlog", "logit", "sqrt", "asinh", "power", "categorical"}:
        raise MetaError("meta_scale_unsupported", f"暂不支持坐标变换 {t}")
    if "log" in t:
        return "log"
    if any(k in t for k in ("ratio", "fraction", "normaliz", "proportion", "height", "percent")):
        return "frame_ratio"
    return "linear"


def _norm_chart(s) -> str:
    if s is None:
        return "line"
    t = str(s).strip().lower()
    if any(k in t for k in ("bar", "column", "hist", "柱", "竖棒")):
        return "bar"
    return "line"


def _parse_axis(raw, which, warnings):
    node = None
    for k in AXIS_NODE_KEYS[which]:
        if isinstance(raw.get(k), dict):
            node = raw[k]
            break
    scope = {}
    for k, v in raw.items():
        if not isinstance(k, str):
            continue
        kl = k.lower()
        if kl in AXIS_NODE_KEYS[which]:
            continue
        if kl.startswith(which) and len(kl) > len(which):
            scope[kl[len(which):].lstrip("_-")] = v
    if node:
        scope.update({str(k).lower(): v for k, v in node.items()})
    if not scope:
        raise MetaError("meta_axis_missing", f"meta.json 中找不到 {which} 轴信息")

    rng = None
    for key in ("range", "limits", "extent", "domain", "value_range", "data_range"):
        v = _pick(scope, (key,))
        if isinstance(v, (list, tuple)) and len(v) == 2:
            try:
                rng = (_num(v[0]), _num(v[1]))
            except ValueError:
                rng = None
            if rng:
                break
    if rng is None:
        lo = _pick(scope, ("min", "minimum", "lower", "start", "from", "begin", "low"))
        hi = _pick(scope, ("max", "maximum", "upper", "end", "to", "high"))
        if lo is not None and hi is not None:
            try:
                rng = (_num(lo), _num(hi))
            except ValueError:
                rng = None
    if rng is None:
        raise MetaError("meta_axis_range_missing",
                        f"{which} 轴缺少数值范围（min/max 或 range），无法完成像素→数值标定")
    lo, hi = rng
    if not math.isfinite(hi - lo):
        raise MetaError("meta_axis_range_invalid", "坐标跨度超出可计算范围")
    if hi == lo:
        raise MetaError("meta_axis_range_invalid", f"{which} 轴范围为 0（min=max={lo}）")
    if hi < lo:
        warnings.append(f"{which} 轴 min/max 倒序，已交换")
        lo, hi = hi, lo

    scale = _norm_scale(_pick(scope, ("scale", "type", "kind", "axis_type", "mode", "transform")))
    if scale == "log" and lo <= 0:
        raise MetaError("meta_axis_range_invalid", f"{which} 轴为对数轴，但下限 {lo} ≤ 0")

    label = _pick(scope, ("label", "name", "title", "axis_name", "caption", "text"))
    unit = _pick(scope, ("unit", "units"))
    if label and unit and str(unit) not in str(label):
        label = f"{label} ({unit})"

    ticks = _pick(scope, ("ticks", "tick_values", "tickvals", "tick_labels", "major_ticks"))
    tick_vals = None
    if isinstance(ticks, (list, tuple)) and ticks:
        got = []
        for t in ticks:
            try:
                got.append(_num(t))
            except ValueError:
                got = []
                break
        if got:
            tick_vals = sorted(got)
            if tick_vals[0] < lo - 1e-9 or tick_vals[-1] > hi + 1e-9:
                warnings.append(f"{which} 轴给定的部分刻度超出范围，重绘时已裁剪")
        else:
            warnings.append(f"{which} 轴 ticks 非数值，改为自动生成刻度")

    return {"min": lo, "max": hi, "scale": scale, "label": str(label) if label else which,
            "ticks": tick_vals}


def _parse_series(raw, warnings):
    arr = _pick(raw, ("series", "series_list", "data_series", "lines", "items",
                      "legend", "legends", "curves"))
    if isinstance(arr, dict):
        tmp = []
        for k, v in arr.items():
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("name", k)
            elif isinstance(v, str):
                item = {"name": k, "color": v}
            else:
                item = {"name": k}
            tmp.append(item)
        arr = tmp
    if not isinstance(arr, list) or not arr:
        raise MetaError("meta_series_missing", "meta.json 未提供任何数据系列（series/legend）")

    out = []
    for i, it in enumerate(arr):
        if isinstance(it, str):
            it = {"name": it}
        if not isinstance(it, dict):
            raise MetaError("meta_series_invalid", f"第 {i + 1} 个系列不是对象")
        name = _pick(it, ("name", "label", "legend", "title", "series"))
        if not name:
            raise MetaError("meta_series_invalid", f"第 {i + 1} 个系列缺少名称")
        colraw = _pick(it, ("color", "colour", "hex", "stroke", "rgb", "color_hex",
                            "line_color", "fill"))
        if colraw is None:
            raise MetaError("meta_series_color_missing", f"系列「{name}」缺少颜色字段")
        out.append({
            "name": str(name),
            "color": parse_color(colraw),
            "kind": _norm_chart(_pick(it, ("type", "kind", "chart_type", "shape", "style"))),
        })
    names = [s["name"] for s in out]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise MetaError("meta_series_duplicate", f"系列名称重复: {sorted(dup)}")
    return out


def _parse_area(raw):
    for k in ("plot_area", "frame", "bbox", "axes_pixels", "pixel_box", "plot_box"):
        v = raw.get(k)
        if isinstance(v, dict):
            l = _pick(v, ("left", "x0", "l"))
            t = _pick(v, ("top", "y0", "t"))
            r = _pick(v, ("right", "x1", "r"))
            b = _pick(v, ("bottom", "y1", "b"))
            try:
                return {"left": float(l), "top": float(t),
                        "right": float(r), "bottom": float(b), "source": "meta"}
            except (TypeError, ValueError):
                pass
        if isinstance(v, (list, tuple)) and len(v) == 4:
            try:
                vals = [float(x) for x in v]
                return {"left": vals[0], "top": vals[1],
                        "right": vals[2], "bottom": vals[3], "source": "meta"}
            except (TypeError, ValueError):
                pass
    return None


def load_meta(path):
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        raise MetaError("meta_missing", f"找不到 meta.json: {path}")
    except json.JSONDecodeError as e:
        raise MetaError("meta_unparsable", f"meta.json 不是合法 JSON: {e}")
    if not isinstance(raw, dict):
        raise MetaError("meta_unparsable", "meta.json 顶层不是对象")

    warnings = []
    chart = _norm_chart(_pick(raw, ("chart_type", "plot_type", "chart", "type", "kind", "chart_kind")))
    x = _parse_axis(raw, "x", warnings)
    y = _parse_axis(raw, "y", warnings)
    series = _parse_series(raw, warnings)
    area = _parse_area(raw)
    if area is not None:
        left, top, right, bottom = [area[k] for k in ("left", "top", "right", "bottom")]
        if not (0 <= left < right < math.inf and 0 <= top < bottom < math.inf):
            raise MetaError("meta_frame_invalid", "像素框必须为有限数值且具有正面积")
    title = _pick(raw, ("title", "figure_title", "caption", "name"))
    return {
        "chart_type": chart,
        "x": x,
        "y": y,
        "series": series,
        "plot_area": area,
        "title": str(title) if title else None,
        "warnings": warnings,
        "raw_keys": sorted(str(k) for k in raw.keys()),
    }
