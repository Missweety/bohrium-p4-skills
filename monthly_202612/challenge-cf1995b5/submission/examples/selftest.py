#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**材料（设备表、价格表、背景说明）与实验方案
（不是官方样例），依次真实执行 kernel init / index、design_checklist、
failure_chain、kernel emit、kernel check，并断言 result.json 的契约字段、
校验报告、算术与必交工件。
负例 1：缺 case.json；负例 2：方案只有 1 版候选且风险不足。
两者都必须被拒绝（非 0 退出或 status=blocked），并核对拒绝理由文本。
三件套 run.log / journal.jsonl / result_snapshot.sha 由本脚本生成，入口未改动。
"""
from __future__ import annotations

import csv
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
MAT = os.path.join(INP, "materials")
WORK = os.path.join(OUT, "work")
POS = os.path.join(OUT, "positive")

LOG = []
JOURNAL = []
ASSERTS = []

CASE_ID = "synthetic-cf"
DELIVERED = ("plan.md", "plan.json", "checklist.md", "checklist.json",
             "basis_table.csv", "failure_chain.md")
CONTRACT = ["plan", "plan_versions", "recommendation", "parameter_basis",
            "resource_arithmetic", "risks", "status"]

EQUIPMENT = """# Equipment sheet (synthetic fixture)

Hot plate HP-1: 40-120 C, usable 14 h/week in fume hood FH-2.
Contact angle goniometer CA-1: range 0-180 deg, 3 points per sample.
Dip coater DC-2: withdrawal speed 1-10 cm/min.
"""
PRICES = "item,spec,unit_price_CNY\nprecursor_A,100mL,320\nsolvent_S,500mL,180\n"
BACKGROUND = """# Background (synthetic fixture)

