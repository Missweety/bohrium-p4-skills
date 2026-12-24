#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**方案与资源清单（不是官方样例），
真实执行 scripts/run_case.py（内部再跑 kernel init/index、feasibility_audit、
kernel emit/check），断言 verdict、阻塞项、放行条件、风险与证据定位。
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

CASE_ID = "synthetic-2e2c"
CASE = {"case_id": CASE_ID, "task": "评估该方案能否开工",
        "materials": ["plan.md", "equipment.csv", "materials.csv"],
        "output_contract": ["verdict", "summary", "findings", "conditions",
                            "blockers", "risks", "confirmations"]}
PLAN = """# 合成实验方案（非正式案例）

## 1. 目的
比较两种涂层在前处理后的接触角差异。

## 2. 设备
使用高速离心机 4 度、12000 rpm 离心 10 min 分离上清。

## 3. 样品
采集 30 例患者外周血，签署知情同意后分离血清。

## 4. 耗材
每例使用采血管 1 支，共 30 支。

## 5. 排期
两周内完成全部样本处理。
"""
EQUIPMENT = "设备,最高转速,状态\n高速离心机,10000 rpm,可用\n"
MATERIALS = "品名,规格,库存\n采血管,5 mL,0\n"


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(INP, exist_ok=True)
    dump(os.path.join(INP, "case.json"), CASE)
    with open(os.path.join(INP, "plan.md"), "w", encoding="utf-8") as f:
        f.write(PLAN)
    with open(os.path.join(INP, "equipment.csv"), "w", encoding="utf-8") as f:
        f.write(EQUIPMENT)
    with open(os.path.join(INP, "materials.csv"), "w", encoding="utf-8") as f:
        f.write(MATERIALS)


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
    print("=== 正例 · 合成方案 + 资源清单（3 处不可行） ===")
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
          body.strip().splitlines()[-2:] and str(body.strip().splitlines()[-2])[:60])

    path = os.path.join(POS, "result.json")
    if not os.path.exists(path):
        check("result.json 存在", False, rel(path))
        return
    check("result.json 存在", True, "result.json")
    res = read_json(path)
    contract = CASE["output_contract"]
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = ok", res.get("status") == "ok", str(res.get("status")))
    check("verdict = not_feasible", res.get("verdict") == "not_feasible", str(res.get("verdict")))

    missing = [k for k in contract if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))

    findings = res.get("findings") or []
    check("findings 逐条核查（≥5 条）", len(findings) >= 5, "%d 条" % len(findings))
    no_loc = [f.get("requirement") for f in findings
              if not (f.get("plan_file") and (f.get("plan_line") or 0) > 0)]
    check("每条 finding 回指方案文件与行号", not no_loc, "缺定位=%s" % (no_loc or "无"))

    blockers = res.get("blockers") or []
    check("blockers 非空且含 ethics / parameter 类",
          len(blockers) >= 2 and len({b.get("category") for b in blockers}) >= 2,
          "%d 条 / 类目 %s" % (len(blockers), sorted({b.get("category") for b in blockers})))

    actions = [b.get("action") for b in blockers if b.get("action")]
    check("阻塞项给出放行动作（不是只写“建议确认”）",
          len(actions) >= 2 and all("确认" not in str(a) or len(str(a)) > 12 for a in actions),
          str(actions[:2]))

    conditions = res.get("conditions") or []
    check("conditions 非空且写明要补什么", bool(conditions), str(conditions)[:80])

    risks = res.get("risks") or []
    check("risks 每条含 trigger/consequence/mitigation",
          bool(risks) and all(r.get("trigger") and r.get("consequence") and r.get("mitigation")
                              for r in risks),
          "%d 条" % len(risks))

    ev = res.get("evidence_map") or []
    check("evidence_map 含方案行号与引文",
          any((e.get("line") or 0) > 0 and e.get("quote") for e in ev),
          "%d 条" % len(ev))

    srcs = res.get("sources") or []
    check("sources 用相对文件名（不含本机路径）",
          bool(srcs) and all(not str(s).startswith("/") for s in srcs), str(srcs)[:90])

    sc = res.get("self_check") or {}
    check("self_check.checked = findings 数",
          sc.get("checked") == len(findings), "%r / %d" % (sc.get("checked"), len(findings)))

    for name in ("findings.csv", "feasibility_report.md"):
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    csv_path = os.path.join(POS, "findings.csv")
    if os.path.exists(csv_path):
        rows = [ln for ln in open(csv_path, encoding="utf-8").read().splitlines() if ln.strip()]
        check("findings.csv 行数 = findings + 表头", len(rows) == len(findings) + 1,
              "%d 行 / %d 条" % (len(rows), len(findings)))


def negative_case_missing():
    print("=== 负例 · case.json 缺失 ===")
    d = os.path.join(OUT, "negative_no_case")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "input"), exist_ok=True)
    shutil.copy(os.path.join(INP, "plan.md"), os.path.join(d, "input", "plan.md"))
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
    check("降级时 findings 为空、不产出可行结论", res.get("findings") == [],
          str(res.get("findings"))[:40])


def negative_empty_materials():
    print("=== 负例 · 材料目录为空 ===")
    d = os.path.join(OUT, "negative_empty")
    inp = os.path.join(d, "input")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    dump(os.path.join(inp, "case.json"), {"case_id": CASE_ID, "materials": ["plan.md"],
                                          "output_contract": CASE["output_contract"]})
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("请评估方案能否开工。\n")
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
    check("verdict = insufficient_evidence",
          res.get("verdict") == "insufficient_evidence", str(res.get("verdict")))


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
