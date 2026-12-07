#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 正例 + 2 负例，全部真实执行 kernel.py / term_consistency.py / quote_check.py，不 mock 入口。

夹具在临时目录现场生成，原文与译文都是**合成**内容（不是任何真实文献）。
正例跑 init → index → term_consistency → quote_check → verify → emit → check 全链，
输出目录额外写 run.log、journal.jsonl、result_snapshot.sha 三件证据。

    python3 examples/selftest.py

打印 "N 项断言，M 项失败"；有失败返回 1。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KERNEL = os.path.join(ROOT, "scripts", "kernel.py")
TERM = os.path.join(ROOT, "scripts", "term_consistency.py")
QUOTE = os.path.join(ROOT, "scripts", "quote_check.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "answer", "structured", "evidence",
            "uncertainty", "limits", "changes"]

PAPER = """# Synthetic sorption study (not a real paper)

## Abstract

Sorption of caffeine on coffee biochar reached 12.4 % removal at pH 6 [12].

Solid-phase extraction was used as the reference method.

Figure 3 summarises the synthetic isotherm.
"""

SEGMENTS = [
    ("P001", "Sorption of caffeine on coffee biochar reached 12.4 % removal at pH 6 [12].",
     "咖啡生物炭对咖啡因的吸附在 pH 6 时去除率达到 12.4 % [12]。"),
    ("P002", "Solid-phase extraction was used as the reference method.",
     "固相萃取（SPE）被用作对照方法。"),
    ("P003", "Figure 3 summarises the synthetic isotherm.",
     "图 3 概括了该合成等温线。"),
]

TOTAL = 0
FAILS = []
LOGS = []


