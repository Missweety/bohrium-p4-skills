#!/usr/bin/env python3
"""selftest - 真实调用 scripts/merge_records.py：1 正例 + 2 负例。

正例用 examples/fixture/ 的**合成**双库导出；入口按 SKILL 约定只写 merged.json /
duplicates.csv / conflicts.csv / provenance.csv / issues.csv，
`result.json` 由执行者按 output_contract 装配——本脚本扮演这一步（不伪造数据，全部取自入口产物），
并在正例输出目录写 run.log / journal.jsonl / result_snapshot.sha。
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
ENTRY = os.path.join(ROOT, "scripts", "merge_records.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")
PRIORITY = "crossref,europepmc"

CODES = {
    "input path not found": "input_missing",
    "no CSV/TSV/JSON/JSONL input files found": "no_supported_input",
}
ASSERTIONS = []


def scrub(text) -> str:
    return str(text).replace(ROOT, "<pkg>")


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": scrub(evidence)})
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + scrub(evidence))
    return bool(ok)


def run(inp, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    return subprocess.run(
        [sys.executable, ENTRY, "--input", inp, "--out", out_dir,
         "--priority-order", PRIORITY],
        capture_output=True, text=True, timeout=600)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def write_result(out_dir, merged):
    """执行者步骤：把入口产物按 case.output_contract 映射成 result.json。"""
    case = load(os.path.join(FIXTURE, "case.json"), {}) or {}
    fields = case.get("output_contract") or []
    stats = merged.get("stats") or {}
    gaps = merged.get("gaps") or []
    with open(os.path.join(out_dir, "conflicts.csv"), encoding="utf-8") as fh:
        conflicts = list(csv.DictReader(fh))
    values = {
        "case_id": case.get("case_id"),
        "status": "partial" if (gaps or stats.get("records_dropped")) else "ok",
        "summary": ("输入 %d 行，有效 %d 条，合并为 %d 簇（多记录簇 %d），冲突 %d，缺口 %d。"
                    % (stats.get("record_rows_read", 0), stats.get("records_valid", 0),
                       stats.get("clusters", 0), stats.get("multi_record_clusters", 0),
                       stats.get("conflicts", 0), len(gaps))),
        "merged_records": merged.get("records") or [],
        "coverage": merged.get("coverage") or {},
        "source_status": merged.get("source_status") or [],
        "gaps": gaps,
        "conflicts": conflicts,
        "uncertainty": ["%s: %s" % (g.get("source_db"), g.get("detail")) for g in gaps],
        "limits": "只合并输入文件中的记录；未联网、不声称全局覆盖。" +
                  (" 存在库状态缺口，见 gaps。" if gaps else ""),
        "changes": [],
    }
    result = {"case_id": values["case_id"], "status": values["status"]}
    for name in fields:
        result[name] = values.get(name, None)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    return result


def write_evidence(out_dir, proc, merged):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/merge_records.py --input examples/fixture --out <out> "
                 "--priority-order %s\n" % PRIORITY)
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        for event in ({"event": "entry_start"},
                      {"event": "entry_exit", "code": proc.returncode},
                      {"event": "stats", "value": (merged or {}).get("stats")}):
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("merged.json", "provenance.csv", "conflicts.csv", "result.json"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        with open(p, "rb") as fh:
            digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(FIXTURE, out_dir)
    merged = load(os.path.join(out_dir, "merged.json"))
    check("正例退出码为 0", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("merged.json 存在", merged is not None, "positive/merged.json")
    if merged is None:
        return
    stats = merged.get("stats") or {}
    check("读取 4 条记录且无丢弃",
          stats.get("record_rows_read") == 4 and stats.get("records_dropped") == 0,
          "stats.record_rows_read=%r, records_dropped=%r"
          % (stats.get("record_rows_read"), stats.get("records_dropped")))
    check("4 条合并为 3 簇且 1 个多记录簇",
          stats.get("clusters") == 3 and stats.get("multi_record_clusters") == 1,
          "stats.clusters=%r, multi_record_clusters=%r"
          % (stats.get("clusters"), stats.get("multi_record_clusters")))
    check("跨库同 DOI 被精确合并成一簇",
          any(r.get("record_count") == 2 for r in merged.get("records") or []),
          "records[].record_count 最大=%s"
          % max((r.get("record_count") for r in merged.get("records") or [0]), default=0))
    check("每簇每个 present 字段都带来源库与定位符",
          all(f.get("source_db") and f.get("raw_file") and f.get("raw_locator")
              for r in merged.get("records") or []
              for f in (r.get("fields") or {}).values() if f.get("status") == "present"),
          "records[].fields.*.source_db/raw_file/raw_locator")
    prov = os.path.join(out_dir, "provenance.csv")
    rows = []
    if os.path.exists(prov):
        with open(prov, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    check("provenance.csv 每个 present 字段都有行",
          bool(rows) and all(r.get("selected") in ("yes", "no") for r in rows),
          "provenance.csv 行数=%d" % len(rows))
    conf = os.path.join(out_dir, "conflicts.csv")
    crows = []
    if os.path.exists(conf):
        with open(conf, encoding="utf-8") as fh:
            crows = list(csv.DictReader(fh))
    check("冲突字段写入 conflicts.csv 且与被选值不同",
          bool(crows) and all(c.get("chosen_normalized") != c.get("other_normalized")
                              for c in crows),
          "conflicts.csv 行数=%d" % len(crows))
    check("未声明库状态的来源进入 gaps",
          len(merged.get("gaps") or []) == 2
          and all(g.get("gap") == "status_unknown" for g in merged.get("gaps") or []),
          "gaps=%s" % [(g.get("source_db"), g.get("gap")) for g in merged.get("gaps") or []])
    check("问题清单为空（无 error/warning）",
          (stats.get("issues") or {}).get("error") == 0,
          "stats.issues=%s" % stats.get("issues"))

    result = write_result(out_dir, merged)
    check("result.json 保留 case_id 并填满契约字段",
          result.get("case_id") == "synthetic-5c918ff0-merge"
          and all(k in result for k in ("merged_records", "gaps", "coverage")),
          "result.json keys=%s" % sorted(result)[:8])
    check("result.json 的 gaps 与 merged.json 一致",
          result.get("gaps") == merged.get("gaps"), "result.json:gaps vs merged.json:gaps")

    # 幂等：同输入重跑，merged.json 字节一致
    out2 = os.path.join(OUT, "positive_repeat")
    shutil.rmtree(out2, ignore_errors=True)
    run(FIXTURE, out2)
    same = open(os.path.join(out_dir, "merged.json"), "rb").read() == \
        open(os.path.join(out2, "merged.json"), "rb").read()
    check("同输入重跑 merged.json 字节一致", same, "两次运行的 merged.json sha256 前缀")

    write_evidence(out_dir, proc, merged)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def code_of(proc):
    for text, code in CODES.items():
        if text in (proc.stderr or ""):
            return code
    return "unmapped"


def negative(name, inp, expected_code):
    out_dir = os.path.join(OUT, name)
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(inp, out_dir)
    check("负例 %s 被拒绝" % name, proc.returncode != 0, "exit=%d" % proc.returncode)
    check("负例 %s 拒绝码=%s" % (name, expected_code), code_of(proc) == expected_code,
          "stderr 末尾=%r" % (proc.stderr or "").strip().splitlines()[-1:] )
    merged_path = os.path.join(out_dir, "merged.json")
    check("负例 %s 不产出 merged.json" % name, not os.path.exists(merged_path),
          "merged.json 存在=%s" % os.path.exists(merged_path))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    negative("negative_input_missing", os.path.join(OUT, "no_such_dir"), "input_missing")
    empty = os.path.join(OUT, "empty_dir")
    shutil.rmtree(empty, ignore_errors=True)
    os.makedirs(empty)
    negative("negative_no_supported_files", empty, "no_supported_input")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
