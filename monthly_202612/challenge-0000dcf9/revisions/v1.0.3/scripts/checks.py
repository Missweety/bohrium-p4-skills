"""checks — 局部修改与连续版本保护的机检项（全部从 PNG 像素重算）。

做法：从 case 的起始版本开始，按轮次顺序自己重建版本链，
再逐轮比较"本轮结果 vs 它的底图"：
  * 目标区域内必须有变化，且颜色接近要求；
  * 保护区域必须逐像素等于底图；
  * 目标+保护之外必须逐像素等于底图；
  * 此前各轮的改动区域在当前结果里仍然保留。
不读 edit_log 的自述，只拿它做对账。
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

import pixels as pixelmod
import spec as specmod


def _sha(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(path: str):
    """底图可能是 SVG（夹具）或 PNG（真实用例），统一走 load_raster。"""
    try:
        return pixelmod.load_raster(path)
    except Exception:
        return None


def _mean_of_changed(base: Image.Image, result: Image.Image, region) -> Tuple[Any, int]:
    x, y, w, h = region
    bp, rp = base.load(), result.load()
    changed = []
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if bp[xx, yy] != rp[xx, yy]:
                changed.append(rp[xx, yy])
    if not changed:
        return None, 0
    n = float(len(changed))
    return (sum(p[0] for p in changed) / n,
            sum(p[1] for p in changed) / n,
            sum(p[2] for p in changed) / n), len(changed)


def run_checks(spec: Dict[str, Any], outdir: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []

    # 重建版本链：起始版本 -> 每轮输出
    version_paths: Dict[str, str] = {}
    for version in spec["versions"]:
        if version["path"]:
            version_paths[version["id"]] = version["path"]
    chain: List[Dict[str, Any]] = []
    current_id = spec["base_version"]
    current_path = version_paths.get(current_id)
    chain_ok = current_path is not None

    target_issues: List[Dict[str, Any]] = []
    protect_issues: List[Dict[str, Any]] = []
    outside_issues: List[Dict[str, Any]] = []
    inherit_issues: List[Dict[str, Any]] = []
    size_issues: List[Dict[str, Any]] = []
    previous_regions: List[Dict[str, Any]] = []
    round_detail: List[Dict[str, Any]] = []

    history = {}
    for rnd in spec["rounds"]:
        if rnd["base"] != current_id and rnd.get("mode") != "independent":
            chain_ok = False
        current_path = version_paths.get(rnd["base"])
        previous_regions = list(history.get(rnd["base"], []))
        out_path = os.path.join(outdir, "versions", "%s.png" % rnd["output_id"])
        detail: Dict[str, Any] = {"round": rnd["number"], "output_id": rnd["output_id"],
                                  "base_version": rnd["base"], "result_file": out_path}
        if not os.path.isfile(out_path):
            detail["error"] = "result_missing"
            target_issues.append(dict(detail))
            round_detail.append(detail)
            continue
        result = _load(out_path)
        if result is None:
            detail["error"] = "result_unreadable"
            target_issues.append(dict(detail))
            round_detail.append(detail)
            continue
        if current_path is None or not os.path.isfile(current_path):
            detail["error"] = "base_missing"
            chain_ok = False
            target_issues.append(dict(detail))
            round_detail.append(detail)
            continue
        base = _load(current_path)
        if base is None:
            detail["error"] = "base_unreadable"
            target_issues.append(dict(detail))
            round_detail.append(detail)
            continue
        if base.size != result.size:
            size_issues.append({"round": rnd["number"], "base": list(base.size),
                                "result": list(result.size)})

        target_px = specmod.validate_region(rnd["target"]["region"], base.size, "target")
        protect_px = []
        for item in rnd["protect"]:
            try:
                protect_px.append({"name": item["name"],
                                   "region_px": specmod.validate_region(
                                       item["region"], base.size, "protect:%s" % item["name"])})
            except specmod.LocalEditError as exc:
                protect_issues.append({"round": rnd["number"], "error": exc.code,
                                       "detail": exc.detail})

        mean_after, changed = _mean_of_changed(base, result, target_px)
        area = target_px[2] * target_px[3]
        detail.update({"target_region": list(target_px), "changed_pixels": changed,
                       "changed_ratio": round(changed / float(area), 4),
                       "mean_changed_color": None if mean_after is None
                       else [round(v, 1) for v in mean_after]})
        if changed < max(12, int(area * 0.01)):
            target_issues.append({"round": rnd["number"], "error": "target_unchanged",
                                  "changed_pixels": changed, "region_area": area})

        change = rnd["change"]
        if change["type"] in ("fill_color", "replace_color") and mean_after is not None:
            want = pixelmod.S.parse_color(change.get("value"))
            if want is not None:
                dist = sum((a - b) ** 2 for a, b in zip(mean_after, want)) ** 0.5
                detail["color_distance"] = round(dist, 1)
                if dist > 70:
                    target_issues.append({"round": rnd["number"], "error": "color_off_target",
                                          "distance": round(dist, 1),
                                          "want": pixelmod.S.hex_color(want),
                                          "got_mean": detail["mean_changed_color"]})

        for item in protect_px:
            identical = pixelmod.regions_identical(base, result, item["region_px"])
            detail.setdefault("protect", []).append({"name": item["name"],
                                                     "identical": identical,
                                                     "box": list(item["region_px"])})
            if not identical:
                protect_issues.append({"round": rnd["number"], "protected": item["name"],
                                       "error": "protected_region_changed"})

        keep = [target_px] + [item["region_px"] for item in protect_px]
        outside = pixelmod.outside_diff_count(base, result, keep)
        detail["outside_changed_pixels"] = outside
        if outside > 0:
            outside_issues.append({"round": rnd["number"], "changed_pixels": outside})

        # 此前各轮的目标区域应仍然保留本轮的改动效果
        for previous in previous_regions:
            before_mean = previous["mean"]
            now_mean, _ = _mean_of_changed(previous["base_image"], result, previous["region"])
            if before_mean is None or now_mean is None:
                continue
            drift = sum((a - b) ** 2 for a, b in zip(before_mean, now_mean)) ** 0.5
            if drift > 40:
                inherit_issues.append({"round": rnd["number"],
                                       "earlier_round": previous["round"],
                                       "drift": round(drift, 1)})

        if mean_after is not None:
            previous_regions.append({"round": rnd["number"], "region": target_px,
                                     "mean": mean_after, "base_image": base})
        chain.append({"output_id": rnd["output_id"], "path": out_path,
                      "sha256": _sha(out_path)})
        current_path = out_path
        current_id = rnd["output_id"]
        history[current_id] = list(previous_regions)
        version_paths[current_id] = out_path
        round_detail.append(detail)

    results.append({
        "id": "target_changed",
        "name": "指定区域确实按要求的颜色/材质/形状改好",
        "dimension": "target_edit",
        "pass": not target_issues,
        "evidence": {"issues": target_issues[:10], "rounds": round_detail},
    })
    results.append({
        "id": "protected_intact",
        "name": "保护范围内的内容逐像素保持原样",
        "dimension": "protection",
        "pass": not protect_issues,
        "evidence": {"issues": protect_issues[:10],
                     "protected_boxes": [d.get("protect") for d in round_detail]},
    })
    results.append({
        "id": "outside_untouched",
        "name": "目标与保护区域之外没有被改动",
        "dimension": "protection",
        "pass": not outside_issues,
        "evidence": {"issues": outside_issues[:10],
                     "per_round": {d["round"]: d.get("outside_changed_pixels") for d in round_detail}},
    })
    results.append({
        "id": "version_inheritance",
        "name": "每轮都基于指定底图，且保留此前已确认的修改",
        "dimension": "version_chain",
        "pass": chain_ok and not inherit_issues and len(chain) == len(spec["rounds"]),
        "evidence": {"chain": chain, "drift_issues": inherit_issues[:10],
                     "start_version": spec["base_version"]},
    })
    results.append({
        "id": "canvas_consistent",
        "name": "各版本图幅一致（局部修改不改变画布）",
        "dimension": "delivery",
        "pass": not size_issues,
        "evidence": {"issues": size_issues},
    })

    # 交付物：改动前后对照图 + 修改记录
    deliver_issues: List[Dict[str, Any]] = []
    for rnd in spec["rounds"]:
        before_after = os.path.join(outdir, "before_after", "%s.png" % rnd["output_id"])
        if not os.path.isfile(before_after):
            deliver_issues.append({"round": rnd["number"], "error": "before_after_missing"})
        else:
            image = _load(before_after)
            if image is None:
                deliver_issues.append({"round": rnd["number"], "error": "before_after_unreadable"})
    log_path = os.path.join(outdir, "edit_log.json")
    log_evidence: Dict[str, Any] = {"exists": os.path.isfile(log_path)}
    if os.path.isfile(log_path):
        try:
            with open(log_path, "r", encoding="utf-8") as handle:
                log = json.load(handle)
            rounds_logged = {item["round"]: item for item in log.get("rounds", [])}
            for item in chain:
                match = next((r for r in rounds_logged.values()
                              if r.get("output_version") == item["output_id"]), None)
                if match is None:
                    deliver_issues.append({"output": item["output_id"],
                                           "error": "not_in_edit_log"})
                elif match.get("result_sha256") != item["sha256"]:
                    deliver_issues.append({"output": item["output_id"],
                                           "error": "sha_mismatch_with_log",
                                           "log": match.get("result_sha256"),
                                           "actual": item["sha256"]})
            log_evidence["rounds"] = len(rounds_logged)
        except Exception as exc:
            deliver_issues.append({"error": "edit_log_unreadable", "detail": str(exc)})
    else:
        deliver_issues.append({"error": "edit_log_missing"})
    results.append({
        "id": "deliverables",
        "name": "修改前后对照、修改记录与实际产物一致",
        "dimension": "delivery",
        "pass": not deliver_issues,
        "evidence": {"issues": deliver_issues[:10], "edit_log": log_evidence},
    })
    return results
