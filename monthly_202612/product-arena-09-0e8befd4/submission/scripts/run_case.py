#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-command entry point: /input -> /app/output/result.json.

Pipeline
  1. discover materials under --input (case.json / task.md are read as metadata,
     every other file is a candidate source);
  2. acquire plain text (txt/md/tex/docx directly; pdf via poppler pdftotext,
     falling back to a pure standard-library reader when poppler is missing);
  3. extract assertion-level nanopublications (extract_nanopubs.py);
  4. machine-review them (auto_verified when validation reports zero errors) and
     validate again (validate_nanopubs.py);
  5. enrich result.json with limits, output-contract coverage and artifact list.

Guarantees
  * exit code 0 in every situation, including empty input (status=failed);
  * one JSON line on stdout, full detail in <out>/result.json;
  * no network, no third-party packages, no writes outside --out/--work.

Usage
  python3 run_case.py --input /input --out /app/output --work /app/work
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import zipfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import extract_nanopubs as ex  # noqa: E402

TEXT_EXTS = (".txt", ".md", ".tex", ".html", ".htm", ".xml")
DOC_EXTS = (".docx",)
DATA_EXTS = (".csv", ".json", ".jsonl", ".tsv")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".webp")
PAPER_HINT = re.compile(r"paper|article|manuscript|main|fulltext|full_text|source", re.I)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def letters(text):
    return len(re.findall(r"[A-Za-z]", text))


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def docx_to_text(path):
    """Minimal .docx reader: word/document.xml paragraph text, stdlib only."""
    with zipfile.ZipFile(path) as zf:
        try:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
        except KeyError:
            return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return re.sub(r"\n{3,}", "\n\n", xml)


def html_to_text(raw):
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|section|article)>", "\n\n", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = (raw.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
              .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"[ \t]+", " ", raw)


def tex_to_text(raw):
    raw = re.sub(r"(?m)^\s*%.*$", "", raw)
    raw = re.sub(r"\\(?:cite|ref|label|includegraphics|bibliography|usepackage)\*?"
                 r"(?:\[[^\]]*\])?\{[^{}]*\}", "", raw)
    raw = re.sub(r"\\(?:section|subsection|subsubsection|paragraph)\*?\{([^{}]*)\}",
                 r"\n\n\1\n\n", raw)
    raw = re.sub(r"\\(?:begin|end)\{[^{}]*\}", "\n\n", raw)
    raw = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", "", raw)
    return raw.replace("{", "").replace("}", "")


def load_case(input_dir):
    path = os.path.join(input_dir, "case.json")
    if not os.path.exists(path):
        return {}, None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return json.load(fh), path
    except (json.JSONDecodeError, OSError):
        return {}, path


