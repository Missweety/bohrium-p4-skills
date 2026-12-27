from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import main as m
cfg=dict(unit="mAh/g",precision=2,range=[0,10],_target_unit=m.parse_unit("mAh/g"))
checks=[]
for v,code in [("0–10",None),("0–10.001","interval_crosses_bounds"),("-0.001–5","interval_crosses_bounds"),("9 ± 1",None),("9 ± 1.001","uncertainty_crosses_bounds"),("0 ± 0.001","uncertainty_crosses_bounds"),("5",None),("10.001","out_of_range"),("4 ± -1","negative_uncertainty")]:
 cell,_,issues=m.clean_cell("n","capacity",v+" mAh/g",None,cfg,set())
 checks.append((not issues) if code is None else code in [a["code"] for a in issues])
for q in ["at least","at most","about","less than","more than","approximately","至少","不超过","低于","高于","约","≤",">="]:
 c,_,issues=m.clean_cell("n","capacity",q+" 5 mAh/g",None,cfg,set())
 checks.append(c.extra.get("qualifier")==q and any(x["code"]=="qualified_measurement" for x in issues))
for v,flag in [("0–11",True),("0–10",False)]:
 c,_,issues=m.clean_cell("n","scale",v,None,{"range":[0,10]},set())
 checks.append(any(x["code"]=="interval_crosses_bounds" for x in issues)==flag)
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
