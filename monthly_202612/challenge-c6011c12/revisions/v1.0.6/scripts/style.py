"""style — 解析风格配置、把风格应用到 SVG、导出可复用 profile 与素材映射。

关键约束：本模块只改"外观属性"（fill / stroke / stroke-width / rx / font-family /
font-size），绝不改几何坐标与文字内容。这样"原有科学内容不变"是可机检的事实，
而不是口头承诺。
"""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Dict, List, Optional, Tuple

import xml.etree.ElementTree as ET

import resultkit as rk
import svgcore as S
from spec import SpecError

STYLE_ATTRS = {
    "fill", "stroke", "stroke-width", "stroke-linejoin", "stroke-linecap", "opacity",
    "fill-opacity", "stroke-opacity", "font-family", "font-size", "font-weight",
    "font-style", "text-anchor", "style", "rx", "ry", "data-role", "class",
}
GEOM_ATTRS = {"x", "y", "width", "height", "cx", "cy", "r", "x1", "y1", "x2", "y2",
              "points", "d", "x", "dx", "dy", "transform"}
TEXT_ROLES = ("title", "label", "annotation", "caption", "heading")


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def resolve_profile(spec: Dict[str, Any], font_report: Optional[dict] = None) -> Dict[str, Any]:
    style = spec["style"]
    palette = dict(style["palette"])
    if not palette:
        raise SpecError("palette_missing", "调色板为空")

    missing = [role for role in spec["required_objects"] if role not in palette]
    if missing:
        raise SpecError(
            "palette_incomplete",
            "以下必需对象没有对应的配色定义: %s（已有: %s）" % (", ".join(missing), ", ".join(sorted(palette))),
        )

    tokens: Dict[str, Any] = {}
    for role, color in sorted(palette.items()):
        tokens["color.%s" % role] = color.upper()
    tokens["font.family"] = style["font_family"]
    for role, size in sorted(style["font_sizes"].items()):
        tokens["font.size.%s" % role] = size
    tokens["stroke.width"] = style["stroke_width"]
    tokens["canvas.background"] = style["background"].upper()
    if style["corner_radius"] is not None:
        tokens["shape.corner_radius"] = style["corner_radius"]

    profile: Dict[str, Any] = {
        "schema": "series-style-profile/1",
        "tokens": tokens,
        "palette": palette,
        "font_family": style["font_family"],
        "font_sizes": style["font_sizes"],
        "stroke_width": style["stroke_width"],
        "background": style["background"],
        "corner_radius": style["corner_radius"],
        "asset_bindings": spec["bindings"],
        "required_objects": spec["required_objects"],
        "renderer": {
            "font_latin": (font_report or {}).get("latin"),
            "font_cjk": (font_report or {}).get("cjk"),
            "rasterizer": "svgcore-subset/1",
        },
    }
    profile["profile_id"] = "sha256:" + rk.sha256_text(canonical_json(
        {k: v for k, v in profile.items() if k != "profile_id"}))
    return profile


