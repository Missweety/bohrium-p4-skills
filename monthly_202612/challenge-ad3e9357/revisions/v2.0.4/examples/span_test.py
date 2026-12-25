import json,os,sys,subprocess,tempfile
from pathlib import Path
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))
patent=(root/'scripts/source_index.py').exists()
script=root/'scripts'/('source_index.py' if patent else 'evidence.py')
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);src=d/'docs';src.mkdir();f=src/'source.md'
 f.write_text('US12345B2 inactive: 15.2%, −12 mg, 1,250 cases. Next: active.')
 idx=d/'index';rev=d/'review';out=d/'out'
 subprocess.run([sys.executable,script,'extract','--input',src,'--out',idx],check=True,capture_output=True)
 original=idx.read_text();bad=[]
 cases=[('15.2%',True),('5.2%',False),('15',False),('15.2',False),('12 mg',False),('250 cases',False),('active:',False),('active',True),('12345',False),('US12345B2',True),('1,250 cases',True),('−12 mg',True)]
 if patent:cases.extend([('altered',False),('duplicate',False),('empty',False)])
 for q,expected in cases:
  x=json.loads(original)
  if patent:
   rec=x['files'][0];block=rec['content'][0]
   if q=='altered':block['text']='altered'
   if q=='duplicate':x['files'].append(rec);q='inactive'
   review=[] if q=='empty' else [{'file':f.name,'locator':block['locator'],'quote':q}]
  else:
   loc={'file':f.name,'line':1}
   review={'findings':[{'id':'A','claim_location':loc,'claim_quote':q,'evidence_location':loc,'evidence_quote':'inactive'}]}
  idx.write_text(json.dumps(x));rev.write_text(json.dumps(review))
  r=subprocess.run([sys.executable,script,'verify','--index',idx,'--claims' if patent else '--review',rev,'--out',out],capture_output=True)
  result=json.loads(out.read_text())
  if r.returncode!=int(not expected) or (expected and not (result.get('verified')==1 if patent else result.get('status')=='ok')) or r.stderr:bad.append(q)
 print(len(cases)-len(bad),len(cases),bad);sys.exit(bool(bad))
