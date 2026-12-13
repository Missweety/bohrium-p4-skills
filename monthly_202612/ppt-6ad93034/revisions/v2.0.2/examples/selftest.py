#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 个正例（真实跑完整流水线）+ 2 个负例（必须被拒绝）。

  python3 examples/selftest.py

正例在 examples/_out/ 下现场生成**合成**论文、任务说明与目标字段表
（不是官方样例），真实执行 scripts/run_case.py（内部再跑 doc_extract、
field_extract、lane_slides 与 audit_result），断言 result.json 的契约字段、
页级产物、导出件与字段行。
负例 1：输入目录缺 case.json；负例 2：case.json 存在但没有可读文档。
两者都要求 status=failed 且 uncertainty.notes 写明缺什么（入口按契约恒退出 0，
所以拒绝证据是 result.json 的状态与理由，不是退出码）。
三件套 run.log / journal.jsonl / result_snapshot.sha 由本脚本生成，入口未改动。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
OUT = os.path.join(HERE, "_out")
INP = os.path.join(OUT, "input")
POS = os.path.join(OUT, "positive")
WORK = os.path.join(OUT, "work")

LOG = []
JOURNAL = []
ASSERTS = []

CASE_ID = "synthetic-6ad"

PAPER = """# Abstractive Summarization with a Compact Pointer Generator

## Abstract
We present a compact pointer generator that writes abstractive summaries of news articles. On the benchmark test split the model reaches a ROUGE-L score of 38.4 while using half the parameters of the strong baseline.

## 1 Introduction
Abstractive summarization rewrites a source article in shorter form. Prior systems copy whole sentences, so the output is fluent but not abstractive. The gap we address is that compact models lose content selection quality.

## 2 Method
The encoder is a two layer bidirectional recurrent network and the decoder is a pointer generator. We train on the benchmark corpus with a batch size of 32 and a learning rate of 0.0003 for 12 epochs. The training data consists of 240000 article summary pairs. We use a vocabulary size of 50000 and apply dropout of 0.1. Long inputs are truncated to 400 tokens.

## 3 Results
The model reaches a ROUGE-L score of 38.4 on the test split. The strong baseline reaches 38.1 with twice the parameters. Removing the pointer mechanism lowers the score to 35.2. All numbers are averaged over three runs with a standard deviation of 0.2.

## 4 Limitations
The experiments cover one English news corpus. Evaluation relies on automatic overlap metrics, which correlate only weakly with human judgements of faithfulness. Multilingual transfer was not tested.
"""

FIELDS = {"fields": [
    {"field_id": "f1", "description": "training data size in article summary pairs", "type": "number"},
    {"field_id": "f2", "description": "learning rate used for training", "type": "number"},
    {"field_id": "f3", "description": "batch size used for training", "type": "number"},
]}


def dump(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def build_fixtures():
    shutil.rmtree(INP, ignore_errors=True)
    os.makedirs(INP, exist_ok=True)
    with open(os.path.join(INP, "paper.md"), "w", encoding="utf-8") as f:
        f.write(PAPER)
    with open(os.path.join(INP, "task.md"), "w", encoding="utf-8") as f:
        f.write("把论文做成 10 页以内的组会汇报，每页都要有可回原文的证据。\n")
    dump(os.path.join(INP, "target-fields.json"), FIELDS)
    dump(os.path.join(INP, "case.json"), {
        "case_id": CASE_ID,
        "task": "生成 10 分钟组会汇报",
        "audience": "课题组组会",
        "duration_min": 10,
        "max_slides": 12,
        "materials": ["paper.md"],
        "output_contract": {"required": ["slides", "slide_count", "slide_evidence",
                                         "render_log", "artifacts", "status"]},
    })


def rel(path):
    """一律用相对 ROOT 的路径调用，日志与 result.json 里就不会出现本机绝对路径。"""
    return os.path.relpath(path, ROOT)


def sh(step, args, expect_zero=True):
    args = [rel(a) if a.startswith(ROOT) else a for a in args]
    cmd = [sys.executable] + args
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900)
    body = (proc.stdout or "") + (proc.stderr or "")
    JOURNAL.append({"step": step,
                    "cmd": " ".join(os.path.basename(a) if a.endswith(".py") else a for a in args),
                    "rc": proc.returncode, "elapsed_s": round(time.time() - t0, 3),
                    "tail": body.strip().splitlines()[-3:]})
    LOG.append("$ %s\n%s" % (" ".join(args), body.rstrip()))
    if expect_zero and proc.returncode != 0:
        sys.stderr.write("[selftest] step %s rc=%d\n%s\n" % (step, proc.returncode, body[-1500:]))
    return proc, body


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check(name, ok, detail=""):
    ASSERTS.append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (("  " + detail) if detail else ""))
    return ok


