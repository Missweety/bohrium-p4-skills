#!/usr/bin/env python3
"""run_case.py - 一条命令完成参数方案：契约 → 材料索引 → 可行域/候选方案/成本 → 推荐与复算。

  python scripts/run_case.py --case /input/case.json --materials /input \
      --work /app/work --out /app/output

只用标准库。材料为空/不可读时写 status=blocked 的 result.json 并说明缺什么；
不把"材料没写"当成"可以随便取值"。退出码恒为 0（除非工作目录不可写）。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def run(script, *args):
    cmd = [sys.executable, os.path.join(HERE, script)] + [str(x) for x in args]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=HERE, timeout=600)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def blocked(case_id, summary, limits):
    return {"case_id": case_id, "status": "blocked", "summary": summary,
            "recommendation": {"choice": "blocked", "rationale": summary, "settings": []},
            "parameter_plan": [], "feasible_domain": [], "response_metrics": [],
            "search_plan": {}, "cost_model": {}, "assumptions": [], "variables": [],
            "controls": [], "risks": [], "exceptions": [], "confirmations": [],
            "evidence_map": [], "validation": {"checks": [], "rerun": "材料补齐后重跑"},
            "findings": [], "uncertainty": [summary], "limits": limits, "changes": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--materials", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--budget", type=float, default=None)
    a = ap.parse_args()
    a.case, a.materials = os.path.abspath(a.case), os.path.abspath(a.materials)
    a.work, a.out = os.path.abspath(a.work), os.path.abspath(a.out)
    os.makedirs(a.work, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    logs = []

    rc, log = run("kernel.py", "init", "--case", a.case, "--out", a.work)
    logs.append(log)
    contract = load(os.path.join(a.work, "contract.json"), {})
    case_id = contract.get("case_id") or os.path.splitext(os.path.basename(a.case))[0]
    if rc != 0:
        dump(blocked(case_id, "case.json 缺失或不可读", "case.json 缺失或不可读"),
             os.path.join(a.out, "result.json"))
        print("blocked: case.json")
        return 0

    rc, log = run("kernel.py", "index", "--materials", a.materials, "--out", a.work)
    logs.append(log)
    ev = load(os.path.join(a.work, "evidence.json"), {})
    docs = [f for f in ev.get("files", [])
            if os.path.basename(f.get("path", "")).lower() not in ("case.json", "case.raw.json", "task.md")]
    def runtime_file(p):
        ap = os.path.abspath(p)
        return ap.startswith(a.work + os.sep) or ap.startswith(a.out + os.sep)

    usable = [f for f in docs if f.get("readable") and f.get("chars", 0) > 20
              and not runtime_file(f.get("path", ""))
              and os.path.basename(f.get("path", "")).lower().endswith(
                  (".md", ".txt", ".docx", ".pdf", ".csv", ".tsv", ".xlsx", ".json", ".yaml", ".yml"))]
    if rc != 0 or not usable:
        dump(blocked(case_id, "材料目录为空或不可读", "材料目录为空或不可读"),
             os.path.join(a.out, "result.json"))
        print("blocked: materials")
        return 0

    args = ["--work", a.work] + (["--budget", a.budget] if a.budget is not None else [])
    rc, log = run("param_opt.py", *args)
    logs.append(log)
    if rc != 0 or not os.path.exists(os.path.join(a.work, "draft.json")):
        dump(blocked(case_id, "参数方案脚本未能产出 draft", "param_opt.py 失败，未见草稿"),
             os.path.join(a.out, "result.json"))
        print("blocked: audit")
        return 0

    if os.path.exists(os.path.join(a.work, "parameter_plan.csv")):
        shutil.copy(os.path.join(a.work, "parameter_plan.csv"),
                    os.path.join(a.out, "parameter_plan.csv"))
    rc, log = run("kernel.py", "emit", "--draft", os.path.join(a.work, "draft.json"),
                  "--contract-dir", a.work, "--out", a.out)
    logs.append(log)
    rc2, log2 = run("kernel.py", "check", "--out", a.out, "--contract-dir", a.work)
    logs.append(log2)
    with open(os.path.join(a.work, "run_log.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(logs))
    print("PASS" if rc2 == 0 else "CHECK_FAIL")
    print("result=%s" % os.path.join(a.out, "result.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
