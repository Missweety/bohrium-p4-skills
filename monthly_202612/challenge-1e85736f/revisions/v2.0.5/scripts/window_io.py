#!/usr/bin/env python3
"""window_io.py - local record loading, date parsing, version clustering and window classification.

No network: records come from case materials (Crossref/EuropePMC export, CSV/TSV, JSONL).
Dates keep their original granularity; missing parts are never filled into an asserted precise day.
"""
import csv
import hashlib
import json
import os
import re
from datetime import date

WS, TAG = re.compile(r"\s+"), re.compile(r"<[^>]+>")
PUNC = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")


def pick(o, names):
    low = {str(k).lower(): v for k, v in o.items()}
    for n in names:
        v = low.get(n)
        if v not in (None, "", [], {}):
            return v
    return None


def as_text(v):
    if isinstance(v, list):
        return WS.sub(" ", " ".join(as_text(x) for x in v)).strip()
    if isinstance(v, dict):
        return as_text([v.get(k) for k in ("family", "given", "name", "value")])
    return "" if v is None else WS.sub(" ", TAG.sub(" ", str(v))).strip()


def _parts_of(v):
    """Return [year, month|None, day|None] or None. Never invents missing parts."""
    if isinstance(v, dict):
        return parts_of(next((v[k] for k in ("date-parts", "year", "value", "date") if k in v), None))
    if isinstance(v, (list, tuple)):
        if not v:
            return None
        if isinstance(v[0], (list, tuple, dict)):
            return parts_of(v[0])
        out = [None, None, None]
        for i, x in enumerate(v[:3]):
            try:
                out[i] = int(str(x)[:4]) if i == 0 else int(x)
            except (TypeError, ValueError):
                pass
        return out if out[0] else None
    m = re.search(r"((?:19|20)\d{2})(?:[-/](\d{1,2}))?(?:[-/](\d{1,2}))?", as_text(v))
    return [int(m.group(1)), int(m.group(2)) if m.group(2) else None,
            int(m.group(3)) if m.group(3) else None] if m else None


def parts_of(v):
    """Keep partial dates but exclude impossible calendar values."""
    parts = _parts_of(v)
    if not parts:
        return None
    year, month, day = parts
    if day is not None and month is None:
        return None
    try:
        date(year, 1 if month is None else month, 1 if day is None else day)
    except ValueError:
        return None
    return parts


def iso_fill(p):
    """Comparison-only ISO string; pair it with gran() so missing parts stay flagged."""
    return "%04d-%02d-%02d" % (p[0], p[1] or 1, p[2] or 1)


def gran(p):
    return "day" if p[2] else ("month" if p[1] else "year")


def norm_title(s):
    return PUNC.sub(" ", as_text(s).lower()).strip()


def map_rec(o, src):
    doi = as_text(pick(o, ["doi", "prism:doi"])).lower().replace(
        "https://doi.org/", "").replace("http://dx.doi.org/", "").strip(" .;")
    title = as_text(pick(o, ["title", "article-title", "article_title", "name"]))
    arxiv = as_text(pick(o, ["arxiv", "arxiv_id", "arxivid", "eprint"]))
    nt = norm_title(title)
    r = {"title": title, "abstract": as_text(pick(o, ["abstract", "abstracttext", "abstract_text"])),
         "doi": doi, "arxiv": arxiv,
         "pub_type": as_text(pick(o, ["type", "doctype", "pubtype", "publication_type", "update_to"])),
         "update_to": as_text(pick(o, ["update_to", "relation", "comment"])),
         "version": as_text(pick(o, ["version", "arxiv_version"])),
         "authors": as_text(pick(o, ["authors", "author", "authorstring", "author_list"])),
         "venue": as_text(pick(o, ["venue", "journal", "journaltitle", "container-title"])),
         "source_file": o.get("_source_file") or src, "merged_from": [],
         "_pub": parts_of(pick(o, ["published", "issued", "publication_date", "print_date", "date",
                                   "firstpublicationdate", "pub_date"])),
         "_idx": parts_of(pick(o, ["first_indexed", "created", "indexed", "indexed_date",
                                   "firstindexdate"]))}
    author = pick(o, ["first_author", "authors", "author", "authorstring", "author_list"])
    if isinstance(author, list):
        author = author[0] if author else None
    first = norm_title(re.split(r"\s*(?:;|；|、|\band\b)\s*", as_text(author), maxsplit=1, flags=re.I)[0])
    weak_key = hashlib.sha1((nt + "|" + first).encode("utf-8")).hexdigest()[:12] if nt and first else ""
    r["keys"] = [x for x in ("doi:" + doi if doi else "",
                             "arxiv:" + arxiv.lower() if arxiv else "",
                             "title:" + weak_key if weak_key else "") if x]
    if not r["keys"]:
        # Lacking both author and identifiers, match only identical source records across runs.
        raw = json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        r["keys"] = ["record:" + hashlib.sha256(raw).hexdigest()[:20]]
    return r


