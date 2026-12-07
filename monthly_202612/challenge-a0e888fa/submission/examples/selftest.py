#!/usr/bin/env python3
"""自测：1 正例真实跑通「init→index→profile→clean→flag→report→emit→check」，2 负例必须被拒绝。

真实执行 scripts/ 下的入口脚本，不做 mock；任何不满足即返回非 0。
正例产物目录写 run.log、journal.jsonl、result_snapshot.sha（由本脚本生成，不改入口脚本）。
夹具为合成数据，见 examples/fixtures/。
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
KERNEL = os.path.join(SCRIPTS, "kernel.py")
PROFILE = os.path.join(SCRIPTS, "data_profile.py")
CLEAN = os.path.join(SCRIPTS, "clean_pipeline.py")
FLAG = os.path.join(SCRIPTS, "flag_outliers.py")
REPORT = os.path.join(SCRIPTS, "make_dq_report.py")
FIXTURE_CASE = os.path.join(HERE, "fixtures", "case")
FIXTURE_RULES = os.path.join(HERE, "fixtures", "cleaning_rules.json")
OUT = os.path.join(HERE, "_out")
ARTIFACTS = ("cleaned.csv", "rules_table.csv", "change_log.csv", "dq_report.md",
             "snapshot.json", "cleaned_unflagged.csv")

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


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def positive(out_dir):
    case_dir = os.path.join(out_dir, "case")
    work = os.path.join(out_dir, "work")
    out = os.path.join(out_dir, "output")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.copytree(FIXTURE_CASE, case_dir)
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    shutil.copy(FIXTURE_RULES, os.path.join(work, "cleaning_rules.json"))
    data = os.path.join(case_dir, "data.csv")
    rules = os.path.join(work, "cleaning_rules.json")

    proc = run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work], "init")
    assert_that(proc.returncode == 0, "init 退出码为 0（实际 %d）" % proc.returncode)
    contract = load(os.path.join(work, "contract.json"))
    assert_that(contract.get("case_id") == "synth-dq-001",
                "contract.case_id=synth-dq-001（实际 %r）" % contract.get("case_id"))

    proc = run([KERNEL, "index", "--materials", case_dir, "--out", work], "index")
    assert_that(proc.returncode == 0, "index 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(os.path.join(work, "evidence.json")), "index 产出 evidence.json")

    proc = run([PROFILE, "--input", data, "--out", work], "profile")
    assert_that(proc.returncode == 0, "data_profile 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(os.path.join(work, "profile.json")), "data_profile 产出 profile.json")

    proc = run([CLEAN, "--input", data, "--out", work, "--key", "sample_id", "--rules", rules], "clean")
    assert_that(proc.returncode == 0, "clean_pipeline 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(os.path.join(work, "cleaned.csv")), "clean_pipeline 产出 cleaned.csv")
    assert_that(os.path.exists(os.path.join(work, "change_log.csv")), "clean_pipeline 产出 change_log.csv")

    proc = run([FLAG, "--input", os.path.join(work, "cleaned.csv"), "--out", work,
                "--rules", rules], "flag")
    assert_that(proc.returncode == 0, "flag_outliers 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(os.path.join(work, "cleaned_unflagged.csv")),
                "flag_outliers 保留回滚副本 cleaned_unflagged.csv")

    proc = run([REPORT, "--input", data, "--out", work], "report")
    assert_that(proc.returncode == 0, "make_dq_report 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(os.path.exists(os.path.join(work, "dq_report.md")), "make_dq_report 产出 dq_report.md")
    draft = load(os.path.join(work, "draft.json"))
    checks = (draft.get("fields") or {}).get("metrics", {}).get("checks") or {}
    failed_checks = [k for k, v in checks.items() if v is not True]
    assert_that(draft.get("status") == "ok", "自检状态 ok（实际 %r）" % draft.get("status"))
    assert_that(not failed_checks, "报告/规则/日志自检全 true（失败项 %s）" % (failed_checks or "无"))

    for name in ARTIFACTS:
        shutil.copy(os.path.join(work, name), os.path.join(out, name))
    proc = run([KERNEL, "emit", "--draft", os.path.join(work, "draft.json"),
                "--contract-dir", work, "--out", out], "emit")
    assert_that(proc.returncode == 0, "emit 退出码为 0（实际 %d）" % proc.returncode)
    result_path = os.path.join(out, "result.json")
    assert_that(os.path.exists(result_path), "emit 产出 result.json")
    if not os.path.exists(result_path):
        return
    result = load(result_path)
    assert_that(result.get("case_id") == "synth-dq-001", "result.case_id 与 case.json 一致")
    fields = contract.get("contract")
    names = fields.get("fields") if isinstance(fields, dict) and isinstance(fields.get("fields"), list) else []
    missing = [n for n in names if result.get(n) is None]
    assert_that(not missing, "契约字段全部回填（缺 %s）" % (missing or "无"))

    proc = run([KERNEL, "check", "--out", out, "--contract", os.path.join(work, "contract.json")], "check")
    assert_that(proc.returncode == 0, "check 门禁 PASS（退出码 %d）" % proc.returncode)
    assert_that("PASS" in proc.stdout, "check 打印 PASS（实际 %r）" % proc.stdout.strip()[:80])
    snapshot = load(os.path.join(out, "snapshot.json"))
    assert_that(snapshot.get("rows_in") == 10 and snapshot.get("rows_out") == 9,
                "行数 10->9（实际 %r -> %r）" % (snapshot.get("rows_in"), snapshot.get("rows_out")))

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


def negative_empty_table(tmp):
    work = os.path.join(tmp, "neg1_work")
    os.makedirs(work, exist_ok=True)
    empty = os.path.join(work, "empty.csv")
    open(empty, "w", encoding="utf-8").close()
    proc = run([CLEAN, "--input", empty, "--out", work], "neg_empty_table")
    draft_path = os.path.join(work, "draft.json")
    status = load(draft_path).get("status") if os.path.exists(draft_path) else None
    assert_that(proc.returncode != 0, "负例1 空表被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that(status == "blocked", "负例1 拒绝码 empty_table：status=%r" % status)
    assert_that("empty table" in (proc.stdout + proc.stderr).lower(),
                "负例1 detail 写明空表（实际 %r）" % (proc.stdout + proc.stderr).strip()[:80])
    assert_that(not os.path.exists(os.path.join(work, "cleaned.csv")),
                "负例1 未生成 cleaned.csv（不拿空表冒充结果）")


def negative_gate_incomplete(tmp):
    out = os.path.join(tmp, "neg2_out")
    work = os.path.join(tmp, "neg2_work")
    os.makedirs(out, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    contract = {"case_id": "synth-dq-001",
                "contract": {"fields": ["case_id", "status", "result_table", "metrics"]}}
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump({"case_id": "synth-dq-001", "status": "ok", "result_table": "cleaned.csv",
                   "metrics": {"checks": {"row_balance": True}}}, f, ensure_ascii=False)
    proc = run([KERNEL, "check", "--out", out], "neg_gate_incomplete")
    messages = proc.stdout + proc.stderr
    assert_that(proc.returncode != 0, "负例2 门禁拒绝不完整交付：非 0 退出（实际 %d）" % proc.returncode)
    assert_that("required artifact missing" in messages,
                "负例2 拒绝码 artifact_missing（实际 %r）" % messages.strip().splitlines()[:3])
    assert_that("FAIL" in messages, "负例2 打印 FAIL")


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    with tempfile.TemporaryDirectory(prefix="dq-neg-") as tmp:
        try:
            negative_empty_table(tmp)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例1 执行异常：%s: %s" % (type(exc).__name__, exc))
        try:
            negative_gate_incomplete(tmp)
        except Exception as exc:  # noqa: BLE001
            assert_that(False, "负例2 执行异常：%s: %s" % (type(exc).__name__, exc))

    failed = [r for r in RESULTS if not r["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
