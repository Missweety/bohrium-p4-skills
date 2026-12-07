#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，真实调用 scripts/run_case.py，不做 mock。

  python3 examples/selftest.py

合成材料（**合成**，非官方案例）：materials/2020_alpha.md 与 materials/2021_beta.md，
各带题名/作者/年份/DOI/期刊行与一句结论，用于验证抽取、筛选、矩阵与出件。

负例：
  N1 case.json 不存在            -> status=blocked，contract.json.missing="case.json not found"，退出 1
  N2 材料目录为空                -> engine.py index 退出 2，status=blocked，写明中止步骤
"""
from __future__ import annotations

import hashlib
import json
import os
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
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build_fixture(tmp):
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats)
    with open(os.path.join(mats, "2020_alpha.md"), "w", encoding="utf-8") as fh:
        fh.write("# Alpha: Ni catalysts for CO2 methanation\n\n"
                 "Authors: Li Wei, Zhang Min\nYear: 2020\nDOI: 10.1000/alpha.2020\n"
                 "Journal: Journal of Catalysis\n\n"
                 "Ni/Al2O3 catalysts reach 82% CO2 conversion at 350 C.\n")
    with open(os.path.join(mats, "2021_beta.md"), "w", encoding="utf-8") as fh:
        fh.write("# Beta: Ru promotion of Ni catalysts\n\n"
                 "Authors: Wang Fang\nYear: 2021\nDOI: 10.1000/beta.2021\n"
                 "Journal: Applied Catalysis B\n\n"
                 "Adding 0.5 wt% Ru improves low-temperature activity of Ni catalysts.\n")
    case = {"case_id": "synthetic-073af7d3", "task": "review",
            "question": "Ni 基催化剂如何提升 CO2 甲烷化低温活性？",
            "materials": mats,
            "output_contract": {"status": "string", "answer": "string", "evidence": "array",
                                "uncertainty": "array", "limits": "string"}}
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return {"tmp": tmp, "materials": mats, "case": case_path}


def run_case(case, work, out, mode="review"):
    return subprocess.run([sys.executable, ENTRY, "--case", case, "--work", work,
                           "--out", out, "--mode", mode], capture_output=True, text=True)


def positive(tmp, fx):
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    p = run_case(fx["case"], os.path.join(tmp, "work"), POSITIVE_OUT)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))
    check("positive_exit_zero", p.returncode == 0, "exit=%d" % p.returncode)
    check("positive_check_pass", "PASS" in p.stdout.splitlines()[-1] if p.stdout.strip() else False,
          "run_case 末行=%r" % (p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""))
    check("positive_result_written", result is not None, os.path.join(POSITIVE_OUT, "result.json"))
    if result is None:
        return p, None
    check("positive_case_id", result.get("case_id") == "synthetic-073af7d3",
          "result.json case_id=%r" % result.get("case_id"))
    check("positive_status", result.get("status") in ("ok", "success", "partial"),
          "result.json status=%r limits=%s" % (result.get("status"), result.get("limits")))

    matrix = result.get("evidence_matrix") or []
    check("positive_matrix_two_rows", len(matrix) == 2,
          "result.json evidence_matrix=%d 行" % len(matrix))
    check("positive_matrix_has_locator",
          all(m.get("source_id") and m.get("file") and m.get("title") for m in matrix),
          "evidence_matrix 缺 source_id/file/title 的行=%d"
          % sum(1 for m in matrix if not (m.get("source_id") and m.get("file") and m.get("title"))))
    check("positive_matrix_has_year",
          all(m.get("year") for m in matrix),
          "evidence_matrix year=%s" % [m.get("year") for m in matrix])
    check("positive_quotes_verbatim",
          all(any(q.get("quote", "").strip() and q["quote"].strip() in
                  open(m["file"], encoding="utf-8").read() for q in m.get("quotes") or [])
              for m in matrix if m.get("quotes")) if any(m.get("quotes") for m in matrix) else True,
          "evidence_matrix quotes 逐字校验（无 quote 时视为抽取式通过）")

    screening = result.get("screening") or {}
    counts = result.get("counts") or {}
    check("positive_screening_closure",
          counts.get("included") == len(screening.get("included") or []) and
          counts.get("included") == len(matrix),
          "counts.included=%s, screening.included=%d, matrix=%d"
          % (counts.get("included"), len(screening.get("included") or []), len(matrix)))
    check("positive_criteria_recorded", bool(screening.get("criteria")),
          "screening.criteria=%s" % json.dumps(screening.get("criteria") or {}, ensure_ascii=False)[:120])
    check("positive_question_echoed",
          (result.get("research_product") or {}).get("question") ==
          "Ni 基催化剂如何提升 CO2 甲烷化低温活性？",
          "research_product.question=%r" % (result.get("research_product") or {}).get("question"))

    metrics = (result.get("checks") or {}).get("metrics") or {}
    check("positive_internal_checks_all_true", metrics and all(metrics.values()),
          "checks.metrics 失败项=%s" % ([k for k, v in metrics.items() if not v] or "无"))
    check("positive_uncertainty_reported", bool(result.get("uncertainty")),
          "uncertainty keys=%s" % sorted(result.get("uncertainty") or {}))
    for name in ("report.md", "matrix.csv", "screening.csv"):
        check("positive_artifact_%s" % name, os.path.exists(os.path.join(POSITIVE_OUT, name)),
              os.path.join(POSITIVE_OUT, name))
    rq = result.get("research_product") or {}
    check("positive_no_invented_trends_in_review_mode",
          result.get("mode") == "review" and not rq.get("trends"),
          "mode=%r research_product.trends=%r" % (result.get("mode"), rq.get("trends")))
    return p, result


def negative_missing_case(tmp):
    out = os.path.join(OUT, "negative_case_missing")
    work = os.path.join(tmp, "w_n1")
    if os.path.isdir(out):
        shutil.rmtree(out)
    p = run_case(os.path.join(tmp, "absent_case.json"), work, out)
    result = load(os.path.join(out, "result.json")) or {}
    contract = load(os.path.join(work, "contract.json")) or {}
    code = "case_missing" if contract.get("missing") == "case.json not found" else "not_rejected"
    check("neg1_rejected", p.returncode != 0 and result.get("status") == "blocked",
          "exit=%d status=%r" % (p.returncode, result.get("status")))
    check("neg1_reject_code", code == "case_missing",
          "work/contract.json missing=%r" % contract.get("missing"))
    check("neg1_no_evidence", not (result.get("evidence_matrix") or []),
          "result.json evidence_matrix=%d 行" % len(result.get("evidence_matrix") or []))
    return p


def negative_empty_materials(tmp):
    empty = os.path.join(tmp, "empty_materials")
    os.makedirs(empty, exist_ok=True)
    case = load(os.path.join(tmp, "case.json"), {}) or {}
    case["materials"] = empty
    path = os.path.join(tmp, "case_empty.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    out = os.path.join(OUT, "negative_empty_materials")
    if os.path.isdir(out):
        shutil.rmtree(out)
    p = run_case(path, os.path.join(tmp, "w_n2"), out)
    result = load(os.path.join(out, "result.json")) or {}
    limits = str(result.get("limits") or "")
    code = "no_readable_materials" if "engine.py index" in limits else "not_rejected"
    check("neg2_rejected", p.returncode != 0 and result.get("status") == "blocked",
          "exit=%d status=%r" % (p.returncode, result.get("status")))
    check("neg2_reject_code", code == "no_readable_materials", "result.json limits=%r" % limits[:120])
    check("neg2_step_recorded",
          (result.get("failures") or [{}])[0].get("step") == "engine.py index",
          "failures=%s" % (result.get("failures") or [])[:1])
    return p


def write_evidence(p, result, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(["# selftest run log",
                            "started_at: %s" % started,
                            "finished_at: %s" % datetime.now().isoformat(timespec="seconds"),
                            "exit_code: %d" % p.returncode,
                            "stdout:", p.stdout.strip()[:2000] or "(empty)",
                            "stderr:", p.stderr.strip()[:600] or "(empty)", ""]))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic 2-paper corpus"},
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
    with tempfile.TemporaryDirectory(prefix="selftest-073af7d3-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成两篇材料（review 模式） ===")
        p, result = positive(tmp, fx)
        print(p.stdout.strip()[-800:] or "(stdout 为空)")
        write_evidence(p, result, started)

        print("\n=== 负例 N1 · case.json 不存在 ===")
        p1 = negative_missing_case(tmp)
        print(p1.stdout.strip()[-300:])

        print("\n=== 负例 N2 · 材料目录为空 ===")
        p2 = negative_empty_materials(tmp)
        print(p2.stdout.strip()[-300:])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
