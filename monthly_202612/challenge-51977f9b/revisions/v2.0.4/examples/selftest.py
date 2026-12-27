#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，真实调用 scripts/synthesis.py，不做 mock。

  python3 examples/selftest.py

合成材料（**合成**，非官方案例）：materials/A.md（1200 h、12 wt% 以下提升）与
materials/B.md（烧结降至 600 h、8 wt% 以上无增益），构成一对可比但结论不同的证据。

流程：prepare（冻结协议 + 段落定位）→ Agent 依据 sources.json 的段落写 synthesis.json
（每条 evidence 必须带 row 级 sha256 与 locator）→ assemble --systematic。

负例：
  N1 空语料 prepare -> 退出 1，status=failed，failures>=1
  N2 协议条款定义为空 -> 退出 1，错误原文含 "protocol criteria need a non-empty definition: C1"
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
ENTRY = os.path.join(ROOT, "scripts", "synthesis.py")
OUT = os.path.join(HERE, "_out")
POSITIVE_OUT = os.path.join(OUT, "positive")
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def run(args, cwd):
    proc = subprocess.run([sys.executable, ENTRY] + args, capture_output=True, text=True, cwd=cwd)
    payload = None
    body = proc.stdout.strip()
    for candidate in (body, body.splitlines()[-1] if body else ""):
        if not candidate:
            continue
        try:
            payload = json.loads(candidate)
            break
        except ValueError:
            continue
    return proc, payload


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build_fixture(tmp):
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats)
    with open(os.path.join(mats, "A.md"), "w", encoding="utf-8") as fh:
        fh.write("# Study A on catalyst lifetime\n\n"
                 "We measured catalyst lifetime of 1200 h at 550 C in a fixed-bed reactor.\n\n"
                 "Lifetime increased with Ni loading up to 12 wt%.\n")
    with open(os.path.join(mats, "B.md"), "w", encoding="utf-8") as fh:
        fh.write("# Study B: sintering and lifetime\n\n"
                 "Under steam reforming, sintering reduced lifetime to 600 h for the same loading.\n\n"
                 "We found no lifetime gain above 8 wt% Ni.\n")
    protocol = {"case_id": "synthetic-51977f9b", "version": "1.0",
                "question": "Ni 负载如何影响催化剂寿命？",
                "criteria": {"C1": {"definition": "报告催化剂寿命或失活速率"},
                             "C2": {"definition": "材料体系为 Ni 基重整催化剂"}},
                "search": {"sources": ["materials"], "languages": ["en"],
                           "year_range": [2000, 2025]}}
    with open(os.path.join(tmp, "protocol.json"), "w", encoding="utf-8") as fh:
        json.dump(protocol, fh, ensure_ascii=False, indent=1)
    records = [{"id": "R1", "source_id": "A.md", "title": "Study A on catalyst lifetime", "year": 2015},
               {"id": "R2", "source_id": "B.md", "title": "Study B: sintering and lifetime", "year": 2018}]
    with open(os.path.join(tmp, "records.json"), "w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=1)
    return {"tmp": tmp, "materials": mats}


def write_synthesis(work_dir):
    """Agent 侧步骤：只从 sources.json 里真实存在的段落取 quote/locator/sha256。"""
    src = load(os.path.join(work_dir, "sources.json"), {}) or {}
    paras = {(p.get("source_id"), p.get("locator")): p for p in src.get("paragraphs") or []}

    def ev(sid, loc):
        p = paras[(sid, loc)]
        return {"source_id": sid, "locator": loc, "quote": p["quote"], "sha256": p["sha256"]}

    tpl = load(os.path.join(work_dir, "synthesis-template.json"), {}) or {}
    tpl["title"] = "Ni 负载与催化剂寿命的证据综合"
    tpl["decisions"] = [
        {"record_id": "R1", "title_abstract": "include", "fulltext": "include",
         "duplicate_of": None, "criterion": "C1", "reason": "报告 1200 h 寿命",
         "quality": [{"domain": "lifetime measurement", "judgment": "low",
                      "basis": "单点条件，无重复实验", "evidence": [ev("A.md", "text/para.2")]}],
         "evidence": [ev("A.md", "text/para.2")]},
        {"record_id": "R2", "title_abstract": "include", "fulltext": "include",
         "duplicate_of": None, "criterion": "C2", "reason": "报告烧结与寿命",
         "quality": [{"domain": "lifetime measurement", "judgment": "low",
                      "basis": "未给重复次数", "evidence": [ev("B.md", "text/para.2")]}],
         "evidence": [ev("B.md", "text/para.2")]}]
    tpl["sections"] = [{"heading": "Ni 负载对寿命的影响", "claims": [
        {"kind": "finding", "text": "A 报告 1200 h 寿命，并在 12 wt% 以下随负载提升。",
         "evidence": [ev("A.md", "text/para.2"), ev("A.md", "text/para.3")]},
        {"kind": "finding", "text": "B 报告烧结使寿命降至 600 h，且 8 wt% 以上无增益。",
         "evidence": [ev("B.md", "text/para.2"), ev("B.md", "text/para.3")]}]}]
    tpl["gaps"] = [{"text": "8–12 wt% 区间没有系统扫描。", "basis_type": "corpus_bounded_inference",
                    "evidence": [ev("A.md", "text/para.3")]}]
    tpl["limitations"] = ["仅两份材料，实验条件不可比"]
    path = os.path.join(work_dir, "synthesis.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(tpl, fh, ensure_ascii=False, indent=2)
    return path


def positive(tmp, fx):
    work = os.path.join(tmp, "work")
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    procs = []

    p, payload = run(["prepare", "--input", "materials", "--protocol", "protocol.json",
                      "--records", "records.json", "--out", "work/review-sources"], tmp)
    procs.append(p)
    snap = load(os.path.join(work, "review-sources", "sources.json"), {}) or {}
    check("prepare_runs", p.returncode == 0 and (payload or {}).get("sources") == 2,
          "prepare exit=%d sources=%s" % (p.returncode, (payload or {}).get("sources")))
    check("prepare_frozen_protocol", bool(snap.get("protocol_sha256")),
          "sources.json protocol_sha256=%s" % str(snap.get("protocol_sha256"))[:16])
    check("prepare_paragraphs_located",
          len(snap.get("paragraphs") or []) >= 6 and all(
              p_.get("locator") and p_.get("sha256") for p_ in snap.get("paragraphs") or []),
          "sources.json paragraphs=%d" % len(snap.get("paragraphs") or []))

    synthesis = write_synthesis(os.path.join(work, "review-sources"))
    p, payload = run(["assemble", "--sources", "work/review-sources/sources.json",
                      "--work", synthesis, "--systematic", "--out", POSITIVE_OUT], tmp)
    procs.append(p)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))
    check("assemble_exit", p.returncode == 0, "assemble exit=%d" % p.returncode)
    check("assemble_result_written", result is not None, os.path.join(POSITIVE_OUT, "result.json"))
    if result:
        check("assemble_status_success", result.get("status") == "success",
              "result.json status=%r errors=%s" % (result.get("status"), result.get("errors")))
        v = load(os.path.join(POSITIVE_OUT, "validation.json"), {}) or {}
        check("validation_passed", v.get("passed") is True and not v.get("errors"),
              "validation.json passed=%s errors=%s" % (v.get("passed"), v.get("errors")))
        flow = result.get("flow") or {}
        check("flow_closed", flow.get("closed") is True and flow.get("records_identified") == 2,
              "result.json flow=%s" % json.dumps(flow, ensure_ascii=False)[:160])
        screen = result.get("screening") or []
        check("screening_decisions_complete",
              len(screen) == 2 and all(s.get("criterion") and s.get("reason") for s in screen),
              "result.json screening=%d 条" % len(screen))
        matrix = result.get("evidence_matrix") or []
        check("evidence_matrix_has_sha256",
              len(matrix) >= 4 and all((m.get("evidence") or {}).get("sha256") for m in matrix),
              "result.json evidence_matrix=%d 条" % len(matrix))
        quotes_ok = all(
            any(p_.get("quote") == (m.get("evidence") or {}).get("quote")
                and p_.get("sha256") == (m.get("evidence") or {}).get("sha256")
                for p_ in snap.get("paragraphs") or [])
            for m in matrix)
        check("evidence_matches_frozen_paragraphs", quotes_ok,
              "evidence_matrix 每条 quote+sha256 都能在 sources.json 段落里找到")
        check("protocol_echoed",
              (result.get("protocol") or {}).get("question") and
              (result.get("protocol") or {}).get("criteria"),
              "result.json protocol 回显 question/criteria=%s"
              % sorted((result.get("protocol") or {}).keys()))
        for name in ("review.md", "evidence-matrix.json", "flow.json", "validation.json"):
            check("deliverable_%s" % name, os.path.exists(os.path.join(POSITIVE_OUT, name)),
                  os.path.join(POSITIVE_OUT, name))
    return procs


