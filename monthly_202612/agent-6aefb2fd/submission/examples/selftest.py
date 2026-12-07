#!/usr/bin/env python3
"""自测：1 正例真实跑通 scripts/pipeline.py 全流程，2 负例必须被拒绝且拒绝码正确。

真实执行入口脚本，不做 mock；任何不满足即返回非 0。
正例产物目录写 run.log、journal.jsonl、result_snapshot.sha（由本脚本生成，不改入口脚本）。
夹具为合成数据，见 examples/fixtures/。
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
ENTRY = os.path.join(ROOT, "scripts", "pipeline.py")
FIXTURE_CASE = os.path.join(HERE, "fixtures", "case")
FIXTURE_PLAN = os.path.join(HERE, "fixtures", "plan.json")
OUT = os.path.join(HERE, "_out")
ARTIFACTS = ("report.md", "figure.png", "results-table.csv", "statistics.json",
             "change-log.json", "cleaned.csv", "plot-data.csv", "environment.json", "snapshot.json")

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


def positive(out_dir):
    # 输入与输出必须分处不同目录：入口拒绝把 output 放进素材/计划所在目录
    case_dir = os.path.join(out_dir, "input", "case")
    plan = os.path.join(out_dir, "input", "plan.json")
    out = os.path.join(out_dir, "output")
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(os.path.join(out_dir, "input"), exist_ok=True)
    shutil.copytree(FIXTURE_CASE, case_dir)
    shutil.copy(FIXTURE_PLAN, plan)
    os.makedirs(out, exist_ok=True)

    proc = run([ENTRY, "--case", os.path.join(case_dir, "case.json"),
                "--plan", plan, "--out", out], "pipeline")
    assert_that(proc.returncode == 0, "pipeline 退出码为 0（实际 %d）" % proc.returncode)
    result_path = os.path.join(out, "result.json")
    assert_that(os.path.exists(result_path), "pipeline 产出 result.json")
    if not os.path.exists(result_path):
        return
    result = load(result_path)
    assert_that(result.get("status") == "success",
                "正例 status=success（实际 %r）" % result.get("status"))
    assert_that(result.get("case_id") == "synth-ms-001", "result.case_id 与 case.json 一致")
    contract = load(os.path.join(case_dir, "case.json"))["output_contract"]["fields"]
    missing = [k for k in contract if result.get(k) is None]
    assert_that(not missing, "契约字段全部回填（缺 %s）" % (missing or "无"))
    for name in ARTIFACTS:
        assert_that(os.path.exists(os.path.join(out, name)), "产出 %s" % name)

    stats = result.get("statistics") or {}
    assert_that(stats.get("method") == "Welch t", "method=Welch t（实际 %r）" % stats.get("method"))
    assert_that(stats.get("n") == [12, 12], "两组 n=[12,12]（实际 %r）" % stats.get("n"))
    ci = stats.get("ci95") or []
    assert_that(len(ci) == 2 and ci[0] < ci[1], "ci95 区间有序（实际 %r）" % (ci,))
    assert_that(len(ci) == 2 and ci[0] <= stats.get("difference") <= ci[1],
                "点估计落在 95%% CI 内（difference=%r）" % stats.get("difference"))
    assert_that(0 <= stats.get("p", -1) <= 1, "p 在 [0,1]（实际 %r）" % stats.get("p"))

    report = os.path.join(out, "report.md")
    text = open(report, encoding="utf-8").read() if os.path.exists(report) else ""
    assert_that("Welch" in text and text.strip(), "report.md 写明所用检验（长度 %d）" % len(text))
    png = os.path.join(out, "figure.png")
    if os.path.exists(png):
        with open(png, "rb") as f:
            magic = f.read(8)
        assert_that(magic == b"\x89PNG\r\n\x1a\n" and os.path.getsize(png) > 4096,
                    "figure.png 是有效 PNG（%d 字节）" % os.path.getsize(png))
    snapshot = load(os.path.join(out, "snapshot.json"))
    digest = hashlib.sha256(open(os.path.join(case_dir, "data.csv"), "rb").read()).hexdigest()
    assert_that(digest in json.dumps(snapshot), "snapshot.json 记录源数据 sha256")

    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(STDOUT) + "\n")
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as f:
        for row in JOURNAL:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(result_path, "rb") as f:
        result_digest = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("%s  result.json\n" % result_digest)
    assert_that(os.path.exists(os.path.join(out_dir, "run.log")), "生成 run.log")
    assert_that(os.path.exists(os.path.join(out_dir, "journal.jsonl")), "生成 journal.jsonl")
    assert_that(os.path.exists(os.path.join(out_dir, "result_snapshot.sha")), "生成 result_snapshot.sha")


def _reject(tmp, name, plan_overrides, expected_code):
    base = os.path.join(tmp, name)
    plans = os.path.join(base, "plans")
    out = os.path.join(tmp, name + "_out")
    os.makedirs(plans, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    plan = load(FIXTURE_PLAN)
    plan.update(plan_overrides)
    plan_path = os.path.join(plans, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False)
    case_dir = os.path.join(base, "case")
    if not os.path.isdir(case_dir):
        shutil.copytree(FIXTURE_CASE, case_dir)
    proc = run([ENTRY, "--case", os.path.join(case_dir, "case.json"),
                "--plan", plan_path, "--out", out], name)
    payload = {}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                payload = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    return proc, payload, out


def negative_dataset_missing(tmp):
    proc, payload, out = _reject(tmp, "neg1", {"data": "no_such_file.csv"}, "dataset_missing")
    assert_that(payload.get("status") == "failed",
                "负例1 数据集缺失被拒：status=%r" % payload.get("status"))
    assert_that("selected dataset does not exist" in str(payload.get("error")),
                "负例1 拒绝码 dataset_missing（实际 %r）" % payload.get("error"))
    assert_that(payload.get("uncertainty"), "负例1 写明了 uncertainty")
    failed_result = os.path.join(out, "result.json")
    assert_that(os.path.exists(failed_result)
                and load(failed_result).get("status") == "failed",
                "负例1 result.json 明确写 status=failed（协议级拒绝记录）")
    assert_that(not os.path.exists(os.path.join(out, "results-table.csv")),
                "负例1 未生成 results-table.csv（不拿空表冒充结果）")


def negative_target_in_features(tmp):
    proc, payload, out = _reject(tmp, "neg2",
                                 {"features": ["biomass", "treatment"]}, "target_in_features")
    assert_that(payload.get("status") == "failed",
                "负例2 目标列混入预测子被拒：status=%r" % payload.get("status"))
    assert_that("target cannot be a predictor" in str(payload.get("error")),
                "负例2 拒绝码 target_in_features（实际 %r）" % payload.get("error"))
    assert_that(not os.path.exists(os.path.join(out, "figure.png")),
                "负例2 未凭空生成 figure.png")
    assert_that("target cannot be a predictor" in
                open(os.path.join(out, "report.md"), encoding="utf-8").read()
                if os.path.exists(os.path.join(out, "report.md")) else False,
                "负例2 report.md 写明失败原因")


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    with tempfile.TemporaryDirectory(prefix="agent-neg-") as tmp:
        for fn, label in ((negative_dataset_missing, "负例1"), (negative_target_in_features, "负例2")):
            try:
                fn(tmp)
            except Exception as exc:  # noqa: BLE001
                assert_that(False, "%s 执行异常：%s: %s" % (label, type(exc).__name__, exc))

    failed = [r for r in RESULTS if not r["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
