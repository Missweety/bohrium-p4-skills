#!/usr/bin/env python3
"""selftest - 真实调用 scripts/run_case.py：1 正例 + 2 负例。

正例用包内 examples/ 的**合成**材料（正文 + 剂量表 + 目标字段）。
负例分别制造"输入目录不存在"与"空目录"——入口以 `status=failed` 表达拒绝（退出码仍为 0，
见 README 已知缺陷），因此断言按 status 判定，而不是按退出码。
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
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
INPUT = HERE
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


def run(inp, out_dir, work_dir):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(work_dir, exist_ok=True)
    return subprocess.run([sys.executable, ENTRY, "--input", rel(inp),
                           "--output", rel(out_dir), "--work", rel(work_dir)],
                          capture_output=True, text=True, timeout=900, cwd=ROOT)


def write_evidence(out_dir, proc, result):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/run_case.py --input examples --output <out> --work <work>\n")
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "tool": "run_case.py"},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "status", "value": (result or {}).get("status"),
                             "coverage": (result or {}).get("coverage")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    with open(os.path.join(out_dir, "result.json"), "rb") as fh:
        digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    work_dir = os.path.join(OUT, "positive_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    proc = run(INPUT, out_dir, work_dir)
    result = load(os.path.join(out_dir, "result.json"))
    check("正例退出码为 0", proc.returncode == 0, "exit=%d" % proc.returncode)
    check("result.json 存在", result is not None, "positive/result.json")
    if result is None:
        return
    check("status=success", result.get("status") == "success",
          "status=%r" % result.get("status"))
    check("case_id 原样保留", result.get("case_id") == "synthetic-figure-1",
          "case_id=%r" % result.get("case_id"))
    check("契约必填字段齐全",
          all(k in result for k in ("parsed", "evidence", "coverage", "status"))
          and not (result.get("contract_check") or {}).get("missing"),
          "contract_check.missing=%s"
          % (result.get("contract_check") or {}).get("missing"))
    cov = result.get("coverage") or {}
    check("抽取层级为 plain-text 且识别 1 张表 4 行",
          cov.get("tier") == "plain-text" and cov.get("tables") == 1
          and cov.get("table_rows") == 4,
          "tier=%r tables=%r table_rows=%r"
          % (cov.get("tier"), cov.get("tables"), cov.get("table_rows")))
    check("表格数值计数为 12",
          cov.get("table_numeric_values") == 12,
          "table_numeric_values=%r" % cov.get("table_numeric_values"))
    parsed = result.get("parsed") or {}
    table = (parsed.get("tables") or [{}])[0]
    roles = {h.get("name"): h.get("role") for h in table.get("header") or []}
    check("表头角色识别（x/y/误差）",
          roles.get("Dose") == "x_axis" and roles.get("Viability") == "y_axis"
          and roles.get("SEM") == "error",
          "header roles=%s" % roles)
    check("表头单位识别（uM / %）",
          any(h.get("unit") == "uM" for h in table.get("header") or [])
          and any(h.get("unit") == "%" for h in table.get("header") or []),
          "units=%s" % [h.get("unit") for h in table.get("header") or []])
    check("正文单元与坐标轴被识别",
          len(parsed.get("units") or []) == 1 and cov.get("axes") == 2,
          "units=%d, coverage.axes=%r"
          % (len(parsed.get("units") or []), cov.get("axes")))

    audit = result.get("audit") or {}
    checks = {c.get("id"): c for c in audit.get("checks") or []}
    check("audit 总体 PASS",
          audit.get("pass") is True and not audit.get("errors"),
          "audit.pass=%r errors=%r" % (audit.get("pass"), audit.get("errors")))
    check("证据锚点全部可解析",
          (checks.get("A3") or {}).get("pass") is True
          and ((checks.get("A3") or {}).get("checked") or 0) > 0
          and not (checks.get("A3") or {}).get("failures"),
          "A3 checked=%r failures=%r"
          % ((checks.get("A3") or {}).get("checked"), (checks.get("A3") or {}).get("failures")))
    check("引文逐字核验通过且核验数 > 0",
          (checks.get("A4") or {}).get("pass") is True
          and ((checks.get("A4") or {}).get("checked") or 0) > 0,
          "A4 checked=%r" % (checks.get("A4") or {}).get("checked"))
    check("数值可回溯",
          (checks.get("A5") or {}).get("pass") is True
          and ((checks.get("A5") or {}).get("checked") or 0) > 0,
          "A5 checked=%r" % (checks.get("A5") or {}).get("checked"))

    evidence = result.get("evidence") or []
    check("每条证据都有锚点与逐字引文",
          bool(evidence) and all(e.get("anchor") and e.get("quote") and e.get("kind")
                                 for e in evidence),
          "evidence 条数=%d，样例锚点=%s"
          % (len(evidence), evidence[0].get("anchor") if evidence else None))
    quotes = " ".join(e.get("quote") or "" for e in evidence)
    check("关键数值在引文中逐字出现",
          all(v in quotes for v in ("98.2", "64.3", "21.7")),
          "缺失值=%s" % [v for v in ("98.2", "64.3", "21.7") if v not in quotes])
    check("不把无图注的图片判为已读像素",
          cov.get("images") == 0 and cov.get("image_pixels_read") is None,
          "images=%r image_pixels_read=%r"
          % (cov.get("images"), cov.get("image_pixels_read")))
    check("结果不含本机绝对路径",
          ("/" + "Users" + "/") not in json.dumps(result, ensure_ascii=False),
          "result.json 是否出现本机家目录前缀")

    out2 = os.path.join(OUT, "positive_repeat")
    work2 = os.path.join(OUT, "positive_repeat_work")
    shutil.rmtree(out2, ignore_errors=True)
    shutil.rmtree(work2, ignore_errors=True)
    run(INPUT, out2, work2)
    again = load(os.path.join(out2, "result.json"), {})
    check("同输入重跑 parsed 结构一致",
          (again.get("parsed") or {}).get("tables", [{}])[0].get("header")
          == (parsed.get("tables") or [{}])[0].get("header")
          and again.get("coverage") == cov,
          "两次 header/coverage 比对")

    write_evidence(out_dir, proc, result)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def negative(name, inp, code_note):
    out_dir = os.path.join(OUT, name)
    work_dir = os.path.join(OUT, name + "_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    if inp is None:
        inp = os.path.join(OUT, name + "_empty")
        shutil.rmtree(inp, ignore_errors=True)
        os.makedirs(inp)
    proc = run(inp, out_dir, work_dir)
    result = load(os.path.join(out_dir, "result.json"), {})
    check("负例 %s 被拒绝（status=failed）" % name,
          result.get("status") == "failed",
          "exit=%d status=%r" % (proc.returncode, result.get("status")))
    check("负例 %s 拒绝码=no_text_document" % name,
          code_note in ((proc.stdout or "") + (proc.stderr or "")),
          "stderr 末行=%r" % ((proc.stderr or "").strip().splitlines()[-1:] or ""))
    check("负例 %s 不虚构 coverage 数字" % name,
          result.get("coverage") is None,
          "coverage=%r" % (result.get("coverage"),))
    check("负例 %s 给出人工接管说明" % name,
          any("failed" in n for n in ((result.get("uncertainty") or {}).get("notes") or [])),
          "uncertainty.notes=%s" % ((result.get("uncertainty") or {}).get("notes") or [])[:1])


def main():
    os.makedirs(OUT, exist_ok=True)
    positive()
    negative("negative_input_missing", os.path.join(OUT, "no_such_input"), "no text document")
    negative("negative_empty_input", None, "no text document")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
