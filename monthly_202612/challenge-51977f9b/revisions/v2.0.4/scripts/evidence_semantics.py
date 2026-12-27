#!/usr/bin/env python3
"""Conservative claim/evidence consistency checks.

This module deliberately does not infer scientific meaning.  It verifies explicit
context anchors and detects a small set of high-confidence polarity, qualifier,
direction and causality mismatches.  Unresolved semantics still require review.
Standard library only; shared by the writing and local-KB entry points.
"""
import re

ANCHOR_KEYS = (
    "subject", "population", "group", "intervention", "comparator",
    "metric", "outcome", "timepoint", "condition",
)

NEGATION = re.compile(
    r"(?i)(?:\b(?:no|not|never|neither|nor|without|cannot|can't|"
    r"did\s+not|does\s+not|do\s+not|was\s+not|were\s+not|"
    r"failed\s+to)\b|未|无|没有|未见|不能|并未|不)"
)
HEDGE = re.compile(
    r"(?i)(?:\b(?:may|might|could|suggests?|possible|possibly|potential(?:ly)?|"
    r"approximately|about|around|estimated?|preliminary|tentative|uncertain|"
    r"trend(?:ed|ing)?)\b|可能|或许|提示|约|初步|估计|尚不确定|趋势)"
)
CONDITION = re.compile(
    r"(?i)(?:\b(?:if|provided|assuming|only\s+if|under|in\s+vitro|ex\s+vivo|"
    r"conditional(?:ly)?)\b|若|如果|仅当|条件下|体外|离体|前提是)"
)
CAUSE_CLAIM = re.compile(
    r"(?i)(?:\b(?:causes?|caused|leads?\s+to|led\s+to|drives?|drove|"
    r"results?\s+in|resulted\s+in)\b|导致|致使|引起了|驱动)"
)
ASSOCIATION = re.compile(
    r"(?i)(?:\b(?:associated|correlated|linked|relationship|association|"
    r"correlation)\b|相关|关联|伴随)"
)
DIRECTIONS = {
    "increase": re.compile(r"(?i)(?:\b(?:increas(?:e|ed|ing)|rise|rose|risen|higher|improv(?:e|ed|ing)|upregulated)\b|升高|增加|提高|改善|上调)"),
    "decrease": re.compile(r"(?i)(?:\b(?:decreas(?:e|ed|ing)|reduc(?:e|ed|ing)|declin(?:e|ed|ing)|lower|fell|fallen|downregulated|worsen(?:ed|ing)?)\b|降低|减少|下降|恶化|下调)"),
}


def normalized(value):
    """Normalize only matching noise; retain words and negation."""
    text = str(value or "").lower().replace("µ", "μ").replace("−", "-")
    return re.sub(r"[^\w%+\-/^]+", " ", text, flags=re.UNICODE).strip()


def _has(pattern, text):
    # 'not only' is not a negative finding.
    cleaned = re.sub(r"(?i)\bnot\s+only\b", "", str(text or "")).replace("不仅", "")
    return bool(pattern.search(cleaned))


def anchors_for(item):
    context = item.get("context") if isinstance(item.get("context"), dict) else {}
    out = {}
    for key in ANCHOR_KEYS:
        value = item.get(key, context.get(key))
        if value not in (None, "", []):
            out[key] = value
    return out


def fact_key(item):
    explicit = str(item.get("fact_key") or "").strip()
    if explicit:
        return explicit
    anchors = anchors_for(item)
    return "|".join("%s=%s" % (k, normalized(anchors[k])) for k in ANCHOR_KEYS if k in anchors)



def anchor_present(value, text):
    """Do not promote substrings such as T1 in T10 or 4 h in 24 h."""
    key = normalized(value)
    if not key:
        return False
    left = r"(?<![a-z0-9_])" if re.match("[a-z0-9_]",key) else ""
    right = r"(?![a-z0-9_])" if re.search("[a-z0-9_]$",key) else ""
    return bool(re.search(left+re.escape(key)+right,normalized(text)))


def assertions(s):
    return [v.strip() for v in re.split(r"[;；。！？\n]|(?<=[.?!])\s+(?=[A-Z])|\b(?:whereas|while|but)\b|，而|，但|[,，]\s*(?=(?:and\s+)?(?:group|arm|trial|cohort)\s+[\w-]+|[A-Z]组)",s,flags=re.I) if v.strip()]

