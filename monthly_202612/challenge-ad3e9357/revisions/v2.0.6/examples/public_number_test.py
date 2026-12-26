import os,sys,json,tempfile
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/"scripts"))
from patent_normalize import parse_publication
checks=[]
for number in ["US10000000B2","US20160266243A1","EP1000000A1","US7654321B2"]:
    r=parse_publication(number,"","")
    checks.append(r["valid"] and r["normalized"]==number and not r["issues"])
for row in [("123456A1","",""),("123456","ZZ","A1"),("123456","US","123")]:
    checks.append(not parse_publication(*row)["valid"])
print(sum(checks),len(checks))
assert all(checks)
