#!/usr/bin/env python3
import json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve();checks=[]
def check(name,ok,detail=''):checks.append(bool(ok));print(('PASS ' if ok else 'FAIL ')+name,detail)
with tempfile.TemporaryDirectory(prefix='translation-counts-') as tmp:
 tmp=Path(tmp);(tmp/'glossary.tsv').write_text('Groups\tGroups\tG\t\n',encoding='utf-8')
 data={'segments':[{'id':'S1','source':'Groups had 5 and 5 participants.','target':'Groups had 5 participants.'}]};(tmp/'bilingual.json').write_text(json.dumps(data),encoding='utf-8');out=tmp/'check.json'
 p=subprocess.run([sys.executable,str(ROOT/'scripts/term_consistency.py'),'--glossary',str(tmp/'glossary.tsv'),'--bilingual',str(tmp/'bilingual.json'),'--out',str(out)],capture_output=True,text=True)
 r=json.loads(out.read_text()) if out.exists() else {}
 check('重复数值缺失按出现次数识别',p.returncode==1 and r.get('counts',{}).get('numbers_missing')==1,{'rc':p.returncode,'result':r})
 data['segments'][0]['target']='Groups had 5 and 5 participants.';(tmp/'bilingual.json').write_text(json.dumps(data),encoding='utf-8')
 p=subprocess.run([sys.executable,str(ROOT/'scripts/term_consistency.py'),'--glossary',str(tmp/'glossary.tsv'),'--bilingual',str(tmp/'bilingual.json'),'--out',str(out)],capture_output=True,text=True)
 r=json.loads(out.read_text()) if out.exists() else {}
 check('重复次数一致时仍通过',p.returncode==0 and r.get('verdict')=='pass',{'rc':p.returncode,'result':r})
print('SUMMARY %d/%d'%(sum(checks),len(checks)));sys.exit(0 if all(checks) else 1)
