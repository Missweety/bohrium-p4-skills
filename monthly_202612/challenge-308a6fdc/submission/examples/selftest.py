#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 正例 + 2 负例，全部真实执行 kernel.py / section_audit.py，不 mock 入口。

夹具在临时目录现场生成，材料是**合成**实验记录（不是真实研究数据）。
正例跑完整链路 init → index → build → verify → audit → emit → check，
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
AUDIT = os.path.join(ROOT, "scripts", "section_audit.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "artifact_path", "source_map", "changes",
            "uncertainty", "limits", "audit", "self_check"]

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


def run(argv, *scrub_paths):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    LOGS.append((" ".join(os.path.basename(a) for a in argv), proc.returncode,
                 proc.stdout, proc.stderr))
    return proc


def scrub(text, *paths):
    for p in paths:
        if p:
            text = text.replace(p, "<path>")
    return text


def build_case(root):
    """合成材料：一张三行表 + 一条实验记录 + 一条 bib 记录。"""
    case_dir = os.path.join(root, "case")
    mats = os.path.join(case_dir, "materials")
    write_json(os.path.join(case_dir, "case.json"), {
        "case_id": "synth-writing-selftest",
        "task": "根据合成材料撰写 Results 与 Discussion（合成夹具，非真实研究）。",
        "genre": "research paper",
        "language": "en",
        "output_contract": {"fields": CONTRACT},
    })
    write(os.path.join(mats, "exp.csv"),
          "group,degradation_pct,n\ncontrol,12.4,6\ntreated,9.8,6\n")
    write(os.path.join(mats, "notes.md"),
          "# Synthetic lab note (not a real experiment)\n\n"
          "The synthetic samples were incubated at 25 C for 48 h before measurement.\n\n"
          "Each synthetic group contained six independent replicates.\n")
    write(os.path.join(mats, "references.bib"),
          "@article{synth2020,\n  author = {Doe, J.},\n  title = {Synthetic widgets},\n"
          "  journal = {Journal of Synthetic Fixtures},\n  year = {2020},\n"
          "  doi = {10.0000/synth.001}\n}\n")
    return case_dir


def build_draft(case_dir, path, extra_paragraph=None):
    exp = os.path.join(case_dir, "materials", "exp.csv")
    notes = os.path.join(case_dir, "materials", "notes.md")
    paragraphs = [
        "The control group showed a degradation of 12.4 % in the synthetic assay.",
        "The treated group showed a degradation of 9.8 % under the same synthetic conditions.",
        "Each synthetic group contained six independent replicates, incubated at 25 C for 48 h.",
    ]
    if extra_paragraph:
        paragraphs.append(extra_paragraph)
    write_json(path, {
        "case_id": "synth-writing-selftest",
        "status": "ok",
        "title": "Synthetic degradation assay (not a real study)",
        "sections": [
            {"name": "Results", "level": 2, "paragraphs": paragraphs},
            {"name": "Discussion", "level": 2, "paragraphs": [
                "In this synthetic fixture the treated group degraded less than the control group.",
                "Because the assay is synthetic, these values illustrate the workflow only."]},
        ],
        "figures": [{"label": "Figure 1", "caption": "Synthetic degradation by group",
                     "section": "Results"}],
        "tables": [],
        "references": [{"authors": "Doe J.", "title": "Synthetic widgets", "year": "2020",
                        "journal": "Journal of Synthetic Fixtures",
                        "doi": "10.0000/synth.001"}],
        "source_map": [
            {"claim": "control degradation", "value": "12.4", "unit": "%",
             "source_path": exp, "locator": "row 2, col degradation_pct"},
            {"claim": "treated degradation", "value": "9.8", "unit": "%",
             "source_path": exp, "locator": "row 3, col degradation_pct"},
            {"claim": "replicate count", "value": "6",
             "source_path": notes, "locator": "paragraph 2"},
        ],
        "uncertainty": [],
        "declarations": {"data_availability":
                         "Synthetic fixture data are included with the test harness."},
        "limits": "",
        "fields": {"uncertainty": [], "limits": ""},
    })


