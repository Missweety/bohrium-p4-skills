#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 正例 + 2 负例，全部真实执行 kernel.py / tex_lint.py / build_tex.py，不 mock 入口。

夹具在临时目录现场生成，.tex 是**合成**项目（不是任何真实论文）。
正例跑 init → index → verify → tex_lint → build_tex → emit → check 全链，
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
LINT = os.path.join(ROOT, "scripts", "tex_lint.py")
BUILD = os.path.join(ROOT, "scripts", "build_tex.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "artifact_path", "artifact_format", "source_map",
            "changes", "uncertainty", "limits", "compile_record", "lint"]

TEX = r"""\documentclass[11pt]{article}
\usepackage{amsmath}
\title{Synthetic LaTeX fixture (not a real paper)}
\author{Synthetic Author}
\begin{document}
\maketitle
\begin{abstract}
This synthetic fixture exercises the LaTeX writing pipeline with 42 synthetic samples.
\end{abstract}
\section{Introduction}
The synthetic background cites a synthetic study \cite{synth2020}.
\section{Methods}
We measured 42 synthetic samples at 25 C.
\section{Results}
The synthetic degradation was 12.4 \% in the control group, see Table \ref{tab:main}.
\begin{table}[h]
\centering
\caption{Synthetic degradation by group}
\label{tab:main}
\begin{tabular}{lc}
Group & Degradation \\
Control & 12.4 \\
Treated & 9.8 \\
\end{tabular}
\end{table}
\section{Conclusion}
The synthetic fixture ends here.
\bibliographystyle{plain}
\bibliography{references}
\end{document}
"""

BIB = """@article{synth2020,
  author = {Doe, J.},
  title = {Synthetic widgets},
  journal = {Journal of Synthetic Fixtures},
  year = {2020}
}
"""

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


def build_project(root, broken=False):
    proj = os.path.join(root, "project")
    tex = TEX + ("\n\\section{Broken\nSome unbalanced brace text here.\n" if broken else "")
    write(os.path.join(proj, "main.tex"), tex)
    write(os.path.join(proj, "references.bib"), BIB)
    write_json(os.path.join(root, "case.json"), {
        "case_id": "synth-latex-selftest",
        "task": "合成 LaTeX 项目（非真实论文）：源码、lint 与交付检查。",
        "output_contract": {"fields": CONTRACT},
    })
    return proj, os.path.join(root, "case.json")


def build_draft(proj, work, status):
    tex = open(os.path.join(proj, "main.tex"), encoding="utf-8").read()
    lint = json.load(open(os.path.join(work, "lint.json"), encoding="utf-8"))
    build_path = os.path.join(work, "build.json")
    build = json.load(open(build_path, encoding="utf-8")) if os.path.exists(build_path) else {}
    draft = {
        "case_id": "synth-latex-selftest",
        "status": status,
        "fields": {
            "artifact_path": "main.tex",
            "artifact_format": "tex",
            "compile_record": {
                "compiled": build.get("compiled"),
                "pdf": build.get("pdf"),
                "passes": build.get("passes"),
                "engine": build.get("engine"),
                "available": build.get("available"),
                "errors_unresolved": len(build.get("errors") or []),
                "verdict": build.get("verdict"),
            },
            "lint": {"verdict": lint.get("verdict"), "errors": lint.get("errors"),
                     "warnings": lint.get("warnings")},
            "limits": ("No LaTeX engine on this machine (pdflatex/xelatex/lualatex/latexmk/"
                       "tectonic all missing); source delivered, PDF not built."),
        },
        "source_map": [
            {"claim": "abstract sample count", "value": "42",
             "source_path": os.path.join(proj, "main.tex"), "locator": "line 8"},
            {"claim": "control degradation", "value": "12.4",
             "source_path": os.path.join(proj, "main.tex"), "locator": "table row Control"},
            {"claim": "treated degradation", "value": "9.8",
             "source_path": os.path.join(proj, "main.tex"), "locator": "table row Treated"},
            {"claim": "incubation temperature", "value": "25",
             "source_path": os.path.join(proj, "main.tex"), "locator": "Methods paragraph"},
        ],
        "changes": [{"target": "main.tex", "type": "section", "before": "",
                     "after": "\\section{Results}", "reason": "add results section"}],
        "uncertainty": [],
        "artifacts": {"main.tex": tex},
    }
    path = os.path.join(work, "draft.json")
    write_json(path, draft)
    return path


