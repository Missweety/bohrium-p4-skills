#!/usr/bin/env python3
"""合成否定意图与章节授权范围探针。"""
import importlib.util
import os
from pathlib import Path
import sys

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
spec = importlib.util.spec_from_file_location("revision_under_test", ROOT / "scripts/check_revision.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
docs = mod.doc_index({"source.txt": {"version": "v1"}})
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

def action(request):
    return mod.plan_turn({"turn_id": "T", "request": request}, docs, "source.txt", [])

result = action("不要翻译成英文，只做清稿")
check("否定翻译后只执行清稿", [a["action"] for a in result["actions"]] == ["clean_for_submission"], result["actions"])
result = action("不是清稿，是翻译成英文")
check("否定清稿后选择忠实翻译", [a["action"] for a in result["actions"]] == ["faithful_translate"], result["actions"])
result = action("只清稿摘要")
check("章节授权收窄到摘要", result["actions"][0]["scope"] == "section:摘要", result["actions"])
result = action("只改首句并清稿")
check("首句窄范围不被章节规则覆盖", result["actions"][0]["scope"] == "first_sentence", result["actions"])
result = action("请完整翻译成英文")
check("普通完整翻译不回归", result["actions"][0]["action"] == "faithful_translate"
      and result["actions"][0]["scope"] == "full", result["actions"])
result = action("请清稿全文")
check("普通全文清稿不回归", result["actions"][0]["action"] == "clean_for_submission"
      and result["actions"][0]["scope"] == "full", result["actions"])
print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
