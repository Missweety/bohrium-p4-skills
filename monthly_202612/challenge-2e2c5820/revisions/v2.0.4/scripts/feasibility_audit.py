#!/usr/bin/env python3
"""feasibility_audit.py - 方案 × 资源逐条对表，产出可复核的可行性结论。

输入：work/corpus.txt + work/evidence.json（由 kernel.py index 生成）+ work/contract.json
输出：work/draft.json（含 verdict/findings/conditions/blockers/risks/confirmations/evidence_map），
      /app/output 由 kernel.py emit 统一落盘。

原则：只在材料里找证据；找不到就标 missing/unverified，不把"方案没写"当成"已经具备"。
"""
import argparse
import csv
import json
import os
import re

# 资源/约束类目与触发词（中文为主，允许题面用英文）
LEX = {
    "equipment": ["pcr仪", "离心机", "显微镜", "天平", "培养箱", "摇床", "色谱", "质谱", "分光光度计",
                  "酶标仪", "电泳", "超净台", "生物安全柜", "移液器", "反应釜", "高温炉", "水浴",
                  "超声", "测序仪", "流式细胞仪", "荧光显微镜", "切片机", "冻干机", "纯水仪",
                  "hplc", "gc-ms", "lc-ms", "spectrometer", "centrifuge", "incubator"],
    "materials": ["试剂盒", "抗体", "引物", "培养基", "血清", "耗材", "试纸", "标准品", "质粒",
                  "酶", "缓冲液", "柱", "芯片", "培养基", "染色液", "抗体", "kit", "antibody"],
    "sample": ["样本", "受试者", "动物", "小鼠", "大鼠", "患者", "志愿者", "细胞系", "菌株",
               "临床样本", "组织", "血液", "血清样本"],
    "ethics": ["伦理", "知情同意", "irb", "iacuc", "审批", "批件", "动物伦理", "伦理委员会"],
    "safety": ["生物安全", "bsl", "放射性", "有毒", "危险", "高压", "高温", "防护", "安全评估",
               "危化品", "易制毒", "个人防护"],
    "time": ["排期", "周期", "工时", "截止", "交付时间", "设备时段", "机时", "工作日", "天数"],
    "budget": ["预算", "费用", "成本", "单价", "万元", "元/", "经费"],
    "parameter": ["温度", "转速", "浓度", "体积", "ph", "时间", "功率", "压力", "流量", "时长"],
    "personnel": ["人员", "操作员", "资质", "培训", "技术员", "实验员", "负责人"],
}
REQ_HINT = ["必须", "需", "需要", "要求", "至少", "不少于", "不超过", "使用", "采用", "配备",
            "具备", "完成", "采集", "培养", "检测", "测量", "离心", "测序", "染色", "成像",
            "计划", "安排", "预计", "依赖", "假设", "待确认"]
NEG = ["缺货", "无货", "未到", "停机", "维修", "故障", "不可用", "占用", "已满", "过期", "失效",
       "不足", "未配置", "没有", "暂无", "未获得", "待批", "未批", "无法", "不满足"]
from decimal import Decimal
NUM_UNIT = re.compile(r"(?<![\d.+\-−])(?<!\d,)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(℃|°c|rpm|μl|ul|ml|l|g|kg|h|min|s|天|周|小时|分钟|%|元|万元)(?![a-zA-Z0-9²³]|[ \t]*[/／])", re.I)
SCALES = {"万元":("元",10000),"分钟":("s",60),"min":("s",60),"h":("s",3600),
          "小时":("s",3600),"天":("s",86400),"周":("s",604800)}
def amount(m):
    u=m[2].lower()
    base,factor=SCALES.get(u,(u,1))
    return base, Decimal(m[1].replace(",",""))*factor

LATIN = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")
FILE_HDR = re.compile(r"^===== FILE: (.+?) =====$", re.M)

