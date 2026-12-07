#!/usr/bin/env python3
"""自测：1 正例真实跑通 prepare→render，2 负例必须被拒绝且拒绝码正确。

真实执行 scripts/audit.py 与 scripts/check_statistics.py，不做 mock；任何不满足即返回非 0。
正例产物目录写 run.log、journal.jsonl、result_snapshot.sha（由本脚本生成，不改入口脚本）。
夹具为合成材料，见 examples/fixtures/case/。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
AUDIT = os.path.join(ROOT, "scripts", "audit.py")
STAT = os.path.join(ROOT, "scripts", "check_statistics.py")
FIXTURE = os.path.join(HERE, "fixtures", "case")
OUT = os.path.join(HERE, "_out")
FACETS = ("facts", "citation_support", "methods", "statistics", "logic", "academic_norms")

RESULTS = []
JOURNAL = []
STDOUT = []


def assert_that(condition, message):
    RESULTS.append({"pass": bool(condition), "message": message})
    print(("PASS  " if condition else "FAIL  ") + message)


def run(args, label):
    proc = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    STDOUT.append("$ python3 %s\n%s%s" % (" ".join(args), proc.stdout, proc.stderr))
    JOURNAL.append({"step": label, "argv": args, "returncode": proc.returncode,
                    "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()})
    return proc


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def pick(evidence, locator, source_id="manuscript.md"):
    for p in evidence["paragraphs"]:
        if p["source_id"] == source_id and p["locator"] == locator:
            return {"source_id": p["source_id"], "locator": p["locator"],
                    "quote": p["quote"], "sha256": p["sha256"]}
    raise AssertionError("夹具缺段落 %s %s" % (source_id, locator))


def write_review(path, evidence):
    evidence_item = pick(evidence, "p.1/para.8")
    review = {
        "case_id": "synth-stat-audit-001",
        "summary": "合成回归：样本量估算依据与失访处置未报告。",
        "findings": [{
            "id": "M-01", "facet": "statistics", "judgment": "evidence_gap",
            "severity": "major",
            "basis": "结果段只给入组 36 例、完成 30 例，未写事前样本量估算依据与失访处置。",
            "action": "补充效应量假设、alpha、目标 power 与失访处理，并说明完成者分析的口径。",
            "evidence": [evidence_item]}],
        "checks": [{"facet": f, "status": "checked",
                    "evidence": [pick(evidence, "p.1/para.3")], "reason": ""} for f in FACETS],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(review, f, ensure_ascii=False, indent=1)


def positive(out_dir):
    case_dir = os.path.join(out_dir, "case")
    work = os.path.join(out_dir, "work")
    out = os.path.join(out_dir, "output")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.copytree(FIXTURE, case_dir)
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)

    proc = run([AUDIT, "prepare", "--input", case_dir, "--out", work], "prepare")
    evidence_path = os.path.join(work, "evidence.json")
    assert_that(proc.returncode == 0, "prepare 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(evidence_path), "prepare 产出 evidence.json")
    if not os.path.exists(evidence_path):
        return
    evidence = load(evidence_path)
    assert_that(evidence.get("case_id") == "synth-stat-audit-001",
                "evidence.case_id 回填正确（实际 %r）" % evidence.get("case_id"))
    assert_that(len(evidence.get("paragraphs") or []) >= 7,
                "evidence.paragraphs 覆盖合成方法/统计/结果段（%d 段）" % len(evidence.get("paragraphs") or []))

    review_path = os.path.join(out_dir, "reviewed.json")
    write_review(review_path, evidence)
    proc = run([AUDIT, "render", "--evidence", evidence_path, "--review", review_path,
                "--out", out], "render")
    result_path = os.path.join(out, "result.json")
    validation_path = os.path.join(out, "validation.json")
    assert_that(proc.returncode == 0, "render 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(result_path), "render 产出 result.json")
    assert_that(os.path.exists(validation_path), "render 产出 validation.json")
    assert_that(os.path.exists(os.path.join(out, "review-report.md")), "render 产出 review-report.md")
    if not (os.path.exists(result_path) and os.path.exists(validation_path)):
        return
    result = load(result_path)
    validation = load(validation_path)
    assert_that(result.get("status") == "success", "正例 status=success（实际 %r）" % result.get("status"))
    assert_that(validation.get("passed") is True, "validation.passed=true")
    assert_that(validation.get("accepted_findings") == 1,
                "validation.accepted_findings=1（实际 %r）" % validation.get("accepted_findings"))
    assert_that(not validation.get("unfinished_facets"),
                "validation.unfinished_facets 为空（实际 %r）" % validation.get("unfinished_facets"))
    contract = load(os.path.join(case_dir, "case.json"))["output_contract"]["fields"]
    missing = [k for k in contract if result.get(k) is None]
    assert_that(not missing, "契约字段全部回填（缺 %s）" % (missing or "无"))
    assert_that(result.get("case_id") == "synth-stat-audit-001", "result.case_id 与 case.json 一致")

    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(STDOUT) + "\n")
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as f:
        for row in JOURNAL:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(result_path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("%s  result.json\n" % digest)
    assert_that(os.path.exists(os.path.join(out_dir, "run.log")), "生成 run.log")
    assert_that(os.path.exists(os.path.join(out_dir, "journal.jsonl")), "生成 journal.jsonl")
    assert_that(os.path.exists(os.path.join(out_dir, "result_snapshot.sha")), "生成 result_snapshot.sha")


def negative_invalid_arms(tmp):
    work = os.path.join(tmp, "neg1_work")
    os.makedirs(work, exist_ok=True)
    est = os.path.join(work, "reported-estimates.json")
    with open(est, "w", encoding="utf-8") as f:
        json.dump([{"id": "E1", "p": 0.01, "ci": [1, 2], "estimate": 1.5, "arms": "n=12"}], f)
    report_path = os.path.join(work, "stat-check.json")
    proc = run([STAT, "--input", est, "--out", report_path], "neg_check_statistics")
    assert_that(proc.returncode != 0,
                "负例1 非法 arms 被拒：非 0 退出（实际 %d）" % proc.returncode)
    report = load(report_path) if os.path.exists(report_path) else {}
    rows = report.get("rows") or [{}]
    assert_that("invalid_arms" in (rows[0].get("candidates") or []),
                "负例1 拒绝码 invalid_arms（实际 %r）" % (rows[0].get("candidates") or []))
    assert_that(report.get("status") == "partial" and report.get("invalid_rows") == 1,
                "负例1 status=partial 且 invalid_rows=1（实际 %r / %r）"
                % (report.get("status"), report.get("invalid_rows")))


def negative_fabricated_quote(tmp, evidence_path, case_id):
    work = os.path.join(tmp, "neg2_work")
    out = os.path.join(tmp, "neg2_out")
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    evidence = load(evidence_path)
    bad = pick(evidence, "p.1/para.8")
    bad["quote"] = "这段引文在材料中并不存在，用于验证拒绝路径"
    review = {"case_id": case_id, "summary": "", "findings": [{
        "id": "M-02", "facet": "methods", "judgment": "confirmed_error", "severity": "minor",
        "basis": "用于负例：引文不在所引段落。", "action": "重新摘录真实原文。",
        "evidence": [bad]}],
        "checks": [{"facet": f, "status": "not_checked", "reason": "负例，不检查"} for f in FACETS]}
    review_path = os.path.join(work, "reviewed_bad.json")
    with open(review_path, "w", encoding="utf-8") as f:
        json.dump(review, f, ensure_ascii=False, indent=1)
    run([AUDIT, "render", "--evidence", evidence_path, "--review", review_path,
         "--out", out], "neg_render_fabricated_quote")
    validation_path = os.path.join(out, "validation.json")
    validation = load(validation_path) if os.path.exists(validation_path) else {}
    rejected = validation.get("rejected") or []
    messages = " ".join(str(e) for r in rejected for e in (r.get("errors") or []))
    assert_that(validation.get("passed") is False, "负例2 伪造引文被拒：validation.passed=false")
    assert_that(len(rejected) == 1, "负例2 拒绝码 quote_not_in_source：rejected 1 条（实际 %d）" % len(rejected))
    assert_that("quote is absent from the cited source paragraph" in messages,
                "负例2 detail 写明引文不在所引段落（实际 %r）" % messages[:120])
    assert_that(validation.get("status") == "partial",
                "负例2 整体 status=partial（实际 %r）" % validation.get("status"))


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    with tempfile.TemporaryDirectory(prefix="stat-audit-neg-") as tmp:
        try:
            negative_invalid_arms(tmp)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例1 执行异常：%s: %s" % (type(exc).__name__, exc))
        try:
            negative_fabricated_quote(tmp, os.path.join(out_dir, "work", "evidence.json"),
                                      "synth-stat-audit-001")
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例2 执行异常：%s: %s" % (type(exc).__name__, exc))

    failed = [r for r in RESULTS if not r["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
