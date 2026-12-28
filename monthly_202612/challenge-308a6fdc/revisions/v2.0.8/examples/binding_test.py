"""Run isolated CLI audits with equal numbers in the wrong rows or reports."""
from pathlib import Path
import tempfile, json, subprocess, sys, os
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
bad=[];tests=[]
def run(name,body,entries,ok,plan=None):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        args=[sys.executable,"-B",root/"scripts/section_audit.py","--out",d/"report.json"]
        for key,txt in dict(draft="## Results\n"+"\n".join(e["claim"] for e in entries),corpus="===== FILE: "+entries[0]["source_path"]+" =====\n"+body,map=json.dumps(entries),plan=json.dumps(plan or {})).items():
            (d/key).write_text(txt,encoding="utf8");args.extend(["--"+key,d/key])
        result=subprocess.run(args,capture_output=True,timeout=20)
        out=json.loads((d/"report.json").read_text(encoding="utf8"))
        tests.append(name)
        if (out["verdict"]!="fail")!=ok or result.returncode!=int(not ok):bad.append(name)
a=dict(claim="Trial A response was 12 mg.",subject="Trial A",metric="response",unit="mg",value="12",locator="L1",source_path="paper.md",evidence_schema_version=2,study_id="S",report_id="A",fact_key="F")
run("exact",a["claim"],[a],True)
run("foreign_unit","Trial A response was 12 g.\nTrial B response was 12 mg.",[a],False)
run("wrong_card","Trial A response was 12 mg.\nTrial B response was 18 mg.",[dict(a,claim="Trial A response was 18 mg.")],False)
run("wrong_claim_unit","Trial A response was 12 mg.",[dict(a,claim="Trial A response was 12 g.")],False)
c=dict(a,source_path="table.csv",locator="L2")
run("correct_row","name,endpoint,dose_mg\nTrial A,response,12\nTrial B,response,15",[c],True)
run("foreign_cell","name,endpoint,dose_mg,n\nTrial A,response,15,12\nTrial B,response,12,15",[c],False)
run("correct_column","name,endpoint,dose_mg,n\nTrial A,response,12,15",[dict(c,locator="row 2, col dose_mg")],True)
run("other_column","name,endpoint,dose_mg,n\nTrial A,response,12,15",[dict(c,locator="row 2, col n")],False)
run("unknown_column","name,endpoint,dose_mg,n\nTrial A,response,12,15",[dict(c,locator="row 2, col absent")],False)
v=dict(c,claim="Trial A response was 12.",unit="",locator="row 2, col count")
run("bare_correct","name,endpoint,count,other\nTrial A,response,12,15",[v],True)
run("bare_other","name,endpoint,count,other\nTrial A,response,15,12",[v],False)
run("ambiguous_heading","name,endpoint,count,count\nTrial A,response,12,12",[v],False)
run("unknown_unit","Trial A response was 12 apples.",[dict(a,claim="Trial A response was 12 planets.",unit="planets")],False)
b=dict(a,report_id="B")
run("normal_reports",a["claim"],[a,b],True)
run("first_weight",a["claim"],[dict(a,counted_independently=True),b],False)
run("last_weight",a["claim"],[b,dict(a,counted_independently=True)],False)
a=dict(a,conflict_group="CG1")
b=dict(b,claim="Trial A response was 18 mg.",value="18",locator="L2",conflict_group="CG1")
body=a["claim"]+"\n"+b["claim"]
plan={"conflicts":[{"conflict_group":"CG1"}]}
run("registered",body,[a,b],True,plan)
run("prefix_only",body,[a,b],False,{"conflicts":[{"conflict_group":"CG10"}]})
run("missing_group",body,[a,dict(b,conflict_group="")],False,plan)
run("mentioned_only",body,[a,b],False,{"uncertainty":["CG1"]})
print(len(tests)-len(bad),len(tests),bad);sys.exit(bool(bad))