def discover(input_dir):
    found = []
    for root, dirs, files in os.walk(input_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in sorted(files):
            if name.startswith("."):
                continue
            ext = os.path.splitext(name)[1].lower()
            path = os.path.join(root, name)
            found.append({"name": name, "path": path, "ext": ext,
                          "bytes": os.path.getsize(path)})
    return found


def pick_material(files):
    """Choose the most likely paper source; return (file, reason) or (None, why)."""
    usable = [f for f in files if f["name"] not in ("case.json", "task.md")]
    for ext_group in (TEXT_EXTS, DOC_EXTS, (".pdf",), DATA_EXTS):
        group = [f for f in usable if f["ext"] in ext_group]
        if not group:
            continue
        if ext_group is TEXT_EXTS:
            texts = []
            for f in group:
                try:
                    body = read_text(f["path"])
                except OSError:
                    continue
                if letters(body) >= 20:
                    texts.append((f, len(body)))
            if texts:
                hinted = [t for t in texts if PAPER_HINT.search(t[0]["name"])]
                pool = hinted or texts
                f, n = max(pool, key=lambda t: t[1])
                return f, "plain text with %s alphabetic characters" % letters(read_text(f["path"]))
            continue
        f = max(group, key=lambda x: x["bytes"])
        return f, "%s material (%s bytes)" % (f["ext"], f["bytes"])
    images = [f for f in usable if f["ext"] in IMAGE_EXTS]
    if images:
        return images[0], "image-only material; no OCR available"
    return None, "no paper-like material found in input directory"


def acquire_text(material, out_txt, report, pdf_engine="auto"):
    """Write out_txt and return (text, method, pagination, notes)."""
    ext = material["ext"]
    path = material["path"]
    notes = []
    if ext in TEXT_EXTS:
        text = read_text(path)
        if ext == ".tex":
            text = tex_to_text(text)
        elif ext in (".html", ".htm", ".xml"):
            text = html_to_text(text)
            if ext == ".xml":
                notes.append("xml may be a container format; text is the stripped markup")
        method = "read_plain_text"
        pagination = "form-feed" if "\f" in text else "none"
    elif ext in DOC_EXTS:
        text = docx_to_text(path)
        method = "docx_xml_stdlib"
        pagination = "none"
    elif ext == ".pdf":
        text = ex.pdf_to_text(path, out_txt, report, engine=pdf_engine)
        method = "pdf_text:" + str(report.get("pdf_engine_used"))
        pagination = "form-feed" if "\f" in text else "none"
        if report.get("pdf_engine_used") == "stdlib":
            notes.append("poppler/pdftotext unavailable or insufficient; used the built-in "
                         "zlib+regex PDF reader (best effort)")
    elif ext in DATA_EXTS:
        text = read_text(path)
        method = "read_structured_data"
        pagination = "none"
        notes.append("structured data is not prose; expect few or no assertions")
    else:
        raise RuntimeError("unsupported material type: " + ext)

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if ext != ".pdf":
        with open(out_txt, "w", encoding="utf-8") as fh:
            fh.write(text)
    return text, method, pagination, notes


def contract_fields(case):
    oc = (case.get("output_contract") or case.get("outputContract")
          or case.get("outputs") or case.get("required_outputs"))
    fields = []
    if isinstance(oc, dict):
        explicit = [k for k, v in oc.items() if not isinstance(v, (dict, list))]
        fields = explicit or list(oc.keys())
    elif isinstance(oc, list):
        for item in oc:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if name:
                    fields.append(name)
    return [f for f in fields if isinstance(f, str) and f.strip()]


ALIASES = {
    "assertions": ("reading_result", "nanopublications"),
    "nanopublications": ("reading_result", "nanopublications"),
    "evidence": ("evidence_and_boundaries",),
    "boundaries": ("evidence_and_boundaries",),
    "run_status": ("status",),
    "main_result": ("reading_result",),
    "answer": ("reading_result", "summary"),
}


def get_path(doc, path):
    cur = doc
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None, False
        cur = cur[key]
    return cur, True


def apply_contract(result, case):
    required = contract_fields(case)
    present, missing = [], []
    for field in required:
        if field in result:
            present.append(field)
            continue
        if field in ALIASES:
            value, ok = get_path(result, ALIASES[field])
            if ok:
                result[field] = value
                present.append(field)
                continue
        result[field] = None
        missing.append(field)
    result["output_contract"] = {
        "required_fields": required,
        "present": present,
        "missing": missing,
        "note": "missing fields were set to null rather than invented",
    }
    return result


def run_step(cmd, timeout=600):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return {"cmd": cmd, "returncode": proc.returncode,
            "stdout": proc.stdout.strip()[-4000:], "stderr": proc.stderr.strip()[-4000:]}


def auto_review(draft_doc, validation, created):
    """Mark machine-clean entries reviewed; keep anything with errors pending."""
    verdicts = {r["nanopub_id"]: r for r in validation.get("results", [])}
    log = []
    for np in draft_doc.get("nanopublications", []):
        np_id = np.get("nanopub_id")
        v = verdicts.get(np_id) or {"errors": [{"code": "not_validated"}], "warnings": []}
        errors = [e.get("code") for e in v.get("errors", [])]
        warnings = [w.get("code") for w in v.get("warnings", [])]
        flags = list((np.get("review") or {}).get("flags") or [])
        complete = bool((np.get("four_elements") or {}).get("complete"))
        if not errors and complete:
            np["review"] = {
                "status": "reviewed",
                "mode": "auto_verified",
                "needs_human": bool(flags),
                "flags": flags,
                "decided_at": created,
                "basis": ("machine-checkable constraints all pass: quote re-found in the "
                          "claimed block, predicate in controlled vocabulary, four elements "
                          "recomputed complete, content hash recomputed"),
                "checks": {"validation_errors": 0, "validation_warnings": len(warnings),
                           "four_elements_complete": True},
            }
            log.append({"nanopub_id": np_id, "decision": "reviewed",
                        "mode": "auto_verified", "needs_human": bool(flags),
                        "flags": flags, "warnings": warnings})
        else:
            np["review"] = {
                "status": "pending",
                "mode": "auto_blocked",
                "needs_human": True,
                "flags": flags,
                "decided_at": created,
                "blocked_by": errors,
                "basis": "machine validation reported errors; a human must resolve them",
            }
            log.append({"nanopub_id": np_id, "decision": "pending",
                        "blocked_by": errors, "warnings": warnings})
    draft_doc["review_log"] = log
    return draft_doc


def write_result(out_dir, payload):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "result.json")
    temporary_path = path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(temporary_path, path)
    return path


