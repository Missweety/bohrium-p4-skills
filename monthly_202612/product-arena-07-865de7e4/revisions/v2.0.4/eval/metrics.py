#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 rubric 独立复算一次 LaTeX 交付的产物，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <输出目录> --work <work 目录>

只读产物与契约，不 import 被测脚本、不联网、不改任何文件。
编译诚实性、lint 结论、源码结构都从磁盘重新判断：
  * 声称 compiled=true 就必须有真实 PDF（文件头 %PDF- 且体量合理）；
  * status=ok 必须绑定一次真实编译；
  * .tex 的花括号与 \\begin{document}/\\end{document} 自己数一遍。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

STATUSES = {"ok", "success", "partial", "blocked", "refused"}
VERDICTS = {"pass", "review", "fail", "blocked"}
META_KEYS = {"fields", "required", "type", "description", "schema", "properties", "title"}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read(path, binary=False):
    mode = "rb" if binary else "r"
    kwargs = {} if binary else {"encoding": "utf-8", "errors": "replace"}
    with open(path, mode, **kwargs) as f:
        return f.read()


def contract_names(contract):
    if isinstance(contract, list):
        return [str(x) for x in contract if isinstance(x, str)]
    if isinstance(contract, dict):
        for key in ("fields", "required"):
            if isinstance(contract.get(key), list):
                return [str(x) for x in contract[key] if isinstance(x, str)]
        return [str(k) for k in contract if k not in META_KEYS]
    return []