PLAN_HINT = ("plan", "proposal", "protocol", "design", "方案", "设计", "计划", "sop")
RESOURCE_HINT = ("equipment", "device", "material", "inventory", "price", "schedule", "budget",
                 "设备", "材料", "试剂", "排期", "预算", "清单", "库存")
CAP_WORDS = ("上限", "最大", "不超过", "量程", "最高", "限值", "≤", "<=")
HEADER_CELLS = {"设备", "参数", "限值", "状态", "名称", "编号", "品名", "项目", "型号", "单位",
                "设备名称", "参数名", "parameter", "name", "value", "unit", "status"}
STRONG_CATS = {"equipment", "materials", "sample"}


def line_entity(line):
    """从表格行首列提取实体名；无分隔符、像表头或纯数字时返回空串。"""
    for sep in ("\t", "|", ","):
        if sep in line:
            first = next(csv.reader([line],delimiter=sep))[0].strip()
            low = first.lower()
            if not (1 < len(first) <= 24):
                return ""
            if low in HEADER_CELLS or re.fullmatch(r"[\d.\s%()（）]+", first):
                return ""
            return low
    return ""


def caps_in_line(line, cap_columns=None):
    """只提取有明确上限语义的量值，支持下限词与上限表头。

    无上限词且无上限列的普通量值不得当作约束；否则同一资源文件只要某处出现
    “最高”，其余行的常规参数都会被误判为上限。表头如“最高转速”可约束其列。
    """
    if any(w in line for w in CAP_WORDS):
        hits = []
        for word in CAP_WORDS:
            for hm in re.finditer(re.escape(word), line):
                m = NUM_UNIT.search(line, hm.end(), min(len(line), hm.end() + 20))
                if m and not any(q.span()==m.span() for q in hits):
                    hits.append(m)
        return hits
    hits = []
    for sep in ("\t", "|", ","):
        cells = [cell.strip() for cell in next(csv.reader([line],delimiter=sep))]
        if len(cells) <= 1 or not cap_columns:
            continue
        for index in cap_columns:
            if index < len(cells):
                hits.extend(NUM_UNIT.finditer(cells[index]))
        break
    return hits


def cap_columns(lines):
    """返回表头中声明上限的列号；只识别分隔表，不推断自由文本列义。"""
    for _, line in lines:
        for sep in ("\t", "|", ","):
            cells = [cell.strip() for cell in next(csv.reader([line],delimiter=sep))]
            if len(cells) <= 1:
                continue
            # 只把第一条分隔行当表头；含数值的后续行是数据，不得据此设上限列。
            if any(NUM_UNIT.search(cell) for cell in cells):
                return set()
            return {i for i, cell in enumerate(cells)
                    if any(w in cell for w in CAP_WORDS)}
    return set()



def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def split_corpus(corpus):
    """把 kernel 的 corpus.txt 拆成 [(path, [(lineno, text), ...])]。"""
    marks = list(FILE_HDR.finditer(corpus))
    docs = []
    for i, m in enumerate(marks):
        start = m.end() + 1
        end = marks[i + 1].start() if i + 1 < len(marks) else len(corpus)
        lines = corpus[start:end].splitlines()
        docs.append((m.group(1), [(n + 1, ln) for n, ln in enumerate(lines)]))
    return docs


def doc_kind(path):
    low = os.path.basename(path).lower()
    if any(h in low for h in PLAN_HINT) and not any(h in low for h in RESOURCE_HINT):
        return "plan"
    return "resource"


def terms_in(text, cats=None):
    low = text.lower()
    hits = []
    for cat, words in LEX.items():
        if cats and cat not in cats:
            continue
        for w in words:
            if w in low:
                hits.append((cat, w))
    for w in LATIN.findall(text):
        if any(ch.isdigit() for ch in w) or w.lower() in {"dna", "rna", "pcr", "elisa", "hplc", "facs", "ihc"}:
            hits.append(("equipment", w))
    return list(dict.fromkeys(hits))


def is_requirement(line):
    return any(h in line for h in REQ_HINT) or bool(NUM_UNIT.search(line))


