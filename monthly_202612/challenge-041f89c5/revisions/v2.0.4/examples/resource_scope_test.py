import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from core import feasibility_assess
p='The training dataset contains 1200 samples from 4 hospitals.'
def test(q,claims):
 return feasibility_assess({'prereq':[dict(text=t,status='supported') for t in claims],'assumptions':[]},[dict(source_id='S',locator='L1',file='A',text=q)],[dict(source_id='S',decision='include')])['premises']
cases=[(p,True),(p.replace('training','test'),False),(p.replace('training','validation'),False),(p.replace('training','synthetic training'),False),(p.replace('samples','patients'),False),(p.replace('hospitals','images'),False),(p.replace('contains','will contain'),False),(p.replace('contains','may contain'),False),(p.replace('contains','is expected to contain'),False),(p.replace('contains','includes'),True)]
checks=[(test(q,[p])[0]['status']=='supported')==ok for q,ok in cases]
x='The training dataset contains records for a longitudinal observational research project across the same participating sites: '
checks.append(len(test(p,[x+'1200 samples',x+'1300 samples']))==2)
print(sum(checks),len(checks),checks);sys.exit(not all(checks))
