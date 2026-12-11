#!/usr/bin/env python3
"""语境判别：AI 特征是否构成编辑问题。

对脚本给出的每个候选表达，输出"应修改 / 应保留"的二元判断、观察到的形式特征、
语境功能、可回查依据与处理方向。不改写原文，不扩大候选范围。

实现方式：纯标准库 + 规则表（形式特征表 FEATURES、语境保护表 GUARDS）。
规则命中只作为"观察到的表达特征"，是否构成编辑问题由语境保护规则决定；
两者都命中的候选判为应保留，并在输出中写明保护理由。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

VERSION = "1.0.1"
REVISE = "revise"
KEEP = "keep"

# (规则号, 名称, 正则, 形式说明, 若判修改则处理方向, 判修改时不得丢失的内容)
FEATURES = [
    ("F01", "强调导入语", r"值得注意的是|值得关注的是|需要强调的是|值得一提的是|不可否认的是",
     "句首强调标记，用于抬高后续命题的重要性",
     "删除强调标记，直接陈述被强调的命题", "被强调的命题本身及其限定词"),
    ("F02", "通用开场铺垫", r"随着[^。；]{0,20}?(?:发展|进步|深入|普及)|近年来[，,]",
     "以学科整体趋势开篇，未指向具体研究缺口",
     "改为具体的研究缺口或未解决问题", "原文给出的领域、对象与时间范围"),
    ("F03", "空泛意义评价", r"具有(?:重要|重大)的?(?:理论|现实|实践|指导)意义|发挥(?:着)?(?:重要|关键)作用",
     "对研究价值作空泛评价，缺少可核验指向",
     "替换为可核验的具体结论或删去评价", "已报告的结果、效应方向与适用对象"),
    ("F04", "机械编号结构", r"首先[^。]{0,80}?其次|一方面[^。]{0,120}?另一方面|第一[，,][^。]{0,60}?第二[，,]",
     "以序号词组织并列信息，论述性文本中易显机械",
     "仅在论述性段落合并为因果/递进表述", "步骤先后顺序与并列项之间的真实关系"),
    ("F05", "比较套式", r"(?:相比|相较于|与[^。]{0,20}?相比)[^。]{0,40}?(?:更|显著|明显)",
     "比较句式，比较基准与统计支持需要核对",
     "核对比较基准与统计量后收紧表述", "比较基准、比较方向与统计显著性"),
    ("F06", "总结套语", r"综上所述|总而言之|总的来说|由此可见",
     "段落收束套语，信息量低",
     "删除套语，保留其后的结论", "结论内容及其条件限定"),
    ("F07", "模糊归属", r"(?:研究表明|研究显示|有学者(?:指出|认为)|众多研究|大量研究|文献(?:表明|显示))",
     "以无具体出处的转述承担证据功能",
     "补引文落点，或改为本研究结果的直述", "被转述主张的原始出处与主张强度"),
    ("F08", "程度拔高", r"极大(?:地)?|全面(?:提升|提高)|充分(?:证明|说明)|显著(?:提升|改善)(?![^。]{0,20}[Pp]\s*[=＜<])",
     "程度副词抬高结论力度，可能超出数据支持",
     "按实际统计结果下调力度副词", "效应方向、效应量与统计检验结果"),
    ("F09", "定义铺垫", r"所谓[^。]{0,20}?(?:是指|指的是)",
     "定义前的口语化铺垫",
     "删除铺垫词，保留完整定义句", "定义的完整外延与判定阈值"),
    ("F10", "让步转折套式", r"尽管[^。]{0,40}?[，,]?(?:但是|但|然而)",
     "让步—转折套式，让步内容可能是真实限制",
     "确认让步内容是否为真实限制后再决定是否压缩", "让步分句中的真实限制或阴性结果"),
]

# (规则号, 名称, 正则, 保护对象, 检查范围 candidate|paragraph)
GUARDS = [
    ("G01", "正式定义", r"定义为|是指|指的是|称为|界定为|本文将其定义为",
     "术语定义与判定阈值", "candidate"),
    ("G02", "方法步骤与顺序", r"第一步|按(?:以下|如下)?顺序|依次|随后|先[^。]{0,20}?再[^。]{0,20}?最后",
     "方法步骤及其先后顺序", "candidate"),
    ("G03", "证据与适用限定", r"仅(?:包括|限于|针对|来自|适用)|限于|样本量|置信区间|不适用于|只包括|"
                              r"95%\s*(?:CI|置信区间)|单中心|非随机|回顾性",
     "证据范围与适用边界", "candidate"),
    ("G04", "否定与排除结论", r"并未|尚未|未能|不支持|不显著|无显著差异|未观察到|不能排除",
     "否定范围与阴性结果", "candidate"),
    ("G05", "定量结果陈述", r"\d+(?:\.\d+)?\s*(?:%|mm|cm|mL|mg|kg|m/s|℃|倍|例|人|份|天|周)"
                          r"|[Pp]\s*[=＜<]\s*0?\.\d+",
     "可精确比对的数值与统计量", "paragraph"),
    ("G06", "引文落点", r"\[\d+(?:\s*[-,]\s*\d+)*\]|（[^（）]{0,40}?\d{4}[a-z]?[^（）]{0,10}?）",
     "引文归属与出处落点", "paragraph"),
]

REQUIRED_TOP = ("case_id", "manuscript", "candidates")
REQUIRED_CAND = ("candidate_id", "text")


def _rx(pattern, text):
    return re.search(pattern, text or "")


def find_features(text):
    out = []
    for fid, name, pat, desc, advice, must_keep in FEATURES:
        m = _rx(pat, text)
        if m:
            out.append({
                "feature_id": fid, "name": name, "description": desc,
                "matched": m.group(0), "advice": advice, "must_keep": must_keep,
            })
    return out


def sentence_context(paragraph, start, end):
    boundaries = r"[。！？!?；;\n]|(?<!\d)\.(?=\s|$)"
    left = max((m.end() for m in re.finditer(boundaries, paragraph[:start])), default=0)
    closing = re.search(boundaries, paragraph[end:])
    right = end + closing.end() if closing else len(paragraph)
    return paragraph[left:right]


def find_guards(cand_text, context):
    out = []
    for gid, name, pat, protected, scope in GUARDS:
        target = cand_text if scope == "candidate" else context
        m = _rx(pat, target)
        if m:
            out.append({
                "guard_id": gid, "name": name, "protected": protected,
                "scope": "candidate_text" if scope == "candidate" else "sentence_context",
                "matched": m.group(0),
            })
    return out


def validate(case):
    """返回 (missing_fields, problems)。missing_fields 非空即 blocked。"""
    missing, problems = [], []
    if not isinstance(case, dict):
        return ["case"], ["输入不是 JSON 对象"]
    for key in REQUIRED_TOP:
        if key not in case or case[key] in (None, "", [], {}):
            missing.append(key)
    if missing:
        return missing, problems

    if not isinstance(case["manuscript"], list):
        missing.append("manuscript[]")
    else:
        for i, para in enumerate(case["manuscript"]):
            if not isinstance(para, dict):
                missing.append(f"manuscript[{i}]")
                continue
            if not para.get("para_id"):
                missing.append(f"manuscript[{i}].para_id")
            if not isinstance(para.get("text"), str) or not para["text"].strip():
                missing.append(f"manuscript[{i}].text")

    if not isinstance(case["candidates"], list):
        missing.append("candidates[]")
    else:
        for i, cand in enumerate(case["candidates"]):
            if not isinstance(cand, dict):
                missing.append(f"candidates[{i}]")
                continue
            for key in REQUIRED_CAND:
                if not cand.get(key):
                    missing.append(f"candidates[{i}].{key}")

    ids = [c.get("candidate_id") for c in case.get("candidates", []) if isinstance(c, dict)]
    dup = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup:
        problems.append({"code": "duplicate_candidate_id", "detail": "候选编号重复", "items": dup})
    return missing, problems


def judge(case):
    paras = {p["para_id"]: p["text"] for p in case["manuscript"]}
    locked = set(case.get("locked_paragraphs") or [])
    judgments, evidence, uncertainties, anchor_errors = [], [], [], []

    for cand in case["candidates"]:
        cid = cand["candidate_id"]
        ctext = cand["text"]
        pid = cand.get("para_id")
        if pid is None:
            matched = [key for key, paragraph in paras.items() if ctext in paragraph]
            if len(matched) > 1:
                anchor_errors.append({"candidate_id": cid, "para_id": None,
                                      "detail": "候选文本在多个段落出现，需明确 para_id"})
                continue
            pid = matched[0] if matched else None
        if pid is None or pid not in paras:
            anchor_errors.append({"candidate_id": cid, "para_id": pid,
                                  "detail": "candidate para_id 未出现在 manuscript 中"})
            continue
        ptext = paras[pid]
        pos = ptext.find(ctext)
        if pos < 0:
            anchor_errors.append({"candidate_id": cid, "para_id": pid,
                                  "detail": "候选文本未能逐字匹配所在段落"})
            continue

        if ptext.find(ctext, pos + 1) >= 0:
            anchor_errors.append({"candidate_id": cid, "para_id": pid,
                                  "detail": "候选文本在段落内重复，需提供更长的唯一候选文本"})
            continue
        features = find_features(ctext)
        guards = find_guards(ctext, sentence_context(ptext, pos, pos + len(ctext)))
        locator = {"para_id": pid, "char_start": pos, "char_end": pos + len(ctext),
                   "quote": ctext[:200]}

        if pid in locked:
            verdict = KEEP
            function = "锁定段落内的表达（作者指定不得判定为必改）"
            boundary = {"type": "protect", "items": ["作者锁定段落的原文表述"]}
            handling = "保留：该段在作者锁定范围内，只做记录，不建议任何删改。"
            basis = [f"locked_paragraphs 包含 {pid}"]
        elif guards:
            verdict = KEEP
            names = "、".join(g["name"] for g in guards)
            function = f"承担{names}功能，形式特征不构成编辑问题"
            boundary = {"type": "protect",
                        "items": sorted({g["protected"] for g in guards})}
            handling = ("保留：" + names + "是必须保护的学术功能；"
                        "形式特征只是观察记录，删除或改写会损失原意。")
            basis = [f"{g['guard_id']} {g['name']}（{g['scope']}）命中「{g['matched']}」"
                     for g in guards]
        elif features:
            verdict = REVISE
            function = "以形式化表达承担信息，缺少具体指向或可核验证据"
            boundary = {"type": "clean_only",
                        "items": sorted({f["must_keep"] for f in features})}
            handling = "；".join(f"修改：{f['advice']}" for f in features)
            basis = [f"{f['feature_id']} {f['name']} 命中「{f['matched']}」" for f in features]
        else:
            verdict = KEEP
            function = "未命中给定形式特征，语境功能为常规学术陈述"
            boundary = {"type": "protect", "items": ["原文命题及限定条件"]}
            handling = "保留：未命中候选特征，不扩大处理范围。"
            basis = ["未命中 FEATURES 中任何规则"]
            uncertainties.append({"candidate_id": cid,
                                  "note": "未命中形式特征，按不扩大候选范围原则保留。"})

        judgments.append({
            "candidate_id": cid,
            "verdict": verdict,
            "observed_features": features,
            "feature_ids": [f["feature_id"] for f in features],
            "context_function": function,
            "evidence": {"locator": locator, "basis": basis},
            "boundary": boundary,
            "handling": handling,
            "text_unchanged": True,
        })
        evidence.append({"candidate_id": cid, "para_id": pid, "char_span": [pos, pos + len(ctext)],
                         "quote": ctext, "rules": [f["feature_id"] for f in features] +
                         [g["guard_id"] for g in guards],
                         "verdict": verdict})

    return judgments, evidence, uncertainties, anchor_errors


def build_result(case, out_dir, argv):
    started = time.time()
    case_id = case.get("case_id") if isinstance(case, dict) else None
    missing, problems = validate(case)
    if missing or problems:
        reasons = []
        if missing:
            reasons.append({"code": "missing_required_field",
                            "detail": "输入缺少必需字段，不做猜测", "fields": missing})
        reasons.extend(problems)
        result = {
            "case_id": case_id,
            "result": {"judgments": [], "counts": {"revise": 0, "keep": 0, "total": 0}},
            "evidence": [],
            "status": "blocked",
            "uncertainties": [],
            "reason": reasons[0] if len(reasons) == 1 else reasons,
        }
        return result, 2

    judgments, evidence, uncertainties, anchor_errors = judge(case)
    if anchor_errors:
        return {
            "case_id": case_id,
            "result": {"judgments": [], "counts": {"revise": 0, "keep": 0, "total": 0}},
            "evidence": [],
            "status": "blocked",
            "uncertainties": anchor_errors,
            "reason": {"code": "candidate_anchor_not_found",
                       "detail": "候选锚点无法在 manuscript 中逐字定位，拒绝按记忆判断",
                       "items": anchor_errors},
        }, 2

    counts = {"revise": sum(1 for j in judgments if j["verdict"] == REVISE),
              "keep": sum(1 for j in judgments if j["verdict"] == KEEP),
              "total": len(judgments)}
    status = "success" if counts["total"] == len(case["candidates"]) else "partial"
    result = {
        "case_id": case_id,
        "result": {"judgments": judgments, "counts": counts, "edits": []},
        "evidence": evidence,
        "status": status,
        "uncertainties": uncertainties,
        "run": {"version": VERSION, "argv": argv, "elapsed_s": round(time.time() - started, 3),
                "rules": {"features": len(FEATURES), "guards": len(GUARDS)},
                "text_modified": False},
    }
    return result, 0 if status == "success" else 1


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
    ap = argparse.ArgumentParser(description="AI 特征语境判别（二元判断，不改写原文）")
    ap.add_argument("input", nargs="?", help="case.json 或包含 case.json 的目录")
    ap.add_argument("--input", dest="input_opt")
    ap.add_argument("--out", dest="out", default=None)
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
                  "result": {"judgments": [], "counts": {"revise": 0, "keep": 0, "total": 0}},
                  "evidence": [], "status": "blocked", "uncertainties": [],
                  "reason": {"code": "input_unreadable", "detail": str(exc)}}
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"blocked: {exc}")
        return 2

    result, code = build_result(case, out_dir, argv)
    out_path = os.path.join(out_dir, "result.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write(f"input={used}\nstatus={result['status']}\n")
        f.write(f"counts={json.dumps(result['result']['counts'], ensure_ascii=False)}\n")
        f.write(f"rules={len(FEATURES)} features, {len(GUARDS)} guards\n")
        f.write(f"argv={' '.join(argv)}\n")

    if result["status"] == "blocked":
        reason = result["reason"]
        detail = reason.get("fields") or reason.get("items") or reason.get("detail")
        print(f"blocked: {reason['code']} -> {json.dumps(detail, ensure_ascii=False)}")
        print("result.json 已写出，未产出任何判断。")
    else:
        c = result["result"]["counts"]
        print(f"{result['case_id']}: 候选 {c['total']} 项，应修改 {c['revise']}，应保留 {c['keep']}")
        for j in result["result"]["judgments"][:3]:
            print(f"  {j['candidate_id']} {j['verdict']} | {j['context_function'][:40]}")
    print(f"产物: {os.path.join(out_dir, 'result.json')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
