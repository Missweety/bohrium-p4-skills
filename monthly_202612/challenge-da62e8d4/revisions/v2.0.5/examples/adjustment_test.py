import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from repro_plan import _check_sentence
base="z = 1.96, p = .05"
ci="mean difference = 2 with 95% CI [0.5, 3.5], p = 0.0090"
cases=[(base,'consistent'),(ci,'consistent'),(base.replace('.05','.70'),'inconsistent'),
 (base+'％','not_checkable'),(base.replace('p =','adjusted p ='),'not_checkable'),
 (base+' after Bonferroni correction','not_checkable'),
 (base+' (FDR corrected)','not_checkable'),(ci+' (Holm-adjusted)','not_checkable'),
 (ci+'，多重比较校正','not_checkable'),(base.replace('p =','unadjusted p ='),'consistent'),
 (ci.replace('mean difference','odds ratio estimate'),'not_checkable'),
 ('hazard ratio '+ci,'not_checkable'),('risk ratio '+ci,'not_checkable'),
 ('adjusted for age, '+ci,'consistent'),('z = 3.2, p < 2e-3','consistent'),
 ('increased from 10 to 12; retention was 20%','not_checkable'),
 ('increased from 10 to 12, group B showed 20%','not_checkable'),
 ('increased from 10 to 12, a 20% increase','consistent'),
 ('from 10 to 12, 95% CI [1, 2]','not_checkable'),
 ('increased from 10 to 12, a 30% increase','inconsistent')]
checks=[]
for text,v in cases:
 rows=_check_sentence(text,{'paragraph_id':'P1'})
 checks.append(len(rows)==1 and rows[0]['verdict']==v and (v!='not_checkable' or rows[0].get('reason') is not None))
print(sum(checks),len(checks),[i for i,x in enumerate(checks) if not x]);sys.exit(not all(checks))
