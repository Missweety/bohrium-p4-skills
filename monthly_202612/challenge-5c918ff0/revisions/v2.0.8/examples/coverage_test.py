from pathlib import Path
import sys,os,tempfile,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import merge_records as m
page={'message':{'items':[{'DOI':'10.1234/a','title':['Title A']},None,{'title':'Record B'},42,{'DOI':'10.1234/c','title':['Title C']}]}}
with tempfile.TemporaryDirectory() as td:
 for ext in ['json','jsonl']:
  p=Path(td)/('page.'+ext)
  p.write_text(json.dumps(page))
  c=m.Collector();m.read_file(str(p),p.name,c)
  prefix='line:1.' if ext=='jsonl' else ''
  loc=lambda i:prefix+'message.items['+str(i)+']'
  ok.extend([len(c.records)==3,[x['_locator'] for x in c.records]==[loc(0),loc(2),loc(4)],{x['locator'] for x in c.issues if x['code']=='native_record_unmapped'}=={loc(1),loc(3)},any(x['code']=='native_record_fallback' and x['locator']==loc(2) for x in c.issues),all(x['_file']==p.name for x in c.records) and bool(c.records)])
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