def snapshot(out):
    lines = []
    for name in ("result.json", "main.tex"):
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
    proj, case_path = build_project(root)
    out = os.path.join(OUT, "positive")
    work = os.path.join(root, "work")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(work, exist_ok=True)

    init = run([KERNEL, "init", "--case", case_path, "--out", work], out, work, root)
    check(init.returncode == 0, "init 退出码=0", init.returncode)
    idx = run([KERNEL, "index", "--materials", proj, "--out", work], out, work, root)
    check(idx.returncode == 0, "index 退出码=0", idx.returncode)
    ev = json.load(open(os.path.join(work, "evidence.json"), encoding="utf-8"))
    check(len(ev.get("files") or []) >= 2, "索引到 tex 与 bib",
          [f.get("path") for f in (ev.get("files") or [])])

    ver = run([KERNEL, "verify", "--text", os.path.join(proj, "main.tex"),
               "--evidence-dir", work, "--out", work], out, work, root)
    claims = json.load(open(os.path.join(work, "claims.json"), encoding="utf-8"))
    check(ver.returncode == 0 and claims.get("verdict") == "pass",
          "verify：源码数值与引用都能在材料中找到", claims.get("verdict"))

    lint = run([LINT, "--project", proj, "--main", "main.tex",
                "--out", os.path.join(work, "lint.json")], out, work, root)
    lrep = json.load(open(os.path.join(work, "lint.json"), encoding="utf-8"))
    check(lint.returncode == 0 and lrep.get("verdict") in {"pass", "review"},
          "tex_lint 无 error（pass/review）", (lint.returncode, lrep.get("verdict")))

    build = run([BUILD, "--tex", os.path.join(proj, "main.tex"),
                 "--out", os.path.join(work, "build.json"), "--engine", "auto"], out, work, root)
    brep = json.load(open(os.path.join(work, "build.json"), encoding="utf-8"))
    check(brep.get("compiled") is not True, "无引擎时不谎报编译成功", brep.get("compiled"))
    check(brep.get("verdict") in {"blocked", "fail"}, "无引擎时编译记录标 blocked/fail",
          brep.get("verdict"))
    check(build.returncode == 1, "编译失败返回 1", build.returncode)

    draft = build_draft(proj, work, "partial")
    emit = run([KERNEL, "emit", "--draft", draft, "--contract-dir", work, "--out", out],
               out, work, root)
    check(emit.returncode == 0, "emit 退出码=0（契约字段齐全）",
          emit.stdout.strip().splitlines()[-1:])
    rp = os.path.join(out, "result.json")
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(res.get("status") == "partial", "正例 status=partial（未编译）", res.get("status"))
    check(res.get("artifact_path") == "main.tex", "artifact_path=main.tex",
          res.get("artifact_path"))
    missing = [f for f in CONTRACT if res.get(f) in (None, "")]
    check(not missing, "契约 10 字段一个不缺", missing)
    check("features" not in res, "契约 {fields:[...]} 不再被写成一个名为 fields 的键",
          sorted(res.keys()))
    check((res.get("compile_record") or {}).get("compiled") is not True,
          "compile_record.compiled=false", (res.get("compile_record") or {}).get("compiled"))
    check(bool(str(res.get("limits") or "").strip()), "limits 说明为什么没有 PDF",
          str(res.get("limits"))[:100])
    check(os.path.exists(os.path.join(out, "main.tex")), "源码产物已落盘",
          sorted(os.listdir(out)))

    chk = run([KERNEL, "check", "--out", out, "--contract", os.path.join(work, "contract.json")],
              out, work, root)
    check(chk.returncode == 0 and "PASS" in chk.stdout, "check PASS", chk.stdout.strip()[-200:])

    m = run([METRICS, "--out", out, "--work", work], out, work, root)
    check(m.returncode == 0, "eval/metrics.py 复算全过",
          m.stdout.strip().splitlines()[-2:] if m.stdout else m.stderr[-200:])

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "run.log"), "w", encoding="utf-8") as f:
        for name, rc, so, se in LOGS:
            f.write("argv: %s\nrc: %d\n%s%s\n---\n"
                    % (name, rc, scrub(so, out, work, root, proj),
                       scrub(se, out, work, root, proj)))
    journal(os.path.join(out, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成 LaTeX 项目（main.tex + references.bib）"},
        {"event": "pipeline", "detail": "init→index→verify→tex_lint→build_tex→emit→check"},
        {"event": "build", "detail": {"compiled": brep.get("compiled"),
                                      "verdict": brep.get("verdict"),
                                      "engine": brep.get("engine")}},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out)
    check(len(lines) >= 2, "产物快照写出", lines)


def negative_lint_broken(root):
    proj, _ = build_project(os.path.join(root, "broken"), broken=True)
    work = os.path.join(root, "broken_work")
    os.makedirs(work, exist_ok=True)
    proc = run([LINT, "--project", proj, "--main", "main.tex",
                "--out", os.path.join(work, "lint.json")])
    rep = json.load(open(os.path.join(work, "lint.json"), encoding="utf-8"))
    check(proc.returncode == 1 and rep.get("verdict") == "fail",
          "坏源码：tex_lint 判 fail 且退出 1", (proc.returncode, rep.get("verdict")))
    types = [e.get("type") for e in (rep.get("errors") or [])]
    check("unbalanced_braces" in types, "坏源码：报 unbalanced_braces", types)


def negative_fake_ok(root):
    """手写一份 status=ok 但没有真实 PDF 的 result.json，check 必须拒绝。"""
    proj, case_path = build_project(os.path.join(root, "fake"))
    work = os.path.join(root, "fake_work")
    out = os.path.join(root, "fake_out")
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    run([KERNEL, "init", "--case", case_path, "--out", work])
    shutil.copy(os.path.join(proj, "main.tex"), os.path.join(out, "main.tex"))
    fake = {
        "case_id": "synth-latex-selftest",
        "status": "ok",
        "artifact_path": "main.tex",
        "artifact_format": "tex",
        "limits": "",
        "uncertainty": [],
        "changes": [{"target": "main.tex", "type": "section", "before": "",
                     "after": "\\section{Results}", "reason": "add results section"}],
        "source_map": [{"claim": "control degradation", "value": "12.4",
                        "source_path": os.path.join(proj, "main.tex"),
                        "locator": "table row Control"}],
        "compile_record": {"compiled": False, "pdf": None, "passes": 0,
                           "errors_unresolved": 1},
        "lint": {"verdict": "pass", "errors": [], "warnings": []},
    }
    write_json(os.path.join(out, "result.json"), fake)
    proc = run([KERNEL, "check", "--out", out, "--contract", os.path.join(work, "contract.json")])
    check(proc.returncode == 1 and "FAIL" in proc.stdout,
          "假 ok：check 判 FAIL 且退出 1", proc.returncode)
    check("status=ok requires a real compiled PDF" in proc.stdout,
          "假 ok：拒绝原因写明需要真实编译", proc.stdout.strip().splitlines()[:4])


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="latex-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(root)
        negative_lint_broken(root)
        negative_fake_ok(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
