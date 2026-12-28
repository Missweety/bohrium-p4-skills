"""Bind the final deliverables to the exact local audit inputs. No network calls."""
import hashlib,json,re
from pathlib import Path

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def plain(s):
    return " ".join(re.sub(r"\[D\d+\s*·\s*[^·\]\n]+\s*·\s*L\d+(?:[-–]L?\d+)?\]","",s).split())

def read(path):
    try:return json.loads(Path(path).read_text(encoding="utf8"))
    except (ValueError,OSError):return None

def issues(result,answer,log,corpus=None):
    errors=[]
    q=result.get("quote_check");c=result.get("quantity_check")
    if not isinstance(q,dict) or q.get("verdict")!="pass":errors.append("quote_check_required")
    if not isinstance(c,dict) or c.get("verdict")!="pass":errors.append("quantity_check_required")
    if errors:return errors
    if not isinstance(answer,str) or not answer.strip():return ["empty_answer"]
    if digest(plain(answer))!=c.get("answer_digest"):errors.append("answer_changed_since_verify")
    if str(result.get("answer","")).strip()!=answer.strip():errors.append("answer_artifact_mismatch")
    if not c.get("corpus_digest") or c["corpus_digest"]!=q.get("corpus_digest") or (corpus is not None and c["corpus_digest"]!=digest(corpus)):
        errors.append("source_changed_since_audit")
    rows=result.get("evidence",[])
    if not isinstance(rows,list) or digest(rows)!=q.get("evidence_digest"):errors.append("evidence_changed_since_quote_check")
    if not rows:
        lines=log if isinstance(log,list) else [log]
        complete=bool(lines) and all(isinstance(v,dict) and str(v.get("facet") or "").strip() and str(v.get("query") or "").strip() and v.get("empty") is True and not v.get("kept") and v.get("matches",0)==0 for v in lines)
        if not complete or not re.search(r"(?i)\bnot covered\b|未覆盖|无覆盖",answer):
            errors.append("no_coverage_requires_empty_search_log")
    return errors
