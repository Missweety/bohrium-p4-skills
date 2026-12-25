#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，全部真实调用 scripts/ 下的入口，不做 mock。

  python3 examples/selftest.py

正例链：kernel init → index → （Agent 写 evidence_table/quotes/report/search_log）
        → evidence_rank → quote_check → report_audit --strict → verify → emit → check

合成材料（**合成**，非官方案例）：materials/a.md（报告正相关）与 materials/b.md（复现未观察到相关性），
故意构成一对冲突证据；Q2 无任何证据，用来验证"未覆盖必须写进研究空白段"。

负例：
  N1 工作目录与 --case 都没有 case.json -> kernel.py init 退出 1，contract.json.status=blocked
  N2 冲突段删掉反证 -> report_audit.py --strict 报 refuting evidence missing 并退出 1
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
SCRIPTS = os.path.join(ROOT, "scripts")
OUT = os.path.join(HERE, "_out")
POSITIVE_OUT = os.path.join(OUT, "positive")

CONTRACT = {"case_id": "string", "status": "string", "answer": "string",
            "evidence": "array", "uncertainty": "array", "limits": "string"}
Q1 = "在 2020 年的实验中，X 与 Y 呈正相关，相关系数 0.42。"
Q2 = "复现实验未观察到 X 与 Y 的相关性。"
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def run(script, args, cwd):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                          capture_output=True, text=True, cwd=cwd)


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


REPORT = """# X 与 Y 关系的证据综述

## 1. 研究问题与范围

本综述共 2 份材料，全部为内部实验记录。

## 2. 拆解

- Q1：X 与 Y 是否相关。
- Q2：低温条件下是否成立。

## 3. 证据矩阵

| id | 来源 | 立场 |
|---|---|---|
| E01 | materials/a.md | support |
| E02 | materials/b.md | refute |

## 4. 综合结论

两份记录对 X 与 Y 的相关性给出相反结论，需并列呈现 [E01,E02]。

## 5. 冲突与反证

E02 未能复现 E01 的相关性结果。

## 6. 研究空白

Q2 未覆盖：检索式 "低温 相关性" 零命中。

## 7. 待验证清单

需要低温条件下的独立实验数据。

## 8. 不确定性与限制

材料仅两份，均无方法学细节。
"""


def build_fixture(tmp):
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats)
    with open(os.path.join(mats, "a.md"), "w", encoding="utf-8") as fh:
        fh.write("# 实验 A\n\n" + Q1 + "\n")
    with open(os.path.join(mats, "b.md"), "w", encoding="utf-8") as fh:
        fh.write("# 复现实验 B\n\n" + Q2 + "\n")
    case = {"case_id": "synthetic-f8fb8bda", "research_question": "X 与 Y 是否相关？",
            "materials": mats, "output_contract": CONTRACT}
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return {"tmp": tmp, "materials": mats, "case": case_path}


