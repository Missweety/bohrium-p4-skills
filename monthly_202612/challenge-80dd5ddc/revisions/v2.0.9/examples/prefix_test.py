import sys,os
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from quantity import verify_numbers
checks=[]
for a,b in [("μM","nM"),("mM","M"),("pM","nM"),("μmol/L","nmol/L"),("kHz","GHz"),("mV","V"),("mA","A"),("μW","mW"),("MPa","GPa"),("μs","ns"),("nL","pL")]:
    for u,ok in [(a,True),(b,False),("",False),(a.replace("μ","u"),True)]:
        numbers,missing,checksums=verify_numbers("5 "+u,"5 "+a)
        checks.append(len(numbers)==1 and (not missing)==ok)
print(sum(checks),len(checks),[i for i,x in enumerate(checks) if not x])
assert all(checks)

for a,b in [("μm","pm"),("nm","μm"),("MPa","Pa"),("K","°C"),("µmol/L","mmol/L"),("km","m")]:
    corpus="===== FILE: sample.csv =====\nID,Value ("+a+")\ncontrol,5"
    for u,ok in [(a,True),(b,False),("",False),(a.replace("μ","u"),True)]:
        numbers,missing,proof=verify_numbers("5 "+u,corpus)
        checks.append(len(numbers)==1 and (not missing)==ok and (not ok or proof[0]["match"]["line"]==2))
print(sum(checks),len(checks))
assert all(checks)
