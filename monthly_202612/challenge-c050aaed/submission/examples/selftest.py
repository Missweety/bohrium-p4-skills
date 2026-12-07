#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，真实调用 scripts/run_case.py 与 scripts/search.py。

  python3 examples/selftest.py

正例用包内自带的**合成**示例材料（examples/paper.md + paper_export.json + case.json），
不是官方案例结果；其中 paper_export.json 故意含一条引文不存在的脏锚点。

负例：
  N1 材料目录里没有任何可读文档 -> status=blocked，limits 写明"没有可读文档"
  N2 检索索引文件不存在          -> search.py status=blocked，reason=index_unreadable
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
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
SEARCH = os.path.join(ROOT, "scripts", "search.py")
CASE = os.path.join(HERE, "case.json")
OUT = os.path.join(HERE, "_out")
POSITIVE_OUT = os.path.join(OUT, "positive")
ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def run_case(case, materials, work, out):
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    return subprocess.run([sys.executable, ENTRY, "--case", case, "--materials", materials,
                           "--work", work, "--out", out], capture_output=True, text=True)


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def positive(tmp):
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    # 材料另拷一份到临时目录：examples/ 下会写入 _out/ 产物，不能让产物反过来混进材料清单
    mats = os.path.join(tmp, "materials")
    os.makedirs(mats, exist_ok=True)
    for name in ("paper.md", "paper_export.json", "task.md"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(mats, name))
    proc = run_case(CASE, mats, os.path.join(tmp, "work_positive"), POSITIVE_OUT)
    result = load(os.path.join(POSITIVE_OUT, "result.json"))

    check("positive_exit_zero", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("positive_result_written", result is not None, os.path.join(POSITIVE_OUT, "result.json"))
    if result is None:
        return proc, None

    contract = (load(CASE, {}) or {}).get("output_contract", {}).get("required") or []
    missing = [k for k in contract if k not in result]
    check("positive_contract_fields", not missing,
          "result.json 缺 output_contract.required 字段=%s" % (missing or "无"))

    anns = result.get("annotations") or []
    check("positive_annotations_count", len(anns) == 4, "result.json:annotations=%d 条" % len(anns))
    no_locator = [a for a in anns if not (a.get("doc_id") and (a.get("page") or a.get("source_ref")))]
    check("positive_annotation_locator", not no_locator,
          "缺 doc_id/page/source_ref 的批注=%d" % len(no_locator))

    types = sorted({a.get("type") for a in anns})
    check("positive_types_kept", "highlight" in types and all(types),
          "result.json:annotations[].type=%s" % types)

    aq = result.get("anchor_quality") or {}
    counts = aq.get("counts") or {}
    check("positive_anchor_counts", counts.get("exact") == 3 and counts.get("quote_not_found") == 1,
          "result.json:anchor_quality.counts=%s" % counts)
    check("positive_dirty_anchor_kept", aq.get("needs_review") == 1,
          "result.json:anchor_quality.needs_review=%s" % aq.get("needs_review"))
    check("positive_status_partial_when_needs_review",
          result.get("status") == "partial" and (aq.get("needs_review") or 0) >= 1,
          "result.json:status=%r（存在待复核锚点时应为 partial）" % result.get("status"))

    notes = result.get("notes") or []
    unsupported = [n for n in notes if not (n.get("annotation_ids") or n.get("support"))]
    check("positive_notes_have_support", bool(notes) and not unsupported,
          "result.json:notes=%d 条，无支撑的=%d" % (len(notes), len(unsupported)))

    checks = (result.get("validation") or {}).get("checks") or []
    failed = [c.get("check") for c in checks if not c.get("pass")]
    check("positive_internal_checks", checks and not failed,
          "result.json:validation.checks 失败项=%s" % (failed or "无"))

    for name in ("annotations.csv", "notes.csv", "links.csv", "audit_report.md",
                 "search_index.json", "run_manifest.json"):
        check("positive_artifact_%s" % name, os.path.exists(os.path.join(POSITIVE_OUT, name)),
              os.path.join(POSITIVE_OUT, name))

    sres = result.get("search_results") or []
    check("positive_search_results", bool(sres) and all(
        r.get("note_id") and r.get("query") for r in sres),
        "result.json:search_results=%d 条" % len(sres))
    return proc, result


def negative_no_documents(tmp):
    empty = os.path.join(tmp, "empty_materials")
    os.makedirs(empty, exist_ok=True)
    out = os.path.join(OUT, "negative_empty_materials")
    if os.path.isdir(out):
        shutil.rmtree(out)
    proc = run_case(os.path.join(tmp, "absent_case.json"), empty, os.path.join(tmp, "w_n1"), out)
    result = load(os.path.join(out, "result.json")) or {}
    limits = " ".join(result.get("limits") or [])
    code = "materials_empty" if "没有可读文档" in limits else "not_rejected"
    check("neg1_rejected", result.get("status") == "blocked",
          "result.json:status=%r" % result.get("status"))
    check("neg1_reject_code", code == "materials_empty",
          "result.json:limits 含'没有可读文档'=%s" % ("没有可读文档" in limits))
    check("neg1_no_fake_inventory", not (result.get("annotations") or []),
          "result.json:annotations=%d 条" % len(result.get("annotations") or []))
    return proc


def negative_missing_index(tmp):
    out = os.path.join(OUT, "negative_missing_index")
    os.makedirs(out, exist_ok=True)
    target = os.path.join(tmp, "absent_index.json")
    proc = subprocess.run([sys.executable, SEARCH, "--index", target, "--query", "待验证"],
                          capture_output=True, text=True)
    payload = {}
    try:
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        payload = {}
    reason = str(payload.get("reason") or "")
    code = "index_unreadable" if reason.startswith("index_unreadable") else "not_rejected"
    check("neg2_rejected", payload.get("status") == "blocked", "search.py status=%r" % payload.get("status"))
    check("neg2_reject_code", code == "index_unreadable", "search.py reason=%r" % reason[:120])
    return proc


def write_evidence(proc, result, started):
    os.makedirs(POSITIVE_OUT, exist_ok=True)
    with open(os.path.join(POSITIVE_OUT, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(["# selftest run log",
                            "started_at: %s" % started,
                            "finished_at: %s" % datetime.now().isoformat(timespec="seconds"),
                            "exit_code: %d" % proc.returncode,
                            "stdout:", proc.stdout.strip()[:1500] or "(empty)",
                            "stderr:", proc.stderr.strip()[:800] or "(empty)", ""]))
    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic annotation fixtures"},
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
            snap.append("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), name))
    with open(os.path.join(POSITIVE_OUT, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(snap)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-c050aaed-") as tmp:
        print("=== 正例 · 包内合成批注材料（4 条批注，含 1 条脏锚点） ===")
        proc, result = positive(tmp)
        print(proc.stdout.strip()[:600] or "(stdout 为空)")
        write_evidence(proc, result, started)

        print("\n=== 负例 N1 · 材料目录里没有可读文档 ===")
        p1 = negative_no_documents(tmp)
        print(p1.stdout.strip()[:300])

        print("\n=== 负例 N2 · 检索索引不存在 ===")
        p2 = negative_missing_index(tmp)
        print(p2.stdout.strip()[:300])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
