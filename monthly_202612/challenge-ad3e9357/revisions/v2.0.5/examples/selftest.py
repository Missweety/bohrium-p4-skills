#!/usr/bin/env python3
"""selftest - 真实调用 scripts/patent_normalize.py：1 正例 + 2 负例。

正例用 examples/fixture/ 的**合成**记录（同号重复、优先权扩展族、缺族、缺状态各一条）；
入口只产出 normalized.csv / families.json / issues.csv，`result.json` 由执行者按
`output_contract` 装配——本脚本扮演这一步，数据全部取自入口产物。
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
ENTRY = os.path.join(ROOT, "scripts", "patent_normalize.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")
AS_OF = "2026-03-01"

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


def run(inp, out_dir, as_of=AS_OF):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [sys.executable, ENTRY, "--input", rel(inp), "--out", rel(out_dir)]
    if as_of:
        cmd += ["--as-of", as_of]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT)


def write_result(out_dir, families, rows):
    case = load(os.path.join(FIXTURE, "case.json"), {}) or {}
    counts = families.get("counts") or {}
    codes = {}
    for issue in families.get("issues") or []:
        codes[issue["code"]] = codes.get(issue["code"], 0) + 1
    sources = {}
    for r in rows:
        key = r.get("container_file") or r.get("source_file")
        sources.setdefault(key, {"file": key, "source_class": r.get("source_class"),
                                 "records": 0})
        sources[key]["records"] += 1
    values = {
        "case_id": case.get("case_id"),
        "run_status": "partial" if families.get("status") in ("issues", "empty") else "ok",
        "families": families.get("families") or [],
        "counts": counts,
        "issues": families.get("issues") or [],
        "sources": list(sources.values()),
        "uncertainty": ["%s ×%d" % (k, v) for k, v in sorted(codes.items())],
        "limits": ("法律状态未对照官方登记页（source_class=unknown），仅供人工复核；"
                   "入口状态=%s。" % families.get("status")),
        "change_log": [],
    }
    result = {"case_id": values["case_id"]}
    for name in case.get("output_contract") or []:
        result[name] = values.get(name)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    return result


def write_evidence(out_dir, proc, families):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/patent_normalize.py --input examples/fixture "
                 "--out <out> --as-of %s\n" % AS_OF)
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "tool": "patent_normalize.py"},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "counts", "value": (families or {}).get("counts")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("normalized.csv", "families.json", "issues.csv", "result.json"):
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
    families = load(os.path.join(out_dir, "families.json"))
    check("正例退出码为 2（status=issues，有告警）", proc.returncode == 2,
          "exit=%d" % proc.returncode)
    check("families.json 存在", families is not None, "positive/families.json")
    if families is None:
        return
    check("status=issues", families.get("status") == "issues",
          "status=%r" % families.get("status"))
    counts = families.get("counts") or {}
    check("4 条记录、3 个族、1 条重复",
          counts.get("records_total") == 4 and counts.get("families") == 3
          and counts.get("duplicates") == 1,
          "counts=%s" % {k: counts.get(k) for k in
                         ("records_total", "families", "duplicates")})
    check("号码规范化正确（去空格/逗号并大写 kind）",
          {r.get("normalized") for r in read_csv(os.path.join(out_dir, "normalized.csv"))}
          == {"EP3456789A1", "US10123456B2", "US99999999A1"},
          "normalized 值=%s"
          % sorted({r.get("normalized")
                    for r in read_csv(os.path.join(out_dir, "normalized.csv"))}))

    by_family = {f.get("family_id"): f for f in families.get("families") or []}
    dup_family = [f for f in families.get("families") or []
                  if f.get("member_count") == 2]
    check("同号重复并入同一族且只算一个独立公开",
          len(dup_family) == 1
          and dup_family[0].get("distinct_publications") == 1
          and dup_family[0].get("scope") == "declared_family",
          "member_count/distinct_publications=%s"
          % [(f.get("member_count"), f.get("distinct_publications"))
             for f in families.get("families") or []])
    rows = read_csv(os.path.join(out_dir, "normalized.csv"))
    check("重复记录标记在规范化表上",
          any(r.get("duplicate_of") for r in rows),
          "normalized.csv duplicate_of=%s" % [r.get("duplicate_of") for r in rows])
    check("优先权扩展族单独成族且归一优先权号",
          any("priority" in (f.get("basis") or [])
              and f.get("priority_numbers") == ["EP20190007"]
              for f in families.get("families") or []),
          "priority 族=%s"
          % [(f.get("family_id"), f.get("priority_numbers"))
             for f in families.get("families") or [] if "priority" in (f.get("basis") or [])])
    check("缺族记录标 family_unknown 且为单例",
          any(f.get("scope") == "singleton" for f in families.get("families") or [])
          and any(i["code"] == "family_unknown" for i in families.get("issues") or []),
          "singleton=%d, family_unknown=%d"
          % (sum(1 for f in families.get("families") or [] if f.get("scope") == "singleton"),
             sum(1 for i in families.get("issues") or [] if i["code"] == "family_unknown")))
    check("缺状态与状态过时分别计入计数",
          counts.get("status_missing") == 1 and counts.get("status_stale") == 3,
          "status_missing=%r, status_stale=%r"
          % (counts.get("status_missing"), counts.get("status_stale")))

    rows = read_csv(os.path.join(out_dir, "normalized.csv"))
    check("normalized.csv 逐记录带来源文件与定位符",
          len(rows) == 4 and all(r.get("source_file") and r.get("locator") for r in rows),
          "normalized.csv 行数=%d" % len(rows))
    check("状态文本归类（Active→active，Unknown→unknown，空值不冒充低风险）",
          {(r.get("status"), r.get("status_class")) for r in rows}
          == {("Active", "active"), ("Unknown", "unknown"), ("", "")},
          "status→status_class=%s" % sorted({(r.get("status"), r.get("status_class"))
                                              for r in rows}))
    check("未声明的来源标 unknown 且证据强度不拔高",
          all(r.get("source_class") == "unknown" for r in rows)
          and all(r.get("evidence_strength") != "high" for r in rows),
          "source_class=%s" % sorted({r.get("source_class") for r in rows}))

    issues = read_csv(os.path.join(out_dir, "issues.csv"))
    check("issues.csv 行数等于三类问题计数之和",
          len(issues) == (counts.get("issues_error", 0) + counts.get("issues_warning", 0)
                          + counts.get("issues_info", 0)),
          "issues.csv=%d vs %s"
          % (len(issues), counts.get("issues_error", 0) + counts.get("issues_warning", 0)
             + counts.get("issues_info", 0)))
    check("每条问题都有 code 与定位",
          all(i.get("code") for i in issues), "缺 code 的行数=%d"
          % sum(1 for i in issues if not i.get("code")))

    result = write_result(out_dir, families, rows)
    check("result.json 按契约装配且保留 case_id",
          result.get("case_id") == "synthetic-ad3e9357-patents"
          and all(k in result for k in ("run_status", "families", "counts", "sources",
                                        "uncertainty", "limits", "change_log")),
          "result.json keys=%s" % sorted(result))
    check("result.families 与 families.json 一致",
          result.get("families") == families.get("families"),
          "families 条数 %d vs %d"
          % (len(result.get("families") or []), len(families.get("families") or [])))
    check("run_status 不把 issues 说成完全成功",
          result.get("run_status") == "partial"
          and "issues" in (result.get("limits") or ""),
          "run_status=%r" % result.get("run_status"))

    out2 = os.path.join(OUT, "positive_repeat")
    shutil.rmtree(out2, ignore_errors=True)
    run(FIXTURE, out2)
    again = load(os.path.join(out2, "families.json"), {})
    check("同输入重跑族划分一致",
          [(f.get("family_id"), f.get("member_count"))
           for f in again.get("families") or []]
          == [(f.get("family_id"), f.get("member_count"))
              for f in families.get("families") or []],
          "两次 families 划分")

    write_evidence(out_dir, proc, families)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def negative(name, inp, as_of, expected_code):
    out_dir = os.path.join(OUT, name)
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = run(inp, out_dir, as_of)
    fam = load(os.path.join(out_dir, "families.json"), {})
    entries = fam.get("issues") or []
    details = " ".join(e.get("detail") or "" for e in entries)
    code = {"no_record_file": "no .csv/.tsv/.json/.jsonl record file found",
            "invalid_as_of": "--as-of must be YYYY-MM-DD"}[expected_code]
    check("负例 %s 被拒绝" % name,
          proc.returncode != 0 and fam.get("status") == "failed"
          and any(e.get("code") == "input_error" for e in entries),
          "exit=%d status=%r, issues=%s"
          % (proc.returncode, fam.get("status"), [e.get("code") for e in entries]))
    check("负例 %s 拒绝码=%s" % (name, expected_code), code in details,
          "detail=%r" % details[:80])
    check("负例 %s 不产出任何族" % name, not (fam.get("families") or []),
          "families 条数=%d" % len(fam.get("families") or []))


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    empty = os.path.join(OUT, "negative_input_empty_src")
    shutil.rmtree(empty, ignore_errors=True)
    os.makedirs(empty)
    negative("negative_input_empty", empty, AS_OF, "no_record_file")
    negative("negative_as_of_invalid", FIXTURE, "2026-13-45", "invalid_as_of")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
