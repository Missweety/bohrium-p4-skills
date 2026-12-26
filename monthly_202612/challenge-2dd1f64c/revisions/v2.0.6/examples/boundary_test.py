from pathlib import Path
import os,sys,json,subprocess,tempfile
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'
sys.path.insert(0,str(root))
ok=[]
from rank import hard_exclusions,eligibility_gaps
r=dict(title='Heart rate',abstract='trial in adults',year='2020',doc_type='Article',language='EN')
for c,hit,gap in [({'exclude_terms':['rat']},0,0),({'exclude_terms':'mouse'},0,0),({'exclude_terms':['rate trial']},0,0),({'exclude_terms':['rate']},1,0),({'exclude_terms':['']},0,0),({'exclude_terms':'trial in adults'},1,0),({'languages':'en'},0,0),({'languages':[' zh ']},1,0),({'doc_types':'article'},0,0),({'doc_types':[' Article ']},0,0),({'year_from':'2021','year_to':'2019'},0,1),({'year_to':'2020'},0,0),({'year_to':'2019'},1,0)]:
 ok.append(bool(hard_exclusions(r,c))==hit and bool(eligibility_gaps(r,c))==gap)
for y in ['n.d.','2020/21','']:
 c={'year_to':'2021'};a=dict(r,year=y)
 ok.append(not hard_exclusions(a,c) and bool(eligibility_gaps(a,c)))
print(sum(ok),"/",len(ok),"failures",[i for i,x in enumerate(ok) if not x]); sys.exit(not all(ok))
