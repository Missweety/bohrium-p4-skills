from pathlib import Path
import sys,os,tempfile,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import run_cases as m
case=m.read(root/'cases/C03/input.json')
old=m.indexed(case['old'],'term_id')
terms=m.read(root/'records/C03/terms.json')
req=case['requests'][0]
term=next(t for t in terms if t['term_id']==req['term_id'])
def run(req,terms,old,want):
 try:ok.append(m.maintenance(req,terms,old,{'a':dict(work_id='W',state='read'),'b':dict(work_id='W',state='read')})['status']==want)
 except Exception:ok.append(False)
run(req,terms,old,'applied')
run(req,terms+[dict(term,term_id='another')],old,'pending')
run(req,terms,{term['term_id']:dict(term,topic='unrelated')},'pending')
run(dict(req,action='add',term_id='other'),terms,{},'pending')
for ids in ['ab',['a','b'],[{},'b'],None,[]]:
 run(dict(id='t',action='dedup_sources',source_ids=ids),terms,old,'applied' if ids==['a','b'] else 'pending')
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
