from pathlib import Path
import json,tempfile,subprocess,os,sys
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);m=d/'input';m.mkdir()
 (m/'records.csv').write_text('title,doi,abstract\nCell study,10.1234/a,cell\nCell study,10.1234/b,cell\nOther,10.1234/c,unrelated\n')
 known=[{'title':'Cell study','doi':'10.1234/x'},'https://doi.org/10.1234/A','10.1234/b','10.1234/c']
 (m/'case.json').write_text(json.dumps({'case_id':'identity','concepts':[['cell']],'known_relevant':known,'k':5}))
 subprocess.run([sys.executable,root/'scripts/run_case.py','--out',d/'out','--case',m/'case.json','--materials',m,'--work',d/'work'],check=True,capture_output=True)
 a=json.loads((d/'work/draft.json').read_text());r=a['recall_check']
 tests=[r['known_total']==4,r['hit_at_k']==2,r['recall_at_k']==0.5,len(r['missed'])==2,any(x['reason']=='title_only_doi_unconfirmed' for x in r['missed']),any(x['reason']=='excluded_by_relevance' for x in r['missed']),a['stability_check']['weight_variants']==[1,1,1]]
 print(sum(tests),'/',len(tests),tests);sys.exit(not all(tests))
