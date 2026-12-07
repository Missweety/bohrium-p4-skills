#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 正例 + 2 负例，全部真实执行 scripts/run_case.py，不 mock 入口。

夹具在临时目录现场生成，论文是**合成**文本（不是任何真实论文）。
正例输出目录额外写 run.log、journal.jsonl、result_snapshot.sha 三件证据。

    python3 examples/selftest.py

打印 "N 项断言，M 项失败"；有失败返回 1。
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
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "answer", "reproduction", "evidence", "sources",
            "uncertainty", "limits", "change_log"]

TOTAL = 0
FAILS = []


def check(cond, label, detail=""):
    """记录一条断言；失败时打印实际值，禁止把失败写成通过。"""
    global TOTAL
    TOTAL += 1
    if cond:
        print("PASS  %s" % label)
    else:
        print("FAIL  %s%s" % (label, (" | " + str(detail)) if detail != "" else ""))
        FAILS.append(label)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_json(path, obj):
    write(path, json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def scrub(text, *paths):
    for p in paths:
        if p:
            text = text.replace(p, "<path>")
    return text


def run(argv, out_dir=None, *scrub_paths):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
            f.write("argv: scripts/run_case.py --input <in> --output <out> --work <work>\n"
                    "rc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                    % (proc.returncode, scrub(proc.stdout, *scrub_paths),
                       scrub(proc.stderr, *scrub_paths)))
    return proc


def build_positive(root):
    inp = os.path.join(root, "positive", "input")
    write_json(os.path.join(inp, "case.json"), {
        "case_id": "synth-repro-selftest",
        "task": "合成夹具（非真实论文）：复现与方法验证。",
        "output_contract": {"required": CONTRACT},
    })
    write(os.path.join(inp, "paper.md"), (
        "# Synthetic Paper (not a real publication)\n\n"
        "## Methods\n\n"
        "The dataset consists of 48 synthetic samples collected from two simulated sites.\n\n"
        "All analyses were performed with Python 3.11 and statsmodels 0.14 in a fixed container.\n\n"
        "The model was trained with a learning rate of 0.001 and a batch size of 32 for 20 epochs.\n\n"
        "The analysis script was executed as: python3 analysis.py --seed 7\n\n"
        "The replication code is available on request from the authors.\n\n"
        "## Results\n\n"
        "The treatment reduced the error rate from 12.5 % to 9.8 % in the synthetic fixture.\n\n"
        "A two-sided test gave t(28) = 2.41, p = 0.023 for the same synthetic contrast.\n"))
    return inp


def build_empty_material(root):
    inp = os.path.join(root, "neg_no_material", "input")
    write_json(os.path.join(inp, "case.json"),
               {"case_id": "synth-empty", "output_contract": {"required": CONTRACT}})
    return inp


def build_narrative_only(root):
    inp = os.path.join(root, "neg_narrative", "input")
    write_json(os.path.join(inp, "case.json"),
               {"case_id": "synth-narrative", "output_contract": {"required": CONTRACT}})
    write(os.path.join(inp, "paper.md"), (
        "# Synthetic Narrative (not a real paper)\n\n"
        "## Discussion\n\n"
        "The proposed method improved the overall accuracy substantially in the synthetic setting.\n\n"
        "The approach is expected to generalise to other synthetic tasks.\n"))
    return inp


