"""Synthetic review CLI tests. Inspect the actual updated field and its copy."""
from pathlib import Path
import json,subprocess,sys,tempfile
root=Path(__file__).resolve().parents[1]
A='The measured yield was 130 units.'
B='The measured yield was 97 units.'
doc=dict(text=A+' Signal − 2.5.\f'+B,units=[dict(id='sec.1',text=A),dict(id='sec.2',text=B)])
def ref(q,p='p.1'):
    return dict(quote=q,paragraph_id=p)
def report(q=A,v=130,p='p.1'):
    return dict(status='reported',value=v,**ref(q,p))
def conflict(*refs):
    return dict(status='source_conflict',conflicts=list(refs))
cases=[
 ('exact',report(),True),('section',report(A,130,'p.1/sec.1/sent.1'),True),
 ('signed',report('− 2.5',-2.5),True),('short',report('130'),True),
 ('invented',report('999',999),False),('partial',report('30',30),False),
 ('sign',report('2.5',2.5),False),('wrong_value',report(A,30),False),
 ('wrong_page',report(A,130,'p.2/sec.1'),False),('wrong_unit',report(A,130,'p.1/sec.2'),False),
 ('valid_conflict',conflict(ref(A),ref(B,'p.2')),True),('duplicate',conflict(ref(A),ref(A)),False),
 ('bad_conflict',conflict(ref(A),ref(B)),False),('zero',dict(status='not_reported',value=0),False)]
failed=[]
for name,v,accept in cases:
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        row=dict(field_id='yield',status='extraction_failed',needs_review=True,value=None)
        for filename,obj in [('doc',doc),('verdicts',dict(fields={'yield':v})),('result',dict(fields=[row],parsed=dict(fields=[row])))]:
            (d/filename).write_text(json.dumps(obj))
        a=subprocess.run([sys.executable,'-B',root/'scripts/review_fields.py','--doc',d/'doc','--result',d/'result','--verdicts',d/'verdicts','--out',d/'out','--no-audit'],capture_output=True,text=True,timeout=10)
        data=json.loads((d/'out').read_text())
        field=data['fields'][0]
        good=field==data['parsed']['fields'][0]
        if accept:
            good=good and a.returncode==0 and not field['needs_review'] and field['status']==v['status'] and all(field.get(k)==v.get(k) for k in ('quote','value','conflicts','paragraph_id'))
        else:
            good=good and field==row and 'rejected=1' in a.stdout
        if not good:failed.append(name)
print(len(cases)-len(failed),'/',len(cases),'failed:',failed)
sys.exit(int(bool(failed)))
