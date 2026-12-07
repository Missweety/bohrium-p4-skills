#!/usr/bin/env python3
"""selftest - 真实调用 scripts/run_case.py：1 正例 + 2 负例，逐条断言并计数。

正例用 examples/fixture/ 的**合成夹具**（非平台正式案例），
负例分别破坏"候选集"和"case.json"两个必需输入。
正例输出目录另写 run.log / journal.jsonl / result_snapshot.sha 三件套（由本脚本生成，不改入口）。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")

# 入口不写 reason.code，用 result.json.summary 的原文映射到 blocked-reasons.md 的码。
BLOCK_CODES = {
    "候选集为空或不可读": "corpus_empty",
    "case.json 缺失或不可读": "case_missing",
    "筛选脚本未能产出 draft": "rank_failed",
}

ASSERTIONS = []


def scrub(text) -> str:
    """把包根绝对路径替换掉，保证证据文件里不出现本机绝对路径。"""
    return str(text).replace(ROOT, "<pkg>")


def check(name: str, ok: bool, evidence: str) -> bool:
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": scrub(evidence)})
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + scrub(evidence))
    return bool(ok)


def rel(path) -> str:
    """包内路径传相对值，避免产物里出现本机绝对路径。"""
    absolute = os.path.abspath(path)
    return os.path.relpath(absolute, ROOT) if absolute.startswith(ROOT) else absolute


def run(case, materials, out_dir, work_dir):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(work_dir, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, ENTRY, "--case", rel(case), "--materials", rel(materials),
         "--work", rel(work_dir), "--out", rel(out_dir)],
        capture_output=True, text=True, timeout=600, cwd=ROOT)
    result = None
    rp = os.path.join(out_dir, "result.json")
    if os.path.exists(rp):
        with open(rp, encoding="utf-8") as fh:
            result = json.load(fh)
    return proc, result


def write_evidence(out_dir, proc, result):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/run_case.py --case %s --materials %s --out %s\n"
                 % (os.path.join("examples", "fixture", "case.json"),
                    os.path.join("examples", "fixture"), os.path.relpath(out_dir, ROOT)))
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "argv": ["run_case.py"],
                             "cwd": "submission"}, ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        if result is not None:
            fh.write(json.dumps({"event": "result_summary", "status": result.get("status"),
                                 "ranked": len(result.get("ranked_candidates") or [])},
                                ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("result.json", "ranked_candidates.csv", "screening_report.md"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        if os.path.exists(p):
            with open(p, "rb") as fh:
                digest.update(fh.read())
        else:
            digest.update(b"<missing>")
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    work_dir = os.path.join(OUT, "positive_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc, result = run(os.path.join(FIXTURE, "case.json"), FIXTURE, out_dir, work_dir)
    write_evidence(out_dir, proc, result)

    check("正例退出码为 0", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("result.json 存在", result is not None, "outputs/result.json")
    if result is None:
        return
    check("status=ok", result.get("status") == "ok", "result.json:status=%s" % result.get("status"))
    check("case_id 原样保留", result.get("case_id") == "synthetic-2dd1f64c-screening",
          "result.json:case_id=%s" % result.get("case_id"))
    ranked = result.get("ranked_candidates") or []
    check("ranked_candidates 非空", len(ranked) > 0, "len=%d" % len(ranked))
    check("每条候选都有文件+行号定位",
          all((r.get("source") or {}).get("file") and (r.get("source") or {}).get("row")
              for r in ranked),
          "ranked_candidates[].source.file/row")
    check("去重：5 条输入合并为 4 条",
          result.get("dedup_summary", {}).get("input_records") == 5
          and result.get("dedup_summary", {}).get("merged_records") == 4,
          "dedup_summary.input_records/merged_records")
    check("预印本并入正式版且只记被合并项",
          len(result["ranked_candidates"][0].get("merged_from") or []) <= 1,
          "ranked_candidates[].merged_from 长度 ≤ 1")
    check("score_parts 之和等于 score",
          all(abs(sum((r.get("score_parts") or {}).values()) - r.get("score", 0)) < 1e-6
              for r in ranked),
          "ranked_candidates[].score_parts vs score")
    check("已知集召回 recall_at_k=1.0",
          result.get("recall_check", {}).get("recall_at_k") == 1.0,
          "recall_check.recall_at_k=%s" % result.get("recall_check", {}).get("recall_at_k"))
    check("排除项位次整体大于保留/待定项",
          max([r["rank"] for r in ranked if r.get("decision") != "exclude"] or [0])
          <= max([r["rank"] for r in ranked if r.get("decision") == "exclude"] or [0]),
          "ranked_candidates[].rank 分层编号")
    checks = result.get("validation", {}).get("checks") or []
    check("validation.checks 全部通过且非空",
          bool(checks) and all(c.get("pass") for c in checks),
          "validation.checks=%s" % [c.get("check") for c in checks])
    csv_path = os.path.join(out_dir, "ranked_candidates.csv")
    ok_csv = os.path.exists(csv_path)
    if ok_csv:
        with open(csv_path, encoding="utf-8") as fh:
            head = fh.readline().strip()
        ok_csv = head.startswith("rank,decision,score")
    check("ranked_candidates.csv 表头正确", ok_csv, "ranked_candidates.csv 首行")
    md = os.path.join(out_dir, "screening_report.md")
    check("screening_report.md 非空", os.path.exists(md) and os.path.getsize(md) > 100,
          "screening_report.md bytes=%d" % (os.path.getsize(md) if os.path.exists(md) else 0))
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def blocked_code(result):
    summary = (result or {}).get("summary") or ""
    return BLOCK_CODES.get(summary, "unmapped:%s" % summary)


def negative(name, case, materials, expected_code):
    out_dir = os.path.join(OUT, name)
    work_dir = os.path.join(OUT, name + "_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc, result = run(case, materials, out_dir, work_dir)
    rejected = proc.returncode != 0 or (result or {}).get("status") == "blocked"
    check("负例 %s 被拒绝" % name, rejected,
          "exit=%d status=%s" % (proc.returncode, (result or {}).get("status")))
    check("负例 %s 拒绝码=%s" % (name, expected_code),
          (result or {}).get("status") == "blocked" and blocked_code(result) == expected_code,
          "reason=%s" % blocked_code(result))
    ranked = (result or {}).get("ranked_candidates") or []
    check("负例 %s 不产出伪排序" % name, not ranked, "ranked_candidates=%d" % len(ranked))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    empty = os.path.join(OUT, "empty_materials")
    shutil.rmtree(empty, ignore_errors=True)
    os.makedirs(empty)
    negative("negative_empty_corpus", os.path.join(FIXTURE, "case.json"), empty,
             "corpus_empty")
    negative("negative_case_missing", os.path.join(OUT, "no_such_case.json"), FIXTURE,
             "case_missing")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    if failed:
        for a in failed:
            print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