def local_support(claim, evidence, anchors):
    from quantity import scan
    def amounts(s):
        return {key for _,key in scan(re.sub(r"(?i)\bwt\s*%", "wt%", s))}
    requested = amounts(claim)
    fields = [v for value in anchors.values() for v in (value if isinstance(value,list) else [value])]
    parts = assertions(evidence)
    if not requested:
        return []
    if not requested.issubset(amounts(evidence)):
        return ["value_or_unit_not_in_quote"]
    if len(parts)<2 or len(assertions(claim))>1:
        return [] if len(parts)<2 or claim.strip()==evidence.strip() else ["split_composite_claim_for_review"]
    local = [v for v in parts if all(anchor_present(k,v) for k in fields)]
    if not local:
        return ["anchors_in_separate_clauses"]
    same = [v for v in local if requested.issubset(amounts(v))]
    if not same:
        return ["quantity_belongs_to_other_clause"]
    directions = {k for k,p in DIRECTIONS.items() if _has(p,claim)}
    if directions and all(not any(_has(DIRECTIONS[k],v) for k in directions) for v in same):
        return ["direction_not_in_supporting_clause"]
    return []

def audit_support(item, evidence):
    """Return deterministic support issues for one claim/evidence pair.

    evidence_schema_version=2 makes subject and metric anchors mandatory.  Older
    records remain compatible, but still receive polarity/qualifier checks.
    """
    claim = str(item.get("claim") or "")
    evidence = str(evidence or "")
    issues = []
    version = item.get("evidence_schema_version")
    try:
        strict = int(version) >= 2
    except (TypeError, ValueError):
        strict = False
    anchors = anchors_for(item)
    if strict:
        for key in ("subject", "metric"):
            if key not in anchors:
                issues.append("missing_context_anchor:" + key)
    for key, raw in anchors.items():
        values = raw if isinstance(raw, list) else [raw]
        for value in values:
            needle = normalized(value)
            if not needle:
                issues.append("empty_context_anchor:" + key)
            elif not anchor_present(value, claim):
                issues.append("context_anchor_missing_in_claim:%s=%s" % (key, value))
            if needle and not anchor_present(value, evidence):
                issues.append("context_anchor_missing_in_evidence:%s=%s" % (key, value))

    if strict and item.get("kind")!="my_inference":
        issues.extend(local_support(claim,evidence,anchors))
    # Restrict qualifier checks to a unique statement supporting this endpoint.
    if strict and not issues and item.get("kind")!="my_inference":
        from quantity import scan
        values=[v for raw in anchors.values() for v in (raw if isinstance(raw,list) else [raw])]
        needed={k for _,k in scan(claim)}
        relevant=[v for v in assertions(evidence) if all(anchor_present(a,v) for a in values) and needed.issubset({k for _,k in scan(v)})]
        group=anchors.get("group")
        def other_group(v):
            return (isinstance(group,str) and not anchor_present(group,v)
                    and re.match(r"(?i)^(?:and\s+)?(?:group\s+[\w-]+|[A-Z]组)",v))
        if len(relevant)==1 and all(v in relevant or other_group(v) for v in assertions(evidence)):
            evidence=relevant[0]
    claim_neg = _has(NEGATION, claim)
    evidence_neg = _has(NEGATION, evidence)
    if evidence_neg and not claim_neg:
        issues.append("negation_dropped")
    elif claim_neg and not evidence_neg:
        issues.append("negation_unsupported")
    if _has(HEDGE, evidence) and not _has(HEDGE, claim):
        issues.append("uncertainty_dropped")
    if _has(CONDITION, evidence) and not _has(CONDITION, claim):
        issues.append("condition_dropped")

    claim_directions = {name for name, pattern in DIRECTIONS.items() if _has(pattern, claim)}
    evidence_directions = {name for name, pattern in DIRECTIONS.items() if _has(pattern, evidence)}
    if claim_directions and evidence_directions and not (claim_directions & evidence_directions):
        issues.append("direction_mismatch")
    if _has(CAUSE_CLAIM, claim) and not _has(CAUSE_CLAIM, evidence) and _has(ASSOCIATION, evidence):
        issues.append("association_overstated_as_causation")
    if str(item.get("kind") or "") == "my_inference" and not item.get("basis"):
        issues.append("inference_without_basis")
    return issues
