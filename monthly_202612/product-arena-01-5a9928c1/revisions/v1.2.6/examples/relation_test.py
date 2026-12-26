import tempfile,subprocess,json,sys,os
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'g.tsv').write_text('Test\tTest\tT\t\n')
 for src,tgt,valid in [('p < 0.05','p > 0.05',False),('p ≤ 0.05','p <= 0.05',True),('p ≥ 0.1','p > 0.1',False),('A 10 ± 2','A 2 ± 10',False),('A 10 ± 2','A 10 ± 2',True),('10 ± 2, 15 ± 3','15 ± 3, 10 ± 2',True),('10 ± 2, 15 ± 3','10 ± 3, 15 ± 2',False),('Fig. 3','图 3，图 4',False),('Fig. 3A','图 3a',True),('n > 5','n 5',False),('p < 0.01','p < 0.01',True),('dup','dup',False),('blank','blank',False),('missing','missing',False)]:
  row=dict(id='A',source='Test '+src,target='Test '+tgt)
  if src=='blank':row['source']=''
  if src=='missing':row.pop('id')
  (d/'b.json').write_text(json.dumps([row,row] if src=='dup' else [row]))
  p=subprocess.run([sys.executable,root/'scripts/term_consistency.py','--glossary',d/'g.tsv','--bilingual',d/'b.json','--out',d/'result.json'],capture_output=True)
  ok.append(p.returncode==int(not valid) and (json.loads((d/'result.json').read_text())['verdict']=='pass')==valid)
print(sum(ok),len(ok),[i for i,v in enumerate(ok) if not v]);sys.exit(not all(ok))
