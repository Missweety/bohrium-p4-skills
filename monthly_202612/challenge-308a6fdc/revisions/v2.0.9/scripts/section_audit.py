#!/usr/bin/env python3
"""section_audit.py - structural + evidence audit for a manuscript draft.

Failures are reserved for fabricated evidence (numbers absent from the sources,
citations that resolve to nothing, source_map locators pointing at missing
files).  Presentation gaps (short sections, missing declarations, unregistered
placeholders/conflicts, figure captions) are warnings so a draft is not thrown
away for a formatting miss.
"""
import argparse
import csv
import io
import json
import os
import re
import sys

try:
    from kernel import (REF_HEADINGS, _audit_text, _check_citations,
                        _citation_tokens, _num_value, _numbers, _number_values,
                        _reference_registry)
    from evidence_semantics import audit_support, fact_key
    from quantity import verify_numbers, scan, column_unit, canonical
except Exception:  # pragma: no cover - standalone fallback
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from kernel import (REF_HEADINGS, _audit_text, _check_citations,
                        _citation_tokens, _num_value, _numbers, _number_values,
                        _reference_registry)
    from evidence_semantics import audit_support, fact_key
    from quantity import verify_numbers, scan, column_unit, canonical

PLACEHOLDER_RE = re.compile(
    r"\[(?:待补|待定|待填|TODO|TBD|CITATION|REF|INSERT[^\]]*)\]"
    r"|【[^】]{0,40}(?:待补|待定|待填|TODO|TBD)】|\bTODO\b|\bTBD\b|\bXXX+\b|\?\?\?", re.I)
DECLARATION_TITLES = {
    "data_availability": r"data availability|数据可用性|数据获取",
    "funding": r"funding|基金|资助",
    "conflict_of_interest": r"conflict of interest|competing interests|利益冲突",
    "ethics": r"ethics|伦理",
}


def norm_name(name):
    text = re.sub(r"^\s*(?:\d+(?:\.\d+)*[\.、]?|[一二三四五六七八九十百]+[、.]|第[一二三四五六七八九十百]+[章节])\s*",
                  "", str(name or ""))
    return re.sub(r"[\s:：]+", " ", text).strip().lower()


def split_sections(text):
    sections, cur = [], {"name": "", "level": 0, "lines": []}
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if m:
            sections.append(cur)
            cur = {"name": m.group(2).strip(), "level": len(m.group(1)), "lines": []}
        else:
            cur["lines"].append(line)
    sections.append(cur)
    return [s for s in sections if s["name"] or "".join(s["lines"]).strip()]


def find_section(sections, target):
    want = norm_name(target)
    for sec in sections:
        if norm_name(sec["name"]) == want:
            return sec
    for sec in sections:
        name = norm_name(sec["name"])
        if want and name and (want in name or name in want):
            return sec
    return None


def word_count(text):
    return len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", text))


