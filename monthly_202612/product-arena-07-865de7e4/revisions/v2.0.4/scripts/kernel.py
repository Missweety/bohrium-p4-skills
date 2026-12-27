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

TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".tex", ".bib", ".yaml", ".yml", ".rst", ".html", ".xml",
            ".cls", ".sty", ".bst", ".cfg", ".def", ".clo", ".ltx"}
CONTRACT_META_KEYS = {"fields", "required", "type", "description", "schema", "properties", "title"}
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
                    "readable": not text.startswith("["),
                    "sha1": __import__("hashlib").sha1(open(p, "rb").read()).hexdigest(),
                })
                corpus.append("===== FILE: %s =====\n%s" % (p, text))
    dump({"files": items, "total_chars": sum(i["chars"] for i in items),
          "unreadable": [i["path"] for i in items if not i["readable"]]},
         os.path.join(a.out, "evidence.json"))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "corpus.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(corpus))
    for i in items:
        print("%-8s %8d  %s" % ("ok" if i["readable"] else "UNREAD", i["chars"], i["path"]))
    return 0


def cmd_verify(a):
    corpus = open(os.path.join(a.evidence_dir, "corpus.txt"), encoding="utf-8").read()
    ev = load_json(os.path.join(a.evidence_dir, "evidence.json"))
    draft = open(a.text, encoding="utf-8").read()
    numbers = []
    for m in NUM_RE.finditer(draft):
        tok = m.group(0).strip()
        if len(tok) < 2 and not tok.isdigit():
            continue
        numbers.append(tok)
    unsupported = [n for n in dict.fromkeys(numbers) if n not in corpus]
    cites = []
    for m in CITE_RE.finditer(draft):
        tok = m.group(0)
        if tok.startswith("\\cite"):
            inner = re.search(r"\{([^}]*)\}", tok)
            cites += [k.strip() for k in inner.group(1).split(",") if k.strip()]
        elif tok.startswith("["):
            cites += [k.strip() for k in re.split(r"[,\s]+", tok.strip("[]")) if k.strip()]
        else:
            cites.append(tok)
    cites = list(dict.fromkeys(cites))
    missing_cites = [c for c in cites if c not in corpus]
    report = {
        "draft": os.path.abspath(a.text),
        "numbers_total": len(numbers),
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


def _contract_names(contract):
    """契约 -> 字段名列表。支持 list、{fields:[...]}、{required:[...]}、{name:type}。

    旧实现把 {"fields":[...]} 当成 dict 直接遍历键名，结果只写出一个名为 "fields" 的键，
    真正的契约字段全丢；这里统一归一化。
    """
    if isinstance(contract, list):
        return [str(x) for x in contract if isinstance(x, str)]
    if isinstance(contract, dict):
        for key in ("fields", "required"):
            val = contract.get(key)
            if isinstance(val, list):
                return [str(x) for x in val if isinstance(x, str)]
        return [str(k) for k in contract if k not in CONTRACT_META_KEYS]
    return []


def cmd_emit(a):
    contract = load_json(os.path.join(a.contract_dir, "contract.json")) if os.path.isdir(a.contract_dir) \
        else load_json(a.contract_dir)
    draft = load_json(a.draft)
    names = _contract_names(contract.get("contract") or {})
    df = draft.get("fields") if isinstance(draft.get("fields"), dict) else {}
    result = {"case_id": contract.get("case_id"), "status": draft.get("status", "partial")}
    for name in names:
        value = df.get(name, draft.get(name))
        if value is not None:
            result[name] = value
    result.setdefault("uncertainty", draft.get("uncertainty", []))
    result.setdefault("sources", draft.get("sources", []))
    result.setdefault("changes", draft.get("changes", []))
    result.setdefault("source_map", draft.get("source_map", []))
    result["limits"] = df.get("limits") or draft.get("limits") or ""
    os.makedirs(a.out, exist_ok=True)
    dump(result, os.path.join(a.out, "result.json"))
    for name, body in (draft.get("artifacts") or {}).items():
        p = os.path.join(a.out, name)
        os.makedirs(os.path.dirname(p) or a.out, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body)
    missing = [k for k in names if result.get(k) is None]
    print("result.json written; missing_contract_fields=%s" % (missing or "none"))
    return 0 if not missing else 1


PLACEHOLDER = re.compile(r"^(?:<[^>]*>|TODO|TBD|\?\?+)\s*$", re.I)


def _blank(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip() or bool(PLACEHOLDER.match(v.strip()))
    if isinstance(v, (list, dict)):
        return not v
    return False


def cmd_check(a):
    """Gate the whole deliverable: contract fields, artifacts, evidence, build honesty."""
    problems, notes = [], []
    rp = os.path.join(a.out, "result.json")
    contract = {}
    if a.contract and os.path.exists(a.contract):
        contract = load_json(a.contract)
    if not os.path.exists(rp):
        problems.append("result.json missing")
        print("FAIL")
        for p in problems:
            print(" -", p)
        return 1
    res = load_json(rp)

    # 1) identity + status enum
    if _blank(res.get("case_id")):
        problems.append("result.json missing case_id")
    elif contract.get("case_id") and res.get("case_id") != contract["case_id"]:
        problems.append("case_id mismatch: output=%r contract=%r"
                        % (res.get("case_id"), contract["case_id"]))
    allowed = {"ok", "success", "partial", "blocked", "refused"}
    if res.get("status") not in allowed:
        problems.append("status must be one of ok/success/partial/blocked/refused")
    status = res.get("status")

    # 2) every contract field must be present and non-empty
    #    uncertainty/changes 允许空数组（"无未确认项/无改动"本身是有效结论），其余仍需有值
    for name in _contract_names(contract.get("contract") or {}):
        val = res.get(name)
        empty_ok = isinstance(val, list) and name in ("uncertainty", "changes")
        if _blank(val) and not empty_ok:
            problems.append("contract field empty/missing: %s" % name)

    # 3) core evidence structures
    for name in ("source_map", "changes", "uncertainty"):
        val = res.get(name)
        if name not in res:
            problems.append("result.json missing %s" % name)
            continue
        if not isinstance(val, list):
            problems.append("%s must be a list" % name)
            continue
        if name == "uncertainty":
            continue
        for i, entry in enumerate(val):
            if not isinstance(entry, dict):
                problems.append("%s[%d] must be an object" % (name, i))
                continue
            need = ("claim", "value", "source_path", "locator") if name == "source_map" \
                else ("target", "type", "before", "after", "reason")
            for k in need:
                if k not in entry:
                    problems.append("%s[%d] missing key %s" % (name, i, k))

    # 4) main artifact must exist on disk
    art = res.get("artifact_path")
    if _blank(art):
        problems.append("artifact_path missing")
    elif not os.path.exists(os.path.join(a.out, art)):
        problems.append("artifact_path does not exist under output: %s" % art)

    # 5) compile honesty: ok <=> compiled PDF, partial must state limits
    cr = res.get("compile_record") or {}
    if cr:
        if cr.get("compiled") is True:
            pdf = cr.get("pdf")
            if not pdf or not os.path.exists(os.path.join(a.out, str(pdf))):
                problems.append("compile_record.compiled=true but pdf missing on disk: %r" % pdf)
            if int(cr.get("passes") or 0) < 1:
                problems.append("compile_record.compiled=true but passes<1")
            if int(cr.get("errors_unresolved") or 0) > 0:
                problems.append("compile_record.compiled=true but errors_unresolved>0")
        if status in {"ok", "success"} and cr.get("compiled") is not True:
            problems.append("status=%s but compile_record.compiled is not true" % status)
        if cr.get("compiled") is not True and status in {"ok", "success"}:
            problems.append("status=ok requires a real compiled PDF")
    elif status in {"ok", "success"}:
        problems.append("status=ok without compile_record")
    if status in {"partial", "blocked"} and _blank(res.get("limits")):
        problems.append("status=%s requires non-empty limits" % status)

    if not problems:
        notes.append("status=%s artifact=%s compiled=%s"
                     % (status, art, cr.get("compiled")))
    print("PASS" if not problems else "FAIL")
    for p in problems:
        print(" -", p)
    for n in notes:
        print(" =", n)
    return 0 if not problems else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("--case"); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_init)
    p = sub.add_parser("index"); p.add_argument("--materials", nargs="+", required=True); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_index)
    p = sub.add_parser("verify"); p.add_argument("--text", required=True); p.add_argument("--evidence-dir", default="work"); p.add_argument("--out", default="work"); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("emit"); p.add_argument("--draft", required=True); p.add_argument("--contract-dir", default="work"); p.add_argument("--out", default="/app/output"); p.set_defaults(fn=cmd_emit)
    p = sub.add_parser("check"); p.add_argument("--out", default="/app/output")
    p.add_argument("--contract", default="work/contract.json"); p.set_defaults(fn=cmd_check)

    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
