import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)
 (p/'corpus').write_text('===== FILE: a.md =====\nTrial response 0 mg.\nTrial response 1 mg.')
 for ids,want in [(('',''),False),(('G',''),False),(('','G'),False),(('G','H'),False),(('G','G'),True)]:
  ev=[dict(source_path='a.md',locator='L'+str(i+1),quote='Trial response %s mg.'%i,claim='Trial response %s mg.'%i,value=i,unit='mg',subject='Trial',metric='response',fact_key='X',evidence_schema_version=2,conflict_group=g) for i,g in enumerate(ids)]
  (p/'ev').write_text(json.dumps(ev))
  a=subprocess.run([sys.executable,root/'scripts/quote_check.py','--corpus',p/'corpus','--evidence',p/'ev','--out',p/'out'],capture_output=True)
  ok.append(a.returncode==int(not want))
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