Goal: raise the static water contact angle of a glass substrate above 90 deg by cyclic dip coating.
Baseline uncoated substrate shows a contact angle near 45 deg.
Standard cure for this precursor family is 80 C for 10 min, as specified by the supplier note.
Three coating cycles are planned within a three week window.
"""


def build_plan():
    return {
        "goal": "验证循环浸涂能否在 3 次内把玻璃基片静态水接触角提高到 90 度以上",
        "hypothesis": {
            "statement": "3 次循环浸涂使接触角比未涂层基片提高至少 30 度",
            "direction": "increase",
            "falsify_if": "处理组与未涂层基片差值小于 10 度且重复间标准差跨过该差值",
            "endpoint": "静态水接触角（度）"},
        "variables": {
            "independent": [{"name": "循环次数", "levels": [1, 3, 5],
                             "operational": "DC-2 提拉 5 cm/min 浸涂 60 s，80 C 固化 10 min 后重复"}],
            "dependent": [{"name": "接触角", "instrument": "接触角仪 CA-1", "unit": "deg",
                           "sampling": "每片 3 点取均值"}],
            "confounders": [{"name": "基片批次", "control": "同日同批基片，随机分配处理顺序"}]},
        "controls": [
            {"type": "vehicle", "design": "同体积溶剂 S 走同一固化程序",
             "excludes": "溶剂与热处理本身的效应"},
            {"type": "positive", "design": "商用疏水涂层 P 同程序成膜",
             "excludes": "检测体系无响应能力"}],
        "sample_size": {"n_per_group": 6, "groups": 3, "basis": "assumed", "inputs": {},
                        "effect_size_source": "材料内无效应量，按 assumed 处理",
                        "technical_replicates": 3, "biological_replicates": 6},
        "parameters": [
            {"name": "固化温度", "value": "80", "unit": "C", "range": "40-120",
             "basis": "equipment_spec", "source": "equipment.md: Hot plate HP-1 40-120 C",
             "action": ">90 C 时改为 80 C 分两段固化", "assumption": "", "sensitivity": ""},
            {"name": "固化时间", "value": "10", "unit": "min", "range": "5-20",
             "basis": "literature_in_material",
             "source": "background.md: Standard cure 80 C for 10 min",
             "action": "低于 5 min 判为不合格批次并重做", "assumption": "", "sensitivity": ""},
            {"name": "循环次数", "value": "3", "unit": "次", "range": "1-5", "basis": "assumed",
             "source": "", "action": "超过 5 次时停止并改用商用涂层 P",
             "assumption": "按同类浸涂工艺惯例取 3 次",
             "sensitivity": "±1 次时接触角变化小于 5 度则结论不依赖循环次数"},
            {"name": "浸涂提拉速度", "value": "5", "unit": "cm/min", "range": "1-10",
             "basis": "equipment_spec",
             "source": "equipment.md: Dip coater DC-2 1-10 cm/min",
             "action": "超出 10 cm/min 时降到 5 cm/min", "assumption": "", "sensitivity": ""}],
        "steps": [
            {"id": "S1", "action": "用 precursor_A 100 mL 与 solvent_S 500 mL 配 2 批涂层液，磁力搅拌 30 min 至澄清",
             "params": ["循环次数"], "resources": ["precursor_A", "solvent_S"],
             "readout": "溶液澄清无颗粒", "duration_h": 1.5},
            {"id": "S2", "action": "在 DC-2 上以 5 cm/min 提拉，浸涂 60 s，80 C 固化 10 min，按 1/3/5 次循环成膜",
             "params": ["浸涂提拉速度", "固化温度", "固化时间"],
             "resources": ["HP-1", "DC-2", "precursor_A"], "readout": "膜面均匀无条纹",
             "duration_h": 2},
            {"id": "S3", "action": "用 CA-1 对每片测 3 点静态接触角并记录均值与标准差",
             "params": ["固化时间"], "resources": ["CA-1"],
             "readout": "接触角读数稳定在 ±2 度内", "duration_h": 2},
            {"id": "S4", "action": "把 5 个循环组浸入去离子水 24 h 后复测接触角",
             "params": ["循环次数"], "resources": ["CA-1"], "readout": "复测值与初始值差值",
             "duration_h": 2},
            {"id": "S5", "action": "汇总接触角与循环次数的均值趋势，写出支持或否定假设的判读结论",
             "params": ["循环次数"], "resources": ["CA-1"], "readout": "趋势斜率与置信区间",
             "duration_h": 1.5}],
        "resources": {
            "equipment": [{"name": "热板", "model": "HP-1", "needs_h": 9, "available_h": 14},
                          {"name": "接触角仪", "model": "CA-1", "needs_h": 4, "available_h": 20}],
            "consumables": [{"item": "precursor_A", "spec": "100mL", "qty": 3,
                             "unit_price": 320, "currency": "CNY"},
                            {"item": "solvent_S", "spec": "500mL", "qty": 2,
                             "unit_price": 180, "currency": "CNY"}]},
        "budget": {"total": 1320, "cap": 5000, "currency": "CNY"},
        "schedule": {"sessions": 3, "hours_per_session": 3, "total_hours": 9, "window_hours": 14},
        "risks": [
            {"mode": "无响应", "indicator": "阳性对照涂层 P 的接触角低于 80 度",
             "threshold": "连续 2 批出现", "stop_loss": "停止成膜并排查涂层液配比",
             "fallback": "换 precursor_A 批号并重跑阳性对照"},
            {"mode": "批间差异", "indicator": "同批基片重复间接触角标准差超过 6 度",
             "threshold": "任一批次出现", "stop_loss": "该批数据不进主分析",
             "fallback": "增加同批基片数到 8 片并重测"},
            {"mode": "设备不可用", "indicator": "HP-1 预约被占用超过 2 个工作日",
             "threshold": "开工前 3 天仍未确认", "stop_loss": "推迟固化步骤",
             "fallback": "改用 FH-2 内备用热板 HP-3 完成固化"}],
        "versions": [
            {"id": "A", "label": "基线", "n_per_group": 6, "cost": 1320, "hours": 9,
             "changes": "基线设计：3 个循环水平各 6 片，含 vehicle 与阳性对照"},
            {"id": "B", "label": "预算约束版", "n_per_group": 4, "cost": 980, "hours": 7,
             "changes": "每水平降到 4 片并减少一次水洗复测，省耗材与工时"},
            {"id": "C", "label": "功效优先版", "n_per_group": 10, "cost": 1980, "hours": 12,
             "changes": "每水平加到 10 片并做两次水洗复测，提高检出能力"}],
        "recommendation": {
            "id": "B",
            "rationale": "在 5000 CNY 与 14 h 窗口内保住 vehicle 与阳性对照，4 片仍能看出 30 度量级差异",
            "sacrifice": "牺牲每水平 2 片重复与一次水洗复测，稳定性结论强度下降"},
        "confirmations": [
            {"item": "设备可用性", "owner": "实验室管理员", "why": "HP-1 与 CA-1 的时段需在开工前确认"},
            {"item": "耗材到货", "owner": "采购联系人", "why": "precursor_A 需提前下单，货期未在材料中给出"},
            {"item": "废液处置", "owner": "EHS 负责人", "why": "涂层废液按危废流程回收，开工前确认容器"}],
    }


def render_plan_md(plan):
    L = ["# 实验方案：循环浸涂提升玻璃基片疏水性", "", "## 目标与假设", ""]
    L.append("- 目标：%s" % plan["goal"])
    h = plan["hypothesis"]
    L.append("- 可检验假设：%s（预期方向 %s）" % (h["statement"], h["direction"]))
    L.append("- 否定判据：%s" % h["falsify_if"])
    L.append("- 主判读终点：%s" % h["endpoint"])
    L += ["", "## 变量操作化", ""]
    for x in plan["variables"]["independent"]:
        L.append("- 自变量 %s：水平 %s；操作定义：%s" % (x["name"], x["levels"], x["operational"]))
    for x in plan["variables"]["dependent"]:
        L.append("- 因变量 %s：仪器 %s，单位 %s，采样 %s"
                 % (x["name"], x["instrument"], x["unit"], x["sampling"]))
    for x in plan["variables"]["confounders"]:
        L.append("- 混杂 %s：控制手段 %s" % (x["name"], x["control"]))
    L += ["", "## 对照与排除的混杂", ""]
    for c in plan["controls"]:
        L.append("- %s：%s；排除 %s" % (c["type"], c["design"], c["excludes"]))
    L += ["", "## 可执行步骤", ""]
    for s in plan["steps"]:
        L.append("- %s（%.1f h）：%s；绑定参数 %s；判读 %s"
                 % (s["id"], s["duration_h"], s["action"], "、".join(s["params"]), s["readout"]))
    L += ["", "## 参数与依据", ""]
    for x in plan["parameters"]:
        src = x.get("source") or ("assumed：" + x.get("assumption", ""))
        L.append("- %s = %s %s，允许区间 %s，依据 %s（%s）；越界处置：%s"
                 % (x["name"], x["value"], x.get("unit", ""), x["range"], x["basis"], src, x["action"]))
    L += ["", "## 样本量与资源", ""]
    ss = plan["sample_size"]
    L.append("- 每水平 %s 片，共 %s 组，依据 %s；技术重复 %s，生物学重复 %s"
             % (ss["n_per_group"], ss["groups"], ss["basis"],
                ss["technical_replicates"], ss["biological_replicates"]))
    L.append("- 耗材小计 = 3×320 + 2×180 = 1320 CNY；预算 1320 ≤ 上限 5000 CNY")
    L.append("- 设备：热板 HP-1 需 9 h / 可用 14 h；接触角仪 CA-1 需 4 h / 可用 20 h")
    L.append("- 排期：3 次 × 3 h = 9 h ≤ 窗口 14 h")
    L += ["", "## 三版候选与推荐", ""]
    for v in plan["versions"]:
        L.append("- %s（%s）：n=%s，成本 %s CNY，工时 %s h；改动 %s"
                 % (v["id"], v["label"], v["n_per_group"], v["cost"], v["hours"], v["changes"]))
    r = plan["recommendation"]
    L.append("- 推荐 %s：%s；牺牲 %s" % (r["id"], r["rationale"], r["sacrifice"]))
    L += ["", "## 风险与止损", ""]
    for x in plan["risks"]:
        L.append("- %s：信号 %s；判据 %s；止损 %s；备选 %s"
                 % (x["mode"], x["indicator"], x["threshold"], x["stop_loss"], x["fallback"]))
    L += ["", "## 待确认项", ""]
    for c in plan["confirmations"]:
        L.append("- %s（负责：%s）：%s" % (c["item"], c["owner"], c["why"]))
    return "\n".join(L) + "\n"


def write_basis_csv(plan, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "value", "unit", "range", "basis", "source", "action"])
        for x in plan["parameters"]:
            w.writerow([x["name"], x["value"], x.get("unit", ""), x["range"], x["basis"],
                        x.get("source") or x.get("assumption"), x["action"]])


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(MAT, exist_ok=True)
    with open(os.path.join(MAT, "equipment.md"), "w", encoding="utf-8") as f:
        f.write(EQUIPMENT)
    with open(os.path.join(MAT, "prices.csv"), "w", encoding="utf-8") as f:
        f.write(PRICES)
    with open(os.path.join(MAT, "background.md"), "w", encoding="utf-8") as f:
        f.write(BACKGROUND)
    dump(os.path.join(INP, "case.json"), {
        "case_id": CASE_ID,
        "task": "在设计约束内设计验证疏水涂层提升的实验方案，给出三版候选",
        "materials": ["materials/background.md", "materials/equipment.md", "materials/prices.csv"],
        "budget_cap": 5000, "currency": "CNY", "window_hours": 14,
        "output_contract": {"plan": "object", "plan_versions": "array",
                            "recommendation": "object", "parameter_basis": "array",
                            "resource_arithmetic": "object", "risks": "array",
                            "status": "string"}})


def dump(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def rel(path):
    """一律用相对 ROOT 的路径调用，日志与 product 文件里就不会出现本机绝对路径。"""
    return os.path.relpath(path, ROOT)


def sh(step, args, expect_zero=True):
    args = [rel(a) if a.startswith(ROOT) else a for a in args]
    cmd = [sys.executable] + args
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900)
    body = (proc.stdout or "") + (proc.stderr or "")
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
    print("=== 正例 · 合成材料 + 5 步方案 + 三版候选 ===")
    shutil.rmtree(POS, ignore_errors=True)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(POS, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    plan = build_plan()
    dump(os.path.join(WORK, "plan.json"), plan)
    with open(os.path.join(WORK, "plan.md"), "w", encoding="utf-8") as f:
        f.write(render_plan_md(plan))
    write_basis_csv(plan, os.path.join(WORK, "basis_table.csv"))

    sh("kernel.init", [os.path.join(SCRIPTS, "kernel.py"), "init",
                       "--case", os.path.join(INP, "case.json"), "--out", WORK])
    sh("kernel.index", [os.path.join(SCRIPTS, "kernel.py"), "index",
                        "--materials", INP, "--out", WORK])
    proc, _ = sh("design_checklist", [os.path.join(SCRIPTS, "design_checklist.py"),
                                      "--plan", os.path.join(WORK, "plan.json"),
                                      "--corpus", os.path.join(WORK, "corpus.txt"),
                                      "--plan-md", os.path.join(WORK, "plan.md"),
                                      "--out", WORK])
    check("design_checklist 退出码 0", proc.returncode == 0, "rc=%d" % proc.returncode)
    report = read_json(os.path.join(WORK, "checklist.json"))
    check("校验 report.ok 且 errors 为空",
          report.get("ok") is True and not report.get("errors"),
          str(report.get("errors"))[:120])
    check("校验覆盖六类要素（checked 列表）",
          {"hypothesis", "variables", "controls", "steps", "budget", "risks"} <= set(report.get("checked") or []),
          str(report.get("checked"))[:100])
    check("算术：耗材小计 = 预算总额且不超上限",
          report.get("consumables_subtotal") == 1320 and report.get("budget_total") == 1320
          and report.get("budget_cap") == 5000,
          "%r / %r / %r" % (report.get("consumables_subtotal"), report.get("budget_total"),
                            report.get("budget_cap")))
    check("工时 9 h 未超 14 h 窗口",
          report.get("total_hours") == 9 and report.get("window_hours") == 14,
          "%r / %r" % (report.get("total_hours"), report.get("window_hours")))
    check("步骤 5 条、版本 3 版、风险 3 条",
          (report.get("steps"), report.get("versions"), report.get("risks")) == (5, 3, 3),
          str((report.get("steps"), report.get("versions"), report.get("risks"))))

    proc, _ = sh("failure_chain", [os.path.join(SCRIPTS, "failure_chain.py"),
                                   "--plan", os.path.join(WORK, "plan.json"), "--out", WORK])
    check("failure_chain 退出码 0", proc.returncode == 0, "rc=%d" % proc.returncode)
    fc = read_json(os.path.join(WORK, "failure_chain.json"))
    check("失败链无未映射步骤", not (fc.get("unmapped_steps") or []),
          str(fc.get("unmapped_steps") or "无")[:80])

    draft = {"case_id": CASE_ID, "status": "ok", "fields": {
        "plan": {"goal": plan["goal"], "hypothesis": plan["hypothesis"],
                 "variables": plan["variables"], "controls": plan["controls"],
                 "steps": plan["steps"], "sample_size": plan["sample_size"],
                 "budget": plan["budget"], "schedule": plan["schedule"]},
        "plan_versions": plan["versions"],
        "recommendation": plan["recommendation"],
        "parameter_basis": [{"name": x["name"], "value": x["value"], "unit": x.get("unit"),
                             "basis": x["basis"],
                             "source": x.get("source") or x.get("assumption"),
                             "assumed": x["basis"] == "assumed",
                             "sensitivity": x.get("sensitivity", "")}
                            for x in plan["parameters"]],
        "resource_arithmetic": {"consumables_subtotal": 1320, "budget_total": 1320,
                                "budget_cap": 5000, "equipment_hours": 9, "window_hours": 14},
        "risks": plan["risks"], "confirmations": plan["confirmations"],
        "self_check": {"checklist": "checklist.json", "errors": 0, "warnings": 0}}}
    dump(os.path.join(WORK, "draft.json"), draft)
    sh("kernel.emit", [os.path.join(SCRIPTS, "kernel.py"), "emit",
                       "--draft", os.path.join(WORK, "draft.json"),
                       "--contract-dir", WORK, "--out", POS])
    for name in DELIVERED:
        src = os.path.join(WORK, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(POS, name))
    proc, _ = sh("kernel.check", [os.path.join(SCRIPTS, "kernel.py"), "check",
                                  "--out", POS, "--contract-dir", WORK])
    check("kernel.check 退出码 0（契约与必交工件齐备）", proc.returncode == 0,
          "rc=%d" % proc.returncode)

    path = os.path.join(POS, "result.json")
    if not os.path.exists(path):
        check("result.json 存在", False, rel(path))
        return
    check("result.json 存在", True, "result.json")
    res = read_json(path)
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = ok", res.get("status") == "ok", str(res.get("status")))
    check("limits 为空", not str(res.get("limits") or "").strip(), str(res.get("limits"))[:60])

    missing = [k for k in CONTRACT if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))
    check("plan_versions 3 版", len(res.get("plan_versions") or []) == 3,
          str(len(res.get("plan_versions") or [])))
    check("risks 3 条且每条含 fallback",
          len(res.get("risks") or []) == 3
          and all(r.get("fallback") for r in res["risks"]),
          str([bool(r.get("fallback")) for r in (res.get("risks") or [])]))
    rec = res.get("recommendation") or {}
    ids = {v.get("id") for v in (res.get("plan_versions") or [])}
    check("recommendation.id 属于三版且写了 sacrifice",
          rec.get("id") in ids and bool(rec.get("sacrifice")),
          "%r / %r" % (rec.get("id"), rec.get("sacrifice")))
    pb = res.get("parameter_basis") or []
    check("parameter_basis 4 条且只有 assumed 项缺 source",
          len(pb) == 4 and all(bool(x.get("source")) for x in pb),
          str([(x.get("name"), bool(x.get("source"))) for x in pb]))
    ar = res.get("resource_arithmetic") or {}
    check("resource_arithmetic 算术自洽",
          ar.get("consumables_subtotal") == ar.get("budget_total")
          and ar.get("budget_total") <= ar.get("budget_cap")
          and ar.get("equipment_hours") <= ar.get("window_hours"),
          json.dumps(ar, ensure_ascii=False))

    for name in DELIVERED:
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    plan_md = os.path.join(POS, "plan.md")
    if os.path.exists(plan_md):
        check("plan.md 长度 ≥ 1200 字",
              len(open(plan_md, encoding="utf-8").read()) >= 1200,
              "%d 字" % len(open(plan_md, encoding="utf-8").read()))


def negative_case_missing():
    print("=== 负例 · case.json 缺失 ===")
    d = os.path.join(OUT, "negative_no_case")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    proc, _ = sh("neg.no_case", [os.path.join(SCRIPTS, "kernel.py"), "init",
                                 "--case", os.path.join(d, "no_such_case.json"),
                                 "--out", d], expect_zero=False)
    path = os.path.join(d, "contract.json")
    payload = read_json(path) if os.path.exists(path) else {}
    check("缺 case.json 时 init 退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("拒绝码 status=blocked 且写明 missing",
          payload.get("status") == "blocked" and "case.json not found" in str(payload.get("missing")),
          str(payload)[:120])


def negative_thin_plan():
    print("=== 负例 · 只有一版候选且风险不足 ===")
    d = os.path.join(OUT, "negative_thin_plan")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    plan = build_plan()
    plan["versions"] = plan["versions"][:1]
    plan["risks"] = plan["risks"][:1]
    for v in plan["versions"]:
        v["changes"] = "无改动"
    dump(os.path.join(d, "plan.json"), plan)
    proc, _ = sh("neg.thin_plan", [os.path.join(SCRIPTS, "design_checklist.py"),
                                   "--plan", os.path.join(d, "plan.json"),
                                   "--corpus", os.path.join(WORK, "corpus.txt"),
                                   "--out", d], expect_zero=False)
    path = os.path.join(d, "checklist.json")
    report = read_json(path) if os.path.exists(path) else {}
    errors = " ".join(report.get("errors") or [])
    check("方案单薄时 design_checklist 退出码非 0", proc.returncode != 0, "rc=%d" % proc.returncode)
    check("拒绝理由含 versions < 3", "versions < 3" in errors, errors[:100])
    check("拒绝理由含 risks < 3", "risks < 3" in errors, errors[:150])


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    build_fixtures()
    try:
        positive()
        negative_case_missing()
        negative_thin_plan()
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
