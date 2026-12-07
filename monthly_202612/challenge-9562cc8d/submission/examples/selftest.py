#!/usr/bin/env python3
"""自测：1 正例真实跑通「init→index→profile→chart_plan→make_figure→emit→check」，2 负例必须被拒绝。

真实执行 scripts/ 下的入口脚本，不做 mock；任何不满足即返回非 0。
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
SCRIPTS = os.path.join(ROOT, "scripts")
KERNEL = os.path.join(SCRIPTS, "kernel.py")
PROFILE = os.path.join(SCRIPTS, "data_profile.py")
PLAN = os.path.join(SCRIPTS, "chart_plan.py")
FIGURE = os.path.join(SCRIPTS, "make_figure.py")
FIXTURE_CASE = os.path.join(HERE, "fixtures", "case")
OUT = os.path.join(HERE, "_out")
FIG_OUTPUTS = ("figure.png", "figure.svg", "caption.md", "element_map.json", "figure_meta.json")
EXPORTS = ("figure.png", "figure.svg", "caption.md", "element_map.json",
           "chart_plan.json", "figure_meta.json", "figure_elements.csv")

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
    case_dir = os.path.join(out_dir, "case")
    work = os.path.join(out_dir, "work")
    out = os.path.join(out_dir, "output")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.copytree(FIXTURE_CASE, case_dir)
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    data = os.path.join(case_dir, "data.csv")

    proc = run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work], "init")
    assert_that(proc.returncode == 0, "init 退出码为 0（实际 %d）" % proc.returncode)
    assert_that(load(os.path.join(work, "contract.json")).get("case_id") == "synth-fig-001",
                "contract.case_id=synth-fig-001")

    proc = run([KERNEL, "index", "--materials", case_dir, "--out", work], "index")
    assert_that(proc.returncode == 0 and os.path.exists(os.path.join(work, "evidence.json")),
                "index 产出 evidence.json")

    proc = run([PROFILE, "--input", data, "--out", work], "profile")
    assert_that(proc.returncode == 0 and os.path.exists(os.path.join(work, "profile.json")),
                "data_profile 产出 profile.json")

    proc = run([PLAN, "--input", data, "--out", work, "--intent", "auto"], "plan")
    assert_that(proc.returncode == 0, "chart_plan 退出码为 0（实际 %d）" % proc.returncode)
    plan_path = os.path.join(work, "chart_plan.json")
    assert_that(os.path.exists(plan_path), "chart_plan 产出 chart_plan.json")
    if os.path.exists(plan_path):
        plan = load(plan_path)
        assert_that((plan.get("recommendation") or {}).get("chart") in ("bar", "box", "point", "line"),
                    "推荐图型可用（实际 %r）" % (plan.get("recommendation") or {}).get("chart"))
        assert_that(bool(plan.get("rejected")), "给出被否决图型及理由（%d 条）" % len(plan.get("rejected") or []))

    proc = run([FIGURE, "--input", data, "--plan", plan_path, "--out", work], "figure")
    assert_that(proc.returncode == 0, "make_figure 退出码为 0（实际 %d）" % proc.returncode)
    for name in FIG_OUTPUTS:
        assert_that(os.path.exists(os.path.join(work, name)), "make_figure 产出 %s" % name)
    assert_that(os.path.exists(os.path.join(work, "chart_plan.json")), "chart_plan 产出 chart_plan.json")
    assert_that(os.path.exists(os.path.join(work, "draft.json")), "make_figure 产出 draft.json")

    for name in EXPORTS:
        src = os.path.join(work, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(out, name))
    proc = run([KERNEL, "emit", "--draft", os.path.join(work, "draft.json"),
                "--contract-dir", work, "--out", out], "emit")
    assert_that(proc.returncode == 0, "emit 退出码为 0（实际 %d）" % proc.returncode)
    result_path = os.path.join(out, "result.json")
    assert_that(os.path.exists(result_path), "emit 产出 result.json")
    if not os.path.exists(result_path):
        return
    result = load(result_path)
    assert_that(result.get("case_id") == "synth-fig-001", "result.case_id 与 case.json 一致")
    contract = load(os.path.join(work, "contract.json")).get("contract") or {}
    names = contract.get("fields") if isinstance(contract, dict) else None
    names = names if isinstance(names, list) else []
    missing = [n for n in names if result.get(n) is None]
    assert_that(not missing, "契约字段全部回填（缺 %s）" % (missing or "无"))

    proc = run([KERNEL, "check", "--out", out, "--contract", os.path.join(work, "contract.json")], "check")
    assert_that(proc.returncode == 0, "check 门禁 PASS（退出码 %d）" % proc.returncode)
    assert_that("PASS" in proc.stdout, "check 打印 PASS（实际 %r）" % proc.stdout.strip()[:80])
    metrics = result.get("metrics") or {}
    assert_that(metrics.get("dpi", 0) >= 300, "metrics.dpi>=300（实际 %r）" % metrics.get("dpi"))
    caption_check = metrics.get("caption_check") or {}
    assert_that(caption_check and all(v is True for v in caption_check.values()),
                "caption_check 全为 true（实际 %r）" % caption_check)
    element_map = result.get("element_map")
    assert_that(isinstance(element_map, list) and len(element_map) >= 2,
                "element_map 至少 2 个元素（实际 %r 条）"
                % (len(element_map) if isinstance(element_map, list) else element_map))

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


def negative_no_numeric(tmp):
    work = os.path.join(tmp, "neg1_work")
    os.makedirs(work, exist_ok=True)
    data = os.path.join(work, "text_only.csv")
    with open(data, "w", encoding="utf-8") as f:
        f.write("sample_id,treatment,comment\nS1,control,ok\nS2,treated,good\n")
    proc = run([PLAN, "--input", data, "--out", work], "neg_no_numeric_measure")
    messages = proc.stdout + proc.stderr
    assert_that(proc.returncode != 0, "负例1 无数值列被拒：非 0 退出（实际 %d）" % proc.returncode)
    assert_that("no numeric measure column" in messages,
                "负例1 拒绝码 no_numeric_measure（实际 %r）" % messages.strip()[:80])
    assert_that(not os.path.exists(os.path.join(work, "chart_plan.json")),
                "负例1 未生成 chart_plan.json")


def negative_gate_incomplete(tmp):
    out = os.path.join(tmp, "neg2_out")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump({"case_id": "synth-fig-001", "status": "ok", "figure_svg": "figure.svg",
                   "caption": "图 1（合成）", "element_map": [{"element": "x"}],
                   "metrics": {"dpi": 300, "renderer": "matplotlib",
                               "caption_check": {"n": True}}}, f, ensure_ascii=False)
    contract_path = os.path.join(tmp, "contract.json")
    with open(contract_path, "w", encoding="utf-8") as f:
        json.dump({"case_id": "synth-fig-001",
                   "contract": {"fields": ["case_id", "status", "figure_svg", "caption",
                                           "element_map", "metrics"]}}, f)
    proc = run([KERNEL, "check", "--out", out, "--contract", contract_path], "neg_gate_incomplete")
    messages = proc.stdout + proc.stderr
    assert_that(proc.returncode != 0, "负例2 门禁拒绝不完整交付：非 0 退出（实际 %d）" % proc.returncode)
    assert_that("artifacts missing" in messages,
                "负例2 拒绝码 artifact_missing（实际 %r）" % messages.strip().splitlines()[:3])
    assert_that("figure.png" in messages, "负例2 detail 指出缺 figure.png")
    assert_that(not os.path.exists(os.path.join(out, "figure.png")),
                "负例2 未凭空生成 figure.png")


def main():
    os.makedirs(OUT, exist_ok=True)
    out_dir = os.path.join(OUT, "positive")
    try:
        positive(out_dir)
    except Exception as exc:  # noqa: BLE001
        assert_that(False, "正例执行异常：%s: %s" % (type(exc).__name__, exc))
    with tempfile.TemporaryDirectory(prefix="fig-neg-") as tmp:
        try:
            negative_no_numeric(tmp)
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
