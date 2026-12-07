#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：1 正例 + 2 负例，全部真实执行 scripts/run_case.py，不 mock 入口。

夹具在临时目录现场生成，两篇材料是**合成**短文（不是任何真实论文）。
正例输出目录额外写 run.log、journal.jsonl、result_snapshot.sha 三件证据。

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
ENTRY = os.path.join(ROOT, "scripts", "run_case.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
CONTRACT = ["case_id", "status", "answer", "graph", "queries", "alias_decisions",
            "integrity", "evidence", "sources", "uncertainty", "limits", "change_log"]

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


def run(argv, out_dir=None, *scrub_paths):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
            f.write("argv: scripts/run_case.py --input <in> --output <out> --work <work>\n"
                    "rc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                    % (proc.returncode, scrub(proc.stdout, *scrub_paths),
                       scrub(proc.stderr, *scrub_paths)))
    return proc


def case_json(case_id):
    return {"case_id": case_id,
            "task": "合成夹具（非真实文献）：两篇短文构建知识图谱并执行查询。",
            "synthetic": True,
            "output_contract": {"required": CONTRACT}}


def build_positive(root):
    inp = os.path.join(root, "positive", "input")
    write_json(os.path.join(inp, "case.json"), case_json("synth-graph-selftest"))
    write(os.path.join(inp, "primary-material.md"), (
        "# Primary synthetic material (not a real paper)\n\n"
        "The Langmuir model was fitted to caffeine adsorption on coffee biochar at pH 6 "
        "and 22 C in this synthetic fixture.\n\n"
        "The maximum adsorption capacity of the coffee biochar was 88 mg/g under those "
        "synthetic conditions.\n\n"
        "The Langmuir model gave a better fit than the Freundlich model for this "
        "synthetic isotherm.\n"))
    write(os.path.join(inp, "secondary-material.md"), (
        "# Secondary synthetic material (not a real paper)\n\n"
        "A Langmuir model was compared with a Freundlich model for caffeine uptake on "
        "rice-husk biochar at pH 4.\n\n"
        "The maximum adsorption capacity of the rice-husk biochar was 132 mg/g in the "
        "synthetic comparison.\n\n"
        "The Langmuir model again described the synthetic isotherm better than the "
        "Freundlich model.\n"))
    return inp


def build_empty(root):
    inp = os.path.join(root, "neg_empty", "input")
    write_json(os.path.join(inp, "case.json"), case_json("synth-empty"))
    return inp


def build_single(root):
    inp = os.path.join(root, "neg_single", "input")
    write_json(os.path.join(inp, "case.json"), case_json("synth-single"))
    write(os.path.join(inp, "primary-material.md"), (
        "# Primary synthetic material (not a real paper)\n\n"
        "The Langmuir model was fitted to caffeine adsorption on coffee biochar at pH 6 "
        "and 22 C in this synthetic fixture.\n\n"
        "The maximum adsorption capacity of the coffee biochar was 88 mg/g under those "
        "synthetic conditions.\n"))
    return inp


