import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)
 (p/'corpus').write_text('===== FILE: dir/a.md =====\nHeading\nThis observation\nhas two lines.\nLast line of the file.\n')
 for loc,src,expected in [('L2-3','dir/a.md',True),('L2-L3','a.md',True),('L2–L3','a.md',True),('L2','a.md',False),('L1-2','a.md',False),('L2-9','a.md',False),('L2-L1','a.md',False),('L0-3','a.md',False),('L2-','a.md',False),('L2-L3','',False),('L2-L3','../dir/a.md',False),('','dir/a.md',False),('L1-L4','dir/a.md',True)]:
  (p/'ev').write_text(json.dumps([dict(source_path=src,locator=loc,quote='This observation has two lines.')]))
  a=subprocess.run([sys.executable,root/'scripts/quote_check.py','--corpus',p/'corpus','--evidence',p/'ev','--out',p/'out'],capture_output=True)
  r=json.loads((p/'out').read_text())['results'][0]
  ok.append(a.returncode==int(not expected) and (r['status']=='ok')==expected)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
