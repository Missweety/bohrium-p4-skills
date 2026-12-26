#!/usr/bin/env python3
"""increment_audit.py - replayable window increment for a LOCAL literature subscription.

No network and no scheduling: records must come from case materials, the baseline snapshot must be
provided (or produced by an earlier run), and the emitted config is for a scheduler, not proof that
anything ran. Outputs: increment.jsonl, backfill.jsonl, suppressed.jsonl, window_report.json,
snapshot_next.json, config_effective.json. Stdlib only.
"""
import argparse
from datetime import date
import hashlib
import json
import os

from window_io import cluster, gran, iso_fill, load
from window_rules import classify


def dump(out, name, obj, jsonl=False):
    with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
        if jsonl:
            for row in obj:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        else:
            json.dump(obj, fh, ensure_ascii=False, indent=1)


def item_of(rec, change, why):
    item = {k: rec[k] for k in ("title", "doi", "arxiv", "authors", "venue", "pub_type",
                                "source_file", "merged_from")}
    item.update({"change_type": change, "dedupe_key": rec["all_keys"][0],
                 "date_field_used": rec["_date_field"], "date_value": rec["_date_iso"],
                 "date_raw": rec["_date_raw"], "date_granularity": rec["_date_gran"],
                 "boundary_uncertain": rec["_date_gran"] != "day", "why_new": why})
    return item


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--snapshot")
    ap.add_argument("--out", default="work")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    cfg = json.load(open(a.config, encoding="utf-8"))
    start = str((cfg.get("window") or {}).get("start") or "")
    end = str((cfg.get("window") or {}).get("end") or "")
    if not start or not end:
        raise SystemExit("config.window.start/end required (YYYY-MM-DD, left-closed right-open)")
    try:
        dates = [date.fromisoformat(value) for value in (start, end)]
        valid = [value.isoformat() for value in dates] == [start, end] and dates[0] < dates[1]
    except ValueError:
        valid = False
    if not valid:
        raise SystemExit("config.window requires valid YYYY-MM-DD dates with start < end")
    blocks, order = cfg.get("blocks") or [], cfg.get("date_field_priority") or ["published"]
    alert = cfg.get("alert") or {}
    if a.snapshot and not os.path.isfile(a.snapshot):
        raise SystemExit("requested snapshot missing; omit --snapshot only for an intentional first run")
    snap = json.load(open(a.snapshot, encoding="utf-8")) if a.snapshot and os.path.exists(a.snapshot) else {}
    base_keys, base_sig = set(snap.get("keys") or []), snap.get("signatures") or {}
    first_run = not base_keys
    prev_end = (snap.get("window") or {}).get("end") or ""

    increment, backfill, suppressed = [], [], []
    unconsumed_keys = set()
    clusters = cluster(load(a.records))
    for rec in clusters:
        cand = {"published": rec["_pub"], "first_indexed": rec["_idx"]}
        chosen = next(((f, cand[f]) for f in order if f in cand and cand[f]), None)
        rec["_date"] = chosen[1] if chosen else None
        rec["_date_field"] = chosen[0] if chosen else "unknown"
        rec["_date_iso"] = iso_fill(rec["_date"]) if rec["_date"] else ""
        rec["_date_raw"] = "%04d-%02d-%02d" % tuple(x or 0 for x in rec["_date"]) if rec["_date"] else ""
        rec["_date_gran"] = gran(rec["_date"]) if rec["_date"] else "unknown"
        bucket, change, payload = classify(rec, start, end, base_keys, base_sig, first_run)
        if bucket == "suppress":
            suppressed.append({"title": rec["title"], "dedupe_key": rec["all_keys"][0],
                               "reason": payload, "source_file": rec["source_file"]})
            if payload.split("(")[0] in ("future_date", "no_date"):
                # Not consumed this window: must stay detectable when a usable date appears.
                unconsumed_keys.update(rec["all_keys"])
        elif bucket == "backfill":
            backfill.append(item_of(rec, change, payload))
        else:
            increment.append(item_of(rec, change, payload))

    min_blocks = int(alert.get("min_blocks") or 0)
    prio = alert.get("priority") or ["retraction", "correction", "new", "version_update", "first_seen"]
    detected = len(increment)
    if blocks and min_blocks:
        kept, by_key = [], {c["all_keys"][0]: c for c in clusters}
        for it in increment:
            hay = (it["title"] + " " + by_key.get(it["dedupe_key"], {}).get("abstract", "")).lower()
            it["matched_blocks"] = sum(
                1 for b in blocks if any(str(t).lower() in hay for t in
                                         list(b.get("terms") or []) + list(b.get("synonyms") or [])))
            if it["matched_blocks"] >= min_blocks:
                kept.append(it)
            else:
                suppressed.append({"title": it["title"], "dedupe_key": it["dedupe_key"],
                                   "reason": "off_topic(blocks=%d)" % it["matched_blocks"],
                                   "source_file": it["source_file"]})
        increment = kept
    increment.sort(key=lambda i: i["date_value"] or "", reverse=True)
    increment.sort(key=lambda i: prio.index(i["change_type"]) if i["change_type"] in prio else 99)
    max_items = int(alert.get("max_items") or 0)
    alerts = increment[:max_items] if max_items else list(increment)
    for it in increment[len(alerts):]:
        suppressed.append({"title": it["title"], "dedupe_key": it["dedupe_key"],
                           "reason": "alert_cap", "source_file": it["source_file"]})

    # Deferred records never erase a previously consumed version.
    next_keys = sorted(base_keys | {k for c in clusters for k in c["all_keys"] if k not in unconsumed_keys})
    signatures = {k:v for k,v in base_sig.items() if k in base_keys}
    for c in clusters:
        for key in c["all_keys"]:
            if key not in unconsumed_keys:
                signatures[key] = c["sig"]
    cfg_sha = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    query = " AND ".join("(" + " OR ".join('"%s"' % t for t in
                                           list(b.get("terms") or []) + list(b.get("synonyms") or []))
                         + ")" for b in blocks)
    run_id = hashlib.sha1((cfg_sha + start + end + ",".join(sorted(
        i["dedupe_key"] for i in increment))).encode("utf-8")).hexdigest()[:12]
    reasons = [s["reason"].split("(")[0] for s in suppressed]
    report = {"subscription_id": cfg.get("subscription_id"), "timezone": cfg.get("timezone"),
              "window": {"start": start, "end": end}, "first_run": first_run,
              "continuity": {"previous_window_end": prev_end or "none",
                             "seamless": bool(prev_end) and prev_end == start,
                             "note": "no snapshot: cannot claim increment" if first_run else ""},
              "counts": {"clusters": len(clusters), "detected": detected,
                         "increment": len(increment), "alerts": len(alerts),
                         "alerts_dropped": len(increment) - len(alerts), "backfill": len(backfill),
                         "suppressed": len(suppressed),
                         "by_type": {t: sum(1 for i in increment if i["change_type"] == t)
                                     for t in sorted({i["change_type"] for i in increment})}},
              "suppressed_by_reason": {r: reasons.count(r) for r in sorted(set(reasons))},
              "snapshot_excluded_keys": len(unconsumed_keys),
              "run_id": run_id, "config_sha1": cfg_sha,
              "generated_by": "increment_audit.py v1.1.0 (stdlib, offline, no scheduling)"}
    dump(a.out, "increment.jsonl", increment, True)
    dump(a.out, "alerts.json", alerts)
    dump(a.out, "backfill.jsonl", backfill, True)
    dump(a.out, "suppressed.jsonl", suppressed, True)
    dump(a.out, "window_report.json", report)
    dump(a.out, "snapshot_next.json", {"subscription_id": cfg.get("subscription_id"),
                                       "window": {"start": start, "end": end},
                                       "generated_run_id": run_id, "keys": next_keys,
                                       "signatures": signatures})
    dump(a.out, "config_effective.json", dict(cfg, generated_query=query, config_sha1=cfg_sha,
                                              note="配置供调度器使用；本次未执行任何定时任务"))
    print("window=[%s,%s) first_run=%s increment=%d alerts=%d backfill=%d suppressed=%d run_id=%s"
          % (start, end, first_run, len(increment), len(alerts), len(backfill), len(suppressed), run_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
