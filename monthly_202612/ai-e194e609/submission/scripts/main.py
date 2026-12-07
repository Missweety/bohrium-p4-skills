#!/usr/bin/env python3
"""保真改写：清理 AI 式套话，同时逐项核对事实、引文、否定与论断力度。

纯标准库、离线、规则式。改写只在圈定目标段内进行；每条替换规则都记录
规则号、改前片段、改后片段与依据。应用后再跑保真核对，任何数字、引文、
否定词、认识情态词不守恒即回退该目标为“不改”，并写明原因。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

VERSION = "1.0.0"

# (规则号, 名称, 正则, 替换, 依据/说明)
RULES = [
    ("A01", "删除强调导入语", r"^(?:值得注意的是|值得关注的是|需要指出的是|值得一提的是|应当注意的是)[，,]\s*", "",
     "句首强调标记不承载命题，删除后主句不变"),
    ("A02", "删除空泛铺垫", r"(?:众所周知|毋庸置疑|不言而喻|毫无疑问)[，,]\s*", "",
     "共识性铺垫无具体出处，删除不影响命题"),
    ("A03", "合并重复报道动词", r"(表明|显示|发现)[，,]\s*(?:结果|数据)?(?:也)?(?:表明|显示|发现)[，,]", r"\1，",
     "同一句内重复的报道动词合并为一个，保留首个归因"),
    ("A04", "名词化改为动词", r"对([^。，；]{1,12})进行了(?:系统的|详细的|全面的|进一步的)?(分析|测量|评估|比较|检验|统计)",
     r"\2了\1", "“对X进行了Y”改为“Y了X”，信息与顺序关系不变"),
    ("A05", "压缩冗余量词", r"具有一定的(优势|意义|影响|作用|相关性|代表性)", r"有\1",
     "“具有一定的X”与“有X”同义，去掉空泛量词"),
    ("A06", "删除总结套语", r"(?:综上所述|总而言之|总的来说|由此可见)[，,]\s*", "",
     "总结套语不承载信息，其后的结论保留"),
    ("A07", "删除机械序号词", r"(?:首先|其次|再次|最后|一方面|另一方面)[，,]\s*", "",
     "并列项之间已有分号，序号词只是形式标记"),
    ("A08", "删除同句重复主语", r"(本研究|本文)([^。]{0,30}?)[，,]\1", r"\1\2，",
     "同句重复主语，第二次出现可省"),
    ("A09", "删除括号内重复数值说明", r"（(?:即|约|约为|共计|合计)?\s*\d+(?:\.\d+)?[^）]{0,12}）", "",
     "括号说明与主句数值重复时删除（该规则受保真核对约束，数值丢失即回退）"),
]

NUM = re.compile(r"\d+(?:\.\d+)?")
CIT = re.compile(r"\[\d+(?:\s*[-,]\s*\d+)*\]|（[^（）]{0,40}?\d{4}[a-z]?[^（）]{0,10}?）")
NEG = re.compile(r"不|未|无|非")
EPISTEMIC = re.compile(r"可能|或许|似乎|估计|大致|倾向于")
REPORT = re.compile(r"表明|显示|发现|提示")
MODAL = re.compile(r"应当|应该|必须|需要")
REQUIRED_TOP = ("case_id", "targets")
REQUIRED_TARGET = ("target_id", "text")


def apply_rules(text):
    """顺序应用规则，返回 (改写文本, edits)。edits 记录每次替换。"""
    cur, edits = text, []
    for rid, name, pat, repl, rationale in RULES:
        for _ in range(20):
            m = re.search(pat, cur)
            if not m:
                break
            after = cur[:m.start()] + m.expand(repl) + cur[m.end():]
            if after == cur:
                break
            edits.append({
                "rule_id": rid, "rule_name": name,
                "before_fragment": m.group(0), "after_fragment": m.expand(repl),
                "span": [m.start(), m.end()], "rationale": rationale,
            })
            cur = after
    return cur, edits


def snapshot(text):
    return {
        "numbers": sorted(NUM.findall(text)),
        "citations": sorted(CIT.findall(text)),
        "negations": len(NEG.findall(text)),
        "epistemic": len(EPISTEMIC.findall(text)),
        "report_verbs": len(REPORT.findall(text)),
        "modals": len(MODAL.findall(text)),
    }


def fidelity_checks(before, after):
    a, b = snapshot(before), snapshot(after)
    checks, fails = [], []

    def add(cid, ok, detail):
        checks.append({"check_id": cid, "ok": bool(ok), "detail": detail})
        if not ok:
            fails.append(cid)

    add("numbers_conserved", a["numbers"] == b["numbers"],
        f"数值 {a['numbers']} -> {b['numbers']}")
    add("citations_conserved", a["citations"] == b["citations"],
        f"引文 {a['citations']} -> {b['citations']}")
    add("negations_conserved", a["negations"] == b["negations"],
        f"否定词数 {a['negations']} -> {b['negations']}")
    add("epistemic_not_weakened", b["epistemic"] >= a["epistemic"],
        f"认识情态词数 {a['epistemic']} -> {b['epistemic']}")
    add("report_verb_kept", (a["report_verbs"] == 0) or (b["report_verbs"] >= 1),
        f"报道动词数 {a['report_verbs']} -> {b['report_verbs']}")
    add("modals_conserved", a["modals"] == b["modals"],
        f"义务情态词数 {a['modals']} -> {b['modals']}")
    return checks, fails, a, b


def validate(case):
    missing, problems = [], []
    if not isinstance(case, dict):
        return ["case"], problems
    for key in REQUIRED_TOP:
        if key not in case or case[key] in (None, "", [], {}):
            missing.append(key)
    if missing:
        return missing, problems
    if not isinstance(case["targets"], list):
        missing.append("targets[]")
        return missing, problems
    ids = []
    for i, t in enumerate(case["targets"]):
        if not isinstance(t, dict):
            missing.append(f"targets[{i}]")
            continue
        for key in REQUIRED_TARGET:
            if not t.get(key):
                missing.append(f"targets[{i}].{key}")
        if t.get("text") and not isinstance(t["text"], str):
            missing.append(f"targets[{i}].text")
        ids.append(t.get("target_id"))
    dup = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup:
        problems.append({"code": "duplicate_target_id", "detail": "目标编号重复", "items": dup})
    return missing, problems


def process(case):
    locked = set(case.get("locked_paragraphs") or [])
    replacements, edits, checklists, uncertainties = [], [], [], []

    for t in case["targets"]:
        tid, before = t["target_id"], t["text"]
        pid = t.get("para_id")
        goal = t.get("edit_goal") or "未指定编辑目标"

        if pid and pid in locked:
            replacements.append({
                "target_id": tid, "para_id": pid, "verdict": "no_change", "before": before,
                "after": before, "edit_goal": goal, "rules": [], "reason": {
                    "code": "locked_paragraph",
                    "detail": f"{pid} 在 locked_paragraphs 中，整段只读，不做替换。"},
                "fidelity": {"checks": [], "passed": True, "before": snapshot(before),
                             "after": snapshot(before)},
            })
            checklists.append({
                "target_id": tid,
                "numbers": {"before": snapshot(before)["numbers"], "after": snapshot(before)["numbers"]},
                "citations": {"before": snapshot(before)["citations"], "after": snapshot(before)["citations"]},
                "negations": {"before": snapshot(before)["negations"], "after": snapshot(before)["negations"]},
                "claim_strength": "未改动（锁定段）",
                "status": "locked",
            })
            continue

        after, applied = apply_rules(before)
        checks, fails, snap_a, snap_b = fidelity_checks(before, after)

        if applied and fails:
            replacements.append({
                "target_id": tid, "para_id": pid, "verdict": "no_change", "before": before,
                "after": before, "edit_goal": goal, "rules": applied,
                "reason": {"code": "fidelity_break",
                           "detail": "改写会使以下保真项不守恒，按保真优先回退原文：" + "、".join(fails),
                           "failed_checks": fails},
                "fidelity": {"checks": checks, "passed": False,
                             "before": snap_a, "after": snap_b},
            })
        elif applied:
            replacements.append({
                "target_id": tid, "para_id": pid, "verdict": "replaced", "before": before,
                "after": after, "edit_goal": goal, "rules": applied, "reason": None,
                "fidelity": {"checks": checks, "passed": True,
                             "before": snap_a, "after": snap_b},
            })
            for i, e in enumerate(applied, 1):
                edit = dict(e)
                edit.update({"edit_id": f"{tid}-ED{i}", "target_id": tid, "para_id": pid})
                edits.append(edit)
        else:
            replacements.append({
                "target_id": tid, "para_id": pid, "verdict": "no_change", "before": before,
                "after": before, "edit_goal": goal, "rules": [],
                "reason": {"code": "no_rule_matched",
                           "detail": "目标句未命中任何可安全应用的规则；为避免无依据改动，原样保留。"},
                "fidelity": {"checks": checks, "passed": True,
                             "before": snap_a, "after": snap_b},
            })
            uncertainties.append({"target_id": tid,
                                  "note": "未命中规则，保留原文；如需改写需人工指定编辑动作。"})

        checklists.append({
            "target_id": tid,
            "numbers": {"before": snap_a["numbers"], "after": snap_b["numbers"] if applied and not fails else snap_a["numbers"]},
            "citations": {"before": snap_a["citations"], "after": snap_b["citations"] if applied and not fails else snap_a["citations"]},
            "negations": {"before": snap_a["negations"], "after": snap_b["negations"] if applied and not fails else snap_a["negations"]},
            "claim_strength": "未改动（未引入删改力度副词或增删否定）",
            "status": "verified" if (applied and not fails) else "unchanged",
        })
    return replacements, edits, checklists, uncertainties


def build_result(case, argv):
    started = time.time()
    case_id = case.get("case_id") if isinstance(case, dict) else None
    missing, problems = validate(case)
    if missing or problems:
        reasons = []
        if missing:
            reasons.append({"code": "missing_required_field",
                            "detail": "输入缺少必需字段，不做猜测", "fields": missing})
        reasons.extend(problems)
        return {
            "case_id": case_id,
            "result": {"replacements": [], "edits": [], "fidelity_checklist": [],
                       "counts": {"replaced": 0, "no_change": 0, "total": 0}},
            "evidence": [], "status": "blocked", "uncertainties": [],
            "reason": reasons[0] if len(reasons) == 1 else reasons,
        }, 2

    replacements, edits, checklists, uncertainties = process(case)
    counts = {"replaced": sum(1 for r in replacements if r["verdict"] == "replaced"),
              "no_change": sum(1 for r in replacements if r["verdict"] == "no_change"),
              "total": len(replacements)}
    evidence = [{"target_id": r["target_id"], "para_id": r.get("para_id"),
                 "rule_ids": [e["rule_id"] for e in r["rules"]],
                 "before_fragment": e["before_fragment"], "after_fragment": e["after_fragment"],
                 "fidelity_passed": r["fidelity"]["passed"]}
                for r in replacements for e in r["rules"]]
    status = "success" if counts["total"] == len(case["targets"]) else "partial"
    return {
        "case_id": case_id,
        "result": {"replacements": replacements, "edits": edits,
                   "fidelity_checklist": checklists, "counts": counts},
        "evidence": evidence, "status": status, "uncertainties": uncertainties,
        "run": {"version": VERSION, "argv": argv, "elapsed_s": round(time.time() - started, 3),
                "rules": len(RULES), "text_modified": counts["replaced"] > 0},
    }, 0 if status == "success" else 1


def load_case(path):
    if os.path.isdir(path):
        for name in ("case.json", "input.json"):
            p = os.path.join(path, name)
            if os.path.exists(p):
                path = p
                break
        else:
            raise FileNotFoundError(f"{path} 下未找到 case.json / input.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f), path


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="保真改写（逐句替换 + 保真核对）")
    ap.add_argument("input", nargs="?", help="case.json 或包含 case.json 的目录")
    ap.add_argument("--input", dest="input_opt")
    ap.add_argument("--out", dest="out")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = ap.parse_args(argv)

    src = args.input_opt or args.input
    if not src:
        print("用法: python3 scripts/main.py <case.json|目录> --out <输出目录>", file=sys.stderr)
        return 3
    out_dir = args.out or os.path.dirname(os.path.abspath(src))
    os.makedirs(out_dir, exist_ok=True)

    try:
        case, used = load_case(src)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        result = {"case_id": None, "result": {"replacements": [], "edits": [],
                                              "fidelity_checklist": [],
                                              "counts": {"replaced": 0, "no_change": 0, "total": 0}},
                  "evidence": [], "status": "blocked", "uncertainties": [],
                  "reason": {"code": "input_unreadable", "detail": str(exc)}}
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"blocked: {exc}")
        return 2

    result, code = build_result(case, argv)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write(f"input={used}\nstatus={result['status']}\n")
        f.write(f"counts={json.dumps(result['result']['counts'], ensure_ascii=False)}\n")
        f.write(f"rules={len(RULES)}\nargv={' '.join(argv)}\n")

    if result["status"] == "blocked":
        reason = result["reason"]
        detail = reason.get("fields") or reason.get("items") or reason.get("detail")
        print(f"blocked: {reason['code']} -> {json.dumps(detail, ensure_ascii=False)}")
        print("result.json 已写出，未产出任何替换稿。")
    else:
        c = result["result"]["counts"]
        print(f"{result['case_id']}: 目标 {c['total']} 段，替换 {c['replaced']}，保持原样 {c['no_change']}")
        for r in result["result"]["replacements"]:
            print(f"  {r['target_id']} {r['verdict']} | 规则 {[e['rule_id'] for e in r['rules']] or '—'}"
                  f" | {r['reason']['code'] if r.get('reason') else 'ok'}")
        for e in result["result"]["edits"][:3]:
            print(f"  {e['edit_id']} {e['rule_id']}: 「{e['before_fragment']}」→「{e['after_fragment']}」")
    print(f"产物: {os.path.join(out_dir, 'result.json')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
