#!/usr/bin/env python3
"""自测：1 正例 + 2 负例，真实执行 scripts/run_case.py 与 scripts/formula_check.py。

夹具在临时目录现场生成，全部是**合成**材料（不是真实论文）。
正例输出目录额外写 run.log、journal.jsonl、result_snapshot.sha。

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
RUN_CASE = os.path.join(ROOT, "scripts", "run_case.py")
FORMULA_CHECK = os.path.join(ROOT, "scripts", "formula_check.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "answer", "structured", "evidence", "uncertainty", "limits"]

TOTAL = 0
FAILS = []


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


def run_case(case_path, input_dir, work, out, root):
    proc = subprocess.run([sys.executable, RUN_CASE, "--dry-run", "--case", case_path,
                           "--input-dir", input_dir, "--work", work, "--out", out],
                          capture_output=True, text=True)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "run.log"), "w", encoding="utf-8") as f:
        f.write("argv: scripts/run_case.py --dry-run --case <case.json> --input-dir <in> "
                "--work <work> --out <out>\nrc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                % (proc.returncode, scrub(proc.stdout, out, root, input_dir),
                   scrub(proc.stderr, out, root, input_dir)))
    return proc


CASE = {
    "case_id": "synth-formula-selftest",
    "task": "合成夹具（非真实论文）：只解析式 (1) 与式 (2)，给出 LaTeX、符号表与推导骨架。",
    "synthetic": True,
    "output_contract": {"required": CONTRACT},
}

PAPER = """Synthetic test material (not a real paper, not an official case).
In Eq. (1), q_m is the maximum adsorption capacity in mg/g and K_L is the Langmuir constant in L/mg.
The equilibrium concentration C_e is measured in mg/L for this synthetic example.
"""

XML = """<?xml version="1.0" encoding="UTF-8"?>
<article xmlns:m="http://www.w3.org/1998/Math/MathML">
  <disp-formula id="eq1">
    <label>Eq. (1)</label>
    <m:math>
      <m:mrow>
        <m:msub><m:mi>q</m:mi><m:mi>e</m:mi></m:msub>
        <m:mo>=</m:mo>
        <m:mfrac>
          <m:mrow>
            <m:msub><m:mi>q</m:mi><m:mi>m</m:mi></m:msub>
            <m:msub><m:mi>K</m:mi><m:mi>L</m:mi></m:msub>
            <m:msub><m:mi>C</m:mi><m:mi>e</m:mi></m:msub>
          </m:mrow>
          <m:mrow>
            <m:mn>1</m:mn><m:mo>+</m:mo>
            <m:msub><m:mi>K</m:mi><m:mi>L</m:mi></m:msub>
            <m:msub><m:mi>C</m:mi><m:mi>e</m:mi></m:msub>
          </m:mrow>
        </m:mfrac>
      </m:mrow>
    </m:math>
  </disp-formula>
  <disp-formula id="eq2">
    <label>Eq. (2)</label>
    <m:math><m:msup><m:mi>x</m:mi><m:mn>2</m:mn></m:msup></m:math>
  </disp-formula>
