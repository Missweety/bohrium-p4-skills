#!/usr/bin/env python3
"""按 eval/rubric.json 独立复算一次正例产物，给出 pass/fail 与证据位置。

  python3 eval/metrics.py [--dir examples/_out/positive]

只读：不 import scripts/*.py，不修改产物，不联网。
输出 {"checks":[{"id","pass","evidence"}],"all_pass":bool}；全过退出码 0，否则 1。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIR = os.path.join(ROOT, "examples", "_out", "positive")
MIN_PNG_BYTES = 8 * 1024
MAX_SIDE_PX = 2750


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    base = os.path.normpath(args.dir)
    out = os.path.join(base, "output")
    work = os.path.join(base, "work")
    source = os.path.join(base, "case", "data.csv")
    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        add("result_present", False, "缺少 %s" % result_path)
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1
    result = load(result_path)
    metrics = result.get("metrics") or {}

    add("result_status", result.get("status") == "ok",
        "result.json:status=%r（期望 ok）" % result.get("status"))

    contract = load(os.path.join(work, "contract.json")).get("contract") or {}
    names = contract.get("fields") if isinstance(contract, dict) else None
    names = names if isinstance(names, list) else []
    missing = [n for n in names if result.get(n) is None]
    add("contract_fields", bool(names) and not missing,
        "work/contract.json:fields=%s；result.json 缺 %s" % (names, missing or "无"))

    add("case_id_consistency", result.get("case_id") == "synth-fig-001",
        "result.json:case_id=%r（夹具 case_id=synth-fig-001）" % result.get("case_id"))

    png = os.path.join(out, "figure.png")
    if os.path.exists(png):
        size = os.path.getsize(png)
        dims = png_size(png)
        add("figure_png_valid",
            size >= MIN_PNG_BYTES and dims is not None
            and max(dims) <= MAX_SIDE_PX,
            "figure.png=%d 字节，像素=%r，上限单边 %d" % (size, dims, MAX_SIDE_PX))
        exported = (metrics.get("exports") or [{}])[0]
        recorded_w = exported.get("width_px") or 0
        drift = abs(recorded_w - dims[0]) / max(dims[0], 1) if dims else 1.0
        add("png_meta_matches_file",
            dims is not None and drift <= 0.02
            and exported.get("dpi") == metrics.get("dpi"),
            "result.metrics.exports[0].width_px=%r vs PNG 实测 %r（偏差 %.2f%%，容差 2%%，"
            "tight bbox 会造成几像素差）；dpi=%r"
            % (recorded_w, dims[0] if dims else None, drift * 100, exported.get("dpi")))
    else:
        add("figure_png_valid", False, "缺少 %s" % png)
        add("png_meta_matches_file", False, "缺少 %s" % png)

    svg = os.path.join(out, "figure.svg")
    if os.path.exists(svg):
        text = open(svg, encoding="utf-8", errors="replace").read()
        add("figure_svg_vector", "<svg" in text and ("<text" in text or "<path" in text),
            "figure.svg=%d 字节，含 <svg>=%s，含可编辑文本/路径=%s"
            % (len(text), "<svg" in text, "<text" in text or "<path" in text))
    else:
        add("figure_svg_vector", False, "缺少 %s" % svg)

    add("dpi_at_least_300", metrics.get("dpi", 0) >= 300,
        "metrics.dpi=%r" % metrics.get("dpi"))

    caption_check = metrics.get("caption_check") or {}
    add("caption_complete",
        bool(caption_check) and all(v is True for v in caption_check.values()),
        "metrics.caption_check=%r" % caption_check)
    caption_path = os.path.join(out, "caption.md")
    caption = open(caption_path, encoding="utf-8").read() if os.path.exists(caption_path) else ""
    add("caption_mentions_n_and_unit",
        bool(caption) and re.search(r"n\s*=", caption) is not None,
        "caption.md 含样本量=%s，长度=%d" % (bool(re.search(r"n\s*=", caption)), len(caption)))

    element_map = result.get("element_map")
    element_ok = isinstance(element_map, list) and len(element_map) >= 1 and all(
        isinstance(e, dict) and e.get("element") and e.get("source_column")
        and e.get("value") is not None for e in element_map)
    add("element_map_fields", element_ok,
        "element_map=%d 条，每条含 element/source_column/value=%s"
        % (len(element_map) if isinstance(element_map, list) else 0, element_ok))

    elems_path = os.path.join(out, "figure_elements.csv")
    if os.path.exists(elems_path) and os.path.exists(source):
        with open(elems_path, encoding="utf-8-sig", newline="") as f:
            erows = list(csv.DictReader(f))
        with open(source, encoding="utf-8-sig", newline="") as f:
            raw = list(csv.DictReader(f))
        groups = {}
        for r in raw:
            try:
                groups.setdefault(r.get("treatment", ""), []).append(float(r.get("biomass")))
            except (TypeError, ValueError):
                continue
        bad = []
        for r in erows:
            g = r.get("filter", "").split("==")[-1].strip()
            vals = groups.get(g) or []
            if not vals:
                bad.append("%s: 组不在源表" % r.get("element"))
                continue
            mean = sum(vals) / len(vals)
            if abs(float(r["value"]) - mean) > 0.02 or int(r["n"]) != len(vals):
                bad.append("%s: value %s vs 重算 %.4f (n=%d)"
                           % (r.get("element"), r.get("value"), mean, len(vals)))
        add("element_values_recompute", not bad,
            "figure_elements.csv 逐条用源表重算 mean/n；不一致=%s" % (bad or "无"))
        add("element_map_matches_csv",
            isinstance(element_map, list) and len(element_map) == len(erows),
            "element_map=%d vs figure_elements.csv=%d"
            % (len(element_map) if isinstance(element_map, list) else 0, len(erows)))
    else:
        add("element_values_recompute", False, "缺少 %s" % elems_path)
        add("element_map_matches_csv", False, "缺少 %s" % elems_path)

    by_group = metrics.get("n_by_group") or {}
    add("n_total_matches_source",
        metrics.get("n_total") == 20 and sum(int(v) for v in by_group.values()) == 20,
        "metrics.n_total=%r，n_by_group=%r" % (metrics.get("n_total"), by_group))

    snap = os.path.join(base, "result_snapshot.sha")
    if os.path.exists(snap):
        recorded = open(snap, encoding="utf-8").read().split()[0]
        actual = hashlib.sha256(open(result_path, "rb").read()).hexdigest()
        add("result_snapshot_hash", recorded == actual,
            "result_snapshot.sha=%s vs 实际 %s" % (recorded[:16], actual[:16]))
    else:
        add("result_snapshot_hash", False, "缺少 %s" % snap)

    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    all_pass = not failed
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: " + ", ".join(failed) if failed else ""))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
