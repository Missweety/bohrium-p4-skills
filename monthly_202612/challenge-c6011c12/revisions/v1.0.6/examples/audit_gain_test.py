#!/usr/bin/env python3
"""系列图产物独立复核（audit.py）与 gain_tool 探针。"""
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
POS = ROOT / "examples" / "positive"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


with tempfile.TemporaryDirectory(prefix="c601_audit_") as td:
    tmp = Path(td)
    out = tmp / "out"
    p = subprocess.run([sys.executable, str(MAIN), str(POS), str(out)],
                       capture_output=True, text=True, timeout=120)
    res = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").exists() else {}
    check("main 对正例输出 success", p.returncode == 0 and res.get("status") == "success",
          (p.stderr or p.stdout)[-200:])
    r = subprocess.run([sys.executable, str(AUDIT), "--case", str(POS) + "/case.json",
                        "--out", str(out), "--json", str(tmp / "audit.json")],
                       capture_output=True, text=True, timeout=60)
    rep = json.loads((tmp / "audit.json").read_text(encoding="utf-8")) if (tmp / "audit.json").exists() else {}
    check("audit 对合法产物通过", r.returncode == 0 and rep.get("ok") is True,
          [c["name"] for c in rep.get("checks", []) if not c["ok"]])

    # tamper 1: modify an output svg -> sha mismatch
    bad1 = tmp / "bad1"
    shutil.copytree(out, bad1)
    svgs = list((bad1 / "figures").glob("*.svg"))
    if svgs:
        svgs[0].write_text(svgs[0].read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")
    r1 = subprocess.run([sys.executable, str(AUDIT), "--case", str(POS) + "/case.json",
                         "--out", str(bad1), "--json", str(tmp / "a1.json")],
                        capture_output=True, text=True, timeout=60)
    rep1 = json.loads((tmp / "a1.json").read_text(encoding="utf-8"))
    check("audit 揪出产物哈希不符", r1.returncode == 1 and rep1.get("ok") is False
          and any("outputs_hash_match" in e for e in rep1.get("errors", [])), rep1.get("errors"))

    # tamper 2: change declared checks_summary -> inconsistent
    bad2 = tmp / "bad2"
    shutil.copytree(out, bad2)
    rr = json.loads((bad2 / "result.json").read_text(encoding="utf-8"))
    rr["checks_summary"]["passed"] = 0
    (bad2 / "result.json").write_text(json.dumps(rr, ensure_ascii=False), encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(AUDIT), "--case", str(POS) + "/case.json",
                         "--out", str(bad2), "--json", str(tmp / "a2.json")],
                        capture_output=True, text=True, timeout=60)
    rep2 = json.loads((tmp / "a2.json").read_text(encoding="utf-8"))
    check("audit 揪出 checks_summary 不一致", r2.returncode == 1
          and any("checks_summary_consistent" in e for e in rep2.get("errors", [])), rep2.get("errors"))

    # tamper 3: missing output file
    bad3 = tmp / "bad3"
    shutil.copytree(out, bad3)
    prof = bad3 / "style_profile.json"
    if prof.exists():
        prof.unlink()
    r3 = subprocess.run([sys.executable, str(AUDIT), "--case", str(POS) + "/case.json",
                         "--out", str(bad3), "--json", str(tmp / "a3.json")],
                        capture_output=True, text=True, timeout=60)
    rep3 = json.loads((tmp / "a3.json").read_text(encoding="utf-8"))
    check("audit 揪出产物缺失", r3.returncode == 1
          and any("outputs_exist" in e for e in rep3.get("errors", [])), rep3.get("errors"))

    # ---- gain_tool ----
    base_r = {"case_id": "G01-demo-series", "status": "partial",
              "checks": [{"id": "c1", "pass": True}, {"id": "c2", "pass": False}, {"id": "c3", "pass": False}],
              "outputs": [{"path": "figures/fig1.svg", "role": "figure_svg"}],
              "issues": [{"code": "x", "severity": "error"}]}
    cand_r = {"case_id": "G01-demo-series", "status": "success",
              "checks": [{"id": "c1", "pass": True}, {"id": "c2", "pass": True}, {"id": "c3", "pass": True}],
              "outputs": [{"path": "figures/fig1.svg", "role": "figure_svg"},
                          {"path": "figures/fig2.svg", "role": "figure_svg"}],
              "issues": []}
    bp, cp = tmp / "base.json", tmp / "cand.json"
    bp.write_text(json.dumps(base_r, ensure_ascii=False), encoding="utf-8")
    cp.write_text(json.dumps(cand_r, ensure_ascii=False), encoding="utf-8")

    def run_g(args):
        return subprocess.run([sys.executable, str(GAIN)] + args, capture_output=True, text=True, timeout=60)

    case_json = str(POS / "case.json")
    g1 = run_g(["measure", str(bp), "--case", case_json, "--out", str(tmp / "bm.json")])
    g2 = run_g(["measure", str(cp), "--case", case_json, "--out", str(tmp / "cm.json")])
    bm = json.loads((tmp / "bm.json").read_text(encoding="utf-8"))
    check("measure 指标与输入指纹", g1.returncode == 0 and g2.returncode == 0
          and bm.get("input_fingerprint") and bm["metrics"]["checks_failed"] == 2
          and bm["metrics"]["figures_total"] == 1, bm["metrics"])
    g3 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"), "--out", str(tmp / "gain.json")])
    gain = json.loads((tmp / "gain.json").read_text(encoding="utf-8"))
    check("compare improved 且同输入", g3.returncode == 0 and gain["summary"]["verdict"] == "improved"
          and gain["same_input"] is True and gain["deltas"]["checks_failed"]["delta"] == -2, gain["summary"])
    (tmp / "claim_bad.json").write_text(json.dumps({"checks_failed": 5}), encoding="utf-8")
    g4 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm.json"),
                "--claim", str(tmp / "claim_bad.json"), "--out", str(tmp / "bad.json")])
    check("claim 不一致退出码 1", g4.returncode == 1
          and json.loads((tmp / "bad.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "claim_mismatch")
    # different input fingerprint
    case2 = tmp / "case2.json"
    c2 = json.loads(Path(case_json).read_text(encoding="utf-8"))
    c2["case_id"] = "G01-demo-series"
    c2["task"] = "changed input"
    case2.write_text(json.dumps(c2, ensure_ascii=False), encoding="utf-8")
    run_g(["measure", str(cp), "--case", str(case2), "--out", str(tmp / "cm2.json")])
    g5 = run_g(["compare", str(tmp / "bm.json"), str(tmp / "cm2.json"), "--out", str(tmp / "mis.json")])
    check("不同输入指纹判 input_mismatch", g5.returncode == 1
          and json.loads((tmp / "mis.json").read_text(encoding="utf-8"))["summary"]["verdict"] == "input_mismatch")
    g6 = run_g(["inject", str(cp), "--gain", str(tmp / "gain.json"), "--out", str(tmp / "inj.json")])
    inj = json.loads((tmp / "inj.json").read_text(encoding="utf-8"))
    check("inject 写入 gain 块", g6.returncode == 0 and "gain" in inj
          and len(inj["gain"].get("computation_commands", [])) >= 4, inj.get("gain", {}).keys())

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
