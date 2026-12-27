#!/usr/bin/env python3
"""extract_metadata.py - derive metadata fields with explicit provenance.

Priority: sidecar table (high) > document text (high for DOI, else medium) > filename pattern (medium).
Every non-null value records field_sources; missing values stay null and are listed.
Never invents authors, years, DOIs, journals or projects.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import zipfile

YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
VERSION_RE = re.compile(r"(?:^|[_\-\s(])(v\d+(?:\.\d+)?|final|draft|revised|revision|修订|终稿|副本|copy)(?:$|[_\-\s).])",
                        re.I)
PROJECT_RE = re.compile(r"\b([A-Z]{2,6}[-_]?\d{2,6})\b")
AUTHOR_RE = re.compile(r"^([A-Z][A-Za-z\-]+(?:_[A-Z][A-Za-z\-]+)?)[_\-\s]+(?:19|20)\d{2}")
TYPE_KEYS = {
    "paper": ("paper", "article", "manuscript", "论文", "正文", "preprint"),
    "data": ("data", "raw", "measurement", "dataset", "数据"),
    "protocol": ("protocol", "sop", "方案", "流程"),
    "notes": ("note", "notes", "记录", "笔记", "meeting", "纪要"),
    "figure": ("figure", "fig.", "图", "plot", "chart"),
    "supplement": ("supplement", "supporting", "补充材料"),
    "administrative": ("审批", "报销", "合同", "agreement", "ethical", "知情同意", "admin"),
}
FIELD_ALIASES = {
    "title": ["title", "标题", "题名"],
    "authors": ["authors", "author", "作者"],
    "year": ["year", "年份", "出版年", "publication year", "issued"],
    "doi": ["doi", "DOI"],
    "journal": ["journal", "期刊", "venue", "container-title", "publication title"],
    "project": ["project", "project_id", "项目", "项目号"],
    "version": ["version", "版本"],
    "tags": ["tags", "keywords", "标签", "关键词"],
    "doc_type": ["doc_type", "type", "类型"],
}


def load(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def dump(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def read_text(path, limit=8000):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                raw = z.read("word/document.xml").decode("utf-8", "replace")
            raw = re.sub(r"</w:p>", "\n", raw)
            return re.sub(r"<[^>]+>", "", raw)[:limit]
        if ext == ".pdf":
            try:
                r = subprocess.run(["pdftotext", "-l", "2", "-layout", path, "-"],
                                   capture_output=True, timeout=45)
                if r.returncode == 0 and r.stdout.strip():
                    return r.stdout.decode("utf-8", "replace")[:limit]
            except Exception:  # noqa: BLE001
                pass
            try:
                from pypdf import PdfReader  # type: ignore
                pages = PdfReader(path).pages[:2]
                return "\n".join((p.extract_text() or "") for p in pages)[:limit]
            except Exception:  # noqa: BLE001
                return ""
        if ext in {".xlsx", ".xlsm", ".pptx"}:
            return ""
        return load(path)[:limit]
    except Exception:  # noqa: BLE001
        return ""


def norm_key(key):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (key or "").lower())


def parse_sidecars(roots, entries):
    from collections import Counter

    tables = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        base=os.path.abspath(root)
        table_names=Counter(os.path.basename(e["path"]) for e in entries if e.get("path") and os.path.commonpath([base,os.path.abspath(e["path"])])==base)
        for name in ("metadata.csv", "metadata.json", "manifest.csv", "catalog.csv", "index.csv"):
            p = os.path.join(root, name)
            if os.path.exists(p):
                rows = []
                try:
                    if name.endswith(".json"):
                        data = json.load(open(p, encoding="utf-8"))
                        rows = data if isinstance(data, list) else data.get("items", data.get("records", []))
                        if not isinstance(rows,list):raise ValueError("expected an array of metadata records")
                    else:
                        with open(p, encoding="utf-8-sig", newline="") as fh:
                            rows = list(csv.DictReader(fh))
                except Exception as exc:  # noqa: BLE001
                    tables.append({"path": p, "rows": 0, "error": str(exc)[:80]})
                    continue
                tables.append({"path": p, "rows": len(rows)})
                index = {}
                tables[-1].update(root=os.path.abspath(root), duplicates=[], ambiguous_names=sorted(n for n,c in table_names.items() if c>1))
                rejected=tables[-1]["review_rows"]=[]
                for pos,row in enumerate(rows,1):
                    def flag(reason):
                        rejected.append({"record":pos,"reason":reason})
                    if not isinstance(row,dict):
                        flag("non_object")
                        continue
                    paths, names = set(),set()
                    for k,v in row.items():
                        field=norm_key(k)
                        if not isinstance(v,str) or not v.strip():continue
                        if field in {"path","relpath","relativepath","文件路径","路径"}:paths.add(clean_relative(v.strip()))
                        elif field in {"file","filename","文件","文件名"}:names.add(clean_relative(v.strip()))
                    if not paths and not names:
                        names={clean_relative(str(v).strip()) for k,v in row.items() if norm_key(k)=="name" and v}
                    chosen=paths or names
                    if len(chosen)!=1 or "" in chosen:
                        flag("missing_unsafe_or_ambiguous_path")
                        continue
                    key=next(iter(chosen))
                    if paths and any(n not in {key,os.path.basename(key)} for n in names):
                        flag("path_filename_conflict")
                        continue
                    if key:
                        clean=clean_relative(key)
                        if not clean:continue
                        if clean in index:
                            tables[-1]["duplicates"].append(clean)
                            flag("duplicate_path")
                        else:index[clean]=row
                tables[-1]["index"] = index
    return tables


def clean_relative(key):
    key=key.replace("\\","/")
    if key.startswith("/") or re.match(r"^[A-Za-z]:",key) or ".." in key.split("/"):return ""
    return "/".join(k for k in key.split("/") if k and k!=".")


def lookup_sidecar(tables, entry):
    path=os.path.abspath(entry["path"])
    name=os.path.basename(path)
    exact, fallback=[],[]
    for t in tables:
        root=t.get("root")
        rel=clean_relative(os.path.relpath(path,root) if root else entry["rel"])
        if not rel:continue
        for k,row in t.get("index",{}).items():
            k=clean_relative(k)
            if not k:continue
            match=(t["path"],row) if k not in t.get("duplicates",[]) else (None,None)
            if k==rel:exact.append(match)
            elif os.path.basename(k)==name and name not in t.get("ambiguous_names",[]) and (not root or "/" not in k):fallback.append(match)
    chosen=exact or fallback
    return chosen[0] if len(chosen)==1 else (None,None)


def from_sidecar(row):
    out = {}
    for field, names in FIELD_ALIASES.items():
        for k, v in row.items():
            if norm_key(k) in {norm_key(n) for n in names} and v not in (None, "", "NA", "null"):
                if field=="year" and isinstance(v,dict):
                    dates=v.get("date-parts")
                    if not isinstance(dates,list) or not dates or not isinstance(dates[0],list) or not dates[0]:continue
                    v=dates[0][0]
                if isinstance(v,list):
                    def label(a):
                        if isinstance(a,str):return a.strip()
                        if field=="authors" and isinstance(a,dict):
                            return str(a.get("name") or " ".join(str(a.get(k) or "") for k in ("given","family"))).strip()
                        return ""
                    parts=[label(a) for a in v if label(a)]
                    if not parts:continue
                    v="; ".join(parts) if field in ("authors","tags") else parts[0]
                if isinstance(v,dict) or not str(v).strip():continue
                out[field] = str(v).strip()
                break
    return out


def from_filename(name):
    stem = os.path.splitext(name)[0]
    out = {}
    m = YEAR_RE.search(stem)
    if m:
        out["year"] = m.group(1)
    m = DOI_RE.search(stem)
    if m:
        out["doi"] = m.group(0)
    m = VERSION_RE.search(stem)
    if m:
        out["version"] = m.group(1)
    m = AUTHOR_RE.search(stem)
    if m:
        out["authors"] = m.group(1).replace("_", " ")
    m = PROJECT_RE.search(stem)
    if m and not YEAR_RE.fullmatch(m.group(1)):
        out["project"] = m.group(1)
    return out


def from_content(text):
    out = {}
    if not text:
        return out
    m = DOI_RE.search(text)
    if m:
        out["doi"] = m.group(0)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        head = lines[0].lstrip("# ").strip()
        if 8 <= len(head) <= 200 and not head.lower().startswith(("abstract", "摘要")):
            out["title"] = head
    return out


def doc_type_of(entry):
    name = os.path.basename(entry.get("path", "")).lower()
    ext = entry.get("ext", "")
    for kind, keys in TYPE_KEYS.items():
        if any(k in name for k in keys):
            return kind
    if ext in {".csv", ".tsv", ".xlsx", ".xlsm", ".json", ".jsonl", ".parquet", ".h5"}:
        return "data"
    if ext == ".pdf":
        return "paper"
    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg"}:
        return "figure"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="work/inventory.json")
    ap.add_argument("--case", default="work/case.raw.json")
    ap.add_argument("--out", default="work/metadata.json")
    a = ap.parse_args()
    inv = json.load(open(a.inventory, encoding="utf-8"))
    case = json.load(open(a.case, encoding="utf-8")) if os.path.exists(a.case) else {}
    case_project = None
    for k, v in case.items():
        if norm_key(k) in {"project", "projectid", "projectname", "课题"} and v:
            case_project = str(v)
            break
    tables = parse_sidecars(inv.get("roots", []), inv.get("entries", []))

    rows, conflicts_all = [], []
    for e in inv.get("entries", []):
        if not e.get("readable") or not e.get("sha256"):
            continue  # skipped files are reported by scan_library, not given fake metadata
        name = os.path.basename(e["path"])
        sources = {}
        values = {}
        side_path, row = lookup_sidecar(tables, e)
        side = from_sidecar(row) if row else {}
        fname = from_filename(name)
        text = read_text(e["path"]) if e.get("text_readable") and e.get("ext") in {
            ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".tex", ".bib", ".rst",
            ".html", ".htm", ".xml", ".pdf", ".docx"} else ""
        content = from_content(text)

        for field in ("title", "authors", "year", "doi", "journal", "project", "version", "tags"):
            options = []
            if side.get(field):
                options.append((str(side[field]), "sidecar:%s" % os.path.basename(side_path)))
            if field == "doi" and content.get("doi") and str(side.get("doi","")).casefold()!=content["doi"].casefold():
                options.append((content["doi"], "content"))
            if field == "title" and content.get("title") and not side.get("title"):
                options.append((content["title"], "content"))
            if fname.get(field):
                options.append((str(fname[field]), "filename"))
            if field == "project" and case_project and not options:
                options.append((case_project, "case"))
            uniq = []
            for val, src in options:
                if all(val != u[0] for u in uniq):
                    uniq.append((val, src))
            if not uniq:
                values[field] = None
                continue
            values[field] = uniq[0][0]
            sources[field] = uniq[0][1]
            if len(uniq) > 1 and len({u[0] for u in uniq}) > 1:
                conflicts_all.append({
                    "dest": e.get("rel"), "field": field,
                    "values": [{"value": v, "source": s} for v, s in uniq],
                    "chosen": uniq[0][0], "basis": "source_priority: sidecar > content > filename",
                })
        doc_type = side.get("doc_type") or doc_type_of(e)
        if side.get("doc_type"):
            sources["doc_type"] = "sidecar:%s" % os.path.basename(side_path)
        else:
            sources["doc_type"] = "rule:extension_and_keywords"
        missing = [f for f in ("title", "authors", "year", "doi", "journal") if not values.get(f)]
        conf = "high" if (side or content.get("doi")) else ("medium" if fname else "low")
        rows.append({
            "dest": e.get("rel"), "source": e.get("source"),
            "title": values.get("title"), "authors": values.get("authors"),
            "year": int(values["year"]) if str(values.get("year", "")).isdigit() else values.get("year"),
            "doi": values.get("doi"), "journal": values.get("journal"),
            "project": values.get("project") or "project_unspecified",
            "doc_type": doc_type, "version": values.get("version"),
            "tags": values.get("tags"), "field_sources": sources,
            "confidence": conf, "missing_fields": missing,
            "conflicts": [c for c in conflicts_all if c["dest"] == e.get("rel") and c["field"] in sources],
        })

    dump({"metadata": rows, "sidecars": [{k: v for k, v in t.items() if k != "index"} for t in tables],
          "conflicts": conflicts_all,
          "counts": {"rows": len(rows), "conflicts": len(conflicts_all),
                     "missing_title": sum(1 for r in rows if not r["title"])}},
         a.out)
    print("metadata rows=%d conflicts=%d sidecars=%d" % (len(rows), len(conflicts_all), len(tables)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
