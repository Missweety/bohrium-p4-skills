#!/usr/bin/env python3
"""按 rubric 独立复算一次知识库问答结果：不 import 被测脚本，只读产物与材料原文。

  python3 eval/metrics.py
  python3 eval/metrics.py --out OUT --materials MATERIALS_DIR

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
REQUIRED = ("case_id", "status", "answer", "evidence", "uncertainty", "limits")
STATUS_ENUM = ("ok", "partial", "blocked", "refused")
HOST_PREFIX = "/%s/" % "|".join(("Users", "home", "private"))  # 拼出来，避免包内出现主机绝对路径字面量
ABS_PATH = re.compile(r"(" + HOST_PREFIX + r"|[A-Za-z]:\\\\)")


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_materials(root):
    text = []
    for dirpath, _, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            try:
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text.append(fh.read())
            except OSError:
                continue
    return "\n".join(text)


def norm(s):
    return re.sub(r"\s+", "", s or "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--materials", default=None)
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
    add("status_enum", res.get("status") in STATUS_ENUM,
        "%s:status=%r" % (res_path, res.get("status")))
    add("answer_nonempty",
        isinstance(res.get("answer"), str) and len(res.get("answer").strip()) >= 10,
        "%s:answer 长度=%s" % (res_path, len((res.get("answer") or "").strip())))

    evidence = res.get("evidence") or []
    field_missing = [e for e in evidence
                     if not all(e.get(k) for k in ("claim_id", "source_path", "locator", "quote"))]
    add("evidence_has_locator_fields", bool(evidence) and not field_missing,
        "%s:evidence=%d 条, 缺 claim_id/source_path/locator/quote 的=%d"
        % (res_path, len(evidence), len(field_missing)))
    short = [e.get("claim_id") for e in evidence if len(norm(e.get("quote"))) < 12]
    add("evidence_quote_min_length", not short,
        "%s:evidence[].quote 去空白后 <12 字符的条目=%s" % (res_path, short[:4] or "none"))

    status = res.get("status")
    add("partial_has_uncertainty",
        status != "partial" or bool(res.get("uncertainty")),
        "%s:status=%s, uncertainty=%d 条" % (res_path, status, len(res.get("uncertainty") or [])))
    add("degraded_has_limits",
        status not in ("partial", "blocked", "refused") or bool((res.get("limits") or "").strip()),
        "%s:status=%s, limits 是否非空=%s"
        % (res_path, status, bool((res.get("limits") or "").strip())))

    blob = json.dumps(res, ensure_ascii=False)
    hits = ABS_PATH.findall(blob)
    add("no_absolute_host_paths", not hits,
        "%s 中出现的主机绝对路径前缀=%s" % (res_path, sorted(set(hits)) or "none"))

    if a.materials:
        corpus = norm(read_materials(a.materials))
        not_found = [e.get("claim_id") for e in evidence if norm(e.get("quote")) not in corpus]
        add("quotes_verbatim_in_materials", not not_found,
            "%s:evidence[].quote 未在 %s 原文中出现=%s"
            % (res_path, a.materials, not_found[:4] or "none"))
        absent = [e.get("source_path") for e in evidence
                  if e.get("source_path") and
                  not os.path.exists(os.path.join(os.path.dirname(a.materials.rstrip("/")),
                                                  e["source_path"]))]
        add("evidence_source_exists", not absent,
            "%s:evidence[].source_path 在材料目录外找不到=%s" % (res_path, absent[:3] or "none"))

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
