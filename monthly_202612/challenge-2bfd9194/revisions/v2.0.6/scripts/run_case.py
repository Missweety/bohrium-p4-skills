#!/usr/bin/env python3
"""run_case.py - one-command orchestrator for the research-library-intake skill.

Usage:
  python3 scripts/run_case.py --case /input/case.json --work /app/work --out /app/output
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(script, args, work):
    cmd = [sys.executable, os.path.join(HERE, script)] + args
    print("[run]", " ".join(os.path.basename(c) if c == sys.executable else c for c in cmd))
    r = subprocess.run(cmd, cwd=work if os.path.isdir(work) else ".")
    if r.returncode != 0:
        raise RuntimeError("%s exited %d" % (script, r.returncode))
    return r.returncode


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    case_rel = a.case if os.path.isabs(a.case) else os.path.abspath(a.case)

    try:
        run("kernel.py", ["init", "--case", case_rel, "--out", a.work], a.work)
        run("scan_library.py", ["--case", os.path.join(a.work, "case.raw.json"),
                                "--work", a.work,
                                "--out", os.path.join(a.work, "inventory.json")], a.work)
        run("extract_metadata.py", ["--inventory", os.path.join(a.work, "inventory.json"),
                                    "--case", os.path.join(a.work, "case.raw.json"),
                                    "--out", os.path.join(a.work, "metadata.json")], a.work)
        run("plan_layout.py", ["--inventory", os.path.join(a.work, "inventory.json"),
                               "--metadata", os.path.join(a.work, "metadata.json"),
                               "--contract", os.path.join(a.work, "contract.json"),
                               "--out", os.path.join(a.work, "plan.json")], a.work)
        run("ingest.py", ["--plan", os.path.join(a.work, "plan.json"),
                          "--metadata", os.path.join(a.work, "metadata.json"),
                          "--inventory", os.path.join(a.work, "inventory.json"),
                          "--work", a.work, "--out", a.out], a.work)
        run("verify_library.py", ["--inventory", os.path.join(a.work, "inventory.json"),
                                  "--plan", os.path.join(a.work, "plan.json"),
                                  "--metadata", os.path.join(a.work, "metadata.json"),
                                  "--manifest", os.path.join(a.work, "manifest.json"),
                                  "--operations", os.path.join(a.work, "operations.json"),
                                  "--versions", os.path.join(a.work, "versions.json"),
                                  "--library", os.path.join(a.out, "library"),
                                  "--rollback", os.path.join(a.work, "rollback.sh"),
                                  "--out", os.path.join(a.work, "checks.json")], a.work)
        run("kernel.py", ["emit", "--contract-dir", a.work, "--work", a.work, "--out", a.out], a.work)
        check = subprocess.run([sys.executable, os.path.join(HERE, "kernel.py"), "check", "--out", a.out],
                               cwd=a.work, capture_output=True, text=True)
        print(check.stdout.strip())
        return 0 if check.returncode == 0 else 1
    except RuntimeError as exc:
        status = "blocked" if "scan_library" in str(exc) or "kernel.py exited" in str(exc) else "partial"
        dump({"case_id": None, "status": status, "library": [], "metadata": [],
              "version_relations": {}, "operation_evidence": {}, "failures": [],
              "checks": {"metrics": {}, "items": []},
              "limits": "运行中止：%s" % str(exc)[:200],
              "uncertainty": [], "sources": [], "changes": []},
             os.path.join(a.out, "result.json"))
        print("stopped:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
