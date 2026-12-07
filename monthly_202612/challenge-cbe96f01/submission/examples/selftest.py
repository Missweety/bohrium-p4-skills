#!/usr/bin/env python3
"""自测：1 正例真实跑通 prepare→render→selfcheck，2 负例必须被拒绝且拒绝码正确。

真实执行 scripts/audit.py，不做 mock；任何不满足即返回非 0。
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
ENTRY = os.path.join(ROOT, "scripts", "audit.py")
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
    block = "$ python3 %s\n%s%s" % (" ".join(args), proc.stdout, proc.stderr)
    STDOUT.append(block)
    JOURNAL.append({"step": label, "argv": args, "returncode": proc.returncode,
                    "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()})
    return proc


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def pick(evidence, source_id, locator):
    for p in evidence["paragraphs"]:
        if p["source_id"] == source_id and p["locator"] == locator:
            return {"source_id": p["source_id"], "locator": p["locator"],
                    "quote": p["quote"], "sha256": p["sha256"]}
    raise AssertionError("夹具缺段落 %s %s" % (source_id, locator))


def write_review(path, evidence):
    manuscript = pick(evidence, "manuscript.md", "p.1/para.3")
    cited = pick(evidence, "cited.txt", "p.1/para.2")
    checks = [{"facet": facet, "status": "checked",
               "evidence": [manuscript], "reason": ""} for facet in FACETS]
    review = {
        "case_id": "synth-audit-001",
        "summary": "合成回归：1 条引用只支持关联、不支持因果。",
        "findings": [{
            "id": "F-01", "facet": "citation_support", "judgment": "partial_support",
            "severity": "major",
            "basis": "被引文献为横断面观察、仅测量一次病灶体积，支持“干预后体积较低”的关联，"
                     "不支持“因果保护效应”。",
            "action": "改为关联表述：该横断观察中，干预组病灶体积较低，未证明因果。",
            "evidence": [manuscript, cited]}],
        "checks": checks,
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

    proc = run([ENTRY, "prepare", "--input", case_dir, "--out", work], "prepare")
    prep = os.path.join(work, "preparation.json")
    assert_that(proc.returncode == 0, "prepare 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(prep), "prepare 产出 preparation.json")
    evidence_path = os.path.join(work, "evidence.json")
    assert_that(os.path.exists(evidence_path), "prepare 产出 evidence.json")
    if not os.path.exists(evidence_path):
        return
    evidence = load(evidence_path)
    assert_that(evidence.get("case_id") == "synth-audit-001",
                "evidence.case_id 回填为 synth-audit-001（实际 %r）" % evidence.get("case_id"))
    assert_that(len(evidence.get("paragraphs") or []) >= 6,
                "evidence.paragraphs 覆盖合成材料段落（%d 段）" % len(evidence.get("paragraphs") or []))

    review_path = os.path.join(out_dir, "reviewed.json")
    write_review(review_path, evidence)
    proc = run([ENTRY, "render", "--evidence", evidence_path, "--review", review_path,
                "--case", os.path.join(case_dir, "case.json"), "--out", out], "render")
    result_path = os.path.join(out, "result.json")
    assert_that(proc.returncode == 0, "render 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(result_path), "render 产出 result.json")
    assert_that(os.path.exists(os.path.join(out, "review-report.md")), "render 产出 review-report.md")
    validation_path = os.path.join(out, "validation.json")
    assert_that(os.path.exists(validation_path), "render 产出 validation.json")
    if not (os.path.exists(result_path) and os.path.exists(validation_path)):
        return
    result = load(result_path)
    validation = load(validation_path)
    assert_that(result.get("status") == "success", "正例 status=success（实际 %r）" % result.get("status"))
    assert_that(validation.get("passed") is True, "validation.passed=true")
    assert_that(validation.get("accepted_findings") == 1,
                "validation.accepted_findings=1（实际 %r）" % validation.get("accepted_findings"))
    assert_that(not validation.get("rejected"), "validation.rejected 为空")
    assert_that(result.get("case_id") == "synth-audit-001", "result.case_id 与 case.json 一致")
    contract = load(os.path.join(case_dir, "case.json"))["output_contract"]["fields"]
    missing = [k for k in contract if result.get(k) is None]
    assert_that(not missing, "契约字段全部回填（缺 %s）" % (missing or "无"))
    assert_that(len(result.get("findings") or []) == 1, "result.findings 含 1 条")
    finding = (result.get("findings") or [{}])[0]
    assert_that(finding.get("severity") == "major", "严重度=major（实际 %r）" % finding.get("severity"))
    assert_that(len({e.get("source_id") for e in finding.get("evidence") or []}) == 2,
                "双侧证据：稿件 + 被引原文各 1 条")

    proc = run([ENTRY, "selfcheck", "--result", result_path,
                "--case", os.path.join(case_dir, "case.json"),
                "--evidence", evidence_path, "--out", work], "selfcheck")
    selfcheck = os.path.join(work, "selfcheck.json")
    assert_that(proc.returncode == 0, "selfcheck 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(selfcheck), "selfcheck 产出 selfcheck.json")
    if os.path.exists(selfcheck):
        assert_that(load(selfcheck).get("passed") is True, "selfcheck.passed=true")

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


def negative_empty_input(tmp):
    work = os.path.join(tmp, "neg1_work")
    empty = os.path.join(tmp, "neg1_empty")
    os.makedirs(empty, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    proc = run([ENTRY, "prepare", "--input", empty, "--out", work], "neg_no_material")
    prep = os.path.join(work, "preparation.json")
    status = load(prep).get("status") if os.path.exists(prep) else None
    assert_that(proc.returncode != 0, "负例1 空材料目录被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that(status in ("failed", "blocked"), "负例1 拒绝码 input_no_readable_material：status=%r" % status)
    msg = json.dumps(load(prep), ensure_ascii=False) if os.path.exists(prep) else ""
    assert_that("Scientific review is pending" in msg or "unreadable" in msg,
                "负例1 detail 写明无可用材料（实际 %r）" % msg[:120])


def negative_unconfirmed_lead(tmp, result_path, case_path, evidence_path):
    work = os.path.join(tmp, "neg2_work")
    os.makedirs(work, exist_ok=True)
    if not os.path.exists(result_path):
        assert_that(False, "负例2 无法构造：正例 result.json 缺失")
        return
    bad = load(result_path)
    finding = dict((bad.get("findings") or [{}])[0])
    finding.update({"id": "AUTO-CIT-9", "basis": "自动定位候选（需语义确认）：正文 [9] 无对应书目"})
    bad["findings"] = [finding]
    bad_path = os.path.join(work, "result_bad.json")
    with open(bad_path, "w", encoding="utf-8") as f:
        json.dump(bad, f, ensure_ascii=False)
    proc = run([ENTRY, "selfcheck", "--result", bad_path, "--case", case_path,
                "--evidence", evidence_path, "--out", work], "neg_unconfirmed_lead")
    report = load(os.path.join(work, "selfcheck.json")) if os.path.exists(
        os.path.join(work, "selfcheck.json")) else {}
    errors = " ".join(report.get("errors") or [])
    assert_that(proc.returncode != 0, "负例2 未确认自动候选被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that(report.get("passed") is False, "负例2 拒绝码 unconfirmed_automatic_lead：passed=false")
    assert_that("automatic lead was not semantically confirmed" in errors,
                "负例2 detail 写明未做语义确认（实际 %r）" % errors[:120])


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    with tempfile.TemporaryDirectory(prefix="audit-neg-") as tmp:
        try:
            negative_empty_input(tmp)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例1 执行异常：%s: %s" % (type(exc).__name__, exc))
        try:
            negative_unconfirmed_lead(tmp, os.path.join(out_dir, "output", "result.json"),
                                      os.path.join(out_dir, "case", "case.json"),
                                      os.path.join(out_dir, "work", "evidence.json"))
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例2 执行异常：%s: %s" % (type(exc).__name__, exc))

    failed = [r for r in RESULTS if not r["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
