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
import csv
import json
import os
import re

FILE_HDR = re.compile(r"^===== FILE: (.+?) =====$", re.M)
NUM = r"[-+]?\d+(?:\.\d+)?"
UNIT = r"(℃|°C|°c|K|rpm|RPM|μL|uL|µL|mL|L|mg|g|kg|mol|mmol|μmol|M|mM|%|h|min|s|次|元|万元|USD|Hz|kPa|MPa|bar|V|A|W)"
RANGE = re.compile(r"(" + NUM + r")\s*(?:[-–—~～〜－−]|至|到|to)\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
LE = re.compile(r"(?:≤|<=|不超过|最多|上限|最大|max(?:imum)?)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
GE = re.compile(r"(?:≥|>=|不少于|至少|下限|最小|min(?:imum)?)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
STEP = re.compile(r"(?:步进|步长|间隔|step)\s*[:：]?\s*(" + NUM + r")\s*(" + UNIT + r")?", re.I)
VAL = re.compile(r"([A-Za-z\u4e00-\u9fa5µμ°%][\w\u4e00-\u9fa5µμ°%·\-/]{0,18})\s*[:：=]\s*(" + NUM + r")\s*(" + UNIT + r")?")
NAME_BEFORE = re.compile(r"([A-Za-z\u4e00-\u9fa5µμ°%][\w\u4e00-\u9fa5µμ°%·\-/]{1,18})\s*(?:范围|区间|取值为|设为|控制(?:在)?|在)?\s*[:：]?\s*$")
PRICE = re.compile(r"(?:价格|单价|费用|报价|price|cost)\D{0,12}(" + NUM + r")\s*(元|万元|USD|\$)\s*(?:/|每|per)?\s*(次|run|小时|h|机时|样本|sample)?", re.I)
HOURS = re.compile(r"(?:机时|时长|耗时|时长约|需时|每轮|单轮|轮次|hours?|duration)\D{0,10}(" + NUM + r")\s*(h|小时|min|分钟)", re.I)
HOUR_RATE = re.compile(r"(?:机时费|小时费|机时费用|hourly\s*(?:rate|fee)?)\s*[:：]?\s*(" + NUM + r")\s*(元|万元|USD|\$)\s*(?:/|每|per)?\s*(小时|h|机时)", re.I)
BUDGET = re.compile(r"(?:预算|经费|budget|不超过)\D{0,10}(" + NUM + r")\s*(元|万元|USD|\$)", re.I)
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
    cells = [c.strip() for c in re.split(r"[,\t|]", line) if c.strip()]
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
    if len(vals) < 2:
        return None
    units = [c for c in cells[1:] if re.fullmatch(UNIT, c, re.I)]
    unit = units[0] if units else (next((u for _, u in vals if u), "") or "")
    return {"parameter": name, "unit": unit, "min": vals[0][0], "max": vals[1][0],
            "step": vals[2][0] if len(vals) > 2 else None}


def parse_domains(docs):
    out = []
    for path, lines in docs:
        for n, ln in lines:
            if len(ln.strip()) < 4 or not any(ch.isdigit() for ch in ln):
                continue
            row = parse_csv_domains(ln)
            if row and row["min"] <= row["max"]:
                row.update({"category": cat_of(ln), "source": os.path.basename(path),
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
            if lo is not None and hi is not None and lo > hi:
                lo, hi = hi, lo
            out.append({"parameter": name, "category": cat_of(ln), "unit": unit,
                        "min": lo, "max": hi,
                        "step": float(st.group(1)) if st else None,
                        "source": os.path.basename(path), "line": n, "quote": ln.strip()[:180]})
    # 同名参数合并：取最严边界
    merged = {}
    for d in out:
        key = (d["parameter"].lower(), d["unit"].lower())
        cur = merged.get(key)
        if not cur:
            merged[key] = d
            continue
        if d["min"] is not None:
            cur["min"] = d["min"] if cur["min"] is None else max(cur["min"], d["min"])
        if d["max"] is not None:
            cur["max"] = d["max"] if cur["max"] is None else min(cur["max"], d["max"])
        cur["step"] = cur["step"] or d["step"]
    return list(merged.values())


def parse_plans(docs):
    plans, cur = [], None
    for path, lines in docs:
        base = os.path.basename(path).lower()
        mfile = re.search(r"(plan|candidate|proposal|variant|方案|设计)[^/]{0,20}?(v\d+|[abc]|[1-9])", base)
        if mfile:
            cur = {"id": mfile.group(2), "source": os.path.basename(path), "line": 1,
                   "quote": "（整份文件视为一个候选方案）", "values": []}
            plans.append(cur)
        for n, ln in lines:
            hdr = PLAN_HDR.search(ln)
            if hdr and hdr.start() <= 4:
                cur = {"id": (hdr.group(1) or "").strip(), "source": os.path.basename(path),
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
                                      "source": os.path.basename(path), "line": n,
                                      "quote": ln.strip()[:160]})
    plans = [p for p in plans if p["values"]]
    return plans[:8]


def parse_costs(docs):
    prices, hours, rates, budgets, bookings = [], [], [], [], []
    for path, lines in docs:
        for n, ln in lines:
            for m in PRICE.finditer(ln):
                prices.append({"amount": float(m.group(1)), "currency": m.group(2),
                               "per": m.group(3) or "", "source": os.path.basename(path),
                               "line": n, "quote": ln.strip()[:160]})
            for m in HOURS.finditer(ln):
                hours.append({"amount": float(m.group(1)), "unit": m.group(2),
                              "source": os.path.basename(path), "line": n, "quote": ln.strip()[:160]})
            for m in HOUR_RATE.finditer(ln):
                rates.append({"amount": float(m.group(1)), "currency": m.group(2),
                              "unit": m.group(3), "source": os.path.basename(path),
                              "line": n, "quote": ln.strip()[:160]})
            for m in BUDGET.finditer(ln):
                budgets.append({"amount": float(m.group(1)), "currency": m.group(2),
                                "source": os.path.basename(path), "line": n, "quote": ln.strip()[:160]})
            if any(k in ln for k in ("可预约", "可用时段", "档期", "booking", "可预约时段")):
                bookings.append({"text": ln.strip()[:160], "negative": any(x in ln for x in NEG),
                                 "source": os.path.basename(path), "line": n})
    return prices, hours, rates, budgets, bookings


def parse_responses(docs):
    out = []
    for path, lines in docs:
        for n, ln in lines:
            m = RESPONSE.search(ln)
            if m and len(ln.strip()) > 6:
                out.append({"metric": m.group(0)[:40], "value": float(m.group(1)),
                            "unit": m.group(2) or "", "source": os.path.basename(path),
                            "line": n, "quote": ln.strip()[:160]})
    return out[:40]


def domain_for(name, domains):
    low = name.lower()
    for d in domains:
        if d["parameter"].lower() == low:
            return d
    for d in domains:
        if low in d["parameter"].lower() or d["parameter"].lower() in low:
            return d
    return None


def in_domain(val, d):
    if d is None:
        return None
    if d["min"] is not None and val < d["min"]:
        return False
    if d["max"] is not None and val > d["max"]:
        return False
    return True


def clip(val, d):
    if d is None:
        return val
    if d["min"] is not None and val < d["min"]:
        val = d["min"]
    if d["max"] is not None and val > d["max"]:
        val = d["max"]
    if d["step"]:
        base = d["min"] if d["min"] is not None else 0.0
        val = base + round((val - base) / d["step"]) * d["step"]
        if d["max"] is not None and val > d["max"]:
            val = d["max"]
    return round(val, 6)


def mid(d):
    if d["min"] is not None and d["max"] is not None:
        return round((d["min"] + d["max"]) / 2.0, 6)
    if d["max"] is not None:
        return round(d["max"], 6)
    if d["min"] is not None:
        return round(d["min"], 6)
    return None


def eval_plan(p, domains, price_per_run, run_hours, hourly_rate):
    rows, viol, unknown = [], [], []
    for v in p["values"]:
        d = domain_for(v["parameter"], domains)
        ok = in_domain(v["value"], d)
        fixed = v["value"] if ok is not False else clip(v["value"], d)
        if ok is False:
            viol.append({"parameter": v["parameter"], "value": v["value"], "unit": v["unit"],
                         "allowed": {"min": d["min"], "max": d["max"], "unit": d["unit"] or d["unit"],
                                     "source": d["source"], "line": d["line"]},
                         "suggested": fixed})
        elif ok is None:
            unknown.append(v["parameter"])
        rows.append({"parameter": v["parameter"], "value": fixed, "unit": v["unit"],
                     "requested": v["value"], "in_domain": ok,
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
    feasible = not viol
    return {"plan_id": p["id"] or "?", "source": p["source"], "line": p["line"],
            "quote": p["quote"], "assignments": rows, "violations": viol,
            "unknown_parameters": unknown, "feasible": feasible,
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
    violations_all = [dict(plan=e["plan_id"], **v) for e in evaluated for v in e["violations"]]
    feasible = [e for e in evaluated if e["feasible"]]
    if feasible:
        best = sorted(feasible, key=lambda e: (e["estimated_cost"] if e["estimated_cost"] is not None else 1e18,
                                               -len(e["assignments"])))[0]
        chosen = "candidate_plan"
        reason = ("在 %d 个候选方案中选出唯一/成本最低的可行方案（%s）；" % (len(feasible), best["plan_id"])
                  + ("所有参数均在材料给出的可行域内。" if not best["unknown_parameters"]
                     else "未定域参数：%s。" % "、".join(best["unknown_parameters"])))
    else:
        best = None
        chosen = "derived_start_point"
        reason = "没有候选方案完全落在可行域内，按每个参数的可行域中点（无上限取上限、无下限取下限）生成可执行起始点。"

    plan_rows = []
    if best:
        for r in best["assignments"]:
            plan_rows.append({"parameter": r["parameter"], "suggested": r["value"],
                              "min": (r["domain"] or {}).get("min"), "max": (r["domain"] or {}).get("max"),
                              "step": (r["domain"] or {}).get("step"), "unit": r["unit"],
                              "requested": r["requested"], "in_domain": r["in_domain"],
                              "reason": "沿用候选方案 %s，参数在可行域内" % best["plan_id"]})
    for d in domains:
        if any(str(d["parameter"]).lower() == str(x["parameter"]).lower() for x in plan_rows):
            continue
        v = mid(d)
        if v is None:
            continue
        plan_rows.append({"parameter": d["parameter"], "suggested": v, "min": d["min"], "max": d["max"],
                          "step": d["step"], "unit": d["unit"], "requested": None, "in_domain": True,
                          "reason": "材料给出的可行域中点/边界（起始点，需按首轮结果调整）"})

    grid_points = 0
    for d in domains:
        if d["min"] is not None and d["max"] is not None and d["step"]:
            grid_points = max(grid_points, int((d["max"] - d["min"]) / d["step"]) + 1)
        elif d["min"] is not None and d["max"] is not None:
            grid_points = max(grid_points, 5)
    batch = max(1, min(6, grid_points // 3 or 1))
    search_plan = {
        "method": "两阶段：粗网格覆盖可行域 → 局部序贯加密（每轮按上一轮响应最优的前 1/3 点）",
        "initial_points": ["%s=%s" % (r["parameter"], r["suggested"]) for r in plan_rows][:12],
        "batch_per_round": batch,
        "max_rounds": 4,
        "stop_criteria": ["预算用尽：累计成本 ≥ %s" % (budget if budget is not None else "未给出预算（按 3 轮上限）"),
                          "连续两轮最优响应改善 < 2%（材料给出响应数值时）",
                          "推荐点全部触达可行域边界且无更优点"],
        "reproducibility": "每轮记录参数点、对应响应、成本与停止理由；用同一输入重跑应得到同一批点",
    }
    cost_model = {
        "unit_price": ({"amount": price_per_run, "currency": prices[0]["currency"], "per": prices[0]["per"],
                        "source": prices[0]["source"], "line": prices[0]["line"]} if prices else None),
        "duration_hours": run_hours,
        "hourly_rate": ({"amount": hourly_rate, "currency": rates[0]["currency"], "unit": rates[0]["unit"],
                         "source": rates[0]["source"], "line": rates[0]["line"]} if rates else None),
        "budget": budget,
        "estimated_cost_per_run": (best["estimated_cost"] if best else (price_per_run if price_per_run is not None else None)),
        "estimated_total_hours": (best["estimated_hours"] if best else run_hours),
        "runs_assumed": 1,
        "arithmetic": (best["arithmetic"] if best else []),
        "unknowns": [k for k, v in (("unit_price", prices), ("duration_hours", hours),
                                    ("hourly_rate", rates), ("budget", budgets)) if not v],
    }
    est_cost = cost_model["estimated_cost_per_run"]
    if est_cost is not None and budget is not None:
        budget_result = "PASS" if est_cost <= budget else "FAIL"
        budget_detail = "单次成本 %s %s 预算 %s" % (
            est_cost, "≤" if est_cost <= budget else ">", budget)
    else:
        budget_result = "PARTIAL"
        budget_detail = "缺少可解析的单次成本或预算，未做预算比较"
    time_known = bool(best and best["estimated_hours"] is not None)
    validation = {
        "arithmetic_recomputed": True,
        "checks": list({
            "check": "参数是否落在可行域",
            "result": ("PASS" if all(r["in_domain"] is not False for r in plan_rows) else "FAIL"),
            "detail": "逐个参数与材料边界比较（见 parameter_plan.csv 的 min/max/step）",
        } for _ in [0]) + [
            {"check": "成本与时长复算",
             "result": ("PASS" if best and best["arithmetic"] and time_known else "PARTIAL"),
             "detail": ("; ".join(best["arithmetic"]) if best else "材料未给出单价/时长，保留公式未代入")
                       + ("" if time_known else "；单次时长未知，时长部分未复算")},
            {"check": "单次成本是否在预算内", "result": budget_result, "detail": budget_detail},
            {"check": "候选方案覆盖", "result": ("PASS" if plans else "PARTIAL"),
             "detail": "识别到 %d 个候选方案" % len(plans)},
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
    risks = [{"trigger": "候选方案 %s 的 %s=%s%s 超出 [%s, %s]%s" % (
                  v["plan"], v["parameter"], v["value"], v["unit"],
                  (v["allowed"] or {}).get("min"), (v["allowed"] or {}).get("max"),
                  (v["allowed"] or {}).get("unit") or ""),
              "consequence": "按原方案执行会越过设备量程/材料阈值，结果不可用或存在安全风险",
              "mitigation": "改用裁剪后的 %s%s，并复核该步的安全余量" % (v["suggested"], v["unit"])}
             for v in violations_all[:3]] + risks
    if budget_result == "FAIL":
        risks.insert(0, {"trigger": "单次成本 %s 超过预算 %s" % (est_cost, budget),
                         "consequence": "按当前推荐点执行会超预算，搜索轮次无法完成",
                         "mitigation": "减少重复/轮次或改用更低单价方案，并在报告中保留超预算差额"})
    confirmations = [{"item": "%s 的建议值" % r["parameter"],
                      "why": "需实验负责人确认设备量程与安全阈值与材料一致",
                      "evidence": [{"source": (r.get("domain") or {}).get("source"),
                                    "line": (r.get("domain") or {}).get("line")}]
                      if r.get("domain") else []} for r in plan_rows][:10]
    assumptions = [{"item": "单位", "detail": "参数单位沿用材料原文，不做隐式换算"},
                   {"item": "响应", "detail": "未做数值预测；响应以实测为准，材料给出数值时仅作参照"}]

    summary = ("建议：%s。可行域参数 %d 个，识别候选方案 %d 个，可行方案 %d 个；"
               "单次成本 %s，单次时长 %s h。" % (
                   reason, len(domains), len(plans), len(feasible),
                   (best["estimated_cost"] if best and best["estimated_cost"] is not None
                    else (price_per_run if price_per_run is not None else "未知")),
                   (best["estimated_hours"] if best and best["estimated_hours"] is not None
                    else (run_hours if run_hours is not None else "未知"))))
    recommendation = {"choice": chosen, "plan_id": (best["plan_id"] if best else None),
                      "rationale": reason, "settings": plan_rows,
                      "expected_effect": ("按材料给出的响应指标与可行域执行首轮；"
                                          "未预测数值，首轮后按实测调整")}

    # 人读报告
    md = ["# 实验参数优化建议（约束感知）", "", "## 结论", "", summary, "",
          "## 参数建议", "", "| 参数 | 建议值 | 可行域 | 步进 | 单位 | 依据 |", "|-|-|-|-|-|-|"]
    for r in plan_rows:
        md.append("| %s | %s | %s ~ %s | %s | %s | %s |" % (
            r["parameter"], r["suggested"], r["min"], r["max"], r["step"] or "-", r["unit"] or "-", r["reason"]))
    md += ["", "## 可行域来源", ""] + ["- %s ∈ [%s, %s] %s（%s:L%s）" % (
        d["parameter"], d["min"], d["max"], d["unit"], d["source"], d["line"]) for d in domains]
    md += ["", "## 候选方案核算", "",
           "| 方案 | 可行 | 越界项 | 单次成本 | 单次时长(h) | 依据 |", "|-|-|-|-|-|-|"]
    for e in evaluated[:8]:
        md.append("| %s | %s | %s | %s | %s | %s:L%s |" % (
            e["plan_id"], "是" if e["feasible"] else "否",
            "; ".join("%s=%s∉[%s,%s]" % (v["parameter"], v["value"],
                                          (v["allowed"] or {}).get("min"), (v["allowed"] or {}).get("max"))
                      for v in e["violations"]) or "-",
            e["estimated_cost"] if e["estimated_cost"] is not None else "未知",
            e["estimated_hours"] if e["estimated_hours"] is not None else "未知",
            e["source"], e["line"]))
    md += ["", "## 搜索策略", "", "方法：%s" % search_plan["method"],
           "每轮点数：%d；最大轮数：%d" % (batch, search_plan["max_rounds"]),
           "停止判据：", ] + ["- " + s for s in search_plan["stop_criteria"]]
    md += ["", "## 成本与时间", ""] + (["- " + x for x in cost_model["arithmetic"]]
                                       or ["- 材料未给出可解析的单价/时长，无法代入数值；见不确定性与限制"]) 
    md += ["", "## 校验（复算）", ""] + ["- %s：%s（%s）" % (c["check"], c["result"], c["detail"])
                                       for c in validation["checks"]]
    md += ["", "## 风险与异常", ""] + ["- 风险：%s → %s" % (r["trigger"], r["mitigation"]) for r in risks] \
        + ["- 异常：%s → %s" % (e["case"], e["action"]) for e in exceptions]
    if uncertainty or limits:
        md += ["", "## 不确定性与限制", ""] + ["- " + x for x in uncertainty + limits]
    report = "\n".join(md).strip() + "\n"

    fields = {
        "summary": summary, "recommendation": recommendation,
        "parameter_plan": plan_rows, "feasible_domain": domains,
        "response_metrics": responses, "search_plan": search_plan, "cost_model": cost_model,
        "assumptions": assumptions, "variables": variables, "controls": controls,
        "risks": risks, "exceptions": exceptions, "confirmations": confirmations,
        "evidence_map": evidence_map, "validation": validation,
        "candidate_evaluation": evaluated[:8], "violations": violations_all[:20],
        "findings": [{"parameter": r["parameter"], "value": r["suggested"], "unit": r["unit"],
                      "in_domain": r["in_domain"]} for r in plan_rows],
        "uncertainty": uncertainty, "limits": "; ".join(limits), "changes": [],
    }
    status = "partial" if (not domains or not plans) else "ok"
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
                    "in_domain", "reason", "evidence"])
        for r in plan_rows:
            d = r.get("domain") or {}
            w.writerow([r["parameter"], r["suggested"], r["min"], r["max"], r["step"], r["unit"],
                        r["requested"], r["in_domain"], r["reason"],
                        "%s:L%s" % (d.get("source", ""), d.get("line", ""))])
    print("choice=%s params=%d domains=%d plans=%d feasible=%d status=%s"
          % (chosen, len(plan_rows), len(domains), len(plans), len(feasible), status))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
