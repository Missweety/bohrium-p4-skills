#!/usr/bin/env python3
"""自测：1 正例 + 2 负例，真实执行 scripts/run_case.py，不 mock 入口。

夹具在临时目录现场生成，全部是**合成**文档（不是真实论文）。
正例输出目录额外写 run.log、journal.jsonl、result_snapshot.sha。

    python3 examples/selftest.py

打印 "N 项断言，M 项失败"；有失败返回 1。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "answer", "fields", "comparison",
            "sources", "uncertainty", "limits", "change_log"]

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


def run(argv, out_dir=None, root=None):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        for p in (out_dir, root):
            if p:
                pass
        def scrub(s):
            s = s.replace(out_dir, "<out>")
            return s.replace(root, "<tmp>") if root else s
        with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
            f.write("argv: scripts/run_case.py --input <in> --output <out> --work <work>\n"
                    "rc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                    % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    return proc


def build_positive(root):
    inp = os.path.join(root, "positive", "input")
    write_json(os.path.join(inp, "case.json"), {
        "case_id": "synth-multidoc-selftest",
        "task": "合成夹具（非真实论文）：多篇文献同一字段表的比较。",
        "output_contract": {"required": CONTRACT},
    })
    write_json(os.path.join(inp, "target-fields.json"), {"fields": [
        {"field_id": "adsorbent", "description": "adsorbent material used"},
        {"field_id": "removal_efficiency", "description": "removal efficiency percent"},
        {"field_id": "ph", "description": "solution pH"},
    ]})
    write_json(os.path.join(inp, "comparison-workorder.json"), {
        "workorder_id": "synth-wo-selftest",
        "research_question": "合成夹具：吸附性能字段的多篇比较（非真实研究）",
        "documents": [
            {"source_document_id": "DOC-A", "file": "docA.md"},
            {"source_document_id": "DOC-B", "file": "docB.md"},
        ],
    })
    write(os.path.join(inp, "docA.md"),
          "# Synthetic Document A (not a real paper)\n\n"
          "Rice husk biochar was used as the adsorbent in this synthetic fixture.\n\n"
          "The removal efficiency was 91.2 % at room temperature.\n\n"
          "All experiments were performed at pH 6.5 with a contact time of 120 min.\n")
    write(os.path.join(inp, "docB.md"),
          "# Synthetic Document B (not a real paper)\n\n"
          "Activated carbon was used as the adsorbent in this synthetic fixture.\n\n"
          "The removal efficiency was 78.4 % at room temperature.\n\n"
          "All experiments were performed at pH 5.0 with a contact time of 90 min.\n")
    return inp


def build_no_document(root):
    inp = os.path.join(root, "neg_no_doc", "input")
    os.makedirs(inp, exist_ok=True)
    write_json(os.path.join(inp, "case.json"),
               {"case_id": "synth-empty", "output_contract": {"required": CONTRACT}})
    return inp


def build_no_field_table(root):
    inp = os.path.join(root, "neg_no_fields", "input")
    write_json(os.path.join(inp, "case.json"),
               {"case_id": "synth-no-fieldtable", "output_contract": {"required": CONTRACT}})
    write(os.path.join(inp, "docA.md"),
          "# Synthetic Document A (not a real paper)\n\n"
          "Rice husk biochar was used as the adsorbent in this synthetic fixture.\n")
    return inp


def loose(text):
    return re.sub(r"\s+", "", (text or "")).lower()


def positive(inp, root):
    out = os.path.join(OUT, "positive")
    if os.path.isdir(out):
        shutil.rmtree(out)
    work = os.path.join(OUT, "positive_work")
    proc = run([ENTRY, "--input", inp, "--output", out, "--work", work], out, root)
    print(proc.stdout.strip() or "(stdout 为空)")

    rp = os.path.join(out, "result.json")
    check(os.path.exists(rp), "正例 result.json 已生成", rp)
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(proc.returncode == 0, "正例退出码=0", proc.returncode)
    check(res.get("case_id") == "synth-multidoc-selftest", "case_id 原样回填",
          res.get("case_id"))
    check(res.get("status") in {"success", "partial"}, "status 取 success/partial",
          res.get("status"))
    cc = res.get("contract_check") or {}
    check(cc.get("missing") == [], "契约必填字段一个不缺", cc.get("missing"))

    comp = res.get("comparison") or {}
    docs = [d.get("source_document_id") for d in (comp.get("documents") or [])]
    check(docs == ["DOC-A", "DOC-B"], "两篇文档都按工作单抽取", docs)

    rows = comp.get("rows") or []
    check(len(rows) == 3, "比较矩阵每个字段一行", len(rows))
    both = [r for r in rows if set((r.get("cells") or {}).keys()) == {"DOC-A", "DOC-B"}]
    check(len(both) == 3, "每行两个文档都有单元格", [sorted((r.get("cells") or {})) for r in rows])
    check(all(r.get("relation") for r in rows), "每行给出 relation 判定",
          [r.get("relation") for r in rows])

    csv_path = os.path.join(out, "comparison_matrix.csv")
    check(os.path.exists(csv_path), "comparison_matrix.csv 已生成", csv_path)
    header = open(csv_path, encoding="utf-8").readline().strip() if os.path.exists(csv_path) else ""
    check("DOC-A.value" in header and "DOC-B.value" in header,
          "矩阵 CSV 含两文档取值列", header)

    bad_quote = []
    for cell in [c for r in rows for c in (r.get("cells") or {}).values()]:
        if cell.get("status") != "reported":
            continue
        if not str(cell.get("paragraph_id") or "").strip() or not str(cell.get("quote") or "").strip():
            bad_quote.append(cell)
            continue
        val = cell.get("value")
        if val and loose(str(val)) not in loose(cell.get("quote")):
            bad_quote.append({"value": val, "quote": cell.get("quote")})
    check(not bad_quote, "reported 单元格都有锚点且取值逐字在引文里", bad_quote[:2])

    check(bool(str(res.get("limits") or "").strip()) or res.get("status") == "success",
          "partial 时 limits 写明边界", repr(res.get("limits"))[:120])

    m = subprocess.run([sys.executable, METRICS, "--out", out, "--case", inp],
                       capture_output=True, text=True)
    check(m.returncode == 0, "eval/metrics.py 复算全过", m.stdout.strip().splitlines()[-2:])

    journal(os.path.join(out, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成文档 DOC-A/DOC-B + 工作单 + 字段表"},
        {"event": "entry_run", "detail": {"argv": ["scripts/run_case.py", "--input", "<in>",
                                                   "--output", "<out>", "--work", "<work>"],
                                          "rc": proc.returncode}},
        {"event": "status", "detail": res.get("status")},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out)
    check(any("result.json" in x for x in lines), "结果快照写出", lines)
    return res


def snapshot(out):
    lines = []
    for name in ("result.json", "comparison_matrix.csv"):
        p = os.path.join(out, name)
        if os.path.exists(p):
            lines.append("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), name))
    with open(os.path.join(out, "result_snapshot.sha"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def journal(path, events):
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def negative(inp, name, code, expect_status, matrix_must_be_absent=True):
    out = os.path.join(OUT, name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    work = os.path.join(OUT, name + "_work")
    proc = run([ENTRY, "--input", inp, "--output", out, "--work", work])
    print(proc.stdout.strip() or "(stdout 为空)")
    rp = os.path.join(out, "result.json")
    check(os.path.exists(rp), "%s result.json 已写出" % name, rp)
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(res.get("status") in expect_status, "%s status=%r" % (name, res.get("status")),
          res.get("status"))
    text = json.dumps(res, ensure_ascii=False)
    check(code in text, "%s 拒绝原因含 %s" % (name, code), code)
    if matrix_must_be_absent:
        check(not os.path.exists(os.path.join(out, "comparison_matrix.csv")),
              "%s 未生成比较矩阵" % name, sorted(os.listdir(out)))
    else:
        rows = ((res.get("comparison") or {}).get("rows")) or []
        check(not rows, "%s 比较矩阵为空（不凭空造单元格）" % name, len(rows))
    return res


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="multidoc-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(build_positive(root), root)
        negative(build_no_document(root), "neg_no_doc", "no readable document", {"failed"})
        res = negative(build_no_field_table(root), "neg_no_fields",
                       "target fields not found", {"partial"}, matrix_must_be_absent=False)
        check(((res.get("fields") or {}).get("status")) == "extraction_failed",
              "字段表缺失时字段抽取标 extraction_failed",
              (res.get("fields") or {}).get("status"))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
