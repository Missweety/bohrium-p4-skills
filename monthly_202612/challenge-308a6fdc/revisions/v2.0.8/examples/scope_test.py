import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
passed=[]
from evidence_semantics import audit_support
for anchor,claim,text,valid in [
 ('T1','T1','T10',False),('T1','T11','T1',False),('T1','T1','Trial T1.',True),
 ('4 h','4 h','24 h',False),('arm A','arm A','arm AB',False),('adult','adult','adults',False),
 ('','response increases','response decreases',False),
 ('','effect in vivo','effect in vitro',False),('','体内活性','体外活性',False),
 ('','at least 12 trials','at most 12 trials',False),('','12 trials','up to 12 trials',False),
 ('','significant response','non-significant response',False),
 ('','in vitro at least 12','in vitro at least 12',True),('','上调','上调',True),
 ('','not significant','not significant',True),('研究甲','研究甲的结果','研究甲的结果',True)]:
 passed.append((not audit_support(dict(claim=claim,subject=anchor),text))==valid)
print(sum(passed),"/",len(passed),"failed",[i for i,v in enumerate(passed) if not v]);sys.exit(not all(passed))
