#!/usr/bin/env python3
"""Rebuild references from frozen data and audit results without loading the runner."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(output, case_name, proposal_file=None):
    for line in (ROOT / "manifest.sha256.txt").read_text().splitlines():
        expected, rel = line.split("  ", 1)
        path = (ROOT / rel).resolve()
        assert path.is_relative_to(ROOT) and sha(path.read_bytes()) == expected, rel
    case_file = ROOT / "cases" / case_name / "input.json"
    case = load(case_file)
    old = {r["term_id"]: r for r in case.get("old", [])}
    source_file = ROOT / "resources/sources.json"
    card_file = ROOT / "resources/cards.json"
    source = {r["id"]: r for r in load(source_file)}
    cards = {r["id"]: r for r in load(card_file)}
    result = load(output / "result.json")
    log = load(output / "run-log.json")
    assert result["case_id"] == log["case_id"] == case_name
    for name, path in (("case",case_file),("sources",source_file),("cards",card_file)):
        assert sha(path.read_bytes()) == log["input_sha256"][name]
    if proposal_file is None:
        proposal_file = ROOT / "records/curator-proposals.json"
    assert sha(proposal_file.read_bytes()) == log["input_sha256"]["proposals"]
    proposals = load(proposal_file)
    by_topic = {row["topic"]: row for row in proposals}
    assert len(by_topic) == len(proposals), "duplicate proposal topic"
    for name in ("terms","pending","changes","sources","evidence","run-log"):
        assert load(output / (name+".json")) == result["result"][name], name
    assert (output / "summary.md").stat().st_size > 40
    selected = {r["id"]: r for r in result["evidence"]}
    used_ids, term_ids, topics, works = set(), set(), set(), set()
    for term in result["result"]["terms"]:
        assert term["term_id"] not in term_ids and term["topic"] not in topics
        assert term["topic"] in case["topics"]
        proposal = by_topic.get(term["topic"])
        assert proposal is not None, f'{term["topic"]}: absent from reviewed proposals'
        for field in ("term_zh", "term_en", "definition", "usage_boundary", "concept_review",
                      "alias_evidence_ids", "evidence_ids"):
            assert term.get(field) == proposal.get(field), f'{term["topic"]}: {field} differs from reviewed proposal'
        proposed = proposal.get("aliases", [])
        bound = proposal.get("alias_evidence_ids", {})
        assert isinstance(proposed, list) and all(isinstance(a,str) and a.strip()==a and a for a in proposed)
        assert len(set(proposed)) == len(proposed)
        assert term["aliases"] == [a for a in proposed if a in bound]
        assert term["unverified_aliases"] == [a for a in proposed if a not in bound]
        prior = next((row for row in old.values() if row["topic"] == term["topic"]), None)
        expected_id = prior["term_id"] if prior else "QML-N-" + sha(term["topic"].encode())[:10]
        assert term["term_id"] == expected_id, f'{term["topic"]}: term_id differs from expected ID'
        term_ids.add(term["term_id"]); topics.add(term["topic"])
        assert term["usage_boundary"].strip() and term["definition"].strip() and term["concept_review"].strip()
        assert term["review_status"] != "externally_verified"
        languages = set()
        for eid in term["evidence_ids"]:
            card = selected[eid]
            assert card == cards[eid] and sha(card["quote"].encode()) == card["sha256"]
            doc = source[card["source_id"]]
            assert doc["state"] == "read" and doc["work_id"] and card["locator"]
            works.add(doc["work_id"]); used_ids.add(eid)
            lang = doc["language"]; languages.add(lang)
            hit = term["term_" + lang]
            if lang == "en":
                assert re.search(r"(?<![\w-])"+re.escape(hit)+r"(?![\w-])",card["quote"],re.I)
            else:
                assert hit in card["quote"]
        assert languages == {"en", "zh"}
        for alias,eid in term.get("alias_evidence_ids", {}).items():
            assert cards[eid] == selected[eid] and alias in cards[eid]["quote"] and alias in term["aliases"]
            assert sha(cards[eid]["quote"].encode()) == cards[eid]["sha256"]
            works.add(source[cards[eid]["source_id"]]["work_id"]); used_ids.add(eid)
    assert len(selected)==len(result["evidence"]) and result["evidence"]==result["result"]["evidence"]
    assert result["result"]["sources"]==list(source.values())
    assert result["result"]["counts"]==log["counts"]
    for k in ("changes","pending"):assert log["counts"][k]==len(result["result"][k])
    assert log["counts"]["pending_requests"]==sum(c["status"]=="pending" for c in result["result"]["changes"])
    assert used_ids == set(selected)
    assert log["counts"]["collected"] == len(term_ids)
    assert log["counts"]["distinct_works"] == len(works)
    assert result["status"] == ("success" if len(term_ids) >= case["target"] else "partial")
    if case_name in {"C01","C03"}:
        assert {"QML-01","QML-02","QML-03","QML-04","QML-05","QML-06"} <= term_ids
        assert any(x.get("previous", {}).get("term_id")=="QML-08" for x in result["result"]["pending"])
        assert "QML-07" not in term_ids and "QML-08" not in term_ids
    if case_name == "C03":
        updates = {x["request_id"]:x for x in result["result"]["changes"] if "request_id" in x}
        assert len(updates)==sum("request_id" in x for x in result["result"]["changes"])
        for req in case["requests"]:assert updates[req["id"]]["action"]==req["action"]
        target=next(t for t in result["result"]["terms"] if t["term_id"]=="QML-03")
        assert target["alias_evidence_ids"][old["QML-07"]["term_zh"]] in updates["M2"]["evidence_ids"]
        assert set(updates) == {x["id"] for x in case["requests"]}
        assert all(updates[k]["status"] == "applied" for k in ("M1","M2","M3","M4","M5"))
        assert updates["M2"]["before"] == old["QML-07"] and updates["M2"]["after"]["term_id"] == "QML-03"
        assert updates["M3"]["after"]["canonical_work"] == source["Z02"]["work_id"] == source["Z03"]["work_id"]
        assert updates["M5"]["after"]["term_id"] in term_ids - old.keys()
        assert updates["M6"]["status"] == "pending" and updates["M6"]["sources"] == {"X01":"missing"}
    return {"case_id":case_name,"verified_terms":len(term_ids),"evidence_ids":len(used_ids),"works":len(works)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--case", choices=("C01","C02","C03"), required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--proposals", type=Path, help="Proposal file used for this run")
    args = p.parse_args()
    print(json.dumps(check(args.out, args.case, args.proposals), ensure_ascii=False))
