"""Synthetic supplemental search logs; read the actual CLI output."""
from pathlib import Path
import json,os,sys,subprocess,tempfile
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
checks=[]
def run(lines,ids=('R1','R2'),hids=('X1',)):
 with tempfile.TemporaryDirectory() as t:
  d=Path(t)
  case={'case_id':'supplement','reference_set':[dict(ref_id=k,title='Alpha' if i==0 else 'Beta',year='2020',authors='John Smith') for i,k in enumerate(ids)],'hits':[dict(record_id=k,title='Unrelated',year='2022',authors='Jane Doe') for k in hids]}
  (d/'case.json').write_text(json.dumps(case))
  (d/'log.csv').write_text('miss_category,proposed_query,executed,new_hits,yield,screened,recovers_ref_ids\n'+lines)
  p=subprocess.run([sys.executable,root/'scripts/coverage_audit.py','--input',d,'--case',d/'case.json','--supplements',d/'log.csv','--out',d/'out'],capture_output=True)
  out=d/'out'
  if p.returncode==1:
   return json.loads((out/'result.json').read_text()).get('status')
  return json.loads((out/'audit.json').read_text())
def supp(lines):return run(lines)['supplemental_search']
for line in ['2,1,3,R1','1,2,3,R1','1,1,0,R1','1,-1,3,R1','2,2,4,R1','1,1,2,R9','1,1,2,R1;R2','1,1,3,R1;R1','X1;X2,1,4,R1']:
 s=supp('gap,z,true,'+line+'\n')
 checks.append(all(s.get(k) is None for k in ('residual_misses','marginal_gain','stop_signal')))
s=supp('gap,z,true,1,1,3,R1\ngap,a,true,1,1,2,R1\n')
rounds=[r for r in s['rounds'] if r['executed']]
checks.extend([s['marginal_gain']==0.5,s['residual_misses']==['R2'],[r['proposed_query'] for r in rounds]==['z','a'],[r['recovery_audit'].get('first_recovered_ref_ids') for r in rounds]==[['R1'],[]],s.get('post_search_coverage_rate')==0.5])
checks.append(supp('gap,q,false,1,1,3,R1\n')['residual_misses'] is None)
checks.append(supp('gap,q,true,0,0,3,\n')['stop_signal']=='stop')
checks.append(supp('gap,q,true,2,2,3,R1;R2\n')['residual_misses']==[])
checks.append(run('',('R1','R1'))=='blocked')
checks.append(run('',hids=('X1','X1'))=='blocked')
checks.append(len(set(run('',('','REF-001'))['reference_set']['ref_ids']))==2)
print(sum(checks),len(checks),[i for i,x in enumerate(checks) if not x])
sys.exit(not all(checks))
