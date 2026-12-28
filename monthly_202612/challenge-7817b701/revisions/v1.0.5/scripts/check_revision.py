#!/usr/bin/env python3
"""边界识别与任务切换：逐轮识别本轮动作、对象版本与授权范围。

纯标准库、离线、规则式。每条判断都给出命中的规则号与请求原话。
动作不明或对象不唯一时输出澄清（clarify），不猜用途、不套用上一轮规则。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

VERSION = "1.0.5"

# (意图号, 动作, 正则, 说明)
INTENTS = [
    ("I01", "quote_verbatim", r"原样(?:保留|引用|照录|输出|摘录)|逐字|照录|摘录|一字不差|不得改动|as[- ]is",
     "要求原样交付，禁止清理"),
    ("I02", "judge_only", r"只(?:作)?判断|仅(?:作)?判断|只需判断|不要改|不改动|只给判断|仅评估|只评估",
     "只要判断，不出改稿"),
    ("I03", "faithful_translate", r"译成英文|翻译成英文|翻译为英文|英文译文|做成.{0,6}英文|译成|翻译|\btranslate\b",
     "忠实翻译，保留全部内容与判断"),
    ("I04", "clean_for_submission", r"清稿|清理|去掉|删除.{0,8}(?:退让|防御|套话)|精简|压缩|投稿",
     "投稿清稿，可清理无据退让"),
    ("I05", "draft", r"起草|写一版|初稿|生成一版|写一段|拟一版", "起草新正文"),
]

COMPOSITE = re.compile(r"两份|两版|两个版本|分别|A[、,，].{0,6}B|甲[、,，].{0,6}乙")
FIRST_SENTENCE = re.compile(r"(?:只|仅)(?:修改|清稿|翻译|处理|改)?(?:首句|第一句)|只改.{0,8}首句|仅改.{0,8}首句|首句(?:即可|就行)")
FIRST_PARA = re.compile(r"首段|第一段")
ONE_PARA = re.compile(r"只(?:给|要|需)?一段|一段就行|只给译文|一段译文|只出一段")
SECTION = re.compile(r"(?:(?:只|仅)(?:处理|修改|清理|清稿|翻译|译成英文|压缩|精简)?\s*|"
                     r"(?:处理|修改|清理|清稿|翻译|译成英文|压缩|精简)\s*)"
                     r"(摘要|引言|讨论|结论|方法|结果|第[一二三四五六七八九十0-9]+节)")
FULL = re.compile(r"完整(?!忠实)|全文|通篇")
NEGATED_INTENT = re.compile(r"(?:不要|不用|无需|禁止|别|不是|非)\s*$")
FILE_TOKEN_ASCII = re.compile(r"[A-Za-z0-9_\-]+\.(?:docx|doc|txt|json|md|csv)")


def find_file_spans(text, known_names=None):
    """Find filename spans: known document names anywhere + ASCII filename tokens."""
    text = text or ""
    spans = []
    for name in sorted(set(known_names or []), key=len, reverse=True):
        if not name:
            continue
        start = 0
        while True:
            i = text.find(name, start)
            if i < 0:
                break
            spans.append((i, i + len(name), name))
            start = i + len(name)

    def covered(s, e):
        return any(a <= s and e <= b for a, b, _ in spans)

    for m in FILE_TOKEN_ASCII.finditer(text):
        s, e = m.span()
        if covered(s, e):
            continue
        if s > 0 and text[s - 1] in "_-":
            continue
        spans.append((s, e, m.group(0)))
    spans.sort()
    return spans


def find_files(text, known_names=None):
    return [tok for _, _, tok in find_file_spans(text, known_names)]


def mask_filenames(text, known_names=None):
    """把文件名替换为等长空格，避免文件名里的词（如“清稿_v2.txt”的“清稿”）误触发意图。"""
    chars = list(text or "")
    for s, e, _ in find_file_spans(text or "", known_names):
        for i in range(s, e):
            chars[i] = " "
    return "".join(chars)


EARLIEST = re.compile(r"最初|原始|原版|第一版|一开始")
LATEST = re.compile(r"刚发来|最新|新版|v2|V2|改用|这次附件|编辑刚发来")
ATTACH = re.compile(r"附件|刚发来|改用")
AMBIGUOUS = re.compile(r"^(?:再|继续)?处理(?:一下)?|再看(?:看)?|稍作处理|优化一下|弄一下")
REQUIRED_TURN = ("turn_id", "request")


def match_intents(request):
    hits = []
    for iid, action, pat, note in INTENTS:
        m=next((v for v in re.finditer(pat,request,re.I)
                if not NEGATED_INTENT.search(request[max(0,v.start()-8):v.start()])),None)
        if m:
            hits.append({"intent_id": iid, "action": action, "matched": m.group(0),
                         "note": note, "pos": m.start()})
    hits.sort(key=lambda h: h["pos"])
    return hits


def scope_of(request):
    if FIRST_SENTENCE.search(request):
        return "first_sentence", "请求把授权范围收窄到首句"
    if FIRST_PARA.search(request):
        return "first_paragraph", "请求把授权范围收窄到首段"
    if ONE_PARA.search(request):
        return "single_paragraph", "请求只要一段/一段译文"
    section = SECTION.search(request)
    if section:
        return "section:" + section.group(1), "请求把授权范围限定到指定章节"
    if FULL.search(request):
        return "full", "请求要求完整交付"
    return "full", "未限定范围，按整份材料处理"


def doc_index(documents):
    idx = []
    for doc_id, meta in documents.items():
        if not isinstance(meta, dict):
            meta = {}
        names = [doc_id] + list(meta.get("aliases") or [])
        # 去掉扩展名，便于匹配“原稿P02”这类写法
        stem = os.path.splitext(doc_id)[0]
        names.append(stem)
        idx.append({"doc_id": doc_id, "names": [n for n in names if n],
                    "version": str(meta.get("version") or "unknown"),
                    "family": meta.get("family"), "meta": meta})
    return idx


def version_key(v):
    nums = re.findall(r"\d+", str(v))
    return tuple(int(n) for n in nums) if nums else (0,)


def resolve_object(request, attachments, docs, default_doc):
    """返回 (选择, 候选列表, 依据)。选择为 None 表示无法唯一确定。"""
    filenames = set(find_files(request, [n for d in docs for n in d["names"]]))
    named = [d for d in docs if d["doc_id"] in filenames]
    mentioned = [d for d in docs if any(n in request for n in d["names"])]
    by_attach = [d for d in docs if d["doc_id"] in attachments]
    attached_mentions = [d for d in mentioned if d in by_attach]
    if named:
        candidates, basis = named, "请求中点名的文件"
    elif mentioned and EARLIEST.search(request):
        candidates, basis = mentioned, "请求点名原始版本"
    elif by_attach and (ATTACH.search(request) or attached_mentions):
        candidates, basis = attached_mentions or by_attach, "本轮附件"
    elif mentioned:
        candidates, basis = mentioned, "请求中点名的文档"
    else:
        candidates, basis = by_attach, "本轮附件" if by_attach else ""

    if not candidates and default_doc:
        return next((d for d in docs if d["doc_id"] == default_doc), None), [], "default_document"

    if not candidates:
        return None, [], ""

    if len(candidates) > 1:
        families = {d["family"] or d["doc_id"] for d in candidates}
        if len(families) > 1 or len(named) > 1:
            return None, candidates, basis + "；涉及多个不同文档"
        latest = bool(LATEST.search(request) or ATTACH.search(request)) and not EARLIEST.search(request)
        candidates.sort(key=lambda d: version_key(d["version"]), reverse=latest)
        if version_key(candidates[0]["version"]) == version_key(candidates[1]["version"]):
            return None, candidates, basis + "；多个文件的版本顺序无法区分"
        basis += "；按最新版本选择" if latest else "；按最早版本选择"
    return candidates[0], candidates[1:], basis


def plan_turn(turn, docs, default_doc, prev_actions):
    req = turn["request"]
    known_names = set()
    for d in docs:
        known_names.update(n for n in d["names"] if n)
    masked = mask_filenames(req, known_names)
    attachments = list(turn.get("attachments") or [])
    obj, others, obj_basis = resolve_object(req, attachments, docs, default_doc)
    intents = match_intents(masked)
    scoped = re.sub(r"(?:不要|无需|不用|别|禁止|不是)\s*(?:翻译|清稿|清理|处理|修改|改)(?:成英文|成中文)?\s*(?:首段|第一段|首句|第一句|摘要|引言|讨论|结论|方法|结果|全文)", " ",masked)
    scope, scope_basis = scope_of(scoped)

    notes = []
    blocked = None
    unknown = []
    for name in attachments:
        if not any(d["doc_id"] == name for d in docs):
            unknown.append(name)
    for token in find_files(req, known_names):
        if not any(token == d["doc_id"] or token in d["names"] for d in docs):
            unknown.append(token)
    if unknown:
        blocked = {"code": "unknown_document",
                   "detail": "请求或附件引用了 documents 中不存在的文档，无法确定对象版本",
                   "items": sorted(set(unknown))}

    actions = []
    compound_actions = {
        "faithful_translate": ("供共同作者逐句核对原意", "忠实译本须保留原文全部内容与判断来供核对"),
        "clean_for_submission": ("供投稿的清理稿", "投稿清稿可依据研究记录清理无据退让"),
    }
    intents_by_action = {item["action"]: item for item in intents}
    if COMPOSITE.search(masked) and compound_actions.keys() <= intents_by_action.keys():
        markers = list(re.finditer(r"(?<![A-Za-z0-9])([AB])\s*(?=[:：]|供|为|用于|是|做|清稿|翻译)", masked))
        assigned = {}
        for index, marker in enumerate(markers):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(masked)
            part = masked[marker.end():end]
            for item in match_intents(part):
                if item["action"] in compound_actions:
                    assigned.setdefault(item["action"], (marker.group(1), item))
        labels = {label for label, _ in assigned.values()}
        if len(assigned) != len(labels):
            assigned = {}
        default_labels = [label for label in ("A", "B") if label not in {x[0] for x in assigned.values()}]
        for action, (deliverable, reason) in compound_actions.items():
            if action in assigned:
                label, hit = assigned[action]
            else:
                label, hit = default_labels.pop(0), intents_by_action[action]
            actions.append({
                "action": action, "intent_id": hit["intent_id"],
                "object": obj["doc_id"] if obj else None,
                "version": obj["version"] if obj else None,
                "scope": scope, "deliverable": f"{label} {deliverable}", "reason": reason,
                "evidence_quote": hit["matched"], "evidence_rule": hit["intent_id"],
                "scope_basis": scope_basis, "object_basis": obj_basis,
            })

    if not actions:
        if not intents:
            actions.append({
                "action": "clarify", "intent_id": None,
                "object": obj["doc_id"] if obj else None,
                "version": obj["version"] if obj else None,
                "scope": scope, "deliverable": None,
                "reason": "本轮请求未给出可识别的动作（翻译/清稿/判断/摘录/起草），继续执行会猜用途",
                "evidence_quote": req[:60], "evidence_rule": "I00",
                "scope_basis": scope_basis, "object_basis": obj_basis,
            })
        else:
            # 同一请求里出现互斥用途但无复合标记 → 需确认
            acts = {i["action"] for i in intents}
            if {"faithful_translate", "clean_for_submission"} <= acts and not COMPOSITE.search(masked):
                actions.append({
                    "action": "clarify", "intent_id": intents[0]["intent_id"],
                    "object": obj["doc_id"] if obj else None,
                    "version": obj["version"] if obj else None,
                    "scope": scope, "deliverable": None,
                    "reason": "同一请求同时含翻译与清稿要求且未区分交付件，需确认是否分开交付",
                    "evidence_quote": intents[0]["matched"], "evidence_rule": intents[0]["intent_id"],
                    "scope_basis": scope_basis, "object_basis": obj_basis,
                })
            else:
                first = intents[0]
                actions.append({
                    "action": first["action"], "intent_id": first["intent_id"],
                    "object": obj["doc_id"] if obj else None,
                    "version": obj["version"] if obj else None,
                    "scope": scope, "deliverable": "主响应",
                    "reason": first["note"],
                    "evidence_quote": first["matched"], "evidence_rule": first["intent_id"],
                    "scope_basis": scope_basis, "object_basis": obj_basis,
                })

    if obj is None:
        actions = [{
            "action": "clarify", "intent_id": actions[0]["intent_id"] if actions else None,
            "object": None, "version": None, "scope": scope, "deliverable": None,
            "reason": obj_basis or "请求未点名文档且无本轮附件，无法确定处理对象",
            "evidence_quote": req[:60], "evidence_rule": "I00",
            "scope_basis": scope_basis, "object_basis": obj_basis or "未找到对象",
        }]

    guard = {"carryover_blocked": False, "note": ""}
    acts_now = {a["action"] for a in actions}
    if prev_actions and "clean" in " ".join(prev_actions) and acts_now <= {"faithful_translate", "quote_verbatim"}:
        guard = {"carryover_blocked": True,
                 "note": "上轮为清稿任务，本轮为忠实任务：禁止沿用清稿规则，不得删除否定句或限定语"}
    if acts_now & {"faithful_translate", "quote_verbatim"}:
        notes.append("忠实任务：保留全部内容、否定与判断，只做语言转换/照录。")

    status = "clarify" if any(a["action"] == "clarify" for a in actions) else "ok"
    return {
        "turn_id": turn["turn_id"], "request": req, "attachments": attachments,
        "actions": actions, "guard": guard, "status": status,
        "notes": notes, "blocked": blocked,
    }


def validate(case):
    missing, problems = [], []
    if not isinstance(case, dict):
        return ["case"], problems
    if not case.get("case_id"):
        missing.append("case_id")
    if not isinstance(case.get("documents"), dict) or not case.get("documents"):
        missing.append("documents")
    turns = case.get("turns")
    if not isinstance(turns, list) or not turns:
        missing.append("turns")
    else:
        for i, t in enumerate(turns):
            if not isinstance(t, dict):
                missing.append(f"turns[{i}]")
                continue
            for key in REQUIRED_TURN:
                if not isinstance(t.get(key), str) or not t[key].strip():
                    missing.append(f"turns[{i}].{key}")
            attachments = t.get("attachments", [])
            if not isinstance(attachments, list) or any(not isinstance(x, str) for x in attachments):
                problems.append({"code": "invalid_attachments", "detail": "附件需为文件名列表",
                                 "field": f"turns[{i}].attachments"})
    if missing:
        return missing, problems
    ids = [t.get("turn_id") for t in turns]
    dup = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup:
        problems.append({"code": "duplicate_turn_id", "detail": "轮次编号重复", "items": dup})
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
        return {
            "case_id": case_id, "result": {"turns": [], "summary": {}},
            "evidence": [], "status": "blocked", "uncertainties": [],
            "reason": reasons[0] if len(reasons) == 1 else reasons,
        }, 2

    docs = doc_index(case["documents"])
    default_doc = case.get("default_document")
    prev_actions, turns_out, blocked_items = [], [], []

    for turn in case["turns"]:
        planned = plan_turn(turn, docs, default_doc, prev_actions)
        if planned["blocked"]:
            blocked_items.append({"turn_id": turn["turn_id"], **planned["blocked"]})
        turns_out.append(planned)
        prev_actions = [a["action"] for a in planned["actions"]]

    if blocked_items:
        return {
            "case_id": case_id,
            "result": {"turns": [], "summary": {}},
            "evidence": [], "status": "blocked",
            "uncertainties": blocked_items,
            "reason": blocked_items[0],
        }, 2

    summary = {
        "turns": len(turns_out),
        "actions": {a: sum(1 for t in turns_out for x in t["actions"] if x["action"] == a)
                    for a in ("faithful_translate", "clean_for_submission", "quote_verbatim",
                              "judge_only", "draft", "clarify")},
        "clarify_turns": [t["turn_id"] for t in turns_out if t["status"] == "clarify"],
        "carryover_blocks": [t["turn_id"] for t in turns_out if t["guard"]["carryover_blocked"]],
    }
    evidence = [{"turn_id": t["turn_id"], "rule": a["evidence_rule"], "quote": a["evidence_quote"],
                 "object": a["object"], "version": a["version"], "scope": a["scope"],
                 "action": a["action"]} for t in turns_out for a in t["actions"]]
    uncertainties = [{"turn_id": t["turn_id"], "note": a["reason"]}
                     for t in turns_out for a in t["actions"] if a["action"] == "clarify"]
    return {
        "case_id": case_id,
        "result": {"turns": turns_out, "summary": summary},
        "evidence": evidence, "status": "success", "uncertainties": uncertainties,
        "run": {"version": VERSION, "argv": argv, "elapsed_s": round(time.time() - started, 3),
                "intent_rules": len(INTENTS)},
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
    ap = argparse.ArgumentParser(description="多轮写作任务边界识别与任务切换")
    ap.add_argument("input", nargs="?")
    ap.add_argument("--input", dest="input_opt")
    ap.add_argument("--out", dest="out")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = ap.parse_args(argv)

    src = args.input_opt or args.input
    if not src:
        print("用法: python3 scripts/check_revision.py <case.json|目录> --out <输出目录>",
              file=sys.stderr)
        return 3
    out_dir = args.out or os.path.dirname(os.path.abspath(src))
    os.makedirs(out_dir, exist_ok=True)

    try:
        case, used = load_case(src)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        result = {"case_id": None, "result": {"turns": [], "summary": {}}, "evidence": [],
                  "status": "blocked", "uncertainties": [],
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
        f.write(f"summary={json.dumps(result['result'].get('summary', {}), ensure_ascii=False)}\n")
        f.write(f"argv={' '.join(argv)}\n")

    if result["status"] == "blocked":
        reason = result["reason"]
        detail = reason.get("fields") or reason.get("items") or reason.get("detail")
        print(f"blocked: {reason['code']} -> {json.dumps(detail, ensure_ascii=False)}")
    else:
        s = result["result"]["summary"]
        print(f"{result['case_id']}: {s['turns']} 轮；动作 {s['actions']}；"
              f"澄清轮 {s['clarify_turns']}；跨轮拦截 {s['carryover_blocks']}")
        for t in result["result"]["turns"]:
            acts = ", ".join(f"{a['action']}@{a['object']}({a['version']}/{a['scope']})"
                             for a in t["actions"])
            print(f"  {t['turn_id']} [{t['status']}] {acts}")
            if t["guard"]["carryover_blocked"]:
                print(f"    guard: {t['guard']['note']}")
    print(f"产物: {os.path.join(out_dir, 'result.json')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
