#!/usr/bin/env python3
"""gain_tool.py — 引用与事实核验的同稿对照增益工具（纯标准库）。

子命令:
  compare BASE.json CAND.json [--gold GOLD.json] [--out gain.json]
      对比两次 result.json 的 findings 集合：new / lost / shared；
      若给 gold（期望问题列表），实算 hit_rate / precision / recall / fpr；无 gold 一律 null。
  inject RESULT.json --gain GAIN.json [--out OUT]
      把 gain 块写入 result.json（附 calculation command 与 control conditions）。
  verify RESULT.json --base BASE.json --cand CAND.json [--gold GOLD.json]
      重算 gain 并与 result.json.gain 比对；不一致退出码 1（gain_fabricated）。

退出码: 0 一致/完成; 1 不一致/校验失败; 2 用法或读取失败。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _compact(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(text or "")).casefold())


def _findings(result):
    items = result.get("findings") if isinstance(result, dict) else None
    return items if isinstance(items, list) else []


def _key(f):
    facet = str(f.get("facet") or "")
    ev = f.get("evidence") if isinstance(f.get("evidence"), list) else []
    quotes = tuple(sorted(_compact(e.get("quote"))[:160] for e in ev if isinstance(e, dict)))
    if quotes and any(quotes):
        return (facet, quotes)
    return (facet, _compact(f.get("basis"))[:120])


def _keys(findings):
    return {_key(f): f for f in findings if isinstance(f, dict)}


def _gold_items(gold):
    if isinstance(gold, dict):
        for k in ("issues", "findings", "gold", "expected", "items"):
            if isinstance(gold.get(k), list):
                return gold[k]
        return []
    return gold if isinstance(gold, list) else []


def _matches(finding, gold_item):
    if isinstance(gold_item, str):
        gtext = _compact(gold_item)
        blob = _compact(" ".join(
            [str(finding.get("basis") or ""), str(finding.get("action") or "")]
            + [str(e.get("quote") or "") for e in (finding.get("evidence") or []) if isinstance(e, dict)]))
        return bool(gtext) and gtext in blob
    if not isinstance(gold_item, dict):
        return False
    gf = gold_item.get("facet")
    if gf and str(gf) != str(finding.get("facet") or ""):
        return False
    contains = gold_item.get("quote_contains") or gold_item.get("contains")
    if contains:
        quotes = [str(e.get("quote") or "") for e in (finding.get("evidence") or []) if isinstance(e, dict)]
        if not any(_compact(contains) in _compact(q) for q in quotes):
            return False
    exp = gold_item.get("expected_judgment") or gold_item.get("judgment")
    if exp and str(exp) != str(finding.get("judgment") or ""):
        return False
    return bool(gf or contains or exp)


def _scores(findings, gold_items):
    if not gold_items:
        return {"gold_size": 0, "hit_rate": None, "precision": None, "recall": None, "fpr": None}
    matched_gold, matched_findings = 0, 0
    for g in gold_items:
        if any(_matches(f, g) for f in findings):
            matched_gold += 1
    for f in findings:
        if any(_matches(f, g) for g in gold_items):
            matched_findings += 1
    n_f, n_g = len(findings), len(gold_items)
    return {
        "gold_size": n_g,
        "matched_gold": matched_gold,
        "matched_findings": matched_findings,
        "hit_rate": round(matched_gold / n_g, 4) if n_g else None,
        "precision": round(matched_findings / n_f, 4) if n_f else None,
        "recall": round(matched_gold / n_g, 4) if n_g else None,
        "fpr": round(1 - matched_findings / n_f, 4) if n_f else None,
    }


def compare(base_path, cand_path, gold_path=""):
    base = _load(base_path)
    cand = _load(cand_path)
    bf, cf = _findings(base), _findings(cand)
    bk, ck = _keys(bf), _keys(cf)
    new = [ck[k] for k in ck if k not in bk]
    lost = [bk[k] for k in bk if k not in ck]
    shared = [k for k in ck if k in bk]
    same_case = None
    if base.get("case_id") and cand.get("case_id"):
        same_case = base.get("case_id") == cand.get("case_id")
    gold_items = _gold_items(_load(gold_path)) if gold_path else []
    base_score = _scores(bf, gold_items)
    cand_score = _scores(cf, gold_items)
    delta = {}
    for k in ("hit_rate", "precision", "recall", "fpr"):
        if base_score.get(k) is not None and cand_score.get(k) is not None:
            delta[k] = round(cand_score[k] - base_score[k], 4)
        else:
            delta[k] = None
    improved = [k for k, v in delta.items() if v is not None and (
        (k == "fpr" and v < 0) or (k != "fpr" and v > 0))]
    regressed = [k for k, v in delta.items() if v is not None and (
        (k == "fpr" and v > 0) or (k != "fpr" and v < 0))]
    if same_case is False:
        verdict = "input_mismatch"
    elif not gold_items:
        verdict = "no_gold"
    elif improved and not regressed:
        verdict = "improved"
    elif regressed and not improved:
        verdict = "regressed"
    elif improved and regressed:
        verdict = "mixed"
    else:
        verdict = "equal"
    return {
        "baseline": os.path.abspath(base_path), "candidate": os.path.abspath(cand_path),
        "case_id": cand.get("case_id") or base.get("case_id"), "same_case_id": same_case,
        "counts": {"baseline": len(bf), "candidate": len(cf), "new": len(new), "lost": len(lost),
                   "shared": len(shared)},
        "new_findings": [f.get("id") for f in new],
        "lost_findings": [f.get("id") for f in lost],
        "baseline_scores": base_score, "candidate_scores": cand_score, "delta": delta,
        "summary": {"improved": improved, "regressed": regressed, "verdict": verdict},
        "computed_by": "scripts/gain_tool.py compare",
    }


def inject(result_path, gain_path, out_path=""):
    result = _load(result_path)
    gain = _load(gain_path)
    if not isinstance(gain, dict):
        raise ValueError("gain must be a JSON object")
    block = dict(gain)
    block["command"] = "python3 scripts/gain_tool.py compare <base.json> <cand.json> --gold <gold.json>"
    block["baseline_file"] = os.path.basename(gain.get("baseline") or "")
    block["skill_file"] = os.path.basename(gain.get("candidate") or "")
    block["control_conditions"] = {"note": "同稿、同工具权限、同预算；gold 只在平台提供时使用，缺失一律 null"}
    result["gain"] = block
    out = out_path or result_path
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    return out


def verify(result_path, base_path, cand_path, gold_path=""):
    result = _load(result_path)
    stored = result.get("gain")
    if not isinstance(stored, dict):
        return {"ok": False, "error": "gain_missing"}
    recomputed = compare(base_path, cand_path, gold_path)
    mismatches = []
    for section in ("baseline_scores", "candidate_scores", "delta"):
        got = stored.get(section) if isinstance(stored.get(section), dict) else {}
        want = recomputed.get(section) or {}
        for k, v in want.items():
            if got.get(k) != v:
                mismatches.append({"section": section, "key": k, "stored": got.get(k), "recomputed": v})
    for k in ("new", "lost", "shared"):
        got_s = (stored.get("counts") or {}).get(k) if isinstance(stored.get("counts"), dict) else None
        want_s = recomputed["counts"].get(k)
        if got_s != want_s:
            mismatches.append({"section": "counts", "key": k, "stored": got_s, "recomputed": want_s})
    return {"ok": not mismatches, "error": None if not mismatches else "gain_fabricated",
            "mismatches": mismatches[:20], "recomputed": recomputed}


def main(argv=None):
    ap = argparse.ArgumentParser(description="引用与事实核验 gain 工具")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare"); c.add_argument("base"); c.add_argument("candidate")
    c.add_argument("--gold", default=""); c.add_argument("--out", default="")
    i = sub.add_parser("inject"); i.add_argument("result"); i.add_argument("--gain", required=True); i.add_argument("--out", default="")
    v = sub.add_parser("verify"); v.add_argument("result"); v.add_argument("--base", required=True)
    v.add_argument("--cand", required=True); v.add_argument("--gold", default="")
    a = ap.parse_args(argv)
    if a.cmd == "compare":
        doc = compare(a.base, a.candidate, a.gold)
        text = json.dumps(doc, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(text)
        else:
            print(text)
        return 1 if doc["summary"]["verdict"] == "input_mismatch" else 0
    if a.cmd == "inject":
        try:
            out = inject(a.result, a.gain, a.out)
        except (OSError, ValueError) as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        print("injected gain into %s" % out)
        return 0
    rep = verify(a.result, a.base, a.cand, a.gold)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
