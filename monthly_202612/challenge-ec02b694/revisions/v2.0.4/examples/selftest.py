#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**参数域、候选方案与价格说明（不是官方样例），
真实执行 scripts/run_case.py（内部再跑 kernel init/index、param_opt、kernel emit/check），
断言推荐方案、参数表、可行域证据、成本复算与校验结论。
负例 1：缺 case.json；负例 2：材料目录只有 case.json/task.md。
两者都要求 status=blocked 且 summary 写明缺什么（入口按约定恒退出 0，
所以拒绝证据是 result.json 的状态与说明，不是退出码）。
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

CASE_ID = "synthetic-ec02"
CONTRACT = ["recommendation", "parameter_plan", "feasible_domain",
            "cost_model", "search_plan", "validation"]
CASE = {"case_id": CASE_ID, "task": "在预算内给出一组可执行的反应条件参数",
        "materials": ["domains.csv", "plans.md", "price.md"],
        "output_contract": CONTRACT}
DOMAINS = "参数,最小,最大,步进,单位\n温度,20,60,2,℃\n转速,2000,10000,500,rpm\n"
PLANS = """# 候选方案（合成，非正式案例）

方案A：温度=80 ℃，转速=12000 rpm
方案B：温度=45 ℃，转速=6000 rpm
方案C：温度=54 ℃，转速=9000 rpm
"""
PRICE = "单价 120 元/次；每轮机时 1.5 h；机时费 200 元/小时；预算 3000 元\n"


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(INP, exist_ok=True)
    dump(os.path.join(INP, "case.json"), CASE)
    with open(os.path.join(INP, "domains.csv"), "w", encoding="utf-8") as f:
        f.write(DOMAINS)
    with open(os.path.join(INP, "plans.md"), "w", encoding="utf-8") as f:
        f.write(PLANS)
    with open(os.path.join(INP, "price.md"), "w", encoding="utf-8") as f:
        f.write(PRICE)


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
    print("=== 正例 · 合成参数域 + 三版候选（A 越界、B 不合步进、C 合法） ===")
    shutil.rmtree(POS, ignore_errors=True)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(POS, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    proc, body = sh("run_case", [os.path.join(SCRIPTS, "run_case.py"),
                                 "--case", os.path.join(INP, "case.json"),
                                 "--materials", INP,
                                 "--work", WORK, "--out", POS])
    check("run_case 退出码为 0（按约定恒 0）", proc.returncode == 0, "rc=%d" % proc.returncode)
    check("最后一步 kernel.check 为 PASS", "CHECK_FAIL" not in body,
          str((body.strip().splitlines() or [""])[-2])[:60])

    path = os.path.join(POS, "result.json")
    if not os.path.exists(path):
        check("result.json 存在", False, rel(path))
        return
    check("result.json 存在", True, "result.json")
    res = read_json(path)
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = ok", res.get("status") == "ok", str(res.get("status")))

    missing = [k for k in CONTRACT if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))

    rec = res.get("recommendation") or {}
    check("排除越界的 A 和步进不符的 B，选中 C", rec.get("plan_id") == "C",
          str(rec.get("plan_id")))
    check("推荐理由写明在域内或成本依据",
          bool(str(rec.get("rationale") or "").strip()), str(rec.get("rationale"))[:80])

    plan = res.get("parameter_plan") or []
    out_of = [p.get("parameter") for p in plan if p.get("in_domain") is not True]
    check("参数表两条且全部在可行域内",
          len(plan) == 2 and not out_of, "%d 条；越界=%s" % (len(plan), out_of or "无"))
    need = ("parameter", "suggested", "min", "max", "step", "unit", "in_domain")
    thin = [p.get("parameter") for p in plan if any(p.get(k) in (None, "") for k in need)]
    check("每条参数含建议值/上下限/步进/单位",
          bool(plan) and not thin, "缺字段=%s" % (thin or "无"))

    dom = res.get("feasible_domain") or []
    no_src = [d.get("parameter") for d in dom if not (d.get("source") and (d.get("line") or 0) > 0)]
    check("可行域逐项回指文件与行号", len(dom) == 2 and not no_src,
          "%d 条；缺定位=%s" % (len(dom), no_src or "无"))

    cost = res.get("cost_model") or {}
    check("单次成本 = 120 + 1.5×200 = 420",
          cost.get("estimated_cost_per_run") == 420.0, str(cost.get("estimated_cost_per_run")))
    check("时长 1.5 h 与预算 3000 元写入成本模型",
          cost.get("estimated_total_hours") == 1.5 and cost.get("budget") == 3000.0,
          "%r / %r" % (cost.get("estimated_total_hours"), cost.get("budget")))
    check("成本算式可复算（arithmetic 非空）",
          bool(cost.get("arithmetic")), str(cost.get("arithmetic"))[:90])

    val = res.get("validation") or {}
    results = {c.get("check"): c.get("result") for c in (val.get("checks") or [])}
    check("校验：参数在域内 PASS", results.get("参数是否落在可行域") == "PASS",
          str(results.get("参数是否落在可行域")))
    check("校验：成本与时长复算 PASS", results.get("成本与时长复算") == "PASS",
          str(results.get("成本与时长复算")))
    check("校验：arithmetic_recomputed = true",
          val.get("arithmetic_recomputed") is True, str(val.get("arithmetic_recomputed")))

    sp = res.get("search_plan") or {}
    check("搜索计划有方法、起始点与停止判据",
          bool(sp.get("method")) and bool(sp.get("initial_points")) and bool(sp.get("stop_criteria")),
          "%r / %r" % (sp.get("method") and sp["method"][:20], sp.get("initial_points")))

    ev = res.get("evidence_map") or []
    check("evidence_map 每条带行号与引文",
          bool(ev) and all((e.get("line") or 0) > 0 and e.get("quote") for e in ev),
          "%d 条" % len(ev))
    srcs = res.get("sources") or []
    check("sources 用相对文件名", bool(srcs) and all(not str(s).startswith("/") for s in srcs),
          str(srcs)[:90])

    for name in ("parameter_plan.csv", "optimization_report.md"):
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")


