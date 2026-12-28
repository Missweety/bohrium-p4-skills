#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 rubric 独立复算一次复现运行的产物，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <输出目录> [--case <输入目录>]

只读产物与输入，不 import 被测脚本、不联网、不改任何文件。
t 分布尾概率用**数值积分**重算（与被测脚本的不完全 Beta 实现不同路径），
z 用 erfc，百分比变化直接按定义算，三者都能逐项对照。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

STATUS = {"success", "partial", "blocked", "failed"}
TEST_KINDS = {"student_t", "normal_z", "percent_change"}
BLOCKED_CODES = {
    "no_readable_material", "no_checkable_claim", "dependency_missing",
    "recomputation_conflict", "not_checkable_claim", "case_json_unparsable",
    "audit_errors", "runner_exception",
}
TEXT_EXT = {".md", ".txt", ".tex", ".csv"}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def t_pdf(x, df):
    coef = math.exp(math.lgamma((df + 1) / 2.0) - math.lgamma(df / 2.0)) / math.sqrt(df * math.pi)
    return coef * (1.0 + x * x / df) ** (-(df + 1) / 2.0)


def t_p_two_sided(t, df):
    """2 * P(T > |t|)，用 x = |t| + u/(1-u) 换元后 Simpson 积分（独立于不完全 Beta 实现）。"""
    if df is None or float(df) <= 0:
        return None
    a = abs(float(t))
    n = 4000
    h = 1.0 / n
    total = 0.0
    for i in range(n + 1):
        u = i * h
        w = 1.0 if i in (0, n) else (4.0 if i % 2 else 2.0)
        x = a + u / (1.0 - u) if u < 1.0 else a + 1e12
        total += w * t_pdf(x, df) / (1.0 - u) ** 2 if u < 1.0 else 0.0
    return min(1.0, 2.0 * total * h / 3.0)


def z_p_two_sided(z):
    return math.erfc(abs(float(z)) / math.sqrt(2.0))


def pct_change(a, b):
    a, b = float(a), float(b)
    if a == 0:
        return None
    return (b - a) / a * 100.0


def normalize(text):
    return " ".join(str(text or "").split())


