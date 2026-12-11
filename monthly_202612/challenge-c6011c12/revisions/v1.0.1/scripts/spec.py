"""spec — 读取并归一化 case.json，字段别名宽容但缺关键字段立即报错码。

平台给的 case.json 字段命名未必与本文档一致，因此这里做别名解析：
只要命中任一别名就接受；全都缺失 -> 抛 SpecError，由 main 转成
status=blocked + reason.code，绝不"猜一个默认值然后假装成功"。
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

NEUTRAL_ROLES = ("text", "label", "stroke", "background", "bg", "border", "axis", "grid")


class SpecError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def first(mapping: Any, keys, default=None):
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        if key in mapping and mapping[key] not in (None, "", [], {}):
            return mapping[key]
    return default


def load_case(target: str):
    """target 可以是 case.json 路径，也可以是包含 case.json 的目录。"""
    path = target
    if os.path.isdir(target):
        for name in ("case.json", "task.json", "input.json", "meta.json"):
            candidate = os.path.join(target, name)
            if os.path.isfile(candidate):
                path = candidate
                break
        else:
            raise SpecError("case_file_missing",
                            "目录 %s 下找不到 case.json / task.json / input.json" % target)
    if not os.path.isfile(path):
        raise SpecError("case_file_missing", "找不到输入用例文件: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise SpecError("case_json_invalid", "%s 不是合法 JSON: %s" % (path, exc))
    if not isinstance(raw, dict):
        raise SpecError("case_json_invalid", "case.json 顶层必须是对象")
    base = os.path.dirname(os.path.abspath(path))
    return normalize(raw, base), path, base


def _resolve(base: str, value: str) -> str:
    if os.path.isabs(value):
        return value
    return os.path.normpath(os.path.join(base, value))


def _as_figures(raw: Any, base: str) -> List[Dict[str, str]]:
    if isinstance(raw, dict):
        raw = [{"id": key, "file": value} for key, value in raw.items()]
    if not isinstance(raw, list) or not raw:
        raise SpecError("figures_missing",
                        "case.json 没有给出图稿列表（figures / images / series）")
    figures: List[Dict[str, str]] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            item = {"file": item}
        if not isinstance(item, dict):
            raise SpecError("figures_invalid", "第 %d 个图稿条目不是对象: %r" % (index, item))
        file_value = first(item, ["file", "path", "src", "svg", "image", "filename"])
        if not file_value:
            raise SpecError("figures_invalid", "第 %d 个图稿条目缺少 file/path 字段" % index)
        fig_id = str(first(item, ["id", "figure_id", "name"], "fig%d" % (index + 1)))
        figures.append({
            "id": fig_id,
            "path": _resolve(base, str(file_value)),
            "role": str(first(item, ["role", "status", "kind"], "series_member")),
            "note": str(first(item, ["note", "description", "caption"], "")),
        })
    ids = [f["id"] for f in figures]
    if len(set(ids)) != len(ids):
        raise SpecError("figures_duplicate_id", "图稿 id 重复: %s" % ids)
    return figures


def _as_palette(raw: Any) -> Dict[str, str]:
    palette: Dict[str, str] = {}
    if isinstance(raw, dict):
        for role, color in raw.items():
            if isinstance(color, dict):
                value = first(color, ["color", "hex", "value", "fill"])
            else:
                value = color
            if value:
                palette[str(role).strip().lower()] = str(value).strip()
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                role = first(item, ["role", "name", "object", "id"])
                color = first(item, ["color", "hex", "value", "fill"])
                if role and color:
                    palette[str(role).strip().lower()] = str(color).strip()
            elif isinstance(item, str) and ":" in item:
                role, color = item.split(":", 1)
                palette[role.strip().lower()] = color.strip()
    return palette


def _as_fonts(style: Dict[str, Any]) -> Dict[str, Any]:
    raw = first(style, ["fonts", "font", "typography"], {})
    family = None
    sizes: Dict[str, float] = {}
    if isinstance(raw, str):
        family = raw
    elif isinstance(raw, dict):
        family = first(raw, ["family", "latin", "latin_family", "font_family", "name"])
        size_block = first(raw, ["sizes", "font_sizes", "size", "scale"], {})
        if isinstance(size_block, (int, float)):
            sizes = {"label": float(size_block)}
        elif isinstance(size_block, dict):
            sizes = {str(k).lower(): float(v) for k, v in size_block.items()
                     if isinstance(v, (int, float))}
    size_block = first(style, ["font_sizes", "sizes", "font_size"], None)
    if isinstance(size_block, dict):
        sizes.update({str(k).lower(): float(v) for k, v in size_block.items()
                      if isinstance(v, (int, float))})
    elif isinstance(size_block, (int, float)) and not sizes:
        sizes = {"label": float(size_block)}
    defaults = {"title": 18.0, "label": 13.0, "annotation": 11.0}
    for role in list(sizes):
        defaults[role] = sizes[role]
    if "label" not in defaults:
        defaults["label"] = 13.0
    return {"family": str(family).strip() if family else "Arial",
            "sizes": defaults,
            "declared_family": bool(family)}


def normalize(raw: Dict[str, Any], base: str) -> Dict[str, Any]:
    case_id = first(raw, ["case_id", "id", "task_id", "caseId"])
    style_raw = first(raw, ["style", "style_spec", "design_system", "theme", "visual_style"], {})
    if not isinstance(style_raw, dict):
        style_raw = {}
    palette = _as_palette(first(style_raw, ["palette", "colors", "color_map", "colours"], None)
                          or first(raw, ["palette", "colors"], None))
    if not palette:
        raise SpecError("palette_missing",
                        "样式配置里没有调色板（style.palette / style.colors），无法统一配色")
    fonts = _as_fonts(style_raw)
    stroke_width = first(style_raw, ["stroke_width", "strokeWidth", "line_width", "stroke"], None)
    try:
        stroke_width = float(stroke_width) if stroke_width is not None else 2.0
    except (TypeError, ValueError):
        raise SpecError("style_invalid", "stroke_width 不是数字: %r" % (stroke_width,))
    corner = first(style_raw, ["corner_radius", "radius", "rx"], None)
    try:
        corner = float(corner) if corner is not None else None
    except (TypeError, ValueError):
        corner = None

    assets_raw = first(raw, ["assets", "materials", "asset_library", "icons"], [])
    assets: List[Dict[str, str]] = []
    if isinstance(assets_raw, dict):
        assets_raw = [dict({"id": key}, **(value if isinstance(value, dict) else {"kind": value}))
                      for key, value in assets_raw.items()]
    if isinstance(assets_raw, list):
        for item in assets_raw:
            if isinstance(item, str):
                assets.append({"id": item, "role": item, "kind": "glyph"})
            elif isinstance(item, dict):
                asset_id = first(item, ["id", "asset_id", "name"])
                if not asset_id:
                    continue
                assets.append({
                    "id": str(asset_id),
                    "role": str(first(item, ["role", "object", "target"], asset_id)).lower(),
                    "kind": str(first(item, ["kind", "type", "shape"], "glyph")),
                })

    bindings_raw = first(raw, ["asset_bindings", "bindings", "object_assets", "asset_map",
                               "object_to_asset"], {})
    bindings: Dict[str, str] = {}
    if isinstance(bindings_raw, dict):
        for role, value in bindings_raw.items():
            if isinstance(value, dict):
                value = first(value, ["asset_id", "id", "asset", "name"])
            if value:
                bindings[str(role).strip().lower()] = str(value)
    elif isinstance(bindings_raw, list):
        for item in bindings_raw:
            if isinstance(item, dict):
                role = first(item, ["role", "object", "target"])
                asset_id = first(item, ["asset_id", "id", "asset"])
                if role and asset_id:
                    bindings[str(role).strip().lower()] = str(asset_id)

    required = first(raw, ["required_objects", "objects", "object_roles", "required_roles"], None)
    if isinstance(required, dict):
        required = list(required.keys())
    if isinstance(required, list) and required:
        required_roles = [str(r).strip().lower() for r in required if str(r).strip()]
    else:
        required_roles = sorted(
            role for role in palette
            if role not in NEUTRAL_ROLES and not role.endswith(("_stroke", "_fill"))
        )

    keep_text = first(raw, ["keep_text", "protected_text", "preserve_text", "must_keep_text"], [])
    if isinstance(keep_text, str):
        keep_text = [keep_text]
    if not isinstance(keep_text, list):
        keep_text = []

    canvas = first(raw, ["canvas", "size", "canvas_size"], {}) or {}
    canvas_w = first(canvas, ["width", "w"], None) or first(raw, ["width", "canvas_width"], None)
    canvas_h = first(canvas, ["height", "h"], None) or first(raw, ["height", "canvas_height"], None)

    return {
        "case_id": str(case_id) if case_id else None,
        "base_dir": base,
        "figures": _as_figures(first(raw, ["figures", "images", "series", "figure_files"], None), base),
        "style": {
            "palette": palette,
            "font_family": fonts["family"],
            "font_sizes": fonts["sizes"],
            "stroke_width": stroke_width,
            "background": str(first(style_raw, ["background", "bg", "canvas_color"], "#FFFFFF")),
            "corner_radius": corner,
        },
        "assets": assets,
        "bindings": bindings,
        "required_objects": required_roles,
        "keep_text": [str(t) for t in keep_text if str(t).strip()],
        "canvas": {"width": float(canvas_w) if canvas_w else None,
                   "height": float(canvas_h) if canvas_h else None},
    }


def out_paths(outdir: str, fig_id: str) -> Dict[str, str]:
    return {
        "svg": os.path.join(outdir, "figures", "%s.svg" % fig_id),
        "png": os.path.join(outdir, "previews", "%s.png" % fig_id),
    }
