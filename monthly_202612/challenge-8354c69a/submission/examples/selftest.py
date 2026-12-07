#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝/降级）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**弯曲曲线（60 点上升 + 1 个单点偏离，不是官方样例），
真实执行 scripts/run_case.py，断言趋势、指标、离群点定位、候选原因、验证步骤与工件。
负例 1：缺 case.json（必须降级 partial 并在 uncertainty 写明，不能当 ok）；
负例 2：材料目录为空（必须 blocked 且不给趋势结论）。
三件套 run.log / journal.jsonl / result_snapshot.sha 由本脚本生成，入口未改动。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
OUT = os.path.join(HERE, "_out")
INP = os.path.join(OUT, "input")
WORK = os.path.join(OUT, "work")
POS = os.path.join(OUT, "positive")

LOG = []
JOURNAL = []
ASSERTS = []

CASE_ID = "synthetic-8354"
CONTRACT = ["analysis_type", "trend", "metrics", "anomalies",
            "causes", "verification", "next_experiments"]


def build_curve_csv(path):
    rows = ["specimen,displacement_mm,force_N"]
    for i in range(60):
        x = round(0.05 * i, 2)
        y = round(2.0 * x + 0.02 * x * x, 4)
        if i == 42:
            y = round(y * 1.9, 4)  # 单点偏离，用于验证邻域残差判定
        rows.append("S1,%s,%s" % (x, y))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(INP, exist_ok=True)
    build_curve_csv(os.path.join(INP, "curve.csv"))
    dump(os.path.join(INP, "case.json"), {
        "case_id": CASE_ID,
        "task": "解析弯曲曲线，给出趋势、离群点与可复算指标",
        "analysis": "curve", "materials": ["curve.csv"],
        "output_contract": CONTRACT})


def dump(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def rel(path):
    return os.path.relpath(path, ROOT)


def sh(step, args, expect_zero=True):
    args = [rel(a) if a.startswith(ROOT) else a for a in args]
    cmd = [sys.executable] + args
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900)
    body = ((proc.stdout or "") + (proc.stderr or "")).replace(ROOT, ".")
    JOURNAL.append({"step": step,
                    "cmd": " ".join(os.path.basename(a) if a.endswith(".py") else a for a in args),
                    "rc": proc.returncode, "elapsed_s": round(time.time() - t0, 3),
                    "tail": body.strip().splitlines()[-3:]})
    LOG.append("$ %s\n%s" % (" ".join(args), body.rstrip()))
    if expect_zero and proc.returncode != 0:
        sys.stderr.write("[selftest] step %s rc=%d\n%s\n" % (step, proc.returncode, body[-1500:]))
    return proc, body


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check(name, ok, detail=""):
    ASSERTS.append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (("  " + detail) if detail else ""))
    return ok


