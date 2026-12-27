"""Collapse overlapping source identifiers without claiming independent studies."""
import posixpath,re
from urllib.parse import urlsplit,unquote

def keys(row):
    path=str(row.get("source_path") or "").strip().replace(chr(92),"/")
    if path:yield ("path",posixpath.normpath(path))
    doi=str(row.get("doi") or row.get("DOI") or "").strip()
    if re.match(r"https?://(?:dx\.)?doi\.org/",doi,re.I):
        doi=unquote(urlsplit(doi).path.lstrip("/"))
    doi=re.sub(r"^doi:\s*","",doi,flags=re.I).casefold()
    if re.fullmatch(r"10\.\d{4,9}/\S+",doi):yield ("doi",doi)
    for field in ("study_id","source_id","sha256"):
        v=str(row.get(field) or "").strip()
        if v.casefold() in ("","na","n/a","unknown","none","null","-","未知"):continue
        if field=="sha256":
            if not re.fullmatch("[a-fA-F0-9]{64}",v):continue
            v=v.lower()
        yield field,v

def source_count(rows):
    parent={}
    def find(x):
        parent.setdefault(x,x)
        while parent[x]!=x:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    for row in rows:
        ids=list(keys(row))
        for k in ids:parent[find(k)]=find(ids[0])
    return len({find(k) for k in parent})
