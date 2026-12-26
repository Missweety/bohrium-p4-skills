#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 rubric 独立复算一次翻译交付的产物，给出 pass/fail 与证据位置。

    python3 eval/metrics.py --out <输出目录> --work <work 目录>

只读产物与中间件，不 import 被测脚本、不联网、不改任何文件。
术语命中率与数字守恒都从 glossary.tsv / bilingual.json 重新算一遍，
再与 result.structured.check_summary 对照；引文逐字性从 corpus.txt 重查。
退出码：全部通过 0，否则 1。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

STATUSES = {"ok", "success", "partial", "blocked", "refused"}
META = {"fields", "required", "type", "description", "schema", "properties", "title"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d+(?:[.,]\d+)*(?:\s?[%‰])?")
BRACKET_RE = re.compile(r"\[([0-9,\s\-–]+)\]")
CITE_RE = re.compile(r"\\cite\{([^}]+)\}")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def contract_names(contract):
    c = contract.get("contract") if isinstance(contract, dict) and "contract" in contract else contract
    if isinstance(c, list):
        return [str(x) for x in c]
    if isinstance(c, dict):
        if isinstance(c.get("fields"), list):
            return [str(x) for x in c["fields"]]
        if isinstance(c.get("required"), list):
            return [str(x) for x in c["required"]]
        return [str(k) for k in c if k not in META]
    return []


def normalize(text):
    return " ".join(str(text or "").split())


def has_term(text, term):
    term = (term or "").strip()
    if not term:
        return False
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])",
                     text or "", re.I) is not None


def num_set(text):
    out = set()
    for m in NUM_RE.finditer(text or ""):
        raw = m.group(0).replace(" ", "").replace("%", "").replace("‰", "").replace(",", "")
        try:
            out.add(round(float(raw), 10))
        except ValueError:
            continue
    return out


def load_glossary(path):
    rows = []
    if not os.path.exists(path):
        return rows
    for line in read(path).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split("\t")]
        if not cells or not cells[0] or cells[0].lower() in {"source_term", "term", "原文术语"}:
            continue
        cells += [""] * (4 - len(cells))
        rows.append({"source": cells[0], "target": cells[1],
                     "banned": [v.strip() for v in cells[3].split("|") if v.strip()]})
    return rows