def snapshot(paths):
    lines, total = [], hashlib.sha256()
    for path in paths:
        if not os.path.isfile(path):
            continue
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        r = os.path.relpath(path, POS)
        lines.append("%s  %s" % (digest, r))
        total.update((r + digest).encode("utf-8"))
    with open(os.path.join(POS, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\nTOTAL  %s\n" % total.hexdigest())


def positive():
    print("=== 正例 · 合成弯曲曲线（1 条 60 点 + 单点偏离） ===")
    shutil.rmtree(POS, ignore_errors=True)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(POS, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    proc, body = sh("run_case", [os.path.join(SCRIPTS, "run_case.py"),
                                 "--case", os.path.join(INP, "case.json"),
                                 "--materials", INP,
                                 "--work", WORK, "--out", POS])
    check("run_case 退出码 0", proc.returncode == 0, "rc=%d" % proc.returncode)

    path = os.path.join(POS, "result.json")
    if not os.path.exists(path):
        check("result.json 存在", False, rel(path))
        return
    check("result.json 存在", True, "result.json")
    res = read_json(path)
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = ok", res.get("status") == "ok", str(res.get("status")))
    check("analysis_type 属曲线类", res.get("analysis_type") in ("curve", "curves"),
          str(res.get("analysis_type")))

    fields = res.get("output_contract_fields") or {}
    missing = [k for k in CONTRACT if k not in fields]
    check("output_contract_fields 覆盖契约", not missing, "缺=%s" % (missing or "无"))

    metrics = res.get("metrics") or {}
    need = ("first", "last", "peak_y", "slope")
    flat = json.dumps(metrics, ensure_ascii=False)
    check("metrics 含 first/last/peak/slope",
          all(k in flat for k in need), flat[:120])

    trend = res.get("trend") or []
    has_num = any(any(ch.isdigit() for ch in str(t)) for t in trend)
    check("trend 非空且带数字", bool(trend) and has_num, str(trend)[:90])

    anoms = res.get("anomalies") or []
    located = [a for a in anoms if a.get("source") and (a.get("row") or 0) > 0 and a.get("threshold")]
    check("anomalies 非空且每条可回查（source/row/threshold）",
          bool(anoms) and len(located) == len(anoms),
          "%d 条 / 可回查 %d" % (len(anoms), len(located)))

    causes = res.get("causes") or []
    check("causes 非空且带支持证据",
          bool(causes) and all(c.get("support") for c in causes), "%d 条" % len(causes))

    ver = res.get("verification") or []
    check("verification ≥2 步", len(ver) >= 2, "%d 步" % len(ver))

    nxt = res.get("next_experiments") or []
    check("next_experiments 非空", bool(nxt), "%d 条" % len(nxt))

    checks = (res.get("validation") or {}).get("checks") or []
    bad = [c.get("check") for c in checks if c.get("pass") is not True]
    check("validation.checks 全部 pass 且 ≥4 项",
          len(checks) >= 4 and not bad, "%d 项 / 失败=%s" % (len(checks), bad or "无"))

    thr = " ".join(str(a.get("threshold")) for a in anoms)
    check("离群阈值写明判据（robust z 与量程比例）",
          "robust" in thr or "量程" in thr, thr[:90])
    unc = res.get("uncertainty") or []
    check("uncertainty 非空且交代局限", bool(unc), str(unc)[:90])

    for name in ("curve_summary.csv", "anomaly_list.csv", "report.md"):
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    rep = os.path.join(POS, "report.md")
    if os.path.exists(rep):
        check("report.md 长度 ≥ 400 字", len(open(rep, encoding="utf-8").read()) >= 400,
              "%d 字" % len(open(rep, encoding="utf-8").read()))


def negative_case_missing():
    print("=== 负例 · case.json 缺失（必须降级 partial） ===")
    d = os.path.join(OUT, "negative_no_case")
    inp = os.path.join(d, "input")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    build_curve_csv(os.path.join(inp, "curve.csv"))
    proc, _ = sh("neg.no_case", [os.path.join(SCRIPTS, "run_case.py"),
                                 "--case", os.path.join(inp, "no_such_case.json"),
                                 "--materials", inp,
                                 "--work", os.path.join(d, "work"),
                                 "--out", os.path.join(d, "out")], expect_zero=False)
    path = os.path.join(d, "out", "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    unc = " ".join(str(u) for u in (res.get("uncertainty") or []))
    check("缺 case.json 时仍写出 result.json", bool(res), rel(path))
    check("status = partial（不能当 ok）", res.get("status") == "partial",
          str(res.get("status")))
    check("拒绝码 case_json_missing 写进 uncertainty", "case.json 缺失" in unc, unc[:90])


def negative_empty_materials():
    print("=== 负例 · 材料目录为空 ===")
    d = os.path.join(OUT, "negative_empty")
    inp = os.path.join(d, "input")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    dump(os.path.join(inp, "case.json"), {"case_id": CASE_ID, "analysis": "curve",
                                          "materials": ["missing.csv"],
                                          "output_contract": ["analysis_type", "trend", "status"]})
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("解析曲线。\n")
    proc, _ = sh("neg.empty", [os.path.join(SCRIPTS, "run_case.py"),
                               "--case", os.path.join(inp, "case.json"),
                               "--materials", inp,
                               "--work", os.path.join(d, "work"),
                               "--out", os.path.join(d, "out")], expect_zero=False)
    path = os.path.join(d, "out", "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    check("空材料时仍写出 result.json", bool(res), rel(path))
    check("status = blocked", res.get("status") == "blocked", str(res.get("status")))
    check("blocked 时不给趋势结论", not any("斜率" in str(t) for t in (res.get("trend") or [])),
          str(res.get("trend"))[:80])
    check("limits/uncertainty 说明没有可计算数据",
          any("曲线" in str(x) for x in (res.get("uncertainty") or [])),
          str(res.get("uncertainty"))[:90])


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    build_fixtures()
    try:
        positive()
        negative_case_missing()
        negative_empty_materials()
    finally:
        with open(os.path.join(OUT, "run.log"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(LOG) + "\n")
        with open(os.path.join(OUT, "journal.jsonl"), "w", encoding="utf-8") as f:
            for entry in JOURNAL:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        paths = [os.path.join(POS, n) for n in sorted(os.listdir(POS))] if os.path.isdir(POS) else []
        paths += [os.path.join(OUT, "run.log"), os.path.join(OUT, "journal.jsonl")]
        if os.path.isdir(POS):
            snapshot(paths)

    failed = [a for a in ASSERTS if not a["pass"]]
    print("\n%d 项断言，%d 项失败（耗时 %.1f 秒）" % (len(ASSERTS), len(failed), time.time() - t0))
    for item in failed:
        print(" -", item["name"], item["detail"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
