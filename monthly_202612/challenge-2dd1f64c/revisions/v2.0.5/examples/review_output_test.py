import json,os,sys,tempfile,subprocess,csv
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);m=d/'input';m.mkdir()
 (m/'records.csv').write_text('title,doi,abstract\nCell study,10.1234/a,cell\nCell study,,cell\nCell study,10.1234/b,cell\n')
 (m/'case.json').write_text(json.dumps({'case_id':'titles','concepts':[['cell']],'k':5}))
 subprocess.run([sys.executable,root/'scripts/run_case.py','--out',d/'out','--case',m/'case.json','--materials',m,'--work',d/'work'],check=True,capture_output=True)
 rows=list(csv.DictReader(next(d.rglob('ranked_candidates.csv')).open(encoding='utf-8-sig')))
 checks=[len(rows)==3,any(not x['doi'] and x['decision']=='maybe' and 'ambiguous_title' in x['reason'] for x in rows),sum(x['decision']=='include' for x in rows)==2]
 print(sum(checks),len(checks),checks);sys.exit(not all(checks))
