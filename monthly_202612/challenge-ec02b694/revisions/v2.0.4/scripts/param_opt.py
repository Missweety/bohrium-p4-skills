#!/usr/bin/env python3
"""param_opt.py - 约束感知的实验参数方案：可行域 → 候选方案核算 → 推荐点 → 搜索与成本。

输入（由 kernel.py init/index 生成）：
  work/contract.json  输入契约与 case_id
  work/evidence.json  材料索引（可读性、sha1）
  work/corpus.txt     逐文件、逐行文本
输出：
  work/draft.json        结构化字段（由 kernel.py emit 落成 result.json）
  work/parameter_plan.csv 参数建议表（可直接进评审表）

原则：只从材料里抽数；抽不到就标 unknown。所有算术都在 validation 里复算并给出公式，
不编造设备量程、价格、货期或"实测响应"。
"""
import argparse
import math
from fractions import Fraction
import csv
import json
import os
import re

FILE_HDR = re.compile(r"^===== FILE: (.+?) =====$", re.M)
NUM = r"[-+]?\d+(?:\.\d+)?"
# Match the whole symbol. Losing a prefix or denominator changes the quantity.
UNIT = (r"((?!(?i:step|and|or|to|with)\b)(?![A-Za-z_]+\s*[:=])"
        r"(?:℃|万元|次|元|小时|分钟|秒|[A-Za-zµμ°%‰ΩÅ][A-Za-z0-9µμ°%‰ΩÅ·²³⁻¹^]*)"
        r"(?:\s*/\s*[A-Za-zµμΩ][A-Za-z0-9µμΩ²³⁻¹^]*)*)")