def write_agent_artifacts(work):
    table = {"subquestions": [{"id": "Q1", "text": "X 与 Y 是否相关"},
                              {"id": "Q2", "text": "这种相关性在低温下是否成立"}],
             "evidence": [
                 {"id": "E01", "subq": "Q1", "claim": "实验 A 报告 X 与 Y 正相关",
                  "source_path": "materials/a.md", "locator": "L3-3", "quote": Q1,
                  "source_type": "report", "directness": "direct", "design": "none",
                  "stance": "support", "year": 2020},
                 {"id": "E02", "subq": "Q1", "claim": "复现实验 B 未观察到相关性",
                  "source_path": "materials/b.md", "locator": "L3-3", "quote": Q2,
                  "source_type": "report", "directness": "direct", "design": "none",
                  "stance": "refute", "year": 2021}]}
    with open(os.path.join(work, "evidence_table.json"), "w", encoding="utf-8") as fh:
        json.dump(table, fh, ensure_ascii=False, indent=1)
    quotes = [{"id": "E01", "source_path": "materials/a.md", "quote": Q1},
              {"id": "E02", "source_path": "materials/b.md", "quote": Q2}]
    with open(os.path.join(work, "quotes.json"), "w", encoding="utf-8") as fh:
        json.dump(quotes, fh, ensure_ascii=False, indent=1)
    log = [{"subq": "Q1", "query": "X Y 相关性", "hits": 2, "empty": False},
           {"subq": "Q2", "query": "低温 相关性", "hits": 0, "empty": True}]
    with open(os.path.join(work, "search_log.json"), "w", encoding="utf-8") as fh:
        json.dump(log, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(work, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(REPORT)


ANSWER = ("给定材料中，实验 A 报告 X 与 Y 呈正相关（相关系数 0.42）[E01]；"
          "复现实验 B 未观察到该相关性 [E02]。两者结论相反，本综述并列呈现而不做取舍，"
          "也不把其中一方当作默认结论。就证据强度而言，两份材料都是内部实验记录，"
          "没有独立方法学细节，因此目前只能说不确定性较高。"
          "低温条件（Q2）没有任何证据，因此无法判断该相关性在低温下是否成立。")


def positive(tmp, fx):
    work = os.path.join(tmp, "work")
    os.makedirs(work)
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    procs = []

    p = run("kernel.py", ["init", "--case", fx["case"], "--out", work], work)
    procs.append(p)
    contract = load(os.path.join(work, "contract.json"), {}) or {}
    check("init_contract", p.returncode == 0 and contract.get("case_id") == "synthetic-f8fb8bda",
          "contract.json case_id=%r" % contract.get("case_id"))

    p = run("kernel.py", ["index", "--materials", fx["materials"], "--out", work], work)
    procs.append(p)
    index = load(os.path.join(work, "evidence.json"), {}) or {}
    readable = index.get("files_readable")
    if readable is None:
        readable = sum(1 for f in index.get("files") or [] if f.get("readable"))
    check("index_two_readable", readable == 2, "evidence.json files_readable=%s" % readable)
    corpus = open(os.path.join(work, "corpus.txt"), encoding="utf-8").read() \
        if os.path.exists(os.path.join(work, "corpus.txt")) else ""
    check("index_corpus_has_quotes", Q1 in corpus and Q2 in corpus, "corpus.txt 含两条原文")

    write_agent_artifacts(work)

    p = run("evidence_rank.py", ["--table", "work/evidence_table.json",
                                 "--corpus","work/corpus.txt","--out", "work/evidence_rank.json"], tmp)
    procs.append(p)
    rank = load(os.path.join(work, "evidence_rank.json"), {}) or {}
    grades = sorted({r.get("grade") for r in rank.get("ranked") or []})
    check("rank_runs", p.returncode == 0 and rank.get("evidence_total") == 2,
          "evidence_rank.json evidence_total=%s" % rank.get("evidence_total"))
    check("rank_grades_emitted", grades == ["B"], "evidence_rank.json grades=%s" % grades)
    check("rank_conflict_detected", len(rank.get("conflicts") or []) == 1,
          "evidence_rank.json conflicts=%s" % rank.get("conflicts"))
    check("rank_gap_detected", (rank.get("gaps") or []) == ["Q2"],
          "evidence_rank.json gaps=%s" % rank.get("gaps"))

    p = run("quote_check.py", ["--evidence", "work/quotes.json", "--corpus", "work/corpus.txt",
                               "--out", "work/quote_check.json"], tmp)
    procs.append(p)
    qc = load(os.path.join(work, "quote_check.json"), {}) or {}
    check("quote_check_pass", qc.get("verdict") == "pass" and qc.get("failed") == 0,
          "quote_check.json verdict=%s failed=%s" % (qc.get("verdict"), qc.get("failed")))

    p = run("report_audit.py", ["--report", "work/report.md", "--rank", "work/evidence_rank.json",
                                "--search-log", "work/search_log.json",
                                "--evidence", "work/evidence.json",
                                "--out", "work/report_audit.json", "--strict"], tmp)
    procs.append(p)
    audit = load(os.path.join(work, "report_audit.json"), {}) or {}
    check("report_audit_pass",
          p.returncode == 0 and audit.get("verdict") == "pass" and not audit.get("errors"),
          "report_audit.json verdict=%s sections=%s errors=%s"
          % (audit.get("verdict"), len(audit.get("sections_found") or []), audit.get("errors")))

    p = run("kernel.py", ["verify", "--text", "work/report.md", "--evidence-dir", "work",
                          "--out", "work"], tmp)
    procs.append(p)
    claims = load(os.path.join(work, "claims.json"), {}) or {}
    check("verify_numbers_supported",
          p.returncode == 0 and not (claims.get("unsupported_numbers") or []),
          "claims.json unsupported_numbers=%s" % (claims.get("unsupported_numbers") or []))
    check("verify_citations_in_sources",
          not (claims.get("citations_not_in_sources") or []),
          "claims.json citations_not_in_sources=%s" % (claims.get("citations_not_in_sources") or []))

    draft = {"status": "partial", "limits": "仅两份材料；Q2 未覆盖；未联网。",
             "fields": {"case_id": "synthetic-f8fb8bda", "status": "partial", "answer": ANSWER,
                        "evidence": [
                            {"claim_id": "E01", "source_path": "materials/a.md",
                             "locator": "L3-3", "quote": Q1},
                            {"claim_id": "E02", "source_path": "materials/b.md",
                             "locator": "L3-3", "quote": Q2}],
                        "uncertainty": ["Q2 低温条件无证据，未覆盖"],
                        "limits": "仅两份材料"}}
    with open(os.path.join(work, "draft.json"), "w", encoding="utf-8") as fh:
        json.dump(draft, fh, ensure_ascii=False, indent=1)
    p = run("kernel.py", ["emit", "--draft", "work/draft.json", "--contract-dir", "work",
                          "--out", POSITIVE_OUT], tmp)
    procs.append(p)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))
    check("emit_result", result is not None and p.returncode == 0,
          "emit exit=%d missing_contract_fields=%s"
          % (p.returncode, (result or {}).get("missing_contract_fields")))
    if result:
        missing = [k for k in CONTRACT if k not in result]
        check("emit_contract_fields", not missing, "result.json 缺契约字段=%s" % (missing or "无"))
        check("emit_status_partial", result.get("status") == "partial",
              "result.json status=%r" % result.get("status"))
        check("emit_limits_present", bool((result.get("limits") or "").strip()),
              "result.json limits=%r" % result.get("limits"))

    p = run("kernel.py", ["check", "--out", POSITIVE_OUT], tmp)
    procs.append(p)
    check("check_pass", p.returncode == 0 and "PASS" in p.stdout,
          "kernel.py check exit=%d stdout=%s" % (p.returncode, p.stdout.strip()[:120]))

    for name in ("report_audit.json", "quote_check.json", "evidence_rank.json"):
        shutil.copyfile(os.path.join(work, name), os.path.join(POSITIVE_OUT, name))
    return procs