def snapshot(out):
    lines = []
    for name in ("result.json", "reproduction_report.md"):
        path = os.path.join(out, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                lines.append("%s  %s" % (hashlib.sha256(f.read()).hexdigest(), name))
    with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def journal(path, events):
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def positive(inp, root):
    out = os.path.join(OUT, "positive")
    if os.path.isdir(out):
        shutil.rmtree(out)
    work = os.path.join(OUT, "positive_work")
    proc = run([ENTRY, "--input", inp, "--output", out, "--work", work], out, root)
    print(proc.stdout.strip() or "(stdout 为空)")

    rp = os.path.join(out, "result.json")
    check(os.path.exists(rp), "正例 result.json 已生成", rp)
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(proc.returncode == 0, "正例退出码=0（退化也写出结果）", proc.returncode)
    check(res.get("case_id") == "synth-repro-selftest", "case_id 原样回填", res.get("case_id"))
    check(res.get("status") == "partial", "正例 status=partial（缺代码依赖）", res.get("status"))
    cc = res.get("contract_check") or {}
    check(cc.get("missing") == [], "契约必填字段一个不缺", cc.get("missing"))

    rep = res.get("reproduction") or {}
    summary = rep.get("summary") or {}
    claims = rep.get("claims") or []
    check(len(claims) == 2, "两条结果陈述都被定位", len(claims))
    check(summary.get("partially_reproduced") == 1, "t 检验句标部分复现",
          summary.get("partially_reproduced"))
    check(summary.get("recomputed_inconsistent") == 0, "无复算冲突", summary.get("conflicts"))

    t_checks = [c for c in (rep.get("checks") or []) if c.get("test") == "student_t"]
    check(len(t_checks) == 1 and t_checks[0].get("verdict") == "consistent",
          "t(28)=2.41 → p 复算与 0.023 一致",
          [(c.get("computed_p"), c.get("reported_p"), c.get("verdict")) for c in t_checks])
    check(t_checks and t_checks[0].get("inputs") == {"t": 2.41, "df": 28.0},
          "复算输入只取原文 t/df", t_checks[0].get("inputs") if t_checks else None)

    pct_checks = [c for c in (rep.get("checks") or []) if c.get("test") == "percent_change"]
    check(len(pct_checks) == 1 and pct_checks[0].get("verdict") == "not_checkable",
          "只给前后值时不把 12.5% 当前后值的变化幅度",
          [(c.get("computed_pct"), c.get("reported_pct"), c.get("verdict")) for c in pct_checks])

    plan = rep.get("plan") or {}
    specified = {k: [e for e in v if e.get("status") == "specified"] for k, v in plan.items()}
    for kind in ("data", "environment", "parameters", "commands"):
        check(bool(specified.get(kind)), "计划 %s 有原文依据的条目" % kind,
              len(specified.get(kind) or []))
    code_entries = plan.get("code") or []
    check(code_entries and all(e.get("status") == "missing" for e in code_entries),
          "可索取代码按 missing 处理", [(e.get("status"), e.get("note")) for e in code_entries])

    ev = res.get("evidence") or []
    check(ev and all(e.get("quote") for e in ev), "每条证据都带逐字引文", len(ev))
    check("code" in str(res.get("limits") or ""), "limits 写明缺哪些依赖",
          str(res.get("limits"))[:120])
    check(bool(res.get("uncertainty")), "uncertainty 已列非确定判定",
          len(res.get("uncertainty") or []))

    report = os.path.join(out, "reproduction_report.md")
    check(os.path.exists(report) and os.path.getsize(report) > 0, "复现报告已生成", report)
    check((res.get("audit") or {}).get("pass") is True, "独立复核 audit.pass=True",
          (res.get("audit") or {}).get("errors"))

    m = subprocess.run([sys.executable, METRICS, "--out", out, "--case", inp],
                       capture_output=True, text=True)
    check(m.returncode == 0, "eval/metrics.py 复算全过",
          m.stdout.strip().splitlines()[-2:] if m.stdout else m.stderr[-200:])

    journal(os.path.join(out, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成论文 8 段，含 t(28)/p、前后值与可索取代码"},
        {"event": "entry_run", "detail": {"argv": ["scripts/run_case.py", "--input", "<in>",
                                                   "--output", "<out>", "--work", "<work>"],
                                          "rc": proc.returncode}},
        {"event": "status", "detail": res.get("status")},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out)
    check(any("result.json" in x for x in lines), "结果快照写出", lines)


def negative(inp, name, want_status, code_phrase, extra=None, no_claims=True):
    out = os.path.join(OUT, name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    work = os.path.join(OUT, name + "_work")
    proc = run([ENTRY, "--input", inp, "--output", out, "--work", work])
    print(proc.stdout.strip() or "(stdout 为空)")
    rp = os.path.join(out, "result.json")
    check(os.path.exists(rp), "%s result.json 已写出（不静默失败）" % name, rp)
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(res.get("status") == want_status, "%s status=%s" % (name, want_status),
          res.get("status"))
    text = json.dumps(res, ensure_ascii=False)
    check(code_phrase in text, "%s 拒绝原因含「%s」" % (name, code_phrase), code_phrase)
    rep = res.get("reproduction") or {}
    if no_claims:
        check(not (rep.get("claims") or []), "%s 未凭空生成判定" % name,
              len(rep.get("claims") or []))
    else:
        check(not (rep.get("checks") or []), "%s 未凭空生成复算项" % name,
              len(rep.get("checks") or []))
    if extra:
        extra(res)


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="repro-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(build_positive(root), root)
        negative(build_empty_material(root), "neg_no_material", "blocked",
                 "未能读取任何论文材料")
        negative(build_narrative_only(root), "neg_narrative", "partial", "不可复现",
                 no_claims=False,
                 extra=lambda res: check(
                     ((res.get("reproduction") or {}).get("summary") or {})
                     .get("not_reproducible") == 1,
                     "纯叙述句标 not_reproducible，不编造复算",
                     ((res.get("reproduction") or {}).get("summary") or {})))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
