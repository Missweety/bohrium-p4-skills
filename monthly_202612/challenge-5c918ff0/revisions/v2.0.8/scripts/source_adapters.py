#!/usr/bin/env python3
"""source_adapters.py — 将多数据库原生响应适配为统一扁平记录。

只做字段映射，不做合并、不判断相关性、不发网络请求。识别以下常见响应形态：
- Crossref: {"message": {"items": [...]}} 或单条 {"DOI", "title": [...], "issued": {...}}
- OpenAlex: {"results": [...]} 或单条 {"id": "https://openalex.org/...", "authorships": [...]}
- Europe PMC: {"resultList": {"result": [...]}} 或单条 {"source": "MED"/"PPR", ...}
- Semantic Scholar: {"data": [...]} 或单条 {"paperId": ..., "externalIds": {...}}

未识别的载荷返回 None，由调用方按通用 walk_payload 处理（不猜测字段）。
"""
from __future__ import annotations

import re


def _join(val):
    if isinstance(val, list):
        return "; ".join(str(x).strip() for x in val if x is not None and str(x).strip())
    return str(val or "").strip()


def _first(val):
    if isinstance(val, list):
        return str(val[0]).strip() if val else ""
    return str(val or "").strip()


def _year(val):
    if isinstance(val,(int,float)):
        return str(int(val)) if 1900 <= val < 2100 and int(val)==val else ""
    if not isinstance(val,str):
        return ""
    years=set(re.findall(r"(?<![\d.])(?:19|20)\d{2}(?!\d|\.\d)",val))
    return years.pop() if len(years)==1 else ""


def _crossref_year(item):
    for key in ("issued","published","published-print","published-online"):
        block=item.get(key)
        if isinstance(block,dict):
            parts=block.get("date-parts")
            if isinstance(parts,list) and parts and isinstance(parts[0],list) and parts[0]:
                year=_year(parts[0][0])
                if year:return year
            block=block.get("date-time")
        year=_year(block)
        if year:return year
    return ""


def adapt_crossref_item(item):
    if not isinstance(item, dict):
        return None
    doi = item.get("DOI")
    title = item.get("title")
    if not (doi and (title is not None or item.get("container-title"))):
        return None
    authors = []
    for a in item.get("author") or []:
        if isinstance(a, dict):
            name = (str(a.get("family") or "").strip() + " " + str(a.get("given") or "").strip()).strip()
            if not name:
                name = str(a.get("name", "")).strip()
            if name:
                authors.append(name)
        elif a:
            authors.append(str(a))
    return {
        "source_db": "crossref",
        "doi": str(doi),
        "title": _join(title),
        "authors": "; ".join(authors),
        "year": _crossref_year(item),
        "journal": _first(item.get("container-title")),
        "type": item.get("type") or "",
    }


def adapt_openalex_item(item):
    if not isinstance(item, dict):
        return None
    is_openalex = ("authorships" in item) or str(item.get("id", "")).startswith("https://openalex.org/")
    if not is_openalex:
        return None
    authors = []
    for au in item.get("authorships") or []:
        if isinstance(au, dict):
            author = au.get("author") if isinstance(au.get("author"), dict) else {}
            name = str(author.get("display_name") or "").strip()
            if name:
                authors.append(name)
    loc = item.get("primary_location") if isinstance(item.get("primary_location"), dict) else {}
    src = loc.get("source") if isinstance(loc.get("source"), dict) else {}
    venue = item.get("host_venue") if isinstance(item.get("host_venue"), dict) else {}
    pmid = ""
    ids = item.get("ids") if isinstance(item.get("ids"), dict) else {}
    pmid = str(ids.get("pmid") or item.get("pmid") or "").strip()
    return {
        "source_db": "openalex",
        "doi": str(item.get("doi") or ids.get("doi") or ""),
        "pmid": pmid,
        "title": str(item.get("title") or item.get("display_name") or ""),
        "authors": "; ".join(authors),
        "year": _year(item.get("publication_year") or item.get("year")),
        "journal": str(src.get("display_name") or venue.get("display_name") or ""),
        "type": str(item.get("type") or ""),
    }


