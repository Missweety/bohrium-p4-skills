#!/usr/bin/env python3
"""自测：1 正例真实跑通 extract→verify，2 负例必须被拒绝且拒绝码正确。

真实执行 scripts/evidence.py，不做 mock；任何不满足即返回非 0。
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
ENTRY = os.path.join(ROOT, "scripts", "evidence.py")
FIXTURE = os.path.join(HERE, "fixtures", "case")
OUT = os.path.join(HERE, "_out")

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


def build_review(evidence):
    doc = [d for d in evidence["documents"] if d["file"] == "manuscript.md"][0]
    lines = {u["line"]: u["text"] for u in doc["units"]}
    return {
        "case_id": "synth-arg-001",
        "status": "ok",
        "coverage": {"pages_total": 1, "covered": 1},
        "claims": [],
        "facet_status": {"facts": "checked", "citation_support": "not_applicable",
                         "methods": "checked", "statistical_reporting": "checked",
                         "argument_chain": "checked", "academic_standards": "checked"},
        "unverified": [],
        "sources": [{"file": "manuscript.md", "sha256": doc["sha256"]}],
        "uncertainty": [],
        "findings": [{
            "id": "A-01", "type": "insufficient_support", "severity": "high",
            "claim_quote": lines[13], "claim_location": {"file": "manuscript.md", "line": 13},
            "evidence_quote": lines[9], "evidence_location": {"file": "manuscript.md", "line": 9},
            "reason": "结果只报告组内百分比变化，未设对照、未给不确定性，不能支持“预防疾病进展”的因果结论。",
            "revision": "改为：干预组病灶体积下降 12%，未设对照，不足以推断可预防疾病进展。",
            "verification_state": "verified"}],
    }


def positive(out_dir):
    case_dir = os.path.join(out_dir, "case")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.copytree(FIXTURE, case_dir)
    evidence_path = os.path.join(out_dir, "evidence.json")
    proc = run([ENTRY, "extract", "--input", case_dir, "--out", evidence_path], "extract")
    assert_that(proc.returncode == 0, "extract 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(evidence_path), "extract 产出 evidence.json")
    if not os.path.exists(evidence_path):
        return
    evidence = load(evidence_path)
    files = [d.get("file") for d in evidence.get("documents") or []]
    assert_that("manuscript.md" in files, "evidence.documents 含 manuscript.md（实际 %r）" % files)
    doc = [d for d in evidence["documents"] if d["file"] == "manuscript.md"][0]
    assert_that(doc.get("status") == "ok", "manuscript.md 抽取状态 ok（实际 %r）" % doc.get("status"))
    assert_that(len(doc.get("units") or []) >= 8,
                "manuscript.md 行级单元 ≥8（实际 %d）" % len(doc.get("units") or []))
    assert_that(bool(doc.get("sha256")), "记录源文件 sha256")

    review_path = os.path.join(out_dir, "review.json")
    with open(review_path, "w", encoding="utf-8") as f:
        json.dump(build_review(evidence), f, ensure_ascii=False, indent=1)
    check_path = os.path.join(out_dir, "quote-check.json")
    proc = run([ENTRY, "verify", "--index", evidence_path, "--review", review_path,
                "--out", check_path], "verify")
    assert_that(proc.returncode == 0, "verify 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(check_path), "verify 产出 quote-check.json")
    if not os.path.exists(check_path):
        return
    check = load(check_path)
    assert_that(check.get("status") == "ok", "正例 quote-check.status=ok（实际 %r）" % check.get("status"))
    assert_that(len(check.get("checks") or []) == 2, "claim/evidence 两侧各 1 条检查（实际 %d）" % len(check.get("checks") or []))
    assert_that(all(c.get("matched") for c in check.get("checks") or []), "两侧引文均逐字命中")
    assert_that(check.get("unverified_accepted") == 0,
                "无 accepted_unverified（实际 %r）" % check.get("unverified_accepted"))

    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(STDOUT) + "\n")
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as f:
        for row in JOURNAL:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(check_path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("%s  quote-check.json\n" % digest)
    assert_that(os.path.exists(os.path.join(out_dir, "run.log")), "生成 run.log")
    assert_that(os.path.exists(os.path.join(out_dir, "journal.jsonl")), "生成 journal.jsonl")
    assert_that(os.path.exists(os.path.join(out_dir, "result_snapshot.sha")), "生成 result_snapshot.sha")


def _verify_bad(tmp, evidence_path, mutate, expected_reason):
    review = load(os.path.join(os.path.dirname(evidence_path), "review.json"))
    bad = json.loads(json.dumps(review))
    mutate(bad)
    review_path = os.path.join(tmp, "review_bad.json")
    with open(review_path, "w", encoding="utf-8") as f:
        json.dump(bad, f, ensure_ascii=False, indent=1)
    out = os.path.join(tmp, "quote-check-bad.json")
    proc = run([ENTRY, "verify", "--index", evidence_path, "--review", review_path,
                "--out", out], "verify_bad")
    report = load(out) if os.path.exists(out) else {}
    reasons = [c.get("reason") for c in report.get("checks") or []]
    return proc, report, reasons, expected_reason


def negative_fabricated_quote(tmp, evidence_path):
    def mutate(review):
        review["findings"][0]["claim_quote"] = "这段引文并不存在于材料中"
    proc, report, reasons, expected = _verify_bad(tmp, evidence_path, mutate, "quote absent at specified unit")
    assert_that(proc.returncode != 0, "负例1 伪造引文被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that(report.get("status") == "mismatch",
                "负例1 拒绝码 quote_not_found_at_locator：status=%r" % report.get("status"))
    assert_that(any(str(r).startswith("quote absent at specified unit") for r in reasons),
                "负例1 detail 写明引文不在定位单元（实际 %r）" % reasons)


def negative_locator_missing_unit(tmp, evidence_path):
    def mutate(review):
        review["findings"][0]["claim_location"] = {"file": "manuscript.md"}
    proc, report, reasons, expected = _verify_bad(tmp, evidence_path, mutate, "locator lacks")
    assert_that(proc.returncode != 0, "负例2 缺定位单元被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that(report.get("status") == "mismatch",
                "负例2 拒绝码 locator_unit_missing：status=%r" % report.get("status"))
    assert_that(any("locator lacks page/paragraph/line" in str(r) for r in reasons),
                "负例2 detail 写明缺 page/paragraph/line（实际 %r）" % reasons)


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    evidence_path = os.path.join(out_dir, "evidence.json")
    with tempfile.TemporaryDirectory(prefix="arg-neg-") as tmp:
        try:
            negative_fabricated_quote(tmp, evidence_path)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例1 执行异常：%s: %s" % (type(exc).__name__, exc))
        try:
            negative_locator_missing_unit(tmp, evidence_path)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例2 执行异常：%s: %s" % (type(exc).__name__, exc))

    failed = [r for r in RESULTS if not r["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
