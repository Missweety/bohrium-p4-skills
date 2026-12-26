import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
passed=[]
from repro_plan import _check_sentence
base='mean difference = 2 with 95% CI [0.5, 3.5], p = 0.0090'
for sentence,expect in [(base,'consistent'),(base.replace('0.0090','0.8'),'inconsistent'),
 (base.replace('0.5','0.2'),'not_checkable'),(base.replace('= 2','= 6'),'not_checkable'),
 ('single-sided '+base,'not_checkable'),('bootstrap '+base,'not_checkable'),
 ('group A '+base.replace('with','with group B'),'not_checkable'),
 (base.replace('with','at 48 h'),'not_checkable'),(base+'%','not_checkable'),
 (base.replace(', p','; p'),'not_checkable'),(base.replace('with','and estimate = 2 with'),'not_checkable'),
 (base.replace(', p',' and 95% CI [0.5, 3.5], p'),'not_checkable'),
 (base.replace('with','with a two-sided'),'consistent')]:
 rows=_check_sentence(sentence,{'paragraph_id':'P'})
 passed.append(len(rows)==1 and rows[0]['verdict']==expect)
print(sum(passed),"/",len(passed),"failed",[i for i,v in enumerate(passed) if not v]);sys.exit(not all(passed))
