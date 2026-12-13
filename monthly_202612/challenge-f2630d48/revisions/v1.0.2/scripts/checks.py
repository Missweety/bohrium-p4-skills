"""checks — 文字修正与双语排版的机检项（从输出 SVG 文本与几何重算）。

关键点：判定用"渲染出来的每一行文字"对账，而不是看脚本有没有执行完。
文字被截断、符号被换成 u/?/豆腐块、语言版本不对、非目标图形被改，都会在这里现形。
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageStat

import labels as labelmod
import svgcore as S


def _norm(text: str) -> str:
    return "".join((text or "").split())


def _has_cjk(text: str) -> bool:
    return labelmod._has_cjk(text)


def _texts_of(tree, label_id: str) -> List[Tuple[int, str]]:
    out = []
    for item in labelmod.text_items(tree):
        if item["label_id"] == label_id:
            out.append((int(item["line"] or 0) if str(item["line"]).isdigit() else 0, item["content"]))
    return sorted(out)


def run_checks(spec: Dict[str, Any], outdir: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    svg_path = os.path.join(outdir, "figure.svg")
    png_path = os.path.join(outdir, "preview.png")
    if not os.path.isfile(svg_path):
        return [{"id": "figure_svg_exists", "name": "修正后的图稿已生成",
                 "dimension": "delivery", "pass": False, "evidence": {"missing": svg_path}}]
    tree = S.load(svg_path)
    canvas = S._canvas_size(tree.getroot())
    mode = spec["language_mode"]

    accuracy: List[Dict[str, Any]] = []
    stale: List[Dict[str, Any]] = []
    language: List[Dict[str, Any]] = []
    symbols: List[Dict[str, Any]] = []
    layout: List[Dict[str, Any]] = []

    all_rendered = [item["content"] for item in labelmod.text_items(tree)]
    joined = "\n".join(all_rendered)

    boxes: List[Tuple[str, List[float]]] = []
    for label in spec["labels"]:
        try:
            want = labelmod.expected_lines(label, mode)
        except labelmod.LabelError as exc:
            accuracy.append({"id": label["id"], "error": exc.code, "detail": exc.detail})
            continue
        rendered = _texts_of(tree, label["id"])
        got = "".join(content for _, content in rendered)
        expected = "".join(want)
        if not rendered:
            accuracy.append({"id": label["id"], "error": "label_missing",
                             "expected": expected})
            continue
        ok = _norm(got) == _norm(expected)
        accuracy.append({"id": label["id"], "expected": expected, "got": got, "ok": ok,
                         "lines": [content for _, content in rendered]})
        if not ok:
            continue

        # 语言版本（以"准确文本本身的语言"为基准：数值+单位这类无中文的标签不做中文要求）
        if mode == "en":
            if _has_cjk(got) and not _has_cjk(expected):
                language.append({"id": label["id"], "error": "cjk_in_english_version"})
        elif mode == "zh":
            if _has_cjk(expected) and not _has_cjk(got):
                language.append({"id": label["id"], "error": "no_chinese_in_zh_version"})
        else:
            zh_text = label["text"].get("zh") or ""
            en_text = label["text"].get("en") or ""
            if _norm(zh_text) == _norm(en_text):
                # 中英同形的标签（如 "5 µm"）只排一行，不做双语构成检查
                pass
            else:
                cjk_lines = [c for c in (content for _, content in rendered) if _has_cjk(c)]
                latin_lines = [c for c in (content for _, content in rendered)
                               if not _has_cjk(c) and any(ch.isascii() and ch.isalpha() for ch in c)]
                if not cjk_lines or not latin_lines:
                    language.append({"id": label["id"], "error": "bilingual_incomplete",
                                     "cjk_lines": len(cjk_lines), "latin_lines": len(latin_lines)})
                elif not _has_cjk(rendered[0][1]):
                    language.append({"id": label["id"], "error": "zh_not_first_line",
                                     "first_line": rendered[0][1]})

        # 符号完整性
        for symbol in [s for s in labelmod.SYMBOLS if s in expected]:
            if symbol not in got:
                symbols.append({"id": label["id"], "error": "symbol_lost", "symbol": symbol})
        if "\ufffd" in got:
            symbols.append({"id": label["id"], "error": "replacement_char", "got": got})
        if "?" in got and any(s in expected for s in labelmod.SYMBOLS):
            symbols.append({"id": label["id"], "error": "symbol_mangled", "got": got})

        # 版面：包围盒在声明框内、不在画布外
        sizes = [(int(S.float_attr(node, "font-size", 12.0)), content)
                 for node in S.collect_texts(tree.getroot())
                 if node.get("data-label-id") == label["id"] for content in [S.node_text(node)]]
        size = sizes[0][0] if sizes else 12
        width = max([S.text_width(content, size) for _, content in rendered] or [0.0])
        xs = [S.float_attr(node, "x", 0.0) for node in S.collect_texts(tree.getroot())
              if node.get("data-label-id") == label["id"]]
        ys = [S.float_attr(node, "y", 0.0) for node in S.collect_texts(tree.getroot())
              if node.get("data-label-id") == label["id"]]
        cx = sum(xs) / len(xs) if xs else 0.0
        line_height = size * 1.25
        bbox = [cx - width / 2.0, min(ys) - size * 0.95, cx + width / 2.0,
                max(ys) + line_height * 0.3]
        boxes.append((label["id"], bbox))
        if size < spec["rules"]["min_font_size"] - 0.01:
            layout.append({"id": label["id"], "error": "font_below_min", "size": size})
        if bbox[0] < -0.5 or bbox[1] < -0.5 or bbox[2] > canvas[0] + 0.5 or bbox[3] > canvas[1] + 0.5:
            layout.append({"id": label["id"], "error": "outside_canvas", "bbox": [round(v, 1) for v in bbox]})
        if label["box"]:
            bx, by, bw, bh = label["box"]
            if not (bbox[0] >= bx - 1 and bbox[1] >= by - 1
                    and bbox[2] <= bx + bw + 1 and bbox[3] <= by + bh + 1):
                layout.append({"id": label["id"], "error": "outside_declared_box",
                               "bbox": [round(v, 1) for v in bbox],
                               "box": [bx, by, bw, bh]})

    for label in spec["labels"]:
        find = label["find"]
        if not find:
            continue
        want = "".join(labelmod.expected_lines(label,mode))
        actual = "".join(txt for _,txt in _texts_of(tree,label["id"]))
        if _norm(find) != _norm(want) and _norm(find)==_norm(actual):
            stale.append({"id": label["id"], "stale_text": find})

    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]):
                layout.append({"label_a": boxes[i][0], "label_b": boxes[j][0],
                               "error": "labels_overlap"})

    results.append({"id": "text_accuracy", "name": "文字、数字与符号逐字准确",
                    "dimension": "text_correctness", "pass": all(item.get("ok") for item in accuracy) and bool(accuracy),
                    "evidence": {"labels": accuracy, "mode": mode}})
    results.append({"id": "no_stale_text", "name": "错误原文已全部清除",
                    "dimension": "text_correctness", "pass": not stale,
                    "evidence": {"stale": stale, "scanned_texts": len(all_rendered)}})
    results.append({"id": "language_mode", "name": "语言版本严格符合要求",
                    "dimension": "language", "pass": not language,
                    "evidence": {"mode": mode, "issues": language}})
    results.append({"id": "symbol_integrity", "name": "科学符号未被替换或丢失",
                    "dimension": "text_correctness", "pass": not symbols,
                    "evidence": {"issues": symbols,
                                 "symbols_hit": [s for s in labelmod.SYMBOLS if s in joined]}})

    # 非目标图形与文字保持不变
    geometry_ok = True
    geometry_detail: Dict[str, Any] = {}
    source = spec["figure"]
    if os.path.isfile(source):
        try:
            src_tree = S.load(source)
        except Exception:
            src_tree = None
        if src_tree is not None:
            before = labelmod.shape_signature(src_tree)
            after = labelmod.shape_signature(tree)
            target_ids = {label["id"] for label in spec["labels"]}
            # Preserve every other text node, including identical strings in other panels.
            source_items = labelmod.text_items(src_tree)
            selected = {item["node"] for lab in spec["labels"]
                        for item in labelmod.find_target(source_items,lab)}
            def snapshot(items):
                return [(x["label_id"],x["content"],x["x"],x["y"],x["size"]) for x in items]
            before_texts = snapshot(x for x in source_items if x["node"] not in selected)
            after_texts = snapshot(x for x in labelmod.text_items(tree)
                                   if x["node"].get("data-label-id") not in target_ids)
            geometry_ok = before == after and before_texts == after_texts
            geometry_detail = {"shape_count_before": len(before), "shape_count_after": len(after),
                               "shapes_equal": before == after,
                               "other_texts_equal": before_texts == after_texts,
                               "other_texts_before": before_texts[:8],
                               "other_texts_after": after_texts[:8]}
    else:
        geometry_detail = {"error": "源图稿不存在，无法比对", "source": source}
        geometry_ok = False
    results.append({"id": "geometry_unchanged", "name": "非目标图形与关系保持原样",
                    "dimension": "content_fidelity", "pass": geometry_ok,
                    "evidence": geometry_detail})

    results.append({"id": "layout_readable", "name": "换行/字号/位置清楚可读且不越框",
                    "dimension": "readability", "pass": not layout,
                    "evidence": {"issues": layout, "labels": len(spec["labels"])}})

    png_info = {"exists": os.path.isfile(png_path), "ok": False}
    if png_info["exists"]:
        try:
            with Image.open(png_path) as image:
                size = image.size
                std = float(ImageStat.Stat(image.convert("L")).stddev[0])
            png_info.update({"size": list(size), "stddev": round(std, 3)})
            png_info["ok"] = size == (int(round(canvas[0])), int(round(canvas[1]))) and std > 1.0
        except Exception as exc:
            png_info["error"] = str(exc)
    results.append({"id": "preview_ok", "name": "PNG 预览与图稿同尺寸且非空白",
                    "dimension": "delivery", "pass": png_info["ok"],
                    "evidence": png_info})

    audit_path = os.path.join(outdir, "label_audit.json")
    audit_issue = None
    audit_evidence: Dict[str, Any] = {"exists": os.path.isfile(audit_path)}
    if os.path.isfile(audit_path):
        import json
        try:
            with open(audit_path, "r", encoding="utf-8") as handle:
                audit = json.load(handle)
            recorded = {item["id"]: item for item in audit.get("labels", [])}
            missing = [label["id"] for label in spec["labels"] if label["id"] not in recorded]
            mismatched = [label_id for label_id, item in recorded.items()
                          if item.get("expected") != "".join(item.get("rendered_lines") or [])]
            audit_evidence.update({"labels": len(recorded), "missing": missing,
                                   "rendered_mismatch": mismatched, "mode": audit.get("language_mode")})
            if missing or mismatched:
                audit_issue = "标签核对结果与实际渲染不一致"
        except Exception as exc:
            audit_issue = "label_audit.json 无法解析: %s" % exc
    else:
        audit_issue = "label_audit.json 未生成"
    results.append({"id": "audit_complete", "name": "标签核对结果覆盖全部目标且与渲染一致",
                    "dimension": "delivery", "pass": audit_issue is None,
                    "evidence": dict(audit_evidence, error=audit_issue)})
    return results
