#!/usr/bin/env python3
"""自测：1 正例 + 2 负例，全部真实执行 scripts/main.py，不 mock 入口。

夹具在临时目录现场生成，全部是**合成**记录（不是任何真实文献的数据）。
正例输出目录额外写三件证据：run.log、journal.jsonl、result_snapshot.sha。

    python3 examples/selftest.py

打印 "N 项断言，M 项失败"；有失败返回 1。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENTRY = os.path.join(ROOT, "scripts", "main.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
OUT = os.path.join(HERE, "_out")
RULE_IDS = {"R-%03d" % i for i in range(1, 15)}

TOTAL = 0
FAILS = []


def check(cond, label, detail=""):
    """记录一条断言；失败时打印实际值，禁止把失败写成通过。"""
    global TOTAL
    TOTAL += 1
    if cond:
        print("PASS  %s" % label)
    else:
        print("FAIL  %s%s" % (label, (" | " + str(detail)) if detail != "" else ""))
        FAILS.append(label)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")


def run(argv, log_path=None):
    proc = subprocess.run([sys.executable] + argv, capture_output=True, text=True)
    if log_path:
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("argv: %s\nrc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                    % (" ".join(argv), proc.returncode, proc.stdout, proc.stderr))
    return proc


def journal(path, events):
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def snapshot(out_dir, path):
    lines = []
    for name in ("result.json", "clean_table.json", "changes.jsonl", "pending.json"):
        p = os.path.join(out_dir, name)
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            lines.append("%s  %s" % (hashlib.sha256(f.read()).hexdigest(), name))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def build_positive(root):
    """合成夹具：6 行，覆盖同源重复、跨来源同值、区间、科学记数、文本、越界。"""
    case = {
        "case_id": "synth-clean-selftest",
        "note": "合成夹具：记录不是任何真实文献的数据",
        "fields": [
            {"name": "capacity", "value_from": "capacity_raw", "unit": "mAh/g",
             "precision": 1, "range": [0, 2000]},
            {"name": "rate", "value_from": "rate_raw", "unit": "%", "precision": 1},
        ],
        "key_fields": ["material"],
        "field_map": {"Capacity (mAh g-1)": "capacity_raw"},
        "dedupe_on": ["capacity", "rate"],
        "rows": [
            {"row_id": "r1", "source_id": "DOC-A", "material": "LFP",
             "capacity_raw": "158.3 mAh g-1", "rate_raw": "92.5 %"},
            {"row_id": "r2", "source_id": "DOC-A", "material": "LFP",
             "capacity_raw": "158.3 mAh g-1", "rate_raw": "92.5 %"},
            {"row_id": "r3", "source_id": "DOC-B", "material": "LFP",
             "capacity_raw": "158.3 mAh g-1", "rate_raw": "92.5 %"},
            {"row_id": "r4", "source_id": "DOC-B", "material": "NMC811",
             "capacity_raw": "1800 to 1900 mAh g-1", "rate_raw": "—"},
            {"row_id": "r5", "source_id": "DOC-C", "material": "NMC811",
             "capacity_raw": "1.62e2 mAh/g", "rate_raw": "not reported"},
            {"row_id": "r6", "source_id": "DOC-C", "material": "graphite",
             "capacity_raw": "2500 mAh g-1", "rate_raw": "80 %"},
        ],
    }
    case_dir = os.path.join(root, "positive_case")
    write_json(os.path.join(case_dir, "case.json"), case)
    return case_dir


def build_missing_key(root):
    case_dir = os.path.join(root, "neg_missing_fields")
    write_json(os.path.join(case_dir, "case.json"),
               {"case_id": "synth-no-fields",
                "rows": [{"row_id": "r1", "source_id": "DOC-A", "x": "1"}]})
    return case_dir


def build_bad_unit(root):
    case_dir = os.path.join(root, "neg_bad_unit")
    write_json(os.path.join(case_dir, "case.json"),
               {"case_id": "synth-bad-unit",
                "fields": [{"name": "capacity", "value_from": "cap",
                            "unit": "furlong per fortnight"}],
                "rows": [{"row_id": "r1", "source_id": "DOC-A", "cap": "1"}]})
    return case_dir


def scrub(text, *paths):
    """把日志里的绝对路径换成占位符，避免交付物出现本机路径。"""
    for p in paths:
        if p:
            text = text.replace(p, "<path>")
    return text


def positive(case_dir, root):
    out_dir = os.path.join(OUT, "positive")
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    proc = run([ENTRY, case_dir, out_dir])
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write("argv: scripts/main.py <case_dir> <out_dir>\nrc: %d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                % (proc.returncode, scrub(proc.stdout, out_dir, root),
                   scrub(proc.stderr, out_dir, root)))
    print(proc.stdout.strip() or "(stdout 为空)")

    rp = os.path.join(out_dir, "result.json")
    check(os.path.exists(rp), "正例 result.json 已生成", rp)
    result = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(proc.returncode == 1, "正例退出码=1（partial）", proc.returncode)
    check(result.get("status") == "partial", "正例 status=partial", result.get("status"))

    outputs = result.get("outputs") or []
    missing = [n for n in outputs
               if not os.path.exists(os.path.join(out_dir, n))
               or os.path.getsize(os.path.join(out_dir, n)) == 0]
    check(outputs and not missing, "outputs 逐个存在且非空", missing or outputs)

    table = json.load(open(os.path.join(out_dir, "clean_table.json"), encoding="utf-8"))
    rows = {r["row_id"]: r for r in table["rows"]}
    check(len(table["rows"]) == 6, "清洗表保留 6 行", len(table["rows"]))
    check(table["columns"][:2] == ["row_id", "source_id"], "columns 前两列固定",
          table["columns"][:2])
    check(table["units"].get("capacity") == "mAh/g", "容量目标单位=mAh/g",
          table["units"])

    r1 = rows.get("r1", {})
    check(r1.get("capacity", {}).get("value") == "158.3", "r1 容量换算后=158.3",
          r1.get("capacity"))
    check(r1.get("capacity", {}).get("unit") == "mAh/g", "r1 容量单位归一为 mAh/g",
          r1.get("capacity", {}).get("unit"))
    check(r1.get("capacity", {}).get("raw") == "158.3 mAh g-1", "r1 保留输入原文",
          r1.get("capacity", {}).get("raw"))
    check("r2" in (r1.get("merged_row_ids") or []), "r2 作为同源重复被合并进 r1",
          r1.get("merged_row_ids"))

    r3 = rows.get("r3", {})
    check(r3.get("duplicate_kind") == "same_key_different_source",
          "r3 标为跨来源同值", r3.get("duplicate_kind"))
    check(bool(r3), "r3 未被删除（跨来源不合并）", sorted(rows))

    r4 = rows.get("r4", {})
    cap4 = r4.get("capacity") or {}
    check(cap4.get("kind") == "range" and cap4.get("low") == "1800.0"
          and cap4.get("high") == "1900.0", "r4 区间两端保留", cap4)
    check((r4.get("rate") or {}).get("kind") == "missing", "r4 缺失值不插值",
          r4.get("rate"))

    cap5 = (rows.get("r5") or {}).get("capacity") or {}
    check(cap5.get("value") == "162.0", "r5 科学记数法换算=162.0", cap5)
    check(((rows.get("r5") or {}).get("rate") or {}).get("kind") == "text",
          "r5 非数值列标 text", (rows.get("r5") or {}).get("rate"))

    pend = json.load(open(os.path.join(out_dir, "pending.json"), encoding="utf-8"))
    codes = {it["code"] for it in pend["items"]}
    check("out_of_range" in codes, "r6 越界进待确认", sorted(codes))
    check("missing_value" in codes and "value_not_numeric" in codes,
          "缺失与非数值各留一条待确认", sorted(codes))
    check(pend["count"] == len(pend["items"]) == result["summary"]["pending"],
          "待确认条数三处一致",
          (pend["count"], len(pend["items"]), result["summary"]["pending"]))

    changes = [json.loads(x) for x in
               open(os.path.join(out_dir, "changes.jsonl"), encoding="utf-8") if x.strip()]
    bad = [c for c in changes if c.get("rule_id") not in RULE_IDS
           or not str(c.get("formula") or "").strip() or not c.get("row_id")]
    check(changes and not bad, "变更记录都带规则编号与公式", bad[:3])
    check(all(c["row_id"] in rows for c in changes), "变更可回指到清洗行",
          [c.get("row_id") for c in changes][:6])

    check(len(result.get("rules_applied") or []) == 14, "规则库 14 条全部登记",
          len(result.get("rules_applied") or []))

    m = run([METRICS, "--case", case_dir, "--out", out_dir])
    check(m.returncode == 0, "eval/metrics.py 复算全过", m.stdout.strip().splitlines()[-2:])

    journal(os.path.join(out_dir, "journal.jsonl"), [
        {"event": "fixture_built", "detail": "合成夹具 6 行，来源 DOC-A/B/C"},
        {"event": "entry_run", "detail": {"argv": ["scripts/main.py", "<case_dir>", "<out_dir>"],
                                          "rc": proc.returncode}},
        {"event": "artifacts", "detail": outputs},
        {"event": "metrics", "detail": {"rc": m.returncode}},
        {"event": "assertions", "detail": {"total": TOTAL, "failed": list(FAILS)}},
    ])
    lines = snapshot(out_dir, os.path.join(out_dir, "result_snapshot.sha"))
    check(len(lines) >= 4, "三件证据齐全（run.log/journal/sha）",
          sorted(os.listdir(out_dir)))
    return out_dir


def negative(case_dir, root, name, code, key, key_field):
    out_dir = os.path.join(OUT, name)
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    proc = run([ENTRY, case_dir, out_dir])
    print(proc.stdout.strip() or "(stdout 为空)")
    rp = os.path.join(out_dir, "result.json")
    check(os.path.exists(rp), "%s result.json 已写出" % name, rp)
    result = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    check(proc.returncode == 2, "%s 退出码=2" % name, proc.returncode)
    check(result.get("status") == "blocked", "%s status=blocked" % name,
          result.get("status"))
    check((result.get("reason") or {}).get("code") == code,
          "%s 拒绝码=%s" % (name, code), result.get("reason"))
    check(result.get("outputs") == [], "%s blocked 时 outputs 为空" % name,
          result.get("outputs"))
    check(any(key in str(v) for v in (result.get(key_field) or [])),
          "%s %s 写明缺/错的键" % (name, key_field), result.get(key_field))
    check(not os.path.exists(os.path.join(out_dir, "clean_table.json")),
          "%s 未生成清洗表" % name, os.listdir(out_dir))


def main():
    os.makedirs(OUT, exist_ok=True)
    root = tempfile.mkdtemp(prefix="litclean-")
    print("合成夹具根目录：%s（合成，非正式案例）" % root)
    try:
        positive(build_positive(root), root)
        negative(build_missing_key(root), root, "neg_missing_fields",
                 "input_keys_missing", "fields", "missing_keys")
        negative(build_bad_unit(root), root, "neg_bad_unit",
                 "field_spec_invalid", "fields[0].unit", "invalid_keys")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (TOTAL, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
