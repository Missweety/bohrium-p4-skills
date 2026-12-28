#!/usr/bin/env python3
"""kernel.py - evidence-first execution kernel shared by all Bohrium skills.

Subcommands (all stdlib only, no network):
  init     read /input/case.json (alias tolerant), emit work/contract.json + work/case.json
  index    walk material dir, extract text with locators, emit work/evidence.json
  verify   check a draft against the evidence index (numbers, units, citations, claims)
  emit     merge draft fields + contract into result.json, write md artifacts, run selfcheck
  check    validate an existing output dir against its contract

Design rule: never fabricate. Missing data is reported as missing, never filled in.
"""
import argparse
import delivery
from pathlib import Path
import csv
import json
import os
import re
import sys
import zipfile

ALIASES = {
    "source_text": ["source_text", "text", "input_text", "manuscript", "content", "document", "paper_text"],
    "case_id": ["case_id", "id", "caseId", "task_id"],
    "task": ["task", "instruction", "question", "prompt", "request"],
    "materials": ["materials", "files", "attachments", "inputs", "resources", "documents"],
    "output_contract": ["output_contract", "outputContract", "expected_output", "schema"],
    "audience": ["audience", "readers", "target_audience"],
    "language": ["target_language", "language", "lang"],
    "genre": ["genre", "document_type", "doc_type", "style", "register"],
}

TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".tex", ".bib", ".yaml", ".yml", ".rst", ".html", ".xml"}
# Only these extract() sentinels mean "could not read"; a document that merely starts with
# "[" (JSON arrays, markdown like "[Draft] ...") is still readable text.
UNREADABLE_PREFIXES = ("[pdf text layer unavailable", "[xlsx unreadable", "[image asset",
                       "[unsupported type")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d+(?:[.,]\d+)*(?:\s?[%‰])?")
CITE_RE = re.compile(r"(\[[0-9,\s\-–]+\]|\\cite\{[^}]+\}|\([A-Z][A-Za-z\-]+(?:\s(?:et al\.|and\s[A-Z][A-Za-z\-]+))?,?\s?(?:19|20)\d{2}[a-z]?\))")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def pick(case, key):
    for name in ALIASES.get(key, [key]):
        if name in case and case[name] not in (None, "", [], {}):
            return case[name]
    return None


def find_case_file(explicit=None):
    cands = [explicit] if explicit else []
    cands += ["/input/case.json", "case.json", "/app/input/case.json", "./input/case.json"]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


# ---------------------------------------------------------------- extraction
def strip_xml(raw):
    raw = re.sub(r"<w:p[ >]", "\n<w:p ", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    return re.sub(r"\n{3,}", "\n\n", raw)


def read_docx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.startswith("word/") and n.endswith(".xml")]
        for n in sorted(names):
            if "document" in n:
                out.append(strip_xml(z.read(n).decode("utf-8", "replace")))
    return "\n".join(out)


