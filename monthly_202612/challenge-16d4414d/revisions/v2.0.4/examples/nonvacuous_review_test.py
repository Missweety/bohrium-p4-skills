#!/usr/bin/env python3
import json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve();checks=[]
def check(name,ok,detail=''):checks.append(bool(ok));print(('PASS ' if ok else 'FAIL ')+name,detail)
with tempfile.TemporaryDirectory(prefix='review-nonvacuous-') as tmp:
 tmp=Path(tmp);src=tmp/'src';src.mkdir();(src/'paper.md').write_text('A claim with direct support.\n',encoding='utf-8')
 index=tmp/'index.json';entry=ROOT/'scripts/evidence.py'
 subprocess.run([sys.executable,str(entry),'extract','--input',str(src),'--out',str(index)],capture_output=True,check=True)
 empty=tmp/'empty.json';empty.write_text(json.dumps({'findings':[]}),encoding='utf-8');out=tmp/'empty-check.json'
 p=subprocess.run([sys.executable,str(entry),'verify','--index',str(index),'--review',str(empty),'--out',str(out)],capture_output=True,text=True)
 result=json.loads(out.read_text()) if out.exists() else {}
 check('空 findings 不得验证成功',p.returncode==1 and result.get('status')=='invalid',{'rc':p.returncode,'result':result})
 review=tmp/'review.json';review.write_text(json.dumps({'findings':[{'id':'F1','claim_quote':'A claim with direct support.','claim_location':{'file':'paper.md','line':1},'evidence_quote':'A claim with direct support.','evidence_location':{'file':'paper.md','line':1}}]}),encoding='utf-8');out2=tmp/'valid-check.json'
 p=subprocess.run([sys.executable,str(entry),'verify','--index',str(index),'--review',str(review),'--out',str(out2)],capture_output=True,text=True)
 result=json.loads(out2.read_text()) if out2.exists() else {}
 check('有效非空审查仍通过',p.returncode==0 and result.get('status')=='ok',{'rc':p.returncode,'result':result})
print('SUMMARY %d/%d'%(sum(checks),len(checks)));sys.exit(0 if all(checks) else 1)