def profile_from_file(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        profile = json.load(handle)
    for key in ("tokens", "palette", "font_family", "font_sizes", "stroke_width"):
        if key not in profile:
            raise SpecError("profile_invalid", "复用 profile 缺少字段: %s" % key)
    return profile


def spec_from_profile(spec: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    """用已确认的 profile 覆盖 case 里的样式（新增/替换图稿时沿用旧规则）。"""
    merged = copy.deepcopy(spec)
    merged["style"] = {
        "palette": dict(profile["palette"]),
        "font_family": profile["font_family"],
        "font_sizes": {str(k): float(v) for k, v in profile["font_sizes"].items()},
        "stroke_width": float(profile["stroke_width"]),
        "background": profile.get("background", "#FFFFFF"),
        "corner_radius": profile.get("corner_radius"),
    }
    if profile.get("asset_bindings"):
        merged["bindings"] = dict(profile["asset_bindings"])
    return merged


# --------------------------------------------------------------------------- #
# 角色推断
# --------------------------------------------------------------------------- #
def element_role(node: ET.Element, palette: Dict[str, str]) -> Optional[str]:
    for attr in ("data-role", "role"):
        value = node.get(attr)
        if value and value.strip().lower() in palette:
            return value.strip().lower()
    for attr in ("class", "data-object"):
        value = node.get(attr)
        if value:
            for token in re.split(r"[\s,;]+", value.strip()):
                token = token.lower()
                if token in palette:
                    return token
    node_id = node.get("id")
    if node_id:
        stem = re.sub(r"[-_]?\d+$", "", node_id.strip().lower())
        if stem in palette:
            return stem
        if node_id.strip().lower() in palette:
            return node_id.strip().lower()
    return None


def text_role(node: ET.Element, sizes: Dict[str, float]) -> str:
    for attr in ("data-role", "role"):
        value = (node.get(attr) or "").strip().lower()
        if value in TEXT_ROLES and value in sizes:
            return value
    size = S.float_attr(node, "font-size", 0.0)
    if size > 0 and sizes:
        # 取最接近的声明档位，避免把注释文字按标题放大
        best = min(sizes.items(), key=lambda kv: abs(kv[1] - size))
        if abs(best[1] - size) <= max(2.0, best[1] * 0.25):
            return best[0]
    return "label" if "label" in sizes else sorted(sizes)[0]


# --------------------------------------------------------------------------- #
# 应用风格
# --------------------------------------------------------------------------- #
def apply_style(tree: ET.ElementTree, profile: Dict[str, Any], fig_id: str) -> List[Dict[str, Any]]:
    palette = profile["palette"]
    sizes = profile["font_sizes"]
    changes: List[Dict[str, Any]] = []

    def record(node: ET.Element, attr: str, before: Optional[str], after: str) -> None:
        if before == after:
            return
        changes.append({
            "figure": fig_id,
            "element": S.local(node.tag),
            "element_id": node.get("id") or "",
            "role": element_role(node, palette) or (node.get("data-role") or ""),
            "attr": attr,
            "before": before,
            "after": after,
        })
        node.set(attr, after)

    for node in tree.getroot().iter():
        tag = S.local(node.tag)
        if tag in S.TEXT_TAGS:
            before_family = S.style_value(node, "font-family")
            record(node, "font-family", before_family, profile["font_family"])
            want_size = sizes[text_role(node, sizes)]
            before_size = S.style_value(node, "font-size")
            record(node, "font-size", before_size, S._num(want_size))
            if "text" in palette and S.parse_color(S.style_value(node, "fill")) is not None:
                record(node, "fill", S.style_value(node, "fill"), palette["text"].upper())
            continue
        if tag not in S.SHAPE_TAGS:
            continue
        role = element_role(node, palette)
        if role and tag != "line":
            has_fill = S.parse_color(S.style_value(node, "fill")) is not None
            if has_fill or tag in ("rect", "circle", "ellipse", "polygon", "path"):
                record(node, "fill", S.style_value(node, "fill"), palette[role].upper())
        if S.style_value(node, "stroke") not in (None, "none"):
            record(node, "stroke-width", S.style_value(node, "stroke-width"),
                   S._num(profile["stroke_width"]))
            stroke_role = "%s_stroke" % role if role else ""
            if stroke_role in palette:
                record(node, "stroke", S.style_value(node, "stroke"), palette[stroke_role].upper())
        elif role and tag == "line":
            record(node, "stroke", S.style_value(node, "stroke"), palette[role].upper())
        if role and profile.get("corner_radius") is not None and tag == "rect":
            record(node, "rx", node.get("rx"), S._num(profile["corner_radius"]))
            record(node, "ry", node.get("ry"), S._num(profile["corner_radius"]))
    return changes


# --------------------------------------------------------------------------- #
# 内容指纹
# --------------------------------------------------------------------------- #
def text_signature(tree: ET.ElementTree) -> List[str]:
    return sorted(S.node_text(node) for node in S.collect_texts(tree.getroot()))


def geometry_signature(tree: ET.ElementTree) -> List[Tuple[str, Tuple[Tuple[str, str], ...]]]:
    signature = []
    def visit(node, path):
        tag = S.local(node.tag)
        keys = GEOM_ATTRS | {"viewBox", "rotate", "clip-path", "marker-start", "marker-end", "preserveAspectRatio"}
        if tag == "ellipse":
            keys = keys | {"rx", "ry"}
        if tag in S.SHAPE_TAGS | S.TEXT_TAGS | {"g", "svg", "tspan", "use"}:
            attrs = tuple(sorted((k, v.strip()) for k,v in node.attrib.items()
                                 if k in keys or S.local(k) == "href"))
            if tag in {"text", "tspan"}:
                attrs += (("label", "".join(node.itertext()).strip()),)
            signature.append((path + tag, attrs))
        for idx, child in enumerate(node):
            visit(child, path + tag + "/" + str(idx) + "/")
    visit(tree.getroot(), "")
    return signature


def element_counts(tree: ET.ElementTree) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for node in tree.getroot().iter():
        tag = S.local(node.tag)
        if tag in S.SHAPE_TAGS or tag in S.TEXT_TAGS:
            counts[tag] = counts.get(tag, 0) + 1
    return counts


# --------------------------------------------------------------------------- #
# 素材映射
# --------------------------------------------------------------------------- #
PRIMITIVE_ATTRS = ("fill", "stroke", "stroke-width", "r", "rx", "ry", "width", "height")


def build_asset_map(spec: Dict[str, Any], profile: Dict[str, Any],
                    outputs: Dict[str, ET.ElementTree]) -> Dict[str, Any]:
    palette = profile["palette"]
    bindings = dict(spec["bindings"])
    assets = {item["id"]: item for item in spec["assets"]}
    entries = []
    for role in spec["required_objects"]:
        asset_id = bindings.get(role)
        asset = assets.get(asset_id) if asset_id else None
        used_in, primitive = [], None
        for fig_id, tree in outputs.items():
            for node in tree.getroot().iter():
                if S.local(node.tag) in S.SHAPE_TAGS and element_role(node, palette) == role:
                    used_in.append(fig_id)
                    if primitive is None:
                        primitive = {
                            "element": S.local(node.tag),
                            "attrs": {k: node.get(k) for k in PRIMITIVE_ATTRS if node.get(k) is not None},
                        }
                    break
        entries.append({
            "role": role,
            "asset_id": asset_id,
            "asset_kind": (asset or {}).get("kind", "glyph"),
            "asset_declared": bool(asset),
            "fill": palette.get(role),
            "primitive": primitive,
            "used_in": sorted(set(used_in)),
            "reuse_hint": "新图沿用该 role 时，使用同一 primitive 与 color.%s token" % role,
        })
    return {
        "schema": "series-asset-map/1",
        "profile_id": profile["profile_id"],
        "entries": entries,
        "unbound_roles": [e["role"] for e in entries if not e["asset_id"]],
        "unknown_assets": [e["asset_id"] for e in entries
                           if e["asset_id"] and not e["asset_declared"]],
        "figures": [{"id": f["id"], "path": f["path"], "role": f["role"]} for f in spec["figures"]],
    }


def validate_bindings(spec: Dict[str, Any]) -> None:
    asset_ids = {item["id"] for item in spec["assets"]}
    if not spec["bindings"]:
        return
    unknown = {role: aid for role, aid in spec["bindings"].items() if aid not in asset_ids}
    if unknown:
        raise SpecError(
            "binding_unknown_asset",
            "素材绑定引用了未声明的素材: %s（已声明: %s）" % (
                json.dumps(unknown, ensure_ascii=False),
                ", ".join(sorted(asset_ids)) or "无"),
        )
