"""pixels — 只改指定区域的像素级编辑（Pillow + 标准库，每步可复算）。

所有修改都限制在 region 矩形内，且做成**确定性的纯函数**：
同样输入 + 同样参数 -> 同样输出（无随机、无模型）。
保护区域不是"尽量不动"，而是改完后从底图整块贴回，再在检查里逐像素比对。
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple

from PIL import Image, ImageDraw

import svgcore as S
from spec import LocalEditError


def load_raster(path: str, background: str = "#FFFFFF") -> Image.Image:
    """PNG/JPG 直接读；SVG 用包内栅格化器转成位图（保证夹具可迁移）。"""
    if not os.path.isfile(path):
        raise LocalEditError("base_image_missing", "底图文件不存在: %s" % path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".svg":
        tree = S.load(path)
        image, _ = S.rasterize(tree, background=background)
        return image.convert("RGB")
    try:
        with Image.open(path) as handle:
            return handle.convert("RGB")
    except Exception as exc:
        raise LocalEditError("base_image_unreadable", "底图无法读取 %s: %s" % (path, exc))


def _luma(pixel) -> float:
    return 0.299 * pixel[0] + 0.587 * pixel[1] + 0.114 * pixel[2]


def _parse(value, field: str):
    color = S.parse_color(value) if isinstance(value, str) else None
    if color is None:
        raise LocalEditError("change_invalid", "%s 需要合法颜色，收到 %r" % (field, value))
    return color


def _coverage(pixel, background) -> float:
    """像素属于"对象"的程度：0=纯背景，1=完全不透明。用于保住抗锯齿边缘与明暗。"""
    bg_luma = max(1.0, _luma(background))
    delta = bg_luma - _luma(pixel)
    if delta <= 0:
        return 0.0
    return max(0.0, min(1.0, delta / (bg_luma * 0.85)))


def _center_color(image: Image.Image, region) -> Tuple[int, int, int]:
    """区域中心 9x9 小块的众数颜色，用来界定"目标对象"的色相。"""
    x, y, w, h = region
    px = image.load()
    counts: Dict[Tuple[int, int, int], int] = {}
    cx, cy = x + w // 2, y + h // 2
    for yy in range(max(y, cy - 4), min(y + h, cy + 5)):
        for xx in range(max(x, cx - 4), min(x + w, cx + 5)):
            counts[px[xx, yy]] = counts.get(px[xx, yy], 0) + 1
    if not counts:
        return (0, 0, 0)
    return max(counts.items(), key=lambda kv: kv[1])[0]


def apply_change(image: Image.Image, change: Dict[str, Any], region: Tuple[int, int, int, int],
                 background: str = "#FFFFFF") -> Dict[str, Any]:
    x, y, w, h = region
    out = image.copy()
    px_out = out.load()
    px_in = image.load()
    bg = _parse(background, "background")
    target_color = _parse(change.get("value"), "change.value") if change["type"] != "asset_replace" else None
    changed = 0

    if change["type"] in ("fill_color", "replace_color"):
        object_color = None
        if change["type"] == "replace_color":
            object_color = _parse(change.get("from_color"), "change.from_color")
        elif change.get("from_color"):
            object_color = _parse(change.get("from_color"), "change.from_color")
        else:
            # 没给 from 时，取区域中心处的颜色作为"目标对象色"（对象通常在区域中心）
            object_color = _center_color(image, region)
        tolerance = float(change.get("tolerance") or 80)
        ref_luma = max(1.0, _luma(object_color))
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                pixel = px_in[xx, yy]
                dist = sum((a - b) ** 2 for a, b in zip(pixel, object_color)) ** 0.5
                if dist > tolerance:
                    continue
                # 按亮度比缩放目标色：保留原有的明暗与描边层次
                ratio = max(0.35, min(1.35, _luma(pixel) / ref_luma))
                new = tuple(max(0, min(255, int(round(c * ratio)))) for c in target_color)
                if new != pixel:
                    px_out[xx, yy] = new
                    changed += 1

    elif change["type"] == "hatch":
        period = max(3, int(change.get("period") or 8))
        line_width = max(1, int(change.get("line_width") or 3))
        object_color = (_parse(change.get("from_color"), "change.from_color")
                        if change.get("from_color") else _center_color(image, region))
        tolerance = float(change.get("tolerance") or 80)
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                pixel = px_in[xx, yy]
                dist = sum((a - b) ** 2 for a, b in zip(pixel, object_color)) ** 0.5
                if dist > tolerance:
                    continue
                if (xx + yy) % period < line_width:
                    new = tuple(int(round(bg[i] + (target_color[i] - bg[i]) * 0.92)) for i in range(3))
                else:
                    new = tuple(int(round(bg[i] + (target_color[i] - bg[i]) * 0.28)) for i in range(3))
                if new != pixel:
                    px_out[xx, yy] = new
                    changed += 1

    elif change["type"] == "shape":
        draw = ImageDraw.Draw(out)
        draw.rectangle([x, y, x + w - 1, y + h - 1], fill=bg)
        changed += w * h
        shape = (change.get("shape") or "ellipse").lower()
        outline = _parse(change.get("stroke") or change.get("value"), "shape 描边色")
        width = max(1, int(change.get("line_width") or 2))
        if shape == "rect":
            draw.rectangle([x + 2, y + 2, x + w - 3, y + h - 3], fill=target_color,
                           outline=outline, width=width)
        else:
            draw.ellipse([x + 2, y + 2, x + w - 3, y + h - 3], fill=target_color,
                         outline=outline, width=width)

    elif change["type"] == "asset_replace":
        asset_path = change.get("asset")
        if not asset_path or not os.path.isfile(str(asset_path)):
            raise LocalEditError("asset_missing", "asset_replace 的素材文件不存在: %r" % asset_path)
        asset = load_raster(str(asset_path))
        asset = asset.resize((w, h), Image.LANCZOS)
        out.paste(asset, (x, y))
        changed += w * h

    else:
        raise LocalEditError("unsupported_change", "未实现的修改类型: %s" % change["type"])

    return {"image": out, "changed_pixels": changed,
            "region": [x, y, w, h],
            "change_type": change["type"],
            "target_color": S.hex_color(target_color) if target_color else None}


def restore_protected(image: Image.Image, base: Image.Image,
                      protect: list) -> Tuple[Image.Image, list]:
    """把保护区域整块从底图贴回，返回 (新图, 每个保护区的还原信息)。"""
    out = image.copy()
    records = []
    for item in protect:
        x, y, w, h = item["region_px"]
        box = (x, y, x + w, y + h)
        crop = base.crop(box)
        out.paste(crop, (x, y))
        records.append({"name": item["name"], "box": [x, y, w, h],
                        "restored_pixels": w * h})
    return out, records


def make_before_after(base: Image.Image, result: Image.Image, title: str,
                      base_label: str = "base", gap: int = 10) -> Image.Image:
    """左：底图；右：修改后。上方留 28px 写标题。"""
    width, height = base.size
    canvas = Image.new("RGB", (width * 2 + gap, height + 30), (245, 245, 245))
    canvas.paste(base, (0, 30))
    canvas.paste(result, (width + gap, 30))
    draw = ImageDraw.Draw(canvas)
    font = S.get_font(13, False, False)
    draw.text((8, 8), "BEFORE (base: %s)" % base_label, font=font, fill=(60, 60, 60))
    draw.text((width + gap + 8, 8), "AFTER %s" % title, font=font, fill=(150, 30, 30))
    return canvas


def make_diff(base: Image.Image, result: Image.Image) -> Tuple[Image.Image, int]:
    """差异图：灰底，被改动的像素标红。"""
    width, height = base.size
    diff = Image.new("RGB", (width, height), (238, 238, 238))
    dp = diff.load()
    bp = base.load()
    rp = result.load()
    count = 0
    for yy in range(height):
        for xx in range(width):
            if bp[xx, yy] != rp[xx, yy]:
                dp[xx, yy] = (200, 40, 40)
                count += 1
    return diff, count


def region_pixels(image: Image.Image, region) -> list:
    x, y, w, h = region
    px = image.load()
    values = []
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            values.append(px[xx, yy])
    return values


def mean_color(pixels) -> Optional[Tuple[float, float, float]]:
    if not pixels:
        return None
    n = float(len(pixels))
    return (sum(p[0] for p in pixels) / n, sum(p[1] for p in pixels) / n,
            sum(p[2] for p in pixels) / n)


def regions_identical(a: Image.Image, b: Image.Image, region) -> bool:
    x, y, w, h = region
    pa, pb = a.load(), b.load()
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if pa[xx, yy] != pb[xx, yy]:
                return False
    return True


def outside_diff_count(base: Image.Image, result: Image.Image, keep_regions) -> int:
    """统计 keep_regions 之外被改动的像素数。"""
    width, height = base.size
    bp, rp = base.load(), result.load()
    mask = set()
    for x, y, w, h in keep_regions:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                mask.add((xx, yy))
    count = 0
    for yy in range(height):
        for xx in range(width):
            if (xx, yy) in mask:
                continue
            if bp[xx, yy] != rp[xx, yy]:
                count += 1
    return count
