import os,sys,subprocess,json,tempfile
from pathlib import Path
import selftest as fixture
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/'scripts'))
import param_opt as mod
def obj(line):
 a=mod.parse_objective([('x',[(1,line)])]);return a['status'],a['metric'],a['direction']
checks=[obj('minimize impurity')==('specified','impurity','minimize'),obj('maximize purity')==('specified','purity','maximize'),obj('Maximize Yield; maximize yield')==('specified','yield','maximize')]
for text in ['Do not maximize yield','不要最大化收率','Maximize yield and minimize impurity','最大化产率和纯度','maximize yield or purity']:
 checks.append(obj(text)==('conflict',None,None))
for price,expected in [(fixture.PRICE,'ok'),(fixture.PRICE.replace('3000 元','0.3 万元'),'ok'),(fixture.PRICE+'时长 90 min','ok'),(fixture.PRICE+'时长 1.5 min','blocked'),(fixture.PRICE+'单价 120 元/样本','blocked')]:
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp);inp=d/'input';inp.mkdir();out=d/'out';work=d/'work';out.mkdir();work.mkdir()
  (inp/'case.json').write_text(json.dumps(fixture.CASE));(inp/'domains.csv').write_text(fixture.DOMAINS);(inp/'plans.md').write_text(fixture.PLANS);(inp/'price.md').write_text(price)
  proc=subprocess.run([sys.executable,'-B',root/'scripts/run_case.py','--case',inp/'case.json','--materials',inp,'--work',work,'--out',out],capture_output=True,timeout=30)
  result=json.loads((out/'result.json').read_text());plan=result['search_plan']
  checks.append(result['status']==expected and plan['total_runs_cap']==(6 if expected=='ok' else 0))
print(sum(checks),len(checks),checks);sys.exit(not all(checks))
