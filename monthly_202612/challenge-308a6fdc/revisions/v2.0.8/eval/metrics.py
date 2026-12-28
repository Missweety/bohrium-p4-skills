#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 rubric 独立复算一次写作运行的产物，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <输出目录> --work <work 目录>

只读产物与语料，不 import 被测脚本、不联网、不改任何文件。
数字可追溯性、契约字段、状态与审计的一致性都重新算一遍：
  * 从 corpus.txt 重算"语料里出现过的数值集合"；
  * 从 manuscript.md 重算"正文里出现的数值集合"；
  * 与 source_map 的 value 对照，任何一边查不到就判失败。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

STATUSES = {"ok", "success", "partial", "blocked", "refused"}
REF_HEADINGS = {"references", "reference", "bibliography", "works cited", "参考文献"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:\s?[%‰])?")
CITE_RE = re.compile(r"(\[[0-9,\s\-–]+\]|\\cite\{[^}]+\})")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
STRUCT_RE = re.compile(r"(?i)^\s*(figure|fig\.|table|图|表)\s*\d+[.:：]?")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def num_values(text):
    vals = set()
    for m in NUM_RE.finditer(text or ""):
        raw = m.group(0).replace("%", "").replace("‰", "").replace(",", "").strip()
        try:
            vals.add(round(float(raw), 10))
        except ValueError:
            continue
    return vals


def body_text(text):
    """去掉引用标记、参考文献区、图表题注行与标题，只留事实性正文。"""
    kept, in_refs = [], False
    for line in CITE_RE.sub(" ", text or "").splitlines():
        m = HEADING_RE.match(line)
        if m:
            in_refs = m.group(2).strip().lower() in REF_HEADINGS
            continue
        if in_refs or STRUCT_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="emit 的输出目录")
    ap.add_argument("--work", default=None, help="work 目录（contract.json / corpus.txt）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    res_path = os.path.join(args.out, "result.json")
    result = load_json(res_path) if os.path.exists(res_path) else {}
    add("W01_result_exists", bool(result),
        "%s %s" % (res_path, "存在且可解析" if result else "缺失或为空"))

    status = result.get("status")
    add("W09_status_enum", status in STATUSES, "result.json:status=%r" % (status,))

    text = json.dumps(result, ensure_ascii=False)
    bad_paths = [p for p in ("/Users/", "/home/", "C:\\\\Users", "C:/Users") if p in text]
    add("W08_no_absolute_paths", not bad_paths, "result.json 命中绝对路径=%r" % (bad_paths,))

    work = args.work or os.path.dirname(args.out)
    contract_path = os.path.join(work, "contract.json")
    fields = []
    if os.path.exists(contract_path):
        c = load_json(contract_path)
        contract = c.get("contract", c)
        if isinstance(contract, list):
            fields = [x for x in contract if isinstance(x, str)]
        elif isinstance(contract, dict):
            for key in ("fields", "required"):
                if isinstance(contract.get(key), list):
                    fields = [x for x in contract[key] if isinstance(x, str)]
                    break
            else:
                fields = [k for k in contract if k not in ("case_id", "task", "materials")]
            fields = c.get("contract_fields") or fields
    missing = [f for f in fields if f not in result]
    add("W02_contract_complete", bool(fields) and not missing,
        "contract.json 字段=%r 缺失=%r" % (fields, missing))

    artifact = str(result.get("artifact_path") or "")
    apath = os.path.join(args.out, artifact) if artifact else ""
    ms_path = os.path.join(args.out, "manuscript.md")
    add("W03_artifact_present",
        bool(artifact) and os.path.exists(apath) and os.path.getsize(apath) > 32
        and os.path.exists(ms_path) and os.path.getsize(ms_path) > 32,
        "artifact_path=%r 存在=%s manuscript.md 存在=%s"
        % (artifact, os.path.exists(apath) if apath else False, os.path.exists(ms_path)))

    corpus = read(os.path.join(work, "corpus.txt")) if os.path.exists(
        os.path.join(work, "corpus.txt")) else ""
    corpus_nums = num_values(body_text(corpus))
    sm = result.get("source_map") or []
    sm_bad = []
    for i, e in enumerate(sm):
        for k in ("claim", "value", "source_path", "locator"):
            if not str((e or {}).get(k) or "").strip():
                sm_bad.append("source_map[%d] 缺 %s" % (i, k))
        val = str((e or {}).get("value") or "").strip()
        if val:
            nums = num_values(val)
            if nums and corpus and not (nums <= corpus_nums):
                sm_bad.append("source_map[%d] value=%r 不在语料数值集合内" % (i, val))
            elif not nums and corpus and val.lower() not in corpus.lower():
                sm_bad.append("source_map[%d] value=%r 在语料中检索不到" % (i, val))
    add("W04_source_map_traceable", bool(sm) and not sm_bad,
        "source_map=%d 异常=%s" % (len(sm), sm_bad[:4]))

    ms = read(ms_path) if os.path.exists(ms_path) else ""
    ms_nums = num_values(body_text(ms))
    bound = set()
    for e in sm:
        bound |= num_values(str((e or {}).get("value") or ""))
    unbound = sorted(n for n in ms_nums if n not in bound and n not in corpus_nums)
    add("W05_numbers_bound", bool(ms) and not unbound,
        "正文数值=%d 未绑定且不在语料=%r" % (len(ms_nums), unbound[:6]))

    audit = result.get("audit") or {}
    verdict = audit.get("verdict")
    sc = result.get("self_check") or {}
    audit_bad = []
    if verdict not in {"pass", "review", "fail", "not_run"}:
        audit_bad.append("audit.verdict=%r" % (verdict,))
    if sc.get("audit_verdict") != verdict:
        audit_bad.append("self_check.audit_verdict=%r 与 audit.verdict=%r 不一致"
                         % (sc.get("audit_verdict"), verdict))
    if verdict == "fail":
        if status in ("ok", "success"):
            audit_bad.append("审计 fail 却仍报 status=%r" % (status,))
        if not str(result.get("limits") or "").strip():
            audit_bad.append("审计 fail 但 limits 为空")
    if status in ("ok", "success"):
        if verdict not in {"pass", "review"}:
            audit_bad.append("status=%r 但 audit.verdict=%r" % (status, verdict))
        if audit.get("problems"):
            audit_bad.append("status=%r 但 audit.problems=%r" % (status, audit.get("problems")))
    add("W06_audit_consistent", not audit_bad,
        "status=%r verdict=%r problems=%d 异常=%s"
        % (status, verdict, len(audit.get("problems") or []), audit_bad[:3]))

    headings = [h for h in re.findall(r"(?m)^#{1,6}\s+(.+)$", ms)]
    body_headings = [h for h in headings if h.strip().lower() not in REF_HEADINGS]
    fig_labels = [e.get("label") for e in (result.get("figures") or []) if e.get("label")]
    fig_missing = [l for l in fig_labels if l not in ms]
    refs = result.get("references") or []
    ref_ok = (not refs) or any(h.strip().lower() in REF_HEADINGS for h in headings)
    add("W07_structure_present",
        len(body_headings) >= 2 and not fig_missing and ref_ok,
        "正文章节=%r 图注缺失=%r 参考文献节=%s"
        % (body_headings, fig_missing, ref_ok))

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
