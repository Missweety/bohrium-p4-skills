#!/usr/bin/env python3
"""去除稿件中的冗余防御性表达：只清无据疑虑，保住有据限定。

纯标准库、离线、规则式。逐句识别防御性表达（D01—D06），再逐条回查研究记录：
句中出现研究已报告的限定、阴性结果或作者建议 → 整句保护，不删；
无记录支持 → 删除该表达片段（片段含数值则不删，避免改动事实）。
同一空泛退让在全文重复出现时只保留首次，其余视为冗余削弱。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

VERSION = "1.0.0"

# (规则号, 名称, 正则, 依据说明)
RULES = [
    ("D01", "空泛让步",
     r"尽管[^。；]{0,30}?(?:局限|不足|限制|缺陷)[^。；]{0,12}?[，,]\s*(?:但|然而)[，,]?",
     "让步分句未指向研究记录中的任何具体限制，属无据退让"),
    ("D02", "扩大前提再否认",
     r"在(?:所有|任何|各种|一切)(?:情况|条件|情形|场景)下[，,]?",
     "先把结论扩到全称范围再讨论例外，材料未支持该全称前提"),
    ("D03", "无据疑虑",
     r"(?:可能|或许)(?:还)?(?:会)?存在(?:其他|一些|某些|诸多)?(?:尚未测量|未测量|未知|潜在)的?"
     r"(?:混杂|干扰|影响因素|因素|变量)[^。；，,]{0,12}",
     "列举材料未报告的干扰因素，属无据疑虑"),
    ("D04", "泛化免责",
     r"不(?:能|可)排除[^。；]{0,24}",
     "以“不能排除”收尾但未给出具体机制或证据，削弱已有发现"),
    ("D05", "重复削弱",
     r"结论(?:仍)?(?:需|需要)(?:要)?谨慎(?:解读|对待|看待)|尚(?:需|待)(?:进一步)?(?:验证|证实|研究)",
     "同一空泛退让在全文重复出现，保留首次，其余删除"),
    ("D06", "空泛未来研究",
     r"未来(?:仍)?(?:需要|需|有待)(?:更多|进一步|开展更多的)?(?:大样本|多中心|长期)?的?(?:研究|验证|探索)[^。；]{0,8}",
     "以“未来需要更多研究”收尾但未指向具体问题，属空泛表态"),
]

SENT_SPLIT = re.compile(r"[^。！？；]+[。！？；]?")
DIGIT = re.compile(r"\d")
REQUIRED_RECORD_KEYS = ("design", "reported_limitations", "negative_findings")


def split_sentences(text):
    return [s for s in SENT_SPLIT.findall(text) if s]


def keywords(items):
    kws = set()
    for item in items or []:
        for part in re.split(r"[，,、；;。：:\s（）()]+", str(item)):
            if len(part) >= 2:
                kws.add(part)
    return kws


def support_hits(sentence, record_index):
    """返回句中被研究记录支持的条目列表，形如 [(类别, 原文条目)]。"""
    hits = []
    for category, items in record_index.items():
        for item in items:
            kws = keywords([item])
            if any(k in sentence for k in kws) or str(item) in sentence:
                hits.append((category, item))
    return hits


def cleanup(sentence):
    s = sentence
    for _ in range(6):
        before = s
        s = re.sub(r"[，,]{2,}", "，", s)
        s = re.sub(r"[，,]\s*([。！？；])", r"\1", s)
        s = re.sub(r"([。！？；])[，,、]", r"\1", s)
        s = re.sub(r"^[，,、；;]+", "", s)
        s = re.sub(r"[，,、]+$", "", s)
        if s == before:
            break
    if not re.sub(r"[。！？；，,、\s]", "", s):
        return ""
    return s


def strip_span(sentence, start, end):
    return sentence[:start] + sentence[end:]


def find_hits(sentence):
    hits = []
    for rid, name, pat, basis in RULES:
        for m in re.finditer(pat, sentence):
            if m.group(0).strip():
                hits.append({"rule_id": rid, "rule_name": name, "span": [m.start(), m.end()],
                             "fragment": m.group(0), "basis": basis})
    hits.sort(key=lambda h: h["span"][0])
    return hits


def validate(case):
    missing, problems = [], []
    if not isinstance(case, dict):
        return ["case"], problems
    if not case.get("case_id"):
        missing.append("case_id")
    draft = case.get("draft")
    if not isinstance(draft, dict) or not isinstance(draft.get("paragraphs"), list) or not draft.get("paragraphs"):
        missing.append("draft.paragraphs")
    else:
        for i, p in enumerate(draft["paragraphs"]):
            if not isinstance(p, dict):
                missing.append(f"draft.paragraphs[{i}]")
                continue
            if not p.get("para_id"):
                missing.append(f"draft.paragraphs[{i}].para_id")
            if not isinstance(p.get("text"), str) or not p["text"].strip():
                missing.append(f"draft.paragraphs[{i}].text")
    record = case.get("research_record")
    if not isinstance(record, dict):
        missing.append("research_record")
    else:
        for key in REQUIRED_RECORD_KEYS:
            if key not in record:
                missing.append(f"research_record.{key}")
            elif key != "design" and not isinstance(record[key], list):
                missing.append(f"research_record.{key}[]")
    if missing:
        return missing, problems

    ids = [p.get("para_id") for p in draft["paragraphs"]]
    dup = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup:
        problems.append({"code": "duplicate_para_id", "detail": "段落编号重复", "items": dup})
    return missing, problems


def process(case):
    record = case["research_record"]
    record_index = {
        "reported_limitation": list(record.get("reported_limitations") or []),
        "negative_finding": list(record.get("negative_findings") or []),
        "recommendation": list(record.get("recommendations") or []),
    }
    req = case.get("edit_requirements") or {}
    locked = set(req.get("locked_paragraphs") or [])

    # 全量句表，用于判断 D05 是否重复
    sentence_map = []
    for p in case["draft"]["paragraphs"]:
        for idx, sent in enumerate(split_sentences(p["text"])):
            sentence_map.append((p["para_id"], idx, sent))
    d05_positions = [(pid, idx) for pid, idx, s in sentence_map
                     if any(h["rule_id"] == "D05" for h in find_hits(s))]

    paragraphs, edits, protected, uncertainties = [], [], [], []
    counts = {"kept": 0, "edited": 0, "removed": 0, "protected": 0, "locked": 0}

    for p in case["draft"]["paragraphs"]:
        pid, text = p["para_id"], p["text"]
        if pid in locked:
            paragraphs.append({"para_id": pid, "before": text, "after": text, "status": "locked"})
            counts["locked"] += 1
            continue

        new_sentences = []
        for idx, sent in enumerate(split_sentences(text)):
            hits = find_hits(sent)
            if not hits:
                new_sentences.append(sent)
                counts["kept"] += 1
                continue

            sup = support_hits(sent, record_index)
            if sup:
                new_sentences.append(sent)
                counts["protected"] += 1
                protected.append({
                    "para_id": pid, "sentence": sent,
                    "reason": "句中限制/阴性结果/建议已在研究记录中报告，属必要限定，整句保留",
                    "record_ref": [{"category": c, "item": i} for c, i in sup],
                })
                continue

            removable = []
            for h in hits:
                if h["rule_id"] == "D05" and d05_positions and d05_positions[0] != (pid, idx):
                    removable.append(h)  # 非首次出现，按重复削弱删除
                elif h["rule_id"] == "D05":
                    removable.append({**h, "skip": True})  # 首次保留，交人工确认
                elif DIGIT.search(h["fragment"]):
                    removable.append({**h, "skip": True})  # 片段含数值，不删
                else:
                    removable.append(h)

            to_delete = sorted([h for h in removable if not h.get("skip")],
                               key=lambda h: h["span"][0], reverse=True)
            for h in [x for x in removable if x.get("skip")]:
                if h["rule_id"] == "D05":
                    uncertainties.append({"para_id": pid, "sentence": sent,
                                          "note": "D05 首次出现，可能为必要限定，保留并建议人工确认"})
                else:
                    uncertainties.append({"para_id": pid, "sentence": sent,
                                          "note": f"{h['rule_id']} 片段含数值，删除会影响事实，已保留"})
            if not to_delete:
                new_sentences.append(sent)
                counts["kept"] += 1
                continue

            before = sent
            for h in to_delete:
                s, e = h["span"]
                before = strip_span(before, s, e)
            after = cleanup(before)

            for h in sorted(to_delete, key=lambda x: x["span"][0]):
                edits.append({
                    "edit_id": None, "para_id": pid,
                    "rule_id": h["rule_id"], "rule_name": h["rule_name"],
                    "before_fragment": h["fragment"], "after_fragment": "",
                    "sentence_before": sent, "sentence_after": after,
                    "basis": h["basis"],
                    "record_check": "研究记录中未找到与删除片段对应的限制或阴性结果",
                })
            if after:
                new_sentences.append(after)
                counts["edited"] += 1
            else:
                counts["removed"] += 1

        after_text = "".join(new_sentences)
        paragraphs.append({"para_id": pid, "before": text, "after": after_text,
                           "status": "edited" if after_text != text else "unchanged"})
        if not after_text:
            paragraphs[-1]["status"] = "removed"

    for i, e in enumerate(edits, 1):
        e["edit_id"] = f"ED{i:02d}"

    full_text = "\n\n".join(p["after"] for p in paragraphs if p["after"])
    return paragraphs, edits, protected, uncertainties, counts, full_text


def build_result(case, argv):
    started = time.time()
    case_id = case.get("case_id") if isinstance(case, dict) else None
    missing, problems = validate(case)
    if missing or problems:
        reasons = []
        if missing:
            reasons.append({"code": "missing_required_field",
                            "detail": "输入缺少必需字段（研究记录必须显式给出已报告限制），不做猜测",
                            "fields": missing})
        reasons.extend(problems)
        return {
            "case_id": case_id,
            "result": {"text": "", "paragraphs": [], "edits": [], "protected": [], "counts": {}},
            "evidence": [], "status": "blocked", "uncertainties": [],
            "reason": reasons[0] if len(reasons) == 1 else reasons,
        }, 2

    paragraphs, edits, protected, uncertainties, counts, full_text = process(case)
    if not edits:
        uncertainties.append({"note": "未发现可安全清理的冗余防御性表达；原稿保持原样。"})
    status = "success"
    return {
        "case_id": case_id,
        "result": {"text": full_text, "paragraphs": paragraphs, "edits": edits,
                   "protected": protected, "counts": counts},
        "evidence": [{"edit_id": e["edit_id"], "para_id": e["para_id"], "rule_id": e["rule_id"],
                      "fragment": e["before_fragment"], "basis": e["basis"]} for e in edits]
                    + [{"para_id": p["para_id"], "protected": p["sentence"], "basis": p["record_ref"]}
                       for p in protected],
        "status": status, "uncertainties": uncertainties,
        "run": {"version": VERSION, "argv": argv, "elapsed_s": round(time.time() - started, 3),
                "rules": len(RULES), "text_modified": bool(edits)},
    }, 0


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
    ap = argparse.ArgumentParser(description="去除冗余防御性表达，保留有据限定")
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
                  "result": {"text": "", "paragraphs": [], "edits": [], "protected": [], "counts": {}},
                  "evidence": [], "status": "blocked", "uncertainties": [],
                  "reason": {"code": "input_unreadable", "detail": str(exc)}}
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"blocked: {exc}")
        return 2

    result, code = build_result(case, argv)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "revised.md"), "w", encoding="utf-8") as f:
        f.write(result["result"]["text"] + "\n")
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write(f"input={used}\nstatus={result['status']}\n")
        f.write(f"counts={json.dumps(result['result'].get('counts', {}), ensure_ascii=False)}\n")
        f.write(f"argv={' '.join(argv)}\n")

    if result["status"] == "blocked":
        reason = result["reason"]
        detail = reason.get("fields") or reason.get("items") or reason.get("detail")
        print(f"blocked: {reason['code']} -> {json.dumps(detail, ensure_ascii=False)}")
        print("result.json 已写出，未产出修订稿。")
    else:
        c = result["result"]["counts"]
        print(f"{result['case_id']}: 句子 保留 {c['kept']} / 清理 {c['edited']} / 整句删除 {c['removed']}"
              f" / 保护 {c['protected']} / 锁定 {c['locked']}；改动 {len(result['result']['edits'])} 处")
        for e in result["result"]["edits"][:4]:
            print(f"  {e['edit_id']} {e['rule_id']}: 「{e['before_fragment']}」→ 删除")
        print(f"修订稿: {os.path.join(out_dir, 'revised.md')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
