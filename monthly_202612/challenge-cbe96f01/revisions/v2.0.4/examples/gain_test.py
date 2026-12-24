#!/usr/bin/env python3
"""引用与事实核验 gain_tool 探针：findings 集合差 / gold 命中率 / inject / verify 防伪造。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
GAIN = ROOT / "scripts" / "gain_tool.py"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


def finding(fid, facet, judgment, quote, basis=""):
    return {"id": fid, "facet": facet, "judgment": judgment, "severity": "major",
            "basis": basis or quote, "action": "fix",
            "evidence": [{"source_id": "manuscript.md", "locator": "p.1/para.1", "quote": quote}]}


base = {"case_id": "cbe-1", "findings": [
    finding("F-01", "facts", "confirmed_error", "alpha cohort received 10 mg daily dose"),
    finding("F-02", "citation_support", "partial_support", "beta trial supports causal protection"),
]}
cand = {"case_id": "cbe-1", "findings": [
    finding("F-01", "facts", "confirmed_error", "alpha cohort received 10 mg daily dose"),
    finding("F-02", "citation_support", "partial_support", "beta trial supports causal protection"),
    finding("F-03", "statistics", "confirmed_error", "gamma analysis reported p=0.03 difference"),
]}
gold = {"issues": [
    {"facet": "facts", "quote_contains": "alpha cohort received 10 mg", "expected_judgment": "confirmed_error"},
    {"facet": "statistics", "quote_contains": "gamma analysis reported p=0.03"},
]}

with tempfile.TemporaryDirectory(prefix="cbe_gain_") as td:
    tmp = Path(td)
    bp, cp, gp = tmp / "base.json", tmp / "cand.json", tmp / "gold.json"
    bp.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    cp.write_text(json.dumps(cand, ensure_ascii=False), encoding="utf-8")
    gp.write_text(json.dumps(gold, ensure_ascii=False), encoding="utf-8")

    def run(args):
        return subprocess.run([sys.executable, str(GAIN)] + args, capture_output=True, text=True, timeout=60)

    r1 = run(["compare", str(bp), str(cp), "--gold", str(gp), "--out", str(tmp / "gain.json")])
    g = json.loads((tmp / "gain.json").read_text(encoding="utf-8")) if (tmp / "gain.json").exists() else {}
    check("compare 集合差正确", r1.returncode == 0 and g.get("counts") == {
        "baseline": 2, "candidate": 3, "new": 1, "lost": 0, "shared": 2}, g.get("counts"))
    check("gold 命中率/精确率/召回率/误报率实算",
          g["baseline_scores"]["precision"] == 0.5 and g["baseline_scores"]["recall"] == 0.5
          and g["candidate_scores"]["recall"] == 1.0
          and abs(g["candidate_scores"]["precision"] - 2 / 3) < 1e-3
          and abs(g["candidate_scores"]["fpr"] - 1 / 3) < 1e-3,
          (g.get("baseline_scores"), g.get("candidate_scores")))
    check("verdict improved", g["summary"]["verdict"] == "improved", g["summary"])

    r2 = run(["compare", str(bp), str(cp), "--out", str(tmp / "nogold.json")])
    g2 = json.loads((tmp / "nogold.json").read_text(encoding="utf-8"))
    check("无 gold 时指标为 null 且 verdict=no_gold",
          g2["summary"]["verdict"] == "no_gold" and g2["candidate_scores"]["recall"] is None
          and g2["delta"]["recall"] is None, g2["summary"])

    res_path = tmp / "result.json"
    res_path.write_text(json.dumps(cand, ensure_ascii=False), encoding="utf-8")
    r3 = run(["inject", str(res_path), "--gain", str(tmp / "gain.json")])
    injected = json.loads(res_path.read_text(encoding="utf-8"))
    check("inject 写入 gain 与命令", r3.returncode == 0 and isinstance(injected.get("gain"), dict)
          and "compare" in injected["gain"].get("command", ""), injected.get("gain", {}).keys())

    r4 = run(["verify", str(res_path), "--base", str(bp), "--cand", str(cp), "--gold", str(gp)])
    check("verify 与重算一致通过", r4.returncode == 0 and '"ok": true' in r4.stdout, r4.stdout[:200])

    injected["gain"]["candidate_scores"]["recall"] = 0.1
    injected["gain"]["delta"]["recall"] = 0.1
    res_path.write_text(json.dumps(injected, ensure_ascii=False), encoding="utf-8")
    r5 = run(["verify", str(res_path), "--base", str(bp), "--cand", str(cp), "--gold", str(gp)])
    check("verify 揪出手填/篡改 gain（gain_fabricated）",
          r5.returncode == 1 and "gain_fabricated" in r5.stdout, r5.stdout[:250])

    other = dict(cand, case_id="other-2")
    op = tmp / "other.json"
    op.write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
    r6 = run(["compare", str(bp), str(op), "--out", str(tmp / "mis.json")])
    check("不同 case_id 判 input_mismatch", r6.returncode == 1
          and json.loads((tmp / "mis.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "input_mismatch")

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
