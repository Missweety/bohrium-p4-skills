"""图像载入、坐标框检测与像素↔数值标定。"""
from __future__ import annotations

import math

from PIL import Image


class Blocked(Exception):
    """无法给出可信结果时抛出；调用方据此输出 status=blocked。"""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def load_image(path):
    try:
        im = Image.open(path)
        im.load()
    except FileNotFoundError:
        raise Blocked("image_missing", f"找不到图片: {path}")
    except Exception as e:  # noqa: BLE001 - 任何解码失败都按不可读处理
        raise Blocked("image_unreadable", f"图片无法解码（{type(e).__name__}: {e}）")
    if im.size[0] < 40 or im.size[1] < 40:
        raise Blocked("image_too_small", f"图片仅 {im.size[0]}x{im.size[1]}，不足以标定坐标")
    return im.convert("RGB")


def _is_dark(p) -> bool:
    r, g, b = p[0], p[1], p[2]
    mx = max(r, g, b)
    mn = min(r, g, b)
    return mx <= 150 and (mx - mn) <= 50


def _clusters(pos, gap=2):
    out = []
    for p in pos:
        if out and p - out[-1][-1] <= gap:
            out[-1].append(p)
        else:
            out.append([p])
    return [sum(c) / len(c) for c in out]


def detect_frame(im, hint=None):
    """返回坐标框像素边界。

    先找贯穿画面的长深色直线（坐标框四边）；不足四条时回退到 meta 给定的 plot_area；
    两者都没有则 blocked，不按数据外接矩形猜。
    """
    W, H = im.size
    px = im.load()
    rows = [0] * H
    cols = [0] * W
    for y in range(H):
        for x in range(W):
            if _is_dark(px[x, y]):
                rows[y] += 1
                cols[x] += 1

    detail = ""
    for ratio in (0.45, 0.3):
        h = [y for y in range(H) if rows[y] >= ratio * W]
        v = [x for x in range(W) if cols[x] >= ratio * H]
        hc = _clusters(h)
        vc = _clusters(v)
        if len(hc) >= 2 and len(vc) >= 2:
            box = {"left": vc[0], "top": hc[0], "right": vc[-1], "bottom": hc[-1],
                   "source": "detected", "h_lines": len(hc), "v_lines": len(vc),
                   "threshold": ratio, "size": [W, H]}
            if box["right"] - box["left"] >= 50 and box["bottom"] - box["top"] >= 40:
                return box
            raise Blocked("plot_frame_too_small",
                          f"检测到坐标框仅 {box['right'] - box['left']:.0f}x"
                          f"{box['bottom'] - box['top']:.0f} 像素，无法可靠估读")
        detail += f"[阈值 {ratio}] 横向长线 {len(hc)} 条 / 纵向长线 {len(vc)} 条；"

    if hint:
        box = dict(hint)
        box.update({"source": "meta", "h_lines": None, "v_lines": None,
                    "threshold": None, "size": [W, H]})
        return box

    raise Blocked("plot_frame_incomplete",
                  "无法从图中检测出完整坐标框（" + detail.strip("；") +
                  "），且 meta.json 未提供 plot_area 像素框")


class Cal:
    """像素坐标 → 数据坐标。横轴按线性处理（题面限定），纵轴支持 linear/log/frame_ratio。"""

    def __init__(self, box, xaxis, yaxis):
        self.box = box
        self.xa = xaxis
        self.ya = yaxis

    def x(self, px_: float) -> float:
        b = self.box
        return self.xa["min"] + (px_ - b["left"]) / (b["right"] - b["left"]) * (
            self.xa["max"] - self.xa["min"])

    def frac(self, py: float) -> float:
        b = self.box
        f = (b["bottom"] - py) / (b["bottom"] - b["top"])
        return min(1.0, max(0.0, f))

    def y(self, py: float) -> float:
        f = self.frac(py)
        ya = self.ya
        if ya["scale"] == "log":
            lo, hi = math.log10(ya["min"]), math.log10(ya["max"])
            return 10 ** (lo + f * (hi - lo))
        if ya["scale"] == "frame_ratio":
            return f
        return ya["min"] + f * (ya["max"] - ya["min"])

    def info(self):
        return {
            "box": {k: round(float(self.box[k]), 2) for k in ("left", "top", "right", "bottom")},
            "box_source": self.box.get("source"),
            "x_scale": "linear",
            "y_scale": self.ya["scale"],
            "x_range": [self.xa["min"], self.xa["max"]],
            "y_range": [self.ya["min"], self.ya["max"]],
        }
