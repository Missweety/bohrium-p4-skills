#!/usr/bin/env python3
"""清洗产物一致性审计（audit.py）与 gain_tool 探针。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
MAIN = ROOT / "scripts" / "main.py"
AUDIT = ROOT / "scripts" / "audit.py"
GAIN = ROOT / "scripts" / "gain_tool.py"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


with tempfile.TemporaryDirectory(prefix="f4bc_audit_") as td:
    tmp = Path(td)
    case_dir = tmp / "case"
    case_dir.mkdir()
    case = {
        "case_id": "synth-audit",
        "fields": [{"name": "capacity", "value_from": "capacity_raw", "unit": "mAh/g",
                    "precision": 1, "range": [0, 2000]}],
        "rows": [
            {"row_id": "r1", "source_id": "D1", "capacity_raw": "1.2 Ah/g"},
            {"row_id": "r2", "source_id": "D1", "capacity_raw": "—"},
            {"row_id": "r3", "source_id": "D2", "capacity_raw": "2500 mAh g-1"},
        ],
    }
    (case_dir / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    out = tmp / "out"
    proc = subprocess.run([sys.executable, str(MAIN), str(case_dir), str(out)],
                          capture_output=True, text=True, timeout=60)
    res = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").exists() else {}
    check("main.py 运行并产出（partial: 缺失+越界）",
          proc.returncode == 1 and res.get("status") == "partial"
          and res.get("summary", {}).get("pending") == 2, res.get("summary"))

    r = subprocess.run([sys.executable, str(AUDIT), "--case", str(case_dir), "--out", str(out),
                        "--json", str(tmp / "audit.json")], capture_output=True, text=True, timeout=60)
    rep = json.loads((tmp / "audit.json").read_text(encoding="utf-8")) if (tmp / "audit.json").exists() else {}
    check("audit 对合法产物通过", r.returncode == 0 and rep.get("ok") is True,
          [c["name"] for c in rep.get("checks", []) if not c["ok"]])

    # tamper 1: invalid rule id in changes.jsonl
    bad1 = tmp / "bad1"
    shutil.copytree(out, bad1)
    lines = (bad1 / "changes.jsonl").read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["rule_id"] = "R-999"
    lines[0] = json.dumps(first, ensure_ascii=False)
    (bad1 / "changes.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    r1 = subprocess.run([sys.executable, str(AUDIT), "--case", str(case_dir), "--out", str(bad1),
                         "--json", str(tmp / "a1.json")], capture_output=True, text=True, timeout=60)
    rep1 = json.loads((tmp / "a1.json").read_text(encoding="utf-8"))
    check("audit 揪出非法 rule_id", r1.returncode == 1 and rep1.get("ok") is False
          and any("change_rule_ids_valid" in e for e in rep1.get("errors", [])), rep1.get("errors"))

    # tamper 2: missing row in clean_table
    bad2 = tmp / "bad2"
    shutil.copytree(out, bad2)
    ct = json.loads((bad2 / "clean_table.json").read_text(encoding="utf-8"))
    ct["rows"] = [x for x in ct["rows"] if x.get("row_id") != "r2"]
    (bad2 / "clean_table.json").write_text(json.dumps(ct, ensure_ascii=False), encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(AUDIT), "--case", str(case_dir), "--out", str(bad2),
                         "--json", str(tmp / "a2.json")], capture_output=True, text=True, timeout=60)
    rep2 = json.loads((tmp / "a2.json").read_text(encoding="utf-8"))
    check("audit 揪出行丢失", r2.returncode == 1 and any("row_closure" in e for e in rep2.get("errors", [])),
          rep2.get("errors"))

    # tamper 3: pending count mismatch in result.json
    bad3 = tmp / "bad3"
    shutil.copytree(out, bad3)
    rr = json.loads((bad3 / "result.json").read_text(encoding="utf-8"))
    rr["summary"]["pending"] = 0
    (bad3 / "result.json").write_text(json.dumps(rr, ensure_ascii=False), encoding="utf-8")
    r3 = subprocess.run([sys.executable, str(AUDIT), "--case", str(case_dir), "--out", str(bad3),
                         "--json", str(tmp / "a3.json")], capture_output=True, text=True, timeout=60)
    rep3 = json.loads((tmp / "a3.json").read_text(encoding="utf-8"))
    check("audit 揪出 pending 计数不符", r3.returncode == 1
          and any("pending_count_matches" in e for e in rep3.get("errors", [])), rep3.get("errors"))

    # ---- gain_tool ----
    base_res = {"case_id": "synth-audit", "status": "partial",
                "summary": {"rows_in": 3, "rows_out": 3, "changes": 2, "pending": 2, "conflicts": 0,
                            "duplicates_merged": 0, "unmapped_fields": [],
                            "pending_by_code": {"missing_value": 1, "out_of_range": 1}},
                "rules_applied": [{"id": "R-001", "hits": 2}]}
    cand_res = {"case_id": "synth-audit", "status": "success",
                "summary": {"rows_in": 3, "rows_out": 3, "changes": 3, "pending": 0, "conflicts": 0,
                            "duplicates_merged": 1, "unmapped_fields": [],
                            "pending_by_code": {}},
                "rules_applied": [{"id": "R-001", "hits": 4}]}
    bp, cp = tmp / "base_result.json", tmp / "cand_result.json"
    bp.write_text(json.dumps(base_res, ensure_ascii=False), encoding="utf-8")
    cp.write_text(json.dumps(cand_res, ensure_ascii=False), encoding="utf-8")

    def run_g(args):
        return subprocess.run([sys.executable, str(GAIN)] + args, capture_output=True, text=True, timeout=60)

    g1 = run_g(["measure", str(bp), "--case", str(case_dir), "--out", str(tmp / "bm.json")])
    g2 = run_g(["measure", str(cp), "--case", str(case_dir), "--out", str(tmp / "cm.json")])
    bm = json.loads((tmp / "bm.json").read_text(encoding="utf-8"))
    check("measure 产出指标与输入指纹",
          g1.returncode == 0 and g2.returncode == 0 and bm.get("input_fingerprint")
          and bm["metrics"]["pending"] == 2 and bm["metrics"]["rules_hit_total"] == 2, bm["metrics"])
    g3 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"), "--out", str(tmp / "gain.json")])
    gain = json.loads((tmp / "gain.json").read_text(encoding="utf-8"))
    check("compare 判定 improved", g3.returncode == 0 and gain["summary"]["verdict"] == "improved"
          and gain["same_input"] is True and gain["deltas"]["pending"]["delta"] == -2, gain["summary"])
    (tmp / "claim_bad.json").write_text(json.dumps({"pending": -9}), encoding="utf-8")
    g4 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"),
                "--claim", str(tmp / "claim_bad.json"), "--out", str(tmp / "badg.json")])
    check("claim 不一致退出码 1", g4.returncode == 1
          and json.loads((tmp / "badg.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "claim_mismatch")
    # different case input -> input_mismatch
    case2 = tmp / "case2"
    case2.mkdir()
    (case2 / "case.json").write_text(json.dumps(dict(case, case_id="synth-audit", rows=case["rows"][:1]),
                                                ensure_ascii=False), encoding="utf-8")
    run_g(["measure", str(cp), "--case", str(case2), "--out", str(tmp / "cm2.json")])
    g5 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm2.json"), "--out", str(tmp / "mis.json")])
    check("不同输入批次判 input_mismatch",
          g5.returncode == 1 and json.loads((tmp / "mis.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "input_mismatch")
    g6 = run_g(["inject", str(cp), "--gain", str(tmp / "gain.json"), "--out", str(tmp / "injected.json")])
    inj = json.loads((tmp / "injected.json").read_text(encoding="utf-8"))
    check("inject 写入 gain 块与计算命令",
          g6.returncode == 0 and "gain" in inj
          and len(inj["gain"].get("computation_commands", [])) >= 4, inj.get("gain", {}).keys())

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
