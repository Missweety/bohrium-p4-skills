#!/usr/bin/env python3
"""flag_outliers.py - numeric typing, unit conversion and outlier flags.

Runs on cleaned.csv from clean_pipeline.py: below-LOD markers are flagged and
blanked, numeric columns are parsed, values are converted row-wise only when a
target unit is given, and outliers get <col>_flag (low/high) from physical bounds
or IQR. No row is removed and no outlier value is rewritten.

Usage: python scripts/flag_outliers.py --input work/cleaned.csv --out work [--rules rules.json]
Outputs: cleaned.csv, cleaned_unflagged.csv, outlier_meta.json, appended log rows.
"""
import argparse
import csv
import json
import math
import os
import re

UNIT_BASE = {"mg/L": ("mass", 1.0), "µg/mL": ("mass", 1.0), "g/L": ("mass", 1000.0),
             "ng/mL": ("mass", 0.001), "µg/L": ("mass", 0.001), "ng/L": ("mass", 1e-6),
             "mol/L": ("molar", 1e6), "mmol/L": ("molar", 1000.0),
             "µmol/L": ("molar", 1.0)}
UNIT_LOOKUP = {k.lower(): k for k in UNIT_BASE}


def canon(u):
    """Resolve ASCII/Unicode micro variants ('ug/L', 'μg/mL') to UNIT_BASE keys."""
    s = str(u or "").strip().replace("μ", "µ").replace(" ", "")
    s = re.sub(r"^[uU]g/", "µg/", s)
    return UNIT_LOOKUP.get(s.lower(), "")


def unit_of(u):
    return UNIT_BASE.get(canon(u))
LOD = {"nd", "n.d.", "未检出", "not detected", "none detected", "lod", "bloq"}
RULE_FIELDS = ["step", "field", "rule", "action", "rationale", "affected"]
LOG_FIELDS = ["step", "field", "row", "before", "after", "reason"]
def is_num(v):
    try:
        return math.isfinite(float(str(v).replace(",", "").replace(" ", "")))
    except ValueError:
        return False

def num(v):
    return float(str(v).replace(",", "").replace(" ", ""))

def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.reader(fh) if any(c.strip() for c in r)]
    return rows[0], rows[1:]

def append_rows(path, fields, new_rows):
    if not new_rows:
        return
    old = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            old = [dict(r) for r in csv.DictReader(fh)]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(old + new_rows)

