#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 eval/rubric.json 独立复算一次交付，输出 pass/fail 与证据位置。

  python3 eval/metrics.py
  python3 eval/metrics.py --case examples/_out/case.json --out examples/_out/positive

只读，不 import 被测脚本，不联网。默认读取 examples/selftest.py 生成的正例输出。
退出码 0 = 全部通过，1 = 有失败项。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATUS_ENUM = {"ok", "partial", "blocked", "refused"}
CHECKS = []


def add(cid, ok, evidence):
    CHECKS.append({"id": cid, "pass": bool(ok), "evidence": evidence})


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sec(slide):
    try:
        return int(slide.get("seconds") or 0)
    except (TypeError, ValueError):
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=os.path.join(ROOT, "examples", "_out", "case.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "examples", "_out", "positive"))
    a = ap.parse_args(argv)

    res_path = os.path.join(a.out, "result.json")
    spec_path = os.path.join(a.out, "deck_spec.json")
    self_path = os.path.join(a.out, "selfcheck.json")

    if not os.path.exists(res_path):
        print("FAIL  result_exists  缺少 %s（先跑 python3 examples/selftest.py）" % res_path)
        print(json.dumps({"checks": [{"id": "result_exists", "pass": False,
                                      "evidence": res_path}], "all_pass": False},
                         ensure_ascii=False, indent=1))
        return 1

    res = load(res_path)
    case = load(a.case) if os.path.exists(a.case) else {}
    contract = case.get("output_contract") or []

    add("case_id_matches", res.get("case_id") == (case.get("case_id") or res.get("case_id")),
        "result.json:case_id=%r / case.json:case_id=%r" % (res.get("case_id"), case.get("case_id")))
    add("status_enum", res.get("status") in STATUS_ENUM,
        "result.json:status=%r" % (res.get("status"),))

    if isinstance(contract, list) and contract:
        missing = [k for k in contract if res.get(k) in (None, "", [], {})]
        add("contract_fields", not missing,
            "result.json 缺 %s（契约 %d 项）" % (missing or "无", len(contract)))
    else:
        add("contract_fields", False, "case.json 未声明 output_contract 列表")

    if res.get("status") != "ok":
        reason = (res.get("limits") or "").strip() or list(res.get("uncertainty") or [])
        add("partial_reason", bool(reason),
            "result.json:limits/uncertainty=%r" % (str(reason)[:160],))

    slides = []
    if os.path.exists(spec_path):
        slides = load(spec_path).get("slides") or []
    add("spec_pages", 10 <= len(slides) <= 14,
        "deck_spec.json:slides=%d（窗口 10–14，题面更小时取更小值）" % len(slides))

    dur = 0
    try:
        dur = int(float(case.get("duration_min") or 0) * 60)
    except (TypeError, ValueError):
        dur = 0
    per_page_ok = bool(slides) and all(30 <= sec(s) <= 60 for s in slides)
    add("seconds_per_page", per_page_ok,
        "deck_spec.json 逐页 seconds=%s" % ([sec(s) for s in slides],))
    total = sum(sec(s) for s in slides)
    tol = max(30, dur * 0.10) if dur else None
    add("seconds_total", bool(dur) and abs(total - dur) <= tol,
        "合计 %d 秒 / 目标 %s 秒 / 容差 %s 秒" % (total, dur or "未声明",
                                                int(tol) if tol else "未声明"))

    bad = []
    for s in slides:
        if s.get("kind") in ("title", "backup"):
            continue
        if not (s.get("title") or "").strip():
            bad.append("第%s页 标题空" % s.get("index"))
        if not (s.get("evidence") or []):
            bad.append("第%s页 evidence 空" % s.get("index"))
        if not (s.get("source_pages") or "").strip():
            bad.append("第%s页 source_pages 空" % s.get("index"))
        if len(s.get("bullets") or []) > 6:
            bad.append("第%s页 bullets>6" % s.get("index"))
    add("page_fields", bool(slides) and not bad,
        "deck_spec.json 非标题页字段问题=%s" % (bad[:4] or "无"))

    quotes = [e.get("quote") or "" for s in slides for e in (s.get("evidence") or [])]
    add("evidence_complete", bool(quotes) and all(
        len(re.sub(r"\s+", "", q)) >= 12 for q in quotes),
        "evidence quote 共 %d 条，最短 %d 字" % (
            len(quotes), min([len(re.sub(r"\s+", "", q)) for q in quotes] or [0])))

    if os.path.exists(self_path):
        sc = load(self_path)
        add("selfcheck_pass", sc.get("verdict") == "PASS" and not (sc.get("errors") or []),
            "selfcheck.json:verdict=%r errors=%s" % (sc.get("verdict"),
                                                     (sc.get("errors") or [])[:2]))
    else:
        add("selfcheck_pass", False, "缺少 selfcheck.json")

    deck_md = os.path.join(a.out, "deck.md")
    notes_md = os.path.join(a.out, "speaker_notes.md")
    h1 = 0
    if os.path.exists(deck_md):
        h1 = len(re.findall(r"^#\s+", open(deck_md, encoding="utf-8").read(), re.M))
    notes = open(notes_md, encoding="utf-8").read() if os.path.exists(notes_md) else ""
    add("artifact_pages", bool(slides) and h1 == len(slides)
        and notes.count("\n## 第 ") == len(slides),
        "deck.md H1=%d / speaker_notes.md 小节=%d / 页数=%d" % (
            h1, notes.count("\n## 第 "), len(slides)))

    exports = ((res.get("render_log") or {}).get("exports") or [])
    absent = [e.get("path") for e in exports if not os.path.exists(os.path.join(a.out, e.get("path") or ""))]
    add("exports_exist", not absent,
        "render_log.exports=%s；缺失=%s" % ([e.get("path") for e in exports] or "无", absent or "无"))

    width = max(len(c["id"]) for c in CHECKS)
    for c in CHECKS:
        print("%s  %-*s  %s" % ("PASS" if c["pass"] else "FAIL", width, c["id"], c["evidence"]))
    failed = [c["id"] for c in CHECKS if not c["pass"]]
    print("\n%d/%d 项通过%s" % (len(CHECKS) - len(failed), len(CHECKS),
                            "；失败: " + ", ".join(failed) if failed else ""))
    print(json.dumps({"checks": CHECKS, "all_pass": not failed}, ensure_ascii=False, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
