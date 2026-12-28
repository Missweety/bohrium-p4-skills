#!/usr/bin/env python3
"""确定性漏检归因（六级）与补检边际收益探针。

真实调用 scripts/coverage_audit.py：
- 有 queries 且参考条目未给 miss_category 时，按优先级自动归因：
  time_window → source_not_indexed → identifier_anomaly → query_term_gap → field_scope → residual；
- 显式 miss_category 保持 reference_set 来源，不被覆盖；
- 无 queries 时保持 unlabeled，不凭空归因；
- 补检记录给出 marginal_gain 与 stop_signal。
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
ENTRY = ROOT / "scripts" / "coverage_audit.py"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


def run_case(tmp, name, case_obj, supplements_text=None):
    d = tmp / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "case.json").write_text(json.dumps(case_obj, ensure_ascii=False), encoding="utf-8")
    out = d / "out"
    args = [sys.executable, str(ENTRY), "--input", str(d), "--case", str(d / "case.json"),
            "--out", str(out)]
    if supplements_text is not None:
        sp = d / "supplements.csv"
        sp.write_text(supplements_text, encoding="utf-8")
        args += ["--supplements", str(sp)]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=90)
    audit = None
    p = out / "audit.json"
    if p.exists():
        audit = json.loads(p.read_text(encoding="utf-8"))
    return proc, audit


with tempfile.TemporaryDirectory(prefix="miss_attr_") as td:
    tmp = Path(td)

    refs = [
        {"ref_id": "R1", "doi": "", "title": "Early Cardiac Biomarkers", "authors": "Smith J", "year": 2015},
        {"ref_id": "R2", "doi": "", "title": "Biomarker Cohort Study", "authors": "Lee K", "year": 2020,
         "pmid": "12345678"},
        {"ref_id": "R3", "doi": "not-a-valid-doi", "title": "Alpha Trial of X", "authors": "Doe A", "year": 2020},
        {"ref_id": "R4", "doi": "", "title": "Quantum Entanglement Topological Materials", "authors": "Wang H",
         "year": 2020},
        {"ref_id": "R5", "doi": "10.1000/r5", "title": "Beta Biomaterials Scaffold", "authors": "Kim S",
         "year": 2020},
        {"ref_id": "R6", "doi": "", "title": "Alpha Trial Cardiovascular", "authors": "Doe A", "year": 2020,
         "miss_category": "time_window"},
    ]
    hits = [
        {"record_id": "H1", "doi": "10.1000/unrelated", "title": "Unrelated Paper", "authors": "Nobody",
         "year": 2020, "query_id": "Q1", "source": "crossref"},
    ]
    queries = [
        {"query_id": "Q1", "query_string": "title: alpha trial cardiovascular", "source": "crossref",
         "fields": "title", "from_year": 2019, "to_year": 2021},
        {"query_id": "Q2", "query_string": "title: beta biomaterials scaffold", "source": "crossref",
         "fields": "title", "from_year": 2019, "to_year": 2021},
    ]
    case_a = {"case_id": "attr-A", "reference_set": refs, "hits": hits, "queries": queries}
    proc, audit = run_case(tmp, "caseA", case_a)
    check("归因案例退出码 0", proc.returncode == 0, (proc.stderr or "")[-200:])
    by_ref = {m["ref_id"]: m for m in (audit or {}).get("matches", [])}
    check("R1 归因 time_window", by_ref.get("R1", {}).get("miss_category") == "time_window",
          by_ref.get("R1", {}).get("miss_category"))
    check("R2 归因 source_not_indexed",
          by_ref.get("R2", {}).get("miss_category") == "source_not_indexed",
          by_ref.get("R2", {}).get("miss_category"))
    check("R3 归因 identifier_anomaly",
          by_ref.get("R3", {}).get("miss_category") == "identifier_anomaly",
          by_ref.get("R3", {}).get("miss_category"))
    check("R4 归因 query_term_gap",
          by_ref.get("R4", {}).get("miss_category") == "query_term_gap",
          by_ref.get("R4", {}).get("miss_category"))
    check("R5 归因 field_scope",
          by_ref.get("R5", {}).get("miss_category") == "field_scope",
          by_ref.get("R5", {}).get("miss_category"))
    check("显式 miss_category 保持 reference_set 来源",
          by_ref.get("R6", {}).get("category_source") == "reference_set"
          and by_ref.get("R6", {}).get("miss_category") == "time_window",
          by_ref.get("R6", {}).get("category_source"))
    check("自动归因标记 category_source=auto_attribution",
          by_ref.get("R1", {}).get("category_source") == "auto_attribution")
    check("自动归因带 evidence",
          by_ref.get("R4", {}).get("attribution_evidence", {}).get("missing_terms")
          and "term_cover" in by_ref.get("R4", {}).get("attribution_evidence", {}),
          by_ref.get("R4", {}).get("attribution_evidence"))

    # residual: unrestricted query, covered terms, valid identifiers
    refs_b = [{"ref_id": "B1", "doi": "", "title": "Alpha Trial Cardiovascular", "authors": "Doe A", "year": 2020}]
    queries_b = [{"query_id": "Q1", "query_string": "alpha trial cardiovascular", "source": "crossref",
                  "from_year": 2019, "to_year": 2021}]
    case_b = {"case_id": "attr-B", "reference_set": refs_b, "hits": hits, "queries": queries_b}
    proc_b, audit_b = run_case(tmp, "caseB", case_b)
    mb = {m["ref_id"]: m for m in (audit_b or {}).get("matches", [])}
    check("无字段限制且词覆盖足够 → residual",
          mb.get("B1", {}).get("miss_category") == "residual", mb.get("B1", {}).get("miss_category"))

    # no queries → unlabeled (no invented cause)
    case_c = {"case_id": "attr-C", "reference_set": refs_b, "hits": hits}
    proc_c, audit_c = run_case(tmp, "caseC", case_c)
    mc = {m["ref_id"]: m for m in (audit_c or {}).get("matches", [])}
    check("无 queries 时保持 unlabeled",
          mc.get("B1", {}).get("miss_category") == "unlabeled" and mc.get("B1", {}).get("category_source") == "unlabeled",
          mc.get("B1", {}).get("miss_category"))

    # marginal gain & stop signal: 2 misses, recovered 1 → 0.5 continue; recovered 0 → stop
    refs_d = [
        {"ref_id": "D1", "doi": "", "title": "Alpha Trial Cardiovascular", "authors": "Doe A", "year": 2020},
        {"ref_id": "D2", "doi": "", "title": "Beta Biomaterials Scaffold", "authors": "Kim S", "year": 2020},
    ]
    case_d = {"case_id": "attr-D", "reference_set": refs_d, "hits": hits, "queries": queries}
    sup1 = "miss_category,proposed_query,executed,new_hits,yield,stop_reason,recovers_ref_ids\n" \
           "query_term_gap,alpha trial,true,D1,1,,\"D1\"\n"
    proc_d, audit_d = run_case(tmp, "caseD1", case_d, supplements_text=sup1)
    s1 = (audit_d or {}).get("supplemental_search", {})
    check("marginal_gain=0.5 且 continue_or_pivot",
          s1.get("marginal_gain") == 0.5 and s1.get("stop_signal") == "continue_or_pivot", s1.get("marginal_gain"))
    sup2 = "miss_category,proposed_query,executed,new_hits,yield,stop_reason,recovers_ref_ids\n" \
           "query_term_gap,alpha trial,true,,0,no gain,\n"
    proc_e, audit_e = run_case(tmp, "caseD2", case_d, supplements_text=sup2)
    s2 = (audit_e or {}).get("supplemental_search", {})
    check("回收 0 → marginal_gain=0 且 stop",
          s2.get("marginal_gain") == 0.0 and s2.get("stop_signal") == "stop", s2.get("marginal_gain"))

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
