#!/usr/bin/env python3
"""audit.py — 对 result.json 与产物文件做独立复核（纯标准库）。

核对：case_id 与 case.json 一致、outputs 文件存在且 sha256/bytes 与 result.json 相符、
self_check.ok、checks_summary 与 checks 列表一致、status 与失败检查数一致。

用法: python3 scripts/audit.py --case <case.json|目录> --out <输出目录> --json report.json
退出码: 0 通过, 1 失败, 2 用法/读取错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _load_case(path):
    if os.path.isdir(path):
        path = os.path.join(path, "case.json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh), path


def audit(case_path, out_dir):
    errors, checks = [], []

    def ck(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append("%s: %s" % (name, detail))

    try:
        case, cp = _load_case(case_path)
        with open(os.path.join(out_dir, "result.json"), encoding="utf-8") as fh:
            result = json.load(fh)
        with open(cp, "rb") as fh:
            input_sha = hashlib.sha256(fh.read()).hexdigest()
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": ["read_failed: %s" % exc], "checks": [], "input_sha256": None}

    ck("case_id_matches", result.get("case_id") == case.get("case_id"),
       "%r vs %r" % (result.get("case_id"), case.get("case_id")))
    status = result.get("status")
    ck("status_valid", status in ("success", "partial", "blocked"), str(status))

    outputs = result.get("outputs") if isinstance(result.get("outputs"), list) else []
    missing, changed, seen = [], [], set()
    for item in outputs:
        if not isinstance(item, dict):
            missing.append("invalid output entry")
            continue
        rel = item.get("path")
        full = os.path.join(out_dir, str(rel))
        real = os.path.realpath(full)
        if (not isinstance(rel,str) or os.path.isabs(rel) or real in seen or
                os.path.commonpath([real, os.path.realpath(out_dir)]) != os.path.realpath(out_dir)):
            missing.append(rel)
            continue
        seen.add(real)
        if not os.path.isfile(full):
            missing.append(rel)
            continue
        if not item.get("sha256") or type(item.get("bytes")) is not int:
            changed.append("%s:missing file metadata" % rel)
        elif os.path.getsize(full) != item.get("bytes"):
            changed.append("%s:bytes" % rel)
        elif item.get("sha256") and _sha256(full) != item.get("sha256"):
            changed.append("%s:sha256" % rel)
    ck("outputs_exist", not missing, "missing=%s" % missing[:5])
    ck("outputs_hash_match", not changed, "changed=%s" % changed[:5])

    self_check = result.get("self_check") if isinstance(result.get("self_check"), dict) else {}
    ck("self_check_ok", self_check.get("ok") is True, str(self_check.get("problems"))[:200])
    items = result.get("checks") if isinstance(result.get("checks"), list) else []
    failed = [c.get("id") for c in items if isinstance(c, dict) and not c.get("pass")]
    summary = result.get("checks_summary") if isinstance(result.get("checks_summary"), dict) else {}
    ck("checks_summary_consistent",
       summary.get("total") == len(items) and summary.get("passed") == len(items) - len(failed)
       and list(summary.get("failed") or []) == failed,
       "summary=%s computed total=%d failed=%s" % (summary, len(items), failed))
    if status == "success":
        ck("checks_present", bool(items) and all(isinstance(c,dict) and c.get("id") and c.get("pass") is True for c in items), "missing check evidence")
        ck("success_has_no_failed_checks", not failed, str(failed))
    ck("outputs_nonempty", bool(outputs), "outputs=%d" % len(outputs))
    return {"ok": not errors, "errors": errors, "checks": checks, "input_sha256": input_sha}


def main(argv=None):
    ap = argparse.ArgumentParser(description="系列图产物独立复核")
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    rep = audit(a.case, a.out)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": rep["ok"],
                      "failed": [c["name"] for c in rep["checks"] if not c["ok"]]}, ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
