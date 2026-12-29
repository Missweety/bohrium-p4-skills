#!/usr/bin/env python3
"""readability_check.py — 图件可读性机检（纯标准库，读 PNG/SVG 字节）。

检查:
- PNG 签名/IHDR 像素尺寸/pHYs DPI（≥300）与物理宽度（85/180 mm 栏宽，可指定期望值）；
- SVG viewBox、<title>、<desc>、字号 < min_font_pt 的文本；
- 调色板近似色冲突（RGB 欧氏距离过小）与灰度亮度冲突（色盲/黑白打印不可分）；
- 类别数 > 8 警告；类别 ≥ 2 但未声明第二重编码（shape/linetype/label）警告；
- 字号低于 min_font_pt 报错。

用法:
  python3 scripts/readability_check.py --png figure.png [--svg figure.svg]
      [--palette "#1f77b4,#ff7f0e,..."] [--font-pt 8] [--categories 5]
      [--width-mm 85] [--second-encoding shape] [--min-font-pt 7] [--json report.json]
退出码: 0 通过, 1 有 error, 2 用法/读取错误。
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET

PNG_SIG = b"\x89PNG\r\n\x1a\n"
SVG_NS = "{http://www.w3.org/2000/svg}"


def png_info(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(PNG_SIG):
        return {"valid": False, "reason": "bad_signature"}
    pos = 8
    info = {"valid": True, "chunks": []}
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        info["chunks"].append(ctype.decode("latin1"))
        if ctype == b"IHDR" and len(chunk) >= 8:
            w, h = struct.unpack(">II", chunk[:8])
            info["width_px"], info["height_px"] = w, h
        elif ctype == b"pHYs" and len(chunk) >= 9:
            ppu_x, ppu_y, unit = struct.unpack(">IIB", chunk[:9])
            info["ppu_x"], info["ppu_y"], info["unit"] = ppu_x, ppu_y, unit
            if unit == 1 and ppu_x:
                info["dpi"] = round(ppu_x * 0.0254, 2)
                info["dpi_y"] = round(ppu_y * 0.0254, 2)
        elif ctype == b"IEND":
            break
        pos += 12 + length
    return info


def _hex_to_rgb(value):
    v = value.strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", v):
        return None
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _luminance(rgb):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _svg_font_sizes(text):
    sizes = []
    for m in re.finditer(r"font-size\s*[:=]\s*[\"']?([0-9.]+)", text):
        try:
            sizes.append(float(m.group(1)))
        except ValueError:
            pass
    return sizes


def check_readability(png_path="", svg_path="", palette=None, font_pt=None, categories=None,
                      width_mm=None, second_encoding="", min_font_pt=7.0, min_dpi=300.0):
    errors, warnings, metrics = [], [], {}
    if png_path:
        info = png_info(png_path)
        metrics["png"] = info
        if not info.get("valid"):
            errors.append({"code": "png_invalid", "detail": info.get("reason")})
        else:
            if "width_px" in info:
                metrics["width_px"] = info["width_px"]
                metrics["height_px"] = info["height_px"]
            dpi = info.get("dpi")
            if dpi is None:
                errors.append({"code": "dpi_missing", "detail": "PNG 缺少 pHYs DPI 信息"})
            else:
                metrics["dpi"] = dpi
                if dpi < min_dpi:
                    errors.append({"code": "dpi_below_min", "detail": "dpi=%.1f < %.0f" % (dpi, min_dpi)})
                if "width_px" in info:
                    w_mm = round(info["width_px"] / dpi * 25.4, 1)
                    metrics["width_mm"] = w_mm
                    if width_mm is not None and abs(w_mm - width_mm) > 3.0:
                        errors.append({"code": "width_mm_mismatch",
                                       "detail": "实测 %.1f mm，期望 %.1f mm" % (w_mm, width_mm)})
    if svg_path:
        try:
            with open(svg_path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            root = ET.fromstring(text)
        except (OSError, ET.ParseError) as exc:
            errors.append({"code": "svg_unreadable", "detail": str(exc)})
            root, text = None, ""
        if root is not None:
            metrics["svg_viewbox"] = root.get("viewBox", "")
            if not root.get("viewBox"):
                errors.append({"code": "svg_viewbox_missing", "detail": "SVG 缺少 viewBox"})
            has_title = root.find(SVG_NS + "title") is not None or root.find("title") is not None
            has_desc = root.find(SVG_NS + "desc") is not None or root.find("desc") is not None
            if not has_title:
                errors.append({"code": "svg_title_missing", "detail": "SVG 缺少 <title> 可访问名称"})
            if not has_desc:
                warnings.append({"code": "svg_desc_missing", "detail": "SVG 缺少 <desc>"})
            sizes = _svg_font_sizes(text)
            metrics["svg_font_sizes"] = sorted(set(sizes))[:20]
            if sizes and min(sizes) < min_font_pt:
                errors.append({"code": "font_too_small",
                               "detail": "最小字号 %.1fpt < %.1fpt" % (min(sizes), min_font_pt)})
    if font_pt is not None and font_pt < min_font_pt:
        errors.append({"code": "font_too_small",
                       "detail": "声明字号 %.1fpt < %.1fpt" % (font_pt, min_font_pt)})
    if palette:
        colors = []
        for c in palette:
            rgb = _hex_to_rgb(c)
            if rgb is None:
                errors.append({"code": "palette_invalid", "detail": str(c)})
            else:
                colors.append((c, rgb))
        for i in range(len(colors)):
            for j in range(i + 1, len(colors)):
                d = _rgb_dist(colors[i][1], colors[j][1])
                if d < 45:
                    errors.append({"code": "color_conflict",
                                   "detail": "%s 与 %s 的 RGB 距离仅 %.1f" % (colors[i][0], colors[j][0], d)})
                dl = abs(_luminance(colors[i][1]) - _luminance(colors[j][1]))
                if dl < 0.08:
                    errors.append({"code": "grayscale_conflict",
                                   "detail": "%s 与 %s 灰度亮度差仅 %.3f（色盲/黑白打印难区分）"
                                             % (colors[i][0], colors[j][0], dl)})
        metrics["palette_size"] = len(colors)
    if categories is not None:
        metrics["categories"] = categories
        if categories > 8:
            warnings.append({"code": "too_many_categories",
                             "detail": "类别 %d > 8，建议合并小类或改用小多图/条形图" % categories})
        if categories >= 2 and palette and not second_encoding:
            warnings.append({"code": "no_second_encoding",
                             "detail": "仅用颜色编码 %d 个类别；建议加形状/线型/直接标注作为第二重编码" % categories})
    return {"ok": not errors, "errors": errors, "warnings": warnings, "metrics": metrics}


def main(argv=None):
    ap = argparse.ArgumentParser(description="图件可读性机检")
    ap.add_argument("--png", default="")
    ap.add_argument("--svg", default="")
    ap.add_argument("--palette", default="")
    ap.add_argument("--font-pt", type=float, default=None)
    ap.add_argument("--categories", type=int, default=None)
    ap.add_argument("--width-mm", type=float, default=None)
    ap.add_argument("--second-encoding", default="")
    ap.add_argument("--min-font-pt", type=float, default=7.0)
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    if not (a.png or a.svg or a.palette):
        print("error: provide at least one of --png/--svg/--palette", file=sys.stderr)
        return 2
    palette = [x.strip() for x in a.palette.split(",") if x.strip()] if a.palette else None
    rep = check_readability(a.png, a.svg, palette, a.font_pt, a.categories,
                            a.width_mm, a.second_encoding, a.min_font_pt)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
    else:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
