import tempfile,subprocess,json,sys,os
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'g.tsv').write_text('Test\tTest\tT\t\n')
 for src,tgt,valid in [
 (r'\cite{A} and \cite{A}',r'\cite{A}',False),
 (r'\cite{A} and \cite{A}',r'\citep{A}，\citep{A}',True),
 (r'\cite{A,B}',r'\citep{A}\citep{B}',True),
 ('Group A: 18%, Group B: 12%','A组为12%，B组为18%',False),
 ('Group A: 18%, Group B: 12%','B组为12%，A组为18%',True),
 ('arm A was 7, arm B was 5','A组为5，B组为7',False),
 ('arm A was 7, arm B was 5','A组为7，B组为5',True),
 (r'\citep{Alpha}',r'\citep{Beta}',False),
 (r'\citep[see][p. 4]{Alpha}',r'\citep[see][p. 4]{Alpha}',True),
 (r'\cite{Alpha}',r'\cite{alpha}',False),
 (r'\cite{Alpha}',r'\cite{Alpha,New}',False),
 (r'\parencite{A,B}',r'\citep{B,A}',True),
 (r'\textcite{A,B}',r'\citep{B}',False),
 (r'\autocite{A}',r'\autocite{A}',True)]:
  row=dict(id='A',source='Test '+src,target='Test '+tgt)
  if src=='blank':row['source']=''
  if src=='missing':row.pop('id')
  (d/'b.json').write_text(json.dumps([row,row] if src=='dup' else [row]))
  p=subprocess.run([sys.executable,root/'scripts/term_consistency.py','--glossary',d/'g.tsv','--bilingual',d/'b.json','--out',d/'result.json'],capture_output=True)
  ok.append(p.returncode==int(not valid) and (json.loads((d/'result.json').read_text())['verdict']=='pass')==valid)
print(sum(ok),len(ok),[i for i,v in enumerate(ok) if not v]);sys.exit(not all(ok))
