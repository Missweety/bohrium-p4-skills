import tempfile,subprocess,sys,json,os
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'
tests=[]
with tempfile.TemporaryDirectory() as temp:
 d=Path(temp);q='A traceable observation.'
 (d/'corpus').write_text('===== FILE: a/doc.md =====\n'+q+'\n===== FILE: b/doc.md =====\nIntroduction\n'+q+'\nMore data.')
 def check(src,loc,expect,line=None):
  (d/'ev').write_text(json.dumps([dict(source_path=src,locator=loc,quote=q)]))
  p=subprocess.run([sys.executable,root/'quote_check.py','--evidence',d/'ev','--corpus',d/'corpus','--out',d/'out'],capture_output=True)
  r=json.loads((d/'out').read_text())['results'][0]
  tests.append(r['status']==expect and (line is None or line==r.get('line')))
 check('b/doc.md','L2','ok',2);check('b/doc.md','L2-L3','ok',2);check('b/doc.md','L1','locator_mismatch')
 check('b/doc.md','L2-9','locator_mismatch');check('b/doc.md','L3-2','locator_mismatch')
 check('doc.md','L1','ambiguous_source');check('typo/doc.md','L1','wrong_source');check('a/doc.md','L1','ok',1)
 for year,src,ok in [(2026,'a',True),('2026','a',True),(2027,'a',False),(2026,'',False)]:
  e=dict(id='E',subq='Q',source_path=src,locator='L1',quote=q,year=year)
  (d/'ev').write_text(json.dumps(dict(evidence=[e],subquestions=[dict(id='Q')])))
  p=subprocess.run([sys.executable,root/'evidence_rank.py','--table',d/'ev','--out',d/'rank','--as-of','2026'],capture_output=True)
  tests.append(p.returncode==(0 if ok else 1) and json.loads((d/'rank').read_text())['coverage'][0]['evidence_count']==int(ok))
print(sum(tests),'/',len(tests),tests);sys.exit(not all(tests))
