#!/usr/bin/env python3
"""clean_pipeline.py - reversible structural cleaning of one research table.

Snapshot -> header/unit normalization -> missing sentinel handling -> dedupe on the
real key. The input is never modified and nothing is dropped or imputed silently:
each action logs field, before/after, affected rows and a reason. Numeric conversion
and outlier flags are handled by flag_outliers.py (flag, never drop).

Outputs (--out): cleaned.csv, rules_table.csv, change_log.csv, snapshot.json,
clean_meta.json. dq_report.md + draft.json come from make_dq_report.py.

Usage:
  python scripts/clean_pipeline.py --input data.csv --out work [--key sample_id] [--rules rules.json]
Exit 1 with a blocked draft when the table is empty or unreadable.
"""
import argparse
import csv
import hashlib
import json
import os
import re

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "--", "—", "missing", "无", "缺失", "未检测", "空",
           "-999", "-999.0", "-9999", "-99", "#n/a"}
LOD = {"nd", "n.d.", "未检出", "not detected", "none detected", "lod", "bloq"}
UNIT_CANON = {"ug/ml": "µg/mL", "μg/ml": "µg/mL", "mcg/ml": "µg/mL", "µg/ml": "µg/mL", "mg/l": "mg/L",
              "g/l": "g/L", "ng/ml": "ng/mL", "mmol/l": "mmol/L", "umol/l": "µmol/L", "µmol/l": "µmol/L"}
UNIT_RE = re.compile("|".join(sorted(map(re.escape, UNIT_CANON), key=len, reverse=True)), re.I)
RULE_FIELDS = ["step", "field", "rule", "action", "rationale", "affected"]
LOG_FIELDS = ["step", "field", "row", "before", "after", "reason"]


def read_table(path):
    raw = open(path, "rb").read()
    meta = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    try:
        text, meta["encoding"] = raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        text, meta["encoding"] = raw.decode("gb18030", "replace"), "gb18030"
    head = text[:4096]
    meta["delimiter"] = "\t" if head.count("\t") > head.count(",") else ","
    rows = [r for r in csv.reader(text.splitlines(), delimiter=meta["delimiter"]) if any(str(c).strip() for c in r)]
    return (rows[0], rows[1:], meta) if rows else (None, None, meta)


def norm_key(v, mode):
    s = str(v).strip().lower() if mode in ("ci", "lower_strip") else str(v).strip()
    return " ".join(s.split()) if mode == "lower_strip" else s


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--key", default="")
    ap.add_argument("--key-mode", default="lower_strip", choices=["exact", "ci", "lower_strip"])
    ap.add_argument("--rules", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rules = json.load(open(a.rules, encoding="utf-8")) if a.rules and os.path.exists(a.rules) else {}
    header, body, meta = read_table(a.input)
    if header is None:
        json.dump({"status": "blocked", "note": "empty or unreadable table"}, open(
            os.path.join(a.out, "draft.json"), "w", encoding="utf-8"), ensure_ascii=False)
        print("FAIL: empty table -> status blocked")
        return 1
    rule_rows, changes = [], []
    rule = lambda s, f, t, act, why, n: rule_rows.append(dict(zip(RULE_FIELDS, [s, f, t, act, why, n])))
    log = lambda s, f, r, b, af, why: changes.append(dict(zip(LOG_FIELDS, [s, f, r, b, af, why])))
    key = [k.strip() for k in (a.key or ",".join(rules.get("key", []))).split(",") if k.strip()]
    miss_tokens = MISSING | {str(t).strip().lower() for t in rules.get("missing_tokens", [])}

    # 1) header: strip + canonical unit spelling (values untouched)
    new_header = []
    for h in header:
        canon = UNIT_RE.sub(lambda m: UNIT_CANON[m.group(0).lower().replace("μ", "µ")], str(h).strip())
        new_header.append(canon)
        if canon != str(h).strip():
            rule("header_unit", h, "单位写法归一", "rename", "同义单位导致同名列无法对齐", 1)
            log("header", h, "-", h, canon, "µg/mL 与 mg/L 数值等值，仅统一写法")
    rows = [list(r) + [""] * (len(new_header) - len(r)) for r in body]

    # 2) missing sentinels -> blank, record which tokens appeared
    for j, name in enumerate(new_header):
        hits, tokens = 0, {}
        for r in rows:
            tok = str(r[j]).strip()
            if tok and tok.lower() in miss_tokens:
                tokens[tok] = tokens.get(tok, 0) + 1
                r[j], hits = "", hits + 1
        if hits:
            rule("missing_marker", name, "空格/NA/-999 等哨兵值→空值", "blank",
                 "哨兵值参与统计会污染均值与极值", hits)
            log("missing", name, "*", "; ".join("%s×%d" % kv for kv in sorted(tokens.items()) if kv[0]) or "空白",
                "空值", "统一缺失标记，不填补")

    # 3) dedupe on normalized real key, keep first occurrence
    idx = {n: i for i, n in enumerate(new_header)}
    keep, seen, removed = [], {}, 0
    for ri, r in enumerate(rows):
        k = tuple(norm_key(r[idx[x]], a.key_mode) for x in key) if key and all(x in idx for x in key) \
            else tuple(str(c).strip() for c in r)
        if k in seen:
            removed += 1
            before = ("key=" + "|".join(str(x) for x in k)) if key else "整行与 src_row_%d 重复" % (seen[k] + 2)
            log("dedupe", ",".join(key) or "ALL", "src_row_%d" % (ri + 2), before,
                "已删除（保留 src_row_%d）" % (seen[k] + 2), "重复记录，保留首条")
            continue
        seen[k] = ri
        keep.append(r)
    if removed:
        rule("dedupe", ",".join(key) or "ALL", "主键归一化(%s)后重复保留首条" % a.key_mode,
             "drop", "同一实体多次入库会重复计数", removed)
    rows = keep

    # 4) unit column canonicalization (numeric conversion lives in flag_outliers.py)
    ucol = rules.get("unit_column")
    if ucol in new_header:
        j = new_header.index(ucol)
        for r in rows:
            tok = str(r[j]).strip().lower().replace("μ", "µ")
            if tok in UNIT_CANON and r[j] != UNIT_CANON[tok]:
                log("unit", ucol, "*", r[j], UNIT_CANON[tok], "单位写法归一")
                r[j] = UNIT_CANON[tok]

    write_csv(os.path.join(a.out, "cleaned.csv"), new_header, rows)
    json.dump(dict(meta, rows_in=len(body), columns_in=len(header), rows_out=len(rows),
                   duplicates_removed=removed, key=key, key_mode=a.key_mode),
              open(os.path.join(a.out, "snapshot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for name, fields, data in (("rules_table.csv", RULE_FIELDS, rule_rows), ("change_log.csv", LOG_FIELDS, changes)):
        with open(os.path.join(a.out, name), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(data)
    json.dump({"rows_in": len(body), "rows_out": len(rows), "duplicates_removed": removed,
               "rules_applied": len(rule_rows)},
              open(os.path.join(a.out, "clean_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("rows %d->%d dups_removed=%d rules=%d" % (len(body), len(rows), removed, len(rule_rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
