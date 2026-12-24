import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from core import feasibility_assess
p='The training dataset contains 1200 samples from 4 hospitals.'
def result(text,decision='include'):
 c={'prereq':[{'text':p,'status':'supported'}],'assumptions':[]}
 sources=[dict(source_id=str(i),file='file'+str(i),locator='L1',text=q) for i,q in enumerate(text)]
 decisions=[dict(source_id=s['source_id'],decision=decision) for s in sources]
 return feasibility_assess(c,sources,decisions)['premises'][0]
neg='The training dataset with 1200 samples from 4 hospitals is unavailable.'
tests=[result([p])['status']=='supported',result([p])['source']['quote']==p,
 result([p],'exclude')['status']=='unknown',result([p],'maybe')['status']=='unknown',
 result([neg])['status']=='unknown',result([p,neg])['status']=='unknown',
 result([p.replace('1200','120')])['status']=='unknown',result([p.replace('4 hospitals','7 hospitals')])['status']=='unknown',
 result([p.replace('1200','1200.5')])['status']=='unknown',result([])['status']=='unknown']
print(sum(tests),'/',len(tests),tests);sys.exit(not all(tests))