def negative_no_case(tmp):
    empty = os.path.join(tmp, "n1")
    os.makedirs(empty, exist_ok=True)
    p = run("kernel.py", ["init", "--case", os.path.join(empty, "absent.json"),
                          "--out", os.path.join(empty, "out")], empty)
    contract = load(os.path.join(empty, "out", "contract.json"), {}) or {}
    code = "case_missing" if contract.get("status") == "blocked" else "not_rejected"
    check("neg1_rejected", p.returncode != 0, "kernel.py init exit=%d" % p.returncode)
    check("neg1_reject_code", code == "case_missing",
          "contract.json status=%r missing=%r" % (contract.get("status"), contract.get("missing")))
    return p


def negative_missing_refute(tmp, work_src):
    work = os.path.join(tmp, "n2")
    os.makedirs(work)
    for name in ("evidence.json", "evidence_rank.json", "search_log.json"):
        shutil.copyfile(os.path.join(work_src, name), os.path.join(work, name))
    bad = REPORT.replace("E02 未能复现 E01 的相关性结果。", "本段暂时留空。")
    with open(os.path.join(work, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(bad)
    p = run("report_audit.py", ["--report", "report.md", "--rank", "evidence_rank.json",
                                "--search-log", "search_log.json",
                                "--evidence", "evidence.json",
                                "--out", "report_audit.json", "--strict"], work)
    audit = load(os.path.join(work, "report_audit.json"), {}) or {}
    errors = " ".join(audit.get("errors") or [])
    code = "refute_missing_from_conflict_section" if "refuting evidence" in errors else "not_rejected"
    check("neg2_rejected", p.returncode != 0 and audit.get("verdict") == "fail",
          "report_audit exit=%d verdict=%r" % (p.returncode, audit.get("verdict")))
    check("neg2_reject_code", code == "refute_missing_from_conflict_section",
          "report_audit.json errors=%s" % (audit.get("errors") or [])[:3])
    return p


def write_evidence(procs, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    lines = ["# selftest run log", "started_at: %s" % started,
             "finished_at: %s" % datetime.now().isoformat(timespec="seconds")]
    for i, p in enumerate(procs, 1):
        lines += ["", "## step %d exit=%d" % (i, p.returncode),
                  p.stdout.strip()[:1000] or "(stdout 为空)",
                  p.stderr.strip()[:300]]
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic conflict pair"},
              {"ts": datetime.now().isoformat(timespec="seconds"), "event": "assertions",
               "detail": {"total": len(ASSERTIONS),
                          "failed": sum(1 for a in ASSERTIONS if not a["pass"])}}]
    with open(os.path.join(POSITIVE_OUT, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    snap = []
    for name in sorted(os.listdir(POSITIVE_OUT)):
        p = os.path.join(POSITIVE_OUT, name)
        if os.path.isfile(p) and name != "result_snapshot.sha":
            snap.append("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), name))
    with open(os.path.join(POSITIVE_OUT, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(snap)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-f8fb8bda-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成冲突证据对（support/refute）+ 一个未覆盖子问题 ===")
        procs = positive(tmp, fx)
        for p in procs:
            print(p.stdout.strip()[:300] or "(stdout 为空)")
        write_evidence(procs, started)

        print("\n=== 负例 N1 · 任何位置都没有 case.json ===")
        p1 = negative_no_case(tmp)
        print(p1.stdout.strip()[:300])

        print("\n=== 负例 N2 · 冲突段删掉反证 ===")
        p2 = negative_missing_refute(tmp, os.path.join(tmp, "work"))
        print(p2.stdout.strip()[:400])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
