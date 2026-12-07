#!/usr/bin/env python3
"""系列图的素材与风格统一 —— 入口脚本（确定性转换，不调用任何模型）。

用法：
    python3 scripts/main.py --case <case.json|目录> --out <输出目录>
    python3 scripts/main.py <case.json|目录> <输出目录>
    python3 scripts/main.py --case ... --out ... --profile style_profile.json

退出码：0 成功 / 1 部分成功（有机检项未过）/ 2 无法处理（blocked，写明缺什么）/ 3 参数错误。
任何情况下都会写 <out>/result.json。
"""
from __future__ import annotations

import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import checks as checksmod
import resultkit as rk
import spec as specmod
import style as stylemod
import svgcore as S

SKILL = "series-style-unifier"
VERSION = "1.0.0"


def parse_args(argv):
    parser = argparse.ArgumentParser(add_help=True, description="系列图风格统一（SVG 外观重写 + PNG 预览）")
    parser.add_argument("case", nargs="?", help="case.json 路径或包含 case.json 的目录")
    parser.add_argument("out", nargs="?", help="输出目录")
    parser.add_argument("--case", dest="case_opt", help="同 case 位置参数")
    parser.add_argument("--out", dest="out_opt", help="同 out 位置参数")
    parser.add_argument("--profile", default=None, help="复用已确认的 style_profile.json")
    parser.add_argument("--strict-color", action="store_true",
                        help="禁止中性灰容差，仅接受调色板内颜色")
    parser.add_argument("--no-png", action="store_true", help="跳过 PNG 预览（不推荐，交付会不完整）")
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
        spec, case_path, base = specmod.load_case(case_arg)
    except specmod.SpecError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    run.case_id = spec["case_id"] or os.path.splitext(os.path.basename(case_path))[0]
    run.case_id_source = "case.json" if spec["case_id"] else "case_filename"
    run.log("case.loaded", path=case_path, figures=len(spec["figures"]),
            roles=len(spec["required_objects"]))

    try:
        if args.profile:
            profile = stylemod.profile_from_file(args.profile)
            run.log("profile.reuse", path=args.profile, profile_id=profile.get("profile_id"))
            spec = stylemod.spec_from_profile(spec, profile)
            profile = stylemod.resolve_profile(spec, S.font_report())
            run.note("本次沿用已确认的 style profile：%s" % args.profile)
        else:
            profile = stylemod.resolve_profile(spec, S.font_report())
        stylemod.validate_bindings(spec)
    except specmod.SpecError as exc:
        return rk.blocked(run, exc.code, exc.detail)
    except (OSError, ValueError) as exc:
        return rk.blocked(run, "profile_invalid", "复用 profile 读取失败: %s" % exc)

    missing_files = [fig["path"] for fig in spec["figures"] if not os.path.isfile(fig["path"])]
    if missing_files:
        return rk.blocked(run, "figure_missing", "找不到图稿文件: %s" % ", ".join(missing_files))
    non_vector = [fig["path"] for fig in spec["figures"] if not fig["path"].lower().endswith(".svg")]
    if non_vector:
        return rk.blocked(
            run, "figure_not_vector",
            "以下图稿不是 SVG，本 Skill 只做矢量外观重写（位图无法保证内容不变）: %s"
            % ", ".join(non_vector))

    figures_dir = rk.ensure_dir(os.path.join(out_arg, "figures"))
    preview_dir = rk.ensure_dir(os.path.join(out_arg, "previews"))

    out_trees = {}
    change_report = []
    raster_warnings = []
    for fig in spec["figures"]:
        fig_id = fig["id"]
        try:
            tree = S.load(fig["path"])
        except Exception as exc:
            run.issue("figure_unparsable", "%s 无法解析: %s" % (fig["path"], exc))
            continue
        styled = copy.deepcopy(tree)
        changes = stylemod.apply_style(styled, profile, fig_id)
        path_svg = specmod.out_paths(out_arg, fig_id)["svg"]
        S.save(styled, path_svg)
        run.add_output(path_svg, "figure_svg", "统一风格后的可编辑 SVG")
        out_trees[fig_id] = styled
        change_report.append({
            "figure": fig_id,
            "source": os.path.basename(fig["path"]),
            "attribute_changes": len(changes),
            "changes": changes,
        })
        run.log("figure.styled", id=fig_id, changes=len(changes))
        if not args.no_png:
            path_png = specmod.out_paths(out_arg, fig_id)["png"]
            try:
                warnings = S.render_png(styled, path_png, background=profile["background"])
                raster_warnings.extend("%s:%s" % (fig_id, w) for w in warnings)
                run.add_output(path_png, "figure_png", "PNG 预览（由包内栅格化器渲染）")
            except Exception as exc:
                run.issue("preview_failed", "%s 预览渲染失败: %s" % (fig_id, exc))

    if not out_trees:
        return rk.blocked(run, "no_figure_written", "没有任何图稿被成功写出，无法交付")

    asset_map = stylemod.build_asset_map(spec, profile, out_trees)
    profile_path = os.path.join(out_arg, "style_profile.json")
    rk.write_json(profile_path, profile)
    run.add_output(profile_path, "style_profile", "可复用的样式配置（tokens + 绑定）")
    asset_map_path = os.path.join(out_arg, "asset_map.json")
    rk.write_json(asset_map_path, asset_map)
    run.add_output(asset_map_path, "asset_map", "对象-素材-图稿的对应关系")
    change_path = os.path.join(out_arg, "change_report.json")
    rk.write_json(change_path, {"schema": "series-change-report/1",
                                "profile_id": profile["profile_id"],
                                "figures": change_report})
    run.add_output(change_path, "change_report", "逐元素属性改动清单")

    if raster_warnings:
        run.note("栅格化器跳过了不支持的 SVG 子集元素: %s" % ", ".join(sorted(set(raster_warnings))[:8]))
    if not S.font_report().get("cjk_available"):
        run.issue("cjk_font_missing", "未找到中文字体，含中文的预览可能显示为方框", "warning")

    results = checksmod.run_checks(spec, profile, out_arg, strict_color=args.strict_color)
    for item in results:
        run.check(item["id"], item["name"], item["pass"], item["evidence"], item["dimension"])

    failed = [item for item in results if not item["pass"]]
    for item in failed:
        run.issue("check_failed:%s" % item["id"], item["name"], "error")

    status = "success" if not failed else "partial"
    print("case=%s figures=%d checks=%d failed=%d status=%s"
          % (run.case_id, len(out_trees), len(results), len(failed), status))
    for item in failed:
        print("  FAIL %-24s %s" % (item["id"], item["name"]))
    return run.finish(status)


if __name__ == "__main__":
    sys.exit(main())