def iqr_bounds(vals, factor):
    s = sorted(vals)
    q1, q3 = s[len(s) // 4], s[(3 * len(s)) // 4]
    return q1 - factor * (q3 - q1), q3 + factor * (q3 - q1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--rules", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rules = json.load(open(a.rules, encoding="utf-8")) if a.rules and os.path.exists(a.rules) else {}
    header, rows = read_csv(a.input)
    rule_rows, changes, anomalies, numeric = [], [], [], []
    rule = lambda s, f, t, act, why, n: rule_rows.append(dict(zip(RULE_FIELDS, [s, f, t, act, why, n])))
    log = lambda s, f, r, b, af, why: changes.append(dict(zip(LOG_FIELDS, [s, f, r, b, af, why])))
    lod = {}

    # 1) optional row-wise unit conversion (explicit target only)
    conv = rules.get("unit_conversion") or {}
    if conv.get("column") in header and conv.get("unit_column") in header:
        vj, uj = header.index(conv["column"]), header.index(conv["unit_column"])
        target, n = conv.get("target", "mg/L"), 0
        for r in rows:
            u = str(r[uj]).strip()
            src_u, dst_u = unit_of(u), unit_of(target)
            if src_u and dst_u and src_u[0] == dst_u[0] and is_num(r[vj]):
                before = r[vj]
                r[vj] = "%.6g" % (num(r[vj]) * src_u[1] / dst_u[1])
                if before != r[vj] and canon(u) != target:
                    r[uj] = target          # keep unit cell consistent with the converted value
                n += before != r[vj]
        if n:
            rule("unit_conversion", conv["column"], "按行单位换算到 %s" % target, "convert",
                 "不同单位混表不可比，换算因子来自量纲定义", n)
            log("unit", conv["column"], "*", "原始混用单位", target, "保留 6 位有效数字，可逆")

    # 2) below-LOD markers are neither missing nor zero: flag, then blank the cell
    for j, name in enumerate(header):
        if name.endswith(("_flag", "_lod")):
            continue
        hit = ["1" if (str(r[j]).strip().startswith("<") or str(r[j]).strip().lower() in LOD) else "0" for r in rows]
        if "1" in hit:
            lod[name] = hit
            for ri, r in enumerate(rows):
                if hit[ri] == "1":
                    r[j] = ""
            rule("below_lod", name, "ND/<x 标为低于检出限", "flag+blank",
                 "低于检出限不等于 0，也不等于录入缺失", hit.count("1"))
            log("below_lod", name, "*", "ND/<x", "空值+%s_lod=1" % name, "保留检出限语义，单独计数")

    # 3) numeric typing: >=90% parsable -> numeric; bad cells kept and counted
    for j, name in enumerate(header):
        if name.endswith(("_flag", "_lod")):
            continue
        vals = [r[j] for r in rows if str(r[j]).strip()]
        if vals and sum(1 for v in vals if is_num(v)) / len(vals) >= 0.9:
            numeric.append(name)
            bad = sum(1 for r in rows if str(r[j]).strip() and not is_num(r[j]))
            if bad:
                anomalies.append({"field": name, "type": "parse_error", "count": bad,
                                  "handling": "保留原字符串，未改值；需人工确认口径"})

    # 3) outliers: flag only, explicit physical bounds beat IQR
    flags = {n: ["0"] * len(rows) for n in numeric}
    phys = rules.get("physical_bounds", {})
    for name in numeric:
        j = header.index(name)
        vals = [num(r[j]) for r in rows if str(r[j]).strip() and is_num(r[j])]
        if len(vals) < 4:
            continue
        lo, hi = phys.get(name, iqr_bounds(vals, float(rules.get("iqr_factor", 1.5))))
        for ri, r in enumerate(rows):
            if str(r[j]).strip() and is_num(r[j]):
                flags[name][ri] = "low" if num(r[j]) < lo else ("high" if num(r[j]) > hi else "0")
        n = sum(1 for f in flags[name] if f != "0")
        if n:
            rule("outlier_flag", name, "IQR/物理边界 lo=%.6g hi=%.6g" % (lo, hi), "flag",
                 "异常值可能是真实高值，默认标记不删除", n)
            anomalies.append({"field": name, "type": "outlier", "count": n,
                              "handling": "新增 %s_flag(low/high)，数值未改；剔除需题面规则" % name})

    # 4) write rollback copy + flagged table
    out_header = header + ["%s_lod" % n for n in lod] + ["%s_flag" % n for n in numeric]
    out_rows = [r + [lod[n][i] for n in lod] + [flags[n][i] for n in numeric] for i, r in enumerate(rows)]
    for path, head, data in ((os.path.join(a.out, "cleaned_unflagged.csv"), header, rows),
                             (os.path.join(a.out, "cleaned.csv"), out_header, out_rows)):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(data)
    append_rows(os.path.join(a.out, "rules_table.csv"), RULE_FIELDS, rule_rows)
    append_rows(os.path.join(a.out, "change_log.csv"), LOG_FIELDS, changes)
    json.dump({"numeric_columns": numeric, "outlier_flags": {n: sum(1 for f in flags[n] if f != "0") for n in numeric},
               "lod_flags": {n: v.count("1") for n, v in lod.items()},
               "anomalies": anomalies, "rows": len(rows)},
              open(os.path.join(a.out, "outlier_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("numeric=%s flags=%s anomalies=%d" % (numeric, {n: sum(1 for f in flags[n] if f != "0") for n in numeric},
                                                len(anomalies)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