def norm_claim(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def locate_evidence(text, locator):
    """Resolve page, row or line locators without using locator labels as evidence."""
    loc = str(locator).strip()
    row = re.fullmatch(r"(?:L|line\s+|row\s+)(\d+)(?:\s*[-–]\s*L?(\d+))?(?:,\s*col\s+.+)?", loc, re.I)
    if row:
        start, end = int(row[1]), int(row[2] or row[1])
        lines = text.splitlines()
        if not 1 <= start <= end <= len(lines):
            return ""
        return "\n".join(lines[start-1:end])
    page = re.match(r"^(?:p\.?|page)\s*(\d+)\b", loc, re.I)
    if not page:
        return None
    number = int(page[1])
    labels = list(re.finditer(r"(?im)^[ \t]*\[?(?:p\.|page\s+)[ \t]*(\d+)\b\]?[ \t:：]*", text))
    if labels:
        hits = [text[m.end():labels[j+1].start() if j+1 < len(labels) else len(text)]
                for j, m in enumerate(labels) if int(m[1]) == number]
        return hits[0] if len(hits) == 1 else ""
    pages = text.split("\f")
    return pages[number-1] if 1 <= number <= len(pages) else ""


def local_cell(source, path, loc, wanted):
    """Check a complete, explicitly located table record without borrowing nearby values."""
    delimiter="\t" if path.lower().endswith(".tsv") else ","
    m=re.fullmatch(r"(?:L|line\s+|row\s+)(\d+)(?:\s*[-–]\s*L?(\d+))?(?:,\s*col\s+(.+))?",str(loc).strip(),re.I)
    if not m:return False
    start,end=int(m[1]),int(m[2] or m[1])
    reader=csv.reader(io.StringIO(source),delimiter=delimiter)
    headers=[c.strip() for c in next(reader,[])]
    name=(m[3] or "").strip()
    if name and headers.count(name)!=1:return False
    before=reader.line_num
    for row in reader:
        if before+1==start and reader.line_num==end and len(row)==len(headers):
            return any(wanted in {key for _,key in scan(cell,column_unit(h))}
                       for h,cell in zip(headers,row) if not name or name==h)
        before=reader.line_num
        if before>=end:break
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--map", dest="map_path", default="")
    ap.add_argument("--template", default="")
    ap.add_argument("--corpus", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--out", default="work/audit.json")
    a = ap.parse_args()

    draft = open(a.draft, encoding="utf-8", errors="replace").read()
    plan = {}
    if a.plan and os.path.exists(a.plan):
        plan = json.load(open(a.plan, encoding="utf-8"))
    schema = {}
    if a.map_path and os.path.exists(a.map_path):
        raw = json.load(open(a.map_path, encoding="utf-8"))
        schema = raw.get("source_map", raw) if isinstance(raw, dict) else raw
    if not isinstance(schema, list):
        schema = []
    template = {"sections": [], "declarations": []}
    if a.template and os.path.exists(a.template):
        template = json.load(open(a.template, encoding="utf-8"))
    template_sections = template.get("sections", template) if isinstance(template, dict) else template
    if not isinstance(template_sections, list):
        template_sections = []
    corpus = ""
    if a.corpus and os.path.exists(a.corpus):
        corpus = open(a.corpus, encoding="utf-8", errors="replace").read()

    problems, warnings = [], []
    sections = split_sections(draft)

    # ---------------------------------------------------------- sections
    word_counts, positions = {}, []
    for spec in template_sections:
        name = spec.get("name") or spec.get("heading") or ""
        if not name:
            continue
        sec = find_section(sections, name)
        words = word_count("\n".join(sec["lines"])) if sec else 0
        word_counts[name] = words
        min_words = int(spec.get("min_words") or 0)
        required = spec.get("required", True)
        if sec is None:
            (problems if required else warnings).append("section missing: %s" % name)
        elif min_words and words < min_words:
            warnings.append("section %s short: %d < %d words" % (name, words, min_words))
        if sec is not None:
            positions.append((sections.index(sec), name))
    ordered = [name for _, name in sorted(positions)]
    planned = [s.get("name") for s in template_sections
               if find_section(sections, s.get("name") or "") is not None]
    sections_out_of_order = ordered != planned
    if sections_out_of_order:
        warnings.append("sections out of template order: %s vs %s" % (ordered, planned))

    # ---------------------------------------------------------- numbers
    evidence_text = _audit_text(draft)
    tokens = _numbers(evidence_text)
    supported = _number_values(re.sub(r"^===== FILE: .+? =====$", "", corpus, flags=re.M))
    markers = list(re.finditer(r"^===== FILE: (.+?) =====$", corpus, re.M))
    indexed = [(m.group(1).strip(), corpus[m.end():markers[i+1].start() if i+1 < len(markers) else len(corpus)])
               for i, m in enumerate(markers)]
    if not corpus.strip() and schema:
        problems.append("source_map lacks independent source text; supply the indexed corpus")
    unsupported = []
    for tok in dict.fromkeys(tokens):
        val = _num_value(tok)
        if val is None:
            continue
        if round(val, 10) not in supported:
            unsupported.append(tok)
    if unsupported:
        if corpus or schema:
            problems.append("numbers not traceable to source_map/corpus: %s" % unsupported[:20])
        else:
            warnings.append("numbers have no evidence corpus to check: %s" % unsupported[:20])

    # ---------------------------------------------------------- citations
    cites = _citation_tokens(draft)
    registry, bib_keys = _reference_registry(corpus)
    citations_unresolved = _check_citations(cites, corpus, registry, bib_keys)
    if citations_unresolved:
        problems.append("citations not resolvable in sources: %s"
                        % [c["citation"] for c in citations_unresolved][:10])

    # ---------------------------------------------------------- source map
    source_map_problems = []
    semantic_problems = []
    non_independent_reports = []
    by_claim = {}
    fact_groups = {}
    for i, entry in enumerate(schema):
        if not isinstance(entry, dict):
            source_map_problems.append("source_map[%d] is not an object" % i)
            continue
        missing = [k for k in ("claim", "value", "source_path", "locator")
                   if not str(entry.get(k, "")).strip()]
        if missing:
            source_map_problems.append("source_map[%d] missing %s" % (i, ", ".join(missing)))
        sp = str(entry.get("source_path") or "")
        scoped = corpus
        if sp:
            if indexed:
                path_key = sp.replace("\\", "/").removeprefix("./")
                matching = [text for path, text in indexed
                            if path == path_key or path.endswith("/" + path_key)]
                if len(matching) != 1:
                    source_map_problems.append("source_map[%d] source is missing or ambiguous: %s" % (i, sp))
                    scoped = ""
                else:
                    scoped = matching[0].removeprefix("\n")
            else:
                cand = sp if os.path.isabs(sp) else os.path.join(
                    os.path.dirname(os.path.abspath(a.draft)), sp)
                if not os.path.exists(cand) and sp not in corpus:
                    source_map_problems.append("source_map[%d] cites a missing file: %s" % (i, sp))
                elif sp not in corpus:
                    warnings.append("source_map[%d] source_path not indexed in corpus: %s" % (i, sp))
        value = str(entry["value"]).strip() if entry.get("value") is not None else ""
        source_scope = scoped
        located = locate_evidence(scoped, entry.get("locator", "")) if scoped else None
        try:
            strict = int(entry.get("evidence_schema_version") or 0) >= 2
        except (TypeError, ValueError):
            strict = False
        if strict and located is None:
            source_map_problems.append("source_map[%d] v2 evidence needs a resolvable line/page locator" % i)
        if located is not None:
            scoped = located
            if not scoped.strip():
                source_map_problems.append("source_map[%d] locator not found: %s" % (i, entry.get("locator")))
        val = None
        if value and scoped:
            val = _num_value(value)
            hit = (round(val, 10) in _number_values(scoped)) if val is not None \
                else (value.lower() in scoped.lower())
            if val is not None and val.is_integer() and 0 <= val <= 12:
                spelling = ("zero", "one", "two", "three", "four", "five", "six",
                            "seven", "eight", "nine", "ten", "eleven", "twelve")[int(val)]
                hit = hit or bool(re.search(r"\b" + spelling + r"\b", scoped, re.I))
            if not hit:
                reason = "locator mismatch" if located is not None else "value not found in declared evidence"
                message = "source_map[%d] %s: %s" % (i, reason, value)
                (source_map_problems if located is not None or (indexed and sp) else warnings).append(message)
            unit = str(entry.get("unit") or "").strip()
            if hit and val is not None and (unit or (strict and sp.lower().endswith((".csv",".tsv")))):
                expected=list(scan(value + " " + unit))
                requested=expected[0][1] if len(expected)==1 and expected[0][1][1]==canonical(unit) else None
                tabular=sp.lower().endswith((".csv",".tsv"))
                unit_hit=(local_cell(source_scope,sp,entry.get("locator"),requested)
                          if tabular and located is not None else requested in {k for _,k in scan(scoped)})
                if strict and requested not in {k for _,k in scan(str(entry.get("claim") or ""))}:
                    source_map_problems.append("source_map[%d] declared quantity differs from claim" % i)
                if not unit_hit:
                    source_map_problems.append("source_map[%d] unit mismatch at declared evidence: %s %s" % (i, value, unit))
        if str(entry.get("claim") or "").strip() and scoped and located is not None:
            issues = audit_support(entry, scoped)
            for issue in issues:
                semantic_problems.append("source_map[%d] %s" % (i, issue))
        key = fact_key(entry)
        if strict and key and value:
            fact_groups.setdefault(key, []).append({"index": i, "value": value,
                "conflict_group": str(entry.get("conflict_group") or ""),
                "study_id": str(entry.get("study_id") or ""),
                "report_id": str(entry.get("report_id") or entry.get("source_path") or ""),
                "counted_independently": entry.get("counted_independently") is True})
        claim = norm_claim(entry.get("claim"))
        if claim and value:
            by_claim.setdefault(claim, set()).add(value)
    problems.extend(source_map_problems)
    problems.extend(semantic_problems)
    conflicts = []
    uncertainty = plan.get("uncertainty") or []
    registered = " ".join(str(u) for u in list(uncertainty) + list(plan.get("conflicts") or [])).lower()
    for claim, values in by_claim.items():
        if len(values) > 1 and claim not in registered:
            conflicts.append({"claim": claim, "values": sorted(values)})
    registered_groups={str(x.get("conflict_group") or "").strip() for x in (plan.get("conflicts") or []) if isinstance(x,dict)}
    for key, entries in fact_groups.items():
        values = {e["value"] for e in entries}
        if len(values) > 1:
            groups = {e["conflict_group"].strip() for e in entries}
            item = {"fact_key": key, "values": sorted(values), "entries": [e["index"] for e in entries]}
            conflicts.append(item)
            if len(groups) != 1 or "" in groups or not groups.issubset(registered_groups):
                problems.append("unresolved evidence conflict for %s; use one registered conflict_group" % key)
    by_study = {}
    flagged=set()
    for entries in fact_groups.values():
        for entry in entries:
            if entry["study_id"] and entry["report_id"]:
                by_study.setdefault(entry["study_id"], set()).add(entry["report_id"])
                if entry["counted_independently"]:
                    flagged.add(entry["study_id"])
    for study_id, reports in sorted(by_study.items()):
        if len(reports) > 1:
            if study_id in flagged:
                problems.append("multiple reports of study %s counted independently" % study_id)
            non_independent_reports.append({"study_id": study_id, "reports": sorted(reports),
                                            "independent_study_count": 1})
    if conflicts:
        warnings.append("conflicting values not registered in uncertainty: %s" % conflicts[:5])

    # ---------------------------------------------------------- placeholders
    hits = sorted(set(m.group(0) for m in PLACEHOLDER_RE.finditer(draft)))
    unregistered = [h for h in hits if h.lower() not in registered]
    placeholders_unregistered = []
    if unregistered:
        placeholders_unregistered = unregistered
        warnings.append("placeholders not registered in uncertainty: %s" % unregistered[:10])

    # ---------------------------------------------------------- declarations
    declarations_missing = []
    for key in template.get("declarations") or []:
        pattern = DECLARATION_TITLES.get(key, re.escape(key))
        if not re.search(pattern, draft, re.I):
            declarations_missing.append(key)
    if declarations_missing:
        warnings.append("declarations missing: %s" % declarations_missing)

    # ---------------------------------------------------------- figures
    captions = set((m.group(1).lower(), m.group(2))
                   for m in re.finditer(r"(?im)^\s*(figure|fig\.?|table|图|表)\s*(\d+[a-z]?)\s*[\.:：]",
                                        draft))
    def cap_kind(kind):
        return "figure" if kind.lower().startswith(("fig", "图")) else "table"
    caption_pairs = {(cap_kind(k), n) for k, n in captions}
    figure_problems = []
    for obj in (plan.get("figures") or []) + (plan.get("tables") or []):
        label = str(obj.get("label") or "")
        m = re.search(r"(\d+[A-Za-z]?)", label)
        kind = "table" if re.search(r"table|表", label, re.I) else "figure"
        if m and (kind, m.group(1)) not in caption_pairs:
            figure_problems.append("%s %s has no matching caption" % (kind, m.group(1)))
    if figure_problems:
        warnings.append("figure/table captions incomplete: %s" % figure_problems[:5])

    # ---------------------------------------------------------- references
    reference_problems = []
    for ref in plan.get("references") or []:
        if not isinstance(ref, dict):
            continue
        missing = [k for k in ("authors", "title", "year") if not ref.get(k)]
        if missing:
            reference_problems.append({"key": ref.get("key"), "missing": missing})
        if ref.get("key") and ref["key"] not in corpus:
            reference_problems.append({"key": ref["key"], "missing": ["not in bib corpus"]})
    if reference_problems:
        warnings.append("reference entries incomplete: %s" % reference_problems[:5])

    verdict = "fail" if problems else ("review" if warnings else "pass")
    report = {
        "draft": os.path.abspath(a.draft),
        "sections_found": [s["name"] for s in sections],
        "word_counts": word_counts,
        "sections_missing": [w.split(": ", 1)[1] for w in problems if w.startswith("section missing")]
        or [w.split(": ", 1)[1] for w in warnings if w.startswith("section missing")],
        "sections_out_of_order": ordered if sections_out_of_order else [],
        "numbers_total": len(tokens),
        "numbers_unbound": unsupported,
        "citations_unresolved": [c["citation"] for c in citations_unresolved],
        "conflicts": conflicts,
        "placeholders_unregistered": placeholders_unregistered,
        "declarations_missing": declarations_missing,
        "figure_problems": figure_problems,
        "reference_problems": reference_problems,
        "source_map_problems": source_map_problems,
        "semantic_problems": semantic_problems,
        "non_independent_reports": non_independent_reports,
        "warnings": warnings,
        "problems": problems,
        "verdict": verdict,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    json.dump(report, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("verdict=%s problems=%d warnings=%d conflicts=%d placeholders=%d"
          % (verdict, len(problems), len(warnings), len(conflicts), len(placeholders_unregistered)))
    for p in problems:
        print("  !", p)
    for w in warnings:
        print("  ~", w)
    return 0 if verdict != "fail" else 1


if __name__ == "__main__":
    sys.exit(main())
