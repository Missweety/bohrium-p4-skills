#!/usr/bin/env python3
"""evidence_rank.py - 按来源层级/直接性/研究设计/时效给证据分级，并检查子问题覆盖与冲突。

  python scripts/evidence_rank.py --table work/evidence_table.json --out work/evidence_rank.json
      [--as-of 2026] [--window 5]

输入 evidence_table.json:
  {"subquestions":[{"id":"Q1","text":"..."}],
   "evidence":[{"id":"E01","subq":"Q1","claim":"...","source_path":"lit/a.md","locator":"L12-15",
                "quote":"...","source_type":"peer_reviewed|conference|review|preprint|thesis|report|dataset|web",
                "directness":"direct|indirect|background","design":"experimental|rct|meta_analysis|cohort|modeling|none",
                "stance":"support|refute|mixed","year":2021}]}

缺 quote（<12 字符）或 locator 的证据判 X 不可采信；单一来源覆盖的子问题单独标出。
分级只是可复核的排序规则，不等于对研究质量的最终评价。
"""
import argparse
import json
import sys

BASE = {"peer_reviewed": 3.0, "conference": 2.5, "review": 2.0, "preprint": 2.0,
        "thesis": 1.5, "report": 1.5, "dataset": 1.5, "web": 0.5, "unknown": 0.0}
DIRECT = {"direct": 2.0, "indirect": 1.0, "background": 0.0}
DESIGN = {"experimental": 1.0, "rct": 1.0, "meta_analysis": 1.0, "cohort": 0.5, "modeling": 0.5}


def grade(score):
    if score >= 5.0:
        return "A"
    if score >= 3.5:
        return "B"
    if score >= 2.0:
        return "C"
    return "D"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--as-of", type=int, default=0)
    ap.add_argument("--window", type=int, default=5)
    ap.add_argument("--corpus", help="校验来源和行号后再统计覆盖")
    a = ap.parse_args()

    data = json.load(open(a.table, encoding="utf-8"))
    subs = data.get("subquestions", []) or []
    items = data.get("evidence", []) or []
    def year_of(e):
        y=str(e.get("year") or "").strip()
        return int(y) if len(y)==4 and y.isdecimal() else 0
    as_of = a.as_of or max([year_of(e) for e in items]+[0])

    ranked, errors = [], []
    import posixpath, tempfile, subprocess
    from collections import Counter
    from pathlib import Path
    ids = Counter(str(e.get("id") or "").strip() for e in items)
    checks = {}
    if a.corpus:
        from quote_check import blocks
        if not blocks(Path(a.corpus).read_text(encoding="utf8")):
            ap.error("缺少 FILE 文件边界，无法验证来源")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"checked.json"
            p = subprocess.run([sys.executable,Path(__file__).with_name("quote_check.py"),
                "--evidence",a.table,"--corpus",a.corpus,"--out",dest],capture_output=True)
            if not dest.exists() or p.returncode not in (0,1):
                ap.error("无法完成原文核验")
            checks = {r["index"]:r for r in json.loads(dest.read_text(encoding="utf8"))["results"]}
    for idx,e in enumerate(items):
        quote = (e.get("quote") or "").strip()
        locator = (e.get("locator") or "").strip()
        score = BASE.get(str(e.get("source_type", "unknown")).lower(), 0.0)
        score += DIRECT.get(str(e.get("directness", "background")).lower(), 0.0)
        score += DESIGN.get(str(e.get("design", "none")).lower(), 0.0)
        year = year_of(e)
        fresh = bool(year and as_of and 0 <= as_of - year <= a.window)
        score += 0.5 if fresh else 0.0
        ok = len(quote) >= 12 and bool(locator) and bool(str(e.get("source_path") or "").strip()) and (not as_of or year<=as_of)
        reason = [] if ok else ["引文过短、缺来源或定位、或晚于截至年份"]
        eid = str(e.get("id") or "").strip()
        if (a.corpus and not eid) or (eid and ids[eid]!=1): reason.append("证据编号缺失或重复")
        if subs and e.get("subq") not in [s["id"] for s in subs]: reason.append("子问题未登记")
        check = checks.get(idx,{})
        if a.corpus and (check.get("status")!="ok" or not check.get("locator_verified")):
            reason.append(check.get("status") if check.get("status") not in (None,"ok") else "行号未核实")
        ok = not reason
        g = grade(score) if ok else "X"
        if not ok:
            errors.append({"id": e.get("id"), "reason": "；".join(reason)})
        ranked.append({**{k:e[k] for k in ("doi","DOI","study_id","source_id","sha256") if k in e}, "id": e.get("id"), "subq": e.get("subq"), "claim": e.get("claim"),
                       "declared_source": e.get("source_path"), "source_path": check.get("resolved_source") or e.get("source_path"), "locator": locator, "quote": quote,
                       "source_type": e.get("source_type", "unknown"),
                       "directness": e.get("directness"), "design": e.get("design"),
                       "stance": str(e.get("stance") or "unknown").strip().lower(), "year": year,
                       "score": round(score, 2), "fresh": fresh, "grade": g,
                       "admissible": ok})
    order = {"A": 0, "B": 1, "C": 2, "D": 3, "X": 4}
    ranked.sort(key=lambda r: (str(r["subq"]), order[r["grade"]]))

    coverage = []
    for s in subs:
        rows = [r for r in ranked if r["subq"] == s["id"] and r["admissible"]]
        best = min([r["grade"] for r in rows], key="ABCD".index) if rows else None
        verdict = "not_covered" if not rows else ("covered" if best in ("A", "B") else "weak")
        from identity import source_count
        source_total=source_count(rows)
        stances = {r["stance"] for r in rows if "ABCD".index(r["grade"]) <= 1}
        # mixed 表示同一材料内部结论不一致，也应作为冲突暴露；
        # 只认 support+refute 会漏掉「一项支持、一项 mixed」这类真实分歧。
        conflict = "mixed" in stances or {"support", "refute"} <= stances
        coverage.append({"subq": s["id"], "text": s.get("text"), "evidence_count": len(rows),
                         "best_grade": best, "verdict": verdict,
                         "distinct_sources": source_total,
                         "single_source": source_total == 1,
                         "conflict": conflict})
    conflicts = [{"subq": c["subq"], "sources": sorted({r["source_path"] for r in ranked
                                                        if r["admissible"] and r["grade"] in ("A","B") and r["subq"] == c["subq"]})}
                 for c in coverage if c["conflict"]]
    report = {"verification":"source_lines" if a.corpus else "metadata_only", "as_of": as_of, "window": a.window, "evidence_total": len(ranked),
              "inadmissible": errors, "grade_counts": {g: sum(1 for r in ranked if r["grade"] == g)
                                                      for g in "ABCXD"},
              "coverage": coverage, "conflicts": conflicts,
              "gaps": [c["subq"] for c in coverage if c["verdict"] == "not_covered"],
              "single_source_subqs": [c["subq"] for c in coverage if c["single_source"]],
              "ranked": ranked, "verdict": "pass" if not errors else "review"}
    json.dump(report, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("verdict=%s evidence=%d grades=%s covered=%d/%d gaps=%d conflicts=%d inadmissible=%d"
          % (report["verdict"], len(ranked), report["grade_counts"],
             sum(1 for c in coverage if c["verdict"] == "covered"), len(coverage),
             len(report["gaps"]), len(conflicts), len(errors)))
    for e in errors:
        print("  !", e["id"], e["reason"])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