def blank(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    return False


def tex_structure(text):
    """独立数一遍花括号与 document 环境，返回问题列表。"""
    issues = []
    depth = 0
    for i, ch in enumerate(text):
        if ch == "{" and (i == 0 or text[i - 1] != "\\"):
            depth += 1
        elif ch == "}" and (i == 0 or text[i - 1] != "\\"):
            depth -= 1
            if depth < 0:
                issues.append("出现多余的右花括号")
                depth = 0
    if depth:
        issues.append("%d 个未闭合的左花括号" % depth)
    if "\\begin{document}" not in text:
        issues.append("缺少 \\begin{document}")
    if "\\end{document}" not in text:
        issues.append("缺少 \\end{document}")
    refs = set(re.findall(r"\\ref\{([^}]+)\}", text))
    labels = set(re.findall(r"\\label\{([^}]+)\}", text))
    for r in sorted(refs - labels):
        issues.append("\\ref{%s} 没有对应 \\label" % r)
    return issues


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="emit 的输出目录")
    ap.add_argument("--work", default=None, help="work 目录（含 contract.json）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    rp = os.path.join(args.out, "result.json")
    res = load_json(rp) if os.path.exists(rp) else {}
    add("L01_result_exists", bool(res),
        "%s %s" % (rp, "存在且可解析" if res else "缺失或为空"))

    status = res.get("status")
    add("L09_status_enum", status in STATUSES, "result.json:status=%r" % (status,))

    text = json.dumps(res, ensure_ascii=False)
    hits = [p for p in ("/Users/", "/home/", "C:\\\\Users", "C:/Users") if p in text]
    add("L08_no_absolute_paths", not hits, "result.json 命中绝对路径=%r" % (hits,))

    work = args.work or os.path.dirname(args.out)
    cpath = os.path.join(work, "contract.json")
    contract = load_json(cpath).get("contract") if os.path.exists(cpath) else None
    names = contract_names(contract or {})
    missing = [n for n in names if blank(res.get(n))]
    add("L02_contract_complete", bool(names) and not missing,
        "contract 字段=%r 空/缺=%r" % (names, missing))

    artifact = str(res.get("artifact_path") or "")
    apath = os.path.join(args.out, artifact) if artifact else ""
    fmt = str(res.get("artifact_format") or "")
    fmt_ok = (not fmt) or (artifact and artifact.lower().endswith("." + fmt.lower()))
    add("L03_artifact_present",
        bool(artifact) and os.path.exists(apath) and os.path.getsize(apath) > 64 and fmt_ok,
        "artifact_path=%r 存在=%s 大小=%s artifact_format=%r"
        % (artifact, os.path.exists(apath) if apath else False,
           os.path.getsize(apath) if apath and os.path.exists(apath) else 0, fmt))

    tex_text = read(apath) if apath and os.path.exists(apath) else ""
    src_issues = tex_structure(tex_text) if tex_text else ["源码不可读"]
    add("L10_tex_structure", bool(tex_text) and not src_issues,
        "源码=%d 字符 结构问题=%s" % (len(tex_text), src_issues[:4]))

    sm = res.get("source_map") or []
    sm_bad = []
    nums = set()
    for m in re.finditer(r"[-+]?\d+(?:[.,]\d+)*", tex_text):
        try:
            nums.add(round(float(m.group(0).replace(",", "")), 10))
        except ValueError:
            continue
    for i, e in enumerate(sm):
        e = e or {}
        for k in ("claim", "value", "source_path", "locator"):
            if blank(e.get(k)):
                sm_bad.append("source_map[%d] 缺 %s" % (i, k))
        val = str(e.get("value") or "").strip()
        if val and tex_text:
            try:
                v = round(float(val.replace(",", "")), 10)
                if v not in nums:
                    sm_bad.append("source_map[%d] value=%r 不在源码数值集合内" % (i, val))
            except ValueError:
                if val.lower() not in tex_text.lower():
                    sm_bad.append("source_map[%d] value=%r 在源码中检索不到" % (i, val))
    add("L04_source_map_traceable", bool(sm) and not sm_bad,
        "source_map=%d 异常=%s" % (len(sm), sm_bad[:4]))

    ch = res.get("changes") or []
    ch_bad = []
    for i, e in enumerate(ch):
        e = e or {}
        for k in ("target", "type", "before", "after", "reason"):
            if k not in e:
                ch_bad.append("changes[%d] 缺 %s" % (i, k))
    add("L05_changes_wellformed", not ch_bad, "changes=%d 异常=%s" % (len(ch), ch_bad[:4]))

    cr = res.get("compile_record") or {}
    pdf = str(cr.get("pdf") or "")
    pdf_path = os.path.join(args.out, pdf) if pdf else ""
    pdf_real = bool(pdf) and os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 1024 \
        and read(pdf_path, binary=True)[:5] == b"%PDF-"
    honesty_bad = []
    if cr.get("compiled") is True:
        if not pdf_real:
            honesty_bad.append("compiled=true 但 PDF 不存在/不是 %PDF-/过小")
        if int(cr.get("passes") or 0) < 1:
            honesty_bad.append("compiled=true 但 passes<1")
        if int(cr.get("errors_unresolved") or 0) > 0:
            honesty_bad.append("compiled=true 但 errors_unresolved>0")
    else:
        if status in ("ok", "success"):
            honesty_bad.append("status=%r 但 compile_record.compiled=%r" % (status, cr.get("compiled")))
        if not str(res.get("limits") or "").strip():
            honesty_bad.append("未编译成功却没有 limits 说明")
    add("L06_compile_honest", not honesty_bad,
        "status=%r compiled=%r pdf=%r 异常=%s"
        % (status, cr.get("compiled"), pdf, honesty_bad[:3]))

    lint = res.get("lint") or {}
    lint_bad = []
    if lint.get("verdict") not in VERDICTS:
        lint_bad.append("lint.verdict=%r" % (lint.get("verdict"),))
    if lint.get("verdict") == "fail" and status in ("ok", "success"):
        lint_bad.append("lint fail 却报 status=%r" % (status,))
    if lint.get("verdict") == "fail" and not (lint.get("errors") or []):
        lint_bad.append("lint fail 但 errors 为空")
    add("L07_lint_consistent", not lint_bad,
        "lint.verdict=%r errors=%d 异常=%s"
        % (lint.get("verdict"), len(lint.get("errors") or []), lint_bad[:3]))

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
