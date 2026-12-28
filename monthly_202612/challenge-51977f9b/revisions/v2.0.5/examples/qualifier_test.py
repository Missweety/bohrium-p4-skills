from pathlib import Path
import sys,os
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/'scripts'))
from evidence_semantics import audit_support
s="Trial T1 group A response increased to 18 mg/L at 24 h; Trial T1 group B response decreased to 12 mg/L at 24 h."
a=s.split(';')[0];b=s.split(';')[1].strip()
cases=[(a,s,True),(b,s,True),(a.replace('18','12'),s,False),(a.replace('18','19'),s,False),(a.replace('increased','decreased'),s,False),(a.replace('mg/L','mg'),s,False),(a.replace('18','18.0'),s,True),(a,s.replace('T1 ','T10 '),False),(a,s.replace('group A','group AB'),False),(a,s.replace('response','responses'),False),(a,s.replace('24 h','124 h'),False),(a,s.replace('18 mg','180 mg'),False),(a,s.replace('18 mg','-18 mg'),False),(a,s.replace(';',' whereas'),True),(a.replace('18','12'),s.replace(';',' whereas'),False)]
for sep in [", ",", and ","，","; "]:
 other="group B response did not increase to 12 mg/L at 24 h."
 quote=a+sep+other
 cases.extend([(a,quote,True),(a.replace("18","12"),quote,False),(a.replace("increased","did not increase"),quote,False),(a,a+sep+other.replace("did not","may"),True)])
cases.extend([(a,"Only if calibrated; "+a,False),(a,a+"; preliminary results",False)])
bad=[]
for i,(claim,quote,expect) in enumerate(cases):
 item=dict(claim=claim,evidence_schema_version=2,subject='Trial T1',metric='response',group='group B' if claim==b else 'group A',timepoint='24 h')
 if (not audit_support(item,quote))!=expect:bad.append(i)
print(len(cases)-len(bad),len(cases),bad);sys.exit(bool(bad))
