"""Exercise the quote checker on synthetic files and assert actual output locations."""
import json, sys, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
q='The observed effect remained small.'
a='===== FILE: a.md =====\nIntro\n'+q+'\n'
both=a+'===== FILE: b.md =====\n'+q+'\n'
repeat=a+'Notes\n'+q+'\n'
split=a.replace('effect remained','effect\nremained')
cases=[
 ('exact',a,'a.md','L2',2),('wrong',a,'a.md','L1',None),
 ('out',a,'a.md','L9',None),('zero',a,'a.md','L0',None),
 ('inverted',a,'a.md','L2-L1',None),('repeat',repeat,'a.md','L4',4),
 ('both',both,'','',None),('bound',both,'b.md','L1',1),
 ('ambiguous',both,'','L2',None),('split',split,'a.md','L2-L3',2),
 ('truncated',split,'a.md','L2-L2',None),('legacy',a,'a.md','p.1 para 1',2),
 ('fabricated',a,'c.md','L2',None),('unbound',a,'','',2)]
bad=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 for name,raw,source,loc,line in cases:
  (d/'c').write_text(raw)
  (d/'e').write_text(json.dumps([dict(claim='P001',source_path=source,locator=loc,quote=q)]))
  (d/'r').unlink(missing_ok=True)
  run=subprocess.run([sys.executable,'-B',root/'scripts/quote_check.py','--corpus','c','--evidence','e','--out','r'],cwd=d,capture_output=True,timeout=10)
  result=json.loads((d/'r').read_text())
  row=result['results'][0]
  if not (run.returncode==int(line is None) and result['verdict']==('pass' if line else 'review') and
          (row.get('line')==line and (not line or row['resolved_file']==(source or 'a.md')))):bad.append(name)
print(len(cases)-len(bad),len(cases),bad)
sys.exit(bool(bad))
