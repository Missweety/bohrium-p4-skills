from pathlib import Path
import sys,os
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import repro_plan as m
for text,want in [('z = 1.96, p = .05','consistent'),('z = 45, p = 0','not_checkable'),('z = 5, p = 0.000','not_checkable'),('z = 2, p < 1e-400','not_checkable'),('z = 1.96, p = .80','inconsistent'),('t(28) = 2.45, p = 0.02','consistent'),('mean difference = 2 with 95% CI [0.5, 3.5], p = 0.0090%','not_checkable'),('from 1e-300 to 1e300, a 10% increase','not_checkable')]:
 r=m._check_sentence(text,dict(paragraph_id='1'))
 ok.append(len(r)==1 and r[0]['verdict']==want)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
