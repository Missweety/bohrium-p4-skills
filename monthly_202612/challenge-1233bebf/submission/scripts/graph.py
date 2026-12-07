"""graph — 关系图用例解析、分层布局、正交连线与 SVG 生成。

输入是"节点清单 + 正确的关系清单 + 目标版面"，输出是按目标版面重排、
箭头端点与方向都与关系清单一致的图。关系清单是唯一事实来源：
本模块不推断任何新的科学结论，也不删除节点/标签来腾空间。
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

import xml.etree.ElementTree as ET

import svgcore as S


class GraphError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# 用例解析
# --------------------------------------------------------------------------- #
def first(mapping: Any, keys, default=None):
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        if key in mapping and mapping[key] not in (None, "", [], {}):
            return mapping[key]
    return default


def _resolve(base: str, value: str) -> str:
    return value if os.path.isabs(value) else os.path.normpath(os.path.join(base, value))


def load_case(target: str):
    path = target
    if os.path.isdir(target):
        for name in ("case.json", "task.json", "input.json"):
            candidate = os.path.join(target, name)
            if os.path.isfile(candidate):
                path = candidate
                break
        else:
            raise GraphError("case_file_missing", "目录 %s 下找不到 case.json" % target)
    if not os.path.isfile(path):
        raise GraphError("case_file_missing", "找不到输入用例: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise GraphError("case_json_invalid", "%s 不是合法 JSON: %s" % (path, exc))
    base = os.path.dirname(os.path.abspath(path))
    return normalize(raw, base), path, base


def normalize(raw: Dict[str, Any], base: str) -> Dict[str, Any]:
    nodes_raw = first(raw, ["nodes", "node_list", "objects", "boxes"], None)
    if not nodes_raw:
        raise GraphError("nodes_missing", "case.json 没有给出节点清单（nodes）")
    nodes: List[Dict[str, Any]] = []
    if isinstance(nodes_raw, dict):
        nodes_raw = [dict({"id": key}, **(val if isinstance(val, dict) else {"label": val}))
                     for key, val in nodes_raw.items()]
    for index, item in enumerate(nodes_raw):
        if isinstance(item, str):
            item = {"id": item, "label": item}
        if not isinstance(item, dict):
            raise GraphError("nodes_invalid", "第 %d 个节点不是对象" % index)
        node_id = first(item, ["id", "node_id", "name", "key"])
        if not node_id:
            raise GraphError("nodes_invalid", "第 %d 个节点缺少 id" % index)
        nodes.append({
            "id": str(node_id),
            "label": str(first(item, ["label", "text", "caption", "title"], node_id)),
            "group": str(first(item, ["group", "cluster", "kind"], "")),
            "box": first(item, ["box", "bbox", "rect"], None),
        })
    ids = [node["id"] for node in nodes]
    dup = sorted({node_id for node_id in ids if ids.count(node_id) > 1})
    if dup:
        raise GraphError("duplicate_node_id", "节点 id 重复: %s" % ", ".join(dup))

    relations_raw = None
    relation_keys = ("relations", "edges", "links", "connections")
    if isinstance(raw, dict):
        for key in relation_keys:
            if key in raw and raw[key] is not None:
                relations_raw = raw[key]
                break
    if relations_raw is None:
        raise GraphError("relations_missing", "case.json 没有给出关系清单（relations）")
    if not isinstance(relations_raw, list) or not relations_raw:
        raise GraphError("empty_relations", "关系清单为空，无法校验箭头；拒绝凭空补关系")
    known = set(ids)
    relations: List[Dict[str, Any]] = []
    for index, item in enumerate(relations_raw):
        if not isinstance(item, dict):
            raise GraphError("relations_invalid", "第 %d 条关系不是对象" % index)
        src = first(item, ["from", "source", "src", "tail", "start"])
        dst = first(item, ["to", "target", "dst", "head", "end"])
        if not src or not dst:
            raise GraphError("relations_invalid", "第 %d 条关系缺少 from/to: %r" % (index, item))
        src, dst = str(src), str(dst)
        unknown = [x for x in (src, dst) if x not in known]
        if unknown:
            raise GraphError("unknown_node_ref",
                             "第 %d 条关系引用了不存在的节点: %s（已知节点: %s）"
                             % (index, ", ".join(unknown), ", ".join(ids)))
        arrow = str(first(item, ["arrow", "arrowhead", "direction", "head"], "target")).lower()
        if arrow in ("forward", "to", "normal", "yes", "true"):
            arrow = "target"
        if arrow in ("none", "false", "no", "0"):
            arrow = "none"
        if arrow not in ("target", "both", "none"):
            raise GraphError("relations_invalid", "第 %d 条关系的 arrow 取值无法识别: %r" % (index, arrow))
        relations.append({
            "id": str(first(item, ["id", "relation_id", "edge_id"], "r%d" % (index + 1))),
            "from": src,
            "to": dst,
            "label": str(first(item, ["label", "text", "meaning", "caption"], "")),
            "arrow": arrow,
        })
    pair_seen: Dict[Tuple[str, str], str] = {}
    for item in relations:
        key = (item["from"], item["to"])
        if key in pair_seen:
            raise GraphError("duplicate_relation",
                             "同一对节点上重复声明了关系 %s→%s（%s 与 %s）"
                             % (item["from"], item["to"], pair_seen[key], item["id"]))
        pair_seen[key] = item["id"]
    ids_used = [item["id"] for item in relations]
    if len(set(ids_used)) != len(ids_used):
        raise GraphError("relations_invalid", "关系 id 重复: %s" % ", ".join(ids_used))

    layout_raw = first(raw, ["layout", "target_layout", "arrangement"], {}) or {}
    orientation = str(first(layout_raw, ["orientation", "direction", "flow"], "vertical")).lower()
    if orientation in ("tb", "top-down", "topdown", "portrait", "竖版", "vertical"):
        orientation, reverse = "vertical", False
    elif orientation in ("bt", "bottom-up", "bottomup", "reverse"):
        orientation, reverse = "vertical", True
    elif orientation in ("lr", "left-right", "leftright", "landscape", "横版", "horizontal"):
        orientation, reverse = "horizontal", False
    else:
        raise GraphError("layout_invalid", "无法识别的版面要求: %r" % orientation)

    node_size = first(layout_raw, ["node_size", "node", "box_size"], None) or [170, 64]
    if isinstance(node_size, dict):
        node_size = [first(node_size, ["width", "w"], 170), first(node_size, ["height", "h"], 64)]
    canvas = first(layout_raw, ["canvas", "size", "page"], None) or first(
        raw, ["canvas", "canvas_size"], None)
    if isinstance(canvas, dict):
        canvas = [first(canvas, ["width", "w"], None), first(canvas, ["height", "h"], None)]

    return {
        "case_id": str(first(raw, ["case_id", "id", "task_id"], "")) or None,
        "base_dir": base,
        "nodes": nodes,
        "relations": relations,
        "layout": {
            "orientation": orientation,
            "reverse": bool(reverse),
            "node_width": float(node_size[0] or 170),
            "node_height": float(node_size[1] or 64),
            "gap_node": float(first(layout_raw, ["gap_node", "node_gap", "h_gap"], 34)),
            "gap_layer": float(first(layout_raw, ["gap_layer", "layer_gap", "v_gap"], 78)),
            "margin": float(first(layout_raw, ["margin"], 40)),
            "label_size": float(first(layout_raw, ["label_size", "font_size"], 14)),
            "canvas": [float(canvas[0]) if canvas and canvas[0] else None,
                       float(canvas[1]) if canvas and canvas[1] else None],
            "background": str(first(layout_raw, ["background", "bg"], "#FFFFFF")),
            "node_fill": str(first(layout_raw, ["node_fill", "fill"], "#EAF2FA")),
            "node_stroke": str(first(layout_raw, ["node_stroke", "stroke"], "#2F6DB5")),
            "edge_color": str(first(layout_raw, ["edge_color", "line_color"], "#333333")),
        },
        "corrections": first(raw, ["corrections", "fixes", "changes"], []),
        "source": first(raw, ["source", "original", "input_figure"], None),
        "preserve": first(raw, ["preserve", "must_keep", "constraints"], {}) or {},
    }


# --------------------------------------------------------------------------- #
# 分层与排序
# --------------------------------------------------------------------------- #
def compute_layers(node_ids: List[str], relations: List[Dict[str, Any]]):
    adjacency: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    for rel in relations:
        adjacency[rel["from"]].append(rel["to"])

    # DFS 找回边（环），回边不参与分层，改用绕行路径
    state = {nid: 0 for nid in node_ids}
    back_edges: set = set()

    def dfs(start: str):
        stack = [(start, iter(adjacency[start]))]
        state[start] = 1
        while stack:
            node, iterator = stack[-1]
            advanced = False
            for nxt in iterator:
                if state[nxt] == 0:
                    state[nxt] = 1
                    stack.append((nxt, iter(adjacency[nxt])))
                    advanced = True
                    break
                if state[nxt] == 1:
                    back_edges.add((node, nxt))
            if not advanced:
                state[node] = 2
                stack.pop()

    for nid in node_ids:
        if state[nid] == 0:
            dfs(nid)

    forward = [rel for rel in relations if (rel["from"], rel["to"]) not in back_edges]
    indegree = {nid: 0 for nid in node_ids}
    for rel in forward:
        indegree[rel["to"]] += 1
    layer = {nid: 0 for nid in node_ids}
    queue = [nid for nid in node_ids if indegree[nid] == 0]
    order = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for rel in forward:
            if rel["from"] != node:
                continue
            layer[rel["to"]] = max(layer[rel["to"]], layer[node] + 1)
            indegree[rel["to"]] -= 1
            if indegree[rel["to"]] == 0:
                queue.append(rel["to"])
    return layer, back_edges, forward


def order_layers(node_ids, relations, layer):
    by_layer: Dict[int, List[str]] = {}
    for nid in node_ids:
        by_layer.setdefault(layer[nid], []).append(nid)
    predecessors: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    for rel in relations:
        predecessors[rel["to"]].append(rel["from"])
    for _ in range(2):
        for index in sorted(by_layer):
            if index == 0:
                continue
            position = {nid: pos for level in by_layer for pos, nid in enumerate(by_layer[level])}
            def barycenter(nid):
                preds = [p for p in predecessors[nid] if layer[p] < index]
                if not preds:
                    return position.get(nid, 0)
                return sum(position.get(p, 0) for p in preds) / float(len(preds))
            by_layer[index].sort(key=barycenter)
    return [by_layer[key] for key in sorted(by_layer)]


# --------------------------------------------------------------------------- #
# 布局
# --------------------------------------------------------------------------- #
def _node_lines(label: str, width: float, size: float) -> Tuple[List[str], bool]:
    return S.wrap_text(label, width - 18, size, max_lines=3)


def build(spec: Dict[str, Any]) -> Dict[str, Any]:
    layout_cfg = spec["layout"]
    node_ids = [node["id"] for node in spec["nodes"]]
    labels = {node["id"]: node["label"] for node in spec["nodes"]}
    base_w = layout_cfg["node_width"]
    base_h = layout_cfg["node_height"]
    label_size = layout_cfg["label_size"]

    max_lines = 1
    lines_by_node: Dict[str, List[str]] = {}
    chosen_size = label_size
    for size in [label_size, label_size - 1, label_size - 2, 10.0, 9.0]:
        lines_by_node = {}
        max_lines = 1
        truncated_any = False
        for nid in node_ids:
            lines, truncated = _node_lines(labels[nid], base_w, size)
            lines_by_node[nid] = lines
            max_lines = max(max_lines, len(lines))
            truncated_any = truncated_any or truncated
        chosen_size = size
        if not truncated_any:
            break
    else:
        raise GraphError(
            "label_overflow",
            "节点标签在 %0.fpx 宽度下即使压到 9px 也会溢出（>3 行），拒绝靠截断文字腾空间: %s"
            % (base_w, "、".join(labels[nid] for nid in node_ids if len(lines_by_node.get(nid, [])) >= 3)[:200]))

    line_height = chosen_size * 1.32
    node_h = max(base_h, max_lines * line_height + 22)
    node_w = base_w

    layer_of, back_edges, forward = compute_layers(node_ids, spec["relations"])
    layers = order_layers(node_ids, spec["relations"], layer_of)
    n_layers = len(layers)
    widest = max(len(group) for group in layers)

    gap_node = layout_cfg["gap_node"]
    gap_layer = layout_cfg["gap_layer"]
    margin = layout_cfg["margin"]
    axis_v = layout_cfg["orientation"] == "vertical"
    if not axis_v:
        # 横版时边标签夹在两层节点之间，层间距必须容得下最长的边标签
        label_w_max = max([S.text_width(rel["label"], max(9.0, label_size - 3))
                           for rel in spec["relations"] if rel["label"]] or [0.0])
        gap_layer = max(gap_layer, label_w_max + 26)

    along_step = (node_h + gap_layer) if axis_v else (node_w + gap_layer)
    cross_step = (node_w + gap_node) if axis_v else (node_h + gap_node)
    graph_along = (n_layers - 1) * along_step + (node_h if axis_v else node_w)
    graph_cross = (widest - 1) * cross_step + (node_w if axis_v else node_h)

    canvas_w, canvas_h = layout_cfg["canvas"]
    if axis_v:
        need_w = graph_cross + 2 * margin
        need_h = graph_along + 2 * margin
    else:
        need_w = graph_along + 2 * margin
        need_h = graph_cross + 2 * margin
    canvas_w = float(canvas_w or need_w)
    canvas_h = float(canvas_h or need_h)
    if canvas_w < need_w - 0.5 or canvas_h < need_h - 0.5:
        raise GraphError(
            "canvas_too_small",
            "给定画布 %.0fx%.0f 放不下 %d 层 × 最多 %d 个节点（至少需要 %.0fx%.0f）；"
            "拒绝压缩节点或删除标签来硬塞" % (canvas_w, canvas_h, n_layers, widest, need_w, need_h))

    boxes: Dict[str, Dict[str, Any]] = {}
    for level, group in enumerate(layers):
        count = len(group)
        group_cross = (count - 1) * cross_step + (node_w if axis_v else node_h)
        start_cross = (canvas_w if axis_v else canvas_h) / 2.0 - group_cross / 2.0
        if axis_v:
            along = margin + level * along_step
            if layout_cfg["reverse"]:
                along = canvas_h - margin - node_h - level * along_step
        else:
            along = margin + level * along_step
        for index, nid in enumerate(group):
            cross = start_cross + index * cross_step
            if axis_v:
                boxes[nid] = {"x": cross, "y": along, "w": node_w, "h": node_h, "layer": level}
            else:
                boxes[nid] = {"x": along, "y": cross, "w": node_w, "h": node_h, "layer": level}

    # 回边绕行用的外圈位置（夹紧在画布内，避免绕行线跑出画布）
    if axis_v:
        route_pos = min(max(box["x"] + box["w"] for box in boxes.values()) + 52, canvas_w - 16)
    else:
        route_pos = min(max(box["y"] + box["h"] for box in boxes.values()) + 52, canvas_h - 16)

    edges = []
    occupied_labels: List[Tuple[float, float, float, float]] = []
    for rel in spec["relations"]:
        src = boxes[rel["from"]]
        dst = boxes[rel["to"]]
        is_back = (rel["from"], rel["to"]) in back_edges or layer_of[rel["to"]] <= layer_of[rel["from"]]
        if rel["from"] == rel["to"]:
            points, tip_dir = _self_loop(src, axis_v)
        elif is_back:
            points, tip_dir = _back_route(src, dst, axis_v, route_pos)
        else:
            points = _forward_route(src, dst, axis_v)
            tip_dir = (points[-1][0] - points[-2][0], points[-1][1] - points[-2][1])
        tip = points[-1]
        length = math.hypot(tip_dir[0], tip_dir[1]) or 1.0
        unit = (tip_dir[0] / length, tip_dir[1] / length)
        arrow_base = (tip[0] - unit[0] * 11, tip[1] - unit[1] * 11)
        line_points = points[:-1] + [arrow_base]
        tail_arrow = None
        if rel["arrow"] == "both":
            tail_tip = points[0]
            tail_unit = ((points[1][0] - points[0][0]), (points[1][1] - points[0][1]))
            tail_len = math.hypot(tail_unit[0], tail_unit[1]) or 1.0
            tail_unit = (tail_unit[0] / tail_len, tail_unit[1] / tail_len)
            tail_base = (tail_tip[0] + tail_unit[0] * 11, tail_tip[1] + tail_unit[1] * 11)
            tail_arrow = [tail_tip,
                          (tail_base[0] - tail_unit[1] * 5.5, tail_base[1] + tail_unit[0] * 5.5),
                          (tail_base[0] + tail_unit[1] * 5.5, tail_base[1] - tail_unit[0] * 5.5)]
            line_points = [tail_base] + line_points[1:]
        labels = []
        if rel["label"]:
            labels = _place_edge_label(rel["label"], points, boxes, occupied_labels,
                                       max(9.0, layout_cfg["label_size"] - 3), canvas_w, canvas_h)
        edges.append({
            "id": rel["id"],
            "from": rel["from"],
            "to": rel["to"],
            "label": rel["label"],
            "arrow": rel["arrow"],
            "points": line_points,
            "arrow_points": [tip, (arrow_base[0] - unit[1] * 5.5, arrow_base[1] + unit[0] * 5.5),
                             (arrow_base[0] + unit[1] * 5.5, arrow_base[1] - unit[0] * 5.5)],
            "tail_arrow_points": tail_arrow,
            "label_placement": labels,
            "back_edge": is_back,
        })

    return {
        "canvas": (canvas_w, canvas_h),
        "boxes": boxes,
        "layers": layers,
        "edges": edges,
        "node_lines": lines_by_node,
        "label_size": chosen_size,
        "node_height": node_h,
        "axis": "vertical" if axis_v else "horizontal",
    }


def _forward_route(src, dst, axis_v) -> List[Tuple[float, float]]:
    if axis_v:
        exit_pt = (src["x"] + src["w"] / 2.0, src["y"] + src["h"])
        entry_pt = (dst["x"] + dst["w"] / 2.0, dst["y"])
        mid = (exit_pt[1] + entry_pt[1]) / 2.0
        return [exit_pt, (exit_pt[0], mid), (entry_pt[0], mid), entry_pt]
    exit_pt = (src["x"] + src["w"], src["y"] + src["h"] / 2.0)
    entry_pt = (dst["x"], dst["y"] + dst["h"] / 2.0)
    mid = (exit_pt[0] + entry_pt[0]) / 2.0
    return [exit_pt, (mid, exit_pt[1]), (mid, entry_pt[1]), entry_pt]


def _back_route(src, dst, axis_v, route_pos) -> Tuple[List[Tuple[float, float]], Tuple[float, float]]:
    if axis_v:
        start = (src["x"] + src["w"], src["y"] + src["h"] / 2.0)
        end = (dst["x"] + dst["w"], dst["y"] + dst["h"] / 2.0)
        points = [start, (route_pos, start[1]), (route_pos, end[1]), end]
        return points, (end[0] - (route_pos), 0.0)
    start = (src["x"] + src["w"] / 2.0, src["y"] + src["h"])
    end = (dst["x"] + dst["w"] / 2.0, dst["y"] + dst["h"])
    points = [start, (start[0], route_pos), (end[0], route_pos), end]
    return points, (0.0, -1.0)


def _self_loop(box, axis_v) -> Tuple[List[Tuple[float, float]], Tuple[float, float]]:
    if axis_v:
        cx = box["x"] + box["w"]
        cy = box["y"] + box["h"] / 2.0
        points = [(cx, cy - 16), (cx + 36, cy - 16), (cx + 36, cy + 16), (cx, cy + 16)]
        return points, (-1.0, 0.0)
    cx = box["x"] + box["w"] / 2.0
    cy = box["y"] + box["h"]
    points = [(cx - 16, cy), (cx - 16, cy + 34), (cx + 16, cy + 34), (cx + 16, cy)]
    return points, (0.0, -1.0)


def _path_midpoint(points) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """按路径弧长取中点，避免标签被贴到某一段线段的中间而压到节点。"""
    segments = [(points[i], points[i + 1]) for i in range(len(points) - 1)]
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segments]
    total = sum(lengths)
    if total <= 1e-9:
        return points[0], (1.0, 0.0)
    walk = total / 2.0
    for (a, b), length in zip(segments, lengths):
        if length <= 1e-9:
            continue
        if walk <= length:
            t = walk / length
            return ((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t),
                    (b[0] - a[0], b[1] - a[1]))
        walk -= length
    return points[-1], (1.0, 0.0)


def _place_edge_label(text, points, boxes, occupied, size, canvas_w, canvas_h):
    mid, direction = _path_midpoint(points)
    mx, my = mid
    text_w = S.text_width(text, size)
    text_h = size * 1.2
    seg_dx, seg_dy = direction
    if abs(seg_dy) >= abs(seg_dx):
        # 竖直段：把标签放到线的侧边，避免压在线上
        candidates = [(mx + text_w / 2 + 8, my), (mx - text_w / 2 - 8, my), (mx, my - text_h)]
    else:
        candidates = [(mx, my - text_h), (mx, my + text_h), (mx + text_w / 2 + 8, my)]
    candidates.append((mx, my))
    for cx, cy in candidates:
        rect = (cx - text_w / 2 - 3, cy - text_h / 2, cx + text_w / 2 + 3, cy + text_h / 2)
        if rect[0] < 2 or rect[1] < 2 or rect[2] > canvas_w - 2 or rect[3] > canvas_h - 2:
            continue
        if any(_rects_intersect(rect, (b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]), 5)
               for b in boxes.values()):
            continue
        if any(_rects_intersect(rect, other, 2) for other in occupied):
            continue
        occupied.append(rect)
        return {"text": text, "x": cx, "y": cy, "size": size,
                "bbox": [round(v, 2) for v in rect], "crowded": False}
    rect = (mx - text_w / 2 - 3, my - text_h / 2, mx + text_w / 2 + 3, my + text_h / 2)
    occupied.append(rect)
    return {"text": text, "x": mx, "y": my, "size": size,
            "bbox": [round(v, 2) for v in rect], "crowded": True}


def _rects_intersect(a, b, pad=0.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


# --------------------------------------------------------------------------- #
# 生成 SVG
# --------------------------------------------------------------------------- #
def emit_svg(spec: Dict[str, Any], plan: Dict[str, Any]) -> ET.ElementTree:
    cfg = spec["layout"]
    width, height = plan["canvas"]
    tree = S.new_document(width, height, {"data-layout": plan["axis"]})
    root = tree.getroot()
    ET.SubElement(root, S.q("rect"), {
        "x": "0", "y": "0", "width": S._num(width), "height": S._num(height),
        "fill": cfg["background"],
    })

    edge_group = ET.SubElement(root, S.q("g"), {"id": "layer-edges"})
    for edge in plan["edges"]:
        points = " ".join("%s,%s" % (S._num(x), S._num(y)) for x, y in edge["points"])
        ET.SubElement(edge_group, S.q("polyline"), {
            "points": points,
            "fill": "none",
            "stroke": cfg["edge_color"],
            "stroke-width": "2",
            "data-edge-id": edge["id"],
            "data-from": edge["from"],
            "data-to": edge["to"],
        })
        if edge["arrow"] in ("target", "both"):
            arrow = " ".join("%s,%s" % (S._num(x), S._num(y)) for x, y in edge["arrow_points"])
            ET.SubElement(edge_group, S.q("polygon"), {
                "points": arrow,
                "fill": cfg["edge_color"],
                "data-arrow-for": edge["id"],
                "data-arrow-end": "target",
            })
        if edge.get("tail_arrow_points"):
            tail = " ".join("%s,%s" % (S._num(x), S._num(y)) for x, y in edge["tail_arrow_points"])
            ET.SubElement(edge_group, S.q("polygon"), {
                "points": tail,
                "fill": cfg["edge_color"],
                "data-arrow-for": edge["id"],
                "data-arrow-end": "source",
            })

    node_group = ET.SubElement(root, S.q("g"), {"id": "layer-nodes"})
    for node in spec["nodes"]:
        box = plan["boxes"][node["id"]]
        ET.SubElement(node_group, S.q("rect"), {
            "x": S._num(box["x"]), "y": S._num(box["y"]),
            "width": S._num(box["w"]), "height": S._num(box["h"]),
            "rx": "10",
            "fill": cfg["node_fill"], "stroke": cfg["node_stroke"], "stroke-width": "2",
            "data-node-id": node["id"], "data-layer": str(box["layer"]),
        })

    label_group = ET.SubElement(root, S.q("g"), {"id": "layer-labels"})
    for node in spec["nodes"]:
        box = plan["boxes"][node["id"]]
        lines = plan["node_lines"][node["id"]]
        line_height = plan["label_size"] * 1.32
        total = len(lines) * line_height
        first_baseline = box["y"] + (box["h"] - total) / 2.0 + plan["label_size"] * 0.95
        for index, line in enumerate(lines):
            ET.SubElement(label_group, S.q("text"), {
                "x": S._num(box["x"] + box["w"] / 2.0),
                "y": S._num(first_baseline + index * line_height),
                "font-family": "Arial",
                "font-size": S._num(plan["label_size"]),
                "text-anchor": "middle",
                "fill": "#1A1A1A",
                "data-label-of": node["id"],
                "data-line": str(index),
            }).text = line

    edge_label_group = ET.SubElement(root, S.q("g"), {"id": "layer-edge-labels"})
    for edge in plan["edges"]:
        placement = edge["label_placement"]
        if not placement:
            continue
        ET.SubElement(edge_label_group, S.q("text"), {
            "x": S._num(placement["x"]), "y": S._num(placement["y"]),
            "font-family": "Arial",
            "font-size": S._num(placement["size"]),
            "text-anchor": "middle",
            "fill": "#444444",
            "data-edge-label-of": edge["id"],
        }).text = placement["text"]
    return tree


def build_audit(spec: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, Any]:
    boxes = plan["boxes"]
    records = []
    for edge in plan["edges"]:
        tip = edge["arrow_points"][0]
        tail = edge["points"][0]
        records.append({
            "relation_id": edge["id"],
            "from": edge["from"],
            "to": edge["to"],
            "label": edge["label"],
            "arrow": edge["arrow"],
            "tail_point": [round(tail[0], 2), round(tail[1], 2)],
            "tip_point": [round(tip[0], 2), round(tip[1], 2)],
            "tail_inside": _inside(boxes[edge["from"]], tail, 8),
            "tip_inside_target": _inside(boxes[edge["to"]], tip, 8),
            "routed_as_back_edge": edge["back_edge"],
            "label_placement": edge["label_placement"],
        })
    return {
        "schema": "relation-audit/1",
        "canvas": [plan["canvas"][0], plan["canvas"][1]],
        "orientation": plan["axis"],
        "layers": [[nid for nid in group] for group in plan["layers"]],
        "nodes": [{"id": node["id"], "label": node["label"],
                   "box": [round(boxes[node["id"]][k], 2) for k in ("x", "y", "w", "h")],
                   "layer": boxes[node["id"]]["layer"]} for node in spec["nodes"]],
        "relations": records,
        "relation_count": len(records),
        "node_count": len(spec["nodes"]),
        "recomputed_from": "layout-model（生成端记录；eval/metrics.py 会从 SVG 几何重算一遍）",
    }


def _inside(box, point, pad=0.0) -> bool:
    return (box["x"] - pad <= point[0] <= box["x"] + box["w"] + pad
            and box["y"] - pad <= point[1] <= box["y"] + box["h"] + pad)
