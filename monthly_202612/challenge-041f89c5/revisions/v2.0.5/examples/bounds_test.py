import sys,os
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from core import feasibility_assess
p="The training dataset contains 1200 samples from 4 hospitals."
cases=["up to ","at most ","less than ","at least ","more than ","roughly ","around ","approximately ","nearly ","about ","≤","≥","~","<",">","≈","", "exactly "]
checks=[]
for prefix in cases:
    q=p.replace("1200",prefix+"1200")
    r=feasibility_assess(dict(prereq=[dict(text=p,status="supported")],assumptions=[]),[dict(source_id="S",locator="L1",file="A",text=q)],[dict(source_id="S",decision="include")])
    checks.append((r["premises"][0]["status"]=="supported")== (prefix in ("","exactly ")))
print(sum(checks),len(checks))
assert all(checks)