def snapshot(out):
    lines = []
    for name in ("result.json", "manuscript.md", "source_map.json", "audit.json", "claims.json"):
        path = os.path.join(out, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                lines.append("%s  %s" % (hashlib.sha256(f.read()).hexdigest(), name))
    with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def positive(root):
    case_dir = build_case(root)
    out = os.path.join(OUT, "positive")
    # work 放在临时目录：审计会记录 draft 绝对路径，不能把本机路径写进交付目录
    work = os.path.join(root, "positive_work")
    for p in (out, work):
        if os.path.isdir(p):
            shutil.rmtree(p)
    draft = os.path.join(work, "draft.json")
    os.makedirs(work, exist_ok=True)
    build_draft(case_dir, draft)

    init = run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work])
    check(init.returncode == 0, "init 退出码=0", init.returncode)
    index = run([KERNEL, "index", "--out", work])
    check(index.returncode == 0, "index 退出码=0", index.returncode)
    ev = json.load(open(os.path.join(work, "evidence.json"), encoding="utf-8"))
    check(len(ev.get("files") or []) == 3, "索引到 3 个材料文件",
          [f.get("path") for f in (ev.get("files") or [])])

    built = run([KERNEL, "build", "--draft", draft, "--out", work])
    check(built.returncode == 0, "build 退出码=0", built.returncode)
    ms = open(os.path.join(work, "manuscript.md"), encoding="utf-8").read()
    check("12.4" in ms and "9.8" in ms, "正文含材料里的两个数值")
    check("Figure 1" in ms, "图注已渲染进正文")

    ver = run([KERNEL, "verify", "--text", os.path.join(work, "manuscript.md"),
               "--evidence-dir", work, "--out", work])
    claims = json.load(open(os.path.join(work, "claims.json"), encoding="utf-8"))
    check(ver.returncode == 0 and claims.get("verdict") == "pass"
          and not claims.get("unsupported_numbers")
          and not claims.get("citations_not_in_sources"),
          "verify：数值与引用都能在材料中找到", claims.get("verdict"))

    aud = run([AUDIT, "--draft", os.path.join(work, "manuscript.md"),
               "--map", os.path.join(work, "source_map.json"),
               "--template", os.path.join(work, "section_template.json"),
               "--corpus", os.path.join(work, "corpus.txt"),
               "--plan", draft, "--out", os.path.join(work, "audit.json")])
    arep = json.load(open(os.path.join(work, "audit.json"), encoding="utf-8"))
    check(aud.returncode == 0 and arep.get("verdict") == "pass"
          and not arep.get("problems"), "section_audit 判 pass 且无问题",
          (arep.get("verdict"), arep.get("problems")))

    emit = run([KERNEL, "emit", "--draft", draft, "--contract-dir", work,
                "--work-dir", work, "--out", out])
    check(emit.returncode == 0, "emit 退出码=0（契约字段齐全）",
          emit.stdout.strip().splitlines()[-1:])
    rp = os.path.join(out, "result.json")
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(res.get("case_id") == "synth-writing-selftest", "case_id 原样回填",
          res.get("case_id"))
    check(res.get("status") == "ok", "正例 status=ok", res.get("status"))
    check(res.get("artifact_path") == "manuscript.md", "artifact_path=manuscript.md",
          res.get("artifact_path"))
    missing = [f for f in CONTRACT if f not in res]
    check(not missing, "契约 9 字段一个不缺", missing)
    check(len(res.get("source_map") or []) == 3, "source_map 三条事实",
          len(res.get("source_map") or []))
    check((res.get("self_check") or {}).get("audit_verdict") == "pass",
          "self_check 记录审计结论", (res.get("self_check") or {}).get("audit_verdict"))

    chk = run([KERNEL, "check", "--out", out, "--contract-dir", work])
    check(chk.returncode == 0 and "PASS" in chk.stdout, "check PASS", chk.stdout.strip()[-200:])

    m = run([METRICS, "--out", out, "--work", work])
    check(m.returncode == 0, "eval/metrics.py 复算全过",
          m.stdout.strip().splitlines()[-2:] if m.stdout else m.stderr[-200:])

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "run.log"), "w", encoding="utf-8") as f:
        for name, rc, so, se in LOGS:
            f.write("argv: %s\nrc: %d\n%s%s\n---\n"
                    % (name, rc, scrub(so, out, work, root, case_dir),
                       scrub(se, out, work, root, case_dir)))
    with open(os.path.join(out, "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in [
            {"event": "fixture_built", "detail": "合成材料 3 个（csv/md/bib）+ 合成 draft"},
            {"event": "pipeline", "detail": "init→index→build→verify→audit→emit→check 全链真实执行"},
            {"event": "verify", "detail": claims.get("verdict")},
            {"event": "audit", "detail": arep.get("verdict")},
            {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
        ]:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    lines = snapshot(out)
    check(len(lines) >= 4, "产物快照写出", lines)


def negative_no_case(root):
    case_dir = os.path.join(root, "neg_no_case")
    os.makedirs(case_dir, exist_ok=True)
    work = os.path.join(case_dir, "work")
    proc = run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work])
    check(proc.returncode == 1, "缺 case.json：init 退出码=1", proc.returncode)
    contract = json.load(open(os.path.join(work, "contract.json"), encoding="utf-8"))
    check(contract.get("status") == "blocked", "缺 case.json：契约标 blocked",
          contract.get("status"))
    check("case.json not found" in json.dumps(contract, ensure_ascii=False),
          "缺 case.json：拒绝原因写明 case.json not found", contract)


