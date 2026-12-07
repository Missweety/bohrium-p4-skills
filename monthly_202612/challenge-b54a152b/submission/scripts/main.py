#!/usr/bin/env python3
"""讨论起草中的冗余防御性表达预防：按研究记录与提纲写出讨论正文。

纯标准库、离线、规则式。三类信息分开处理：
- 研究事实（findings / negative_findings）→ 直述，保留方向与强度；
- 真实限制（limitations）→ 保留为设计边界，不写成“缺陷”；
- 待核实问题（unverified）→ 明确写“本研究未作评估，尚待验证”，不当成研究缺陷；
- 未来建议（recommendations）→ 写成“后续研究可……”，不反推当前结论。
生成后自检：无空泛退让套话、待核实项未被写成发现、每个论断可回溯到提纲条目。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

VERSION = "1.0.0"
ORDER = ["finding", "negative", "limitation", "unverified", "recommendation"]
TYPES = set(ORDER)

FORBIDDEN = [
    "可能存在其他未测量的混杂因素", "可能存在其他混杂因素", "可能不具有普适性",
    "由于各种原因", "受限于客观条件", "不能排除所有", "普遍适用于所有",
    "在所有情况下", "众所周知", "不言而喻",
]
NUM = re.compile(r"\d+(?:\.\d+)?")
REQUIRED_TOP = ("case_id", "style", "research_record", "outline")
REQUIRED_RECORD = ("design", "findings", "negative_findings", "limitations")


def clean_text(s):
    return re.sub(r"[。；;！!？?]+$", "", str(s or "").strip())


def record_index(record):
    idx = {}
    for key in ("findings", "negative_findings", "limitations", "future_work"):
        for item in record.get(key) or []:
            if isinstance(item, dict) and item.get("id"):
                idx[item["id"]] = {"kind": key, "text": item.get("text") or "",
                                   "strength": item.get("strength") or "reported"}
    return idx


def render(item, ref):
    typ = item["type"]
    if typ == "finding":
        strength = (ref or {}).get("strength") or "reported"
        frame = "描述性结果显示，" if strength == "descriptive" else "本研究发现，"
        return f"{frame}{clean_text(ref['text'])}。"
    if typ == "negative":
        return f"本研究的阴性结果为：{clean_text(ref['text'])}。"
    if typ == "limitation":
        return f"本研究的限制在于：{clean_text(ref['text'])}。"
    if typ == "unverified":
        claim = clean_text(item.get("claim") or (ref or {}).get("text") or "")
        return f"关于{claim}，本研究未作评估，尚待后续研究验证。"
    if typ == "recommendation":
        text = clean_text(item.get("claim") or (ref or {}).get("text") or "")
        return f"后续研究可{text}。"
    raise ValueError(typ)


def validate(case):
    missing, problems = [], []
    if not isinstance(case, dict):
        return ["case"], problems
    for key in REQUIRED_TOP:
        if key not in case or case[key] in (None, "", [], {}):
            missing.append(key)
    if missing:
        return missing, problems

    style = case.get("style") or {}
    wr = style.get("word_range")
    if not (isinstance(wr, list) and len(wr) == 2 and all(isinstance(x, int) for x in wr)
            and wr[0] <= wr[1]):
        missing.append("style.word_range")

    record = case.get("research_record") or {}
    for key in REQUIRED_RECORD:
        if key not in record:
            missing.append(f"research_record.{key}")
    if missing:
        return missing, problems

    idx = record_index(record)
    for i, item in enumerate(case.get("outline") or []):
        if not isinstance(item, dict):
            missing.append(f"outline[{i}]")
            continue
        if not item.get("item_id"):
            missing.append(f"outline[{i}].item_id")
        typ = item.get("type")
        if typ not in TYPES:
            problems.append({"code": "unknown_outline_type",
                             "detail": f"outline[{i}].type={typ} 不在 {sorted(TYPES)} 内",
                             "items": [item.get("item_id")]})
            continue
        if typ in ("finding", "negative", "limitation"):
            ref = item.get("ref")
            if not ref:
                problems.append({"code": "outline_item_incomplete",
                                 "detail": f"{item.get('item_id')} 缺 ref", "items": [item.get("item_id")]})
            elif ref not in idx:
                problems.append({"code": "unknown_source_ref",
                                 "detail": f"{item.get('item_id')} 引用的 {ref} 不在 research_record 中",
                                 "items": [{"item_id": item.get("item_id"), "ref": ref}]})
        else:
            if not (item.get("claim") or item.get("ref")):
                problems.append({"code": "outline_item_incomplete",
                                 "detail": f"{item.get('item_id')} 缺 claim/ref", "items": [item.get("item_id")]})
            elif item.get("ref") and item["ref"] not in idx:
                problems.append({"code": "unknown_source_ref",
                                 "detail": f"{item.get('item_id')} 引用的 {item['ref']} 不在 research_record 中",
                                 "items": [{"item_id": item.get("item_id"), "ref": item["ref"]}]})
    return missing, problems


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
        return {"case_id": case_id,
                "result": {"text": "", "paragraphs": [], "claim_ledger": [], "counts": {},
                           "self_check": {}},
                "evidence": [], "status": "blocked", "uncertainties": [],
                "reason": reasons[0] if len(reasons) == 1 else reasons}, 2

    idx = record_index(case["research_record"])
    buckets = {t: [] for t in ORDER}
    ledger = []
    for item in case["outline"]:
        ref = idx.get(item.get("ref")) if item.get("ref") else None
        sentence = render(item, ref)
        buckets[item["type"]].append((item, sentence))
        ledger.append({
            "sentence": sentence, "item_id": item["item_id"], "type": item["type"],
            "record_ref": item.get("ref"), "record_text": (ref or {}).get("text", ""),
            "strength": (ref or {}).get("strength", "n/a" if not ref else "reported"),
            "render_rule": f"TPL_{item['type'].upper()}",
        })

    groups = [
        ("P1", ["finding", "negative"], "主要发现"),
        ("P2", ["limitation"], "研究边界"),
        ("P3", ["unverified", "recommendation"], "待验证问题与后续工作"),
    ]
    paragraphs, paragraphs_meta = [], []
    for pid, types, role in groups:
        sents = [s for t in types for _, s in buckets[t]]
        if not sents:
            continue
        text = "".join(sents)
        paragraphs.append(text)
        paragraphs_meta.append({"para_id": pid, "role": role, "text": text,
                                "item_ids": [i["item_id"] for t in types for i, _ in buckets[t]]})
    full = "\n\n".join(paragraphs)

    wr = case["style"]["word_range"]
    compact_len = len(re.sub(r"\s", "", full))
    found = [f for f in FORBIDDEN if f in full]
    unverified_conflict = [l["sentence"] for l in ledger
                           if l["type"] == "unverified" and re.search(r"研究发现|结果表明|证实", l["sentence"])]
    record_nums = set(NUM.findall(json.dumps(case["research_record"], ensure_ascii=False)))
    out_nums = set(NUM.findall(full))
    self_check = {
        "forbidden_phrases_found": found,
        "unverified_not_claimed_as_finding": not unverified_conflict,
        "all_claims_traced": all(l["record_ref"] or l["type"] in ("unverified", "recommendation")
                                 for l in ledger),
        "invented_numbers": sorted(out_nums - record_nums),
    }
    within = wr[0] <= compact_len <= wr[1]
    counts = {"chars": len(full), "compact_chars": compact_len, "sentences": len(ledger),
              "word_range": wr, "within_range": within,
              "paragraphs": len(paragraphs)}
    status = "success" if within and not found and not unverified_conflict else "partial"
    uncertainties = []
    if not within:
        uncertainties.append({"note": f"正文 {compact_len} 字，不在 {wr} 范围内；未用套话凑字数。"})
    if found:
        uncertainties.append({"note": f"命中禁用套话：{found}"})

    return {
        "case_id": case_id,
        "result": {"text": full, "paragraphs": paragraphs_meta, "claim_ledger": ledger,
                   "counts": counts, "self_check": self_check},
        "evidence": [{"item_id": l["item_id"], "type": l["type"], "record_ref": l["record_ref"],
                      "record_text": l["record_text"], "sentence": l["sentence"]} for l in ledger],
        "status": status, "uncertainties": uncertainties,
        "run": {"version": VERSION, "argv": argv, "elapsed_s": round(time.time() - started, 3),
                "templates": len(ORDER), "network": "offline"},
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
    ap = argparse.ArgumentParser(description="讨论起草（防冗余防御性表达）")
    ap.add_argument("input", nargs="?")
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
        result = {"case_id": None,
                  "result": {"text": "", "paragraphs": [], "claim_ledger": [], "counts": {},
                             "self_check": {}},
                  "evidence": [], "status": "blocked", "uncertainties": [],
                  "reason": {"code": "input_unreadable", "detail": str(exc)}}
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"blocked: {exc}")
        return 2

    result, code = build_result(case, argv)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "draft.md"), "w", encoding="utf-8") as f:
        f.write(result["result"]["text"] + "\n")
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write(f"input={used}\nstatus={result['status']}\n")
        f.write(f"counts={json.dumps(result['result'].get('counts', {}), ensure_ascii=False)}\n")
        f.write(f"argv={' '.join(argv)}\n")

    if result["status"] == "blocked":
        reason = result["reason"]
        detail = reason.get("fields") or reason.get("items") or reason.get("detail")
        print(f"blocked: {reason['code']} -> {json.dumps(detail, ensure_ascii=False)}")
        print("result.json 已写出，未产出正文。")
    else:
        c = result["result"]["counts"]
        print(f"{result['case_id']}: {c['paragraphs']} 段 {c['compact_chars']} 字"
              f"（范围 {c['word_range']}，{'在范围内' if c['within_range'] else '超出范围'}）；"
              f"论断 {c['sentences']} 条，禁用套话 {result['result']['self_check']['forbidden_phrases_found']}")
        print("--- 正文 ---")
        print(result["result"]["text"])
    return code


if __name__ == "__main__":
    sys.exit(main())
