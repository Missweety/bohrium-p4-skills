#!/usr/bin/env python3
"""入口：digitize.py <图片> <meta.json> <输出目录>

也支持目录形态：
  digitize.py <case目录> <输出目录>
  digitize.py --input <case目录> --out <输出目录>

先写 result.json 骨架再干活，任何一步失败都留下可读的状态与原因；
无法可信标定时返回 blocked，不猜数值、不伪造产物。
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import emit_result  # noqa: E402
import emit_svg  # noqa: E402
import extract as extract_mod  # noqa: E402
import figure_frame  # noqa: E402
import input_discovery  # noqa: E402
import meta_schema  # noqa: E402
import svg_verify  # noqa: E402

USAGE = ("用法:\n"
         "  digitize.py <图片> <meta.json> <输出目录>\n"
         "  digitize.py <case目录> <输出目录>\n"
         "  digitize.py --input <case目录> --out <输出目录>")
MIN_COVERAGE = 0.05
SOFT_BUDGET_S = 600


def _g(v):
    return f"{v:.6g}"


def _parse_args(argv):
    if "--input" in argv or "--out" in argv:
        pair = {}
        rest = []
        it = iter(argv)
        for a in it:
            if a in ("--input", "--out"):
                pair[a] = next(it, None)
            else:
                rest.append(a)
        if not pair.get("--out"):
            raise ValueError("--out 必填")
        return pair.get("--input"), None, pair["--out"]

    if len(argv) == 3:
        return argv[0], argv[1], argv[2]
    if len(argv) == 2:
        first, second = argv
        if os.path.isdir(first) and not os.path.isfile(first):
            return first, None, second
        raise ValueError("两个参数时，第一个必须是 case 目录")
    raise ValueError("参数数量不对")


def _write_csv(path, series_rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["series", "x", "y"])
        for s in series_rows:
            for xv, yv in s["rows"]:
                w.writerow([s["name"], _g(xv), _g(yv)])


class Log:
    """同时写人读的 run.log 与机读的 journal.jsonl（追加式事件流）。"""

    def __init__(self, out_dir):
        self.fh = open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8")
        self.jh = open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8")

    def __call__(self, msg, event="step", **detail):
        ts = datetime.now().isoformat(timespec="seconds")
        self.fh.write(f"[{ts}] {msg}\n")
        self.fh.flush()
        rec = {"ts": ts, "event": event, "detail": msg}
        if detail:
            rec["data"] = detail
        self.jh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.jh.flush()

    def close(self):
        self.fh.close()
        self.jh.close()


def _finalize(out_dir, result_path, outputs, elapsed):
    import hashlib
    with open(os.path.join(out_dir, "budget.json"), "w", encoding="utf-8") as f:
        json.dump({"elapsed_s": round(elapsed, 2), "soft_budget_s": SOFT_BUDGET_S,
                   "model_requests": 0, "tokens": 0,
                   "note": "本包不调用模型，预算只统计墙钟时间"}, f, ensure_ascii=False, indent=1)
    files = [result_path] + [os.path.join(out_dir, o["path"]) for o in outputs]
    lines = []
    for p in files:
        if os.path.exists(p):
            with open(p, "rb") as f:
                lines.append(f"{hashlib.sha256(f.read()).hexdigest()}  {os.path.basename(p)}")
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv):
    t0 = time.time()
    try:
        image_arg, meta_arg, out_dir = _parse_args(argv)
    except (ValueError, StopIteration) as e:
        print(f"{e}\n{USAGE}", file=sys.stderr)
        return 3

    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        print(f"输出目录无法创建: {e}", file=sys.stderr)
        return 3

    log = Log(out_dir)
    log("argv=" + json.dumps(argv, ensure_ascii=False), event="start")
    result_path = os.path.join(out_dir, "result.json")

    # 骨架先行：中途崩溃时这份文件就是该次运行的交付状态
    emit_result.write(result_path, "partial", None, [], [],
                      [{"id": "started", "pass": True,
                        "evidence": "已创建输出目录，进入输入解析"}],
                      ["运行中；若进程中断，本文件即为该次运行的真实状态"], {})

    checks, notes, issues = [], [], []
    detected = {}

    def finish(status, reason=None, outputs=None):
        emit_result.write(result_path, status, reason, outputs or [], issues,
                          checks, notes, detected)
        elapsed = time.time() - t0
        log(f"finish status={status} reason={reason} elapsed={elapsed:.1f}s",
            event="finish", status=status, elapsed=round(elapsed, 2))
        _finalize(out_dir, result_path, outputs or [], elapsed)
        print(json.dumps({"status": status, "reason": reason,
                          "outputs": [o["path"] for o in (outputs or [])],
                          "issues": emit_result.summarize(issues)}, ensure_ascii=False))
        log.close()
        return {"success": 0, "partial": 1, "blocked": 2}[status]

    # 1) 输入发现
    try:
        img_path, meta_path, dnotes = input_discovery.resolve(image_arg, meta_arg)
    except figure_frame.Blocked as e:
        checks.append({"id": "input_resolved", "pass": False, "evidence": e.detail})
        return finish("blocked", {"code": e.code, "detail": e.detail})
    notes.extend(dnotes)
    log(f"input image={img_path} meta={meta_path}")
    checks.append({"id": "input_resolved", "pass": True,
                   "evidence": f"image={os.path.basename(img_path)}, "
                               f"meta={os.path.basename(meta_path)}"})

    # 2) meta
    try:
        meta = meta_schema.load_meta(meta_path)
    except meta_schema.MetaError as e:
        checks.append({"id": "meta_loaded", "pass": False, "evidence": e.detail})
        issues.append(emit_result.issue("meta_warning", "error", e.detail))
        notes.append("未生成 data.csv / figure.svg：缺少可用的坐标与系列定义，任何数值都只能是猜测")
        return finish("blocked", {"code": e.code, "detail": e.detail})
    checks.append({"id": "meta_loaded", "pass": True,
                   "evidence": f"chart_type={meta['chart_type']}, "
                               f"series={[s['name'] for s in meta['series']]}, "
                               f"x={meta['x']['min']}..{meta['x']['max']} "
                               f"y={meta['y']['min']}..{meta['y']['max']} ({meta['y']['scale']})"})
    for w in meta["warnings"]:
        issues.append(emit_result.issue("meta_warning", "info", w, "meta.json"))

    # 3) 图像 + 坐标框
    try:
        im = figure_frame.load_image(img_path)
    except figure_frame.Blocked as e:
        checks.append({"id": "image_loaded", "pass": False, "evidence": e.detail})
        notes.append("未生成任何产物：输入图片不可用")
        return finish("blocked", {"code": e.code, "detail": e.detail})
    checks.append({"id": "image_loaded", "pass": True, "evidence": f"{im.size[0]}x{im.size[1]} RGB"})
    log(f"image loaded size={im.size}")

    try:
        box = figure_frame.detect_frame(im, meta.get("plot_area"))
    except figure_frame.Blocked as e:
        checks.append({"id": "frame_detected", "pass": False, "evidence": e.detail})
        notes.append("未生成 data.csv / figure.svg：坐标框不可确定，估读值不可信")
        return finish("blocked", {"code": e.code, "detail": e.detail})
    checks.append({"id": "frame_detected", "pass": True,
                   "evidence": f"left={box['left']:.1f} top={box['top']:.1f} "
                               f"right={box['right']:.1f} bottom={box['bottom']:.1f} "
                               f"source={box['source']}"})
    log(f"frame box={ {k: round(box[k], 1) for k in ('left', 'top', 'right', 'bottom')} }")
    if box["source"] == "meta":
        issues.append(emit_result.issue("frame_from_meta", "warn",
                                        "坐标框取自 meta.plot_area，未经图像检测验证", "meta.json"))

    cal = figure_frame.Cal(box, meta["x"], meta["y"])

    # 4) 分离与估读
    try:
        res = extract_mod.extract(im, box, meta["series"], meta["chart_type"])
    except figure_frame.Blocked as e:
        checks.append({"id": "series_separated", "pass": False, "evidence": e.detail})
        notes.append("未生成 data.csv / figure.svg：系列无法可靠分离")
        return finish("blocked", {"code": e.code, "detail": e.detail})

    if res["widened_series"]:
        issues.append(emit_result.issue(
            "other", "warn",
            f"系列 {res['widened_series']} 在容差 64 内无匹配，已放宽到 110 并加保守归属条件；"
            f"可能是 JPEG 压缩或抗锯齿导致颜色偏移", "image"))
    for s in meta["series"]:
        near = s.get("_near")
        if near:
            issues.append(emit_result.issue(
                "near_color", "warn",
                f"系列「{s['name']}」与 {near} 颜色接近（RGB 距离 < 40），逐像素分配可能串色",
                "meta.json"))

    series_rows = []
    for s in meta["series"]:
        name = s["name"]
        pts = res["points"].get(name) or []
        if not pts:
            issues.append(emit_result.issue("series_missing", "warn",
                                            f"系列「{name}」在图中未找到匹配颜色的像素",
                                            "image"))
            continue
        rows = []
        if res["chart_type"] == "bar":
            for cx, top_py, _ in pts:
                rows.append((cal.x(cx), cal.y(top_py)))
        else:
            for xp, yp in pts:
                rows.append((cal.x(xp), cal.y(yp)))
        series_rows.append({"name": name, "rows": rows, "color": s["color"]})
        cov = res["coverage"].get(name, 0)
        if cov < MIN_COVERAGE:
            issues.append(emit_result.issue(
                "low_coverage", "warn",
                f"系列「{name}」仅覆盖 {cov:.1%} 的横向像素，可能是虚线或点标记，估读点在横向上稀疏",
                "image"))

    checks.append({"id": "series_separated", "pass": bool(series_rows),
                   "evidence": f"找到 {len(series_rows)}/{len(meta['series'])} 个系列，点数 "
                               + ", ".join(f"{s['name']}={len(s['rows'])}" for s in series_rows)})
    log("series points=" + json.dumps({s["name"]: len(s["rows"]) for s in series_rows},
                                      ensure_ascii=False))
    if not series_rows:
        notes.append("未生成产物：所有系列都没有形成数据点")
        return finish("blocked", {"code": "no_series_extracted", "detail": "所有系列都未提取到数据点"})

    # 5) 数值合理性自检
    bad = 0
    for s in series_rows:
        for xv, yv in s["rows"]:
            if not (meta["x"]["min"] - 1e-9 <= xv <= meta["x"]["max"] + 1e-9):
                bad += 1
            if not (meta["y"]["min"] - 1e-9 <= yv <= meta["y"]["max"] + 1e-9):
                bad += 1
    if bad:
        issues.append(emit_result.issue("data_out_of_range", "warn",
                                        f"{bad} 个估读点落在声明轴范围之外", "data.csv"))
    checks.append({"id": "data_in_range", "pass": bad == 0, "evidence": f"越界点数={bad}"})

    # 6) 写 CSV
    csv_path = os.path.join(out_dir, "data.csv")
    _write_csv(csv_path, series_rows)
    with open(csv_path, encoding="utf-8") as f:
        header = f.readline().rstrip("\n")
    total_rows = sum(len(s["rows"]) for s in series_rows)
    checks.append({"id": "csv_header", "pass": header == "series,x,y",
                   "evidence": f"首行={header!r}, 数据行={total_rows}"})

    # 7) 写 SVG
    svg_path = os.path.join(out_dir, "figure.svg")
    svg_info = emit_svg.build(meta, res, os.path.basename(img_path), svg_path)
    log(f"svg written bytes={svg_info['bytes']} layers={svg_info['layers']}")

    # 8) 机械校验（分层/可编辑/与 CSV 一致）
    verify_path = os.path.join(out_dir, "verify_report.json")
    vchecks = svg_verify.inspect(svg_path, csv_path, meta_path)
    vfailed = [c["id"] for c in vchecks if not c["pass"] and c["level"] == "fail"]
    with open(verify_path, "w", encoding="utf-8") as f:
        json.dump({"checks": vchecks, "failed": vfailed, "pass": not vfailed},
                  f, ensure_ascii=False, indent=1)
    checks.append({"id": "svg_verified", "pass": not vfailed,
                   "evidence": f"机检 {len(vchecks)} 项，fail={vfailed or '无'}"})
    log(f"svg_verify failed={vfailed}")

    outputs = [
        {"path": os.path.relpath(csv_path, out_dir), "kind": "table", "rows": total_rows},
        {"path": os.path.relpath(svg_path, out_dir), "kind": "vector", "bytes": svg_info["bytes"]},
        {"path": os.path.relpath(verify_path, out_dir), "kind": "report"},
        {"path": "run.log", "kind": "log"},
    ]

    status = "success"
    if (res["missing_series"] or vfailed
            or any(i["severity"] in ("warn", "error") for i in issues)
            or box["source"] == "meta"):
        status = "partial"

    elapsed = time.time() - t0
    if elapsed > SOFT_BUDGET_S:
        status = "partial"
        notes.append(f"运行耗时 {elapsed:.0f}s 超过软预算 {SOFT_BUDGET_S}s，结果已收尾")
    checks.append({"id": "elapsed", "pass": True, "evidence": f"{elapsed:.1f}s"})

    notes.append("数据为按像素标定估读的结果，不等于原始测量记录；纵轴按 meta 声明的 scale 换算。")
    notes.append("证据文件：verify_report.json、run.log、journal.jsonl、budget.json、"
                 "result_snapshot.sha；均不列入 outputs，仅供复核。")
    if meta["y"]["scale"] == "frame_ratio":
        notes.append("纵轴声明为按坐标框高度比例表示，data.csv 的 y 为 0–1 的相对高度。")

    detected = dict(cal.info())
    detected.update({"chart_type": res["chart_type"], "coverage": res["coverage"],
                     "series_points": {s["name"]: len(s["rows"]) for s in series_rows},
                     "widened_series": res["widened_series"]})

    return finish(status, None, outputs)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
