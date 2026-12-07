#!/usr/bin/env python3
"""自测：1 个正例 + 2 个负例，全部真实调用 scripts/library.py，不做 mock。

  python3 examples/selftest.py

夹具为**合成**文献库（按契约字段现场构造），不来自官方案例：
  src/notes/a.txt（含 Title/Author/Year/DOI）、src/notes/b.md（与 a.txt 字节相同）、
  src/notes/c.txt（另一份记录）。plan.json 由本脚本按 SKILL.md 第 4 节格式写出。

负例：
  N1 plan 指向不存在的源文件 -> validate-plan 退出 1，errors[0].code=source_missing
  N2 同一坏 plan 走 apply 严格模式 -> 退出 1，提示 plan validation failed，且不写任何文件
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
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "library.py")
OUT = os.path.join(HERE, "_out")
POSITIVE_OUT = os.path.join(OUT, "positive")

CONTRACT = {"files": "array", "tree": "object", "duplicates": "array", "versions": "array",
            "relations": "object", "skipped": "array", "status": "string"}

ASSERTIONS = []


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": str(evidence)[:400]})
    return bool(ok)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run(args, cwd=None):
    proc = subprocess.run([sys.executable, ENTRY] + args, capture_output=True, text=True, cwd=cwd)
    body = proc.stdout.strip()
    payload = None
    for candidate in (body, body.splitlines()[-1] if body else ""):
        if not candidate:
            continue
        try:
            payload = json.loads(candidate)
            break
        except ValueError:
            continue
    return proc, payload


def build_fixture(tmp):
    src = os.path.join(tmp, "src")
    os.makedirs(os.path.join(src, "notes"))
    with open(os.path.join(src, "notes", "a.txt"), "w", encoding="utf-8") as fh:
        fh.write("Title: Alpha study\nAuthor: Li\nYear: 2020\nDOI: 10.1234/abc.2020.001\n")
    shutil.copyfile(os.path.join(src, "notes", "a.txt"), os.path.join(src, "notes", "b.md"))
    with open(os.path.join(src, "notes", "c.txt"), "w", encoding="utf-8") as fh:
        fh.write("Title: Beta work\nAuthor: Wang\nYear: 2021\n\nXRD peak at 32 degrees.\n")
    case = {"case_id": "synthetic-666fefb0", "task": "organize a small literature library",
            "materials": src, "output_contract": CONTRACT}
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=1)

    plan = {"files": [
        {"source": "notes/a.txt", "target": "Notes/2020/alpha.txt",
         "metadata": {"title": "Alpha study", "authors": ["Li"], "year": 2020,
                      "doi": "10.1234/abc.2020.001"},
         "tags": ["notes"], "evidence": ["notes/a.txt:line 1"],
         "reason": "title/author/year/DOI are literal in line 1-4"},
        {"source": "notes/b.md", "target": "Notes/2020/alpha.md",
         "metadata": {"title": "Alpha study", "authors": ["Li"], "year": 2020},
         "tags": ["notes"], "evidence": ["notes/b.md:line 1"],
         "reason": "byte-identical second copy kept, not deleted"},
        {"source": "notes/c.txt", "target": "Notes/2021/beta.txt",
         "metadata": {"title": "Beta work", "authors": ["Wang"], "year": 2021},
         "tags": ["xrd"], "evidence": ["notes/c.txt:line 1"],
         "reason": "title/author/year are literal in line 1-3"},
    ]}
    plan_path = os.path.join(tmp, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)

    bad = {"files": [{"source": "notes/ghost.txt", "target": "Notes/2020/ghost.txt",
                      "metadata": {"title": "ghost"}, "tags": [],
                      "evidence": ["notes/ghost.txt:line 1"], "reason": "planned without a real file"}]}
    bad_path = os.path.join(tmp, "plan_bad.json")
    with open(bad_path, "w", encoding="utf-8") as fh:
        json.dump(bad, fh, ensure_ascii=False, indent=1)
    return {"src": src, "case": case_path, "plan": plan_path, "plan_bad": bad_path}


def positive(tmp, fx):
    out_dir = os.path.join(POSITIVE_OUT, "library")
    if os.path.isdir(POSITIVE_OUT):
        shutil.rmtree(POSITIVE_OUT)
    os.makedirs(out_dir)
    inv = os.path.join(tmp, "work", "inventory.json")
    procs = []

    p, payload = run(["inventory", "--source", fx["src"], "--out", inv])
    procs.append(p)
    check("inventory_ok", p.returncode == 0 and payload and payload.get("status") == "ok",
          "library.py inventory exit=%d status=%s" % (p.returncode, (payload or {}).get("status")))
    entries = (payload or {}).get("summary", {}).get("counts_by_type", {})
    check("inventory_counts_files", entries.get("file") == 3, "counts_by_type=%s" % entries)

    p, payload = run(["validate-plan", "--source", fx["src"], "--out", out_dir, "--plan", fx["plan"]])
    procs.append(p)
    check("validate_plan_clean", p.returncode == 0 and payload and payload.get("ok") is True,
          "exit=%d errors=%s" % (p.returncode, (payload or {}).get("errors")))

    p, payload = run(["apply", "--source", fx["src"], "--out", out_dir, "--plan", fx["plan"]])
    procs.append(p)
    check("apply_ok", p.returncode == 0, "exit=%d stderr=%s" % (p.returncode, p.stderr.strip()[:160]))
    index = json.load(open(os.path.join(out_dir, "index.json"), encoding="utf-8")) if \
        os.path.exists(os.path.join(out_dir, "index.json")) else {}
    check("index_has_three_files", len(index.get("files") or []) == 3,
          "index.json files=%d" % len(index.get("files") or []))
    check("index_coverage_complete",
          (index.get("coverage") or {}).get("unplanned") == 0,
          "index.json coverage=%s" % (index.get("coverage") or {}).get("unplanned"))

    check("copied_files_hash_match",
          all(os.path.exists(os.path.join(out_dir, f["target"])) and
              sha256(os.path.join(out_dir, f["target"])) == f["sha256"]
              for f in index.get("files") or []),
          "index.json files[].sha256 vs 磁盘重算")

    p, payload = run(["dupes", "--out", out_dir])
    procs.append(p)
    rel = json.load(open(os.path.join(out_dir, "relations.json"), encoding="utf-8")) if \
        os.path.exists(os.path.join(out_dir, "relations.json")) else {}
    byte_groups = [r for r in rel.get("relations") or [] if r.get("type") == "byte_identical"]
    check("dupes_finds_byte_identical", len(byte_groups) == 1,
          "relations.json byte_identical=%d" % len(byte_groups))
    check("dupes_group_has_two_members",
          bool(byte_groups) and len(byte_groups[0].get("members") or []) == 2,
          "relations.json members=%d" % (len(byte_groups[0].get("members") or []) if byte_groups else 0))
    check("dupes_never_deletes",
          all(os.path.exists(os.path.join(out_dir, m["target"]))
              for r in byte_groups for m in r.get("members") or []),
          "relations.json members 两份都还在磁盘上")

    queries = os.path.join(tmp, "queries.txt")
    with open(queries, "w", encoding="utf-8") as fh:
        fh.write("Alpha\n")
    p, payload = run(["search", "--out", out_dir, "--queries-file", queries])
    procs.append(p)
    check("search_answers_one_query", payload and payload.get("answered") == 1,
          "queries.json answered=%s" % (payload or {}).get("answered"))

    result_path = os.path.join(POSITIVE_OUT, "result.json")
    p, payload = run(["report", "--out", out_dir, "--case", fx["case"], "--result", result_path])
    procs.append(p)
    result = json.load(open(result_path, encoding="utf-8")) if os.path.exists(result_path) else None
    check("report_writes_result", result is not None, result_path)
    if result:
        check("report_status_ok", result.get("status") == "ok",
              "result.json status=%s field_notes=%s" % (result.get("status"), result.get("field_notes")))
        missing = [k for k in ("case_id", "files", "tree", "duplicates", "relations", "skipped", "status")
                   if k not in result]
        check("report_contract_fields_present", not missing, "result.json 缺字段=%s" % (missing or "无"))
        check("report_case_id", result.get("case_id") == "synthetic-666fefb0",
              "result.json case_id=%r" % result.get("case_id"))
        check("report_files_type", isinstance(result.get("files"), list) and len(result["files"]) == 3,
              "result.json files 类型=%s 条数=%s"
              % (type(result.get("files")).__name__, len(result.get("files") or [])))

    p, payload = run(["check", "--out", out_dir, "--case", fx["case"],
                      "--result", result_path, "--require-relations"])
    procs.append(p)
    check("check_exit_zero", p.returncode == 0 and payload and payload.get("ok") is True,
          "check exit=%d problems=%s" % (p.returncode, (payload or {}).get("problems")))
    return procs


def negative_validate(tmp, fx):
    out_dir = os.path.join(OUT, "negative_plan_source_missing", "library")
    if os.path.isdir(os.path.dirname(out_dir)):
        shutil.rmtree(os.path.dirname(out_dir))
    os.makedirs(out_dir)
    p, payload = run(["validate-plan", "--source", fx["src"], "--out", out_dir, "--plan", fx["plan_bad"]])
    codes = [e.get("code") for e in (payload or {}).get("errors") or []]
    check("neg1_rejected", p.returncode != 0, "exit=%d" % p.returncode)
    check("neg1_reject_code", codes == ["source_missing"], "validate-plan errors[].code=%s" % codes)
    written = [n for n in os.listdir(out_dir) if n != "inventory.json"]
    check("neg1_nothing_written", not written, "library 目录内容=%s" % written)
    return p


def negative_apply(tmp, fx):
    out_dir = os.path.join(OUT, "negative_apply_refused", "library")
    if os.path.isdir(os.path.dirname(out_dir)):
        shutil.rmtree(os.path.dirname(out_dir))
    os.makedirs(out_dir)
    p, payload = run(["apply", "--source", fx["src"], "--out", out_dir, "--plan", fx["plan_bad"]])
    text = (p.stderr + p.stdout).lower()
    code = "plan_validation_failed" if "plan validation failed" in text else "not_rejected"
    check("neg2_rejected", p.returncode != 0, "exit=%d" % p.returncode)
    check("neg2_reject_code", code == "plan_validation_failed",
          "apply 输出含 plan validation failed=%s" % (code == "plan_validation_failed"))
    check("neg2_no_copy", not [n for n in os.listdir(out_dir) if n != "inventory.json"],
          "library 目录内容=%s" % os.listdir(out_dir))
    return p


def write_evidence(procs, result_dir, started):
    os.makedirs(result_dir, exist_ok=True)
    lines = ["# selftest run log", "started_at: %s" % started,
             "finished_at: %s" % datetime.now().isoformat(timespec="seconds")]
    for i, p in enumerate(procs, 1):
        lines += ["", "## step %d exit=%d" % (i, p.returncode),
                  "stdout:", p.stdout.strip()[-1500:] or "(empty)",
                  "stderr:", p.stderr.strip()[-800:] or "(empty)"]
    with open(os.path.join(result_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    events = [{"ts": started, "event": "selftest_start", "detail": "synthetic library"},
              {"ts": datetime.now().isoformat(timespec="seconds"), "event": "assertions",
               "detail": {"total": len(ASSERTIONS),
                          "failed": sum(1 for a in ASSERTIONS if not a["pass"])}}]
    with open(os.path.join(result_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")

    snap = []
    for rel in ("result.json", "library/index.json", "library/relations.json",
                "library/queries.json", "library/skipped.json", "library/tree.json"):
        p = os.path.join(result_dir, rel)
        if os.path.isfile(p):
            snap.append("%s  %s" % (sha256(p), rel))
    with open(os.path.join(result_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(snap)) + "\n")


def main():
    started = datetime.now().isoformat(timespec="seconds")
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="selftest-666fefb0-") as tmp:
        fx = build_fixture(tmp)
        print("=== 正例 · 合成文献库（3 文件，含字节重复） ===")
        procs = positive(tmp, fx)
        for p in procs:
            print(p.stdout.strip()[:600] or "(stdout 为空)")
        write_evidence(procs, POSITIVE_OUT, started)

        print("\n=== 负例 N1 · plan 指向不存在的源文件 ===")
        p1 = negative_validate(tmp, fx)
        print(p1.stdout.strip()[:600])

        print("\n=== 负例 N2 · 坏 plan 走 apply 严格模式 ===")
        p2 = negative_apply(tmp, fx)
        print((p2.stderr or p2.stdout).strip()[:400])

    failed = [a for a in ASSERTIONS if not a["pass"]]
    for a in ASSERTIONS:
        print(("PASS  " if a["pass"] else "FAIL  ") + a["name"] + "  " + a["evidence"])
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
