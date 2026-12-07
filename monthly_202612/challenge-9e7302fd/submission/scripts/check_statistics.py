#!/usr/bin/env python3
"""Deterministic arithmetic checks for explicitly comparable reported estimates."""
import argparse
import json
import math
from pathlib import Path

def check(row):
    notes, unresolved = [], []
    if not isinstance(row, dict):
        return {"id": None, "candidates": ["invalid_row"], "unresolved": [],
                "scope": "Arithmetic candidates require source-bound interpretation."}
    p = row.get("p")
    ci = row.get("ci")
    effect = row.get("estimate")
    if p is not None:
        if isinstance(p, str):
            notes.append("p_not_numeric")
        elif not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1:
            notes.append("p_out_of_range")
    if isinstance(ci,list) and len(ci)==2 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in ci):
        low,high=ci
        if low > high:
            notes.append("ci_reversed")
        elif isinstance(effect,(int,float)) and math.isfinite(effect) and not low <= effect <= high:
            # A candidate for source review. Transformations and some nonstandard intervals need confirmation.
            notes.append("estimate_outside_interval_candidate")
        null = {"difference":0,"ratio":1}.get(row.get("scale"))
        matched = (row.get("matched_test_ci") is True and row.get("sidedness")=="two-sided"
                   and row.get("confidence")==0.95 and row.get("alpha")==0.05
                   and row.get("same_adjustment") is True)
        if matched and null is not None and low<=high and isinstance(p,(int,float)) and 0<=p<=1:
            # Reported rounding at the threshold makes equality inconclusive.
            if p != 0.05 and low != null and high != null:
                if (p < 0.05) != (high < null or low > null):
                    notes.append("matched_p_ci_disagreement_candidate")
            else:
                unresolved.append("rounded_or_boundary_threshold")
        else:
            unresolved.append("test/CI comparability not established")
    elif ci is not None:
        notes.append("invalid_ci")
    arms = row.get("arms")
    if arms is None:
        arms = []
    if not isinstance(arms, list):
        notes.append("invalid_arms")
        arms = []
    for arm in arms:
        if isinstance(arm, dict):
            n, sd = arm.get("n"), arm.get("sd")
        else:
            n, sd = None, None
        if not isinstance(n,int) or isinstance(n,bool) or n<2 or not isinstance(sd,(int,float)) or not math.isfinite(sd) or sd<0:
            notes.append("invalid_group_summary")
    return {"id":row.get("id"),"candidates":notes,"unresolved":unresolved,
            "scope":"Arithmetic candidates require source-bound interpretation."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    code = 0
    try:
        rows=json.loads(a.input.read_text())
        if not isinstance(rows,list):
            raise ValueError("input must be a list of reported estimates")
        checked=[check(row) for row in rows]
        invalid=sum(1 for row in checked if {"invalid_row","invalid_arms"} & set(row["candidates"]))
        result={"status":"partial" if invalid else "checked","rows":checked,"invalid_rows":invalid}
        if invalid:
            code = 1
    except Exception as exc:
        result={"status":"failed","error":str(exc)}
        code = 1
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
    return code

if __name__=="__main__":
    raise SystemExit(main())
