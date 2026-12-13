#!/usr/bin/env python3
"""文字修正与中英双语排版 —— 入口脚本（确定性排版，不调用模型）。

用法：
    python3 scripts/main.py --case <case.json|目录> --out <输出目录>
    python3 scripts/main.py --case ... --out ... --mode zh|en|bilingual

只改目标标签的文字与位置：图形几何、非目标文字、指示关系一律不动（机检比对）。
排不下就拒绝（label_overflow），不截断文字、不删科学限定语。
"""
from __future__ import annotations

import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import checks as checksmod
import labels as labelmod
import resultkit as rk
import svgcore as S

SKILL = "label-bilingual-fixer"
VERSION = "1.0.2"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="文字修正与中英双语排版")
    parser.add_argument("case", nargs="?")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--case", dest="case_opt")
    parser.add_argument("--out", dest="out_opt")
    parser.add_argument("--mode", choices=["zh", "en", "bilingual"],
                        help="覆盖 case 里的语言版本要求")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    case_arg = args.case_opt or args.case
    out_arg = args.out_opt or args.out
    if not case_arg or not out_arg:
        print("用法: python3 scripts/main.py --case <case.json|目录> --out <输出目录>", file=sys.stderr)
        return rk.EXIT_USAGE

    run = rk.Run(out_arg, "", SKILL, VERSION)
    try:
        spec, case_path, _ = labelmod.load_case(case_arg)
    except labelmod.LabelError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    run.case_id = spec["case_id"] or os.path.splitext(os.path.basename(case_path))[0]
    run.case_id_source = "case.json" if spec["case_id"] else "case_filename"
    if args.mode:
        spec["language_mode"] = args.mode
        run.note("命令行覆盖语言版本为 %s" % args.mode)
    run.log("case.loaded", path=case_path, mode=spec["language_mode"],
            labels=len(spec["labels"]))

    if not os.path.isfile(spec["figure"]):
        return rk.blocked(run, "figure_missing", "找不到图稿: %s" % spec["figure"])
    if not spec["figure"].lower().endswith(".svg"):
        return rk.blocked(run, "figure_not_vector",
                          "图稿不是 SVG，无法在不破坏图形的条件下精确替换文字: %s" % spec["figure"])
    try:
        tree = S.load(spec["figure"])
    except Exception as exc:
        return rk.blocked(run, "figure_unparsable", "图稿无法解析: %s" % exc)

    canvas = S._canvas_size(tree.getroot())
    items = labelmod.text_items(tree)

    # 先把所有标签定位 + 排版算完（预检），再动 SVG：避免半成品
    plans = []
    id_list = [label["id"] for label in spec["labels"]]
    if len(id_list)!=len(set(id_list)) or not all(x.strip() for x in id_list):
        return rk.blocked(run, "label_id_duplicate", "修正表的标签编号须非空且唯一")
    indices = {item["node"]:i for i,item in enumerate(items)}
    used = set()
    for label in spec["labels"]:
        try:
            targets = labelmod.find_target(items, label)
            if any(x["node"] in used for x in targets):
                return rk.blocked(run, "target_reused", "同一个文字节点被多条修正记录选中")
            used.update(x["node"] for x in targets)
            plan = labelmod.layout_label(label, targets, spec["language_mode"],
                                         spec["rules"], canvas)
        except labelmod.LabelError as exc:
            return rk.blocked(run, exc.code, exc.detail)
        plans.append(plan)
        plan["source_indices"] = [indices[item["node"]] for item in targets]
    run.log("preflight.ok", labels=len(plans))

    styled = copy.deepcopy(tree)
    labelmod.apply_labels(styled, plans, spec["rules"])
    svg_path = os.path.join(out_arg, "figure.svg")
    S.save(styled, svg_path)
    run.add_output(svg_path, "figure_svg", "修正文字后的可编辑 SVG")

    png_path = os.path.join(out_arg, "preview.png")
    try:
        warnings = S.render_png(styled, png_path)
        run.add_output(png_path, "figure_png", "PNG 预览")
    except Exception as exc:
        run.issue("preview_failed", "PNG 预览渲染失败: %s" % exc)
        warnings = []

    audit = {
        "schema": "label-audit/1",
        "case_id": run.case_id,
        "language_mode": spec["language_mode"],
        "source_figure": os.path.basename(spec["figure"]),
        "canvas": [round(canvas[0], 1), round(canvas[1], 1)],
        "rules": spec["rules"],
        "labels": [labelmod.audit_entry(plan) for plan in plans],
        "untouched": "除上述标签外，图形几何与其他文字未改动",
    }
    audit_path = os.path.join(out_arg, "label_audit.json")
    rk.write_json(audit_path, audit)
    run.add_output(audit_path, "label_audit", "逐标签核对结果（原文/渲染行/字号/包围盒）")

    if warnings:
        run.note("栅格化器跳过的元素: %s" % ", ".join(sorted(set(warnings))[:6]))
    if not S.font_report().get("cjk_available"):
        run.issue("cjk_font_missing", "未找到中文字体，PNG 预览里的中文可能显示方框", "warning")

    results = checksmod.run_checks(spec, out_arg)
    for item in results:
        run.check(item["id"], item["name"], item["pass"], item["evidence"], item["dimension"])
    failed = [item for item in results if not item["pass"]]
    for item in failed:
        run.issue("check_failed:%s" % item["id"], item["name"], "error")

    status = "success" if not failed else "partial"
    print("case=%s mode=%s labels=%d checks=%d failed=%d status=%s"
          % (run.case_id, spec["language_mode"], len(plans), len(results), len(failed), status))
    for item in failed:
        print("  FAIL %-24s %s" % (item["id"], item["name"]))
    return run.finish(status)


if __name__ == "__main__":
    sys.exit(main())