def load_segments(path):
    if not os.path.exists(path):
        return []
    data = load_json(path)
    body = data.get("segments", data) if isinstance(data, dict) else data
    if isinstance(body, dict):
        body = [dict(v, id=v.get("id", k)) for k, v in body.items() if isinstance(v, dict)]
    return [s for s in body if isinstance(s, dict)] if isinstance(body, list) else []


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="emit 的输出目录")
    ap.add_argument("--work", default=None, help="work 目录（contract/corpus/glossary/bilingual）")
    args = ap.parse_args(argv)

    checks = []

    def add(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    rp = os.path.join(args.out, "result.json")
    res = load_json(rp) if os.path.exists(rp) else {}
    add("T01_result_exists", bool(res),
        "%s %s" % (rp, "存在且可解析" if res else "缺失或为空"))

    status = res.get("status")
    add("T09_status_enum", status in STATUSES, "result.json:status=%r" % (status,))

    text = json.dumps(res, ensure_ascii=False)
    hits = [p for p in ("/Users/", "/home/", "C:\\\\Users", "C:/Users") if p in text]
    add("T10_no_absolute_paths", not hits, "result.json 命中绝对路径=%r" % (hits,))

    work = args.work or os.path.dirname(args.out)
    cpath = os.path.join(work, "contract.json")
    names = contract_names(load_json(cpath)) if os.path.exists(cpath) else []
    missing = [n for n in names if res.get(n) is None]
    add("T02_contract_complete", bool(names) and not missing,
        "contract 字段=%r 缺失=%r" % (names, missing))

    st = res.get("structured") or {}
    cs = st.get("check_summary") or {}
    answer = str(res.get("answer") or "")
    range_ok = bool(re.search(r"[A-Z]\d+\s*[-–~]\s*[A-Z]\d+", str(st.get("covered_range") or "")))
    add("T03_answer_present",
        bool(answer.strip()) and range_ok and int(st.get("segments_translated") or 0) > 0,
        "answer[:40]=%r covered_range=%r segments_translated=%r"
        % (answer[:40], st.get("covered_range"), st.get("segments_translated")))

    counts_bad = []
    total = st.get("segments_total")
    done = st.get("segments_translated")
    if not isinstance(total, int) or not isinstance(done, int) or done > total or done < 0:
        counts_bad.append("segments_total=%r segments_translated=%r" % (total, done))
    for k, v in cs.items():
        if not isinstance(v, int) or v < 0:
            counts_bad.append("check_summary.%s=%r" % (k, v))
    add("T04_counts_wellformed", not counts_bad,
        "segments=%r/%r check_summary=%r 异常=%s" % (done, total, cs, counts_bad[:3]))

    corpus = read(os.path.join(work, "corpus.txt")) if os.path.exists(
        os.path.join(work, "corpus.txt")) else ""
    ev = res.get("evidence") or []
    ev_bad = []
    for i, e in enumerate(ev):
        e = e or {}
        for k in ("claim", "source_path", "locator", "quote"):
            if not str(e.get(k) or "").strip():
                ev_bad.append("evidence[%d] 缺 %s" % (i, k))
        quote = str(e.get("quote") or "")
        if corpus and quote and normalize(quote) not in normalize(corpus):
            ev_bad.append("evidence[%d] quote 未在语料中逐字检索到" % i)
    add("T05_quotes_verbatim", bool(ev) and not ev_bad,
        "evidence=%d 异常=%s" % (len(ev), ev_bad[:4]))

    segs = load_segments(os.path.join(work, "bilingual.json"))
    terms = load_glossary(os.path.join(work, "glossary.tsv"))
    occ = hit = 0
    drift = 0
    for s in segs:
        src, tgt = str(s.get("source") or ""), str(s.get("target") or "")
        for t in terms:
            if not has_term(src, t["source"]):
                continue
            occ += 1
            if has_term(tgt, t["target"]):
                hit += 1
            for b in t["banned"]:
                if has_term(tgt, b):
                    drift += 1
    rate = round(hit / occ, 4) if occ else None
    decl = st.get("locked_hit_rate")
    add("T06_term_lock_recomputed",
        bool(segs) and bool(terms) and occ > 0 and rate is not None
        and decl is not None and abs(float(decl) - rate) <= 1e-6
        and drift == 0 and int(cs.get("variant_drift") or 0) == 0,
        "重算命中率=%r 声明=%r 术语出现=%d 违规变体=%d"
        % (rate, decl, occ, drift))

    numbers_bad = []
    for s in segs:
        src_nums = num_set(str(s.get("source") or ""))
        tgt_nums = num_set(str(s.get("target") or ""))
        for n in sorted(src_nums - tgt_nums):
            numbers_bad.append("%s 丢数字 %r" % (s.get("id"), n))
    add("T07_numbers_conserved",
        bool(segs) and not numbers_bad and int(cs.get("numbers_missing") or 0) == 0,
        "重算缺失=%s 声明 numbers_missing=%r"
        % (numbers_bad[:4], cs.get("numbers_missing")))

    honesty_bad = []
    if status in ("ok", "success"):
        nonzero = {k: v for k, v in cs.items()
                   if k not in ("citations_added",) and isinstance(v, int) and v}
        if nonzero:
            honesty_bad.append("status=%r 但 check_summary 非零=%r" % (status, nonzero))
        if isinstance(total, int) and isinstance(done, int) and done != total:
            honesty_bad.append("status=%r 但 segments_translated(%r)!=segments_total(%r)"
                               % (status, done, total))
    elif status in ("partial", "blocked"):
        if not str(res.get("limits") or "").strip():
            honesty_bad.append("status=%r 但 limits 为空" % (status,))
    add("T08_status_honest", not honesty_bad,
        "status=%r check_summary=%r limits[:50]=%r 异常=%s"
        % (status, cs, str(res.get("limits"))[:50], honesty_bad[:3]))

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