def material_text(case_dir):
    chunks = []
    for root, dirs, files in os.walk(case_dir or "."):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() not in TEXT_EXT:
                continue
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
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
    add("R01_result_exists", bool(result),
        "%s %s" % (res_path, "存在且可解析" if result else "缺失或为空"))

    status = result.get("status")
    add("R09_status_enum", status in STATUS, "result.json:status=%r" % (status,))

    text = json.dumps(result, ensure_ascii=False)
    bad_paths = [p for p in ("/Users/", "/home/", "C:\\\\Users", "C:/Users") if p in text]
    add("R07_no_absolute_paths", not bad_paths, "result.json 命中绝对路径=%r" % (bad_paths,))

    if status == "blocked":
        reason = result.get("reason") or {}
        claims = ((result.get("reproduction") or {}).get("claims")) or []
        add("R02_contract_complete",
            (result.get("contract_check") or {}).get("missing") == [],
            "contract_check.missing=%r" % ((result.get("contract_check") or {}).get("missing"),))
        add("R03_claims_anchored", not claims,
            "status=blocked 时 claims=%d（应为 0，不得凭空判定）" % len(claims))
        add("R04_recomputation_matches", not claims,
            "status=blocked 时无复算项，checks=%d" % len(((result.get("reproduction") or {})
                                                          .get("checks")) or []))
        add("R05_summary_consistent",
            bool(str(result.get("limits") or "").strip()) and not claims,
            "limits=%r claims=%d" % (str(result.get("limits"))[:80], len(claims)))
        _print(checks)
        return 1 if any(not c["pass"] for c in checks) else 0

    required = expected_contract(args.case) or (result.get("contract_check") or {}).get("required") or []
    missing = [f for f in required if f not in result]
    cc_missing = (result.get("contract_check") or {}).get("missing")
    add("R02_contract_complete", required and not missing and cc_missing == [],
        "期望字段=%d 实际缺失=%r contract_check.missing=%r"
        % (len(required), missing, cc_missing))

    rep = result.get("reproduction") or {}
    claims = rep.get("claims") or []
    checks_list = rep.get("checks") or []
    summary = rep.get("summary") or {}

    source = material_text(args.case) if args.case else ""
    anchor_bad = []
    for c in claims:
        cid = c.get("claim_id")
        if not str(c.get("paragraph_id") or "").strip():
            anchor_bad.append("%s 缺 paragraph_id" % cid)
        quote = str(c.get("quote") or "").strip()
        if not quote:
            anchor_bad.append("%s 缺 quote" % cid)
        elif source and normalize(quote) not in source:
            anchor_bad.append("%s quote 未在材料中检索到" % cid)
        if c.get("status") not in {"recomputed_consistent", "recomputed_inconsistent",
                                   "partially_reproduced", "not_reproducible", "not_checkable"}:
            anchor_bad.append("%s status=%r 非法" % (cid, c.get("status")))
    add("R03_claims_anchored", claims and not anchor_bad,
        "claims=%d 异常=%s" % (len(claims), anchor_bad[:4]))

    recompute_bad = []
    for ch in checks_list:
        kind = ch.get("test")
        if kind not in TEST_KINDS:
            recompute_bad.append("未知 test=%r" % (kind,))
            continue
        inputs = ch.get("inputs") or {}
        tol = float(ch.get("tolerance") or 0.0)
        if kind == "student_t":
            expect = t_p_two_sided(inputs.get("t"), inputs.get("df"))
            got = ch.get("computed_p")
        elif kind == "normal_z":
            expect = z_p_two_sided(inputs.get("z"))
            got = ch.get("computed_p")
        else:
            expect = pct_change(inputs.get("from"), inputs.get("to"))
            got = ch.get("computed_pct")
        if got is None or expect is None:
            if ch.get("verdict") != "not_checkable":
                recompute_bad.append("%s 缺复算值但 verdict=%r" % (kind, ch.get("verdict")))
            continue
        if abs(float(got) - expect) > max(tol, 1e-4):
            recompute_bad.append("%s 存储=%r 独立重算=%r" % (kind, got, round(expect, 6)))
            continue
        if ch.get("verdict") not in {"consistent", "inconsistent", "not_checkable"}:
            recompute_bad.append("%s verdict=%r 非法" % (kind, ch.get("verdict")))
    add("R04_recomputation_matches", checks_list and not recompute_bad,
        "checks=%d 不一致=%s" % (len(checks_list), recompute_bad[:4]))

    summary_bad = []
    if summary.get("claims") != len(claims):
        summary_bad.append("summary.claims=%r len(claims)=%d" % (summary.get("claims"), len(claims)))
    if summary.get("checks") != len(checks_list):
        summary_bad.append("summary.checks=%r len(checks)=%d"
                           % (summary.get("checks"), len(checks_list)))
    conflicts = rep.get("conflicts") or []
    if summary.get("conflicts") != len(conflicts):
        summary_bad.append("summary.conflicts=%r len=%d"
                           % (summary.get("conflicts"), len(conflicts)))
    for key in ("recomputed_consistent", "recomputed_inconsistent", "partially_reproduced",
                "not_reproducible", "not_checkable"):
        want = sum(1 for c in claims if c.get("status") == key)
        if summary.get(key) != want:
            summary_bad.append("summary.%s=%r 实际=%d" % (key, summary.get(key), want))
    add("R05_summary_consistent", not summary_bad,
        "summary=%r 异常=%s" % ({k: summary.get(k) for k in ("claims", "checks", "conflicts")},
                                summary_bad[:4]))

    complete = rep.get("plan_complete") or {}
    limits = str(result.get("limits") or "")
    honest_bad = []
    if status == "success":
        if not all(complete.values()):
            honest_bad.append("success 但 plan_complete=%r" % (complete,))
        if any(c.get("status") != "recomputed_consistent" for c in claims):
            honest_bad.append("success 但存在非 consistent 的 claim")
        if not (result.get("audit") or {}).get("pass"):
            honest_bad.append("success 但 audit.pass=%r" % ((result.get("audit") or {}).get("pass"),))
    elif status == "partial":
        if not limits.strip():
            honest_bad.append("partial 但 limits 为空")
        if any(v is False for v in complete.values()) and \
                all(c.get("status") == "recomputed_consistent" for c in claims):
            honest_bad.append("依赖缺失却把所有 claim 标为完全一致")
    add("R06_status_honest", not honest_bad,
        "status=%r plan_complete=%r limits[:60]=%r 异常=%s"
        % (status, complete, limits[:60], honest_bad[:3]))

    audit = result.get("audit") or {}
    add("R08_audit_recorded",
        isinstance(audit, dict) and "pass" in audit and isinstance(audit.get("checks"), list),
        "audit.pass=%r checks=%d" % (audit.get("pass"), len(audit.get("checks") or [])))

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
