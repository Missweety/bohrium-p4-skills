#!/usr/bin/env python3
"""kernel.py - case contract + result emission for the library-intake skill (stdlib only).

Subcommands:
  init   read /input/case.json (alias tolerant) -> work/contract.json + work/case.raw.json
  emit   merge work artifacts + contract -> output/result.json (+ copied tables)
  check  validate an output dir against the contract

Never fabricates: a missing value stays null and is listed in limits.
"""
import argparse
import json
import os
import sys

ALIASES = {
    "case_id": ["case_id", "id", "caseId", "task_id"],
    "task": ["task", "instruction", "question", "prompt", "goal", "request"],
    "materials": ["materials", "files", "documents", "inputs", "resources", "library_dir",
                  "source_dir", "data_dir", "corpus_dir", "attachments"],
    "project": ["project", "project_name", "project_id", "课题"],
    "directory_template": ["directory_template", "layout", "folder_rules", "directory_rules"],
    "metadata": ["metadata", "metadata_csv", "manifest", "catalog", "metadata_table"],
    "output_contract": ["output_contract", "outputContract", "expected_output", "schema"],
}

# contract field name -> (source key, kind)
CONTRACT_MAP = {
    "library": ("library", "list"),
    "files": ("library", "list"),
    "file_list": ("library", "list"),
    "catalog": ("library", "list"),
    "directory_tree": ("directory_tree", "obj"),
    "directory": ("directory_tree", "obj"),
    "tree": ("directory_tree", "obj"),
    "metadata": ("metadata", "list"),
    "metadata_table": ("metadata", "list"),
    "metadata_fields": ("metadata", "list"),
    "version_relations": ("version_relations", "obj"),
    "versions": ("version_relations", "obj"),
    "version_chains": ("version_relations", "obj"),
    "operation_evidence": ("operation_evidence", "obj"),
    "operations": ("operation_evidence", "obj"),
    "operation_log": ("operation_evidence", "obj"),
    "log": ("operation_evidence", "obj"),
    "changes": ("changes", "list"),
    "failures": ("failures", "list"),
    "skipped": ("failures", "list"),
    "errors": ("failures", "list"),
    "recovery": ("recovery", "obj"),
    "rollback": ("recovery", "obj"),
    "checks": ("checks", "obj"),
    "quality_checks": ("checks", "obj"),
    "uncertainty": ("uncertainty", "list"),
    "limits": ("limits", "str"),
    "sources": ("sources", "list"),
    "status": ("status", "str"),
}


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def pick(case, key):
    for name in ALIASES.get(key, [key]):
        for k in case:
            if k.lower().replace("-", "_") == name.lower().replace("-", "_") and case[k] not in (None, "", [], {}):
                return case[k]
    return None


def find_case_file(explicit=None):
    for c in ([explicit] if explicit else []) + [
            "/input/case.json", "case.json", "/app/input/case.json", "./input/case.json"]:
        if c and os.path.exists(c):
            return c
    return None


def cmd_init(a):
    path = find_case_file(a.case)
    if not path:
        dump({"status": "blocked", "missing": "case.json not found"}, os.path.join(a.out, "contract.json"))
        print("blocked: case.json not found")
        return 1
    case = load_json(path)
    contract = pick(case, "output_contract") or {}
    if isinstance(contract, list):
        contract = {"fields": contract}
    norm = {k: pick(case, k) for k in ALIASES}
    result = {
        "case_path": os.path.abspath(path),
        "case_id": norm.get("case_id") or os.path.splitext(os.path.basename(path))[0],
        "task": norm.get("task"),
        "project": norm.get("project"),
        "directory_template": norm.get("directory_template"),
        "raw_keys": sorted(case.keys()),
        "contract_source": "case.output_contract" if contract else "skill_default",
        "contract": contract,
    }
    dump(result, os.path.join(a.out, "contract.json"))
    dump(case, os.path.join(a.out, "case.raw.json"))
    print("case_id=%s contract_fields=%s keys=%s" % (
        result["case_id"], ",".join(contract.keys()) or "default", ",".join(result["raw_keys"])))
    return 0


