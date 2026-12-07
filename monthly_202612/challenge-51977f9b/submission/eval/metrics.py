#!/usr/bin/env python3
"""按 rubric 独立复算一次证据综合结果：不 import 被测脚本，只读产物。

  python3 eval/metrics.py
  python3 eval/metrics.py --out OUT [--corpus sources.json]

退出码：全部通过 0，否则 1。evidence 给出文件路径 + 字段名。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "examples", "_out", "positive")
REQUIRED = ("case_id", "status", "protocol", "protocol_sha256", "screening", "flow",
            "evidence_matrix", "sections", "uncertainty", "deliverables")
HOST_PREFIX = "/%s/" % "|".join(("Users", "home", "private"))  # 拼出来，避免包内出现主机绝对路径字面量
ABS_PATH = re.compile(r"(" + HOST_PREFIX + r"|[A-Za-z]:\\\\)")
KINDS = {"finding", "comparison", "inference", "conflict"}


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--corpus", default=None, help="可选：prepare 生成的 sources.json，用于复核段落哈希")
    a = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(a.out, "result.json")
    if not os.path.exists(res_path):
        add("result_exists", False, "%s 不存在（先跑 python3 examples/selftest.py）" % res_path)
        return report(checks)
    res = load(res_path)

    missing = [k for k in REQUIRED if k not in res]
    add("result_schema", not missing, "%s 缺字段=%s" % (res_path, missing or "无"))
    add("status_enum", res.get("status") in ("success", "partial", "failed", "blocked"),
        "%s:status=%r" % (res_path, res.get("status")))
    add("no_pipeline_errors", not (res.get("errors") or []),
        "%s:errors=%s" % (res_path, (res.get("errors") or [])[:3] or "none"))

    validation = load(os.path.join(a.out, "validation.json"), {}) or {}
    add("validation_passed",
        validation.get("passed") is True and not validation.get("errors"),
        "%s:passed=%s errors=%s" % (os.path.join(a.out, "validation.json"),
                                    validation.get("passed"), (validation.get("errors") or [])[:3]))

    flow = res.get("flow") or {}
    add("flow_closed", flow.get("closed") is True,
        "%s:flow=%s" % (res_path, json.dumps(flow, ensure_ascii=False)[:180]))
    add("flow_counts_consistent",
        flow.get("records_identified", 0) >= flow.get("included_records", 0) >= 0,
        "%s:flow.records_identified=%s included_records=%s"
        % (res_path, flow.get("records_identified"), flow.get("included_records")))

    screen = res.get("screening") or []
    bad_screen = [s.get("record_id") for s in screen
                  if not (s.get("title_abstract") and s.get("fulltext"))]
    add("screening_complete", bool(screen) and not bad_screen,
        "%s:screening=%d 条，题录/全文判定缺失=%s" % (res_path, len(screen), bad_screen[:3] or "none"))
    bad_sys = [s.get("record_id") for s in screen
               if s.get("fulltext") == "include" and not s.get("quality")]
    add("systematic_quality_present", not bad_sys,
        "%s:纳入全文但无质量评估的=%s" % (res_path, bad_sys[:3] or "none"))

    matrix = res.get("evidence_matrix") or []
    bad_matrix = [m for m in matrix
                  if not ((m.get("evidence") or {}).get("source_id")
                          and (m.get("evidence") or {}).get("locator")
                          and (m.get("evidence") or {}).get("quote")
                          and (m.get("evidence") or {}).get("sha256"))]
    add("evidence_matrix_complete", bool(matrix) and not bad_matrix,
        "%s:evidence_matrix=%d 条，缺 source/locator/quote/sha256 的=%d"
        % (res_path, len(matrix), len(bad_matrix)))

    sections = res.get("sections") or []
    bad_kind = [c.get("text") for s in sections for c in (s.get("claims") or [])
                if c.get("kind") not in KINDS]
    add("claim_kinds_valid", not bad_kind,
        "%s:sections[].claims[].kind 非法=%s" % (res_path, (bad_kind[:2] or "none")))

    proto = res.get("protocol") or {}
    add("protocol_echoed", bool(proto.get("question")) and bool(proto.get("criteria")),
        "%s:protocol 回显 question/criteria=%s" % (res_path, sorted(proto.keys())))
    add("protocol_hash_present", bool(res.get("protocol_sha256")),
        "%s:protocol_sha256=%s" % (res_path, str(res.get("protocol_sha256"))[:16]))

    deliverables = res.get("deliverables") or []
    missing_files = [d if isinstance(d, str) else (d.get("path") or d.get("name"))
                     for d in deliverables] if deliverables else []
    missing_files = [d for d in missing_files if d and not os.path.exists(os.path.join(a.out, d))]
    add("deliverables_on_disk", bool(deliverables) and not missing_files,
        "%s:deliverables=%s，磁盘缺失=%s" % (res_path, len(deliverables), missing_files or "none"))

    if a.corpus:
        src = load(a.corpus, {}) or {}
        frozen = {(p.get("source_id"), p.get("locator")): p.get("sha256")
                  for p in src.get("paragraphs") or []}
        mismatch = [m.get("claim") for m in matrix
                    if frozen.get(((m.get("evidence") or {}).get("source_id"),
                                   (m.get("evidence") or {}).get("locator")))
                    != (m.get("evidence") or {}).get("sha256")]
        add("evidence_hashes_match_corpus", not mismatch,
            "%s:evidence_matrix 中与 sources.json 段落哈希不一致的=%s"
            % (res_path, len(mismatch)))

    # 只扫"作者写的字段"：result.json.sources[] 是运行时的输入清单（含解析后的绝对路径），
    # 属于正常回显，不算把主机路径写进交付内容。
    authored = {k: v for k, v in res.items() if k not in ("sources", "deliverables")}
    hits = ABS_PATH.findall(json.dumps(authored, ensure_ascii=False))
    add("no_absolute_host_paths", not hits,
        "%s（排除 sources/deliverables 的输入回显）中出现的主机绝对路径前缀=%s"
        % (res_path, sorted(set(hits)) or "none"))

    return report(checks)


def report(checks):
    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in checks if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(checks) - len(failed), len(checks),
                              "；失败: %s" % ", ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
