#!/usr/bin/env python3
"""selftest - 真实调用 scripts/increment_audit.py（并用 kernel.py emit/check 落盘核对）。

正例用 examples/fixture/ 的**合成**记录与上一窗快照；负例分别缺 records 与缺窗口。
draft/result.json 由本脚本按 SKILL 第 9 步扮演执行者装配，数据全部取自入口产物。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
ENTRY = os.path.join(SCRIPTS, "increment_audit.py")
KERNEL = os.path.join(SCRIPTS, "kernel.py")
FIXTURE = os.path.join(HERE, "fixture")
OUT = os.path.join(HERE, "_out")
RECORDS = os.path.join(OUT, "records_raw.jsonl")

CODES = {"No such file or directory": "records_unreadable",
         "config.window.start/end required": "window_missing"}
ASSERTIONS = []


def scrub(text):
    return str(text).replace(ROOT, "<pkg>")


def check(name, ok, evidence):
    ASSERTIONS.append({"name": name, "pass": bool(ok), "evidence": scrub(evidence)})
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + scrub(evidence))
    return bool(ok)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return default


def jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600)


def audit(records, config, snapshot, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [sys.executable, ENTRY, "--records", records, "--config", config, "--out", out_dir]
    if snapshot:
        cmd += ["--snapshot", snapshot]
    return run(cmd)


def build_draft(work_dir, out_dir, report, increment, backfill, suppressed, alerts, snapshot):
    records_path = RECORDS
    with open(records_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    evidence = []
    for item in increment[:2]:
        for idx, line in enumerate(lines, 1):
            if item["title"] in line:
                evidence.append({"claim": "本窗新增条目：%s" % item["title"],
                                 "source_path": "records_raw.jsonl", "line": idx,
                                 "quote": item["title"]})
                break
    draft = {"status": "ok",
             "answer": ("窗口 [%s, %s)：新增 %d 条、补抓 %d 条、抑制 %d 条；"
                        "应投递提醒 %d 条（上限 %s）。基线连续性 seamless=%s。"
                        % (report["window"]["start"], report["window"]["end"],
                           len(increment), len(backfill), len(suppressed), len(alerts),
                           report["window"]["end"] and "alert.max_items",
                           report["continuity"]["seamless"])),
             "structured": {"window_report": report, "increment": increment,
                            "backfill": backfill, "suppressed": suppressed,
                            "alerts": alerts, "snapshot_next": snapshot.get("window"),
                            "counts": report["counts"]},
             "evidence": evidence,
             "uncertainty": ["合成夹具：日期粒度均为 day；真实导出的年份级日期会标 boundary_uncertain"],
             "limits": "不联网、不执行定时任务；只对本次读取的本地记录负责。"}
    with open(os.path.join(out_dir, "draft.json"), "w", encoding="utf-8") as fh:
        json.dump({"fields": draft}, fh, ensure_ascii=False, indent=1)
    return draft


def write_evidence(out_dir, proc, report):
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as fh:
        fh.write("$ python3 scripts/increment_audit.py --records examples/_out/records_raw.jsonl "
                 "--config examples/fixture/config.json --snapshot examples/fixture/snapshot_prev.json "
                 "--out <out>\n")
        fh.write("exit=%d\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                 % (proc.returncode, scrub(proc.stdout), scrub(proc.stderr)))
    with open(os.path.join(out_dir, "journal.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "entry_start", "tool": "increment_audit.py"},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "entry_exit", "code": proc.returncode},
                            ensure_ascii=False) + "\n")
        fh.write(json.dumps({"event": "window_counts", "counts": (report or {}).get("counts")},
                            ensure_ascii=False) + "\n")
    digest = hashlib.sha256()
    for name in ("increment.jsonl", "window_report.json", "snapshot_next.json", "result.json"):
        p = os.path.join(out_dir, name)
        digest.update(name.encode("utf-8"))
        if os.path.exists(p):
            with open(p, "rb") as fh:
                digest.update(fh.read())
    with open(os.path.join(out_dir, "result_snapshot.sha"), "w", encoding="utf-8") as fh:
        fh.write(digest.hexdigest() + "\n")


def positive():
    out_dir = os.path.join(OUT, "positive")
    work_dir = os.path.join(OUT, "positive_work")
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    os.makedirs(out_dir)
    os.makedirs(work_dir)

    init = run([sys.executable, KERNEL, "init", "--case",
                os.path.join(FIXTURE, "case.json"), "--out", work_dir])
    check("kernel init 成功", init.returncode == 0, "exit=%d" % init.returncode)
    contract = load(os.path.join(work_dir, "contract.json"), {})
    check("contract.json 记录 case_id 与契约字段",
          contract.get("case_id") == "synthetic-1e85736f-window"
          and bool((contract.get("contract") or {}).get("fields")),
          "contract.json:case_id + contract.fields")

    proc = audit(RECORDS,
                 os.path.join(FIXTURE, "config.json"),
                 os.path.join(FIXTURE, "snapshot_prev.json"), work_dir)
    check("增量审计退出码为 0", proc.returncode == 0, "exit=%d" % proc.returncode)
    report = load(os.path.join(work_dir, "window_report.json"))
    check("window_report.json 存在", report is not None, "work/window_report.json")
    if report is None:
        return
    counts = report.get("counts") or {}
    check("有基线：first_run=false", report.get("first_run") is False,
          "window_report.first_run=%r" % report.get("first_run"))
    check("窗口与上一窗无缝", (report.get("continuity") or {}).get("seamless") is True,
          "continuity=%s" % (report.get("continuity") or {}))
    check("增量/补抓/抑制计数符合夹具预期",
          counts.get("increment") == 3 and counts.get("backfill") == 1
          and counts.get("suppressed") == 3,
          "counts=%s" % {k: counts.get(k) for k in ("increment", "backfill", "suppressed")})
    check("变更类型含 new / version_update / retraction",
          set(counts.get("by_type") or {}) == {"new", "version_update", "retraction"},
          "by_type=%s" % counts.get("by_type"))

    increment = jsonl(os.path.join(work_dir, "increment.jsonl"))
    check("每条增量都有 why_new 四要素",
          bool(increment) and all(
              all((it.get("why_new") or {}).get(k) for k in
                  ("reason", "field", "window", "source_file")) for it in increment),
          "increment[].why_new.reason/field/window/source_file")
    check("同 DOI 重复条目被合并而非重复推送",
          any(it.get("doi") == "10.1000/mec.1" and it.get("merged_from") for it in increment)
          and sum(1 for it in increment if it.get("doi") == "10.1000/mec.1") == 1,
          "increment 中 doi=10.1000/mec.1 的条数与 merged_from")
    check("每条增量带去重键与日期字段名",
          all(it.get("dedupe_key") and it.get("date_field_used") for it in increment),
          "increment[].dedupe_key/date_field_used")

    suppressed = jsonl(os.path.join(work_dir, "suppressed.jsonl"))
    reasons = {s["reason"].split("(")[0] for s in suppressed}
    check("抑制原因覆盖 no_date / off_topic / alert_cap",
          {"no_date", "off_topic", "alert_cap"} <= reasons,
          "suppressed reasons=%s" % sorted(reasons))
    backfill = jsonl(os.path.join(work_dir, "backfill.jsonl"))
    check("延迟入库单独成表", len(backfill) == 1 and backfill[0].get("doi") == "10.1000/mec.2",
          "backfill=%s" % [b.get("doi") for b in backfill])
    alerts = load(os.path.join(work_dir, "alerts.json"), [])
    check("提醒按上限截断且记录被截断数",
          len(alerts) == 2 and counts.get("alerts_dropped") == 1,
          "alerts=%d, alerts_dropped=%r" % (len(alerts), counts.get("alerts_dropped")))

    snap = load(os.path.join(work_dir, "snapshot_next.json"), {})
    keys = snap.get("keys") or []
    check("快照推进：收录本窗新增键", "doi:10.1000/mec.4" in keys, "snapshot_next.keys 含 mec.4")
    check("快照不推进无日期记录（下一窗仍可判定）",
          "doi:10.1000/mec.3" not in keys and report.get("snapshot_excluded_keys") == 2,
          "snapshot_next 排除无日期键，snapshot_excluded_keys=%r"
          % report.get("snapshot_excluded_keys"))
    cfg = load(os.path.join(work_dir, "config_effective.json"), {})
    check("配置回执含生成查询式与 sha1",
          bool(cfg.get("generated_query")) and bool(cfg.get("config_sha1")),
          "config_effective.generated_query/config_sha1")

    draft = build_draft(work_dir, out_dir, report, increment, backfill, suppressed,
                        alerts, snap)
    # 把审计产物归档到正例输出目录，便于 eval/metrics.py 单目录复算
    for name in ("increment.jsonl", "backfill.jsonl", "suppressed.jsonl", "alerts.json",
                 "window_report.json", "snapshot_next.json", "config_effective.json"):
        shutil.copyfile(os.path.join(work_dir, name), os.path.join(out_dir, name))
    emit = run([sys.executable, KERNEL, "emit", "--draft", os.path.join(out_dir, "draft.json"),
                "--contract-dir", work_dir, "--out", out_dir])
    result = load(os.path.join(out_dir, "result.json"))
    check("emit 产出 result.json", emit.returncode == 0 and result is not None,
          "exit=%d" % emit.returncode)
    if result:
        check("result.json 回填契约字段", all(
            k in result for k in ("case_id", "status", "answer", "structured",
                                  "evidence", "uncertainty", "limits")),
            "result.json keys=%s" % sorted(result))
        check("result.structured.counts 与 window_report.counts 一致",
              (result.get("structured") or {}).get("counts") == report.get("counts"),
              "structured.counts == window_report.counts")
        check("result.answer 写明窗口与各计数",
              "2026-02-01" in result.get("answer", "")
              and str(len(increment)) in result.get("answer", ""),
              "result.answer 摘要")
    chk = run([sys.executable, KERNEL, "check", "--out", out_dir])
    check("kernel check 通过", chk.returncode == 0, "exit=%d, %s"
          % (chk.returncode, chk.stdout.strip().splitlines()[:1]))

    # 幂等：同输入重跑，增量去重键序列一致
    rep_dir = os.path.join(OUT, "positive_repeat")
    shutil.rmtree(rep_dir, ignore_errors=True)
    audit(RECORDS, os.path.join(FIXTURE, "config.json"),
          os.path.join(FIXTURE, "snapshot_prev.json"), rep_dir)
    again = jsonl(os.path.join(rep_dir, "increment.jsonl"))
    check("同输入重跑增量键序列一致",
          [i["dedupe_key"] for i in again] == [i["dedupe_key"] for i in increment],
          "两次 increment 的 dedupe_key 序列")

    write_evidence(out_dir, proc, report)
    check("三件套齐全",
          all(os.path.exists(os.path.join(out_dir, n)) for n in
              ("run.log", "journal.jsonl", "result_snapshot.sha")),
          "run.log / journal.jsonl / result_snapshot.sha")


def code_of(proc):
    text = (proc.stderr or "") + (proc.stdout or "")
    for needle, code in CODES.items():
        if needle in text:
            return code
    return "unmapped"


def negative(name, records, config, expected_code):
    out_dir = os.path.join(OUT, name)
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = audit(records, config, os.path.join(FIXTURE, "snapshot_prev.json"), out_dir)
    check("负例 %s 被拒绝" % name, proc.returncode != 0, "exit=%d" % proc.returncode)
    check("负例 %s 拒绝码=%s" % (name, expected_code), code_of(proc) == expected_code,
          "stderr 关键字命中=%s" % code_of(proc))
    check("负例 %s 不产出 window_report.json" % name,
          not os.path.exists(os.path.join(out_dir, "window_report.json")),
          "window_report.json 存在=%s"
          % os.path.exists(os.path.join(out_dir, "window_report.json")))


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(RECORDS, "w", encoding="utf-8") as fh:
        for item in load(os.path.join(FIXTURE, "records_raw.json"), []):
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    positive()

    negative("negative_records_missing", os.path.join(OUT, "no_such_records.jsonl"),
             os.path.join(FIXTURE, "config.json"), "records_unreadable")

    cfg = load(os.path.join(FIXTURE, "config.json"), {})
    cfg.pop("window", None)
    nowin = os.path.join(OUT, "config_no_window.json")
    with open(nowin, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
    negative("negative_window_missing", RECORDS,
             nowin, "window_missing")

    failed = [a for a in ASSERTIONS if not a["pass"]]
    print("\n%d 项断言，%d 项失败" % (len(ASSERTIONS), len(failed)))
    for a in failed:
        print("  FAILED:", a["name"], "::", a["evidence"])
    with open(os.path.join(OUT, "assertions.json"), "w", encoding="utf-8") as fh:
        json.dump(ASSERTIONS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