RANGE = re.compile(r"(" + NUM + r")\s*(?:[-–—~～〜－−]|至|到|to)\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
LE = re.compile(r"(?:≤|<=|不超过|最多|上限|最大|max(?:imum)?)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
GE = re.compile(r"(?:≥|>=|不少于|至少|下限|最小|min(?:imum)?)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
STEP = re.compile(r"(?:步进|步长|间隔|step)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
VAL = re.compile(r"([A-Za-z\u4e00-\u9fa5µμ°%][\w\u4e00-\u9fa5µμ°%·\-/]{0,18})\s*[:：=]\s*(" + NUM + r")\s*(" + UNIT + r")?")
NAME_BEFORE = re.compile(r"([A-Za-z\u4e00-\u9fa5µμ°%][\w\u4e00-\u9fa5µμ°%·\-/]{1,18})\s*(?:范围|区间|取值为|设为|控制(?:在)?|在)?\s*[:：]?\s*$")
PRICE = re.compile(r"(?:价格|单价|费用|报价|price|cost)[^\d+\-]{0,12}(" + NUM + r")\s*(元|万元|USD|\$)\s*(?:/|每|per)?\s*(次|run|小时|h|机时|样本|sample)?", re.I)
HOURS = re.compile(r"(?:机时|时长|耗时|时长约|需时|每轮|单轮|轮次|hours?|duration)[^\d+\-]{0,10}(" + NUM + r")\s*(h|小时|min|分钟)", re.I)
HOUR_RATE = re.compile(r"(?:机时费|小时费|机时费用|hourly\s*(?:rate|fee)?)\s*[:：]?\s*(" + NUM + r")\s*(元|万元|USD|\$)\s*(?:/|每|per)?\s*(小时|h|机时)", re.I)
BUDGET = re.compile(r"(?:预算|经费|budget|不超过)[^\d+\-]{0,10}(" + NUM + r")\s*(元|万元|USD|\$)", re.I)
RESPONSE = re.compile(r"(?:收率|转化率|纯度|产率|得率|选择性|灵敏度|响应|指标|yield|purity|conversion|selectivity)"
                      r"[^\n]{0,40}?(" + NUM + r")\s*(%|mg|g|mol|a\.u\.)?", re.I)
PLAN_HDR = re.compile(r"(?:方案|候选|plan|candidate|variant|version|版本)\s*([A-Za-z0-9一二三四五六七八九十1-9])", re.I)
NEG = ["缺货", "无货", "未到", "停机", "故障", "不可用", "已满", "过期", "未批", "无法预约", "超限"]
CATS = {
    "temperature": ["温度", "℃", "°c", "temperature"],
    "time": ["时间", "时长", "min", "小时", "h", "duration"],
    "speed": ["转速", "rpm", "离心"],
    "concentration": ["浓度", "mM", "μM", "mol", "mg/mL", "concentration"],
    "ph": ["ph", "pH"],
    "volume": ["体积", "μL", "ml", "volume"],
    "pressure": ["压力", "kpa", "mpa", "bar", "pressure"],
    "power": ["功率", "w", "功率"],
    "ratio": ["配比", "比例", "ratio"],
}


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


RUNTIME_FILES = {"case.json", "case.raw.json", "contract.json", "corpus.txt", "evidence.json",
                 "draft.json", "run_log.txt", "result.json", "parameter_plan.csv",
                 "optimization_report.md"}


def split_corpus(corpus):
    marks = list(FILE_HDR.finditer(corpus))
    docs = []
    for i, m in enumerate(marks):
        if os.path.basename(m.group(1)).lower() in RUNTIME_FILES:
            continue                    # 运行时产物不当材料（work 位于 materials 内时）
        start = m.end() + 1
        end = marks[i + 1].start() if i + 1 < len(marks) else len(corpus)
        lines = corpus[start:end].splitlines()
        docs.append((m.group(1), [(n + 1, ln) for n, ln in enumerate(lines)]))
    return docs


def cat_of(text):
    low = text.lower()
    for cat, words in CATS.items():
        if any(w.lower() in low for w in words):
            return cat
    return "other"


def name_before(line, pos):
    m = NAME_BEFORE.search(line[:pos])
    if not m:
        return ""
    name = m.group(1).strip(" ，,。;；:：-")
    return name if 1 < len(name) <= 18 else ""


def parse_csv_domains(line):
    """表格行：参数,最小,最大,步进,单位 / 参数|下限|上限|步长|单位。"""
    if not any(sep in line for sep in (",", "\t", "|")):
        return None
    cells = [c.strip() for c in re.split(r"[,\t|]", line.strip().strip("|"))]
    if len(cells) < 3:
        return None
    name = cells[0]
    if not name or len(name) > 18 or re.fullmatch(NUM, name):
        return None
    if name.lower() in ("参数", "parameter", "name", "变量", "variable"):
        return None
    nums = []
    for c in cells[1:]:
        m = re.match(r"^(" + NUM + r")\s*(" + UNIT + r")?$", c, re.I)
        nums.append((float(m.group(1)), m.group(2) or "") if m else None)
    vals = [x for x in nums if x]
    if len(vals) < 2 or None in nums[:2]:
        return None
    units = [c for c in cells[3:5] if re.fullmatch(UNIT, c)]
    unit = units[0] if units else (next((u for _, u in vals if u), "") or "")
    row = {"parameter": name, "unit": unit, "min": vals[0][0], "max": vals[1][0],
           "step": nums[2][0] if len(nums) > 2 and nums[2] else None}
    if len({unit_key(u) for u in units + [u for _,u in vals[:3] if u]}) > 1:
        row["problem"] = "上下限、步进或单位列的单位不一致"
    elif len(cells)>4 and cells[4] and not re.fullmatch(UNIT, cells[4]):
        row["problem"] = "无法解析单位列"
    elif len(cells)>4 and cells[3] and not nums[2]:
        row["problem"] = "无法解析步进"
    return row


def parse_domains(docs):
    out = []
    for path, lines in docs:
        for n, ln in lines:
            if len(ln.strip()) < 4 or not any(ch.isdigit() for ch in ln):
                continue
            row = parse_csv_domains(ln)
            if row:
                row.update({"category": cat_of(ln), "source": path,
                            "line": n, "quote": ln.strip()[:180]})
                out.append(row)
                continue
            rng = RANGE.search(ln)
            le = LE.search(ln)
            ge = GE.search(ln)
            st = STEP.search(ln)
            if not (rng or le or ge):
                continue
            if rng:
                lo, hi, unit = float(rng.group(1)), float(rng.group(2)), rng.group(3) or ""
                name = name_before(ln, rng.start()) or cat_of(ln)
            elif le:
                lo, hi, unit = None, float(le.group(1)), le.group(2) or ""
                name = name_before(ln, le.start()) or cat_of(ln)
            else:
                lo, hi, unit = float(ge.group(1)), None, ge.group(2) or ""
                name = name_before(ln, ge.start()) or cat_of(ln)
            out.append({"parameter": name, "category": cat_of(ln), "unit": unit,
                        "min": lo, "max": hi,
                        "step": float(st.group(1)) if st else None,
                        "source": path, "line": n, "quote": ln.strip()[:180]})
            if st and st.group(2) and unit_key(st.group(2)) != unit_key(unit):
                out[-1]["problem"] = "步进单位与参数范围不一致"
    groups = {}
    for row in out:
        groups.setdefault(row["parameter"].casefold(), []).append(row)
    return [intersect(group) for group in groups.values()]


def unit_key(u):
    u = re.sub(r"\s+", "", u).replace("µ", "μ")
    return {"°C":"℃", "°c":"℃", "RPM":"rpm", "uL":"μL", "uM":"μM"}.get(u,u)


def frac(x):
    return Fraction(str(x))


def intersect(rows):
    """Intersect closed intervals and anchored grids exactly, without enumeration."""
    d = dict(rows[0], constraints=rows)
    if len({unit_key(x["unit"]) for x in rows}) != 1:
        d["problem"] = "同名参数单位不一致"
        return d
    low = max((x["min"] for x in rows if x["min"] is not None), default=None)
    high = min((x["max"] for x in rows if x["max"] is not None), default=None)
    d.update(min=low, max=high)
    if low is not None and high is not None and low > high:
        d["problem"] = "上下限无交集"
        return d
    grids = []
    for r in rows:
        st = r["step"]
        if r.get("problem") or (st is not None and (st <= 0 or r["min"] is None)):
            d["problem"] = r.get("problem") or "步进须为正且有起点"
            return d
        if st is not None:
            grids.append((frac(r["min"]),frac(st)))
    if not grids:
        return d
    scale = math.lcm(*(q.denominator for pair in grids for q in pair))
    a, m = 0, 1
    for origin, step in grids:
        b, n = int(origin * scale), int(step * scale)
        g = math.gcd(m, n)
        if (b-a) % g:
            d["problem"] = "步进网格无交集"
            return d
        k = ((b-a)//g * pow(m//g,-1,n//g)) % (n//g)
        a, m = a + m*k, m*(n//g)
    start = Fraction(a,scale)
    step = Fraction(m,scale)
    first = start + math.ceil((frac(low)-start)/step)*step
    if high is not None:
        if first > frac(high):
            d["problem"] = "界内没有可用步进点"
            return d
        d["max"] = float(first + ((frac(high)-first)//step)*step)
    d.update(min=float(first),step=float(step))
    return d


def parse_plans(docs):
    plans = []
    for path, lines in docs:
        cur = None
        base = os.path.basename(path).lower()
        mfile = re.search(r"(plan|candidate|proposal|variant|方案|设计)[^/]{0,20}?(v\d+|[abc]|[1-9])", base)
        if mfile:
            cur = {"id": mfile.group(2), "source": path, "line": 1,
                   "quote": "（整份文件视为一个候选方案）", "values": []}
            plans.append(cur)
        for n, ln in lines:
            hdr = PLAN_HDR.search(ln)
            if hdr and hdr.start() <= 4:
                cur = {"id": (hdr.group(1) or "").strip(), "source": path,
                       "line": n, "quote": ln.strip()[:160], "values": []}
                plans.append(cur)
            if cur is None:
                continue
            for m in VAL.finditer(ln):
                name = m.group(1).strip()
                if name.lower() in {"http", "https", "sha1", "id"} or len(name) < 2:
                    continue
                try:
                    val = float(m.group(2))
                except ValueError:
                    continue
                cur["values"].append({"parameter": name, "value": val, "unit": m.group(3) or "",
                                      "source": path, "line": n,
                                      "quote": ln.strip()[:160]})
    plans = [p for p in plans if p["values"]]
    return plans


def parse_costs(docs):
    prices, hours, rates, budgets, bookings = [], [], [], [], []
    for path, lines in docs:
        for n, ln in lines:
            for m in PRICE.finditer(ln):
                prices.append({"amount": float(m.group(1)), "currency": m.group(2),
                               "per": m.group(3) or "", "source": path,
                               "line": n, "quote": ln.strip()[:160]})
            for m in HOURS.finditer(ln):
                hours.append({"amount": float(m.group(1)), "unit": m.group(2),
                              "source": path, "line": n, "quote": ln.strip()[:160]})
            for m in HOUR_RATE.finditer(ln):
                rates.append({"amount": float(m.group(1)), "currency": m.group(2),
                              "unit": m.group(3), "source": path,
                              "line": n, "quote": ln.strip()[:160]})
            for m in BUDGET.finditer(ln):
                budgets.append({"amount": float(m.group(1)), "currency": m.group(2),
                                "source": path, "line": n, "quote": ln.strip()[:160]})
            if any(k in ln for k in ("可预约", "可用时段", "档期", "booking", "可预约时段")):
                bookings.append({"text": ln.strip()[:160], "negative": any(x in ln for x in NEG),
                                 "source": path, "line": n})
    for row in prices+rates+budgets:
        if row["currency"]=="万元":
            row["amount"]*=10000
            row["currency"]="元"
        elif row["currency"].upper()=="USD":
            row["currency"]="USD"
    for row in hours:
        if row["unit"].lower() in ("min","分钟"):
            row["amount"]/=60
        row["unit"]="h"
    return prices, hours, rates, budgets, bookings


def parse_responses(docs):
    out = []
    for path, lines in docs:
        for n, ln in lines:
            m = RESPONSE.search(ln)
            if m and len(ln.strip()) > 6:
                out.append({"metric": m.group(0)[:40], "value": float(m.group(1)),
                            "unit": m.group(2) or "", "source": path,
                            "line": n, "quote": ln.strip()[:160]})
    return out[:40]


def parse_objective(docs):
    statements=[]
    metric_pat=re.compile(r"收率|转化率|纯度|杂质|产率|得率|选择性|灵敏度|响应|\b(?:yield|impurity|purity|conversion|selectivity)\b",re.I)
    for path,lines in docs:
        for n,ln in lines:
            for sentence in re.split(r"[;；!?。！？]|\.(?!\d)",ln):
                high=bool(re.search(r"maximi[sz]e|higher\s+(?:is\s+)?better|越大越好|最大化|越高越好",sentence,re.I))
                low=bool(re.search(r"minimi[sz]e|lower\s+(?:is\s+)?better|越小越好|最小化|越低越好",sentence,re.I))
                if not (high or low):continue
                metrics={m[0].lower() for m in metric_pat.finditer(sentence)}
                negated=bool(re.search(r"\b(?:not|never|avoid|without|don't)\b|不要|不应|禁止|无需|不以",sentence,re.I))
                statements.append({"metric":next(iter(metrics)) if len(metrics)==1 else None,
                                   "direction":None if negated or high==low else ("maximize" if high else "minimize"),
                                   "ambiguous":len(metrics)>1 or high==low or negated,
                                   "source":path,"line":n,"quote":sentence.strip()[:180]})
    if any(s["ambiguous"] for s in statements):
        return {"status":"conflict","direction":None,"metric":None,"evidence":statements,
                "note":"存在否定、多个指标或相反方向，请先确认主目标及约束。"}
    keys={(s["metric"],s["direction"]) for s in statements}
    if len(keys)==1 and all(s["metric"] for s in statements):
        return {"status":"specified","metric":statements[0]["metric"],"direction":statements[0]["direction"],
                "evidence":statements}
    return {"status":"conflict" if len(keys)>1 else "unconfigured","metric":None,"direction":None,
            "evidence":statements,
            "note":"响应方向未唯一确定；不启用按响应数值择优或改善停止判据"}


def domain_for(name, domains):
    return next((d for d in domains if d["parameter"].casefold()==name.casefold()), None)


def in_domain(val, d):
    if d is None:
        return None
    if d.get("problem") or not math.isfinite(val):
        return False
    if d["min"] is not None and val < d["min"]:
        return False
    if d["max"] is not None and val > d["max"]:
        return False
    return not d["step"] or ((frac(val)-frac(d["min"])) % frac(d["step"]) == 0)


def clip(val, d):
    if d.get("problem"):
        return None
    v = frac(val)
    if d["min"] is not None:
        v = max(v,frac(d["min"]))
    if d["max"] is not None:
        v = min(v,frac(d["max"]))
    if d["step"]:
        origin, step = frac(d["min"]), frac(d["step"])
        v = origin + round((v-origin)/step)*step
    return float(v) if in_domain(float(v), d) else None


def mid(d):
    if d.get("problem"):
        return None
    limits = d.get("constraints",[d])
    lo = max((x["min"] for x in limits if x["min"] is not None),default=None)
    hi = min((x["max"] for x in limits if x["max"] is not None),default=None)
    edges=[frac(x) for x in (lo,hi) if x is not None]
    return clip(sum(edges)/len(edges),d) if edges else None


def eval_plan(p, domains, price_per_run, run_hours, hourly_rate):
    rows, viol, unknown = [], [], []
    for v in p["values"]:
        d = domain_for(v["parameter"], domains)
        ok = in_domain(v["value"], d)
        mismatch = d and v["unit"] and unit_key(v["unit"]) != unit_key(d["unit"])
        if mismatch:
            ok = False
        fixed = None if mismatch else (v["value"] if ok is not False else clip(v["value"], d))
        if ok is False:
            viol.append({"parameter": v["parameter"], "value": v["value"], "unit": v["unit"],
                         "allowed": {"min": d["min"], "max": d["max"], "unit": d["unit"] or d["unit"],
                                     "source": d["source"], "line": d["line"]},
                         "suggested": fixed, "reason": ("单位不匹配" if mismatch else
                          d.get("problem") or "不符合范围或步进")})
        elif ok is None:
            unknown.append(v["parameter"])
        rows.append({"parameter": v["parameter"], "value": fixed, "unit": v["unit"] or (d or {}).get("unit",""),
                     "requested": v["value"], "in_domain": ok,
                     "assignment_source": {k:v.get(k) for k in ("source","line","quote")},
                     "domain": ({"min": d["min"], "max": d["max"], "step": d["step"],
                                 "unit": d["unit"], "source": d["source"], "line": d["line"]}
                                if d else None)})
    cost, time_h, formulas = None, None, []
    if price_per_run is not None:
        cost = round(1 * price_per_run, 4)
        formulas.append("cost = runs(1) × unit_price(%s) = %s" % (price_per_run, cost))
    if run_hours is not None:
        time_h = round(run_hours, 4)
        formulas.append("time = runs(1) × duration(%s h) = %s h" % (run_hours, time_h))
        if hourly_rate is not None:
            extra = round(run_hours * hourly_rate, 4)
            cost = round((cost or 0) + extra, 4)
            formulas.append("cost += duration(%s h) × hourly_rate(%s) = %s" % (run_hours, hourly_rate, extra))
    keys = [v["parameter"].casefold() for v in p["values"]]
    missing = [d["parameter"] for d in domains if d["parameter"].casefold() not in keys]
    duplicate = len(keys)!=len(set(keys))
    feasible = bool(domains) and not (viol or unknown or missing or duplicate)
    return {"plan_id": p["id"] or "?", "source": p["source"], "line": p["line"],
            "quote": p["quote"], "assignments": rows, "violations": viol,
            "unknown_parameters": unknown, "missing_parameters": missing, "duplicate_parameter": duplicate, "feasible": feasible,
            "estimated_cost": cost, "estimated_hours": time_h, "arithmetic": formulas,
            "score": (0 if not feasible else 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--budget", type=float, default=None)
    a = ap.parse_args()
    corpus_p = os.path.join(a.work, "corpus.txt")
    if not os.path.exists(corpus_p):
        print("blocked: work/corpus.txt missing (run kernel.py index first)")
        return 1
    corpus = open(corpus_p, encoding="utf-8").read()
    evidence = load(os.path.join(a.work, "evidence.json"), {})
    contract = load(os.path.join(a.work, "contract.json"), {})
    docs = split_corpus(corpus)

    domains = parse_domains(docs)
    plans = parse_plans(docs)
    prices, hours, rates, budgets, bookings = parse_costs(docs)
    responses = parse_responses(docs)
    objective = parse_objective(docs)
    unreadable = evidence.get("unreadable", [])
    limits, uncertainty = [], []
    if unreadable:
        limits.append("以下材料不可读，相关参数/价格未知：" + "; ".join(os.path.basename(p) for p in unreadable))
    if not domains:
        uncertainty.append("未从材料中识别出带上下限的参数定义；推荐点只作为起始探索点，需人工确认可行域")
        limits.append("材料未给出可解析的参数可行域（缺范围/上下限/步进行），推荐点仅为起始点")
    if not plans:
        uncertainty.append("未识别出候选方案块；推荐点由可行域中点/边界规则生成，未使用材料内候选方案")
        limits.append("材料未识别出候选方案（缺方案A/B/C 或 plan 文件），候选方案核算为空")
    if not prices:
        uncertainty.append("材料未给出可解析的单价，成本模型只保留公式与未知项，未填入假定价格")
    if not responses:
        uncertainty.append("材料未给出可解析的响应指标数值，未对响应做数值预测")
    if objective["status"]=="conflict":
        limits.append("响应目标需确认，禁止按响应自动择优")
        uncertainty.append("材料给出多个响应指标或相反优化方向；本轮只给可行参数与预算计划，不按响应宣布最优")

    price_per_run = prices[0]["amount"] if prices else None
    hourly_rate = rates[0]["amount"] if rates else None
    run_hours = hours[0]["amount"] if hours else None
    if hours:
        for h in hours:
            if h["unit"] in ("min", "分钟"):
                run_hours = h["amount"] / 60.0
                break
    budget = a.budget if a.budget is not None else (budgets[0]["amount"] if budgets else None)

    evaluated = [eval_plan(p, domains, price_per_run, run_hours, hourly_rate) for p in plans]
    billing = eval_plan({"id":"cost","source":"","line":0,"quote":"","values":[]}, [], price_per_run, run_hours, hourly_rate)
    est_cost = billing["estimated_cost"]
    blockers = [d["parameter"]+"："+d["problem"] for d in domains if d.get("problem")]
    if not domains:
        blockers.append("缺少可解析的参数域")
    domain_blockers = len(blockers)
    if len({v["currency"] for v in prices + rates + budgets})>1:
        blockers.append("计价单位不一致，先确认币种和倍率")
    if any(not math.isfinite(x) or x<0 for x in (price_per_run,run_hours,hourly_rate,budget) if x is not None):
        blockers.append("价格、时长或预算无效")
    if any(len({v["amount"] for v in group})>1 for group in (prices,rates,hours,budgets)):
        blockers.append("存在不同报价、时长或预算，需指定合同")
    if any(p["per"].lower() not in ("","次","run") for p in prices):
        blockers.append("计价基准不是单次，需提供换算依据")
    if hourly_rate is not None and run_hours is None:
        blockers.append("缺少计算机时费所需的时长")
    if any(x["negative"] for x in bookings):
        blockers.append("预约信息存在不可用时段，需先确认档期")
    if len(blockers)>domain_blockers:
        est_cost = None
        billing["arithmetic"] = []
    if budget is not None and est_cost is not None and est_cost>budget:
        blockers.append("单次成本 %s 超过预算 %s，暂停安排" % (est_cost,budget))
    if blockers:
        for e in evaluated:
            e.update(feasible=False,score=0,blocked_by=blockers,estimated_cost=est_cost,arithmetic=billing["arithmetic"])
    violations_all = [dict(plan=e["plan_id"], **v) for e in evaluated for v in e["violations"]]
    feasible = [e for e in evaluated if e["feasible"]]
    if blockers:
        uncertainty.extend(b for b in blockers if "单位" in b)
        best = None
        chosen = "blocked"
        limits.extend(blockers)
        reason = "；".join(blockers)
    elif feasible:
        best = sorted(feasible, key=lambda e: (e["estimated_cost"] if e["estimated_cost"] is not None else 1e18,
                                               -len(e["assignments"])))[0]
        chosen = "candidate_plan"
        reason = ("在 %d 个候选方案中选出唯一/成本最低的可行方案（%s）；" % (len(feasible), best["plan_id"])
                  + ("所有参数均在材料给出的可行域内。" if not best["unknown_parameters"]
                     else "未定域参数：%s。" % "、".join(best["unknown_parameters"])))
    else:
        best = None
        chosen = "derived_start_point"
        reason = "候选均未通过完整核对。列出按有效步进对齐的探索起点，待人工确认。"
        limits.append(reason)
    if any(v["reason"]=="单位不匹配" for v in violations_all):
        uncertainty.append("候选单位与参数域不一致，请核对原始单位。未换算这些数值。")
    if budget is not None and est_cost is None and not blockers:
        limits.append("已给预算但未得到单次成本，暂缓排程")

    plan_rows = []
    if best:
        for r in best["assignments"]:
            plan_rows.append({"domain": r["domain"], "parameter": r["parameter"], "suggested": r["value"],
                              "min": (r["domain"] or {}).get("min"), "max": (r["domain"] or {}).get("max"),
                              "step": (r["domain"] or {}).get("step"), "unit": r["unit"],
                              "requested": r["requested"], "in_domain": r["in_domain"],
                              "assignment_source": r["assignment_source"],
                              "reason": "沿用候选方案 %s，参数在可行域内" % best["plan_id"]})
    for d in domains:
        if blockers or any(str(d["parameter"]).lower() == str(x["parameter"]).lower() for x in plan_rows):
            continue
        v = mid(d)
        if v is None:
            continue
        plan_rows.append({"domain": d, "parameter": d["parameter"], "suggested": v, "min": d["min"], "max": d["max"],
                          "step": d["step"], "unit": d["unit"], "requested": None, "in_domain": True,
                          "reason": "材料给出的可行域中点/边界（起始点，需按首轮结果调整）"})

    grid_points = 0
    for d in domains:
        if d.get("problem"):
            continue
        if d["min"] is not None and d["max"] is not None and d["step"]:
            grid_points = max(grid_points, int((d["max"] - d["min"]) / d["step"]) + 1)
        elif d["min"] is not None and d["max"] is not None:
            grid_points = max(grid_points, 5)
    batch = max(1, min(6, grid_points // 3 or 1))
    rounds = 4 if budget is not None else 3
    replicates_per_point = 2
    control_points_per_round = 1
    cap = None
    if blockers or (budget is not None and est_cost is None):
        cap = batch = rounds = 0
    elif budget is not None and est_cost and est_cost>0:
        cap = int(frac(budget)//frac(est_cost))
        original_batch = batch
        adjusted = False
        while rounds > 0:
            affordable_batch = cap//rounds//replicates_per_point-control_points_per_round
            if affordable_batch >= 1:
                batch = min(original_batch,affordable_batch)
                adjusted = True
                break
            rounds -= 1
        if not adjusted:
            batch = rounds = 0
            limits.append("预算仅覆盖 %d 次运行，不足最小一整轮（1 个实验点 + %d 个对照点）× %d 次重复；暂停排程"
                          % (cap,control_points_per_round,replicates_per_point))
    total_runs = (batch + control_points_per_round) * replicates_per_point * rounds if rounds else 0
    search_plan = {
        "budget_run_cap": cap,
        "total_runs_cap": total_runs,
        "experimental_points_per_round": batch,
        "control_points_per_round": control_points_per_round,
        "replicates_per_point": replicates_per_point,
        "accounting_formula": "total_runs=(experimental_points+control_points)*replicates*rounds; retries consume the same cap",
        "budget_note": "按单次计价，所有对照、重复和重试均计入总次数上限；达到上限后不得重试。排程为零时须先核对限制。",
        "objective": objective,
        "response_based_selection_enabled": objective["status"]=="specified",
        "method": ("两阶段：粗网格覆盖可行域 → 局部序贯加密（仅在 objective.status=specified 后，按既定方向选取前 1/3 点）"),
        "initial_points": ["%s=%s" % (r["parameter"], r["suggested"]) for r in plan_rows][:12],
        "batch_per_round": batch,
        "max_rounds": rounds,
        "stop_criteria": ["累计运行数达到 %s，或累计成本达到预算；重试也占用同一上限" % (cap if cap is not None else "计划总次数"),
                          "连续两轮最优响应改善 < 2%（仅 objective.status=specified 且有响应数值时启用）",
                          "推荐点全部触达可行域边界且按既定方向无更优点",
                          "同一参数+单位+批次条件的非重复评估已存在时，不重复计入新探索点"],
        "evaluation_ledger_fields": ["run_id","round","parameters","units","batch_id","objective_value","cost","status","is_control","replicate_of","stop_reason"],
        "duplicate_policy": "仅预注册的生物学/技术重复可共享参数点；其他完全重复评估标 duplicate，不计作新信息",
        "failure_policy": "失败评估保留日志并计成本；仅在剩余预算足够且未达到总次数上限时按预案重试一次",
        "reproducibility": "每轮记录参数点、对应响应、成本与停止理由；用同一输入重跑应得到同一批点",
    }
    cost_model = {
        "unit_price": ({"amount": price_per_run, "currency": prices[0]["currency"], "per": prices[0]["per"],
                        "source": prices[0]["source"], "line": prices[0]["line"]} if prices else None),
        "duration_hours": run_hours,
        "hourly_rate": ({"amount": hourly_rate, "currency": rates[0]["currency"], "unit": rates[0]["unit"],
                         "source": rates[0]["source"], "line": rates[0]["line"]} if rates else None),
        "budget": budget,
        "estimated_cost_per_run": est_cost,
        "estimated_total_hours": run_hours,
        "search_hours_cap": run_hours*total_runs if run_hours is not None else None,
        "search_cost_cap": round(est_cost*total_runs,4) if est_cost is not None else None,
        "planned_total_runs": total_runs,
        "runs_assumed": 1,
        "runs_assumed_scope": "candidate_evaluation 的单次成本；搜索总成本另按 planned_total_runs 复算",
        "arithmetic": billing["arithmetic"],
        "unknowns": [k for k, v in (("unit_price", prices), ("duration_hours", hours),
                                    ("hourly_rate", rates), ("budget", budget is not None)) if not v],
    }
    est_cost = cost_model["estimated_cost_per_run"]
    if est_cost is not None and budget is not None:
        budget_result = "PASS" if est_cost <= budget else "FAIL"
        budget_detail = "单次成本 %s %s 预算 %s" % (
            est_cost, "≤" if est_cost <= budget else ">", budget)
    else:
        budget_result = "PARTIAL"
        budget_detail = "缺少可解析的单次成本或预算，未做预算比较"
    time_known = run_hours is not None
    validation = {
        "arithmetic_recomputed": est_cost is not None,
        "total_run_accounting_recomputed": total_runs==((batch+control_points_per_round)*replicates_per_point*rounds if rounds else 0),
        "checks": list({
            "check": "参数是否落在可行域",
            "result": ("PASS" if plan_rows and all(r["in_domain"] is True for r in plan_rows) else "FAIL"),
            "detail": "逐个参数与材料边界比较（见 parameter_plan.csv 的 min/max/step）",
        } for _ in [0]) + [
            {"check": "成本与时长复算",
             "result": ("PASS" if est_cost is not None and time_known else "PARTIAL"),
             "detail": ("; ".join(billing["arithmetic"]) if billing["arithmetic"] else "材料未给出单价/时长，保留公式未代入")
                       + ("" if time_known else "；单次时长未知，时长部分未复算")},
            {"check": "单次成本是否在预算内", "result": budget_result, "detail": budget_detail},
            {"check": "候选方案覆盖", "result": ("PASS" if plans else "PARTIAL"),
             "detail": "识别到 %d 个候选方案" % len(plans)},
            {"check": "搜索总运行数含对照与重复", "result": "PASS",
             "detail": "(%d 实验点 + %d 对照点) × %d 重复 × %d 轮 = %d 次" % (batch,control_points_per_round,replicates_per_point,rounds,total_runs)},
            {"check": "响应优化方向", "result": "PASS" if objective["status"]=="specified" else "PARTIAL",
             "detail": objective.get("direction") or objective.get("note") or "未唯一指定"},
            {"check": "每条建议可回查", "result": ("PASS" if domains else "PARTIAL"),
             "detail": "参数边界均带来源文件与行号" if domains else "缺少可回查的参数定义"},
        ],
        "rerun": "python scripts/run_case.py --case /input/case.json --materials /input --work /app/work --out /app/output",
    }
    evidence_map = []
    for d in domains:
        evidence_map.append({"claim": "参数 %s 可行域 [%s, %s] %s" % (d["parameter"], d["min"], d["max"], d["unit"]),
                             "source": d["source"], "line": d["line"], "quote": d["quote"]})
    for p in plans:
        evidence_map.append({"claim": "候选方案 %s" % p["id"], "source": p["source"],
                             "line": p["line"], "quote": p["quote"]})
        for v in p["values"]:
            evidence_map.append({"claim": "方案 %s 的 %s = %s %s" % (p["id"],v["parameter"],v["value"],v["unit"]),
                                 **{k:v[k] for k in ("source","line","quote")}})
    for item in hours + rates:
        evidence_map.append({"claim": "时长或机时费依据", **{k:item[k] for k in ("source","line","quote")}})
    for pr in prices:
        evidence_map.append({"claim": "单价 %s %s/%s" % (pr["amount"], pr["currency"], pr["per"] or "次"),
                             "source": pr["source"], "line": pr["line"], "quote": pr["quote"]})
    for b in budgets:
        evidence_map.append({"claim": "预算 %s %s" % (b["amount"], b["currency"]),
                             "source": b["source"], "line": b["line"], "quote": b["quote"]})
    for r in responses[:8]:
        evidence_map.append({"claim": "响应指标 %s" % r["metric"], "source": r["source"],
                             "line": r["line"], "quote": r["quote"]})

    param_names = [r["parameter"] for r in plan_rows] or [d["parameter"] for d in domains]
    variables = [{"name": n, "role": "可控自变量", "unit": next((d["unit"] for d in domains
                    if d["parameter"] == n), "")} for n in param_names] or \
                [{"name": "未识别", "role": "需人工补充", "unit": ""}]
    controls = [{"name": "对照", "detail": "固定非关键参数与批次/设备，只改变推荐参数；每组至少 1 个对照点"},
                {"name": "重复", "detail": "推荐点与对照点各重复 ≥2 次，报告均值与波动"}]
    risks = [{"trigger": "推荐点触及可行域边界", "consequence": "边界外性能未知，外推可能导致越界或失败",
              "mitigation": "边界点旁追加一个内缩步长的对照点，确认趋势后再外推"},
             {"trigger": "设备档期/耗材货期不匹配", "consequence": "搜索轮次被迫压缩，停止判据不成立",
              "mitigation": "按 booking 证据锁定最早可选时段，必要时减少并行组数并记录降级原因"},
             {"trigger": "响应指标波动大于预期差异", "consequence": "无法区分参数效应与噪声",
              "mitigation": "增加重复数或延长单点采集，未达分辨力前不宣布最优"}]
    exceptions = [{"case": "无可行解", "action": "输出冲突参数对（min>max 或越界项），建议放宽/改设备，不强行给出越界值"},
                  {"case": "约束冲突（如目标温度超过材料耐温）", "action": "以材料/安全阈值为硬上限，目标降级并写明牺牲的响应"},
                  {"case": "数据/单价缺失", "action": "对应字段留 null + limits 说明，不填假定值"},
                  {"case": "设备报错", "action": "保留已完成的点，停止当前轮，按上轮最优点重试一次，再失败转人工"},
                  {"case": "指标互相矛盾", "action": "并列报告两个指标与冲突来源，不合并成单一分数"}]
    risks = [{"trigger": "候选方案 %s，%s 的原值 %s%s %s" % (v["plan"],v["parameter"],v["value"],v["unit"],v["reason"]),
              "consequence": "该方案不参与择优",
              "mitigation": ("核对单位与边界" if v["suggested"] is None else "邻近可用值 %s，仅供复核" % v["suggested"])}
             for v in violations_all[:3]] + risks
    if budget_result == "FAIL":
        risks.insert(0, {"trigger": "单次成本 %s 超过预算 %s" % (est_cost, budget),
                         "consequence": "按当前推荐点执行会超预算，搜索轮次无法完成",
                         "mitigation": "暂停排程，确认预算或核对报价"})
    confirmations = [{"item": "%s 的建议值" % r["parameter"],
                      "why": "需实验负责人确认设备量程与安全阈值与材料一致",
                      "evidence": [{"source": (r.get("domain") or {}).get("source"),
                                    "line": (r.get("domain") or {}).get("line")}]
                      if r.get("domain") else []} for r in plan_rows][:10]
    assumptions = [{"item": "单位", "detail": "参数单位沿用材料原文，不做隐式换算"},
                   {"item": "响应", "detail": "未做数值预测；响应以实测为准，材料给出数值时仅作参照"},
                   {"item": "优化目标", "detail": "objective.status=specified 才启用响应择优；未配置时仅承诺参数可行性与预算约束"}]

    summary = ("建议：%s。可行域参数 %d 个，识别候选方案 %d 个，可行方案 %d 个；"
               "单次成本 %s，单次时长 %s h。" % (
                   reason.rstrip("。"), len(domains), len(plans), len(feasible),
                   est_cost if est_cost is not None else "未知",
                   (best["estimated_hours"] if best and best["estimated_hours"] is not None
                    else (run_hours if run_hours is not None else "未知"))))
    recommendation = {"choice": chosen, "plan_id": (best["plan_id"] if best else None),
                      "rationale": reason, "settings": plan_rows,
                      "expected_effect": ("按材料给出的响应指标与可行域执行首轮；"
                                          "未预测数值，首轮后按实测调整")}

    if not rounds:
        recommendation["expected_effect"] = "暂缓执行，先核对限制。"
    for d in domains:
        for original in d.get("constraints",[])[1:]:
            evidence_map.append({"claim":"附加约束 "+d["parameter"],**{k:original[k] for k in ("source","line","quote")}})
    # 人读报告
    md = ["# 实验参数优化建议（约束感知）", "", "## 结论", "", summary, "",
          "## 参数建议", "", "| 参数 | 建议值 | 可行域 | 步进 | 单位 | 依据 |", "|-|-|-|-|-|-|"]
    for r in plan_rows:
        md.append("| %s | %s | %s ~ %s | %s | %s | %s |" % (
            r["parameter"], r["suggested"], r["min"], r["max"], r["step"] or "-", r["unit"] or "-", r["reason"]))
    if best:
        md += ["", "## 推荐值出处", ""] + [
            "- %s（%s:L%s）" % (r["parameter"],r["assignment_source"]["source"],r["assignment_source"]["line"])
            for r in plan_rows if r.get("assignment_source")]
    md += ["", "## 可行域来源", ""] + ["- %s ∈ [%s, %s] %s（%s:L%s）" % (
        d["parameter"], d["min"], d["max"], d["unit"], d["source"], d["line"]) for d in domains]
    md += ["", "## 候选方案核算", "",
           "| 方案 | 可行 | 未通过原因 | 单次成本 | 单次时长(h) | 依据 |", "|-|-|-|-|-|-|"]
    for e in evaluated[:8]:
        md.append("| %s | %s | %s | %s | %s | %s:L%s |" % (
            e["plan_id"], "是" if e["feasible"] else "否",
            "；".join([v["parameter"] + v["reason"] for v in e["violations"]] +
                      ["未定域 "+x for x in e["unknown_parameters"]] + ["缺少 "+x for x in e["missing_parameters"]] +
                      (["重复赋值"] if e["duplicate_parameter"] else []) + e.get("blocked_by",[])) or "-",
            e["estimated_cost"] if e["estimated_cost"] is not None else "未知",
            e["estimated_hours"] if e["estimated_hours"] is not None else "未知",
            e["source"], e["line"]))
    md += ["", "## 搜索策略", "", "方法：%s" % search_plan["method"],
           "每轮点数：%d；最大轮数：%d" % (batch, search_plan["max_rounds"]),
           "停止判据：", ] + ["- " + s for s in search_plan["stop_criteria"]]
    md += ["", "## 成本与时间", ""] + (["- " + x for x in cost_model["arithmetic"]]
                                       or ["- 材料未给出可解析的单价/时长，无法代入数值；见不确定性与限制"]) 
    md += ["- 按 %d 次运行核算，合计费用上限 %s，机时合计 %s 小时。" % (
        total_runs, cost_model["search_cost_cap"] if cost_model["search_cost_cap"] is not None else "未知",
        cost_model["search_hours_cap"] if cost_model["search_hours_cap"] is not None else "未知")]
    md += ["", "## 校验（复算）", ""] + ["- %s：%s（%s）" % (c["check"], c["result"], c["detail"])
                                       for c in validation["checks"]]
    md += ["", "## 风险与异常", ""] + ["- 风险：%s → %s" % (r["trigger"], r["mitigation"]) for r in risks] \
        + ["- 异常：%s → %s" % (e["case"], e["action"]) for e in exceptions]
    if uncertainty or limits:
        md += ["", "## 不确定性与限制", ""] + ["- " + x for x in uncertainty + limits]
    md += ["", "总次数上限 %d（含对照与重复）。%s" % (total_runs, search_plan["budget_note"]),
           "响应优化方向：%s；按响应择优：%s" % (objective.get("direction") or objective["status"], search_plan["response_based_selection_enabled"])]
    report = "\n".join(md).strip() + "\n"

    fields = {
        "summary": summary, "recommendation": recommendation,
        "parameter_plan": plan_rows, "feasible_domain": domains,
        "response_metrics": responses, "objective": objective, "search_plan": search_plan, "cost_model": cost_model,
        "assumptions": assumptions, "variables": variables, "controls": controls,
        "risks": risks, "exceptions": exceptions, "confirmations": confirmations,
        "evidence_map": evidence_map, "validation": validation,
        "candidate_evaluation": evaluated[:8], "violations": violations_all[:20],
        "findings": [{"parameter": r["parameter"], "value": r["suggested"], "unit": r["unit"],
                      "in_domain": r["in_domain"]} for r in plan_rows],
        "uncertainty": uncertainty, "limits": "; ".join(limits), "changes": [],
    }
    status = "blocked" if blockers else ("partial" if not best or not rounds or unreadable or objective["status"]=="conflict" else "ok")
    draft = {"status": status, "fields": fields, "uncertainty": uncertainty,
             "sources": [f.get("path") for f in evidence.get("files", [])],
             "limits": "; ".join(limits),
             "self_check": {"parameters": len(plan_rows), "domains": len(domains), "plans": len(plans),
                            "feasible_plans": len(feasible), "case_id": contract.get("case_id")},
             "artifacts": {"optimization_report.md": report}}
    dump(draft, os.path.join(a.work, "draft.json"))

    with open(os.path.join(a.work, "parameter_plan.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["parameter", "suggested", "min", "max", "step", "unit", "requested",
                    "in_domain", "reason", "evidence", "assignment_evidence"])
        for r in plan_rows:
            d = r.get("domain") or {}
            origin = r.get("assignment_source") or {}
            w.writerow([r["parameter"], r["suggested"], r["min"], r["max"], r["step"], r["unit"],
                        r["requested"], r["in_domain"], r["reason"],
                        "%s:L%s" % (d.get("source", ""), d.get("line", "")),
                        "%s:L%s" % (origin["source"],origin["line"]) if origin else ""])
    print("choice=%s params=%d domains=%d plans=%d feasible=%d status=%s"
          % (chosen, len(plan_rows), len(domains), len(plans), len(feasible), status))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
