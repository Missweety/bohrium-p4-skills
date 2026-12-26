#!/usr/bin/env python3
"""合成 DOI/PMID 精确合并与传递桥接冲突探针。"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
spec = importlib.util.spec_from_file_location("merge_under_test", ROOT / "scripts/merge_records.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

def cluster(rows):
    collector = mod.Collector()
    records = [mod.normalize_record(dict(row, _file="synthetic.json", _locator=str(i)),
                                    "R%05d" % (i + 1), collector, {})
               for i, row in enumerate(rows)]
    uf, exact, fuzzy, near = mod.cluster_records(records, 0.9, 1, False, collector)
    return records, collector, uf, near

def internal_conflicts(records, uf):
    groups = {}
    for i, record in enumerate(records):
        groups.setdefault(uf.find(i), []).append(record)
    return [(root, field) for root, members in groups.items() for field in ("doi", "pmid")
            if len({r[field] for r in members if r[field]}) > 1]

same_title = "A stable bibliographic record"
rows = [
    {"source_db": "a", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": "111"},
    {"source_db": "b", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": "222"},
]
records, collector, uf, near = cluster(rows)
check("同 DOI 不同 PMID 不得合并", len({uf.find(i) for i in range(2)}) == 2)
check("直接标识冲突须产生 error", any(i["code"] == "identifier_conflict" and i["severity"] == "error"
                                      for i in collector.issues), collector.issues)
check("冲突对进入待复核清单", any(n.get("group_type") == "exact_identifier_conflict" for n in near), near)
check("最终簇内部无 DOI/PMID 多值冲突", not internal_conflicts(records, uf))

bridge = [
    {"source_db": "a", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": ""},
    {"source_db": "b", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": "111"},
    {"source_db": "c", "title": same_title, "year": "2024", "doi": "10.1000/y", "pmid": "111"},
]
records, collector, uf, near = cluster(bridge)
check("缺失中间字段不得传递桥接两个 DOI", len({uf.find(i) for i in range(3)}) == 2)
check("桥接案例最终簇内部无标识冲突", not internal_conflicts(records, uf), internal_conflicts(records, uf))

normal = [
    {"source_db": "a", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": "111"},
    {"source_db": "b", "title": same_title, "year": "2024", "doi": "10.1000/x", "pmid": "111"},
]
records, collector, uf, near = cluster(normal)
check("一致 DOI+PMID 正常合并", len({uf.find(i) for i in range(2)}) == 1
      and not collector.issues, collector.issues)

with tempfile.TemporaryDirectory(prefix="merge-conflict-") as tmp:
    tmp = Path(tmp)
    (tmp / "in").mkdir()
    (tmp / "in/data.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/merge_records.py"),
                           "--input", str(tmp / "in"), "--out", str(tmp / "out")],
                          capture_output=True, text=True, timeout=60)
    payload_path = tmp / "out/merged.json"
    payload = json.loads(payload_path.read_text(encoding="utf-8")) if payload_path.exists() else {}
    check("真实 CLI 对标识冲突非零退出并保留审计",
          proc.returncode == 2 and payload.get("stats", {}).get("clusters") == 2
          and any(i.get("code") == "identifier_conflict" for i in payload.get("issues", [])),
          {"rc": proc.returncode, "stats": payload.get("stats")})

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
