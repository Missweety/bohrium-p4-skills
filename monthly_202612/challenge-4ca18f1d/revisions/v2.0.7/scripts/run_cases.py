#!/usr/bin/env python3
"""Build, audit or maintain a bilingual termbase from reviewed evidence proposals."""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def indexed(rows, key):
    lookup = {row[key]: row for row in rows}
    if len(lookup) != len(rows):
        raise ValueError(f"duplicate {key}")
    return lookup


def contains(term, quote, language):
    if language == "zh":
        return term in quote
    return bool(re.search(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", quote, re.I))


def valid_card(card):
    quote = card.get("quote")
    locator = card.get("locator")
    return (isinstance(quote, str) and bool(quote.strip())
            and isinstance(locator, str) and bool(locator.strip())
            and hashlib.sha256(quote.encode("utf-8")).hexdigest() == card.get("sha256"))


def lookup_key(label):
    return " ".join(unicodedata.normalize("NFKC", label).casefold().split())


def verify_candidate(item, cards, sources):
    if any(not isinstance(item.get(k),str) or not item[k].strip() for k in ("term_zh","term_en")):
        return "empty_term"
    aliases = item.get("aliases", [])
    if (not isinstance(aliases, list) or
            any(not isinstance(a, str) or not a.strip() or a != a.strip() for a in aliases) or
            len(set(aliases)) != len(aliases)):
        return "invalid_alias_list"
    keys=[lookup_key(x) for x in aliases]
    if len(set(keys))!=len(keys) or set(keys)&{lookup_key(item["term_en"]),lookup_key(item["term_zh"])}:
        return "alias_key_collision"
    supporting = {}
    evidence_ids = item.get("evidence_ids")
    if not isinstance(evidence_ids, list) or any(not isinstance(card_id, str) for card_id in evidence_ids):
        return "invalid_evidence_ids"
    if len(evidence_ids)!=len(set(evidence_ids)):
        return "duplicate_evidence_id"
    alias_evidence_ids = item.get("alias_evidence_ids", {})
    if not isinstance(alias_evidence_ids, dict) or any(
        not isinstance(card_id, str) for card_id in alias_evidence_ids.values()
    ):
        return "invalid_alias_evidence_ids"
    for card_id in evidence_ids:
        card = cards.get(card_id)
        source = sources.get(card.get("source_id")) if card else None
        if not source or source.get("state") != "read":
            return "missing_or_unread_evidence"
        if not valid_card(card):
            return "invalid_evidence_card"
        lang = source.get("language")
        if lang not in {"zh", "en"} or not isinstance(source.get("work_id"),str) or not source["work_id"].strip():
            return "invalid_source_metadata"
        if not contains(item[f"term_{lang}"], card["quote"], lang):
            return "term_absent_from_excerpt"
        supporting[lang] = source["work_id"]
    for alias, card_id in alias_evidence_ids.items():
        card = cards.get(card_id)
        source = sources.get(card.get("source_id")) if card else None
        if not source or source.get("state") != "read":
            return "unverified_alias_evidence"
        if not valid_card(card) or source.get("language") not in ("zh","en") or not isinstance(source.get("work_id"),str) or not source["work_id"].strip():
            return "invalid_alias_evidence_card"
        if alias not in item.get("aliases", []) or not alias.strip() or not contains(alias,card["quote"],"en" if alias.isascii() else "zh"):
            return "unverified_alias_evidence"
    if set(supporting) != {"zh", "en"}:
        return "missing_bilingual_support"
    if not all(isinstance(item.get(k),str) and item[k].strip() for k in ("definition", "usage_boundary", "concept_review")):
        return "missing_concept_review"
    return None


def collect(case, candidates, cards, sources):
    old = indexed(case.get("old", []), "term_id")
    terms, pending, changes = [], [], []
    by_topic = {}
    for item in candidates:
        if item["topic"] in by_topic:
            raise ValueError(f"duplicate candidate topic: {item['topic']}")
        by_topic[item["topic"]] = item

    for topic in case["topics"]:
        item = by_topic.get(topic)
        reason = verify_candidate(item, cards, sources) if item else "missing_proposal"
        previous = [r for r in old.values() if r["topic"] == topic]
        if reason:
            pending.append({"topic": topic, "reason": reason, "previous": previous})
            continue
        first = previous[0] if previous else None
        stable = first["term_id"] if first else "QML-N-" + hashlib.sha256(topic.encode()).hexdigest()[:10]
        entry = {**item, "term_id": stable, "subfield": case["domain"], "status": "collected",
                 "review_status": "curator_reviewed_not_external"}
        bound = entry.get("alias_evidence_ids", {})
        entry["unverified_aliases"] = [a for a in item.get("aliases", []) if a not in bound]
        entry["aliases"] = [a for a in item.get("aliases", []) if a in bound]
        terms.append(entry)
        if first and any(first[k] != entry[k] for k in ("term_zh", "term_en")):
            changes.append({"action": "normalize_name", "status": "applied", "term_id": stable,
                            "before": first, "after": {k: entry[k] for k in ("term_zh", "term_en")},
                            "evidence_ids": entry["evidence_ids"]})
        for duplicate in previous[1:]:
            if (duplicate["term_en"].casefold() != entry["term_en"].casefold()
                    or duplicate["term_zh"] not in entry.get("alias_evidence_ids", {})):
                pending.append({"topic": topic, "reason": "alias_equivalence_unverified", "previous": duplicate})
                continue
            if case["mode"] != "maintain":
                changes.append({"action": "merge_alias", "status": "applied", "from_id": duplicate["term_id"],
                                "into_id": stable, "before": duplicate, "after": entry,
                                "evidence_ids": list(dict.fromkeys(entry["evidence_ids"]+[entry["alias_evidence_ids"][duplicate["term_zh"]]]))})
    for row in old.values():
        if row["topic"] not in case["topics"]:
            pending.append({"topic": row["topic"], "reason": "missing_evidence", "previous": row})
    return terms, pending, changes, old


def maintenance(request, terms, old, sources):
    matches=[r for r in terms if r["topic"]==request.get("topic")]
    entry=matches[0] if len(matches)==1 else None
    action = request["action"]
    record = {"request_id": request["id"], "action": action, "status": "pending"}
    def pending(reason):
        return dict(record,reason=reason)
    if action in ("check_access","dedup_sources"):
        ids=request.get("source_ids")
        if not isinstance(ids,list) or not ids or any(not isinstance(k,str) or not k.strip() for k in ids):
            return pending("invalid_source_list")
    if action in ("add","merge","clarify"):
        if entry is None:
            return pending("ambiguous_or_missing_topic")
        if any(request.get(k) not in (None,entry["term_id"]) for k in ("term_id","into_id")):
            return pending("target_id_mismatch")
        if action=="merge" and (not isinstance(request.get("from_id"),str) or not request.get("into_id")):
            return pending("missing_merge_id")
        if action=="clarify":
            previous=old.get(entry["term_id"])
            if not previous or previous.get("topic")!=entry["topic"] or not request.get("term_id"):
                return pending("clarify_topic_mismatch")
    if action == "check_access":
        record["sources"] = {i: sources.get(i, {}).get("state", "missing") for i in request["source_ids"]}
        record["reason"] = "source_unavailable_no_inference"
    elif action == "dedup_sources":
        selected = [sources.get(sid) for sid in request["source_ids"]]
        works = {r.get("work_id") for r in selected if r}
        if (len(set(request["source_ids"])) == len(selected) >= 2
                and all(r and r.get("state")=="read" for r in selected)
                and len(works)==1 and all(isinstance(w,str) and w.strip() for w in works)):
            record.update(status="applied", before=request["source_ids"],
                          after={"canonical_work": works.pop(), "entrypoints_retained": request["source_ids"]})
    elif entry and action == "merge":
        source = old.get(request["from_id"])
        if (source and source.get("topic")==entry["topic"] and source["term_id"]!=entry["term_id"] and entry["term_id"] == request["into_id"] and source["term_zh"] in entry["aliases"]
                and source["term_en"].casefold() == entry["term_en"].casefold()
                and source["term_zh"] in entry.get("alias_evidence_ids", {})):
            record.update(status="applied", before=source, after={"term_id": entry["term_id"]},
                          evidence_ids=list(dict.fromkeys(entry["evidence_ids"]+[entry["alias_evidence_ids"][source["term_zh"]]])))
    elif entry and action == "clarify" and entry["term_id"] in old and entry["term_id"] == request["term_id"]:
        record.update(status="applied", before=old[entry["term_id"]], after=entry,
                      evidence_ids=entry["evidence_ids"])
    elif entry and action == "add" and entry["term_id"] not in old:
        record.update(status="applied", before=None, after=entry, evidence_ids=entry["evidence_ids"])
    if record["status"]=="pending":
        record.setdefault("reason",{"merge":"alias_or_topic_mismatch","dedup_sources":"distinct_read_sources_required"}.get(action,"check_target_and_action"))
    return record


def export_lookup(output, terms, cards, sources):
    """Export a reviewable bilingual sheet and a collision-preserving index."""
    import csv,unicodedata
    index={}
    def cell(value):
        text=str(value)
        return "'"+text if text.lstrip().startswith(("=","+","-","@")) else text
    with (output/"glossary.csv").open("w",encoding="utf-8-sig",newline="") as fh:
        writer=csv.writer(fh)
        writer.writerow(["编号","中文","英文","已核别名","定义","适用边界","对应依据","来源及定位","待核别名"])
        for term in terms:
            ids=list(dict.fromkeys(term["evidence_ids"]+list(term.get("alias_evidence_ids",{}).values())))
            refs=[]
            for cid in ids:
                card=cards[cid];src=sources[card["source_id"]]
                refs.append(" | ".join([cid,src["work_id"],card["locator"],src.get("url") or ""]))
            writer.writerow(map(cell,[term["term_id"],term["term_zh"],term["term_en"],
                " / ".join(term["aliases"]),term["definition"],term["usage_boundary"],term["concept_review"],
                "\n".join(refs)," / ".join(term["unverified_aliases"])]))
            for label in [term["term_zh"],term["term_en"],*term["aliases"]]:
                key=lookup_key(label)
                rows=index.setdefault(key,{"matches":[],"requires_review":False})
                if any(x["term_id"]==term["term_id"] for x in rows["matches"]):continue
                rows["matches"].append({k:term[k] for k in ("term_id","term_zh","term_en","topic","usage_boundary")} | {"evidence_ids":ids})
                rows["requires_review"]=len(rows["matches"])>1
    (output/"lookup.json").write_text(json.dumps(index,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")


def run(case_file, proposal_file, output):
    case = read(case_file)
    files = [case_file, proposal_file]
    files.extend((case_file.parent / case[k]).resolve() for k in ("sources", "cards"))
    sources = indexed(read(files[2]), "id")
    cards = indexed(read(files[3]), "id")
    terms, pending, changes, old = collect(case, read(proposal_file), cards, sources)
    changes.extend(maintenance(r, terms, old, sources) for r in case.get("requests", []))
    evidence_ids = {v for term in terms for v in term["evidence_ids"]}
    evidence_ids.update(v for term in terms for v in term.get("alias_evidence_ids", {}).values())
    evidence = [cards[k] for k in sorted(evidence_ids)]
    status = "success" if len(terms) >= case["target"] else "partial"
    counts = {"collected": len(terms), "pending": len(pending), "changes": len(changes),
              "distinct_works": len({sources[c["source_id"]]["work_id"] for c in evidence})}
    counts["pending_requests"] = sum(c["status"]=="pending" for c in changes)
    log = {"case_id": case["case_id"], "mode": case["mode"], "status": status,
           "network": "offline", "input_sha256": {k: sha(p) for k,p in zip(("case","proposals","sources","cards"), files)},
           "counts": counts, "proposal_origin": "source-backed curator proposals", "tool": "run_cases.py"}
    payloads = {"terms": terms, "pending": pending, "changes": changes,
                "sources": list(sources.values()), "evidence": evidence, "run-log": log}
    result = {"case_id": case["case_id"], "status": status, "result": {**payloads, "counts": counts},
              "evidence": evidence, "uncertainties": [r["reason"] for r in pending]}
    output.mkdir(parents=True, exist_ok=True)
    for k, v in {**payloads, "result": result}.items():
        (output / (k + ".json")).write_text(json.dumps(v, ensure_ascii=False, indent=2) + "\n")
    (output/"summary.md").write_text(
        f"# {case['case_id']} 术语库\n\n收录 {len(terms)} 条，待补证 {len(pending)} 条。\n\n" +
        "".join(f"- {r['term_id']} {r['term_zh']} / {r['term_en']}。{r['usage_boundary']}\n" for r in terms) +
        "\n" + "".join(f"- 别名待核对：{r['term_id']} {alias}\n" for r in terms for alias in r["unverified_aliases"]) +
        "\n" + "".join(f"- 待补证：{r['topic']} ({r['reason']})\n" for r in pending))
    with (output/"summary.md").open("a",encoding="utf-8") as fh:
        fh.write("\n## 证据与维护记录\n")
        for t in terms:
            ids=list(dict.fromkeys(t["evidence_ids"]+list(t.get("alias_evidence_ids",{}).values())))
            fh.write(f"\n### {t['term_id']} {t['term_zh']}\n{t['definition']}\n")
            for key in ids:
                c=cards[key]
                fh.write(f"- {key} · {c['source_id']} · {c['locator']}：{c['quote']}\n")
        for c in changes:
            fh.write(f"\n- {c.get('request_id','自动记录')} / {c['action']} / {c['status']} {c.get('reason','')}\n")
    export_lookup(output,terms,cards,sources)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--proposals", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.input, args.proposals, args.out)
    print(json.dumps({"status": result["status"], **result["result"]["counts"]}, ensure_ascii=False))
