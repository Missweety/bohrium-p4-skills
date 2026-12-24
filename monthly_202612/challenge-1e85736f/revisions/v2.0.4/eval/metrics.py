#!/usr/bin/env python3
"""独立复算一次 increment_audit 的输出（不 import 被测脚本）。

  python3 eval/metrics.py --out examples/_out/positive \\
      [--config examples/fixture/config.json]

退出码：全部通过 0，否则 1。只读、不联网。
"""
from __future__ import annotations

import argparse
import json
import os
import sys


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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="increment_audit.py 的输出目录")
    ap.add_argument("--config", help="本次使用的订阅配置，用于核对提醒优先级")
    args = ap.parse_args(argv)

    checks = []

    def check(cid, ok, evidence):
        checks.append({"id": cid, "pass": bool(ok), "evidence": evidence})

    report = load(os.path.join(args.out, "window_report.json"))
    check("window_report_exists", report is not None,
          os.path.join(args.out, "window_report.json"))
    if report is None:
        print(json.dumps({"checks": checks, "all_pass": False}, ensure_ascii=False, indent=1))
        return 1

    counts = report.get("counts") or {}
    increment = jsonl(os.path.join(args.out, "increment.jsonl"))
    backfill = jsonl(os.path.join(args.out, "backfill.jsonl"))
    suppressed = jsonl(os.path.join(args.out, "suppressed.jsonl"))
    alerts = load(os.path.join(args.out, "alerts.json"), [])
    snap = load(os.path.join(args.out, "snapshot_next.json"), {})

    check("counts_match_files",
          counts.get("increment") == len(increment)
          and counts.get("backfill") == len(backfill)
          and counts.get("suppressed") == len(suppressed)
          and counts.get("alerts") == len(alerts),
          "counts=%s vs 文件行数 increment=%d backfill=%d suppressed=%d alerts=%d"
          % (counts, len(increment), len(backfill), len(suppressed), len(alerts)))

    cap = sum(1 for s in suppressed if s.get("reason", "").split("(")[0] == "alert_cap")
    check("alert_cap_matches_dropped", cap == counts.get("alerts_dropped"),
          "suppressed(alert_cap)=%d vs counts.alerts_dropped=%r"
          % (cap, counts.get("alerts_dropped")))

    check("every_increment_has_why_new",
          bool(increment) and all(
              all((it.get("why_new") or {}).get(k) for k in
                  ("reason", "field", "window", "source_file")) for it in increment),
          "increment[].why_new 四要素")

    keys = [it.get("dedupe_key") for it in increment]
    check("increment_keys_unique", len(keys) == len(set(keys)),
          "重复去重键=%s" % [k for k in set(keys) if keys.count(k) > 1])

    check("why_new_reason_enumerated",
          all((it.get("why_new") or {}).get("reason") in
              {"key_absent_in_snapshot", "version_changed", "first_seen",
               "first_indexed_in_window_but_published_before"} for it in increment),
          "reason 取值=%s" % sorted({(it.get("why_new") or {}).get("reason")
                                     for it in increment}))

    check("suppressed_has_reason_and_source",
          all(s.get("reason") and s.get("source_file") for s in suppressed),
          "suppressed[].reason/source_file 缺失数=%d"
          % sum(1 for s in suppressed if not (s.get("reason") and s.get("source_file"))))

    no_date_keys = [s.get("dedupe_key") for s in suppressed
                    if s.get("reason", "").split("(")[0] == "no_date"]
    check("no_date_not_in_next_snapshot",
          all(k not in (snap.get("keys") or []) for k in no_date_keys),
          "无日期键 %s 是否进入 snapshot_next" % no_date_keys)

    check("increment_keys_written_to_snapshot",
          all(k in (snap.get("keys") or []) for k in keys),
          "增量键写入 snapshot_next 的比例 %d/%d"
          % (sum(1 for k in keys if k in (snap.get("keys") or [])), len(keys)))

    win = snap.get("window") or {}
    check("snapshot_window_advances",
          win.get("start") == (report.get("window") or {}).get("start")
          and win.get("end") == (report.get("window") or {}).get("end"),
          "snapshot_next.window=%s vs window_report.window=%s"
          % (win, report.get("window")))

    if args.config and os.path.exists(args.config):
        cfg = load(args.config, {}) or {}
        prio = ((cfg.get("alert") or {}).get("priority") or [])
        order = [prio.index(a.get("change_type")) if a.get("change_type") in prio else 99
                 for a in alerts]
        check("alerts_sorted_by_priority", order == sorted(order),
              "alerts.change_type=%s, priority=%s"
              % ([a.get("change_type") for a in alerts], prio))

    result = load(os.path.join(args.out, "result.json"))
    check("result_contract_filled",
          result is not None and all(k in result for k in
                                     ("case_id", "status", "answer", "structured",
                                      "evidence", "uncertainty", "limits")),
          "result.json keys=%s" % (sorted(result) if result else None))
    if result:
        check("result_counts_consistent_with_report",
              (result.get("structured") or {}).get("counts") == counts,
              "result.structured.counts vs window_report.counts")

    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass}, ensure_ascii=False, indent=1))
    for c in checks:
        print(("PASS  " if c["pass"] else "FAIL  ") + c["id"] + "  " + str(c["evidence"]))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