def negative_empty_corpus(tmp):
    empty = os.path.join(tmp, "empty_corpus")
    os.makedirs(empty, exist_ok=True)
    out = os.path.join(OUT, "negative_empty_corpus")
    if os.path.isdir(out):
        shutil.rmtree(out)
    p, payload = run(["prepare", "--input", empty, "--protocol", "protocol.json",
                      "--out", "work_empty"], tmp)
    code = "empty_corpus" if (payload or {}).get("status") == "failed" else "not_rejected"
    check("neg1_rejected", p.returncode != 0 and (payload or {}).get("status") == "failed",
          "prepare exit=%d status=%r" % (p.returncode, (payload or {}).get("status")))
    check("neg1_reject_code", code == "empty_corpus",
          "prepare 输出 status=%r failures=%s"
          % ((payload or {}).get("status"), (payload or {}).get("failures")))
    return p


def negative_bad_protocol(tmp):
    bad = load(os.path.join(tmp, "protocol.json"), {}) or {}
    bad["criteria"] = {"C1": {"definition": ""}}
    with open(os.path.join(tmp, "protocol_bad.json"), "w", encoding="utf-8") as fh:
        json.dump(bad, fh, ensure_ascii=False, indent=1)
    p, payload = run(["prepare", "--input", "materials", "--protocol", "protocol_bad.json",
                      "--records", "records.json", "--out", "work_bad"], tmp)
    err = str((payload or {}).get("error") or "")
    code = "protocol_criteria_empty" if "non-empty definition" in err else "not_rejected"
    check("neg2_rejected", p.returncode != 0, "prepare exit=%d" % p.returncode)
    check("neg2_reject_code", code == "protocol_criteria_empty", "prepare error=%r" % err[:120])
    check("neg2_error_names_criterion", "C1" in err,
          "prepare 的 error 是否点名违规条款 C1=%s（实现会先写 sources.json 再退出，故不断言目录为空）"
          % ("C1" in err))
    return p


def write_evidence(procs, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    lines = ["# selftest run log", "started_at: %s" % started,
             "finished_at: %s" % datetime.now().isoformat(timespec="seconds")]
    for i, p in enumerate(procs, 1):
        lines += ["", "## step %d exit=%d" % (i, p.returncode),
                  p.stdout.strip()[:1200] or "(stdout 为空)", p.stderr.strip()[:300]]
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic 2-source corpus"},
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
    with tempfile.TemporaryDirectory(prefix="selftest-51977f9b-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成两篇材料（可比但结论不同） ===")
        procs = positive(tmp, fx)
        for p in procs:
            print(p.stdout.strip()[:400] or "(stdout 为空)")
        write_evidence(procs, started)

        print("\n=== 负例 N1 · 空语料 ===")
        p1 = negative_empty_corpus(tmp)
        print(p1.stdout.strip()[:300])

        print("\n=== 负例 N2 · 协议条款定义为空 ===")
        p2 = negative_bad_protocol(tmp)
        print(p2.stdout.strip()[:300])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