def read_xlsx(path):
    try:
        with zipfile.ZipFile(path) as z:
            shared = []
            if "xl/sharedStrings.xml" in z.namelist():
                s = z.read("xl/sharedStrings.xml").decode("utf-8", "replace")
                shared = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"<si>(.*?)</si>", s, re.S)]
            rows = []
            for n in sorted(x for x in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", x)):
                x = z.read(n).decode("utf-8", "replace")
                for r in re.findall(r"<row[^>]*>(.*?)</row>", x, re.S):
                    cells = []
                    for c in re.findall(r"<c([^>]*)>(.*?)</c>", r, re.S):
                        attrs, body = c
                        v = re.search(r"<v>(.*?)</v>", body, re.S)
                        t = re.search(r't="([^"]+)"', attrs)
                        if v is None:
                            cells.append("")
                        elif t and t.group(1) == "s":
                            idx = int(v.group(1))
                            cells.append(shared[idx] if idx < len(shared) else "")
                        else:
                            cells.append(v.group(1))
                    rows.append("\t".join(cells))
            return "\n".join(rows)
    except Exception as exc:  # noqa: BLE001
        return "[xlsx unreadable: %s]" % exc


def read_pdf(path):
    try:
        import subprocess
        r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    except Exception:  # noqa: BLE001
        return "[pdf text layer unavailable: install pdftotext or pypdf; do not guess page content]"


def extract(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return read_docx(path)
    if ext in {".xlsx", ".xlsm"}:
        return read_xlsx(path)
    if ext == ".pdf":
        return read_pdf(path)
    if ext in TEXT_EXT:
        return open(path, encoding="utf-8", errors="replace").read()
    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg"}:
        return "[image asset: inspect visually; record尺寸/内容 in evidence notes]"
    return "[unsupported type %s]" % ext


def is_unreadable(text):
    return text.startswith(UNREADABLE_PREFIXES)


def locate(snippet, corpus, source):
    """Return a human-checkable locator: line number(s) + char offset."""
    idx = corpus.find(snippet[:80])
    if idx < 0:
        return None
    line = corpus.count("\n", 0, idx) + 1
    return {"source": source, "line": line, "offset": idx}


# ---------------------------------------------------------------- commands
def cmd_init(a):
    case_path = find_case_file(a.case)
    if not case_path:
        dump({"status": "blocked", "missing": "case.json not found"}, os.path.join(a.out, "contract.json"))
        print("blocked: case.json not found")
        return 1
    case = load_json(case_path)
    norm = {k: pick(case, k) for k in ALIASES}
    contract = norm.get("output_contract") or {}
    if isinstance(contract, list):
        contract = {"fields": contract}
    result = {
        "case_path": os.path.abspath(case_path),
        "case_id": norm.get("case_id") or os.path.splitext(os.path.basename(case_path))[0],
        "task": norm.get("task"),
        "language": norm.get("language"),
        "genre": norm.get("genre"),
        "audience": norm.get("audience"),
        "raw_keys": sorted(case.keys()),
        "contract_source": "case.output_contract" if norm.get("output_contract") else "skill_default",
        "contract": contract,
    }
    dump(result, os.path.join(a.out, "contract.json"))
    dump(case, os.path.join(a.out, "case.raw.json"))
    if not contract:
        print("warn: case.json has no output_contract; using skill default contract")
    print("case_id=%s keys=%s" % (result["case_id"], ",".join(result["raw_keys"])))
    return 0


def cmd_index(a):
    roots = [p for p in a.materials if os.path.exists(p)]
    missing_roots = [p for p in a.materials if not os.path.exists(p)]
    items, corpus = [], []
    for root in roots:
        walk = [(root, [], [os.path.basename(root)])] if os.path.isfile(root) else os.walk(root)
        for dirpath, _, names in walk:
            for n in sorted(names):
                p = dirpath if dirpath == root and not os.path.isdir(root) else os.path.join(dirpath, n)
                if not os.path.isfile(p) or n.startswith("."):
                    continue
                text = extract(p)
                items.append({
                    "path": p,
                    "bytes": os.path.getsize(p),
                    "chars": len(text),
                    "readable": not is_unreadable(text),
                    "sha1": __import__("hashlib").sha1(open(p, "rb").read()).hexdigest(),
                })
                corpus.append("===== FILE: %s =====\n%s" % (p, text))
    unreadable = [i["path"] for i in items if not i["readable"]]
    status = "blocked" if not items or len(unreadable) == len(items) else ("partial" if unreadable or missing_roots else "ok")
    report = {"files": items, "total_chars": sum(i["chars"] for i in items),
              "unreadable": unreadable, "status": status}
    if missing_roots:
        report["missing_paths"] = missing_roots
    if not items:
        report["missing"] = "no material files found"
    elif len(unreadable) == len(items):
        report["missing"] = "all material files are unreadable"
    dump(report, os.path.join(a.out, "evidence.json"))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "corpus.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(corpus))
    for i in items:
        print("%-8s %8d  %s" % ("ok" if i["readable"] else "UNREAD", i["chars"], i["path"]))
    if status == "blocked":
        print("blocked:", report["missing"])
        return 1
    return 0


def cmd_verify(a):
    corpus = open(os.path.join(a.evidence_dir, "corpus.txt"), encoding="utf-8").read()
    ev = load_json(os.path.join(a.evidence_dir, "evidence.json"))
    draft = open(a.text, encoding="utf-8").read()
    from quantity import verify_numbers
    numbers, unsupported, checks = verify_numbers(draft, corpus)
    cites = list(dict.fromkeys(CITE_RE.findall(draft)))
    missing_cites = [c for c in cites if c.strip("[]") not in corpus and c.strip("\\cite{}") not in corpus]
    report = {
        "draft": os.path.abspath(a.text), "answer_digest": delivery.digest(delivery.plain(draft)), "corpus_digest": delivery.digest(corpus),
        "numbers_total": len(numbers), "quantity_checks": checks,
        "numbers_unique": len(set(numbers)),
        "unsupported_numbers": unsupported[:200],
        "citations_unique": len(cites),
        "citations_not_in_sources": missing_cites[:200],
        "unreadable_sources": ev.get("unreadable", []),
        "verdict": "pass" if not unsupported and not missing_cites else "review",
    }
    dump(report, os.path.join(a.out, "claims.json"))
    print("verdict=%s unsupported_numbers=%d citations_not_in_sources=%d"
          % (report["verdict"], len(unsupported), len(missing_cites)))
    for n in unsupported[:20]:
        print("  ? number not in sources:", n)
    return 0


def required_names(fields):
    if isinstance(fields, dict):
        for key in ("required", "fields"):
            if isinstance(fields.get(key), list):
                fields = fields[key]
                break
        else:
            return list(fields)
    names = [f.get("name") or f.get("key") if isinstance(f, dict) else f for f in fields]
    return [n for n in names if isinstance(n, str) and n]


def cmd_emit(a):
    contract = load_json(os.path.join(a.contract_dir, "contract.json")) if os.path.isdir(a.contract_dir) \
        else load_json(a.contract_dir)
    draft = load_json(a.draft)
    fields = contract.get("contract") or {}
    result = {"case_id": contract.get("case_id"), "status": draft.get("status", "partial")}
    names = required_names(fields)
    for name in names:
        result[name] = draft.get("fields", {}).get(name, draft.get(name, result.get(name)))
    result.setdefault("uncertainty", draft.get("uncertainty", []))
    result.setdefault("sources", draft.get("sources", []))
    result.setdefault("changes", draft.get("changes", []))
    result["limits"] = draft.get("limits", result.get("limits") or "")
    work_dir = a.work_dir or (a.contract_dir if os.path.isdir(a.contract_dir) else os.path.dirname(os.path.abspath(a.contract_dir)))
    missing = [name for name in names if result.get(name) is None]
    if missing and result["status"] in ("success", "ok"):
        result["status"] = "partial"
    full=result["status"] in {"ok","success"}
    for key in ("answer","evidence"):
        result.setdefault(key,draft.get("fields",{}).get(key,draft.get(key)))
    gate_failed = False
    self_check = {}
    for filename, key in (("quote_check.json", "quote_check"), ("claims.json", "quantity_check")):
        path = os.path.join(work_dir, filename)
        if not os.path.exists(path):
            self_check[key] = "not_run"
            continue
        report = delivery.read(path)
        if not isinstance(report,dict):report={"verdict":"invalid"}
        verdict = report.get("verdict")
        self_check[key] = verdict
        result[key] = report
        if verdict not in (None, "pass"):
            gate_failed = True
            result["status"] = "partial"
            note = "%s verdict=%s" % (key, verdict)
            result["limits"] = (str(result.get("limits") or "").strip() + " | " + note).strip(" |")
    if full:
        body=(draft.get("artifacts") or {}).get("answer.md",result.get("answer"))
        corpus_path=Path(work_dir)/"corpus.txt"
        corpus=corpus_path.read_text(encoding="utf8") if corpus_path.is_file() else None
        log=delivery.read(Path(work_dir)/"search_log.json")
        errors=delivery.issues(result,body,log,corpus)
        if corpus is None:errors.append("corpus_missing")
        if errors:
            gate_failed=True
            result["status"]="partial"
            result["limits"]=" | ".join(filter(None,[result["limits"]]+errors))
            self_check["delivery_issues"]=errors
    result["self_check"] = self_check
    os.makedirs(a.out, exist_ok=True)
    dump(result, os.path.join(a.out, "result.json"))
    for name, body in (draft.get("artifacts") or {}).items():
        p = os.path.join(a.out, name)
        os.makedirs(os.path.dirname(p) or a.out, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body)
    answer_path = os.path.join(a.out, "answer.md")
    if "answer.md" not in (draft.get("artifacts") or {}) and isinstance(result.get("answer"), str) and result["answer"].strip():
        with open(answer_path, "w", encoding="utf-8") as fh:
            fh.write(result["answer"])
    for name in ("quote_check.json", "claims.json", "search_log.json", "labels.json"):
        src = os.path.join(work_dir, name)
        if os.path.exists(src):
            with open(src, "rb") as fh:
                body = fh.read()
            with open(os.path.join(a.out, name), "wb") as fh:
                fh.write(body)
    for name in ("files.csv", "versions.json", "summary.json"):
        src = os.path.join(work_dir, "kb", name)
        if os.path.exists(src):
            with open(src, "rb") as fh:
                body = fh.read()
            with open(os.path.join(a.out, name), "wb") as fh:
                fh.write(body)
    print("result.json written; missing_contract_fields=%s" % (missing or "none"))
    return 1 if missing or gate_failed else 0


def cmd_check(a):
    problems = []
    rp = os.path.join(a.out, "result.json")
    if not os.path.exists(rp):
        problems.append("result.json missing")
    else:
        res = load_json(rp)
        cp = getattr(a, "contract_dir", None)
        if cp:
            if os.path.isdir(cp):
                cp = os.path.join(cp, "contract.json")
            names = required_names(load_json(cp).get("contract") or {})
        else:
            names = [name for name in res if res.get(name) is None and name not in {"sources", "limits", "uncertainty", "changes"}]
        for name in names:
            if res.get(name) is None:
                problems.append("missing contract field: %s" % name)
        for k in ("case_id", "status"):
            if not res.get(k):
                problems.append("result.json missing %s" % k)
        if res.get("status") not in {"ok", "success", "partial", "blocked", "refused"}:
            problems.append("status must be one of ok/success/partial/blocked/refused")
        for key in ("quote_check", "quantity_check"):
            report = res.get(key)
            if isinstance(report, dict) and report.get("verdict") not in (None, "pass") and res.get("status") in {"ok", "success"}:
                problems.append("%s failed but status=%s" % (key, res.get("status")))
        if res.get("status") in {"ok","success"}:
            out=Path(a.out)
            for filename,key in (("quote_check.json","quote_check"),("claims.json","quantity_check")):
                if delivery.read(out/filename)!=res.get(key):problems.append(filename+" differs from result")
            text=(out/"answer.md").read_text(encoding="utf8") if (out/"answer.md").is_file() else ""
            problems.extend(delivery.issues(res,text,delivery.read(out/"search_log.json")))
        for filename in ("answer.md", "quote_check.json", "claims.json"):
            if not os.path.exists(os.path.join(a.out, filename)):
                problems.append("required deliverable missing: %s" % filename)
    print("PASS" if not problems else "FAIL")
    for p in problems:
        print(" -", p)
    return 0 if not problems else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("--case"); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_init)
    p = sub.add_parser("index"); p.add_argument("--materials", nargs="+", required=True); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_index)
    p = sub.add_parser("verify"); p.add_argument("--text", required=True); p.add_argument("--evidence-dir", default="work"); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("emit"); p.add_argument("--draft", required=True); p.add_argument("--contract-dir", default="work"); p.add_argument("--work-dir", default=""); p.add_argument("--out", default="/app/output"); p.set_defaults(fn=cmd_emit)
    p = sub.add_parser("check"); p.add_argument("--contract-dir"); p.add_argument("--out", default="/app/output"); p.set_defaults(fn=cmd_check)

    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
