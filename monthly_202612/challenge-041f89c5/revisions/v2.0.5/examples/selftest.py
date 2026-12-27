#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，真实调用 scripts/run_case.py，不做 mock。

  python3 examples/selftest.py

合成材料（**合成**，非官方案例）：2018_gamma.txt（题名含 Ni sintering + catalyst activity）、
2022_delta.txt（同类概念）、2010_old.txt（缺年份、只覆盖 1 个概念 → 转人工确认）。
问题：How does Ni sintering affect catalyst activity?

负例（本包退出码恒为 0，拒绝以 status=blocked 表达）：
  N1 `--materials` 指向单个文件而非目录 -> status=blocked，limits[0]="没有可读来源…"，矩阵为空
  N2 `case.json` 是 JSON 数组（不是对象） -> status=blocked，summary="运行异常，未产出评估结论"
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
OUT = os.path.join(HERE, "_out")
POSITIVE_OUT = os.path.join(OUT, "positive")
QUESTION = "How does Ni sintering affect catalyst activity?"
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run_case(case, materials, work, out):
    return subprocess.run([sys.executable, ENTRY, "--case", case, "--materials", materials,
                           "--work", work, "--out", out], capture_output=True, text=True)


def build_fixture(tmp):
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats)
    with open(os.path.join(mats, "2018_gamma.txt"), "w", encoding="utf-8") as fh:
        fh.write("Title: Ni sintering reduces catalyst activity at 600 C\n"
                 "Authors: Sun Lei\nYear: 2018\nType: article\nLanguage: en\n\n"
                 "Ni sintering reduces catalyst activity above 600 C by loss of surface area.\n")
    with open(os.path.join(mats, "2022_delta.txt"), "w", encoding="utf-8") as fh:
        fh.write("Title: Ru promotion suppresses Ni sintering and preserves catalyst activity\n"
                 "Authors: Zhao Yu\nYear: 2022\nType: article\nLanguage: en\n\n"
                 "Ru promotion suppresses Ni sintering, keeping catalyst activity at 550 C.\n")
    with open(os.path.join(mats, "2010_old.txt"), "w", encoding="utf-8") as fh:
        fh.write("Title: Early note on Ni sintering\n"
                 "Type: article\nLanguage: en\n\n"
                 "An early observation of Ni sintering at high temperature.\n")
    case = {"case_id": "synthetic-041f89c5", "question": QUESTION, "materials": mats,
            "criteria": {"year_range": [2015, 2025], "types": ["article"], "languages": ["en"]},
            "output_contract": {"status": "string", "answer": "string", "evidence": "array",
                                "screening": "array", "novelty": "array", "limits": "string"}}
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return {"tmp": tmp, "materials": mats, "case": case_path}


def positive(tmp, fx):
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    p = run_case(fx["case"], fx["materials"], os.path.join(tmp, "work"), POSITIVE_OUT)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))
    check("positive_exit_zero", p.returncode == 0, "exit=%d" % p.returncode)
    check("positive_result_written", result is not None, os.path.join(POSITIVE_OUT, "result.json"))
    if result is None:
        return p, None
    check("positive_status_partial", result.get("status") == "partial",
          "result.json status=%r" % result.get("status"))
    sources = result.get("sources") or []
    screening = result.get("screening") or []
    check("positive_every_source_screened", len(sources) == len(screening) == 3,
          "sources=%d screening=%d" % (len(sources), len(screening)))

    codes = result.get("reason_codes") or {}
    bad_code = [d.get("reason_code") for d in screening if d.get("reason_code") not in codes]
    check("positive_reason_codes_in_dict", bool(codes) and not bad_code,
          "reason_codes 字典=%d 个，字典外码=%s" % (len(codes), bad_code or "none"))
    decisions = [d.get("decision") for d in screening]
    check("positive_has_include_and_review",
          "include" in decisions and "maybe" in decisions,
          "screening decisions=%s" % decisions)

    matrix = result.get("evidence_matrix") or []
    check("positive_matrix_locator",
          all(m.get("file") and m.get("locator") for m in matrix) and bool(matrix),
          "evidence_matrix=%d 行，缺 file/locator 的=%d"
          % (len(matrix), sum(1 for m in matrix if not (m.get("file") and m.get("locator")))))
    invented = [m.get("source_id") for m in matrix
                if any(m.get(k) in (None, "") for k in ("task", "method", "data", "evaluation", "conclusion"))
                and not (m.get("not_reported") or [])]
    check("positive_not_reported_marked", not invented,
          "缺字段但未标 not_reported 的行=%s" % (invented[:3] or "none"))

    checks_list = (result.get("validation") or {}).get("checks") or []
    failed = [c.get("check") for c in checks_list if not c.get("pass")]
    check("positive_internal_checks_pass", checks_list and not failed,
          "validation.checks=%d 项，失败=%s" % (len(checks_list), failed or "无"))
    check("positive_no_global_novelty_claim",
          all(n.get("scope") and not n.get("global_claim") for n in result.get("novelty") or []) and
          any("未自行编造" in str(x) for x in result.get("limits") or []),
          "novelty=%d 条；limits 是否声明未编造创新点=%s"
          % (len(result.get("novelty") or []),
             any("未自行编造" in str(x) for x in result.get("limits") or [])))
    check("positive_feasibility_unknown",
          (result.get("feasibility") or {}).get("conclusion") in ("unknown", "supported", "conditional"),
          "feasibility.conclusion=%r" % (result.get("feasibility") or {}).get("conclusion"))
    for name in ("report.md", "evidence_matrix.csv", "novelty.csv", "conflicts.csv",
                 "feasibility.csv", "run_manifest.json"):
        check("positive_artifact_%s" % name, os.path.exists(os.path.join(POSITIVE_OUT, name)),
              os.path.join(POSITIVE_OUT, name))
    rows = []
    csv_path = os.path.join(POSITIVE_OUT, "evidence_matrix.csv")
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    check("positive_csv_matches_matrix", len(rows) == len(matrix),
          "evidence_matrix.csv=%d 行 vs json=%d" % (len(rows), len(matrix)))
    return p, result


