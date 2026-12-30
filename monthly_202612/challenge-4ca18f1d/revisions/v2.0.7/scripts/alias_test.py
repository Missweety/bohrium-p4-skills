from pathlib import Path
import subprocess,json,tempfile,sys
r=Path(__file__).resolve().parents[1]
bad=[]
tests=[('base',['QCNN'],{},True),('false',['Imaginary CNN'],{},True),('empty',[],{},True),('typed','QCNN',{},False),('spaces',[' '],{},False),('duplicate',['CNN','CNN'],{},False),('foreign',['QCNN'],{'QCNN':'en-qcnn'},False),('mixed',['QCNN',None],{},False)]
for name,aliases,links,valid in tests:
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp);p=json.loads((r/'records/curator-proposals.json').read_text());x=p[0];x.update(aliases=aliases,alias_evidence_ids=links)
  (d/'p.json').write_text(json.dumps(p))
  a=subprocess.run([sys.executable,'-B',r/'scripts/run_cases.py','--input',r/'cases/C01/input.json','--proposals',d/'p.json','--out',d],capture_output=True,timeout=15)
  if a.returncode:bad.append(name);continue
  rows=[t for t in json.loads((d/'terms.json').read_text()) if t['topic']==x['topic']]
  pending=json.loads((d/'pending.json').read_text())
  ok=(len(rows)==1 and rows[0]['aliases']==[] and rows[0].get('unverified_aliases',[])==aliases if valid else not rows and any(t['topic']==x['topic'] for t in pending))
  if not ok:bad.append(name)
print(len(tests)-len(bad),len(tests),bad)
sys.exit(bool(bad))
