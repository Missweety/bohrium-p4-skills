import json,os,sys,subprocess,tempfile
from pathlib import Path
script=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts/evidence.py'
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);src=p/'src';src.mkdir();(src/'p.md').write_text('Observation A.\nResult B.')
 idx=p/'index';rev=p/'review';out=p/'out'
 subprocess.run([sys.executable,script,'extract','--input',src,'--out',idx],check=True)
 original=idx.read_text();bad=[]
 for case in ['valid','conflicting','boolean','floating','modified','unsigned','duplicate']:
  x=json.loads(original);doc=x['documents'][0];loc={'file':'p.md','line':1};q='Observation A.'
  if case=='conflicting':loc['page']=99
  if case=='boolean':loc['line']=True
  if case=='floating':loc['line']=1.0
  if case=='modified':q='Changed.';doc['units'][0]['text']=q
  if case=='unsigned':del doc['sha256']
  if case=='duplicate':x['documents'].append(doc)
  idx.write_text(json.dumps(x));rev.write_text(json.dumps({'findings':[{'id':'1','claim_quote':q,'claim_location':loc,'evidence_quote':'Result B.','evidence_location':{'file':'p.md','line':2}}]}))
  r=subprocess.run([sys.executable,script,'verify','--index',idx,'--review',rev,'--out',out],capture_output=True)
  if (r.returncode,json.loads(out.read_text())['status']) not in ([(0,'ok')] if case=='valid' else [(1,'invalid'),(1,'mismatch')]):bad.append(case)
 print(7-len(bad),'/ 7',bad);sys.exit(bool(bad))