def iter_json(data):
    if isinstance(data, list):
        return data
    low = {str(k).lower(): v for k, v in data.items()}
    for k in ("items", "records", "results", "result", "resultlist", "message", "data"):
        v = low.get(k)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            inner = {str(x).lower(): y for x, y in v.items()}
            if isinstance(inner.get("items") or inner.get("result"), list):
                return inner.get("items") or inner.get("result")
    return [data]


def load(paths):
    out = []
    for p in paths:
        ext, src = os.path.splitext(p)[1].lower(), os.path.basename(p)
        if ext in (".csv", ".tsv"):
            with open(p, encoding="utf-8-sig", errors="replace") as fh:
                out += [map_rec(x, src) for x in
                        csv.DictReader(fh, delimiter="\t" if ext == ".tsv" else ",")]
        elif ext == ".jsonl":
            out += [map_rec(json.loads(x), src) for x in open(p, encoding="utf-8") if x.strip()]
        else:
            out += [map_rec(x, src) for x in iter_json(json.load(open(p, encoding="utf-8")))
                    if isinstance(x, dict)]
    return [r for r in out if r["title"]]


def cluster(records):
    """Merge preprint/publisher/duplicate records into one work by doi > arxiv > title+first author."""
    # A weak title key may refer to two different publications. Remove
    # that key from all competing records before any order-dependent merge.
    groups = {}
    for row in records:
        for key in row["keys"]:
            if key.startswith("title:"):
                groups.setdefault(key,[]).append(row)
    ambiguous = {key for key,rows in groups.items() if any(
        len({r[field] for r in rows if r[field]}) > 1 for field in ("doi","arxiv"))}
    index, out = {}, []
    for r in records:
        if ambiguous.intersection(r["keys"]):
            kept = [k for k in r["keys"] if k not in ambiguous]
            if not kept:
                kept=["record:"+hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]]
            r=dict(r,keys=kept)
        hit = next((index[k] for k in r["keys"] if k in index), None)
        if hit is None:
            out.append(dict(r, all_keys=list(r["keys"])))
            hit = len(out) - 1
        else:
            out[hit]["merged_from"].append(r["source_file"])
            out[hit]["all_keys"] = list(dict.fromkeys(out[hit]["all_keys"] + r["keys"]))
            for f in ("doi", "arxiv", "abstract", "authors", "venue", "version", "pub_type"):
                out[hit][f] = out[hit][f] or r[f]
            out[hit]["_pub"] = out[hit]["_pub"] or r["_pub"]
            out[hit]["_idx"] = out[hit]["_idx"] or r["_idx"]
        for k in r["keys"]:
            index[k] = hit
    for w in out:
        w["sig"] = "|".join([w["doi"], w["version"], w["pub_type"], w["_pub"] and str(w["_pub"][0]) or ""])
    return out