def snapshot(paths):
    lines, total = [], hashlib.sha256()
    for path in paths:
        if not os.path.isfile(path):
            continue
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        rel = os.path.relpath(path, POS)
        lines.append("%s  %s" % (digest, rel))
        total.update((rel + digest).encode("utf-8"))
    with open(os.path.join(POS, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\nTOTAL  %s\n" % total.hexdigest())


def notes_of(res):
    unc = res.get("uncertainty") or {}
    return " ".join(str(x) for x in (unc.get("notes") or []))


def positive():
    print("=== 正例 · 合成论文 + 目标字段表 + deck 契约 ===")
    shutil.rmtree(POS, ignore_errors=True)
    shutil.rmtree(WORK, ignore_errors=True)
    proc, _ = sh("run_case", [os.path.join(SCRIPTS, "run_case.py"),
                              "--input", INP, "--output", POS, "--work", WORK])
    check("run_case 退出码为 0", proc.returncode == 0, "rc=%d" % proc.returncode)

    result_path = os.path.join(POS, "result.json")
    if not os.path.exists(result_path):
        check("result.json 存在", False, result_path)
        return
    check("result.json 存在", True, "result.json")
    res = read_json(result_path)
    check("case_id 与输入一致", res.get("case_id") == CASE_ID, str(res.get("case_id")))
    check("status = success", res.get("status") == "success", str(res.get("status")))

    contract = read_json(os.path.join(INP, "case.json"))["output_contract"]["required"]
    missing = [k for k in contract if res.get(k) in (None, "", [], {})]
    check("契约字段全部非空", not missing, "缺=%s" % (missing or "无"))
    check("边界三件套存在", all(k in res for k in ("sources", "uncertainty", "change_log")),
          str([k for k in ("sources", "uncertainty", "change_log") if k not in res]))

    slides = res.get("slides") or []
    check("slides 非空", len(slides) > 0, "%d 页" % len(slides))
    check("slide_count 为整数且等于页数",
          isinstance(res.get("slide_count"), int) and res.get("slide_count") == len(slides),
          "%r / %d" % (res.get("slide_count"), len(slides)))
    check("slide_evidence 条数 = 页数",
          isinstance(res.get("slide_evidence"), list)
          and len(res["slide_evidence"]) == len(slides),
          str(len(res.get("slide_evidence") or [])))
    no_ev = [s.get("slide_no") for s in slides if not (s.get("evidence") or [])]
    check("每页至少一条带锚点证据", not no_ev, "缺证据页=%s" % (no_ev or "无"))

    render = res.get("render_log") or {}
    check("render_log 含 pptx 且文件存在",
          bool(render.get("pptx")) and os.path.exists(os.path.join(POS, render["pptx"])),
          str(render.get("pptx")))
    check("render_log 含 pdf 且文件存在",
          bool(render.get("pdf")) and os.path.exists(os.path.join(POS, render["pdf"])),
          str(render.get("pdf")))
    arts = res.get("artifacts") or []
    absent = [a.get("path") for a in arts
              if a.get("path") and not os.path.exists(os.path.join(POS, a["path"]))]
    check("artifacts 逐项落地", bool(arts) and not absent, "缺失=%s" % (absent or "无"))

    check("独立复核无 error", (res.get("audit") or {}).get("pass") is True,
          str((res.get("audit") or {}).get("errors"))[:120])

    rows = {r.get("field_id"): r for r in (res.get("fields") or [])}
    check("字段行 f1/f2/f3 齐全", set(rows) == {"f1", "f2", "f3"}, str(sorted(rows)))
    lr = rows.get("f2") or {}
    check("f2 = 0.0003 且状态 reported",
          lr.get("status") == "reported" and lr.get("value") == "0.0003",
          "%r / %r" % (lr.get("status"), lr.get("value")))
    bs = rows.get("f3") or {}
    check("f3 = 32 且状态 reported",
          bs.get("status") == "reported" and bs.get("value") == "32",
          "%r / %r" % (bs.get("status"), bs.get("value")))
    off = [k for k, r in rows.items()
           if r.get("status") == "reported"
           and (not r.get("quote") or str(r.get("value")) not in str(r.get("quote")))]
    check("reported 行的 value 逐字出现在 quote 中", not off, "不匹配=%s" % (off or "无"))
    check("needs_review 全部清零",
          not any(r.get("needs_review") for r in rows.values()),
          str([k for k, r in rows.items() if r.get("needs_review")]))

    for name in ("deck.md", "slide_evidence.json", "deck.pptx", "deck.pdf"):
        check("产物存在 %s" % name, os.path.exists(os.path.join(POS, name)), "")
    if os.path.exists(os.path.join(POS, "deck.pptx")):
        check("deck.pptx 非空", os.path.getsize(os.path.join(POS, "deck.pptx")) > 10000,
              "%d B" % os.path.getsize(os.path.join(POS, "deck.pptx")))


def negative_case_missing():
    print("=== 负例 · case.json 缺失 ===")
    inp = os.path.join(OUT, "negative_no_case", "input")
    out = os.path.join(OUT, "negative_no_case", "out")
    work = os.path.join(OUT, "negative_no_case", "work")
    shutil.rmtree(os.path.join(OUT, "negative_no_case"), ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as f:
        f.write(PAPER)
    proc, _ = sh("neg.no_case", [os.path.join(SCRIPTS, "run_case.py"),
                                 "--input", inp, "--output", out, "--work", work],
                 expect_zero=False)
    path = os.path.join(out, "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    text = notes_of(res)
    check("缺 case.json 时仍写出 result.json", bool(res), rel(path))
    check("status = failed", res.get("status") == "failed", str(res.get("status")))
    check("拒绝码 case_json_missing 写进 notes", "case.json" in text and "缺失" in text,
          text[:120])
    check("降级时 sources 为空、不填推测内容", res.get("sources") == [],
          str(res.get("sources"))[:60])


def negative_no_document():
    print("=== 负例 · 无可读文档 ===")
    base = os.path.join(OUT, "negative_empty")
    inp, out, work = (os.path.join(base, "input"), os.path.join(base, "out"),
                      os.path.join(base, "work"))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(inp, exist_ok=True)
    dump(os.path.join(inp, "case.json"), {
        "case_id": CASE_ID, "materials": ["missing-paper.pdf"],
        "output_contract": {"required": ["slides", "slide_count", "status"]}})
    with open(os.path.join(inp, "notes.csv"), "w", encoding="utf-8") as f:
        f.write("field,value\na,b\n")
    proc, _ = sh("neg.no_document", [os.path.join(SCRIPTS, "run_case.py"),
                                     "--input", inp, "--output", out, "--work", work],
                 expect_zero=False)
    path = os.path.join(out, "result.json")
    res = read_json(path) if os.path.exists(path) else {}
    text = notes_of(res)
    check("无文档时仍写出 result.json", bool(res), rel(path))
    check("status = failed", res.get("status") == "failed", str(res.get("status")))
    check("拒绝码 no_readable_document 写进 notes", "no readable document" in text,
          text[:120])
    check("契约字段仍全部出现（占位不省略）",
          all(k in res for k in ("slides", "slide_count", "status")),
          str(sorted(res.keys()))[:120])


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    build_fixtures()
    try:
        positive()
        negative_case_missing()
        negative_no_document()
    finally:
        with open(os.path.join(OUT, "run.log"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(LOG) + "\n")
        with open(os.path.join(OUT, "journal.jsonl"), "w", encoding="utf-8") as f:
            for entry in JOURNAL:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        paths = [os.path.join(POS, n) for n in sorted(os.listdir(POS))] if os.path.isdir(POS) else []
        paths += [os.path.join(OUT, "run.log"), os.path.join(OUT, "journal.jsonl")]
        if os.path.isdir(POS):
            snapshot(paths)

    failed = [a for a in ASSERTS if not a["pass"]]
    print("\n%d 项断言，%d 项失败（耗时 %.1f 秒）" % (len(ASSERTS), len(failed), time.time() - t0))
    for item in failed:
        print(" -", item["name"], item["detail"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