def cmd_emit(a):
    contract_doc = load_json(os.path.join(a.contract_dir, "contract.json")) if os.path.isdir(a.contract_dir) \
        else load_json(a.contract_dir)
    artifacts = {}
    for name in ("inventory", "metadata", "plan", "manifest", "operations", "versions", "checks",
                 "skipped", "tree", "summary"):
        p = os.path.join(a.work, name + ".json")
        if os.path.exists(p):
            artifacts[name] = load_json(p)

    lib = artifacts.get("manifest", {}).get("library") or []
    failures = artifacts.get("skipped", {}).get("skipped") or []
    checks = artifacts.get("checks", {})
    metrics = checks.get("metrics") or {}
    failed_checks = sorted(k for k, v in metrics.items() if not v)
    status = artifacts.get("summary", {}).get("status") or ("ok" if metrics and all(metrics.values()) else "partial")
    limits = artifacts.get("summary", {}).get("limits", "")
    # Contract: status=ok requires every checks.metrics entry to be true. ingest.py computes
    # status before verify_library.py runs, so reconcile here instead of claiming a clean run.
    if status in ("ok", "success") and failed_checks:
        status = "partial"
        extra = "验收检查未通过: " + ", ".join(failed_checks)
        limits = extra if limits in ("", "无已知限制") else (limits + "；" + extra)

    result = {
        "case_id": contract_doc.get("case_id"),
        "status": status,
        "library": lib,
        "directory_tree": artifacts.get("tree", {}),
        "metadata": artifacts.get("metadata", {}).get("metadata", []),
        "version_relations": artifacts.get("versions", {}).get("version_relations", {}),
        "operation_evidence": {
            "operations": artifacts.get("operations", {}).get("operations", []),
            "counts": artifacts.get("operations", {}).get("counts", {}),
            "rollback": artifacts.get("operations", {}).get("rollback"),
            "manifest_csv": "manifest.csv",
            "metadata_csv": "metadata.csv",
            "operations_jsonl": "operations.jsonl",
            "skipped_csv": "skipped.csv",
        },
        "failures": failures,
        "checks": checks,
        "recovery": artifacts.get("operations", {}).get("recovery", {}),
        "sources": artifacts.get("summary", {}).get("sources", []),
        "changes": artifacts.get("summary", {}).get("changes", []),
        "uncertainty": artifacts.get("summary", {}).get("uncertainty", []),
        "limits": limits,
    }

    os.makedirs(a.out, exist_ok=True)
    missing = []
    fields = contract_doc.get("contract") or {}
    if isinstance(fields, dict) and fields:
        for name in fields:
            key = name.lower().replace("-", "_")
            if key in result and result[key] is not None:
                continue
            mapped = CONTRACT_MAP.get(key)
            if mapped and result.get(mapped[0]) is not None:
                result[key] = result[mapped[0]]
            else:
                result[name] = None
                missing.append(name)
    dump(result, os.path.join(a.out, "result.json"))
    for name in ("manifest.csv", "metadata.csv", "operations.jsonl", "skipped.csv", "rollback.sh"):
        src = os.path.join(a.work, name)
        if os.path.exists(src):
            with open(src, encoding="utf-8") as fh:
                body = fh.read()
            with open(os.path.join(a.out, name), "w", encoding="utf-8") as fh:
                fh.write(body)
    if missing:
        print("warn: contract fields without value:", ",".join(missing))
    print("result.json written status=%s library=%d failures=%d" % (status, len(lib), len(failures)))
    return 0


def cmd_check(a):
    problems = []
    rp = os.path.join(a.out, "result.json")
    if not os.path.exists(rp):
        problems.append("result.json missing")
    else:
        res = load_json(rp)
        for k in ("case_id", "status", "limits"):
            if not res.get(k) and res.get(k) != "":
                problems.append("result.json missing %s" % k)
        if res.get("status") not in {"ok", "success", "partial", "blocked"}:
            problems.append("status must be ok/success/partial/blocked")
        for name in ("manifest.csv", "metadata.csv", "operations.jsonl", "rollback.sh"):
            if not os.path.exists(os.path.join(a.out, name)):
                problems.append("missing artifact %s" % name)
        lib = res.get("library") or []
        bad = [x.get("dest") for x in lib if not x.get("verified")]
        if bad:
            problems.append("unverified copies: %s" % bad[:5])
        metrics = (res.get("checks") or {}).get("metrics") or {}
        failed = sorted(k for k, v in metrics.items() if not v)
        if res.get("status") in {"ok", "success"} and failed:
            problems.append("status ok but checks.metrics failed: %s" % ", ".join(failed))
    print("PASS" if not problems else "FAIL")
    for p in problems:
        print(" -", p)
    return 0 if not problems else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--case")
    p.add_argument("--out", default="work")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("emit")
    p.add_argument("--contract-dir", default="work")
    p.add_argument("--work", default="work")
    p.add_argument("--out", default="/app/output")
    p.set_defaults(fn=cmd_emit)
    p = sub.add_parser("check")
    p.add_argument("--out", default="/app/output")
    p.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
