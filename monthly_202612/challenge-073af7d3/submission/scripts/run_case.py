#!/usr/bin/env python3
"""run_case.py - one-command pipeline for literature review / trend analysis.

Usage:
  python3 scripts/run_case.py --case /input/case.json --work /app/work --out /app/output --mode review
  python3 scripts/run_case.py --case /input/case.json --work /app/work --out /app/output --mode trends
"""
import argparse
import csv
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(script, args, work):
    cmd = [sys.executable] + (["-B"] if "--no-bytecode" in args else []) + [os.path.join(HERE, script)] + \
          [x for x in args if x != "--no-bytecode"]
    print("[run]", script, " ".join(x for x in args if x != "--no-bytecode"))
    r = subprocess.run(cmd, cwd=work)
    if r.returncode != 0:
        label = " ".join([script] + [x for x in args[:1] if not x.startswith("--")])
        raise RuntimeError("%s exited %d" % (label, r.returncode))


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return {} if default is None else default


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def write_partial(a, work, reason):
    """Persist an honest partial deliverable after a pipeline stop.

    Only states what actually ran; no trend, gap or evidence claim is invented.
    """
    step = reason.split(" exited")[0]
    hard = step.startswith("kernel.py init") or step.startswith("engine.py index")
    contract = load_json(os.path.join(work, "contract.json"))
    screening = load_json(os.path.join(work, "screening.json"))
    matrix = load_json(os.path.join(work, "matrix.json")).get("matrix") or []
    case_id = contract.get("case_id")
    status = "blocked" if hard and not matrix else "partial"
    counts = screening.get("counts") or {}
    lines = [
        "# 研究前沿与趋势分析（运行中止的部分结果）",
        "",
        "> 本文件由管线在失败时自动生成，只记录实际运行状态；本报告不含趋势、演化或空白结论。",
        "",
        "## 1. 运行状态",
        "- 状态：%s" % status,
        "- 中止步骤：%s" % step,
        "- 中止原因：%s" % reason,
        "- case_id：%s" % (case_id or "未取得"),
        "- 研究问题：%s" % (contract.get("question") or "未取得"),
        "",
        "## 2. 已完成的输入处理",
        "- 已扫描材料数：%s；识别记录数：%s；纳入：%s；排除：%s。" %
        (counts.get("files_scanned", "未扫描"), counts.get("records", "未识别"),
         counts.get("included", "未筛选"), counts.get("excluded", "未筛选")),
        "- 证据矩阵行数：%d。" % len(matrix),
        "",
        "## 3. 未产出的内容",
        "- 年度分布、阶段划分、各阶段代表性与研究空白均未生成，不得据此推断任何趋势。",
        "- 需修复中止原因后重跑完整管线；本次结果只作为失败定位依据。",
        "",
    ]
    report = "\n".join(lines)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report)
    cols = ["source_id", "title", "authors", "year", "venue", "doi", "design", "evidence_strength"]
    with open(os.path.join(a.out, "matrix.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(matrix)
    with open(os.path.join(a.out, "screening.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["source_id", "title", "year", "reasons"], extrasaction="ignore")
        w.writeheader()
        w.writerows(screening.get("excluded") or [])
    dump({"case_id": case_id, "status": status, "mode": a.mode,
          "research_product": {"question": contract.get("question"), "report_markdown": report,
                               "themes": [], "trends": None},
          "answer": report, "evidence_matrix": matrix, "screening": screening,
          "uncertainty": {"missing_year": [], "missing_abstract": [], "missing_fulltext": [],
                          "contradictions": [],
                          "note": "运行中止，未产出趋势判断；本字段不表示材料完整"},
          "checks": {}, "sources": [],
          "failures": [{"step": step, "reason": reason[:200]}],
          "limits": "运行中止于 %s：%s" % (step, reason[:200]),
          "counts": {"included": len(matrix), "themes": 0, "gaps": 0, "years": 0}},
         os.path.join(a.out, "result.json"))
    print("stopped:", reason)
    print("partial artifacts written to", a.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--mode", choices=["review", "trends"], default="review")
    ap.add_argument("--no-bytecode", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    w = a.work
    try:
        run("kernel.py", ["init", "--case", a.case, "--out", w], w)
        run("engine.py", ["index", "--case", os.path.join(w, "case.raw.json"),
                          "--out", os.path.join(w, "records.json")], w)
        run("engine.py", ["screen", "--case", os.path.join(w, "case.raw.json"),
                          "--index", os.path.join(w, "records.json"),
                          "--out", os.path.join(w, "screening.json")], w)
        run("engine.py", ["matrix", "--screen", os.path.join(w, "screening.json"),
                          "--out", os.path.join(w, "matrix.json")], w)
        run("engine.py", ["themes", "--matrix", os.path.join(w, "matrix.json"),
                          "--out", os.path.join(w, "themes.json")], w)
        if a.mode == "trends":
            run("engine.py", ["trends", "--matrix", os.path.join(w, "matrix.json"),
                              "--themes", os.path.join(w, "themes.json"),
                              "--out", os.path.join(w, "trends.json")], w)
        run("engine.py", ["synthesize", "--mode", a.mode,
                          "--screen", os.path.join(w, "screening.json"),
                          "--matrix", os.path.join(w, "matrix.json"),
                          "--themes", os.path.join(w, "themes.json"),
                          "--trends", os.path.join(w, "trends.json"), "--work", w, "--out", a.out], w)
        run("engine.py", ["verify", "--mode", a.mode,
                          "--screen", os.path.join(w, "screening.json"),
                          "--matrix", os.path.join(w, "matrix.json"),
                          "--themes", os.path.join(w, "themes.json"),
                          "--trends", os.path.join(w, "trends.json"), "--work", w], w)
        run("engine.py", ["emit", "--mode", a.mode,
                          "--index", os.path.join(w, "records.json"),
                          "--screen", os.path.join(w, "screening.json"),
                          "--matrix", os.path.join(w, "matrix.json"),
                          "--themes", os.path.join(w, "themes.json"),
                          "--trends", os.path.join(w, "trends.json"), "--work", w, "--out", a.out], w)
        chk = subprocess.run([sys.executable, os.path.join(HERE, "kernel.py"), "check", "--out", a.out],
                             cwd=w, capture_output=True, text=True)
        print(chk.stdout.strip())
        return 0 if chk.returncode == 0 else 1
    except RuntimeError as exc:
        write_partial(a, w, str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
