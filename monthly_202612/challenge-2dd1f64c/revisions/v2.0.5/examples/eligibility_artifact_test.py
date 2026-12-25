#!/usr/bin/env python3
"""合成词边界、资格元数据缺失、非法 k 与 CSV 引号保真探针。"""
import csv
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("rank_under_test", ROOT / "scripts/rank.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

def record(title):
    return {"title": title, "abstract": "", "matched_blocks": [], "score": 0}

rec = mod.score_record(record("Cellular mechanisms in disease"), [["cell"]])
check("cell 不得作为 cellular 的子串命中", rec["score"] == 0, rec)
rec = mod.score_record(record("Cell biology in disease"), [["cell"]])
check("独立单词 cell 正常命中", rec["score"] > 0, rec)

with tempfile.TemporaryDirectory(prefix="rank-eligibility-") as tmp:
    tmp = Path(tmp)
    materials = tmp / "input"
    materials.mkdir()
    title = 'Cell "therapy", phase I'
    case = {"case_id": "synthetic-eligibility", "task": "screen records",
            "concepts": [["cell"]], "year_from": 2020, "k": "not-a-number",
            "output_contract": ["ranked_candidates", "recall_check", "uncertainty"]}
    (materials / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    with (materials / "records.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["title", "abstract", "year"])
        writer.writerow([title, "Cell therapy study", ""])
        writer.writerow(["Cellular mechanisms", "Cell therapy study", ""])
    out = tmp / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/run_case.py"),
                           "--case", str(materials / "case.json"), "--materials", str(materials),
                           "--work", str(tmp / "work"), "--out", str(out)],
                          capture_output=True, text=True, timeout=120)
    result_path = out / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    ranked = result.get("ranked_candidates") or []
    selected = next((r for r in ranked if r.get("title") == title), {})
    check("缺年份且设置年份窗时不得自动 include",
          bool(ranked) and all(r.get("decision") == "maybe" for r in ranked), ranked)
    check("非法 k 回退到 10 并留下不确定性",
          result.get("recall_check", {}).get("k") == 10
          and any("非法 k/top_k" in x for x in result.get("uncertainty") or []),
          {"recall": result.get("recall_check"), "uncertainty": result.get("uncertainty")})
    csv_path = out / "ranked_candidates.csv"
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8", newline=""))) if csv_path.exists() else []
    check("CSV 双引号按标准转义且标题逐字保留",
          any(r.get("title") == title for r in rows), rows)
    check("真实入口未因非法 k 崩溃", proc.returncode == 0 and result.get("status") != "blocked",
          {"rc": proc.returncode, "status": result.get("status"), "stderr": proc.stderr[-200:]})

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
