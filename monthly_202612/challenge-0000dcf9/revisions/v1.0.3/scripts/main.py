#!/usr/bin/env python3
"""局部修改与连续版本保护 —— 入口脚本（像素级确定性编辑，不调用模型）。

用法：
    python3 scripts/main.py --case <case.json|目录> --out <输出目录>

每轮严格基于 case 指定的底图版本；改完把保护区域从底图整块贴回；
每轮产出结果图、改动前后对照、差异图和编辑记录。
底图版本对不上时直接 blocked（选错底图会丢掉前面已确认的修改，不能靠猜）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import checks as checksmod
import pixels as pixelmod
import resultkit as rk
import spec as specmod
import svgcore as S

SKILL = "local-edit-guard"
VERSION = "1.0.3"


def sha(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args(argv):
    parser = argparse.ArgumentParser(description="局部修改与连续版本保护")
    parser.add_argument("case", nargs="?")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--case", dest="case_opt")
    parser.add_argument("--out", dest="out_opt")
    parser.add_argument("--background", default="#FFFFFF", help="底图背景色（用于计算对象覆盖率）")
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
        spec, case_path, _ = specmod.load_case(case_arg)
    except specmod.LocalEditError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    run.case_id = spec["case_id"] or os.path.splitext(os.path.basename(case_path))[0]
    run.case_id_source = "case.json" if spec["case_id"] else "case_filename"
    run.log("case.loaded", path=case_path, rounds=len(spec["rounds"]),
            base_version=spec["base_version"])

    known: dict = {}
    for version in spec["versions"]:
        if version["path"]:
            known[version["id"]] = version["path"]
    if spec["base_version"] not in known:
        return rk.blocked(
            run, "unknown_base_version",
            "起始版本 %r 没有对应的图稿文件；已知版本: %s"
            % (spec["base_version"], ", ".join(sorted(known)) or "无"))

    versions_dir = rk.ensure_dir(os.path.join(out_arg, "versions"))
    before_dir = rk.ensure_dir(os.path.join(out_arg, "before_after"))
    diff_dir = rk.ensure_dir(os.path.join(out_arg, "diff"))

    try:
        base_image = pixelmod.load_raster(known[spec["base_version"]],
                                          background=args.background)
    except specmod.LocalEditError as exc:
        return rk.blocked(run, exc.code, exc.detail)

    # ---- 预检：先把所有轮次的底图/区域/参数校验一遍，任何一项不合格就不动手 ----
    plan = []
    preflight_last = spec["base_version"]
    canvases = {spec["base_version"]: base_image}
    preflight_known = dict(known)
    preflight_current = spec["base_version"]
    for rnd in spec["rounds"]:
        label = "round %s" % rnd["number"]
        if rnd["base"] not in preflight_known:
            return rk.blocked(run, "unknown_base_version",
                              "%s 指定的底图 %r 不存在；已知版本: %s"
                              % (label, rnd["base"], ", ".join(sorted(preflight_known))))
        if preflight_last and rnd["base"] != preflight_last and rnd["mode"] != "independent":
            return rk.blocked(
                run, "stale_base_version",
                "%s 用的是 %r，但上一轮已确认的结果是 %r。继续改会丢掉前面的修改；"
                "如确实要从旧版本另开分支，请在用例里写 mode=independent"
                % (label, rnd["base"], preflight_last))
        if rnd["base"] not in canvases:
            try:
                canvases[rnd["base"]] = pixelmod.load_raster(known[rnd["base"]], background=args.background)
            except specmod.LocalEditError as exc:
                return rk.blocked(run, exc.code, label + ": " + exc.detail)
        image = canvases[rnd["base"]]
        canvases[rnd["output_id"]] = image
        try:
            target_px = specmod.validate_region(rnd["target"]["region"], image.size,
                                                "%s target" % label)
            protect_px = [{"name": item["name"],
                           "region_px": specmod.validate_region(
                               item["region"], image.size, "%s protect:%s" % (label, item["name"]))}
                          for item in rnd["protect"]]
        except specmod.LocalEditError as exc:
            return rk.blocked(run, exc.code, exc.detail)
        change = dict(rnd["change"])
        if change["type"] == "asset_replace":
            asset = change.get("asset")
            if asset and not os.path.isabs(str(asset)):
                change["asset"] = os.path.normpath(os.path.join(spec["base_dir"], str(asset)))
            if not change.get("asset") or not os.path.isfile(str(change["asset"])):
                return rk.blocked(run, "asset_missing",
                                  "%s 的 asset_replace 素材不存在: %r" % (label, change.get("asset")))
        plan.append({"round": rnd, "image": image, "target_px": target_px,
                     "protect_px": protect_px, "change": change})
        preflight_known[rnd["output_id"]] = os.path.join(versions_dir,
                                                         "%s.png" % rnd["output_id"])
        preflight_last = rnd["output_id"]
        preflight_current = rnd["output_id"]
    run.log("preflight.ok", rounds=len(plan))

    chain = [{"version": spec["base_version"], "path": known[spec["base_version"]],
              "sha256": sha(known[spec["base_version"]]), "parent": None, "kind": "source"}]
    for source in sorted(set(x["round"]["base"] for x in plan) & set(known) - {spec["base_version"]}):
        chain.append({"version": source, "path": known[source], "parent": None,
                      "sha256": sha(known[source]), "kind": "source"})
    log_rounds = []
    current_id = spec["base_version"]
    current_image = base_image

    for item in plan:
        rnd = item["round"]
        if rnd["base"] == current_id:
            base_image = current_image
        else:
            try:
                base_image = pixelmod.load_raster(known[rnd["base"]], background=args.background)
            except specmod.LocalEditError as exc:
                return rk.blocked(run, exc.code, "round %s: %s" % (rnd["number"], exc.detail))
        target_px = item["target_px"]
        protect_px = item["protect_px"]
        change = item["change"]
        label = "round %s" % rnd["number"]
        try:
            applied = pixelmod.apply_change(base_image, change, target_px,
                                            background=args.background)
        except specmod.LocalEditError as exc:
            return rk.blocked(run, exc.code, "%s: %s" % (label, exc.detail))

        edited = applied["image"]
        edited, restored = pixelmod.restore_protected(edited, base_image, protect_px)

        out_path = os.path.join(versions_dir, "%s.png" % rnd["output_id"])
        edited.save(out_path, "PNG", optimize=True)
        run.add_output(out_path, "edited_version", "第 %s 轮结果图（底图: %s）"
                       % (rnd["number"], rnd["base"]))

        before_after = pixelmod.make_before_after(
            base_image, edited, "round %s (%s)" % (rnd["number"], change["type"]),
            base_label=rnd["base"])
        ba_path = os.path.join(before_dir, "%s.png" % rnd["output_id"])
        before_after.save(ba_path, "PNG", optimize=True)
        run.add_output(ba_path, "before_after", "修改前后对照（左底图 / 右结果）")

        diff_image, diff_count = pixelmod.make_diff(base_image, edited)
        diff_path = os.path.join(diff_dir, "%s.png" % rnd["output_id"])
        diff_image.save(diff_path, "PNG", optimize=True)
        run.add_output(diff_path, "diff_mask", "差异图（被改动像素标红，%d px）" % diff_count)

        mean_changed, changed_pixels = checksmod._mean_of_changed(base_image, edited, target_px)
        record = {
            "round": rnd["number"],
            "base_version": rnd["base"],
            "base_sha256": sha(known[rnd["base"]]),
            "output_version": rnd["output_id"],
            "result_sha256": sha(out_path),
            "target": {"region": list(target_px), "role": rnd["target"]["role"]},
            "change": {k: v for k, v in change.items() if k != "asset"},
            "protected": [{"name": item["name"], "box": list(item["region_px"])}
                          for item in protect_px],
            "changed_pixels_in_target": changed_pixels,
            "mean_changed_color": None if mean_changed is None
            else [round(v, 1) for v in mean_changed],
            "diff_pixels_total": diff_count,
            "note": rnd["note"],
            "files": {"result": os.path.relpath(out_path, out_arg),
                      "before_after": os.path.relpath(ba_path, out_arg),
                      "diff": os.path.relpath(diff_path, out_arg)},
        }
        log_rounds.append(record)
        chain.append({"version": rnd["output_id"], "path": out_path,
                      "sha256": record["result_sha256"], "parent": rnd["base"],
                      "kind": "edited"})
        known[rnd["output_id"]] = out_path
        current_id = rnd["output_id"]
        current_image = edited
        run.log("round.done", round=rnd["number"], type=change["type"],
                changed=changed_pixels, protected=len(protect_px))

    log_path = os.path.join(out_arg, "edit_log.json")
    rk.write_json(log_path, {
        "schema": "local-edit-log/1",
        "case_id": run.case_id,
        "start_version": spec["base_version"],
        "background": args.background,
        "rounds": log_rounds,
        "protect_policy": "每轮改完把保护区整块从底图贴回，再由 checks 逐像素复核",
    })
    run.add_output(log_path, "edit_log", "逐轮修改记录（底图 sha、区域、改动像素、对照图）")

    chain_path = os.path.join(out_arg, "version_chain.json")
    rk.write_json(chain_path, {"schema": "version-chain/1", "case_id": run.case_id,
                               "nodes": chain, "head": chain[-1]["version"]})
    run.add_output(chain_path, "version_chain", "版本链（谁基于谁，sha 可核）")

    if not S.font_report().get("cjk_available"):
        run.issue("cjk_font_missing", "未找到中文字体，对照图上的中文标注可能显示方框", "warning")

    results = checksmod.run_checks(spec, out_arg)
    for item in results:
        run.check(item["id"], item["name"], item["pass"], item["evidence"], item["dimension"])
    failed = [item for item in results if not item["pass"]]
    for item in failed:
        run.issue("check_failed:%s" % item["id"], item["name"], "error")

    status = "success" if not failed else "partial"
    print("case=%s rounds=%d checks=%d failed=%d head=%s status=%s"
          % (run.case_id, len(spec["rounds"]), len(results), len(failed),
             chain[-1]["version"], status))
    for item in failed:
        print("  FAIL %-24s %s" % (item["id"], item["name"]))
    return run.finish(status)


if __name__ == "__main__":
    sys.exit(main())
