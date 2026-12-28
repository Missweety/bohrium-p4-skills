#!/usr/bin/env python3
"""Budget accounting and objective-direction tests through real run_case."""
from pathlib import Path
import argparse,json,subprocess as sp,sys,tempfile
import selftest as fixture
ROOT=Path(__file__).resolve().parents[1]
CASES=[
 ('standard_budget',3000,'','ok',7,6,2520.0,'unconfigured'),
 ('tight_budget',1500,'','partial',3,0,0.0,'unconfigured'),
 ('minimum_round',1680,'','ok',4,4,1680.0,'unconfigured'),
 ('below_single_run',400,'','blocked',0,0,0.0,'unconfigured'),
 ('no_budget',None,'','ok',None,42,17640.0,'unconfigured'),
 ('maximize_yield',3000,'Optimization objective: maximize yield.','ok',7,6,2520.0,'maximize'),
 ('minimize_purity',3000,'Optimization objective: minimize impurity.','ok',7,6,2520.0,'minimize'),
 ('conflicting_objectives',3000,'Optimization objective: maximize yield. Another objective: minimize impurity.','partial',7,6,2520.0,'conflict'),
]

def run(skill,label,artifacts):
 details=[]
 for name,budget,objective,expected_status,expected_cap,expected_runs,expected_cost,expected_direction in CASES:
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);inp,out,work=(root/x for x in ('input','out','work'));inp.mkdir();out.mkdir();work.mkdir()
   (inp/'case.json').write_text(json.dumps(fixture.CASE));(inp/'domains.csv').write_text(fixture.DOMAINS)
   (inp/'plans.md').write_text(fixture.PLANS+'\n'+objective+'\n')
   price=fixture.PRICE if budget is not None else '单价 120 元/次；每轮机时 1.5 h；机时费 200 元/小时\n'
   if budget is not None:price=price.replace('预算 3000 元','预算 %s 元'%budget)
   (inp/'price.md').write_text(price)
   proc=sp.run([sys.executable,'-B',skill/'scripts/run_case.py','--case',inp/'case.json','--materials',inp,'--work',work,'--out',out],capture_output=True,text=True,timeout=60)
   result=json.loads((out/'result.json').read_text());search=result.get('search_plan') or {};cost=result.get('cost_model') or {};obj=search.get('objective') or {}
   actual_runs=search.get('total_runs_cap');actual_cost=cost.get('search_cost_cap')
   formula_runs=(search.get('batch_per_round',0)+search.get('control_points_per_round',0))*search.get('replicates_per_point',0)*search.get('max_rounds',0)
   ok=(proc.returncode==0 and result.get('status')==expected_status and search.get('budget_run_cap')==expected_cap
       and actual_runs==expected_runs and actual_cost==expected_cost and actual_runs==formula_runs
       and actual_cost is not None and actual_cost<=(budget if budget is not None else float('inf')))
   if expected_direction in {'maximize','minimize'}:ok=ok and obj.get('direction')==expected_direction and search.get('response_based_selection_enabled') is True
   elif expected_direction=='conflict':ok=ok and obj.get('status')=='conflict' and search.get('response_based_selection_enabled') is False
   else:ok=ok and obj.get('status')=='unconfigured' and search.get('response_based_selection_enabled') is False
   ok=ok and len(search.get('evaluation_ledger_fields') or [])>=8 and bool(search.get('duplicate_policy')) and bool(search.get('failure_policy'))
   details.append({'case':name,'pass':ok,'status':result.get('status'),'runs':actual_runs,'cost':actual_cost,'objective':obj,'rounds':search.get('max_rounds'),'batch':search.get('batch_per_round')})
   dest=artifacts/label/name;dest.mkdir(parents=True,exist_ok=True);(dest/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf-8');(dest/'stdout.txt').write_text(proc.stdout+proc.stderr,encoding='utf-8')
 failed=[d['case'] for d in details if not d['pass']];report={'label':label,'passed':len(details)-len(failed),'total':len(details),'failed':failed,'cases':details}
 artifacts.mkdir(parents=True,exist_ok=True);(artifacts/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8');print(label,'%d/%d'%(report['passed'],report['total']),'failed:',failed);return int(bool(failed))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--skill-dir',type=Path,default=ROOT);ap.add_argument('--label',default='candidate');ap.add_argument('--artifacts',type=Path,default=ROOT/'artifacts/budget_objective');a=ap.parse_args();raise SystemExit(run(a.skill_dir.resolve(),a.label,a.artifacts.resolve()))
