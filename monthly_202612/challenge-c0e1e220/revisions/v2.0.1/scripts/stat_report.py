#!/usr/bin/env python3
"""stat_report.py - audit-first descriptive + inferential statistics (stdlib only).

Pipeline: parse -> de-duplicate (logged) -> missing/outlier report -> normality and
variance screens -> test selection (Welch t / one-way ANOVA, downgraded to
Mann-Whitney U / Kruskal-Wallis when assumptions fail) -> effect size + CI ->
interpretation with explicit limits. Writes stat_report.json, stat_results.csv,
report.md and draft.json for kernel.py emit.

Usage:
  python scripts/stat_report.py --input data.csv --value yield --group treatment --out work
"""
import argparse
import csv
import hashlib
import json
import math
import os
import sys

sys.dont_write_bytecode = True

import stat_core as core


def read_table(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        head = fh.read(4096)
        fh.seek(0)
        delim = "\t" if head.count("\t") > head.count(",") else ","
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows:
        return [], []
    header = rows[0]
    return header, [row + [""] * (len(header) - len(row)) for row in rows[1:]]


def num(v):
    try:
        number = float(str(v).replace(",", "").replace("%", ""))
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def fmt_p(p):
    if p is None or p != p:
        return "NA"
    return "< 0.001" if p < 0.001 else "%.3f" % p


def p_phrase(p):
    t = fmt_p(p)
    return t if t.startswith("<") else "= " + t


def r3(v):
    return None if v is None else round(v, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--value", required=True)
    ap.add_argument("--group", default=None)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--keep-duplicates", action="store_true")
    a = ap.parse_args()

    header, body = read_table(a.input)
    anomalies, uncertainty = [], []

    def stop(msg, status="blocked"):
        os.makedirs(a.out, exist_ok=True)
        json.dump({"status": status, "reason": msg, "input": os.path.abspath(a.input)},
                  open(os.path.join(a.out, "stat_report.json"), "w"), ensure_ascii=False, indent=1)
        cid_path = os.path.join(a.out, "contract.json")
        fields = {"result_table": "", "metrics": {}, "code_path": "stat_report.py",
                  "data_snapshot": {}, "anomalies": [{"type": "blocked", "detail": msg}]}
        if os.path.exists(cid_path):
            try:
                cid = json.load(open(cid_path, encoding="utf-8")).get("case_id")
                if cid:
                    fields["case_id"] = cid
            except (ValueError, OSError):
                pass
        json.dump({"status": status, "fields": fields, "uncertainty": [msg], "limits": msg,
                   "artifacts": {}}, open(os.path.join(a.out, "draft.json"), "w"),
                  ensure_ascii=False, indent=1)
        print("%s: %s" % (status, msg))
        return 1

    if not header or a.value not in header:
        return stop("value column %r not in header %s" % (a.value, header[:12]))
    gi, vi = (header.index(a.group) if a.group in header else None), header.index(a.value)

    seen, deduped, dups = set(), [], 0
    for r in body:
        key = tuple(r)
        if key in seen:
            dups += 1
            if not a.keep_duplicates:
                continue
        seen.add(key)
        deduped.append(r)
    if dups:
        anomalies.append({"type": "duplicate_rows", "detail": "%d 行与其他行完全重复" % dups,
                          "action": "保留（--keep-duplicates）" if a.keep_duplicates else "已剔除，样本量按去重后计"})

    rows = [r for r in deduped if num(r[vi]) is not None]
    bad = len(deduped) - len(rows)
    if bad:
        anomalies.append({"type": "unparsable_value", "detail": "%d 行的 %s 无法解析为数值" % (bad, a.value),
                          "action": "排除该行，不按 0 处理"})
    groups = {}
    for r in rows:
        key = r[gi].strip() if gi is not None else "all"
        if key == "":
            key = "(missing)"
        groups.setdefault(key, []).append(num(r[vi]))
    if gi is not None and groups.get("(missing)"):
        anomalies.append({"type": "missing_group_label", "detail": "%d 行分组字段为空"
                          % len(groups["(missing)"]), "action": "单列为一组 (missing) 并保留"})
    if not rows:
        return stop("去重与缺失处理后无可用数值")

    paired_flag = False
    for col in header:
        if col in (a.value, a.group) or gi is None:
            continue
        idx = header.index(col)
        mapping = {}
        for r in rows:
            key = r[idx].strip()
            if key:
                mapping.setdefault(key, set()).add(r[gi].strip())
        multi = sum(1 for v in mapping.values() if len(v) > 1)
        if mapping and len(mapping) >= max(3, 0.3 * len(rows)) and multi >= max(3, 0.5 * len(mapping)):
            paired_flag = True
            anomalies.append({"type": "possible_paired_design",
                              "detail": "列 %s 的同一取值出现在多个分组（%d/%d）"
                              % (col, multi, len(mapping)),
                              "action": "独立样本检验可能不适用；已标记，需人工确认后改用配对检验"})
            uncertainty.append("疑似配对/重复测量结构（%s）：当前结果按独立样本计算，配对分析未执行" % col)
            break

    desc = {}
    for k in sorted(groups):
        v = groups[k]
        sv = sorted(v)
        med = sv[len(sv) // 2] if len(sv) % 2 else (sv[len(sv) // 2 - 1] + sv[len(sv) // 2]) / 2
        desc[k] = {"n": len(v), "mean": r3(core.mean(v)), "sd": r3(core.sd(v)), "median": r3(med),
                   "q1": r3(sv[len(sv) // 4]), "q3": r3(sv[(3 * len(sv)) // 4]),
                   "min": r3(min(v)), "max": r3(max(v)), "skew": r3(core.skew(v)),
                   "missing": None, "zero_var": len(set(v)) == 1}

    keys = sorted(k for k in groups if k != "(missing)") or sorted(groups)
    sizes = [desc[k]["n"] for k in keys]
    variances = [(desc[k]["sd"] or 0) ** 2 for k in keys]
    checks = {"n_total": len(rows), "n_groups": len(keys), "n_min": min(sizes),
              "size_ratio": r3(max(sizes) / min(sizes)) if min(sizes) else None,
              "variance_ratio": r3(max(variances) / min(variances)) if min(variances) > 0 else None,
              "skew_max_abs": r3(max(abs(desc[k]["skew"] or 0) for k in keys))}
    checks["normality_screen"] = ("pass" if checks["skew_max_abs"] <= 1 and checks["n_min"] >= 8
                                  else "fail")
    checks["possible_paired_design"] = paired_flag
    checks["variance_screen"] = ("pass" if (checks["variance_ratio"] or 0) <= 4 else "fail")
    checks["normality_note"] = ("近似筛查：|偏度|≤1 且每组 n≥8 视为可用参数方法；非 Shapiro-Wilk，"
                                "小样本无法证实正态，结论需保守表述")
    if checks["n_min"] < 5:
        uncertainty.append("最小一组 n=%d，分布前提无法评估，任何检验的功效都很低" % checks["n_min"])
    if any(desc[k]["zero_var"] for k in keys):
        anomalies.append({"type": "zero_variance_group", "detail": "至少一组取值恒定",
                          "action": "参数检验前提不成立，降级非参数检验并标注 check.valid=false"})
        checks["zero_variance"] = True
        checks["normality_screen"] = "fail"

    method, stat, note = "descriptive only", None, "只有一组或未提供分组字段，不做组间推断"
    if len(keys) == 2:
        A, B = groups[keys[0]], groups[keys[1]]
        parametric = checks["normality_screen"] == "pass"
        w = core.welch(A, B)
        mw = core.mann_whitney(A, B)
        if parametric and w.get("valid"):
            method, stat, note = "Welch two-sample t-test", w, "正态筛查通过；不假设方差齐性"
            secondary = {"test": mw["test"], "p": r3(mw.get("p")), "role": "敏感性分析"}
        else:
            method, stat, note = "Mann-Whitney U", mw, "正态/方差前提不满足，降级为非参数检验并同时报告 t 检验作敏感性分析"
            secondary = {"test": w["test"], "p": r3(w.get("p")), "role": "参数方法参考"}
        effect = core.hedges_g(A, B)
    elif len(keys) > 2:
        gs = [groups[k] for k in keys]
        an = core.anova(gs)
        kw = core.kruskal(gs)
        parametric = checks["normality_screen"] == "pass" and checks["variance_screen"] == "pass"
        if parametric and an.get("valid"):
            method, stat, note = "one-way ANOVA", an, "正态与方差筛查通过；未做事后两两比较"
            secondary = {"test": kw["test"], "p": r3(kw.get("p")), "role": "敏感性分析"}
            effect = {"eta2": r3(an.get("eta2")), "omega2": r3(an.get("omega2")),
                      "name": "η²（样本内解释比例）/ ω²（对总体的偏小估计）"}
        else:
            method, stat, note = "Kruskal-Wallis", kw, "前提不满足，降级为非参数检验；未做 Dunn 事后比较"
            secondary = {"test": an["test"], "p": r3(an.get("p")), "role": "参数方法参考"}
            effect = {"epsilon2": r3(kw.get("epsilon2")), "name": "ε²（Kruskal-Wallis 效应量）"}
        uncertainty.append("多组只报告总体检验，未做事后两两比较；如需要，须做多重比较校正（如 Holm）")
    else:
        stat, secondary, effect = None, None, None

    alpha = a.alpha
    sig = None if not stat or not stat.get("valid") else (stat["p"] < alpha)
    interpretation = []
    if method.startswith("Welch"):
        d = stat["diff"]
        interpretation.append(
            "均值差（%s − %s）= %.4g，95%% CI [%.4g, %.4g]；Welch t=%.3f，df=%.2f，p %s。"
            % (keys[0], keys[1], d, stat["diff_ci"][0], stat["diff_ci"][1], stat["statistic"],
               stat["df"], p_phrase(stat["p"])))
        interpretation.append("在 α=%.2f 下%s检出组间差异；区间不含 0 与 p 值结论一致。" %
                              (alpha, "可" if sig else "未能"))
        if not sig:
            interpretation.append("不显著只表示在本样本量下未能检出差异，不等于两组相同；"
                                  "区间宽窄说明估计精度，不能读作『无差异』。")
    elif method == "Mann-Whitney U":
        interpretation.append("U=%.1f，z=%.3f，p %s；秩双列相关 r=%.3f（正值＝%s 的秩更高）。"
                              % (stat["statistic"], stat["z"], p_phrase(stat["p"]),
                                 stat["effect"], keys[0]))
        interpretation.append("该检验比较分布位置而非均值；不显著表示在本样本量下未能检出分布差异，"
                              "不等于两组相同。")
    elif method == "one-way ANOVA":
        interpretation.append("F=%.3f (df=%d, %d)，p %s；η²=%.3f，ω²=%.3f。"
                              % (stat["statistic"], stat["df"][0], stat["df"][1],
                                 p_phrase(stat["p"]), stat["eta2"], stat["omega2"] or 0))
        interpretation.append("η² 是样本内的解释比例，ω² 对总体偏小估计；两者都不是因果份额。")
    elif method == "Kruskal-Wallis":
        interpretation.append("H=%.3f (df=%d)，p %s；ε²=%s。"
                              % (stat["statistic"], stat["df"], p_phrase(stat["p"]),
                                 r3(stat.get("epsilon2"))))
    else:
        interpretation.append("仅报告描述统计；未做组间检验，不对差异下结论。")

    missing_plan = {}
    for col in header:
        miss = sum(1 for r in body if r[header.index(col)].strip() == "")
        if miss:
            missing_plan[col] = {"missing": miss, "rate": round(miss / len(body), 4)}
    if missing_plan:
        anomalies.append({"type": "missing_values", "detail": missing_plan,
                          "action": "按列逐一说明；推断仅在成对完整观测上进行，未做插补"})

    status = "ok"
    if method == "descriptive only" or (stat and not stat.get("valid")) or checks.get("zero_variance") \
            or paired_flag:
        status = "review"
    if checks["n_total"] < 20:
        status = "review"
        uncertainty.append("总样本量 n=%d，功效有限；区间可能很宽" % checks["n_total"])

    metrics = {"method": method, "alpha": alpha, "design": "independent groups",
               "value_column": a.value, "group_column": a.group,
               "groups": keys, "n_total": checks["n_total"], "descriptives": desc,
               "checks": checks,
               "test": {k: (v if k == "p" else (r3(v) if isinstance(v, float) else v))
                        for k, v in (stat or {}).items()
                        if k in ("statistic", "df", "p", "diff", "diff_ci", "z", "effect", "eta2", "omega2", "epsilon2")},
               "sensitivity": secondary,
               "effect_size": ({"g": r3(effect["g"]), "ci": [r3(x) for x in effect["ci"]],
                                "name": effect["name"]} if effect and "g" in effect else effect),
               "significant_at_alpha": sig,
               "p_text": (fmt_p(stat["p"]) if stat and stat.get("valid") else None),
               "p_format": "p < 0.001 时报上界，其余保留 3 位小数；全篇统一",
               "multiple_comparison": "未做两两比较；如做，需 Holm/BH 校正"}
    if len(keys) > 2:
        ci = {}
        for k in keys:
            d = desc[k]
            if d["n"] >= 2 and d["sd"] is not None:
                half = core.t_crit(d["n"] - 1) * d["sd"] / math.sqrt(d["n"])
                ci[k] = [r3(d["mean"] - half), r3(d["mean"] + half)]
        metrics["confidence_intervals"] = {
            "level": 0.95, "kind": "per_group_mean", "values": ci,
            "note": "组均值 t 区间；多组总体检验不合成单一区间，事后比较未做"}
    elif effect and effect.get("ci"):
        metrics["confidence_intervals"] = {
            "level": 0.95, "kind": "effect_size", "values": [r3(x) for x in effect["ci"]],
            "note": "效应量的 95% 区间（近似正态法）；区间含 0 ⇔ 效应方向不确定"}
    elif stat and stat.get("diff_ci"):
        metrics["confidence_intervals"] = {
            "level": 0.95, "kind": "difference", "values": [r3(x) for x in stat["diff_ci"]],
            "note": "两组均值差（先减小、后减大）的 95% 区间；含 0 ⇔ 双侧 p>α"}
    else:
        metrics["confidence_intervals"] = {
            "level": 0.95, "kind": "unavailable", "values": {},
            "note": "非参数或描述性结果，未给出区间估计"}

    report = ["# 统计分析结果（可复核）", "",
              "数据：`%s`，原始 %d 行，去重后 %d 行，纳入分析 %d 条观测。"
              % (os.path.basename(a.input), len(body), len(deduped), len(rows)), "",
              "## 1. 数据体检", "",
              "| 指标 | 值 |", "|-|-|",
              "| 重复行 | %d |" % dups, "| 数值不可解析 | %d |" % bad,
              "| 分组数 | %d |" % len(keys), "| 最小样本量 | %d |" % checks["n_min"],
              "| 方差比 max/min | %s |" % checks["variance_ratio"],
              "| 最大绝对偏度 | %s |" % checks["skew_max_abs"], "",
              "## 2. 描述统计", "",
              "| 组 | n | 均值 | SD | 中位数 | Q1 | Q3 | 偏度 |", "|-|-|-|-|-|-|-|-|"]
    for k in keys:
        d = desc[k]
        report.append("| %s | %d | %s | %s | %s | %s | %s | %s |"
                      % (k, d["n"], d["mean"], d["sd"], d["median"], d["q1"], d["q3"], d["skew"]))
    report += ["", "## 3. 前提检查与检验选择", "",
               "- 正态性：%s（%s）" % (checks["normality_screen"], checks["normality_note"]),
               "- 方差齐性：%s（比值 %s，>4 视为不齐）" % (checks["variance_screen"], checks["variance_ratio"]),
               "- 采用方法：**%s** —— %s" % (method, note),
               "- 敏感性分析：%s" % (("%s，p %s（%s）" % (secondary["test"], p_phrase(secondary["p"]),
                                                        secondary["role"])) if secondary else "无"), "",
               "## 4. 主结果", ""] + ["- " + s for s in interpretation]
    if effect and "g" in effect:
        report += ["- 效应量：Hedges g=%.3f，95%% CI [%.3f, %.3f]；%s"
                   % (effect["g"], effect["ci"][0], effect["ci"][1], effect["name"])]
    elif effect:
        names = {"eta2": "η²", "omega2": "ω²", "epsilon2": "ε²"}
        vals = "，".join("%s=%s" % (names.get(k, k), v) for k, v in effect.items() if k != "name" and v is not None)
        report += ["- 效应量：%s；%s" % (vals, effect["name"])]
    report += ["", "## 5. 解释边界", "",
               "- 统计显著 ≠ 实际重要；请结合效应量与区间宽度判断。",
               "- 不显著 ≠ 无差异；只能说明本样本量下未检出。",
               "- 观察性数据不支持因果表述。"]
    if uncertainty:
        report += ["- 不确定性："] + ["  - " + u for u in uncertainty]
    report += ["", "## 6. 复现", "",
               "```bash", "python scripts/stat_report.py --input %s --value %s%s --out work"
               % (os.path.basename(a.input), a.value, (" --group " + a.group) if a.group else ""),
               "```", "", "随机性：本流程无随机数；同一输入在同一版本下逐位可复现。"]

    report_text = "\n".join(report) + "\n"
    # every headline number in report.md must be traceable to the computed metrics
    traced, missing_tokens = [], []
    probes = [("method", method), ("n_total", str(checks["n_total"])), ("duplicates", str(dups)),
              ("bad_cells", str(bad)), ("n_min", str(checks["n_min"]))]
    if stat and stat.get("valid"):
        probes.append(("p_text", p_phrase(stat["p"])))
    if effect and "g" in effect:
        probes.append(("effect_g", "%.3f" % effect["g"]))
    elif effect and effect.get("eta2") is not None:
        probes.append(("effect_eta2", "%.3f" % effect["eta2"]))
    for label, token in probes:
        (traced if token in report_text else missing_tokens).append(label)
    checks["report_numbers_traced"] = not missing_tokens
    metrics["report_check"] = {"checked": traced, "missing": missing_tokens,
                               "note": "报告数字由脚本生成，未手写；缺失项说明报告与计算不一致"}
    if missing_tokens and status == "ok":
        status = "review"
        uncertainty.append("报告数字核对未通过：%s 未在正文出现" % "、".join(missing_tokens))

    os.makedirs(a.out, exist_ok=True)
    rows_csv = [["group", "n", "mean", "sd", "median", "q1", "q3", "min", "max", "skew"]]
    for k in keys:
        d = desc[k]
        rows_csv.append([k, d["n"], d["mean"], d["sd"], d["median"], d["q1"], d["q3"],
                         d["min"], d["max"], d["skew"]])
    with open(os.path.join(a.out, "stat_results.csv"), "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows_csv)
    sha1 = hashlib.sha1(open(a.input, "rb").read()).hexdigest()
    meta = {"input": os.path.basename(a.input), "sha1": sha1, "rows_raw": len(body),
            "rows_analyzed": len(rows), "status": status, "method": method,
            "anomalies": anomalies, "uncertainty": uncertainty, "metrics": metrics}
    json.dump(meta, open(os.path.join(a.out, "stat_report.json"), "w"), ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report) + "\n")
    draft = {"status": status,
             "fields": {"result_table": "stat_results.csv", "metrics": metrics,
                        "code_path": "stat_report.py", "data_snapshot": {"file": os.path.basename(a.input), "sha1": sha1},
                        "anomalies": anomalies, "report": "report.md"},
             "uncertainty": uncertainty, "sources": [{"path": os.path.basename(a.input), "sha1": sha1}],
             "changes": [{"target": "data", "type": "dedupe", "before": len(body), "after": len(deduped),
                          "reason": "完全重复行"}] if dups else [],
             "limits": ("未做缺失插补；未做多组事后两两比较；统计显著不等于实际重要" if status == "ok"
                        else "；".join(uncertainty) or "描述性结果，未做组间推断"),
             "artifacts": {"report.md": "\n".join(report) + "\n",
                           "stat_report.json": json.dumps(meta, ensure_ascii=False, indent=1),
                           "stat_results.csv": "\n".join(",".join(str(c) for c in r) for r in rows_csv) + "\n"}}
    cid_path = os.path.join(a.out, "contract.json")
    if os.path.exists(cid_path):
        try:
            cid = json.load(open(cid_path, encoding="utf-8")).get("case_id")
            if cid:
                draft["fields"]["case_id"] = cid
        except (ValueError, OSError):
            pass
    json.dump(draft, open(os.path.join(a.out, "draft.json"), "w"), ensure_ascii=False, indent=1)
    print("method=%s status=%s n=%d p %s" % (method, status, len(rows),
                                             p_phrase(stat["p"]) if stat and stat.get("valid") else "NA"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
