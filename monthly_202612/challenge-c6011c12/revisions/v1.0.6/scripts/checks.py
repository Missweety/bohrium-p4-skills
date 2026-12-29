"""checks — 把题面的评分维度落成可复跑的机检项。

main.py 与 eval/metrics.py 共用这里的实现：入口跑完先自检，评测脚本再从产物
重新算一遍，两边一致才说明"检查"不是自说自话。所有证据都来自产物文件本身
（SVG 属性 / PNG 像素），不读 result.json 的自述。
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from PIL import Image, ImageStat

import style as stylemod
import svgcore as S


def _load(path: str):
    if not os.path.isfile(path):
        return None
    try:
        return S.load(path)
    except Exception:
        return None


def _gray_like(color) -> bool:
    if color is None:
        return False
    return max(color) - min(color) <= 8


def _color_set(tree) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for node in tree.getroot().iter():
        tag = S.local(node.tag)
        if tag not in S.SHAPE_TAGS and tag not in S.TEXT_TAGS:
            continue
        for attr in ("fill", "stroke"):
            raw = S.style_value(node, attr)
            color = S.parse_color(raw)
            if color is None:
                continue
            key = S.hex_color(color)
            entry = "%s[%s%s]" % (tag, node.get("id") or "", (":" + attr))
            found.setdefault(key, []).append(entry)
    return found


def run_checks(spec: Dict[str, Any], profile: Dict[str, Any], outdir: str,
               strict_color: bool = False) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    palette_values = {S.hex_color(S.parse_color(c)) for c in profile["palette"].values()
                      if S.parse_color(c)}
    background = S.hex_color(S.parse_color(profile["background"]) or (255, 255, 255))
    allowed = set(palette_values) | {background}

    out_trees: Dict[str, Any] = {}
    in_trees: Dict[str, Any] = {}
    missing: List[str] = []
    for fig in spec["figures"]:
        out_tree = _load(specmod_out(spec, outdir, fig["id"]))
        if out_tree is None:
            missing.append(fig["id"])
        else:
            out_trees[fig["id"]] = out_tree
        in_tree = _load(fig["path"])
        if in_tree is not None:
            in_trees[fig["id"]] = in_tree

    # 1. 指定对象是否都出现在图稿中 ------------------------------------- #
    role_map: Dict[str, List[str]] = {role: [] for role in spec["required_objects"]}
    for fig_id, tree in out_trees.items():
        for node in tree.getroot().iter():
            if S.local(node.tag) not in S.SHAPE_TAGS:
                continue
            role = stylemod.element_role(node, profile["palette"])
            if role in role_map and fig_id not in role_map[role]:
                role_map[role].append(fig_id)
    missing_roles = [role for role, figs in role_map.items() if not figs]
    results.append({
        "id": "objects_present",
        "name": "case 指定的对象都已在图稿中落实",
        "dimension": "specified_objects",
        "pass": not missing_roles and not missing,
        "evidence": {
            "required": list(role_map),
            "found_in_figures": {k: sorted(v) for k, v in role_map.items()},
            "missing_roles": missing_roles,
            "figures_not_written": missing,
        },
    })

    # 2. 素材绑定是否落实 ------------------------------------------------ #
    entries = []
    if profile.get("asset_bindings") or spec["assets"]:
        for role in spec["required_objects"]:
            asset_id = spec["bindings"].get(role)
            declared = {item["id"] for item in spec["assets"]}
            entries.append({
                "role": role,
                "asset_id": asset_id,
                "asset_declared": bool(asset_id) and asset_id in declared,
                "applied": bool(role_map.get(role)),
            })
        bad = [e for e in entries if not e["asset_id"] or not e["asset_declared"] or not e["applied"]]
        results.append({
            "id": "asset_binding_applied",
            "name": "对象与可用素材的对应关系已落实到位",
            "dimension": "specified_objects",
            "pass": not bad,
            "evidence": {"applicable": True, "entries": entries,
                         "unresolved": [e["role"] for e in bad]},
        })
    else:
        results.append({
            "id": "asset_binding_applied",
            "name": "对象与可用素材的对应关系已落实到位",
            "dimension": "specified_objects",
            "pass": True,
            "evidence": {"applicable": False,
                         "reason": "case 未声明素材库/绑定关系，本项不适用"},
        })

    # 3. 配色统一 -------------------------------------------------------- #
    extra: Dict[str, Any] = {}
    gray_allowed: Dict[str, Any] = {}
    for fig_id, tree in out_trees.items():
        for color, where in _color_set(tree).items():
            if color in allowed:
                continue
            if not strict_color and _gray_like(S.parse_color(color) or (0, 0, 0)):
                gray_allowed.setdefault(color, []).extend("%s:%s" % (fig_id, w) for w in where[:3])
                continue
            extra.setdefault(color, []).extend("%s:%s" % (fig_id, w) for w in where[:3])
    results.append({
        "id": "palette_consistency",
        "name": "系列图配色统一（无调色板外颜色）",
        "dimension": "style_unity",
        "pass": not extra and bool(out_trees),
        "evidence": {
            "palette": sorted(palette_values),
            "background": background,
            "extra_colors": extra,
            "neutral_gray_tolerated": gray_allowed,
            "strict_color": strict_color,
        },
    })

    # 4. 字体统一 -------------------------------------------------------- #
    allowed_sizes = sorted({float(v) for v in profile["font_sizes"].values()})
    family = str(profile["font_family"]).strip().lower()
    font_offenders: List[Dict[str, Any]] = []
    size_offenders: List[Dict[str, Any]] = []
    text_total = 0
    for fig_id, tree in out_trees.items():
        for node in S.collect_texts(tree.getroot()):
            text_total += 1
            got_family = (S.style_value(node, "font-family") or "").strip().lower()
            if family not in got_family:
                font_offenders.append({"figure": fig_id, "text": S.node_text(node)[:24],
                                       "font-family": got_family or None})
            size = S.float_attr(node, "font-size", 0.0)
            if not any(abs(size - allowed) <= 0.5 for allowed in allowed_sizes):
                size_offenders.append({"figure": fig_id, "text": S.node_text(node)[:24],
                                       "font-size": size})
    results.append({
        "id": "font_consistency",
        "name": "系列图字体与字号统一",
        "dimension": "style_unity",
        "pass": text_total > 0 and not font_offenders and not size_offenders,
        "evidence": {"family": profile["font_family"], "allowed_sizes": allowed_sizes,
                     "text_elements": text_total, "family_offenders": font_offenders[:10],
                     "size_offenders": size_offenders[:10]},
    })

    # 5. 线宽统一 -------------------------------------------------------- #
    stroke_offenders: List[Dict[str, Any]] = []
    want_width = float(profile["stroke_width"])
    for fig_id, tree in out_trees.items():
        for node in S.collect_shapes(tree.getroot()):
            if S.parse_color(S.style_value(node, "stroke")) is None:
                continue
            width = S.float_attr(node, "stroke-width", 1.0)
            if abs(width - want_width) > 0.05:
                stroke_offenders.append({"figure": fig_id, "element": S.local(node.tag),
                                         "stroke-width": width})
    results.append({
        "id": "stroke_consistency",
        "name": "同系列图线宽统一",
        "dimension": "style_unity",
        "pass": not stroke_offenders,
        "evidence": {"expected": want_width, "offenders": stroke_offenders[:10]},
    })

    # 6. 内容保真 -------------------------------------------------------- #
    content_detail: Dict[str, Any] = {}
    content_ok = bool(in_trees) and set(in_trees) == set(out_trees)
    for fig_id, out_tree in out_trees.items():
        in_tree = in_trees.get(fig_id)
        if in_tree is None:
            content_ok = False
            content_detail[fig_id] = {"comparable": False, "reason": "源图稿无法解析，跳过比对"}
            continue
        before_text = stylemod.text_signature(in_tree)
        after_text = stylemod.text_signature(out_tree)
        before_geom = stylemod.geometry_signature(in_tree)
        after_geom = stylemod.geometry_signature(out_tree)
        before_counts = stylemod.element_counts(in_tree)
        after_counts = stylemod.element_counts(out_tree)
        counts_equal = before_counts == after_counts
        same = before_text == after_text and before_geom == after_geom and counts_equal
        content_ok = content_ok and same
        lost = [t for t in before_text if t not in after_text]
        content_detail[fig_id] = {
            "text_equal": before_text == after_text,
            "geometry_equal": before_geom == after_geom,
            "counts_equal": counts_equal,
            "counts_before": before_counts,
            "counts_after": after_counts,
            "lost_text_sample": lost[:5],
        }
    results.append({
        "id": "content_preserved",
        "name": "原有科学内容（文字与几何）完整保留",
        "dimension": "content_fidelity",
        "pass": content_ok and bool(out_trees),
        "evidence": content_detail,
    })

    # 7. 画布与预览图 ---------------------------------------------------- #
    canvas_detail: Dict[str, Any] = {}
    canvas_ok = bool(out_trees)
    for fig_id, out_tree in out_trees.items():
        in_tree = in_trees.get(fig_id)
        out_size = S._canvas_size(out_tree.getroot())
        in_size = S._canvas_size(in_tree.getroot()) if in_tree is not None else out_size
        png_path = specmod_png(spec, outdir, fig_id)
        png_ok, png_size, png_std = False, None, 0.0
        if os.path.isfile(png_path):
            try:
                with Image.open(png_path) as image:
                    png_size = image.size
                    png_std = round(float(ImageStat.Stat(image.convert("L")).stddev[0]), 3)
                png_ok = png_size == (int(round(out_size[0])), int(round(out_size[1]))) and png_std > 1.0
            except Exception as exc:  # PNG 损坏
                png_ok = False
                canvas_detail.setdefault(fig_id, {})["png_error"] = str(exc)
        same_canvas = (abs(out_size[0] - in_size[0]) < 0.5 and abs(out_size[1] - in_size[1]) < 0.5)
        canvas_detail[fig_id] = {
            "svg_size": [round(out_size[0], 2), round(out_size[1], 2)],
            "input_size": [round(in_size[0], 2), round(in_size[1], 2)],
            "canvas_unchanged": same_canvas,
            "png": {"exists": os.path.isfile(png_path), "size": png_size,
                    "stddev": png_std, "ok": png_ok},
        }
        canvas_ok = canvas_ok and same_canvas and png_ok
    results.append({
        "id": "canvas_and_preview",
        "name": "画布尺寸不变且 PNG 预览可用",
        "dimension": "delivery",
        "pass": canvas_ok,
        "evidence": canvas_detail,
    })

    # 8. 配置可复用 ------------------------------------------------------ #
    reuse_ok = False
    reuse_detail: Dict[str, Any] = {}
    profile_path = os.path.join(outdir, "style_profile.json")
    if os.path.isfile(profile_path):
        try:
            import json
            with open(profile_path, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            tokens = saved.get("tokens") or {}
            missing_tokens = []
            for role in profile["palette"]:
                if "color.%s" % role not in tokens:
                    missing_tokens.append("color.%s" % role)
            for key in ("font.family", "stroke.width"):
                if key not in tokens:
                    missing_tokens.append(key)
            round_trip = saved.get("profile_id") == profile["profile_id"]
            reuse_ok = not missing_tokens and round_trip
            reuse_detail = {"profile_id": saved.get("profile_id"),
                            "recomputed_profile_id": profile["profile_id"],
                            "round_trip": round_trip,
                            "missing_tokens": missing_tokens,
                            "token_count": len(tokens)}
        except Exception as exc:
            reuse_detail = {"error": str(exc)}
    else:
        reuse_detail = {"error": "style_profile.json 未生成"}
    results.append({
        "id": "profile_reusable",
        "name": "样式配置可被后续图稿直接复用",
        "dimension": "delivery",
        "pass": reuse_ok,
        "evidence": reuse_detail,
    })

    # 9. 文字不越界 ------------------------------------------------------ #
    overflow: List[Dict[str, Any]] = []
    for fig_id, tree in out_trees.items():
        width, height = S._canvas_size(tree.getroot())
        for node in S.collect_texts(tree.getroot()):
            content = S.node_text(node)
            if not content:
                continue
            size = S.float_attr(node, "font-size", 12.0)
            bold = (node.get("font-weight") or "") in ("bold", "700")
            text_w = S.text_width(content, size, bold)
            x = S.float_attr(node, "x", 0.0)
            anchor = (S.style_value(node, "text-anchor") or "start").lower()
            x0 = x - text_w / 2 if anchor == "middle" else (x - text_w if anchor == "end" else x)
            x1 = x0 + text_w
            y = S.float_attr(node, "y", 0.0)
            if x0 < -1 or x1 > width + 1 or y < -1 or y > height + 1:
                overflow.append({"figure": fig_id, "text": content[:24],
                                 "x_range": [round(x0, 1), round(x1, 1)],
                                 "canvas_width": round(width, 1)})
    results.append({
        "id": "text_within_canvas",
        "name": "统一字号后文字未越出画布",
        "dimension": "style_unity",
        "pass": not overflow,
        "evidence": {"offenders": overflow[:10], "count": len(overflow)},
    })

    # 10. 必须保留的文字 ------------------------------------------------ #
    if spec["keep_text"]:
        kept_missing: List[str] = []
        corpus = []
        for tree in out_trees.values():
            corpus.extend(S.node_text(node) for node in S.collect_texts(tree.getroot()))
        joined = "\n".join(corpus)
        for phrase in spec["keep_text"]:
            if phrase not in joined:
                kept_missing.append(phrase)
        results.append({
            "id": "keep_text_preserved",
            "name": "case 要求保留的文字逐字保留",
            "dimension": "content_fidelity",
            "pass": not kept_missing,
            "evidence": {"applicable": True, "required": spec["keep_text"],
                         "missing": kept_missing},
        })
    else:
        results.append({
            "id": "keep_text_preserved",
            "name": "case 要求保留的文字逐字保留",
            "dimension": "content_fidelity",
            "pass": True,
            "evidence": {"applicable": False, "reason": "case 未声明保留文本"},
        })
    return results


# 路径助手（避免与 spec 模块名冲突，这里做薄封装）
def specmod_out(spec: Dict[str, Any], outdir: str, fig_id: str) -> str:
    import spec as specmod
    return specmod.out_paths(outdir, fig_id)["svg"]


def specmod_png(spec: Dict[str, Any], outdir: str, fig_id: str) -> str:
    import spec as specmod
    return specmod.out_paths(outdir, fig_id)["png"]
