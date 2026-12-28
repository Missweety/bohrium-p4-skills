#!/usr/bin/env python3
"""selftest - 真实调用 scripts/coverage_audit.py：1 正例 + 2 负例。

正例用 examples/fixture/ 的**合成**参考集与命中集，跑出"覆盖率 0.6667、status=partial、
exit=2"（有 1 条真实遗漏，故不是 ok）；负例分别制造"输入目录无表格"与"显式 hits 文件不存在"。
正例输出目录另写 run.log / journal.jsonl / result_snapshot.sha。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "coverage_audit.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")

ASSERTIONS = []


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


def rel(path):
    """包内路径传相对值，避免产物里出现本机绝对路径。"""
    absolute = os.path.abspath(path)
    return os.path.relpath(absolute, ROOT) if absolute.startswith(ROOT) else absolute


def run(out_dir, hits=None, classify=None, supplements=None, inp=FIXTURE, case=None):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [sys.executable, ENTRY, "--input", rel(inp),
           "--case", rel(case or os.path.join(FIXTURE, "case.json")), "--out", rel(out_dir)]
    if hits:
        cmd += ["--hits", rel(hits)]
    if classify:
        cmd += ["--classify", rel(classify)]
    if supplements:
        cmd += ["--supplements", rel(supplements)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT)


def read_csv(path):
    import csv
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_evidence(out_dir, proc, result):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/coverage_audit.py --input examples/fixture "
                 "--hits examples/fixture/hits.csv --classify examples/fixture/classify.csv "
                 "--supplements examples/fixture/supplements.csv --out <out>\n")
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "tool": "coverage_audit.py"},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "coverage", "value": (result or {}).get("coverage")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("result.json", "coverage.csv", "misses.csv", "report.md", "audit.json"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        with open(p, "rb") as fh:
            digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(out_dir, hits=os.path.join(FIXTURE, "hits.csv"),
               classify=os.path.join(FIXTURE, "classify.csv"),
               supplements=os.path.join(FIXTURE, "supplements.csv"))
    result = load(os.path.join(out_dir, "result.json"))
    check("正例退出码为 2（partial，有 1 条遗漏）", proc.returncode == 2,
          "exit=%d" % proc.returncode)
    check("result.json 存在", result is not None, "positive/result.json")
    if result is None:
        return
    check("status=partial", result.get("status") == "partial",
          "result.json:status=%r" % result.get("status"))
    check("case_id 原样保留", result.get("case_id") == "synthetic-0467f5db-coverage",
          "case_id=%r" % result.get("case_id"))

    cov = result.get("coverage") or {}
    check("分母剔除不可用记录后为 3", cov.get("denominator") == 3,
          "coverage.denominator=%r" % cov.get("denominator"))
    check("命中 2 / 遗漏 1 / 不可用 1",
          cov.get("hits") == 2 and cov.get("misses") == 1 and cov.get("unavailable") == 1,
          "coverage hits=%r misses=%r unavailable=%r"
          % (cov.get("hits"), cov.get("misses"), cov.get("unavailable")))
    check("覆盖率 0.6667 且标记可计算",
          cov.get("coverage_rate") == 0.6667 and cov.get("computable") is True,
          "coverage_rate=%r computable=%r" % (cov.get("coverage_rate"), cov.get("computable")))
    check("不确定项不计入命中", cov.get("uncertain") == 0
          and cov.get("uncertain_not_counted_as_hit") is True,
          "uncertain=%r, uncertain_not_counted_as_hit=%r"
          % (cov.get("uncertain"), cov.get("uncertain_not_counted_as_hit")))

    cov_rows = read_csv(os.path.join(out_dir, "coverage.csv"))
    check("coverage.csv 只含 3 条可用记录（不可用记录不入表）",
          len(cov_rows) == 3 and all(r["ref_id"] != "REF-004" for r in cov_rows),
          "coverage.csv 行数=%d" % len(cov_rows))
    check("coverage.csv 状态与 result.matches 一致",
          [r["status"] for r in cov_rows] == [m["status"] for m in result.get("matches") or []],
          "coverage.csv statuses=%s" % [r["status"] for r in cov_rows])

    miss_rows = read_csv(os.path.join(out_dir, "misses.csv"))
    check("misses.csv 只登记 1 条且归因来自 classify 输入",
          len(miss_rows) == 1 and miss_rows[0]["ref_id"] == "REF-003"
          and miss_rows[0]["miss_category"] == "query_mismatch"
          and miss_rows[0]["category_source"] == "classify_input",
          "misses.csv=%s" % [(m["ref_id"], m["miss_category"], m["category_source"])
                             for m in miss_rows])

    supp = result.get("supplemental_search") or {}
    check("补检轮次被执行且非模板",
          supp.get("executed_rounds") == 1 and supp.get("template_only") is False,
          "executed_rounds=%r template_only=%r"
          % (supp.get("executed_rounds"), supp.get("template_only")))
    check("补检明确补回 REF-003 且残余遗漏为空",
          supp.get("residual_misses") == []
          and any(r.get("recovers_ref_ids") == ["REF-003"] for r in supp.get("rounds") or []),
          "residual_misses=%r" % supp.get("residual_misses"))
    check("未执行补检时不得声称遗漏下降（本次已执行，措辞含新增命中）",
          "1" in (supp.get("marginal_benefit") or ""),
          "marginal_benefit=%r" % (supp.get("marginal_benefit") or "")[:60])

    mapping = result.get("contract_mapping") or {}
    check("未取证契约字段留空且列入 unresolved",
          set(mapping.get("unresolved_fields") or []) == {"answer", "supplements"}
          and result.get("answer") is None and result.get("supplements") is None,
          "unresolved=%s" % mapping.get("unresolved_fields"))
    check("保留输入扫描告警（多份疑似命中文件）",
          any("multiple hit-like files" in lim for lim in result.get("limits") or []),
          "limits=%s" % result.get("limits"))

    audit = load(os.path.join(out_dir, "audit.json"))
    check("audit.json 记录输入来源与计数",
          bool(audit) and (audit.get("inputs") or {}).get("hit_file") == "hits.csv"
          and (audit.get("inputs") or {}).get("hit_count") == 2,
          "audit.inputs=%s"
          % {k: (audit.get("inputs") or {}).get(k)
             for k in ("reference_file", "hit_file", "reference_rows", "hit_count")})
    md = os.path.join(out_dir, "report.md")
    body = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("report.md 含覆盖率与遗漏段落",
          "覆盖率" in body and "遗漏" in body, "report.md 关键字")

    # 幂等
    out2 = os.path.join(OUT, "positive_repeat")
    shutil.rmtree(out2, ignore_errors=True)
    run(out2, hits=os.path.join(FIXTURE, "hits.csv"),
        classify=os.path.join(FIXTURE, "classify.csv"),
        supplements=os.path.join(FIXTURE, "supplements.csv"))
    r2 = load(os.path.join(out2, "result.json"), {})
    check("同输入重跑覆盖率一致",
          (r2.get("coverage") or {}).get("coverage_rate") == cov.get("coverage_rate"),
          "两次 coverage_rate=%r vs %r"
          % (cov.get("coverage_rate"), (r2.get("coverage") or {}).get("coverage_rate")))

    write_evidence(out_dir, proc, result)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def negative_empty_input():
    out_dir = os.path.join(OUT, "negative_input_empty")
    empty = os.path.join(OUT, "negative_input_empty_src")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(empty, ignore_errors=True)
    os.makedirs(empty)
    case = os.path.join(empty, "case.json")
    shutil.copyfile(os.path.join(FIXTURE, "case.json"), case)
    proc = run(out_dir, inp=empty, case=case)
    result = load(os.path.join(out_dir, "result.json"), {})
    check("负例 input_empty 被拒绝", proc.returncode != 0 and result.get("status") == "blocked",
          "exit=%d status=%r" % (proc.returncode, result.get("status")))
    check("负例 input_empty 拒绝码=input_empty",
          "no .csv/.tsv/.json/.jsonl files found" in (result.get("summary") or ""),
          "summary=%r" % (result.get("summary") or "")[:80])
    check("负例 input_empty 不产出覆盖率数字",
          (result.get("coverage") or {}).get("coverage_rate") is None,
          "coverage_rate=%r" % (result.get("coverage") or {}).get("coverage_rate"))


def negative_hits_missing():
    out_dir = os.path.join(OUT, "negative_hits_missing")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(out_dir, hits=os.path.join(OUT, "no_such_hits.csv"))
    check("负例 hits_missing 被拒绝（非 0 退出）", proc.returncode != 0,
          "exit=%d" % proc.returncode)
    result = load(os.path.join(out_dir, "result.json"), {})
    check("负例 hits_missing 拒绝码=explicit_file_missing",
          "explicit_file_missing" in (result.get("reason") or "")
          and "Traceback" not in (proc.stderr or ""),
          "reason=%r" % result.get("reason"))
    check("负例 hits_missing 产出结构化 blocked 结果",
          result.get("status") == "blocked" and result.get("coverage_rate") is None,
          "status=%r coverage_rate=%r" % (result.get("status"), result.get("coverage_rate")))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    negative_empty_input()
    negative_hits_missing()

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