def negative_no_material(root):
    case_dir = os.path.join(root, "neg_no_material")
    write_json(os.path.join(case_dir, "case.json"),
               {"case_id": "synth-no-material", "output_contract": {"fields": CONTRACT}})
    work = os.path.join(case_dir, "work")
    run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work])
    proc = run([KERNEL, "index", "--out", work])
    check(proc.returncode == 1, "无材料：index 退出码=1", proc.returncode)
    check("no material files found" in proc.stdout, "无材料：打印 no material files found",
          proc.stdout.strip()[-160:])
    ev = json.load(open(os.path.join(work, "evidence.json"), encoding="utf-8"))
    check(ev.get("status") == "blocked", "无材料：evidence.json 标 blocked", ev)


def negative_fabricated_number(root):
    case_dir = build_case(root)
    work = os.path.join(root, "neg_number_work")
    out = os.path.join(root, "neg_number_out")
    os.makedirs(work, exist_ok=True)
    draft = os.path.join(work, "draft.json")
    build_draft(case_dir, draft,
                extra_paragraph="An extra synthetic group degraded by 77.7 % in the same assay.")
    run([KERNEL, "init", "--case", os.path.join(case_dir, "case.json"), "--out", work])
    run([KERNEL, "index", "--out", work])
    run([KERNEL, "build", "--draft", draft, "--out", work])
    ver = run([KERNEL, "verify", "--text", os.path.join(work, "manuscript.md"),
               "--evidence-dir", work, "--out", work])
    claims = json.load(open(os.path.join(work, "claims.json"), encoding="utf-8"))
    check(claims.get("verdict") == "review", "编造数字：verify 判 review",
          claims.get("verdict"))
    check("77.7 %" in (claims.get("unsupported_numbers") or []),
          "编造数字：列入 unsupported_numbers", claims.get("unsupported_numbers"))
    aud = run([AUDIT, "--draft", os.path.join(work, "manuscript.md"),
               "--map", os.path.join(work, "source_map.json"),
               "--template", os.path.join(work, "section_template.json"),
               "--corpus", os.path.join(work, "corpus.txt"),
               "--plan", draft, "--out", os.path.join(work, "audit.json")])
    arep = json.load(open(os.path.join(work, "audit.json"), encoding="utf-8"))
    check(aud.returncode == 1 and arep.get("verdict") == "fail",
          "编造数字：审计判 fail 且退出码 1", (aud.returncode, arep.get("verdict")))
    check(any("not traceable" in p for p in (arep.get("problems") or [])),
          "编造数字：问题写明 not traceable", arep.get("problems"))
    emit = run([KERNEL, "emit", "--draft", draft, "--contract-dir", work,
                "--work-dir", work, "--out", out])
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    check(res.get("status") == "partial" and emit.returncode in (0, 1),
          "编造数字：emit 把状态降为 partial 并写 limits",
          (res.get("status"), emit.returncode))
    check("audit failed" in str(res.get("limits") or ""), "编造数字：limits 写明审计失败",
          str(res.get("limits"))[:120])
    check(ver.returncode == 0, "编造数字：verify 本身不崩（只给结论）", ver.returncode)


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="writing-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(root)
        negative_no_case(root)
        negative_no_material(root)
        negative_fabricated_number(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
