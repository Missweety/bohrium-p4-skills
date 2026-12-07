#!/usr/bin/env python3
"""selftest - 真实调用 scripts/quality_appraise.py：1 正例 + 2 负例。

正例用 examples/fixture/ 的**合成**逐域评级表（含原文定位与一条显式 override）；
负例分别制造"目录内无评级表"与"显式 --rows 文件不存在"。
正例输出目录另写 run.log / journal.jsonl / result_snapshot.sha。
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "quality_appraise.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")

ASSERTIONS = []


def rel(path):
    absolute = os.path.abspath(path)
    return os.path.relpath(absolute, ROOT) if absolute.startswith(ROOT) else absolute


def scrub(text):
    return str(text).replace(ROOT, "<pkg>")


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": scrub(evidence)})
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + scrub(evidence))
    return bool(ok)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def run(out_dir, inp=FIXTURE, rows=None, overrides=None, case=None):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [sys.executable, ENTRY, "--input", rel(inp),
           "--case", rel(case or os.path.join(FIXTURE, "case.json")), "--out", rel(out_dir)]
    if rows:
        cmd += ["--rows", rel(rows)]
    if overrides:
        cmd += ["--overrides", rel(overrides)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT)


def write_evidence(out_dir, proc, result):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/quality_appraise.py --input examples/fixture "
                 "--overrides examples/fixture/overrides.csv --out <out>\n")
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "tool": "quality_appraise.py"},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "overall", "value": (result or {}).get("overall")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("result.json", "appraisal.csv", "appraisal.json", "issues.csv", "report.md"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        with open(p, "rb") as fh:
            digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(out_dir, overrides=os.path.join(FIXTURE, "overrides.csv"))
    result = load(os.path.join(out_dir, "result.json"))
    check("正例退出码为 0", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("result.json 存在", result is not None, "positive/result.json")
    if result is None:
        return
    check("status=ok", result.get("status") == "ok", "status=%r" % result.get("status"))
    check("case_id 原样保留", result.get("case_id") == "synthetic-bace1c46-appraisal",
          "case_id=%r" % result.get("case_id"))
    check("识别出 2 项研究与 11 条评级行",
          len(result.get("appraisal") or []) == 2
          and (result.get("evidence") or {}).get("inputs", {}).get("row_count") == 11,
          "appraisal 长度=%d, row_count=%r"
          % (len(result.get("appraisal") or []),
             (result.get("evidence") or {}).get("inputs", {}).get("row_count")))
    check("issues.csv 无错误/警告",
          result.get("issues") == [] and len(read_csv(os.path.join(out_dir, "issues.csv"))) == 0,
          "issues=%r" % (result.get("issues"),))

    overall = result.get("overall") or {}
    check("S1 采用显式 override 且保留理由与来源",
          (overall.get("S1") or {}).get("overall_source") == "override"
          and bool((overall.get("S1") or {}).get("overall_reason")),
          "S1.overall=%s, source=%r"
          % ((overall.get("S1") or {}).get("overall"),
             (overall.get("S1") or {}).get("overall_source")))
    check("S2 由最差域推出 some_concerns",
          (overall.get("S2") or {}).get("overall") == "some_concerns"
          and (overall.get("S2") or {}).get("overall_source") == "worst_domain"
          and (overall.get("S2") or {}).get("worst_domains") == ["missing_data"],
          "S2.overall=%s, worst_domains=%s"
          % ((overall.get("S2") or {}).get("overall"),
             (overall.get("S2") or {}).get("worst_domains")))

    for study in result.get("appraisal") or []:
        sid = study.get("study_id")
        check("%s 设计识别有效且适用域与设计匹配" % sid,
              study.get("design_valid") is True
              and set(study.get("applicable_domains") or [])
              == set((result.get("evidence") or {}).get("vocabulary", {})
                     .get("design_domains", {}).get(study.get("design"), [])),
              "%s design=%r applicable=%d" % (sid, study.get("design"),
                                              len(study.get("applicable_domains") or [])))
        check("%s 无缺失域且计数与行数一致" % sid,
              study.get("missing_domains") == []
              and sum((study.get("counts") or {}).values()) == len(study.get("domains") or []),
              "%s missing=%s counts=%s"
              % (sid, study.get("missing_domains"), study.get("counts")))
        check("%s 每条 rating 都通过取值与引文核验" % sid,
              all(d.get("judgement_valid") is True and d.get("evidence_ok") is True
                  for d in study.get("domains") or []),
              "%s 非法/证据不足的 rating 数=%d"
              % (sid, sum(1 for d in study.get("domains") or []
                          if not (d.get("judgement_valid") is True
                                  and d.get("evidence_ok") is True))))

    rows = read_csv(os.path.join(out_dir, "appraisal.csv"))
    check("appraisal.csv 覆盖全部 11 行且标记 included_in_summary",
          len(rows) == 11 and all(r.get("included_in_summary") == "True" for r in rows),
          "appraisal.csv 行数=%d" % len(rows))
    check("appraisal.csv 保留原文与定位符",
          all(r.get("quote") and r.get("evidence_locator") for r in rows),
          "缺 quote/locator 的行数=%d"
          % sum(1 for r in rows if not (r.get("quote") and r.get("evidence_locator"))))

    mapping = result.get("contract_mapping") or {}
    check("契约字段全部有值（无 unresolved）",
          mapping.get("unresolved_fields") == []
          and all(result.get(k) is not None for k in
                  ("case_id", "status", "appraisal", "overall", "issues",
                   "uncertainty", "limits", "changes")),
          "unresolved=%s" % mapping.get("unresolved_fields"))
    check("记录 override 输入来源",
          (result.get("evidence") or {}).get("inputs", {}).get("override_file") == "overrides.csv",
          "evidence.inputs=%s" % (result.get("evidence") or {}).get("inputs"))
    md = os.path.join(out_dir, "report.md")
    body = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("report.md 含各域判断与人工复核入口",
          all(k in body for k in ("各域判断", "域计数", "人工复核入口")),
          "report.md 段落关键字")

    out2 = os.path.join(OUT, "positive_repeat")
    shutil.rmtree(out2, ignore_errors=True)
    run(out2, overrides=os.path.join(FIXTURE, "overrides.csv"))
    r2 = load(os.path.join(out2, "result.json"), {})
    check("同输入重跑 overall 一致", r2.get("overall") == result.get("overall"),
          "两次 overall 是否相同")

    write_evidence(out_dir, proc, result)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def negative_no_table():
    out_dir = os.path.join(OUT, "negative_input_empty")
    empty = os.path.join(OUT, "negative_input_empty_src")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(empty, ignore_errors=True)
    os.makedirs(empty)
    case = os.path.join(empty, "case.json")
    shutil.copyfile(os.path.join(FIXTURE, "case.json"), case)
    proc = run(out_dir, inp=empty, case=case)
    result = load(os.path.join(out_dir, "result.json"), {})
    check("负例 no_table 被拒绝", proc.returncode != 0 and result.get("status") == "blocked",
          "exit=%d status=%r" % (proc.returncode, result.get("status")))
    check("负例 no_table 拒绝码=appraisal_rows_missing",
          "no .csv/.tsv/.json/.jsonl appraisal file found" in (result.get("limits") or [""])[0],
          "limits=%s" % (result.get("limits") or [])[:1])
    check("负例 no_table 不给出总体等级",
          not (result.get("overall") or {}),
          "overall=%r" % (result.get("overall"),))


def negative_rows_missing():
    out_dir = os.path.join(OUT, "negative_rows_missing")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(out_dir, rows=os.path.join(OUT, "no_such_rows.csv"))
    check("负例 rows_missing 被拒绝（非 0 退出）", proc.returncode != 0,
          "exit=%d" % proc.returncode)
    check("负例 rows_missing 拒绝码=explicit_file_missing",
          "No such file or directory" in (proc.stderr or "")
          and "error:" in (proc.stderr or ""),
          "stderr=%r" % (proc.stderr or "").strip()[:80])
    result = load(os.path.join(out_dir, "result.json"), {})
    check("负例 rows_missing 只落 blocked 结果、不产出评级表",
          result.get("status") == "blocked" and not (result.get("appraisal") or [])
          and not os.path.exists(os.path.join(out_dir, "appraisal.csv")),
          "status=%r appraisal=%r" % (result.get("status"), result.get("appraisal")))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    negative_no_table()
    negative_rows_missing()

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