</article>
"""


def build_positive(root):
    inp = os.path.join(root, "positive", "input")
    write_json(os.path.join(inp, "case.json"), CASE)
    write(os.path.join(inp, "materials", "paper.txt"), PAPER)
    write(os.path.join(inp, "artifacts", "source-formulas.xml"), XML)
    write(os.path.join(inp, "artifacts", "publisher-source.xml"), XML)
    return inp


def build_bad_case(root):
    inp = os.path.join(root, "bad_case", "input")
    write(os.path.join(inp, "case.json"), '{"case_id": "synth-bad-case", ')
    write(os.path.join(inp, "materials", "paper.txt"), PAPER)
    return inp


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="formula-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        # ---------------- 正例
        inp = build_positive(root)
        out = os.path.join(OUT, "positive")
        work = os.path.join(OUT, "positive_work")
        proc = run_case(os.path.join(inp, "case.json"), inp, work, out, root)
        print((proc.stdout or "").strip() or "(stdout 为空)")
        rp = os.path.join(out, "result.json")
        check(os.path.exists(rp), "正例 result.json 已生成", rp)
        res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
        check(proc.returncode == 0, "正例退出码=0", proc.returncode)
        check(res.get("case_id") == "synth-formula-selftest", "case_id 原样回填",
              res.get("case_id"))
        missing = [k for k in CONTRACT if k not in res]
        check(not missing, "契约字段一个不缺", missing)
        check(res.get("status") in {"ok", "partial", "blocked", "refused"},
              "status 取枚举值", res.get("status"))
        check(bool(res.get("evidence")), "evidence 非空", type(res.get("evidence")).__name__)

        formulas = ((res.get("structured") or {}).get("formulas") or [])
        check(len(formulas) == 2, "两处公式都抽到（重叠 XML 不重复）", len(formulas))
        by_id = {f.get("id"): f for f in formulas}
        st = (by_id.get("eq1") or {}).get("structure") or {}
        check(st.get("fractions") == 1 and st.get("subscripts") == 6,
              "式(1) 结构计数正确（1 分式 / 6 下标）", st)
        check(((by_id.get("eq2") or {}).get("structure") or {}).get("superscripts") == 1,
              "式(2) 上标计数=1", (by_id.get("eq2") or {}).get("structure"))

        fc = json.load(open(os.path.join(out, "formula_check.json"), encoding="utf-8")) \
            if os.path.exists(os.path.join(out, "formula_check.json")) else {}
        check(fc.get("verdict") == "pass", "正例 formula_check verdict=pass", fc.get("verdict"))

        m = subprocess.run([sys.executable, METRICS, "--out", out, "--case", inp],
                           capture_output=True, text=True)
        check(m.returncode == 0, "eval/metrics.py 复算全过", m.stdout.strip().splitlines()[-2:])

        # ---------------- 负例 1：case.json 截断
        inp_b = build_bad_case(root)
        out_b = os.path.join(OUT, "neg_bad_case")
        work_b = os.path.join(OUT, "neg_bad_case_work")
        proc_b = run_case(os.path.join(inp_b, "case.json"), inp_b, work_b, out_b, root)
        print((proc_b.stdout or "").strip() or "(stdout 为空)")
        res_b = json.load(open(os.path.join(out_b, "result.json"), encoding="utf-8")) \
            if os.path.exists(os.path.join(out_b, "result.json")) else {}
        check(res_b.get("status") in {"partial", "blocked"},
              "负例1 status 降级（partial/blocked）", res_b.get("status"))
        check("case.json" in str(res_b.get("limits")),
              "负例1 拒绝原因写明 case.json 解析失败", repr(res_b.get("limits"))[:140])
        fs_b = (res_b.get("structured") or {}).get("formulas") or []
        check(all(not str(f.get("latex") or "").strip() for f in fs_b),
              "负例1 未产出 LaTeX（只标 insufficient_evidence）",
              [f.get("status") for f in fs_b])

        # ---------------- 负例 2：LaTeX 括号不平衡
        neg = os.path.join(OUT, "neg_unbalanced")
        write_json(os.path.join(neg, "symbols.json"), {"symbols": [
            {"symbol": "q", "meaning": "heat", "unit": "J", "range": None,
             "definition_status": "unknown", "note": "synthetic"},
        ]})
        write_json(os.path.join(neg, "derivations.json"), {"derivations": []})
        write(os.path.join(neg, "corpus.txt"), "synthetic corpus for formula_check\n")
        write_json(os.path.join(neg, "formulas.json"), {"formulas": [{
            "id": "F1", "status": "transcribed", "latex": "\\frac{q}{1",
            "source": {"path": "materials/x.txt", "locator": "line 1"},
            "symbols": ["q"]}]})
        write_json(os.path.join(neg, "numerics.json"), {"numeric_checks": []})
        proc_c = subprocess.run(
            [sys.executable, FORMULA_CHECK,
             "--formulas", os.path.join(neg, "formulas.json"),
             "--symbols", os.path.join(neg, "symbols.json"),
             "--derivations", os.path.join(neg, "derivations.json"),
             "--numerics", os.path.join(neg, "numerics.json"),
             "--corpus", os.path.join(neg, "corpus.txt"),
             "--out", os.path.join(neg, "report.json")],
            capture_output=True, text=True)
        rep = json.load(open(os.path.join(neg, "report.json"), encoding="utf-8")) \
            if os.path.exists(os.path.join(neg, "report.json")) else {}
        check(proc_c.returncode != 0, "负例2 formula_check 退出码非 0", proc_c.returncode)
        check(rep.get("verdict") == "review", "负例2 verdict=review", rep.get("verdict"))
        check(any("unbalanced" in e for e in (rep.get("errors") or [])),
              "负例2 拒绝原因=delimiter_unbalanced", (rep.get("errors") or [])[:2])

        # ---------------- 三件套
        with open(os.path.join(out, "journal.jsonl"), "w", encoding="utf-8") as f:
            for e in ({"event": "fixture_built", "detail": "合成 MathML + 纯文本材料"},
                      {"event": "entry_run", "detail": {"argv": ["scripts/run_case.py",
                                                                 "--dry-run"], "rc": proc.returncode}},
                      {"event": "formula_check", "detail": {"verdict": fc.get("verdict")}},
                      {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}}):
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        lines = []
        for name in ("result.json", "formula_check.json", "quote_check.json"):
            p = os.path.join(out, name)
            if os.path.exists(p):
                lines.append("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), name))
        with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        check(len(lines) >= 2, "三件证据齐全（run.log/journal/sha）", sorted(os.listdir(out)))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
