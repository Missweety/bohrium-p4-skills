#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""repro_plan.py - build a reproduction plan and re-check reported statistics.

Two independent outputs:
  1. plan: data / environment / parameters / commands, each with verbatim evidence
     or an explicit `missing` status (never invented);
  2. checks: deterministic recomputation of relations stated in the text
     (t(df)->p, z->p, from->to percent change, estimate + symmetric normal CI -> p).
     Only text-supplied inputs from the same sentence and context are used.

Verdict vocabulary per claim:
  recomputed_consistent    numeric relation re-checked and all dependencies present
  recomputed_inconsistent  same, but the reported value disagrees beyond rounding
  partially_reproduced     relation agrees, but data/code/parameters are not fully given
  not_reproducible         no relation can be re-run and dependencies are absent
  not_checkable            relation is stated but inputs (df/p/CI) are incomplete

Stdlib only. No network, no prepared answers.
"""
from __future__ import annotations

import re
import math

import stats_check

SECTION_PATTERNS = {
    "data": re.compile(
        r"(dataset|data set|raw data|public data|GSE\d+|GEO|participants|samples|"
        r"数据集|数据来源|样本)", re.I),
    "environment": re.compile(
        r"(Python\s*\d+(?:\.\d+)?|R\s*\d+(?:\.\d+)?|MATLAB|TensorFlow\s*[\d.]*|"
        r"PyTorch\s*[\d.]*|scikit-learn|statsmodels|NumPy|CUDA\s*[\d.]*|"
        r"软件版本|运行环境)", re.I),
    "parameters": re.compile(
        r"(learning rate|batch size|epochs?|random seed|hyperparameter|"
        r"α|alpha\s*=|参数|学习率|批大小|迭代轮数)", re.I),
    "commands": re.compile(
        r"(^\s*[$>]\s*\S+|python3?\s+\S+\.py|Rscript\s+\S+|bash\s+\S+|"
        r"analysis script|运行命令|执行命令)", re.I),
    "code": re.compile(
        r"(github|gitlab|zenodo|osf\.io|repository|代码仓库|复现代码|"
        r"(?:replication|source|analysis)\s+code|code\s+(?:is|are)\s+available)", re.I),
}

CODE_AVAIL = re.compile(r"(available on request|upon request|应要求|可索取|未公开)", re.I)

PARAM_PATTERNS = [
    ("learning_rate", re.compile(r"learning rate\s*(?:of|=|:)?\s*([\d.eE+-]+)", re.I)),
    ("batch_size", re.compile(r"batch size\s*(?:of|=|:)?\s*(\d+)", re.I)),
    ("epochs", re.compile(r"epochs?\s*(?:of|=|:)?\s*(\d+)", re.I)),
    ("random_seed", re.compile(r"(?:random )?seed\s*(?:of|=|:)?\s*(\d+)", re.I)),
    ("alpha", re.compile(r"(?:α|alpha)\s*=\s*([\d.]+)", re.I)),
    ("学习率", re.compile(r"学习率\s*(?:为|=|:)?\s*([\d.eE+-]+)")),
]

NUMBER = r"[-+−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
T_RE = re.compile(r"(?<![A-Za-z])t\s*\(\s*("+NUMBER+r")\s*\)\s*[=≈]\s*("+NUMBER+r")(?![\w.]\d)",re.I)
Z_RE = re.compile(r"(?<![A-Za-z])z\s*[=≈]\s*("+NUMBER+r")(?![\w.]\d)",re.I)
P_RE = re.compile(r"(?<![a-zA-Z])p(?:\s*[- ]?value)?\s*(<=|>=|[=<>＜＞≤≥])\s*("+NUMBER+r")(?![\dEe]|\.\d)",re.I)
FROM_TO_RE = re.compile(r"(?:\bfrom|从|由)\s*("+NUMBER+r")\s*(%|[A-Za-zµμ/·^]{1,8})?\s*(?:to|到|至)\s*("+NUMBER+r")\s*(%|[A-Za-zµμ/·^]{1,8}\b)?",re.I)
PCT_RE = re.compile(r"("+NUMBER+r")\s*%")
RESULT_CUE = re.compile(
    r"(significant|reduced|increased|improved|decreased|no difference|"
    r"显著|降低|升高|改善|无差异)", re.I)
ONE_SIDED = re.compile(r"(?:one|single)[ -]?(?:sided|tailed)|单侧|单尾",re.I)
CONTEXT_SWITCH = re.compile(
    r"\b(?:treatment|group|arm|cohort|condition)\s+[A-Za-z0-9_-]+\b|"
    r"\b(?:at|after)\s+"+NUMBER+r"\s*(?:h|hr|hours?|days?|weeks?|months?)\b|"
    r"(?:治疗|处理|实验|对照|队列)\s*[A-Za-z0-9_-]*\s*组|"
    r"(?:在|经过)\s*"+NUMBER+r"\s*(?:小时|天|周|月)", re.I)
ESTIMATE_RE = re.compile(r"(?:mean difference|effect(?: size)?|estimate|beta|β)\s*(?:=|:)\s*("+NUMBER+r")", re.I)
CI_RE = re.compile(
    r"("+NUMBER+r")\s*%\s*(?:CI|confidence interval)\s*(?:=|:)?\s*[\[\(]\s*"
    r"("+NUMBER+r")\s*(?:,|\bto\b|–|—)\s*("+NUMBER+r")\s*[\]\)]", re.I)


def _sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|(?<=[。！？])\s*", text or "")
    return [p.strip() for p in parts if p.strip() and (len(p.strip())>=15 or
            T_RE.search(p) or Z_RE.search(p) or FROM_TO_RE.search(p))]


def _number(text):
    return float(text.replace("−","-"))


def _p_tolerance(text):
    mantissa, _, exp = text.lower().partition("e")
    places = len(mantissa.partition(".")[2])
    return 0.5 * 10.0**(min(0,int(exp or 0)-places)) if places or exp else 1e-12


def _build_plan(doc):
    plan = {k: [] for k in SECTION_PATTERNS}
    for para in doc.get("paragraphs") or []:
        for sent in _sentences(para["text"]):
            for kind, pat in SECTION_PATTERNS.items():
                if not pat.search(sent):
                    continue
                entry = {
                    "kind": kind,
                    "paragraph_id": para["paragraph_id"],
                    "source_file": para.get("source_file"),
                    "quote": sent[:320],
                }
                if kind == "parameters":
                    for name, ppat in PARAM_PATTERNS:
                        m = ppat.search(sent)
                        if m:
                            entry["item"] = name
                            entry["value"] = m.group(1)
                            break
                    if "item" not in entry:
                        m = pat.search(sent)
                        entry["item"] = m.group(1) if m else "parameter"
                        entry["value"] = None
                elif kind == "environment":
                    m = pat.search(sent)
                    entry["item"] = "environment"
                    entry["value"] = m.group(1) if m else None
                elif kind == "commands":
                    entry["item"] = "command"
                    entry["value"] = sent.strip()[:240]
                elif kind == "code":
                    m = re.search(r"https?://\S+|github\.com/\S+", sent)
                    entry["item"] = "code"
                    entry["value"] = m.group(0) if m else "code statement"
                    if CODE_AVAIL.search(sent) and not m:
                        entry["status"] = "missing"
                        entry["note"] = "原文仅称可索取/未公开，未提供可执行代码"
                        plan[kind].append(entry)
                        continue
                else:
                    m = pat.search(sent)
                    entry["item"] = "dataset"
                    entry["value"] = m.group(1) if m else None
                entry["status"] = "specified" if entry.get("value") else "missing"
                if entry not in plan[kind]:
                    plan[kind].append(entry)
    for kind in plan:
        if not plan[kind]:
            plan[kind].append({
                "kind": kind, "item": kind, "value": None, "status": "missing",
                "paragraph_id": None, "quote": None,
                "note": "材料中未找到该类信息；未按惯例补默认值。",
            })
    return plan


def _plan_complete(plan):
    return {kind: any(e.get("status") == "specified" for e in items)
            for kind, items in plan.items()}


def _pending(entry, reason):
    entry.update(status="not_checkable",verdict="not_checkable",reason=reason)
    return entry


MULTIPLE_TESTS = re.compile(
    r"\b(?:bonferroni|holm|sidak|šidák|benjamini[-– ]hochberg|FDR|FWER)\b|"
    r"\b(?:adjusted|corrected)[ -]+p\b|\bp(?:[- ]value)?\s*(?:was |is )?(?:adjusted|corrected)\b|"
    r"多重(?:比较|检验)校正|校正后\s*[pP]",re.I)
RATIO_SCALE = re.compile(r"\b(?:odds|hazard|risk|rate|prevalence)\s+ratio\b|\brelative risk\b|比值比|风险比|相对风险",re.I)


def _check_sentence(sent, para):
    checks = []
    common = {"paragraph_id":para["paragraph_id"],"quote":sent[:320]}
    tests = sorted([(m.start(),"student_t",m) for m in T_RE.finditer(sent)] +
                   [(m.start(),"normal_z",m) for m in Z_RE.finditer(sent)])
    # Never borrow a p-value from another test or another clause.
    for i, (pos, kind, m) in enumerate(tests):
        end = tests[i+1][0] if i+1<len(tests) else len(sent)
        segment = re.split(r"[;；]",sent[m.end():end],maxsplit=1)[0]
        candidates = list(P_RE.finditer(segment))
        e = dict(common, test=kind, computed_p=None,
                 context_prefix=re.split(r"[;；]",sent[:m.start()])[-1].strip()[-240:])
        checks.append(e)
        if kind == "student_t":
            df, t = map(_number,m.groups())
            e.update(inputs={"t":t,"df":df}, formula="two-sided Student t via regularized beta")
            if not (math.isfinite(df) and math.isfinite(t) and df>0):
                _pending(e,"自由度必须为正，检验统计量须有限")
                continue
            try:
                computed = stats_check.t_to_p(t,df)
            except (ArithmeticError,ValueError):
                _pending(e,"检验数值超出可稳定复算范围")
                continue
        else:
            z = _number(m.group(1))
            e.update(inputs={"z":z},formula="two-sided p = erfc(|z|/sqrt(2))")
            if not math.isfinite(z):
                _pending(e,"检验统计量须有限")
                continue
            computed = stats_check.z_to_p(z)
        if not 0 < computed <= 1:
            _pending(e,"双侧概率下溢或超出有效范围")
            continue
        e["computed_p"] = float(format(computed, ".14g"))
        if MULTIPLE_TESTS.search(sent):
            _pending(e,"可能涉及多重检验校正，未校正的双侧结果不能直接与报告值比较")
            continue
        if ONE_SIDED.search(sent):
            _pending(e,"原文有单侧检验限定，所列双侧值仅供参考")
            continue
        if len(candidates)!=1:
            _pending(e,"本项未报告可匹配的 p 值" if not candidates else "存在多个 p 值，需核对对应关系")
            continue
        pm = candidates[0]
        if CONTEXT_SWITCH.search(segment[:pm.start()]):
            _pending(e,"p 值前出现新的组别、处理或时间上下文，未跨上下文借用")
            continue
        op, raw = pm.groups()
        reported = _number(raw)
        e.update(reported_operator=op,reported_p=reported)
        if not 0<reported<=1 or re.match(r"\s*[%％]",segment[pm.end():]):
            _pending(e,"p 值为零、单位不明或超出范围 或量纲不明")
            continue
        tol = _p_tolerance(raw) if op=="=" else 0.0
        diff = abs(computed-reported)
        good = {"=":diff<=tol, "<":computed<reported, "＜":computed<reported,
                ">":computed>reported, "＞":computed>reported,
                "≤":computed<=reported,"<=":computed<=reported,
                "≥":computed>=reported,">=":computed>=reported}[op]
        e.update(status="checked",verdict="consistent" if good else "inconsistent",
                 tolerance=tol,abs_diff=float(format(diff,".10g")))

    changes = list(FROM_TO_RE.finditer(sent))
    for i,fm in enumerate(changes):
        start,end = _number(fm.group(1)),_number(fm.group(3))
        e = dict(common,test="percent_change",inputs={"from":start,"to":end},
                 formula="(to - from) / from * 100",computed_pct=None)
        checks.append(e)
        if not (math.isfinite(start) and math.isfinite(end)):
            _pending(e,"变化量超出可计算范围")
            continue
        if start==0:
            _pending(e,"基线为零，相对百分比变化无定义")
            continue
        computed = stats_check.percent_change(start,end)
        if not math.isfinite(computed):
            _pending(e,"相对变化溢出")
            continue
        e["computed_pct"] = round(computed,6)
        if len(changes)>1 or (fm.group(2) or "") != (fm.group(4) or ""):
            _pending(e,"前后值有多组或单位不一致，需复核")
            continue
        vals = [m for m in PCT_RE.finditer(sent) if m.end()<=fm.start() or m.start()>=fm.end()]
        if len(vals)!=1 or re.search(r"percentage points?|个百分点",sent,re.I):
            _pending(e,"未报告唯一的相对变化百分比，百分点与相对变化不能混用")
            continue
        v=vals[0]
        gap=sent[fm.end():v.start()] if v.start()>=fm.end() else sent[v.end():fm.start()]
        if re.search(r"[;；]",gap) or CONTEXT_SWITCH.search(gap) or re.match(r"\s*(?:CI\b|confidence interval|置信区间)",sent[v.end():],re.I):
            _pending(e,"百分数可能来自其他分句、组别、时间点或区间置信水平")
            continue
        raw = v.group(1)
        reported = _number(raw)
        tol = max(0.5 if "." not in raw and "e" not in raw.lower() else 0, _p_tolerance(raw))
        down = bool(re.search(r"decreas|reduc|lower|drop|fell|declin|降低|下降|减少",sent,re.I))
        up = bool(re.search(r"increas|rose|gain|higher|升高|增加|上升",sent,re.I))
        if start<0 or (down and up) or re.search(r"\b(?:no|not|never)\b|没有|未见|未降低|未升高",sent,re.I):
            _pending(e,"基线为负或方向含混，需核对变化定义与上下文")
            continue
        signed = -abs(reported) if down else reported
        direction_ok = (not down or computed<0) and (not up or (computed>0 and reported>=0))
        diff = abs(computed-signed)
        e.update(reported_pct=reported,signed_reported_pct=signed,tolerance=tol,
                 direction_agrees=direction_ok,status="checked",abs_diff=round(diff,6),
                 verdict="consistent" if direction_ok and diff<=tol else "inconsistent")
    # Fully specified Wald CI: estimate and symmetric normal CI determine SE, z and two-sided p.
    # Skip sentences with another test/change so their p-value is not silently reused for the CI.
    if not tests and not changes:
        em, cm = ESTIMATE_RE.search(sent), CI_RE.search(sent)
        if em or cm:
            e = dict(common,test="ci_normal",computed_p=None,
                     formula="SE=(upper-lower)/(2*NormalDist.inv_cdf((1+confidence)/2)); z=estimate/SE")
            checks.append(e)
            if not em or not cm:
                _pending(e,"CI 复算需要同一句中的估计值、置信水平和上下限")
                return checks
            # The inverse Wald calculation is only justified on one
            # additive scale, with one estimate and its own interval.
            if len(list(ESTIMATE_RE.finditer(sent)))!=1 or len(list(CI_RE.finditer(sent)))!=1:
                _pending(e,"多个估计或区间，需逐项标明对应关系")
                return checks
            if MULTIPLE_TESTS.search(sent) or RATIO_SCALE.search(sent):
                _pending(e,"涉及多重校正或比值尺度，不能按零为原假设的加性区间直接推算")
                return checks
            if ONE_SIDED.search(sent) or re.search(r"bootstrap|percentile|profile[- ]likelihood|credible interval|自助法|单边|贝叶斯",sent,re.I):
                _pending(e,"非双侧正态 Wald 区间，需按原方法复算")
                return checks
            if em.end()>cm.start() or re.search(r"[;；]",sent[em.end():cm.start()]) or CONTEXT_SWITCH.search(sent[em.end():cm.start()]):
                _pending(e,"估计与区间之间的组别、时间或分句不一致")
                return checks
            pmatches=list(P_RE.finditer(sent))
            if len(pmatches)==1:
                pm=pmatches[0]
                if pm.start()<cm.end() or re.search(r"[;；]",sent[cm.end():pm.start()]) or re.match(r"\s*[%％]",sent[pm.end():]):
                    _pending(e,"p 值位置或单位不明确，需复核")
                    return checks
            estimate=_number(em.group(1)); confidence=_number(cm.group(1))/100.0
            lower,upper=_number(cm.group(2)),_number(cm.group(3))
            if (not all(math.isfinite(x) for x in (estimate,lower,upper,confidence))
                    or (upper>lower and (not lower<estimate<upper or
                        not math.isclose(estimate-lower,upper-estimate,rel_tol=1e-6,abs_tol=0.0)))):
                _pending(e,"估计不在区间中心或存在非有限数，需原文标准误和区间方法")
                return checks
            e.update(inputs={"estimate":estimate,"lower":lower,"upper":upper,"confidence":confidence},
                     context_prefix=sent[:em.start()].strip()[-240:])
            try:
                derived=stats_check.ci_to_p(estimate,lower,upper,confidence)
            except (ValueError,OverflowError) as exc:
                _pending(e,"CI 输入无效："+str(exc))
                return checks
            e.update(computed_se=float(format(derived["se"],".14g")),
                     computed_z=float(format(derived["z"],".14g")),
                     computed_p=float(format(derived["p"],".14g")))
            candidates=list(P_RE.finditer(sent))
            if len(candidates)!=1:
                _pending(e,"本项未报告唯一可匹配的 p 值" if not candidates else "存在多个 p 值，需核对对应关系")
                return checks
            pm=candidates[0]
            if CONTEXT_SWITCH.search(sent[cm.end():pm.start()]):
                _pending(e,"CI 与 p 值之间出现新的组别或时间上下文")
                return checks
            op,raw=pm.groups(); reported=_number(raw)
            e.update(reported_operator=op,reported_p=reported)
            if not 0<reported<=1 or not 0<derived["p"]<=1 or re.match(r"\s*[%％]",sent[pm.end():]):
                _pending(e,"p 值为零、单位不明或超出范围")
                return checks
            tol=_p_tolerance(raw) if op=="=" else 0.0; computed=derived["p"]
            diff=abs(computed-reported)
            good={"=":diff<=tol,"<":computed<reported,"＜":computed<reported,
                  ">":computed>reported,"＞":computed>reported,"≤":computed<=reported,
                  "<=":computed<=reported,"≥":computed>=reported,">=":computed>=reported}[op]
            down=bool(re.search(r"decreas|reduc|lower|drop|fell|declin|降低|下降|减少",sent,re.I))
            up=bool(re.search(r"increas|rose|gain|higher|升高|增加|上升",sent,re.I))
            no_effect=bool(re.search(r"no (?:effect|difference)|无(?:效应|差异)",sent,re.I))
            direction_ok=True
            if down and up:_pending(e,"效应方向含混");return checks
            if down:direction_ok=estimate<0
            if up:direction_ok=estimate>0
            if no_effect:direction_ok=lower<=0<=upper
            e.update(direction_agrees=direction_ok,tolerance=tol,abs_diff=float(format(diff,".10g")),
                     status="checked",verdict="consistent" if good and direction_ok else "inconsistent")
    return checks


def build(doc):
    plan = _build_plan(doc)
    complete = _plan_complete(plan)

    claims, checks = [], []
    for para in doc.get("paragraphs") or []:
        for sent in _sentences(para["text"]):
            sent_checks = _check_sentence(sent, para)
            if not sent_checks and not RESULT_CUE.search(sent):
                continue
            checks.extend(sent_checks)
            verdicts = [c["verdict"] for c in sent_checks]
            if "inconsistent" in verdicts:
                status = "recomputed_inconsistent"
            elif "not_checkable" in verdicts:
                status = "not_checkable"
            elif "consistent" in verdicts:
                status = ("recomputed_consistent"
                          if all(complete.values()) else "partially_reproduced")
            elif sent_checks:
                status = "not_checkable"
            else:
                status = "not_reproducible" if not complete["data"] else "not_checkable"
            missing = [k for k, ok in complete.items() if not ok]
            claims.append({
                "claim_id": "C%d" % (len(claims) + 1),
                "claim": sent[:300],
                "paragraph_id": para["paragraph_id"],
                "source_file": para.get("source_file"),
                "quote": sent[:320],
                "status": status,
                "missing_dependencies": missing,
                "checks": sent_checks,
                "note": "；".join(x["reason"] for x in sent_checks if x.get("reason")) or _verdict_note(status, missing),
            })

    conflicts = [c for c in checks if c.get("verdict") == "inconsistent"]
    summary = {
        "claims": len(claims),
        "recomputed_consistent": sum(1 for c in claims if c["status"] == "recomputed_consistent"),
        "recomputed_inconsistent": sum(1 for c in claims
                                       if c["status"] == "recomputed_inconsistent"),
        "partially_reproduced": sum(1 for c in claims if c["status"] == "partially_reproduced"),
        "not_reproducible": sum(1 for c in claims if c["status"] == "not_reproducible"),
        "not_checkable": sum(1 for c in claims if c["status"] == "not_checkable"),
        "checks": len(checks),
        "conflicts": len(conflicts),
    }
    return {
        "plan": plan,
        "plan_complete": complete,
        "claims": claims,
        "checks": checks,
        "conflicts": conflicts,
        "summary": summary,
    }


def _verdict_note(status, missing):
    if status == "recomputed_consistent":
        return "复算一致，且数据/环境/参数/命令在材料中均有原文依据。"
    if status == "recomputed_inconsistent":
        return "复算与原文报告不一致（超出报告精度容差），需人工核对。"
    if status == "partially_reproduced":
        return "统计关系复算一致，但缺少：%s，只能算部分复现。" % "、".join(missing)
    if status == "not_reproducible":
        return "无可复算关系且缺少数据/命令，无法独立复现；未编造复现结果。"
    return "原文陈述不足以复算（缺 df/p/数据），标为不可核验。"
