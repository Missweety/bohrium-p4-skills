import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
from core import feasibility_assess
def test(claim,quote):
    r=feasibility_assess(dict(prereq=[dict(text=claim,status="supported")],assumptions=[]),[dict(source_id="S",locator="L1",file="A",text=quote)],[dict(source_id="S",decision="include")])
    return r["premises"][0]["status"]=="supported"
p="The external training dataset contains 1200 samples from 4 hospitals."
tests=[test(p,p),test(p,p.replace("contains","includes"))]
for x in ["internal","restricted external","expired external","withdrawn external","external pediatric","external adult","historical external","external simulated","external validation","embargoed external"]:
    tests.append(not test(p,p.replace("external",x)))
for a,b in [("adult","pediatric"),("adult","children"),("child","adult"),("external","internal")]:
    tests.append(not test(p.replace("external",a),p.replace("external",b)))
print(sum(tests),len(tests))
assert all(tests)
