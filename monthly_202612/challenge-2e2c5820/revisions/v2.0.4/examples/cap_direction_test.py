#!/usr/bin/env python3
"""合成资源上限方向、表头列与正常状态否定探针。"""
import importlib.util
import os
from pathlib import Path
import sys

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
spec = importlib.util.spec_from_file_location("feasibility_under_test", ROOT / "scripts/feasibility_audit.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

def conflicts(resource_lines, plan="使用离心机B，12000 rpm。"):
    plan_lines = [(1, plan)]
    docs = [("plan.md", plan_lines), ("equipment.csv", list(enumerate(resource_lines, 1)))]
    return mod.param_conflicts(plan_lines, docs, {"plan.md"}, "plan.md")

ordinary = ["设备,参数", "离心机A,最高 10000 rpm", "离心机B,12000 rpm"]
check("同文件普通量值不得冒充实上限", not conflicts(ordinary), conflicts(ordinary))
lower = ["设备,参数", "离心机A,最高 10000 rpm", "离心机B,最低 1000 rpm"]
check("最低值不得按最高值反向比较", not conflicts(lower), conflicts(lower))
header = ["设备,最高转速,状态", "高速离心机,10000 rpm,可用"]
result = conflicts(header, "使用高速离心机，12000 rpm。")
check("上限表头列仍可识别真实超限", len(result) == 1 and result[0]["status"] == "conflict", result)
check("无停机记录是正常状态", not mod.negated("离心机运行正常，无停机记录"))
check("真实停机仍为否定证据", mod.negated("离心机已停机"))
check("无故障排查记录不能证明设备正常", mod.negated("离心机无故障排查记录"))
print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