def negative_materials_is_file(tmp, fx):
    out = os.path.join(OUT, "negative_materials_is_file")
    if os.path.isdir(out):
        shutil.rmtree(out)
    p = run_case(fx["case"], fx["case"], os.path.join(tmp, "w_n1"), out)
    result = load(os.path.join(out, "result.json")) or {}
    limits = result.get("limits") or []
    code = "no_readable_sources" if limits and "没有可读来源" in str(limits[0]) else "not_rejected"
    check("neg1_rejected", result.get("status") == "blocked",
          "result.json status=%r" % result.get("status"))
    check("neg1_reject_code", code == "no_readable_sources", "limits[0]=%r" % (limits[:1]))
    check("neg1_no_matrix", not (result.get("evidence_matrix") or []),
          "evidence_matrix=%d 行" % len(result.get("evidence_matrix") or []))
    return p


def negative_case_not_object(tmp, fx):
    bad = os.path.join(tmp, "case_array.json")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("[1, 2, 3]")
    out = os.path.join(OUT, "negative_case_unusable")
    if os.path.isdir(out):
        shutil.rmtree(out)
    p = run_case(bad, fx["materials"], os.path.join(tmp, "w_n2"), out)
    result = load(os.path.join(out, "result.json")) or {}
    summary = str(result.get("summary") or "")
    code = "case_unusable" if "运行异常" in summary else "not_rejected"
    check("neg2_rejected", result.get("status") == "blocked",
          "result.json status=%r" % result.get("status"))
    check("neg2_reject_code", code == "case_unusable", "summary=%r limits=%r"
          % (summary, (result.get("limits") or [])[:1]))
    check("neg2_no_conclusion", not (result.get("evidence_matrix") or []) and
          (result.get("feasibility") or {}).get("conclusion") == "unknown",
          "evidence_matrix=%d, feasibility=%r"
          % (len(result.get("evidence_matrix") or []), (result.get("feasibility") or {}).get("conclusion")))
    return p


def write_evidence(p, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(["# selftest run log",
                            "started_at: %s" % started,
                            "finished_at: %s" % datetime.now().isoformat(timespec="seconds"),
                            "exit_code: %d" % p.returncode,
                            "stdout:", p.stdout.strip()[:1500] or "(empty)",
                            "stderr:", p.stderr.strip()[:600] or "(empty)", ""]))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic 3-source corpus"},
              {"ts": datetime.now().isoformat(timespec="seconds"), "event": "assertions",
               "detail": {"total": len(ASSERTIONS),
                          "failed": sum(1 for a in ASSERTIONS if not a["pass"])}}]
    with open(os.path.join(POSITIVE_OUT, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    snap = []
    for name in sorted(os.listdir(POSITIVE_OUT)):
        p_ = os.path.join(POSITIVE_OUT, name)
        if os.path.isfile(p_) and name != "result_snapshot.sha":
            snap.append("%s  %s" % (hashlib.sha256(open(p_, "rb").read()).hexdigest(), name))
    with open(os.path.join(POSITIVE_OUT, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(snap)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-041f89c5-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成三篇材料（2 include + 1 转人工确认） ===")
        p, _ = positive(tmp, fx)
        print(p.stdout.strip()[-500:] or "(stdout 为空)")
        write_evidence(p, started)

        print("\n=== 负例 N1 · --materials 指向单个文件 ===")
        p1 = negative_materials_is_file(tmp, fx)
        print(p1.stdout.strip()[-200:])

        print("\n=== 负例 N2 · case.json 是 JSON 数组 ===")
        p2 = negative_case_not_object(tmp, fx)
        print(p2.stdout.strip()[-200:])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
