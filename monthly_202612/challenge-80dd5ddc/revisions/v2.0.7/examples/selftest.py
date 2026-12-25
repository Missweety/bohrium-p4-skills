#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，真实调用 scripts/ 下的入口，不做 mock。

  python3 examples/selftest.py

角色分工（与 SKILL.md 第 5–12 步一致）：
  - 入口脚本：kernel.py（init/index/verify/emit/check）、kb_map.py、kb_search.py、quote_check.py
  - Agent 侧文件：quotes.json / answer_text.txt / draft.json 由本脚本按**合成材料**写出，
    这是 SKILL 要求 Agent 完成的步骤，不是对入口的 mock。

合成材料：materials/notes_v1.md 与 notes_v2.md（同名不同版本，去除率数值不同）。

负例：
  N1 工作目录里没有任何 case.json -> kernel.py init 退出 1，contract.json.status=blocked
  N2 引文被改写（数值 88.6% -> 92.0%） -> quote_check.py 判 not_verbatim，退出 1
"""
from __future__ import annotations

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
QUOTE = "pH 6.0 时去除率 88.6%，重复三次标准差 1.2。"
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def run(script, args, cwd):
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                          capture_output=True, text=True, cwd=cwd)
    return proc


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build_fixture(tmp):
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats)
    with open(os.path.join(mats, "notes_v2.md"), "w", encoding="utf-8") as fh:
        fh.write("# 实验记录 v2\n\n## 结果\n" + QUOTE + "\n对照组去除率为 71.3%。\n")
    with open(os.path.join(mats, "notes_v1.md"), "w", encoding="utf-8") as fh:
        fh.write("# 实验记录 v1\n\npH 6.0 时去除率 85.0%。\n")
    case = {"case_id": "synthetic-80dd5ddc",
            "question": "pH 6.0 时的去除率是多少？", "materials": mats,
            "output_contract": CONTRACT}
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)
    return {"tmp": tmp, "materials": mats, "case": case_path}


def positive(tmp, fx):
    work = os.path.join(tmp, "work")
    os.makedirs(work)
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    procs = []

    p = run("kernel.py", ["init", "--case", fx["case"], "--out", work], work)
    procs.append(p)
    contract = load(os.path.join(work, "contract.json"), {}) or {}
    check("init_contract", p.returncode == 0 and contract.get("case_id") == "synthetic-80dd5ddc",
          "contract.json case_id=%r, contract_source=%r"
          % (contract.get("case_id"), contract.get("contract_source")))
    check("init_contract_fields", sorted((contract.get("contract") or {}).keys()) == sorted(CONTRACT),
          "contract.json contract=%s" % sorted((contract.get("contract") or {}).keys()))

    p = run("kernel.py", ["index", "--materials", fx["materials"], "--out", work], work)
    procs.append(p)
    ev = load(os.path.join(work, "evidence.json"), {}) or {}
    check("index_reads_two_files",
          len(ev.get("files") or []) == 2 and all(f.get("readable") for f in ev.get("files") or []),
          "evidence.json files=%d" % len(ev.get("files") or []))
    corpus_path = os.path.join(work, "corpus.txt")
    corpus = open(corpus_path, encoding="utf-8").read() if os.path.exists(corpus_path) else ""
    check("index_corpus_has_quote", QUOTE in corpus, "corpus.txt 含原文片段=%s" % (QUOTE in corpus))

    p = run("kb_map.py", ["--materials", fx["materials"], "--out", os.path.join(work, "kb")], work)
    procs.append(p)
    chunks = load(os.path.join(work, "kb", "chunks.json"), []) or []
    versions = load(os.path.join(work, "kb", "versions.json"), {}) or {}
    check("kb_map_chunks", len(chunks) >= 3, "chunks.json 段落数=%d" % len(chunks))
    groups = versions.get("variant_groups") or []
    check("kb_map_variant_group", len(groups) == 1 and groups[0].get("latest") == "notes_v2.md",
          "versions.json variant_groups=%s"
          % [(g.get("key"), g.get("latest")) for g in groups])

    hits_path = os.path.join(work, "kb", "hits_1.json")
    p = run("kb_search.py", ["--index", os.path.join(work, "kb", "chunks.json"),
                             "--query", "去除率", "--out", hits_path, "--topk", "8"], work)
    procs.append(p)
    hits = (load(hits_path, {}) or {}).get("hits") or []
    check("kb_search_hits_with_locator",
          bool(hits) and all(h.get("file") and h.get("locator") and h.get("snippet") for h in hits),
          "hits_1.json 命中=%d 条，字段齐全=%s"
          % (len(hits), all(h.get("file") and h.get("locator") for h in hits)))

    quotes = [{"claim": "E01", "source_path": "materials/notes_v2.md",
               "quote": QUOTE, "locator": "L4-5"}]
    with open(os.path.join(work, "quotes.json"), "w", encoding="utf-8") as fh:
        json.dump(quotes, fh, ensure_ascii=False, indent=1)
    p = run("quote_check.py", ["--evidence", os.path.join(work, "quotes.json"),
                               "--corpus", os.path.join(work, "corpus.txt"),
                               "--out", os.path.join(work, "quote_check.json")], work)
    procs.append(p)
    qc = load(os.path.join(work, "quote_check.json"), {}) or {}
    check("quote_check_pass", qc.get("verdict") == "pass" and qc.get("failed") == 0,
          "quote_check.json verdict=%s failed=%s" % (qc.get("verdict"), qc.get("failed")))

    answer = "pH 6.0 时的去除率为 88.6%%，见实验记录 v2 结果段。"
    with open(os.path.join(work, "answer_text.txt"), "w", encoding="utf-8") as fh:
        fh.write(answer + "\n")
    p = run("kernel.py", ["verify", "--text", os.path.join(work, "answer_text.txt"),
                          "--evidence-dir", work, "--out", work], work)
    procs.append(p)
    check("verify_numbers_supported",
          p.returncode == 0 and "unsupported_numbers=0" in p.stdout,
          "kernel.py verify stdout=%s" % p.stdout.strip()[:160])

    draft = {"status": "partial",
             "limits": "只覆盖给定材料；未联网检索；notes_v1 的旧值未被覆盖。",
             "fields": {
                 "case_id": "synthetic-80dd5ddc", "status": "partial",
                 "answer": answer,
                 "evidence": [{"claim_id": "E01", "source_path": "materials/notes_v2.md",
                               "version": "v2", "locator": "L4-5", "quote": QUOTE}],
                 "uncertainty": ["notes_v1 记为 85.0%，与 v2 的 88.6% 不一致，已并列保留"],
                 "limits": "只覆盖给定材料；未联网检索。"}}
    with open(os.path.join(work, "draft.json"), "w", encoding="utf-8") as fh:
        json.dump(draft, fh, ensure_ascii=False, indent=1)
    p = run("kernel.py", ["emit", "--draft", os.path.join(work, "draft.json"),
                          "--contract-dir", work, "--out", POSITIVE_OUT], work)
    procs.append(p)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))
    check("emit_result_written", result is not None and p.returncode == 0,
          "emit exit=%d, result.json=%s" % (p.returncode, result is not None))
    if result:
        missing = [k for k in CONTRACT if k not in result]
        check("emit_contract_filled", not missing, "result.json 缺契约字段=%s" % (missing or "无"))
        check("emit_status_enum", result.get("status") in ("ok", "partial", "blocked", "refused"),
              "result.json status=%r" % result.get("status"))
        check("emit_evidence_rows", len(result.get("evidence") or []) == 1,
              "result.json evidence 条数=%d" % len(result.get("evidence") or []))

    p = run("kernel.py", ["check", "--out", POSITIVE_OUT], work)
    procs.append(p)
    check("check_pass", p.returncode == 0 and "PASS" in p.stdout,
          "kernel.py check stdout=%s" % p.stdout.strip()[:120])
    return procs


def negative_no_case(tmp):
    empty = os.path.join(tmp, "n1_cwd")
    os.makedirs(empty, exist_ok=True)
    p = run("kernel.py", ["init", "--case", os.path.join(empty, "absent.json"),
                          "--out", os.path.join(empty, "out")], empty)
    contract = load(os.path.join(empty, "out", "contract.json"), {}) or {}
    code = "case_missing" if contract.get("status") == "blocked" else "not_rejected"
    check("neg1_rejected", p.returncode != 0, "kernel.py init exit=%d" % p.returncode)
    check("neg1_reject_code", code == "case_missing",
          "contract.json status=%r missing=%r" % (contract.get("status"), contract.get("missing")))
    return p


def negative_tampered_quote(tmp, fx):
    work = os.path.join(tmp, "n2")
    os.makedirs(work, exist_ok=True)
    p_index = run("kernel.py", ["index", "--materials", fx["materials"], "--out", work], work)
    bad = [{"claim": "E09", "source_path": "materials/notes_v2.md",
            "quote": "pH 6.0 时去除率为 92.0%", "locator": "L4-5"}]
    with open(os.path.join(work, "quotes.json"), "w", encoding="utf-8") as fh:
        json.dump(bad, fh, ensure_ascii=False, indent=1)
    p = run("quote_check.py", ["--evidence", os.path.join(work, "quotes.json"),
                               "--corpus", os.path.join(work, "corpus.txt"),
                               "--out", os.path.join(work, "quote_check.json")], work)
    qc = load(os.path.join(work, "quote_check.json"), {}) or {}
    statuses = [r.get("status") for r in qc.get("results") or []]
    code = "not_verbatim" if "not_verbatim" in statuses else "not_rejected"
    check("neg2_rejected", p.returncode != 0 and qc.get("verdict") != "pass",
          "quote_check exit=%d verdict=%r (index_exit=%d)"
          % (p.returncode, qc.get("verdict"), p_index.returncode))
    check("neg2_reject_code", code == "not_verbatim", "results[].status=%s" % statuses)
    return p


def write_evidence(procs, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    lines = ["# selftest run log", "started_at: %s" % started,
             "finished_at: %s" % datetime.now().isoformat(timespec="seconds")]
    for i, p in enumerate(procs, 1):
        lines += ["", "## step %d exit=%d" % (i, p.returncode),
                  p.stdout.strip()[:1200] or "(stdout 为空)"]
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic kb"},
              {"ts": datetime.now().isoformat(timespec="seconds"), "event": "assertions",
               "detail": {"total": len(ASSERTIONS),
                          "failed": sum(1 for a in ASSERTIONS if not a["pass"])}}]
    with open(os.path.join(POSITIVE_OUT, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    import hashlib
    snap = []
    for name in sorted(os.listdir(POSITIVE_OUT)):
        p = os.path.join(POSITIVE_OUT, name)
        if os.path.isfile(p) and name != "result_snapshot.sha":
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            snap.append("%s  %s" % (h, name))
    with open(os.path.join(POSITIVE_OUT, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(snap)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-80dd5ddc-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成资料库（v1/v2 同名变体，问题带唯一数值答案） ===")
        procs = positive(tmp, fx)
        for p in procs:
            print(p.stdout.strip()[:400] or "(stdout 为空)")
        write_evidence(procs, started)

        print("\n=== 负例 N1 · 任何位置都没有 case.json ===")
        p1 = negative_no_case(tmp)
        print(p1.stdout.strip()[:300])

        print("\n=== 负例 N2 · 引文数值被改写 ===")
        p2 = negative_tampered_quote(tmp, fx)
        print(p2.stdout.strip()[:300])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