def negated(text):
    low = text.lower()
    # “无故障/无停机记录”是正常状态，不是资源不可用；但“无故障排查记录”
    # 描述记录缺失，不能据此证明设备正常。
    low = re.sub(r"(?:没有|未发现|未出现|暂无|无)(?:故障|停机|维修|缺货|过期|失效)"
                 r"(?!排查|检测|说明)(?:记录|报告)?", "", low)
    return any(n in low for n in NEG)


def find_evidence(term, docs, plan_paths):
    """返回最多 4 条证据；先扫完所有行再截断，否定/限额证据优先保留。

    旧实现命中 4 条即 return，若"停机/缺货"行排在后面会被漏掉，导致 false negative。
    """
    ev = []
    low_term = term.lower()
    for path, lines in docs:
        if path in plan_paths:
            continue
        for n, ln in lines:
            if low_term in ln.lower():
                ev.append({"source": path, "line": n,
                           "quote": ln.strip()[:180],
                           "negative": negated(ln)})
    ev.sort(key=lambda e: 0 if e["negative"] else 1)
    return ev[:4]


def param_conflicts(doc_lines, docs, plan_paths, plan_name=""):
    """粗粒度量值冲突：方案里的 值+单位，若同一实体的资源上限更严则报冲突。

    实体归属优先用表格首列/设备词判断；上限只取“最高/不超过/限值 + 数值+单位”
    附近的数值。若上限行本身没有任何实体词（全局上限），则对所有方案行生效；
    若方案行没有任何可识别的实体词，也按保守口径比较，避免因术语表缺词而漏报。
    """
    out = []
    limits = {}
    for path, lines in docs:
        if path in plan_paths:
            continue
        cap_cols = cap_columns(lines)
        has_cap = bool(cap_cols) or any(any(k in ln for k in CAP_WORDS) for _, ln in lines)
        if not has_cap:
            continue
        for n, ln in lines:
            ent = line_entity(ln)
            strong = {ent} if ent else {t.lower() for cat, t in terms_in(ln) if cat in STRONG_CATS}
            for m in caps_in_line(ln, cap_cols):
                unit, val = amount(m)
                limits.setdefault(unit, []).append(
                    (val, path, n, ln.strip()[:140], strong))
    for n, ln in doc_lines:
        plan_low = ln.lower()
        plan_strong = {t.lower() for cat, t in terms_in(ln) if cat in STRONG_CATS}
        for m in NUM_UNIT.finditer(ln):
            unit, val = amount(m)
            for cap, src, cln, raw, strong in limits.get(unit, []):
                if strong and not any(s in plan_low for s in strong) and plan_strong:
                    continue            # 上限属于其他设备/材料，且方案行有可识别实体
                if val > cap:
                    out.append({"category": "parameter", "status": "conflict", "severity": "blocker",
                                "requirement": "%s%s 超过资源上限 %s%s" % (val, unit, cap, unit),
                                "plan_quote": ln.strip()[:160], "plan_file": plan_name,
                                "plan_section": "", "plan_line": n,
                                "resource_evidence": [{"source": src, "line": cln, "quote": raw}],
                                "action": {"元":"核对预算范围与报价，调整支出或申请追加预算。","s":"核对可用时段与串并行关系，调整排期或申请延长工期。"}.get(unit,"按设备量程/材料阈值下调参数，或改用手册允许的替代条件")})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--name", default="feasibility")
    a = ap.parse_args()
    corpus_p = os.path.join(a.work, "corpus.txt")
    if not os.path.exists(corpus_p):
        print("blocked: work/corpus.txt missing (run kernel.py index first)")
        return 1
    corpus = open(corpus_p, encoding="utf-8").read()
    evidence = load(os.path.join(a.work, "evidence.json"), {})
    docs = split_corpus(corpus)
    plan_docs = [(p, ls) for p, ls in docs if doc_kind(p) == "plan"]
    if not plan_docs and docs:
        plan_docs = [max(docs, key=lambda d: sum(len(x[1]) for x in [d]))]
    plan_paths = {p for p, _ in plan_docs}
    unreadable = evidence.get("unreadable", [])
    limits, uncertainty = [], []
    if unreadable:
        limits.append("以下材料不可读，相关结论未知：" + "、".join(unreadable))
    if not plan_docs:
        uncertainty.append("未识别出方案文件，按材料最大文本文件兜底，章节定位可能偏移")

    findings, seen = [], set()
    for path, lines in plan_docs:
        for n, ln in lines:
            s = ln.strip()
            if len(s) < 6 or not is_requirement(s):
                continue
            for cat, term in terms_in(s):
                key = (path, cat, term.lower(), n)
                if key in seen:
                    continue
                seen.add(key)
                ev = find_evidence(term, docs, plan_paths)
                if any(e["negative"] for e in ev):
                    status, sev = "conflict", "blocker"
                elif ev:
                    status, sev = "found", "info"
                else:
                    status = "missing"
                    sev = "blocker" if cat in ("ethics", "safety", "sample") else "major"
                findings.append({
                    "category": cat, "requirement": term, "status": status, "severity": sev,
                    "plan_file": path, "plan_line": n, "plan_quote": s[:180],
                    "plan_section": "",
                    "resource_evidence": ev,
                    "action": ("核对资源清单中的可用性与时段" if status != "found"
                               else "按清单执行，保留批次/时段记录"),
                })

    for path, lines in plan_docs:
        findings.extend(param_conflicts(lines, docs, plan_paths, path))

    # 伦理/安全：方案一旦涉及就必须有批件，不因术语表漏检而放过
    all_plan_text = "\n".join(ln for _, ls in plan_docs for _, ln in ls)
    if re.search(r"动物|受试者|人体|临床|患者|志愿者|知情同意|伦理", all_plan_text):
        ev = find_evidence("伦理", docs, plan_paths)
        if not ev or any(e["negative"] for e in ev):
            # 结论必须能回指方案行：找第一处涉及人或动物样本的原文
            hit = None
            for path, ls in plan_docs:
                for n, ln in ls:
                    if re.search(r"动物|受试者|人体|临床|患者|志愿者|知情同意|伦理", ln):
                        hit = (path, n, ln[:180])
                        break
                if hit:
                    break
            findings.append({"category": "ethics", "requirement": "伦理审批/知情同意", "status": "missing",
                             "severity": "blocker",
                             "plan_file": hit[0] if hit else "", "plan_line": hit[1] if hit else 0,
                             "plan_quote": hit[2] if hit else "方案涉及人或动物样本", "plan_section": "",
                             "resource_evidence": ev, "action": "补充伦理批件编号与有效期，未获批不得开工"})

    # 去重 + 排序（blocker > major > info）
    uniq = {}
    for f in findings:
        k = (f["plan_file"], f["category"], f["requirement"].lower(), f["plan_line"])
        if k not in uniq or f["severity"] == "blocker":
            uniq[k] = f
    order = {"blocker": 0, "major": 1, "minor": 2, "info": 3}
    findings = sorted(uniq.values(), key=lambda f: (order.get(f["severity"], 9), f["category"]))

    blockers = [f for f in findings if f["severity"] == "blocker"]
    majors = [f for f in findings if f["severity"] == "major"]
    if not docs:
        verdict = "insufficient_evidence"
    elif blockers:
        verdict = "not_feasible"
    elif majors:
        verdict = "conditionally_feasible"
    else:
        verdict = "feasible"

    conditions = ["补齐/确认：%s（%s）" % (f["requirement"], f["category"]) for f in majors[:12]]
    risks = [{"trigger": f["requirement"], "consequence": "该约束未落实会导致该步骤无法执行或结论不可复核",
              "mitigation": f["action"], "severity": f["severity"]} for f in (blockers + majors)[:12]]
    confirmations = [{"item": f["requirement"], "why": "材料中无正面证据，需人工确认",
                      "evidence": f["resource_evidence"]} for f in (blockers + majors)[:12]]
    evidence_map = [{"claim": f["requirement"], "source": (f["resource_evidence"][0]["source"]
                      if f["resource_evidence"] else f["plan_file"]),
                     "line": (f["resource_evidence"][0]["line"] if f["resource_evidence"] else f["plan_line"]),
                     "quote": (f["resource_evidence"][0]["quote"] if f["resource_evidence"] else f["plan_quote"])}
                    for f in findings[:40]]
    summary = ("结论：%s。共核查 %d 条，阻塞 %d 条、待补 %d 条。" %
               ({"feasible": "可行", "conditionally_feasible": "有条件可行",
                 "not_feasible": "不可行", "insufficient_evidence": "证据不足"}[verdict],
                len(findings), len(blockers), len(majors)))

    # 报告与表格
    md = ["# 实验方案可行性审查", "", "## 结论", "", summary, ""]
    if blockers:
        md += ["## 阻塞项", ""] + ["- [%s] %s（%s:L%s）→ %s" % (f["category"], f["requirement"],
              f.get("plan_file") or "-", f.get("plan_line", "-"), f["action"]) for f in blockers] + [""]
    if conditions:
        md += ["## 放行条件", ""] + ["- " + c for c in conditions] + [""]
    md += ["## 逐条核查", "", "| 类目 | 要求 | 状态 | 严重度 | 方案定位 | 资源证据 |",
           "|-|-|-|-|-|-|"]
    for f in findings[:60]:
        ev = f["resource_evidence"][0] if f["resource_evidence"] else {}
        md.append("| %s | %s | %s | %s | %s:L%s | %s |" % (
            f["category"], f["requirement"], f["status"], f["severity"],
            f["plan_file"] or "-", f["plan_line"], (ev.get("source", "-") + ":L" + str(ev.get("line", "-")))))
    md += ["", "## 风险与异常处置", ""] + ["- %s → %s" % (r["trigger"], r["mitigation"]) for r in risks]
    md += ["", "## 复核步骤", "",
           "1. 按上表 `方案定位` 回查方案原文，确认要求未被断章取义。",
           "2. 按上表 `资源证据` 回查清单行，核对型号、量程、数量、时段与有效期。",
           "3. 对 `missing/conflict` 项补齐批件或替代资源后重跑本脚本，比较 verdict 变化。", ""]
    if uncertainty or limits:
        md += ["## 不确定性与限制", ""] + ["- " + x for x in uncertainty + limits]
    report = "\n".join(md).strip() + "\n"

    fields = {"verdict": verdict, "summary": summary, "findings": findings,
              "conditions": conditions, "blockers": blockers, "risks": risks,
              "confirmations": confirmations, "evidence_map": evidence_map,
              "uncertainty": uncertainty, "limits": "; ".join(limits), "changes": []}
    draft = {"status": "partial" if verdict in ("insufficient_evidence",) else "ok",
             "fields": fields, "uncertainty": uncertainty, "sources": [e["path"] for e in evidence.get("files", [])],
             "limits": "; ".join(limits),
             "self_check": {"checked": len(findings), "blockers": len(blockers), "majors": len(majors),
                            "plan_files": sorted(plan_paths)},
             "artifacts": {"feasibility_report.md": report}}
    dump(draft, os.path.join(a.work, "draft.json"))

    with open(os.path.join(a.work, "findings.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "category", "requirement", "status", "severity", "plan_file", "plan_line",
                    "evidence", "action"])
        for i, f in enumerate(findings, 1):
            ev = f["resource_evidence"][0] if f["resource_evidence"] else {}
            w.writerow([i, f["category"], f["requirement"], f["status"], f["severity"],
                        f["plan_file"], f["plan_line"],
                        "%s:L%s" % (ev.get("source", ""), ev.get("line", "")), f["action"]])
    print("verdict=%s findings=%d blockers=%d majors=%d" % (verdict, len(findings), len(blockers), len(majors)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