def failure_result(out_dir, case_id, reason, limits, input_note=None, case=None):
    payload = {
        "schema_version": "1.0",
        "case_id": case_id,
        "status": "failed",
        "status_reason": reason,
        "input": input_note or {},
        "reading_result": {"paper": {}, "counts": {"nanopublications": 0},
                           "nanopublications": [], "summary": reason},
        "evidence_and_boundaries": {"locations": [], "not_reported": [],
                                    "unreadable": [], "conflicts": [], "errors": []},
        "sources": [],
        "uncertainty": [{"id": "U-failed", "severity": "high", "issue": reason,
                         "action": "inspect limits; provide a paper with a text layer"}],
        "change_log": [{"step": "0_input", "at": now_iso(), "action": reason}],
        "limits": limits,
        "run": {"python": sys.version.split()[0], "generated_at": now_iso()},
        "demo": {"is_demo": False},
    }
    apply_contract(payload, case or {})
    return write_result(out_dir, payload)


def main():
    ap = argparse.ArgumentParser(description="one-command nanopublication extraction")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--max-nanopubs", type=int, default=30)
    ap.add_argument("--pdf-engine", default="auto", choices=["auto", "pdftotext", "stdlib"])
    ap.add_argument("--created", default=None)
    ap.add_argument("--material", help="specific paper file relative to --input")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    created = args.created or now_iso()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    case, case_path = load_case(args.input)
    case_id = str(case.get("case_id") or case.get("id") or
                  os.path.basename(os.path.abspath(args.input)) or "case")
    task_path = os.path.join(args.input, "task.md")
    files = discover(args.input)
    text_out = os.path.join(args.out, "paper.txt")

    if args.material:
        wanted = os.path.realpath(os.path.join(args.input, args.material))
        root = os.path.realpath(args.input)
        material = next((f for f in files if os.path.realpath(f["path"]) == wanted), None)
        if os.path.commonpath([root, wanted]) != root:
            material = None
        why = "requested material is missing or outside the input root"
    else:
        material, why = pick_material(files)
    if material is None or material["ext"] in IMAGE_EXTS:
        reason = why if material is None else (
            "only image material found; no OCR is available in this environment")
        path = failure_result(args.out, case_id, reason, [
            "status=failed because no machine-readable paper text could be acquired",
            "images/scan-only PDFs need OCR, which is not available (stdlib only)",
        ], {"case_json": case_path, "files": [f["name"] for f in files]}, case=case)
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "result": path, "reason": reason}, ensure_ascii=False))
        return 0

    report = {"schema_version": "1.0", "inputs": {"text": text_out},
              "warnings": [], "status": "success"}
    try:
        text, method, pagination, notes = acquire_text(
            material, text_out, report, pdf_engine=args.pdf_engine)
    except Exception as exc:  # unreadable file must not crash the harness
        reason = "text acquisition failed: %s" % exc
        path = failure_result(args.out, case_id, reason, [
            reason, "try another material or a PDF with a text layer"], {
            "case_json": case_path, "files": [f["name"] for f in files]}, case=case)
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "result": path, "reason": reason}, ensure_ascii=False))
        return 0

    n_letters = letters(text)
    limits = []
    limits.extend(notes)
    if pagination == "none":
        limits.append("source text has no page markers: every location uses page=1; "
                      "the block/sentence index still identifies the quote")
    if n_letters < 20:
        reason = "input text has too few alphabetic characters (%s) to extract from" % n_letters
        if material["ext"] == ".pdf":
            reason += "; the PDF probably has no text layer (scanned images) and OCR is unavailable"
        path = failure_result(args.out, case_id, reason, limits + [reason],
                              {"case_json": case_path, "material": material["name"]}, case=case)
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "result": path, "reason": reason}, ensure_ascii=False))
        return 0

    failure_result(args.out, case_id, "run in progress", limits, case=case)

    # ---- extract -----------------------------------------------------------
    source_digest = sha256_file(material["path"])
    extract_cmd = [sys.executable, "-B", os.path.join(HERE, "extract_nanopubs.py"),
                   "--text", text_out, "--outdir", args.work,
                   "--max-nanopubs", str(args.max_nanopubs), "--created", created,
                   "--source-sha256", source_digest]
    ext = run_step(extract_cmd)
    draft_path = os.path.join(args.work, "nanopubs.draft.json")
    if ext["returncode"] != 0 or not os.path.exists(draft_path):
        reason = "extraction reported no usable text (exit %s)" % ext["returncode"]
        path = failure_result(args.out, case_id, reason,
                              limits + [reason, ext["stderr"][-1000:]],
                              {"case_json": case_path, "material": material["name"]}, case=case)
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "result": path, "reason": reason}, ensure_ascii=False))
        return 0

    with open(draft_path, encoding="utf-8") as fh:
        draft = json.load(fh)
    if not draft.get("nanopublications"):
        limits.append("no sentence matched a controlled predicate pattern; "
                      "all candidates are listed as unmapped in candidates.json")

    # ---- draft validation, auto-review, final validation --------------------
    def validate_cmd(nanopubs, text, outdir, paper=None):
        cmd = [sys.executable, "-B", os.path.join(HERE, "validate_nanopubs.py"),
               "--nanopubs", nanopubs, "--text", text, "--outdir", outdir,
               "--case-id", case_id]
        if paper and os.path.exists(paper):
            cmd += ["--paper", paper]
        if os.path.exists(task_path):
            cmd += ["--task", task_path]
        if case_path:
            cmd += ["--case-json", case_path]
        return cmd

    text_work = os.path.join(args.work, "paper.txt")
    val1 = run_step(validate_cmd(draft_path,
                                 text_work if os.path.exists(text_work) else text_out,
                                 args.work, paper=os.path.join(args.work, "paper.json")))
    validation = {}
    val_path = os.path.join(args.work, "validation.json")
    if os.path.exists(val_path):
        with open(val_path, encoding="utf-8") as fh:
            validation = json.load(fh)

    reviewed = auto_review(draft, validation, created)
    source_name = os.path.relpath(material["path"], args.input)
    for np in reviewed["nanopublications"]:
        np["provenance"].update(source_sha256=source_digest, source_file=source_name)
        np["provenance"]["location"]["page_basis"] = (
            "text-document" if pagination == "none" else "source-sequence")

    reviewed_path = os.path.join(args.work, "nanopubs.reviewed.json")
    with open(reviewed_path, "w", encoding="utf-8") as fh:
        json.dump(reviewed, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(args.work, "review_log.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated_at": created, "entries": reviewed["review_log"]},
                  fh, ensure_ascii=False, indent=2)

    paper_json = os.path.join(args.work, "paper.json")
    if os.path.exists(paper_json):
        shutil.copyfile(paper_json, os.path.join(args.out, "paper.json"))
    shutil.copyfile(reviewed_path, os.path.join(args.out, "nanopubs.reviewed.json"))

    report_file = os.path.join(args.work, "extraction_report.json")
    if os.path.isfile(report_file):
        shutil.copyfile(report_file, os.path.join(args.out, "extraction_report.json"))
    val2 = run_step(validate_cmd(os.path.join(args.out, "nanopubs.reviewed.json"),
                                 text_out, args.out,
                                 paper=os.path.join(args.out, "paper.json")))
    # keep the reviewed extractor state (validation attaches to entries in memory
    # of the validator, so re-read the reviewed file and re-attach verdicts)
    result_path = os.path.join(args.out, "result.json")
    for name in ("candidates.json", "nanopubs.draft.json", "extraction_report.json",
                 "review_log.json"):
        src = os.path.join(args.work, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(args.out, name))

    if val2["returncode"] not in (0, 1) or not os.path.exists(result_path):
        reason = "validator did not produce result.json (exit %s): %s" % (
            val2["returncode"], (val2["stderr"] or "")[-800:])
        path = failure_result(args.out, case_id, reason, limits + [reason],
                              {"case_json": case_path, "material": material["name"]}, case=case)
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "result": path, "reason": reason}, ensure_ascii=False))
        return 0

    with open(result_path, encoding="utf-8") as fh:
        result = json.load(fh)

    # ---- enrich ------------------------------------------------------------
    result["input"].update({
        "material_file": material["name"],
        "material_method": method,
        "pagination": pagination,
        "files_seen": [f["name"] for f in files],
        "alphabetic_characters": n_letters,
        "pdf_engine": report.get("pdf_engine_used", "n/a"),
    })
    result["limits"] = limits + [
        "single-pass rule extraction: at most %s assertions, no semantic entailment"
        % args.max_nanopubs,
        "timestamps and hashes make the run reproducible; they are not source claims",
    ]
    ext_report_path = os.path.join(args.out, "extraction_report.json")
    if os.path.exists(ext_report_path):
        with open(ext_report_path, encoding="utf-8") as fh:
            ext_final = json.load(fh)
        result["external_evidence"] = {
            "unmapped_candidates": ext_final.get("unmapped", [])[:20],
            "unmapped_count": len(ext_final.get("unmapped", [])),
            "note": "sentences that matched no controlled predicate are listed here, "
                    "never emitted as invented relations",
        }
        result["evidence_and_boundaries"]["candidate_pool"] = ext_final.get("counts", {})
    result["artifacts"] = sorted(
        {"paper.txt", "paper.json", "candidates.json", "nanopubs.draft.json",
         "nanopubs.reviewed.json", "review_log.json", "nanopubs.json", "nanopubs.jsonld",
         "nanopubs.trig", "validation.json", "result.json"} &
        set(os.listdir(args.out)))
    result["run"]["elapsed_seconds"] = round(time.time() - t0, 2)
    result["run"]["commands"] = {
        "run_case": "python3 scripts/run_case.py --input %s --out %s --work %s"
                    % (args.input, args.out, args.work),
        "extract": " ".join(extract_cmd[:-4]),
        "validate": " ".join(val2["cmd"][:2]) + " ... validate_nanopubs.py",
    }
    result["demo"] = result.get("demo") or {"is_demo": False}
    if args.demo:
        result["demo"] = {
            "is_demo": True,
            "note": "示例，非官方固定案例结果 (demo_case run; not an official harness case)",
            "paper_title": (result.get("reading_result", {}).get("paper") or {}).get("title"),
            "paper_identifier": ((result.get("reading_result", {}).get("paper") or {}).get("doi")
                                 or (result.get("reading_result", {}).get("paper") or {}).get("arxiv_id")),
        }
    result["sources"].insert(0, {
        "type": "original_material", "path": source_name, "sha256": source_digest,
        "role": "original file before text extraction",
    })
    from evidence_report import write_evidence
    write_evidence(result, args.out)
    apply_contract(result, case)
    if result["status"] == "success" and result["output_contract"]["missing"]:
        result["status"] = "partial"
        result["status_reason"] = "one or more requested output fields could not be populated"
    write_result(args.out, result)

    final_validation = {}
    final_val_path = os.path.join(args.out, "validation.json")
    if os.path.exists(final_val_path):
        with open(final_val_path, encoding="utf-8") as fh:
            final_validation = json.load(fh)

    summary = {
        "status": result.get("status"),
        "case_id": case_id,
        "nanopublications": len(result.get("reading_result", {}).get("nanopublications", [])),
        "four_elements_complete": result.get("reading_result", {})
                                      .get("four_elements", {}).get("complete"),
        "four_elements_rate": result.get("reading_result", {})
                                  .get("four_elements", {}).get("rate"),
        "validation": {k: final_validation.get("summary", {}).get(k)
                       for k in ("passed", "warned", "failed", "errors")},
        "reviewed": result.get("reading_result", {}).get("counts", {}).get("reviewed"),
        "unmapped_candidates": result.get("external_evidence", {}).get("unmapped_count"),
        "result": result_path,
        "elapsed_seconds": result["run"]["elapsed_seconds"],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        # never let an unexpected error break the harness contract
        out = "/app/output"
        for i, a in enumerate(sys.argv):
            if a == "--out" and i + 1 < len(sys.argv):
                out = sys.argv[i + 1]
        try:
            failure_result(out, "unknown", "unhandled exception in run_case.py",
                           [traceback.format_exc()[-1500:]])
        except Exception:
            pass
        print(json.dumps({"status": "failed", "reason": "unhandled exception"}, ensure_ascii=False))
        sys.exit(0)
