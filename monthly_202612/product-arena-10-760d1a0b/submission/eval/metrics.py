#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 rubric 独立复算一次知识图谱运行的产物，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <输出目录> [--case <输入目录>]

只读产物与输入，不 import 被测脚本、不联网、不改任何文件。
度数排序、跨文献同名标签、CSV 行数都从产物里的 nodes/edges 重新算一遍，
再与 queries 里记录的答案对照，避免"答案自己证明自己"。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

STATUS = {"success", "partial", "blocked", "failed"}
DECISIONS = {"not_merged", "merged"}
TEXT_EXT = {".md", ".txt", ".json", ".csv", ".tex"}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def normalize(text):
    return " ".join(str(text or "").split())


def material_text(case_dir):
    chunks = []
    for root, dirs, files in os.walk(case_dir or "."):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() not in TEXT_EXT:
                continue
            try:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    chunks.append(f.read())
            except OSError:
                continue
    return normalize("\n".join(chunks))


def expected_contract(case_dir):
    path = os.path.join(case_dir or "", "case.json")
    if not os.path.exists(path):
        return []
    try:
        case = load_json(path)
    except (OSError, json.JSONDecodeError):
        return []
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if isinstance(contract, list):
        return [x for x in contract if isinstance(x, str)]
    if isinstance(contract, dict):
        for key in ("required", "fields", "properties"):
            val = contract.get(key)
            if isinstance(val, list) and val:
                return [x for x in val if isinstance(x, str)]
            if isinstance(val, dict) and val:
                return list(val.keys())
    return []


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="run_case.py 的输出目录")
    ap.add_argument("--case", default=None, help="输入目录（用于核对契约与引文）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(args.out, "result.json")
    result = load_json(res_path) if os.path.exists(res_path) else {}
    add("G01_result_exists", bool(result),
        "%s %s" % (res_path, "存在且可解析" if result else "缺失或为空"))

    status = result.get("status")
    add("G10_status_enum", status in STATUS, "result.json:status=%r" % (status,))

    text = json.dumps(result, ensure_ascii=False)
    bad_paths = [p for p in ("/Users/", "/home/", "C:\\\\Users", "C:/Users") if p in text]
    add("G09_no_absolute_paths", not bad_paths, "result.json 命中绝对路径=%r" % (bad_paths,))

    graph = result.get("graph") or {}
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    metrics = result.get("metrics") or {}

    if status == "blocked":
        add("G02_contract_complete",
            (result.get("contract_check") or {}).get("missing") == [],
            "contract_check.missing=%r" % ((result.get("contract_check") or {}).get("missing"),))
        add("G03_graph_anchored", not nodes and not edges,
            "status=blocked 时 nodes=%d edges=%d（应为 0，不得凭空建图）"
            % (len(nodes), len(edges)))
        add("G08_status_honest",
            not nodes and "未读取到任何论文段落" in str(result.get("answer") or ""),
            "answer[:50]=%r nodes=%d" % (str(result.get("answer"))[:50], len(nodes)))
        _print(checks)
        return 1 if any(not c["pass"] for c in checks) else 0

    required = expected_contract(args.case) or (result.get("contract_check") or {}).get("required") or []
    missing = [f for f in required if f not in result]
    cc_missing = (result.get("contract_check") or {}).get("missing")
    add("G02_contract_complete", required and not missing and cc_missing == [],
        "期望字段=%d 实际缺失=%r contract_check.missing=%r"
        % (len(required), missing, cc_missing))

    source = material_text(args.case) if args.case else ""
    node_ids = {n.get("node_id") for n in nodes}
    anchor_bad = []
    for n in nodes:
        for key in ("node_id", "label", "type", "source_id"):
            if not str(n.get(key) or "").strip():
                anchor_bad.append("%s 缺 %s" % (n.get("node_id"), key))
        ev = (n.get("evidence") or [{}])[0]
        quote = str(ev.get("quote") or "").strip()
        if not str(ev.get("paragraph_id") or "").strip():
            anchor_bad.append("%s 证据缺 paragraph_id" % n.get("node_id"))
        if not quote:
            anchor_bad.append("%s 证据缺 quote" % n.get("node_id"))
        elif source and normalize(quote) not in source:
            anchor_bad.append("%s quote 未在材料中检索到" % n.get("node_id"))
    for e in edges:
        if e.get("source") not in node_ids or e.get("target") not in node_ids:
            anchor_bad.append("%s 端点不在节点表" % e.get("edge_id"))
        if not str(e.get("paragraph_id") or "").strip():
            anchor_bad.append("%s 缺 paragraph_id" % e.get("edge_id"))
        quote = str(e.get("quote") or "").strip()
        if not quote:
            anchor_bad.append("%s 缺 quote" % e.get("edge_id"))
        elif source and normalize(quote) not in source:
            anchor_bad.append("%s quote 未在材料中检索到" % e.get("edge_id"))
    add("G03_graph_anchored", bool(nodes) and bool(edges) and not anchor_bad,
        "nodes=%d edges=%d 异常=%s" % (len(nodes), len(edges), anchor_bad[:4]))

    degree = {nid: 0 for nid in node_ids}
    for e in edges:
        for end in (e.get("source"), e.get("target")):
            if end in degree:
                degree[end] += 1
    q1 = next((q for q in (result.get("queries") or [])
               if q.get("type") == "degree_ranking"), {})
    reported = {r.get("node_id"): r.get("degree") for r in (q1.get("result") or [])}
    degree_bad = [nid for nid in reported if nid not in degree or degree[nid] != reported[nid]]
    order = [r.get("degree") or 0 for r in (q1.get("result") or [])]
    add("G04_degree_ranking_recomputed",
        q1.get("executed") is True and bool(reported) and not degree_bad
        and order == sorted(order, reverse=True)
        and max(order or [0]) == max(degree.values() or [0]),
        "Q1 条数=%d 不一致=%r 排序=%r 实际最大度=%r"
        % (len(reported), degree_bad[:4], order, max(degree.values() or [0])))

    by_label = {}
    for n in nodes:
        by_label.setdefault(n.get("normalized") or normalize(n.get("label")).lower(), set()).add(
            n.get("source_id"))
    shared = {k for k, v in by_label.items() if len(v) >= 2}
    q2 = next((q for q in (result.get("queries") or [])
               if q.get("type") == "cross_source_shared_labels"), {})
    got = {r.get("normalized") for r in (q2.get("result") or [])}
    add("G05_shared_labels_recomputed",
        q2.get("executed") is True and got == shared
        and all(r.get("merged") is False for r in (q2.get("result") or [])),
        "Q2 记录=%r 独立重算=%r" % (sorted(got), sorted(shared)))

    aliases = result.get("alias_decisions") or []
    alias_bad = []
    for a in aliases:
        if not str(a.get("alias_id") or "").strip():
            alias_bad.append("缺 alias_id")
        if len(a.get("labels") or []) < 2:
            alias_bad.append("%s labels<2" % a.get("alias_id"))
        if a.get("decision") not in DECISIONS:
            alias_bad.append("%s decision=%r" % (a.get("alias_id"), a.get("decision")))
        if not str(a.get("reason") or "").strip():
            alias_bad.append("%s 缺 reason" % a.get("alias_id"))
        for nid in a.get("nodes") or []:
            if nid not in node_ids:
                alias_bad.append("%s 节点 %r 不存在" % (a.get("alias_id"), nid))
    add("G06_alias_decisions_wellformed",
        len(aliases) == metrics.get("alias_candidates") and not alias_bad,
        "别名判定=%d metrics=%r 异常=%s"
        % (len(aliases), metrics.get("alias_candidates"), alias_bad[:4]))

    integrity = result.get("integrity") or {}
    issues = integrity.get("issues") or []
    issue_bad = [i for i in issues if not str(i.get("type") or "").strip()
                 or not isinstance(i.get("items"), list)]
    totals = integrity.get("totals") or {}
    add("G07_integrity_consistent",
        isinstance(integrity.get("pass"), bool) and not issue_bad
        and totals.get("nodes") == len(nodes) and totals.get("edges") == len(edges)
        and metrics.get("nodes") == len(nodes) and metrics.get("edges") == len(edges)
        and (not integrity.get("pass") or not integrity.get("blocking")),
        "integrity.pass=%r totals=%r metrics=%r 异常=%s"
        % (integrity.get("pass"), totals, {"nodes": metrics.get("nodes"),
                                           "edges": metrics.get("edges")}, issue_bad[:3]))

    queries = result.get("queries") or []
    docs = result.get("sources") or []
    limits = str(result.get("limits") or "")
    honest_bad = []
    if not all(q.get("executed") is True for q in queries):
        honest_bad.append("存在未执行的查询被列进结果")
    if status == "success":
        if len(docs) < 2 or not nodes or len(queries) < 3:
            honest_bad.append("success 但 docs=%d nodes=%d queries=%d"
                              % (len(docs), len(nodes), len(queries)))
        if not (result.get("audit") or {}).get("pass"):
            honest_bad.append("success 但 audit.pass=%r" % ((result.get("audit") or {}).get("pass"),))
    elif status == "partial":
        if not limits.strip():
            honest_bad.append("partial 但 limits 为空")
        if len(docs) >= 2 and docs and "仅解析到" in limits:
            honest_bad.append("多篇材料却写了单篇限制")
    add("G08_status_honest", not honest_bad,
        "status=%r docs=%d nodes=%d queries=%d limits[:60]=%r 异常=%s"
        % (status, len(docs), len(nodes), len(queries), limits[:60], honest_bad[:3]))

    audit = result.get("audit") or {}
    add("G11_audit_recorded",
        isinstance(audit, dict) and "pass" in audit and isinstance(audit.get("checks"), list),
        "audit.pass=%r checks=%d" % (audit.get("pass"), len(audit.get("checks") or [])))

    np_csv = os.path.join(args.out, "nodes.csv")
    ep_csv = os.path.join(args.out, "edges.csv")
    csv_bad = []
    if not os.path.exists(np_csv) or not os.path.exists(ep_csv):
        csv_bad.append("nodes.csv 或 edges.csv 缺失")
    else:
        with open(np_csv, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        if len(rows) != len(nodes):
            csv_bad.append("nodes.csv 行数=%d 期望=%d" % (len(rows), len(nodes)))
        ids = {r.get("node_id") for r in rows}
        if not ids <= node_ids:
            csv_bad.append("nodes.csv 含 JSON 里没有的 node_id")
        with open(ep_csv, encoding="utf-8", newline="") as f:
            erows = list(csv.DictReader(f))
        if len(erows) != len(edges):
            csv_bad.append("edges.csv 行数=%d 期望=%d" % (len(erows), len(edges)))
    kg = os.path.join(args.out, "knowledge_graph.json")
    if not os.path.exists(kg):
        csv_bad.append("knowledge_graph.json 缺失")
    else:
        data = load_json(kg)
        if len(data.get("nodes") or []) != len(nodes) or len(data.get("edges") or []) != len(edges):
            csv_bad.append("knowledge_graph.json 与 result.json 的节点/边数不一致")
    add("G12_exports_match", not csv_bad, "异常=%s" % (csv_bad[:4],))

    _print(checks)
    return 1 if any(not c["pass"] for c in checks) else 0


def _print(checks):
    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                               ("；失败: " + ", ".join(failed)) if failed else ""))
    print(json.dumps({"checks": checks, "all_pass": not failed}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
