from pathlib import Path
import sys,os,json,tempfile,subprocess
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/"scripts"))
from rank import norm_doi
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);m=d/'input';m.mkdir()
 (m/'records.csv').write_text('title,doi,abstract\nLens study,10.1234/a,lens\nLens study,10.1234/b,lens\nLens report,10.1234/c,lens\n')
 known=['Lens study','10.1234/a','https://doi.org/10.1234/A',dict(title='Lens report',doi='broken'),'Lens report',{},'10.1234/missing']
 ok=[not norm_doi("10.1234/a;10.1234/b"),not norm_doi("10.1234/a,10.1234/b"),norm_doi("10.1234/a;b")=="10.1234/a;b"]
 for k in [5,0,1.5,True]:
  (m/'case.json').write_text(json.dumps(dict(case_id='identity',concepts=[['lens']],known_relevant=known,k=k)))
  subprocess.run([sys.executable,root/'scripts/run_case.py','--out',d/'out','--case',m/'case.json','--materials',m,'--work',d/'work'],capture_output=True,check=True)
  a=json.loads((d/'work/draft.json').read_text());r=a['recall_check']
  ok.append(r['k']==(5 if k==5 else 10) and (k==5 or any('非法 k' in x for x in a['uncertainty'])))
  if k==5:
   reasons={x['reason'] for x in r['missed']}
   ok.extend([r['known_total']==7,r['hit_at_k']==3,r['recall_at_k']==0.429,r.get('unresolved_count')==3,r.get('repeated_known_indices')==[[1,2]],r.get('distinct_resolved_total')==3,r.get('distinct_resolved_hits')==2,'invalid_known_doi' in reasons,'ambiguous_title_requires_identifier' in reasons,'missing_known_identity' in reasons,'not_in_corpus' in reasons])
 print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
