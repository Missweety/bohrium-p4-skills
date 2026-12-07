#!/usr/bin/env python3
"""关系图的箭头校正与版面重排 —— 入口脚本（确定性重排，不调用模型）。

用法：
    python3 scripts/main.py --case <case.json|目录> --out <输出目录>
    python3 scripts/main.py --case ... --out ... --orientation vertical|horizontal

关系清单是唯一事实来源；脚本按它重排节点、重画连线、重放箭头，
再用几何方式自检"起点落在哪个节点、尖端落在哪个节点"。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import checks as checksmod
import graph as graphmod
import resultkit as rk
import svgcore as S

SKILL = "relation-layout-fixer"
VERSION = "1.0.0"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="关系图箭头校正与版面重排")
    parser.add_argument("case", nargs="?", help="case.json 或包含它的目录")
    parser.add_argument("out", nargs="?", help="输出目录")
    parser.add_argument("--case", dest="case_opt")
    parser.add_argument("--out", dest="out_opt")
    parser.add_argument("--orientation", choices=["vertical", "horizontal"],
                        help="覆盖 case 里的目标版面要求")
    parser.add_argument("--canvas", nargs=2, type=float, metavar=("W", "H"),
                        help="覆盖画布尺寸")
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
        spec, case_path, _ = graphmod.load_case(case_arg)
    except graphmod.GraphError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    run.case_id = spec["case_id"] or os.path.splitext(os.path.basename(case_path))[0]
    run.case_id_source = "case.json" if spec["case_id"] else "case_filename"
    run.log("case.loaded", path=case_path, nodes=len(spec["nodes"]),
            relations=len(spec["relations"]))

    if args.orientation:
        spec["layout"]["orientation"] = args.orientation
        spec["layout"]["reverse"] = False
        run.note("命令行覆盖版面方向为 %s" % args.orientation)
    if args.canvas:
        spec["layout"]["canvas"] = [args.canvas[0], args.canvas[1]]
        run.note("命令行覆盖画布为 %dx%d" % (args.canvas[0], args.canvas[1]))

    try:
        plan = graphmod.build(spec)
    except graphmod.GraphError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    tree = graphmod.emit_svg(spec, plan)
    svg_path = os.path.join(out_arg, "relation_graph.svg")
    S.save(tree, svg_path)
    run.add_output(svg_path, "relation_svg", "重排后的关系图（可编辑矢量）")

    png_path = os.path.join(out_arg, "relation_graph.png")
    try:
        warnings = S.render_png(tree, png_path, background=spec["layout"]["background"])
        run.add_output(png_path, "relation_png", "PNG 预览（包内栅格化器渲染）")
    except Exception as exc:
        run.issue("preview_failed", "PNG 预览渲染失败: %s" % exc)

    audit = graphmod.build_audit(spec, plan)
    audit_path = os.path.join(out_arg, "relation_audit.json")
    rk.write_json(audit_path, audit)
    run.add_output(audit_path, "relation_audit", "逐条关系的端点/方向核对结果")

    corrections = spec.get("corrections") or []
    revision = {
        "schema": "relation-revision/1",
        "case_id": run.case_id,
        "target_orientation": spec["layout"]["orientation"],
        "reverse": spec["layout"]["reverse"],
        "canvas": [round(plan["canvas"][0], 1), round(plan["canvas"][1], 1)],
        "node_count": len(spec["nodes"]),
        "relation_count": len(spec["relations"]),
        "layers": [[nid for nid in group] for group in plan["layers"]],
        "declared_corrections": corrections,
        "applied": [{
            "relation_id": edge["id"],
            "from": edge["from"],
            "to": edge["to"],
            "arrow": edge["arrow"],
            "action": "rerouted_as_back_edge" if edge["back_edge"] else "orthogonal_route",
            "label_kept": edge["label"] or None,
        } for edge in plan["edges"]],
        "unchanged": ["节点数量", "节点标签文字", "关系条数与方向"],
        "notes": [
            "节点与标签只做位置重排，不删改内容；无法在给定画布内放下时直接 blocked。",
            "关系清单是唯一事实来源，本脚本不新增/不推断任何关系。",
        ],
    }
    revision_path = os.path.join(out_arg, "revision_log.json")
    rk.write_json(revision_path, revision)
    run.add_output(revision_path, "revision_log", "本节修改说明（改了什么、没改什么）")

    if warnings:
        run.note("栅格化器跳过的元素: %s" % ", ".join(sorted(set(warnings))[:6]))
    if not S.font_report().get("cjk_available"):
        run.issue("cjk_font_missing", "未找到中文字体，中文标签的 PNG 预览可能显示方框", "warning")

    results = checksmod.run_checks(spec, out_arg)
    for item in results:
        run.check(item["id"], item["name"], item["pass"], item["evidence"], item["dimension"])
    failed = [item for item in results if not item["pass"]]
    for item in failed:
        run.issue("check_failed:%s" % item["id"], item["name"], "error")

    status = "success" if not failed else "partial"
    print("case=%s nodes=%d relations=%d layers=%d checks=%d failed=%d status=%s"
          % (run.case_id, len(spec["nodes"]), len(spec["relations"]),
             len(plan["layers"]), len(results), len(failed), status))
    for item in failed:
        print("  FAIL %-24s %s" % (item["id"], item["name"]))
    return run.finish(status)


if __name__ == "__main__":
    sys.exit(main())
