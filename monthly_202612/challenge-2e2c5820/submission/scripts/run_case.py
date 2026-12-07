#!/usr/bin/env python3
"""run_case.py - 一条命令完成可行性审查：契约 → 材料索引 → 逐条对表 → 汇总。

  python scripts/run_case.py --case /input/case.json --materials /input \
      --work /app/work --out /app/output

只用标准库。材料为空或不可读时写 status=blocked/partial 的 result.json 并说明缺什么，
不把"方案没写"当成"已经具备"。退出码恒为 0（除非工作目录不可写）。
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--materials", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--name", default="feasibility")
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
        res = {"case_id": case_id, "status": "blocked", "verdict": "insufficient_evidence",
               "summary": "case.json 缺失或不可读", "findings": [], "conditions": [],
               "blockers": [], "risks": [], "confirmations": [], "evidence_map": [],
               "uncertainty": ["未读到 case.json"], "limits": "case.json 缺失或不可读", "changes": []}
        dump(res, os.path.join(a.out, "result.json"))
        print("blocked: case.json")
        return 0

    rc, log = run("kernel.py", "index", "--materials", a.materials, "--out", a.work)
    logs.append(log)
    ev = load(os.path.join(a.work, "evidence.json"), {})
    docs = [f for f in ev.get("files", [])
            if os.path.basename(f.get("path", "")).lower() not in ("case.json", "case.raw.json", "task.md")]
    if rc == 0 and not any(f.get("readable") and f.get("chars", 0) > 20 for f in docs):
        rc = 1  # 只有 case.json/task.md，视为没有方案与资源材料
    if rc == 0 and not any(os.path.basename(f.get("path", "")).lower().endswith((".md", ".txt", ".docx", ".pdf", ".csv", ".tsv", ".xlsx")) for f in docs):
        rc = 1
    if rc != 0:
        res = {"case_id": case_id, "status": "blocked", "verdict": "insufficient_evidence",
               "summary": "材料目录为空或不可读", "findings": [], "conditions": [],
               "blockers": [], "risks": [], "confirmations": [], "evidence_map": [],
               "uncertainty": ["材料索引失败"], "limits": "材料目录为空或不可读", "changes": []}
        dump(res, os.path.join(a.out, "result.json"))
        print("blocked: materials")
        return 0

    rc, log = run("feasibility_audit.py", "--work", a.work, "--name", a.name)
    logs.append(log)
    if rc != 0 or not os.path.exists(os.path.join(a.work, "draft.json")):
        res = {"case_id": case_id, "status": "blocked", "verdict": "insufficient_evidence",
               "summary": "审查脚本未能产出 draft", "findings": [], "conditions": [],
               "blockers": [], "risks": [], "confirmations": [], "evidence_map": [],
               "uncertainty": ["feasibility_audit.py 失败"], "limits": "审查脚本失败，未见草稿",
               "changes": []}
        dump(res, os.path.join(a.out, "result.json"))
        print("blocked: audit")
        return 0

    if os.path.exists(os.path.join(a.work, "findings.csv")):
        shutil.copy(os.path.join(a.work, "findings.csv"), os.path.join(a.out, "findings.csv"))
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