def negative_case_missing():
    print("=== 负例 · case.json 缺失 ===")
    d = os.path.join(OUT, "negative_no_case")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "input"), exist_ok=True)
    shutil.copy(os.path.join(INP, "domains.csv"), os.path.join(d, "input", "domains.csv"))
    proc, _ = sh("neg.no_case", [os.path.join(SCRIPTS, "run_case.py"),
                                 "--case", os.path.join(d, "input", "no_such_case.json"),
                                 "--materials", os.path.join(d, "input"),
                                 "--work", os.path.join(d, "work"),
                                 "--out", os.path.join(d, "out")], expect_zero=False)
    path = os.path.join(d, "out", "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    check("缺 case.json 时仍写出 result.json", bool(res), rel(path))
    check("status = blocked", res.get("status") == "blocked", str(res.get("status")))
    check("拒绝码 case_json_missing 写进 summary",
          "case.json" in str(res.get("summary")), str(res.get("summary"))[:80])
    check("降级时不给候选方案推荐",
          (res.get("recommendation") or {}).get("choice") != "candidate_plan"
          and not (res.get("parameter_plan") or []),
          str(res.get("recommendation"))[:60])


def negative_empty_materials():
    print("=== 负例 · 材料目录为空 ===")
    d = os.path.join(OUT, "negative_empty")
    inp = os.path.join(d, "input")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    dump(os.path.join(inp, "case.json"), {"case_id": CASE_ID, "materials": ["domains.csv"],
                                          "output_contract": CONTRACT})
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("给出一组可执行参数。\n")
    proc, _ = sh("neg.empty", [os.path.join(SCRIPTS, "run_case.py"),
                               "--case", os.path.join(inp, "case.json"),
                               "--materials", inp,
                               "--work", os.path.join(d, "work"),
                               "--out", os.path.join(d, "out")], expect_zero=False)
    path = os.path.join(d, "out", "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    check("空材料时仍写出 result.json", bool(res), rel(path))
    check("status = blocked", res.get("status") == "blocked", str(res.get("status")))
    check("拒绝码 no_readable_materials 写进 summary",
          "材料" in str(res.get("summary")), str(res.get("summary"))[:80])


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
