from pathlib import Path
import tempfile,sys,json,subprocess as sp,os,csv

cases=[
('grid_valid','20,60,2','44','℃','3000','',('ok','B',44)),
('grid_select','20,60,2','45','℃','3000','方案C：温度=54 ℃，转速=9000 rpm',('ok','C',54)),
('grid_single','20,60,2','45','℃','3000','',('partial',None,40)),
('bad_unit','20,60,2','44','K','3000','',('partial',None,40)),
('bad_budget','20,60,2','44','℃','419','',('blocked',None,None)),
('exact_budget','20,60,2','44','℃','420','',('partial','B',44)),
('exact_round','20,60,2','44','℃','1680','',('ok','B',44)),
('decimal','0.1,0.7,0.2','0.3','℃','3000','',('ok','B',0.3)),
('grid_mid','0,7,4','7','℃','3000','',('partial',None,4)),
('grid_zero','20,60,0','44','℃','3000','',('blocked',None,None)),
('inverted','60,20,2','44','℃','3000','',('blocked',None,None)),
('no_intersection','20,60,2','44','℃','3000','温度,70,80,2,℃',('blocked',None,None)),
('clash_grids','20,60,2','44','℃','3000','温度,21,59,2,℃',('blocked',None,None)),
('shared_grid','20,60,2','44','℃','3000','温度,21,59,3,℃\n方案C：温度=48 ℃，转速=9000 rpm',('ok','C',48)),
('unknown','20,60,2','44','℃','3000','附件未定义',('partial',None,40)),
('missing','20,60,2','44','℃','3000','缺转速',('partial',None,40)),
('negative_step','20,60,-2','44','℃','3000','',('blocked',None,None)),
('overspend_mid','20,60,2','81','℃','3000','',('partial',None,40))]
def run(root,c,here):
 idx=c[0]
 tgt=here/'runs'/root.parent.name/root.name/idx
 inp,out,w=(tgt/k for k in ['input','out','work'])
 inp.mkdir(parents=True);out.mkdir();w.mkdir()
 base=[sys.executable,str(root/'scripts/run_case.py'),'--work',str(w)]
 name,dom,v,u,b,extra,expected=c
 ds='参数,最小,最大,步进,单位\n温度,'+dom+',℃\n转速,2000,10000,500,rpm\n'
 ps='方案B：温度='+v+' '+u+('' if extra=='缺转速' else '，转速=6000 rpm')+('，风速=10 rpm' if extra=='附件未定义' else '')+'\n'
 for s in extra.splitlines():
  if s.startswith('温度,'):ds+=s+'\n'
  if s.startswith('方案'):ps+=s+'\n'
 (inp/'domains.csv').write_text(ds);(inp/'plans.md').write_text(ps)
 (inp/'price.md').write_text('单价 120 元/次；每轮机时 1.5 h；机时费 200 元/小时；预算 '+b+' 元\n')
 (inp/'case.json').write_text(json.dumps(dict(case_id=idx,materials=['domains.csv','plans.md','price.md'],output_contract=['recommendation','parameter_plan','feasible_domain','cost_model','search_plan','validation'])))
 base+=['--case',str(inp/'case.json'),'--materials',str(inp),'--out',str(out)]
 p=sp.run(base,cwd=tgt,capture_output=True,text=True,timeout=40,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
 (tgt/'log').write_text(p.stdout+p.stderr)
 res=json.loads((out/'result.json').read_text())
 rec=res['recommendation']
 rows=rec.get('settings') or []
 measured=(res['status'],rec.get('plan_id'),next((x['suggested'] for x in rows if x['parameter']=='温度'),None))
 ok=measured==expected and res['cost_model'].get('estimated_cost_per_run')==420 and 'CHECK_FAIL' not in p.stdout
 assert (out/'optimization_report.md').is_file() and (out/'parameter_plan.csv').is_file(),idx
 csvrows=list(csv.DictReader((out/'parameter_plan.csv').open()))
 assert all(x['evidence'].startswith('domains.csv:L') for x in csvrows),idx
 assert len(csvrows)==len(rows) and (all(float(r['suggested'])==q['suggested'] for r,q in zip(csvrows,rows))),idx
 assert res['parameter_plan']==rows,idx
 spn=res['search_plan']; assert spn['max_rounds']*spn['batch_per_round']*420<=int(b),idx
 if idx=='exact_budget':
  assert spn['budget_run_cap']==1 and spn['total_runs_cap']==0 and spn['max_rounds']==0
  assert res['cost_model']['search_cost_cap']==0 and '不足最小一整轮' in res['limits']
 if idx=='exact_round':
  assert spn['total_runs_cap']==4 and spn['max_rounds']==1 and res['cost_model']['search_cost_cap']==1680
 if expected[0]=='blocked':assert not spn['initial_points'] and res['limits'] and not rows,idx
 return {'name':idx,'ok':ok and p.returncode==0,'actual':measured,'expected':expected}
if __name__ == '__main__':
 root=Path(__file__).resolve().parents[1]
 with tempfile.TemporaryDirectory() as td:
  results=[run(root,c,Path(td)) for c in cases]
 for x in results:
  if not x['ok']: print(x)
 print(sum(x['ok'] for x in results), '/', len(cases))
 if not all(x['ok'] for x in results):sys.exit(1)