def check(cond, label, detail=""):
    global TOTAL
    TOTAL += 1
    if cond:
        print("PASS  %s" % label)
    else:
        print("FAIL  %s%s" % (label, (" | " + str(detail)) if detail != "" else ""))
        FAILS.append(label)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_json(path, obj):
    write(path, json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def scrub(text, *paths):
    for p in paths:
        if p:
            text = text.replace(p, "<path>")
    return text


def run(argv, *scrub_paths):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    LOGS.append((os.path.basename(argv[0]) + " " + " ".join(argv[1:2]), proc.returncode,
                 proc.stdout, proc.stderr))
    return proc


def build_case(root):
    case_dir = os.path.join(root, "case")
    mats = os.path.join(case_dir, "materials")
    write_json(os.path.join(case_dir, "case.json"), {
        "case_id": "synth-translation-selftest",
        "task": "把合成论文段落翻译成中文（合成夹具，非真实文献）。",
        "target_language": "zh",
        "output_contract": {"fields": CONTRACT},
    })
    write(os.path.join(mats, "paper.md"), PAPER)
    write(os.path.join(mats, "glossary.tsv"),
          "sorption\t吸附\t\t吸着|吸收\n"
          "solid-phase extraction\t固相萃取\tSPE\t固相提取\n")
    return case_dir


def build_work(case_dir, work, drift=False):
    paper = os.path.join(case_dir, "materials", "paper.md")
    targets = [t for _, _, t in SEGMENTS]
    if drift:
        targets[0] = "咖啡生物炭对咖啡因的吸收在 pH 6 时去除率达到 12.4 % [12]。"
    write(os.path.join(work, "glossary.tsv"),
          "sorption\t吸附\t\t吸着|吸收\n"
          "solid-phase extraction\t固相萃取\tSPE\t固相提取\n")
    write_json(os.path.join(work, "segments.json"), {"segments": [
        {"id": sid, "section": "Abstract", "page": 1, "span": "p.1", "text": src, "kind": "body"}
        for (sid, src, _), tgt in zip(SEGMENTS, targets)]})
    write_json(os.path.join(work, "bilingual.json"), {"segments": [
        {"id": sid, "section": "Abstract", "locator": "p.1 para %d" % i,
         "source": src, "target": tgt,
         "terms_used": [g for g in ("sorption", "solid-phase extraction") if g in src.lower()]}
        for i, ((sid, src, _), tgt) in enumerate(zip(SEGMENTS, targets), 1)]})
    write_json(os.path.join(work, "quotes.json"), [
        {"claim": "%s 原文" % sid, "source_path": paper, "quote": src,
         "locator": "p.1 para %d" % i}
        for i, (sid, src, _) in enumerate(SEGMENTS, 1)])
    write(os.path.join(work, "target_only.txt"), "\n\n".join(targets) + "\n")
    write(os.path.join(work, "translation.md"),
          "## 摘要\n\n" + "\n\n".join(targets) + "\n")
    return targets


def build_draft(case_dir, work, term_report):
    cs = term_report.get("counts") or {}
    quotes = json.load(open(os.path.join(work, "quotes.json"), encoding="utf-8"))
    write_json(os.path.join(work, "draft.json"), {
        "case_id": "synth-translation-selftest",
        "status": "ok" if not any(cs.values()) else "partial",
        "fields": {
            "answer": "已按术语表完成 P001-P003 的合成文献翻译，术语锁定命中率 %r。"
                      % term_report.get("locked_hit_rate"),
            "structured": {
                "segments_total": len(SEGMENTS),
                "segments_translated": len(SEGMENTS) - cs.get("empty_targets", 0),
                "covered_range": "P001-P003",
                "glossary_entries": term_report.get("glossary_entries"),
                "glossary_source": "given",
                "locked_hit_rate": term_report.get("locked_hit_rate"),
                "check_summary": {k: cs.get(k, 0) for k in
                                  ("missing_locked", "variant_drift", "numbers_missing",
                                   "numbers_added", "markers_missing", "citations_missing",
                                   "empty_targets")},
                "artifacts": {"translation": "translation.md", "glossary": "glossary.tsv",
                              "alignment": "segment_alignment.csv",
                              "term_check": "term_check.json"},
            },
            "evidence": quotes,
            "uncertainty": [],
            "limits": "" if not any(cs.values()) else "术语或数字核验未通过，见 check_summary。",
            "changes": [],
        },
        "artifacts": {
            "translation.md": open(os.path.join(work, "translation.md"), encoding="utf-8").read(),
            "glossary.tsv": open(os.path.join(work, "glossary.tsv"), encoding="utf-8").read(),
            "segment_alignment.csv": "id,section,locator\n" + "".join(
                "%s,Abstract,p.1 para %d\n" % (sid, i)
                for i, (sid, _s, _t) in enumerate(SEGMENTS, 1)),
            "term_check.json": json.dumps(term_report, ensure_ascii=False, indent=1),
        },
    })
    return os.path.join(work, "draft.json")


def snapshot(out):
    lines = []
    for name in ("result.json", "translation.md", "glossary.tsv", "segment_alignment.csv"):
        path = os.path.join(out, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                lines.append("%s  %s" % (hashlib.sha256(f.read()).hexdigest(), name))
    with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def journal(path, events):
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def positive(root):
    case_dir = build_case(root)
    case_path = os.path.join(case_dir, "case.json")
    out = os.path.join(OUT, "positive")
    work = os.path.join(root, "work")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(work, exist_ok=True)

    init = run([KERNEL, "init", "--case", case_path, "--out", work], out, work, root, case_dir)
    check(init.returncode == 0, "init 退出码=0", init.returncode)
    idx = run([KERNEL, "index", "--case", case_path,
               "--materials", os.path.join(case_dir, "materials"), "--out", work],
              out, work, root, case_dir)
    check(idx.returncode == 0, "index 退出码=0", idx.returncode)
    ev = json.load(open(os.path.join(work, "evidence.json"), encoding="utf-8"))
    check(len(ev.get("files") or []) == 2, "索引到原文与术语表",
          [f.get("path") for f in (ev.get("files") or [])])

    build_work(case_dir, work)
    term = run([TERM, "--glossary", os.path.join(work, "glossary.tsv"),
                "--bilingual", os.path.join(work, "bilingual.json"),
                "--out", os.path.join(work, "term_check.json")], out, work, root, case_dir)
    trep = json.load(open(os.path.join(work, "term_check.json"), encoding="utf-8"))
    check(term.returncode == 0 and trep.get("verdict") == "pass",
          "term_consistency 判 pass", (term.returncode, trep.get("verdict")))
    check(trep.get("locked_hit_rate") == 1.0, "术语锁定命中率=1.0", trep.get("locked_hit_rate"))
    check(not any((trep.get("counts") or {}).values()), "六项核验计数全为 0",
          trep.get("counts"))

    qc = run([QUOTE, "--evidence", os.path.join(work, "quotes.json"),
              "--corpus", os.path.join(work, "corpus.txt"),
              "--bilingual", os.path.join(work, "bilingual.json"),
              "--out", os.path.join(work, "quote_check.json")], out, work, root, case_dir)
    qrep = json.load(open(os.path.join(work, "quote_check.json"), encoding="utf-8"))
    check(qc.returncode == 0 and qrep.get("verdict") == "pass",
          "quote_check 判 pass（引文逐字）", (qc.returncode, qrep.get("verdict")))

    ver = run([KERNEL, "verify", "--text", os.path.join(work, "target_only.txt"),
               "--evidence-dir", work, "--out", work], out, work, root, case_dir)
    claims = json.load(open(os.path.join(work, "claims.json"), encoding="utf-8"))
    check(ver.returncode == 0 and claims.get("verdict") == "pass",
          "verify：译文数字都能在原文找到", claims.get("verdict"))

    draft = build_draft(case_dir, work, trep)
    emit = run([KERNEL, "emit", "--draft", draft, "--contract-dir", work, "--out", out],
               out, work, root, case_dir)
    check(emit.returncode == 0, "emit 退出码=0（契约字段齐全）",
          emit.stdout.strip().splitlines()[-1:])
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    check(res.get("status") == "ok", "正例 status=ok", res.get("status"))
    missing = [f for f in CONTRACT if res.get(f) is None]
    check(not missing, "契约 8 字段一个不缺", missing)
    check(len(res.get("evidence") or []) == 3, "evidence 三段引文",
          len(res.get("evidence") or []))
    check(((res.get("structured") or {}).get("locked_hit_rate")) == 1.0,
          "structured 记录命中率", (res.get("structured") or {}).get("locked_hit_rate"))

    chk = run([KERNEL, "check", "--out", out, "--contract-dir", work], out, work, root, case_dir)
    check(chk.returncode == 0 and "PASS" in chk.stdout, "check PASS", chk.stdout.strip()[-200:])

    m = run([METRICS, "--out", out, "--work", work], out, work, root, case_dir)
    check(m.returncode == 0, "eval/metrics.py 复算全过",
          m.stdout.strip().splitlines()[-2:] if m.stdout else m.stderr[-200:])

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "run.log"), "w", encoding="utf-8") as f:
        for name, rc, so, se in LOGS:
            f.write("argv: %s\nrc: %d\n%s%s\n---\n"
                    % (name, rc, scrub(so, out, work, root, case_dir),
                       scrub(se, out, work, root, case_dir)))
    journal(os.path.join(out, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成原文 3 段 + 术语表 2 条 + 合成译文"},
        {"event": "pipeline", "detail": "init→index→term→quote→verify→emit→check"},
        {"event": "term_check", "detail": {"verdict": trep.get("verdict"),
                                           "locked_hit_rate": trep.get("locked_hit_rate")}},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out)
    check(len(lines) >= 3, "产物快照写出", lines)


def negative_no_material(root):
    case_dir = os.path.join(root, "neg_no_material")
    write_json(os.path.join(case_dir, "case.json"),
               {"case_id": "synth-no-material", "output_contract": {"fields": CONTRACT}})
    work = os.path.join(case_dir, "work")
    run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work])
    proc = run([KERNEL, "index", "--case", os.path.join(case_dir, "case.json"),
                "--materials", os.path.join(case_dir, "none"), "--out", work])
    check(proc.returncode == 1, "材料全缺：index 退出码=1", proc.returncode)
    check("BLOCKED: no material indexed" in proc.stdout,
          "材料全缺：打印 BLOCKED: no material indexed", proc.stdout.strip()[:160])
    ev = json.load(open(os.path.join(work, "evidence.json"), encoding="utf-8"))
    check(not (ev.get("files") or []), "材料全缺：文件清单为空（不产出伪译文）", ev.get("files"))


def negative_term_drift(root):
    case_dir = build_case(os.path.join(root, "drift"))
    work = os.path.join(root, "drift_work")
    os.makedirs(work, exist_ok=True)
    build_work(case_dir, work, drift=True)
    proc = run([TERM, "--glossary", os.path.join(work, "glossary.tsv"),
                "--bilingual", os.path.join(work, "bilingual.json"),
                "--out", os.path.join(work, "term_check.json")])
    rep = json.load(open(os.path.join(work, "term_check.json"), encoding="utf-8"))
    check(proc.returncode == 1 and rep.get("verdict") == "review",
          "术语漂移：term_consistency 判 review 且退出 1", (proc.returncode, rep.get("verdict")))
    drift = rep.get("variant_drift") or []
    check(any(d.get("found") == "吸收" for d in drift), "术语漂移：报出禁用变体「吸收」", drift)
    check((rep.get("counts") or {}).get("missing_locked", 0) >= 1,
          "术语漂移：missing_locked 计入未命中",
          (rep.get("counts") or {}).get("missing_locked"))


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="translate-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(root)
        negative_no_material(root)
        negative_term_drift(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
