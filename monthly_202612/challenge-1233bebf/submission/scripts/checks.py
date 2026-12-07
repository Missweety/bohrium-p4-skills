"""checks — 关系图修正的机检项（全部从输出 SVG 几何重算）。

核心思路：**不信 `data-from` / `data-to` 自述**。
先读节点矩形，再把每条折线的起点、每个箭头的尖端按"落在哪个节点矩形内"归属，
最后与关系清单比对。箭头连错节点、画反方向、多一条少一条，都会在这里现形。
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageStat

import svgcore as S

NODE_TAG = "data-node-id"
EDGE_TAG = "data-edge-id"
ARROW_TAG = "data-arrow-for"


def _parse(tree) -> Dict[str, Any]:
    nodes = []
    edges = []
    arrows: Dict[str, List[Dict[str, Any]]] = {}
    node_texts: Dict[str, List[Tuple[int, str]]] = {}
    edge_texts: Dict[str, str] = {}
    other_texts: List[str] = []
    for node in tree.getroot().iter():
        tag = S.local(node.tag)
        if tag == "rect" and node.get(NODE_TAG):
            nodes.append({
                "id": node.get(NODE_TAG),
                "x": S.float_attr(node, "x"), "y": S.float_attr(node, "y"),
                "w": S.float_attr(node, "width"), "h": S.float_attr(node, "height"),
                "layer": node.get("data-layer"),
            })
        elif tag == "polyline" and node.get(EDGE_TAG):
            points = []
            raw = node.get("points") or ""
            nums = [float(n) for n in raw.replace(",", " ").split()]
            for i in range(0, len(nums) - 1, 2):
                points.append((nums[i], nums[i + 1]))
            edges.append({"id": node.get(EDGE_TAG), "points": points})
        elif tag == "polygon" and node.get(ARROW_TAG):
            nums = [float(n) for n in (node.get("points") or "").replace(",", " ").split()]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            arrows.setdefault(node.get(ARROW_TAG), []).append({
                "end": node.get("data-arrow-end", "target"), "points": pts,
            })
        elif tag == "text":
            content = S.node_text(node)
            if not content:
                continue
            if node.get("data-label-of"):
                node_texts.setdefault(node.get("data-label-of"), []).append(
                    (int(node.get("data-line") or 0), content))
            elif node.get("data-edge-label-of"):
                edge_texts[node.get("data-edge-label-of")] = content
            else:
                other_texts.append(content)
    return {"nodes": nodes, "edges": edges, "arrows": arrows,
            "node_texts": node_texts, "edge_texts": edge_texts, "other_texts": other_texts}


def _contains(box, point, pad=0.0) -> bool:
    return (box["x"] - pad <= point[0] <= box["x"] + box["w"] + pad
            and box["y"] - pad <= point[1] <= box["y"] + box["h"] + pad)


def _owner(nodes, point, pad=10.0) -> Optional[str]:
    hits = [box for box in nodes if _contains(box, point, pad)]
    if not hits:
        return None
    hits.sort(key=lambda b: math.hypot(b["x"] + b["w"] / 2 - point[0], b["y"] + b["h"] / 2 - point[1]))
    return hits[0]["id"]


def _rect_gap(a, b) -> float:
    dx = max(b["x"] - (a["x"] + a["w"]), a["x"] - (b["x"] + b["w"]), 0.0)
    dy = max(b["y"] - (a["y"] + a["h"]), a["y"] - (b["y"] + b["h"]), 0.0)
    return math.hypot(dx, dy)


def _norm(text: str) -> str:
    return "".join((text or "").split())


def run_checks(spec: Dict[str, Any], outdir: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    svg_path = os.path.join(outdir, "relation_graph.svg")
    png_path = os.path.join(outdir, "relation_graph.png")
    if not os.path.isfile(svg_path):
        return [{
            "id": "graph_svg_exists", "name": "关系图已生成", "dimension": "delivery",
            "pass": False, "evidence": {"missing": svg_path},
        }]
    tree = S.load(svg_path)
    parsed = _parse(tree)
    nodes = parsed["nodes"]
    box_by_id = {box["id"]: box for box in nodes}
    canvas_w, canvas_h = S._canvas_size(tree.getroot())

    # 每条折线的 (起点归属, 箭头尖端归属)
    edge_owner: Dict[str, Tuple[Optional[str], Optional[str]]] = {}
    for edge in parsed["edges"]:
        if len(edge["points"]) < 2:
            edge_owner[edge["id"]] = (None, None)
            continue
        tail = _owner(nodes, edge["points"][0])
        arrow_list = parsed["arrows"].get(edge["id"], [])
        tip_node = None
        target_arrows = [a for a in arrow_list if a["end"] == "target"]
        if target_arrows:
            tip = target_arrows[0]["points"][0]
            tip_node = _owner(nodes, tip)
        else:
            tip_node = _owner(nodes, edge["points"][-1])
        edge_owner[edge["id"]] = (tail, tip_node)

    # 1. 连线端点是否连对、数量是否一致 -------------------------------- #
    pool: Dict[Tuple[str, str], List[str]] = {}
    for edge in parsed["edges"]:
        tail, head = edge_owner[edge["id"]]
        pool.setdefault((tail or "?", head or "?"), []).append(edge["id"])
    matched, unmatched = [], []
    for rel in spec["relations"]:
        key = (rel["from"], rel["to"])
        bucket = pool.get(key, [])
        if bucket:
            matched.append({"relation": rel["id"], "edge": bucket.pop(0),
                            "from": rel["from"], "to": rel["to"]})
        else:
            unmatched.append({"relation": rel["id"], "expected": {"from": rel["from"], "to": rel["to"]},
                              "found_edges": [{"edge": e["id"], **dict(zip(("tail", "head"), edge_owner[e["id"]]))}
                                              for e in parsed["edges"]]})
    extra = [{"edge": eid, "tail": k[0], "head": k[1]} for k, ids in pool.items() for eid in ids]
    results.append({
        "id": "relation_endpoints",
        "name": "每条关系都连在正确的起止节点上",
        "dimension": "arrow_correctness",
        "pass": not unmatched and not extra and len(parsed["edges"]) == len(spec["relations"]),
        "evidence": {"matched": matched, "unmatched": unmatched, "extra_edges": extra,
                     "edge_count": len(parsed["edges"]),
                     "relation_count": len(spec["relations"])},
    })

    # 2. 箭头方向 -------------------------------------------------------- #
    direction_errors = []
    for rel in spec["relations"]:
        edge_id = next((m["edge"] for m in matched if m["relation"] == rel["id"]), None)
        if edge_id is None:
            direction_errors.append({"relation": rel["id"], "error": "no_edge"})
            continue
        arrows = parsed["arrows"].get(edge_id, [])
        targets = [a for a in arrows if a["end"] == "target"]
        sources = [a for a in arrows if a["end"] == "source"]
        if rel["arrow"] == "none":
            if arrows:
                direction_errors.append({"relation": rel["id"], "error": "unexpected_arrow"})
            continue
        if not targets:
            direction_errors.append({"relation": rel["id"], "error": "missing_arrowhead"})
            continue
        tip_node = _owner(nodes, targets[0]["points"][0])
        if tip_node != rel["to"]:
            direction_errors.append({"relation": rel["id"], "error": "arrow_points_wrong_node",
                                     "tip_node": tip_node, "expected": rel["to"]})
        if rel["arrow"] == "both" and not sources:
            direction_errors.append({"relation": rel["id"], "error": "missing_source_arrowhead"})
        if rel["arrow"] == "target" and sources:
            direction_errors.append({"relation": rel["id"], "error": "unexpected_source_arrowhead"})
    results.append({
        "id": "arrow_direction",
        "name": "箭头方向与关系含义一致",
        "dimension": "arrow_correctness",
        "pass": not direction_errors,
        "evidence": {"errors": direction_errors,
                     "relations_checked": len(spec["relations"])},
    })

    # 3. 节点与标签完整 -------------------------------------------------- #
    spec_ids = [node["id"] for node in spec["nodes"]]
    missing_nodes = [nid for nid in spec_ids if nid not in box_by_id]
    extra_nodes = [box["id"] for box in nodes if box["id"] not in spec_ids]
    label_problems = []
    for node in spec["nodes"]:
        lines = parsed["node_texts"].get(node["id"], [])
        got = _norm("".join(content for _, content in sorted(lines)))
        want = _norm(node["label"])
        if not lines:
            label_problems.append({"node": node["id"], "error": "label_missing",
                                   "expected": node["label"]})
        elif got != want:
            label_problems.append({"node": node["id"], "error": "label_changed",
                                   "expected": node["label"], "got": got})
    results.append({
        "id": "nodes_complete",
        "name": "节点、标签内容完整无删改",
        "dimension": "content_fidelity",
        "pass": not missing_nodes and not extra_nodes and not label_problems,
        "evidence": {"node_count": len(nodes), "expected_count": len(spec_ids),
                     "missing": missing_nodes, "extra": extra_nodes,
                     "label_problems": label_problems},
    })

    # 4. 节点不重叠 ------------------------------------------------------ #
    overlaps = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            gap = _rect_gap(nodes[i], nodes[j])
            if gap < 4.0:
                overlaps.append({"a": nodes[i]["id"], "b": nodes[j]["id"], "gap": round(gap, 2)})
    results.append({
        "id": "no_node_overlap",
        "name": "重排后节点互不重叠、不挤压",
        "dimension": "readability",
        "pass": not overlaps,
        "evidence": {"overlaps": overlaps[:10], "count": len(overlaps)},
    })

    # 5. 标签可读：字号、边标签不压节点、互不重叠 ------------------------ #
    label_issues = []
    label_boxes = []
    for edge in parsed["edges"]:
        text = parsed["edge_texts"].get(edge["id"])
        if not text:
            continue
        node = None
        for candidate in tree.getroot().iter():
            if S.local(candidate.tag) == "text" and candidate.get("data-edge-label-of") == edge["id"]:
                node = candidate
                break
        if node is None:
            continue
        size = S.float_attr(node, "font-size", 12.0)
        if size < 9.0:
            label_issues.append({"edge": edge["id"], "error": "font_too_small", "size": size})
        width = S.text_width(text, size)
        x = S.float_attr(node, "x")
        y = S.float_attr(node, "y")
        rect = (x - width / 2, y - size, x + width / 2, y + size * 0.35)
        label_boxes.append({"edge": edge["id"], "rect": rect})
        for box in nodes:
            if not (rect[2] <= box["x"] or box["x"] + box["w"] <= rect[0]
                    or rect[3] <= box["y"] or box["y"] + box["h"] <= rect[1]):
                label_issues.append({"edge": edge["id"], "error": "label_over_node",
                                     "node": box["id"]})
    for i in range(len(label_boxes)):
        for j in range(i + 1, len(label_boxes)):
            a, b = label_boxes[i]["rect"], label_boxes[j]["rect"]
            if not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]):
                label_issues.append({"edge": label_boxes[i]["edge"], "other": label_boxes[j]["edge"],
                                     "error": "label_overlap"})
    missing_edge_labels = [rel["id"] for rel in spec["relations"]
                           if rel["label"] and rel["id"] not in parsed["edge_texts"]]
    for rel_id in missing_edge_labels:
        label_issues.append({"edge": rel_id, "error": "edge_label_missing"})
    results.append({
        "id": "label_readable",
        "name": "节点标签与连线标签清楚可读、无遮挡",
        "dimension": "readability",
        "pass": not label_issues,
        "evidence": {"issues": label_issues[:10], "count": len(label_issues),
                     "edge_labels": len(label_boxes)},
    })

    # 6. 版面方向 -------------------------------------------------------- #
    by_layer: Dict[str, List[Dict[str, Any]]] = {}
    for box in nodes:
        by_layer.setdefault(str(box.get("layer")), []).append(box)
    vertical = spec["layout"]["orientation"] == "vertical"
    layer_centers = []
    alignment_issues = []
    for key in sorted(by_layer, key=lambda k: int(k) if str(k).isdigit() else 0):
        group = by_layer[key]
        centers = [box["y"] + box["h"] / 2 if vertical else box["x"] + box["w"] / 2 for box in group]
        if max(centers) - min(centers) > 2.0:
            alignment_issues.append({"layer": key, "error": "misaligned_in_layer",
                                     "centers": [round(c, 1) for c in centers]})
        layer_centers.append(round(sum(centers) / len(centers), 1))
    monotonic = all(b > a for a, b in zip(layer_centers, layer_centers[1:]))
    if spec["layout"]["reverse"]:
        monotonic = all(b < a for a, b in zip(layer_centers, layer_centers[1:]))
    span_along = (max((b["y"] + b["h"]) for b in nodes) - min(b["y"] for b in nodes)) if vertical \
        else (max((b["x"] + b["w"]) for b in nodes) - min(b["x"] for b in nodes))
    span_cross = (max(b["x"] + b["w"] for b in nodes) - min(b["x"] for b in nodes)) if vertical \
        else (max(b["y"] + b["h"] for b in nodes) - min(b["y"] for b in nodes))
    results.append({
        "id": "layout_orientation",
        "name": "版面按要求的横/竖方向重排",
        "dimension": "layout",
        "pass": monotonic and not alignment_issues and len(layer_centers) >= 1,
        "evidence": {"orientation": spec["layout"]["orientation"],
                     "reverse": spec["layout"]["reverse"],
                     "layer_centers": layer_centers, "monotonic": monotonic,
                     "alignment_issues": alignment_issues,
                     "span_along": round(span_along, 1), "span_cross": round(span_cross, 1)},
    })

    # 7. 全部内容在画布内 ------------------------------------------------ #
    out_of_canvas = []
    for box in nodes:
        if box["x"] < -0.5 or box["y"] < -0.5 or box["x"] + box["w"] > canvas_w + 0.5 or box["y"] + box["h"] > canvas_h + 0.5:
            out_of_canvas.append({"node": box["id"]})
    for edge in parsed["edges"]:
        for point in edge["points"]:
            if point[0] < -0.5 or point[1] < -0.5 or point[0] > canvas_w + 0.5 or point[1] > canvas_h + 0.5:
                out_of_canvas.append({"edge": edge["id"], "point": [round(point[0], 1), round(point[1], 1)]})
                break
    results.append({
        "id": "canvas_fit",
        "name": "所有节点/连线/文字都在画布范围内",
        "dimension": "layout",
        "pass": not out_of_canvas,
        "evidence": {"canvas": [round(canvas_w, 1), round(canvas_h, 1)],
                     "offenders": out_of_canvas[:10]},
    })

    # 8. 预览图 ---------------------------------------------------------- #
    png_info = {"exists": os.path.isfile(png_path), "ok": False}
    if png_info["exists"]:
        try:
            with Image.open(png_path) as image:
                size = image.size
                std = float(ImageStat.Stat(image.convert("L")).stddev[0])
            png_info.update({"size": list(size), "stddev": round(std, 3)})
            png_info["ok"] = size == (int(round(canvas_w)), int(round(canvas_h))) and std > 1.0
        except Exception as exc:
            png_info["error"] = str(exc)
    results.append({
        "id": "preview_ok",
        "name": "PNG 预览与 SVG 同尺寸且非空白",
        "dimension": "delivery",
        "pass": png_info["ok"],
        "evidence": png_info,
    })

    # 9. 修改记录 -------------------------------------------------------- #
    audit_path = os.path.join(outdir, "relation_audit.json")
    audit_issue = None
    audit_evidence: Dict[str, Any] = {"exists": os.path.isfile(audit_path)}
    if os.path.isfile(audit_path):
        try:
            with open(audit_path, "r", encoding="utf-8") as handle:
                audit = json.load(handle)
            recorded = {item["relation_id"] for item in audit.get("relations", [])}
            missing = [rel["id"] for rel in spec["relations"] if rel["id"] not in recorded]
            bad = [item["relation_id"] for item in audit.get("relations", [])
                   if not (item.get("tail_inside") and item.get("tip_inside_target"))]
            audit_evidence.update({
                "relation_count": audit.get("relation_count"),
                "recorded": len(recorded), "missing": missing,
                "flagged_in_audit": bad,
                "audit_node_count": audit.get("node_count"),
            })
            if missing or bad:
                audit_issue = "修改记录缺项或自检未过"
        except Exception as exc:
            audit_issue = "relation_audit.json 无法解析: %s" % exc
    else:
        audit_issue = "relation_audit.json 未生成"
    results.append({
        "id": "audit_complete",
        "name": "修改说明覆盖全部关系且与几何一致",
        "dimension": "delivery",
        "pass": audit_issue is None,
        "evidence": dict(audit_evidence, error=audit_issue),
    })
    return results
