"""labels — 文字修正与中英双语排版（只动目标标签，图形与关系一个像素不动）。

做法：定位目标文字元素 -> 按语言模式取准确文本 -> 按可用宽度重新换行/定字号 ->
重新居中摆放 -> 输出 SVG；同时把每个标签的实际行、字号、包围盒写进 label_audit.json。
定位不到或排不下时拒绝（label_not_found / label_overflow），不猜、不截断、不删限定语。
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import xml.etree.ElementTree as ET

import svgcore as S

GEOM_ATTRS = {"x", "y", "width", "height", "cx", "cy", "r", "rx", "ry",
              "x1", "y1", "x2", "y2", "points", "d"}
MODE_ALIASES = {
    "en": "en", "english": "en", "英文": "en", "en-us": "en", "en_us": "en",
    "zh": "zh", "cn": "zh", "chinese": "zh", "中文": "zh", "zh-cn": "zh", "zh_cn": "zh",
    "bilingual": "bilingual", "zh_en": "bilingual", "zh-en": "bilingual",
    "both": "bilingual", "双语": "bilingual", "中英": "bilingual", "cn_en": "bilingual",
}
SYMBOLS = ("µ", "μ", "°", "²", "³", "±", "×", "≥", "≤", "→", "≈", "α", "β", "γ", "Δ")


class LabelError(Exception):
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


def _norm(text: str) -> str:
    return "".join((text or "").split())


def _has_cjk(text: str) -> bool:
    return any(0x2E80 <= ord(ch) <= 0x9FFF or 0xFF00 <= ord(ch) <= 0xFFEF for ch in text or "")


def load_case(target: str):
    path = target
    if os.path.isdir(target):
        for name in ("case.json", "task.json", "input.json"):
            candidate = os.path.join(target, name)
            if os.path.isfile(candidate):
                path = candidate
                break
        else:
            raise LabelError("case_file_missing", "目录 %s 下找不到 case.json" % target)
    if not os.path.isfile(path):
        raise LabelError("case_file_missing", "找不到输入用例: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise LabelError("case_json_invalid", "%s 不是合法 JSON: %s" % (path, exc))
    base_dir = os.path.dirname(os.path.abspath(path))
    return normalize(raw, base_dir), path, base_dir


def _resolve(base: str, value: str) -> str:
    return value if os.path.isabs(value) else os.path.normpath(os.path.join(base, value))


def normalize(raw: Dict[str, Any], base_dir: str) -> Dict[str, Any]:
    figure = first(raw, ["figure", "svg", "source", "file", "input"], None)
    if not figure:
        raise LabelError("figure_missing", "case.json 没给出要修改的图稿（figure/svg）")
    mode_raw = str(first(raw, ["language_mode", "language", "lang", "target_language"],
                          "bilingual")).strip().lower()
    mode = MODE_ALIASES.get(mode_raw)
    if mode is None:
        raise LabelError("language_mode_invalid",
                         "无法识别的语言版本要求: %r（支持 en / zh / bilingual）" % mode_raw)

    labels_raw = first(raw, ["labels", "texts", "corrections", "label_fixes"], None)
    if not labels_raw:
        raise LabelError("labels_missing", "case.json 没有给出标签修正表（labels）")
    labels: List[Dict[str, Any]] = []
    for index, item in enumerate(labels_raw):
        if not isinstance(item, dict):
            raise LabelError("labels_invalid", "第 %d 条标签不是对象" % index)
        text_block = first(item, ["text", "correct", "target_text", "replacement"], None)
        if isinstance(text_block, str):
            text_block = {"zh": text_block, "en": text_block}
        if not isinstance(text_block, dict):
            raise LabelError("labels_invalid", "第 %d 条标签缺少 text" % index)
        box = first(item, ["box", "bbox", "region", "rect", "area"], None)
        if isinstance(box, dict):
            box = [first(box, ["x", "left"], 0), first(box, ["y", "top"], 0),
                   first(box, ["w", "width"], 0), first(box, ["h", "height"], 0)]
        labels.append({
            "id": str(first(item, ["id", "label_id", "name"], "L%d" % (index + 1))),
            "find": str(first(item, ["find", "old", "from", "original", "wrong"], "")),
            "text": {"zh": first(text_block, ["zh", "cn", "chinese"]),
                     "en": first(text_block, ["en", "english"])},
            "box": [float(v) for v in box] if (box and len(box) == 4 and all(v is not None for v in box)) else None,
            "anchor": str(first(item, ["anchor", "align"], "") or ""),
            "size": first(item, ["size", "font_size"], None),
            "note": str(first(item, ["note", "reason"], "")),
        })

    rules_raw = first(raw, ["rules", "layout", "typography"], {}) or {}
    return {
        "case_id": str(first(raw, ["case_id", "id", "task_id"], "")) or None,
        "base_dir": base_dir,
        "figure": _resolve(base_dir, str(figure)),
        "language_mode": mode,
        "language_mode_raw": mode_raw,
        "labels": labels,
        "rules": {
            "font_family": str(first(rules_raw, ["font_family", "family", "font"], "Arial")),
            "min_font_size": float(first(rules_raw, ["min_font_size", "min_size"], 9) or 9),
            "max_lines": int(first(rules_raw, ["max_lines"], 4) or 4),
            "line_height": float(first(rules_raw, ["line_height"], 1.25) or 1.25),
            "max_width": first(rules_raw, ["max_width", "width"], None),
            "padding": float(first(rules_raw, ["padding"], 4) or 4),
        },
    }


# --------------------------------------------------------------------------- #
# 文本解析
# --------------------------------------------------------------------------- #
def text_items(tree) -> List[Dict[str, Any]]:
    items = []
    for node in tree.getroot().iter():
        if S.local(node.tag) != "text":
            continue
        items.append({
            "node": node,
            "content": S.node_text(node),
            "label_id": node.get("data-label-id") or node.get("id") or "",
            "line": node.get("data-line"),
            "x": S.float_attr(node, "x", 0.0),
            "y": S.float_attr(node, "y", 0.0),
            "size": S.float_attr(node, "font-size", 12.0),
            "anchor": (S.style_value(node, "text-anchor") or "start").lower(),
        })
    return items


def find_target(items: List[Dict[str, Any]], label: Dict[str, Any]) -> List[Dict[str, Any]]:
    by_id = [item for item in items if item["label_id"] == label["id"]]
    if by_id:
        # Multiple nodes are only legitimate for a numbered, multi-line label.
        if len(by_id)>1:
            nums = [item["line"] for item in by_id]
            if (any(item["node"].get("data-label-id") != label["id"] for item in by_id)
                    or any(not str(n).isdigit() for n in nums)
                    or sorted(int(n) for n in nums)!=list(range(len(nums)))):
                raise LabelError("label_ambiguous", "标签 %s 有多个无明确行序的目标" % label["id"])
            by_id.sort(key=lambda item:int(item["line"]))
        if label["find"] and _norm("".join(x["content"] for x in by_id)) != _norm(label["find"]):
            raise LabelError("label_source_mismatch", "标签 %s 的 id 与给定原文不一致，请核对图稿版本" % label["id"])
        return by_id
    if not label["find"]:
        raise LabelError("label_not_found",
                         "标签 %s 既没有 %r 原文也没有可匹配的 id，无法定位" % (label["id"], label["find"]))
    exact = [item for item in items if _norm(item["content"]) == _norm(label["find"])]
    if len(exact) == 1:
        return exact
    if len(exact) > 1:
        raise LabelError("label_ambiguous",
                         "原文 %r 在图稿里出现 %d 次，无法确定改哪一个（请用 id 指定）"
                         % (label["find"], len(exact)))
    raise LabelError("label_not_found",
                     "在图稿里找不到原文 %r（标签 %s）；不猜测相似文本" % (label["find"], label["id"]))


def expected_lines(label: Dict[str, Any], mode: str) -> List[str]:
    zh = label["text"].get("zh")
    en = label["text"].get("en")
    for value in ([en] if mode=="en" else [zh] if mode=="zh" else [en, zh]):
        if not isinstance(value,str) or not value.strip():
            raise LabelError("label_text_missing","标签 %s 缺少有效目标文字" % label["id"])
    if mode == "en":
        if not en:
            raise LabelError("label_text_missing", "标签 %s 没有英文文本，但要求 en 版本" % label["id"])
        return [en]
    if mode == "zh":
        if not zh:
            raise LabelError("label_text_missing", "标签 %s 没有中文文本，但要求 zh 版本" % label["id"])
        return [zh]
    if not zh or not en:
        raise LabelError("label_text_missing",
                         "标签 %s 缺少%s文本，无法做双语版本"
                         % (label["id"], "中文" if not zh else "英文"))
    if zh.strip() == en.strip():
        # 中英同形（例如 "5 µm"）只排一行，避免无意义的重复
        return [zh]
    return [zh, en]


# --------------------------------------------------------------------------- #
# 排版
# --------------------------------------------------------------------------- #
def layout_label(label: Dict[str, Any], targets: List[Dict[str, Any]], mode: str,
                 rules: Dict[str, Any], canvas: Tuple[float, float]) -> Dict[str, Any]:
    texts = expected_lines(label, mode)
    primary = targets[0]

    if label["box"]:
        bx, by, bw, bh = label["box"]
        cx, cy = bx + bw / 2.0, by + bh / 2.0
        max_width = bw - 2 * rules["padding"]
    else:
        orig_width = S.text_width(primary["content"], primary["size"])
        offset = {"start": orig_width / 2.0, "middle": 0.0, "end": -orig_width / 2.0}.get(primary["anchor"], 0.0)
        cx = primary["x"] + offset
        cy = primary["y"] - primary["size"] * 0.35
        max_width = float(rules["max_width"] or min(canvas[0] - 2 * 20, 300))

    start_size = float(label["size"] or primary["size"] or 13.0)
    min_size = float(rules["min_font_size"])
    max_lines = int(rules["max_lines"])
    chosen = None
    size = start_size
    while size >= min_size - 1e-6:
        lines: List[str] = []
        truncated = False
        for text in texts:
            part, cut = S.wrap_text(text, max_width, size, max_lines=max_lines)
            lines.extend(part)
            truncated = truncated or cut
        widest = max([S.text_width(line, size) for line in lines] or [0.0])
        if not truncated and widest <= max_width + 0.5 and len(lines) <= max_lines:
            chosen = {"size": size, "lines": lines, "widest": widest}
            break
        size = round(size - 0.5, 2)
    if chosen is None:
        raise LabelError(
            "label_overflow",
            "标签 %s 在宽度 %.0fpx、最小字号 %.0fpx 下仍排不下（文本: %s）；"
            "拒绝截断文字或删掉科学限定语" % (label["id"], max_width, min_size,
                                             " / ".join(texts)))

    line_height = chosen["size"] * rules["line_height"]
    total = len(chosen["lines"]) * line_height
    first_baseline = cy - total / 2.0 + chosen["size"] * 0.95
    return {
        "id": label["id"],
        "mode": mode,
        "center": [round(cx, 2), round(cy, 2)],
        "max_width": round(max_width, 2),
        "size": chosen["size"],
        "line_height": round(line_height, 2),
        "lines": chosen["lines"],
        "baselines": [round(first_baseline + i * line_height, 2)
                      for i in range(len(chosen["lines"]))],
        "expected": "".join(texts),
        "start_size": start_size,
        "box": label["box"],
        "original": [item["content"] for item in targets],
        "shrunk": chosen["size"] < start_size - 1e-6,
    }


def apply_labels(tree, plans: List[Dict[str, Any]], rules: Dict[str, Any]) -> None:
    """Use the source index captured during preflight, never match newly inserted text."""
    root = tree.getroot()
    items = text_items(tree)
    parents = {child:parent for parent in root.iter() for child in parent}
    for plan in plans:
        for index in plan["source_indices"]:
            node = items[index]["node"]
            parents[node].remove(node)
    for plan in plans:
        holder = None
        for candidate in root.iter():
            if S.local(candidate.tag) == "g" and candidate.get("id") == "layer-labels":
                holder = candidate
                break
        if holder is None:
            holder = ET.SubElement(root, S.q("g"), {"id": "layer-labels"})
        for index, (line, baseline) in enumerate(zip(plan["lines"], plan["baselines"])):
            node = ET.SubElement(holder, S.q("text"), {
                "x": S._num(plan["center"][0]),
                "y": S._num(baseline),
                "font-family": rules["font_family"],
                "font-size": S._num(plan["size"]),
                "text-anchor": "middle",
                "fill": "#1A1A1A",
                "data-label-id": plan["id"],
                "data-line": str(index),
            })
            node.text = line


def shape_signature(tree) -> List[Tuple[str, Tuple[Tuple[str, str], ...]]]:
    signature = []
    for node in tree.getroot().iter():
        tag = S.local(node.tag)
        if tag not in S.SHAPE_TAGS:
            continue
        attrs = tuple(sorted((k, (v or "").strip()) for k, v in node.attrib.items() if k in GEOM_ATTRS))
        signature.append((tag, attrs))
    return sorted(signature)


def other_texts(tree, exclude_ids, exclude_norms=None) -> List[str]:
    """目标标签之外的所有文字（去空白后排序），用于"非目标文字未被改动"的比对。"""
    excluded_ids = set(exclude_ids)
    excluded = {_norm(text) for text in (exclude_norms or ())}
    kept = []
    for item in text_items(tree):
        if item["label_id"] in excluded_ids:
            continue
        if _norm(item["content"]) in excluded:
            continue
        kept.append(_norm(item["content"]))
    return sorted(kept)


def audit_entry(plan: Dict[str, Any]) -> Dict[str, Any]:
    width = max([S.text_width(line, plan["size"]) for line in plan["lines"]] or [0.0])
    height = plan["line_height"] * len(plan["lines"])
    bbox = [plan["center"][0] - width / 2.0,
            plan["center"][1] - height / 2.0,
            plan["center"][0] + width / 2.0,
            plan["center"][1] + height / 2.0]
    return {
        "id": plan["id"],
        "mode": plan["mode"],
        "original": plan["original"],
        "rendered_lines": plan["lines"],
        "expected": plan["expected"],
        "font_size": plan["size"],
        "shrunk": plan["shrunk"],
        "bbox": [round(v, 2) for v in bbox],
        "declared_box": plan["box"],
        "within_declared_box": None if not plan["box"] else (
            bbox[0] >= plan["box"][0] - 1 and bbox[1] >= plan["box"][1] - 1
            and bbox[2] <= plan["box"][0] + plan["box"][2] + 1
            and bbox[3] <= plan["box"][1] + plan["box"][3] + 1),
        "symbols_expected": [s for s in SYMBOLS if s in plan["expected"]],
    }