def adapt_europepmc_item(item):
    if not isinstance(item, dict):
        return None
    if not ({"source", "title", "pmid"} & set(item.keys())) or not (item.get("title") or item.get("pmid")):
        return None
    if not (item.get("source") in ("MED", "PPR", "PAT", "europepmc") or "authorString" in item
            or "journalInfo" in item):
        return None
    journal_info = item.get("journalInfo") if isinstance(item.get("journalInfo"), dict) else {}
    journal = journal_info.get("journal") if isinstance(journal_info.get("journal"), dict) else {}
    return {
        "source_db": "europepmc",
        "doi": str(item.get("doi") or ""),
        "pmid": str(item.get("pmid") or (item.get("id") if item.get("source")=="MED" else "") or ""),
        "title": str(item.get("title") or ""),
        "authors": str(item.get("authorString") or ""),
        "year": _year(item.get("pubYear") or item.get("firstPublicationDate")),
        "journal": str(journal.get("title") or item.get("journalTitle") or ""),
        "type": str(item.get("pubType") or item.get("source") or ""),
    }


def adapt_semanticscholar_item(item):
    if not isinstance(item, dict):
        return None
    if not (item.get("paperId") or item.get("externalIds")):
        return None
    ext = item.get("externalIds") if isinstance(item.get("externalIds"), dict) else {}
    authors = [str(a.get("name", "")).strip() for a in item.get("authors") or [] if isinstance(a, dict)]
    pub = item.get("publicationVenue") if isinstance(item.get("publicationVenue"), dict) else {}
    return {
        "source_db": "semantic_scholar",
        "doi": str(ext.get("DOI") or item.get("doi") or ""),
        "pmid": str(ext.get("PubMed") or ""),
        "title": str(item.get("title") or ""),
        "authors": "; ".join(a for a in authors if a),
        "year": _year(item.get("year") or item.get("publicationDate")),
        "journal": str(pub.get("name") or item.get("venue") or ""),
        "type": str(item.get("publicationTypes") or ""),
    }


def adapt_item(obj, source_hint=""):
    """Adapt a single record-like object; return flat dict or None."""
    if not isinstance(obj, dict):
        return None
    for fn in (adapt_crossref_item, adapt_openalex_item, adapt_europepmc_item,
               adapt_semanticscholar_item):
        out = fn(obj)
        if out:
            hint = str(source_hint or "").strip().lower()
            if hint and hint not in out["source_db"] and not out["source_db"] in hint:
                out.setdefault("source_db_hint", hint)
            return out
    return None


def _container_items(payload):
    """Return (source_db, items, container_key) for recognized container payloads."""
    if not isinstance(payload, dict):
        return None
    message = payload.get("message")
    if isinstance(message, dict) and isinstance(message.get("items"), list):
        return "crossref", message["items"], "message.items"
    if isinstance(payload.get("items"), list) and (
            "total-results" in payload or "message-type" in payload
            or "message-version" in payload or payload.get("status") == "ok"
            and any(isinstance(i, dict) and "DOI" in i for i in payload["items"][:1])):
        return "crossref", payload["items"], "items"
    if isinstance(payload.get("results"), list) and (
            isinstance(payload.get("meta"), dict)
            or any(isinstance(i, dict) and ("authorships" in i or str(i.get("id", "")).startswith("https://openalex.org/"))
                   for i in payload["results"][:1])):
        return "openalex", payload["results"], "results"
    result_list = payload.get("resultList")
    if isinstance(result_list, dict) and isinstance(result_list.get("result"), list):
        return "europepmc", result_list["result"], "resultList.result"
    if isinstance(payload.get("data"), list) and (
            "total" in payload or "offset" in payload
            or any(isinstance(i, dict) and (i.get("paperId") or i.get("externalIds"))
                   for i in payload["data"][:1])):
        return "semantic_scholar", payload["data"], "data"
    return None


def adapt_payload(payload, source_hint=""):
    """Return (source_db, adapted_records_with_locator, container_key) or None."""
    container = _container_items(payload)
    if container:
        source_db, items, key = container
        out = []
        for i, item in enumerate(items):
            flat = adapt_item(item, source_db)
            if flat:
                out.append((flat, "%s[%d]" % (key, i)))
        return source_db, out, key
    flat = adapt_item(payload, source_hint)
    if flat:
        return flat.get("source_db", "adapted"), [(flat, "item")], "item"
    return None
