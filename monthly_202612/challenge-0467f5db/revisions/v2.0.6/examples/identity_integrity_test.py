#!/usr/bin/env python3
"""合成身份冲突/作者姓名/缺失文件探针；SKILL_ROOT 可指向基线或候选。"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
spec = importlib.util.spec_from_file_location("coverage_under_test", ROOT / "scripts/coverage_audit.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

def ref(doi="", authors="Smith, John"):
    return {"doi": doi, "title": "A stable trial", "authors": authors, "year": "2024"}

def hit(doi="", authors="Smith, John"):
    return {"record_id": "H1", "doi": doi, "title": "A stable trial", "authors": authors, "year": "2024"}

out = mod.match_reference(ref("10.1000/ref", "Smith, John; Doe, Jane"),
                          [hit("10.1000/other", "Smith, John; Doe, Jane")])
check("不同 DOI 不得凭相同标题确认为 hit", out["status"] == "uncertain", out)
check("DOI 冲突须结构化标记", out["doi_conflict"] is True, out)
out = mod.match_reference(ref(authors="Smith, John; Doe, Jane"),
                          [hit(authors="John Smith; Jane Doe")])
check("Family,Given 与 Given Family 可等价匹配", out["status"] == "hit", out)
out = mod.match_reference(ref(authors="John Smith"), [hit(authors="John Doe")])
check("同名的不同作者不得误命中", out["status"] == "uncertain", out)
out = mod.match_reference(ref("10.1000/same"), [dict(hit("10.1000/same"), title="Different title")])
check("相同有效 DOI 仍走精确匹配", out["status"] == "hit", out)
out = mod.match_reference(ref(authors="John Smith"), [hit(authors="John Smith")])
check("常规 Given Family 正例不回归", out["status"] == "hit", out)

with tempfile.TemporaryDirectory(prefix="coverage-missing-") as tmp:
    tmp = Path(tmp)
    refs = tmp / "refs.csv"
    refs.write_text("ref_id,title,authors,year\nR1,A stable trial,Smith John,2024\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/coverage_audit.py"),
                           "--input", str(tmp), "--refs", str(refs), "--hits", str(tmp / "absent.csv"),
                           "--out", str(tmp / "out")], capture_output=True, text=True, timeout=60)
    result_path = tmp / "out/result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    check("显式缺失 hits 写出 blocked 且无 traceback",
          proc.returncode == 1 and result.get("status") == "blocked"
          and "explicit_file_missing" in result.get("reason", "")
          and "Traceback" not in proc.stderr,
          {"rc": proc.returncode, "status": result.get("status"), "stderr": proc.stderr[-200:]})

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
