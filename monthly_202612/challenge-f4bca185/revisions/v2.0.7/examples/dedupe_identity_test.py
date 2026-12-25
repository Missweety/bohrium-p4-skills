#!/usr/bin/env python3
"""数值等价去重与缺失来源不得合并的真实 CLI 探针。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
checks = []
def check(name, condition, detail=""):
    checks.append(bool(condition)); print(("PASS " if condition else "FAIL ") + name, detail)

case = {"case_id": "synthetic-dedupe-key", "fields": [
            {"name": "capacity", "value_from": "raw", "unit": "mAh/g", "precision": 2}],
        "key_fields": ["material"], "dedupe_on": ["capacity"], "rows": [
            {"row_id": "r1", "source_id": "DOC-A", "material": "X", "raw": "1.0 mAh/g"},
            {"row_id": "r2", "source_id": "DOC-A", "material": "X", "raw": "1 mAh/g"},
            {"row_id": "r3", "source_id": "DOC-B", "material": "Y", "raw": "2.0 mAh/g"},
            {"row_id": "r4", "source_id": "DOC-C", "material": "Y", "raw": "2.0 mAh/g"}]}
with tempfile.TemporaryDirectory(prefix="dedupe-key-") as tmp:
    tmp = Path(tmp); case_dir = tmp / "case"; case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(case), encoding="utf-8")
    out = tmp / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/main.py"), str(case_dir), str(out)],
                          capture_output=True, text=True, timeout=60)
    table_path = out / "clean_table.json"
    table = json.loads(table_path.read_text(encoding="utf-8")) if table_path.exists() else {}
    rows = {r["row_id"]: r for r in table.get("rows", [])}
    check("同一来源 1.0 与 1 按清洗后数值合并", "r2" in rows.get("r1", {}).get("merged_row_ids", []),
          rows.get("r1"))
    check("不同来源的同值记录不得自动合并", rows.get("r4", {}).get("duplicate_kind") == "same_key_different_source", rows.get("r4"))
    pending_path = out / "pending.json"
    pending = json.loads(pending_path.read_text(encoding="utf-8")) if pending_path.exists() else {}
    pending_items = pending.get("items", []) if isinstance(pending, dict) else pending
    check("不同来源的同值记录进入复核", any(x.get("row_id") == "r4"
          and x.get("code") == "same_key_different_source" for x in pending_items), pending)
print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
