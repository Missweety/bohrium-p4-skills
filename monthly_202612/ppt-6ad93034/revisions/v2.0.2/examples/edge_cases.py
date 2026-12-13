"""Synthetic, isolated evidence checks through the audit CLI."""
from pathlib import Path
import subprocess,sys,json,tempfile
root=Path(__file__).resolve().parents[1]
doc={'text':'Dose decreased by − 2.5 mg. Count 130 patients. Alpha.\fIndependent second page report.',
     'units':[{'id':'sec.1','page_start':1,'page_end':1,'text':'Two columns joined in reading order.'},
              {'id':'sec.2','page_start':2,'page_end':2,'text':'Independent second page report.'}]}
cases=[
('valid','p.1','Alpha',None,True),
('short_wrong','p.1','Beta',None,False),
('long_wrong','p.1','Independent second page report.',None,False),
('columns','p.1/sec.1','Two columns joined in reading order.',None,True),
('wrong_sec','p.1/sec.2','Independent second page report.',None,False),
('unlocated_ok','','Alpha',None,True),
('unlocated_bad','','Fabricated text not present.',None,False),
('bad_locator','unknown','Alpha',None,False),
('bad_page','p.7','Alpha',None,False),
('signed','p.1','Dose decreased by − 2.5 mg.','-2.5',True),
('lost_sign','p.1','Dose decreased by − 2.5 mg.','2.5',False),
('lost_decimal','p.1','Dose decreased by − 2.5 mg.','25',False),
('fragment','p.1','Count 130 patients.','30',False),
('count','p.1','Count 130 patients.','130',True),
('reported_empty','p.1','',None,False)]
failed=[]
for name,anchor,quote,value,expected in cases:
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)
  item=dict(anchor=anchor,quote=quote,status='reported')
  if value is not None:item['value']=value
  (p/'result.json').write_text(json.dumps({'evidence':[item]}))
  (p/'doc.json').write_text(json.dumps(doc))
  args=[sys.executable,str(root/'scripts/audit_result.py'),'--result',str(p/'result.json'),'--doc',str(p/'doc.json'),'--out',str(p/'audit.json')]
  proc=subprocess.run(args,capture_output=True,timeout=20)
  out=json.loads((p/'audit.json').read_text())
  checks={x['id']:x['pass'] for x in out['checks']}
  if all(checks[k] for k in ['A3','A4','A9'])!=expected:failed.append(name)
print(len(cases)-len(failed),'/',len(cases),failed)
sys.exit(bool(failed))
