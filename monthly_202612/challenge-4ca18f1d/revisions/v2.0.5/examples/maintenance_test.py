from pathlib import Path
import sys,json,os,copy
r=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(r/'scripts'))
import run_cases as m
sources={'a':{'work_id':'W','state':'read'},'b':{'work_id':'W','state':'read'},'c':{'work_id':'X','state':'read'},'d':{'work_id':'W','state':'missing'},'e':{'work_id':'','state':'read'},'f':{'work_id':'','state':'read'}}
checks=[]
for ids,want in [(['a','b'],True),(['a'],False),(['a','a'],False),(['a','c'],False),(['a','d'],False),(['e','f'],False),(['x','y'],False)]:
 a=m.maintenance(dict(id='t',action='dedup_sources',source_ids=ids),[],{},sources)
 checks.append((a['status']=='applied')==want)
case=m.read(r/'cases/C03/input.json')
old=m.indexed(case['old'],'term_id')
terms=m.read(r/'records/C03/terms.json')
req=case['requests'][1]
rec=m.maintenance(req,terms,old,sources)
checks.append(rec['status']=='applied')
t=next(t for t in terms if t['term_id']==req['into_id'])
checks.append(t['alias_evidence_ids'][old[req['from_id']]['term_zh']] in rec['evidence_ids'])
old[req['from_id']]['topic']='different'
checks.append(m.maintenance(req,terms,old,sources)['status']=='pending')
print(sum(checks),len(checks),checks);sys.exit(not all(checks))