def snapshot(out):
    lines = []
    for name in ("result.json", "knowledge_graph.json", "nodes.csv", "edges.csv"):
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
    check(res.get("case_id") == "synth-graph-selftest", "case_id 原样回填", res.get("case_id"))
    check(res.get("status") == "success", "两篇材料齐全时 status=success", res.get("status"))
    cc = res.get("contract_check") or {}
    check(cc.get("missing") == [], "契约必填字段一个不缺", cc.get("missing"))

    graph = res.get("graph") or {}
    nodes, edges = graph.get("nodes") or [], graph.get("edges") or []
    check(len(nodes) >= 6, "抽到节点（≥6）", len(nodes))
    check(len(edges) >= 4, "抽到边（≥4）", len(edges))
    check(len(res.get("sources") or []) == 2, "两篇材料都进 sources",
          [s.get("source_id") for s in (res.get("sources") or [])])

    node_ids = {n.get("node_id") for n in nodes}
    check(all(e.get("source") in node_ids and e.get("target") in node_ids for e in edges),
          "所有边端点都在节点表内", [e.get("edge_id") for e in edges
                                     if e.get("source") not in node_ids
                                     or e.get("target") not in node_ids])
    anchored = [n for n in nodes
                if (n.get("evidence") or [{}])[0].get("paragraph_id")
                and (n.get("evidence") or [{}])[0].get("quote")]
    check(len(anchored) == len(nodes), "每个节点都带段落锚点与逐字引文",
          len(nodes) - len(anchored))

    queries = res.get("queries") or []
    types = [q.get("type") for q in queries]
    check(len(queries) >= 3 and all(q.get("executed") is True for q in queries),
          "≥3 条查询真实执行", [(q.get("query_id"), q.get("executed")) for q in queries])
    for want in ("degree_ranking", "cross_source_shared_labels", "condition_listing",
                 "conflict_check"):
        check(want in types, "查询类型 %s 存在" % want, types)

    degree = {nid: 0 for nid in node_ids}
    for e in edges:
        for end in (e.get("source"), e.get("target")):
            if end in degree:
                degree[end] += 1
    q1 = next((q for q in queries if q.get("type") == "degree_ranking"), {})
    reported = {r.get("node_id"): r.get("degree") for r in (q1.get("result") or [])}
    check(reported and all(degree.get(k) == v for k, v in reported.items()),
          "度排序与图上实际度数一致",
          [(k, v, degree.get(k)) for k, v in reported.items() if degree.get(k) != v])

    shared = [a for a in (res.get("alias_decisions") or [])]
    check(all(a.get("decision") == "not_merged" for a in shared),
          "跨文献同名一律 not_merged", [a.get("decision") for a in shared])
    check(len(shared) == (res.get("metrics") or {}).get("alias_candidates"),
          "别名判定条数与 metrics 一致",
          (len(shared), (res.get("metrics") or {}).get("alias_candidates")))

    integ = res.get("integrity") or {}
    check(isinstance(integ.get("pass"), bool) and not (integ.get("blocking") or []),
          "完整性无 blocking", integ.get("blocking"))
    check((res.get("audit") or {}).get("pass") is True, "独立复核 audit.pass=True",
          (res.get("audit") or {}).get("errors"))

    for name in ("knowledge_graph.json", "nodes.csv", "edges.csv"):
        path = os.path.join(out, name)
        check(os.path.exists(path) and os.path.getsize(path) > 0, "导出 %s 非空" % name, path)

    m = subprocess.run([sys.executable, METRICS, "--out", out, "--case", inp],
                       capture_output=True, text=True)
    check(m.returncode == 0, "eval/metrics.py 复算全过",
          m.stdout.strip().splitlines()[-2:] if m.stdout else m.stderr[-200:])

    journal(os.path.join(out, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成两篇材料，各 3 段，含 Langmuir/Freundlich/pH"},
        {"event": "entry_run", "detail": {"argv": ["scripts/run_case.py", "--input", "<in>",
                                                   "--output", "<out>", "--work", "<work>"],
                                          "rc": proc.returncode}},
        {"event": "counts", "detail": res.get("metrics")},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out)
    check(len(lines) == 4, "四份产物快照写出", lines)


def negative(inp, name, want_status, phrase, extra=None):
    out = os.path.join(OUT, name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    work = os.path.join(OUT, name + "_work")
    proc = run([ENTRY, "--input", inp, "--output", out, "--work", work])
    print(proc.stdout.strip() or "(stdout 为空)")
    rp = os.path.join(out, "result.json")
    check(os.path.exists(rp), "%s result.json 已写出（不静默失败）" % name, rp)
    res = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(res.get("status") == want_status, "%s status=%s" % (name, want_status),
          res.get("status"))
    check(phrase in json.dumps(res, ensure_ascii=False),
          "%s 拒绝原因含「%s」" % (name, phrase), phrase)
    if extra:
        extra(res)


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="kgraph-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(build_positive(root), root)
        negative(build_empty(root), "neg_empty", "blocked", "未读取到任何论文段落",
                 lambda res: check(
                     not ((res.get("graph") or {}).get("nodes") or []),
                     "空输入不凭空建图",
                     len(((res.get("graph") or {}).get("nodes") or []))))
        negative(build_single(root), "neg_single", "partial", "仅解析到 1 篇材料",
                 lambda res: check(
                     len(res.get("sources") or []) == 1
                     and not (res.get("alias_decisions") or []),
                     "单篇材料：无跨文献别名判定",
                     (len(res.get("sources") or []), len(res.get("alias_decisions") or []))))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
