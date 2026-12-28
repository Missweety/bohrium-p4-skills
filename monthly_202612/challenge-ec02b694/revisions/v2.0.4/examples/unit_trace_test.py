"""End-to-end unit and provenance tests. Set SKILL_ROOT to compare another release."""
import csv,json,os,subprocess,sys,tempfile
from pathlib import Path
import selftest as fixture
ROOT=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1]))
samples=[
 ('normal','速度,2,10,2,rpm','rpm','ok'),
 ('millimolar','浓度,2,10,2,mM','mM','ok'),
 ('prefix','浓度,2,10,2,M','mM','partial'),
 ('unknown','压力,2,10,2,MPa','psi','partial'),
 ('compound','浓度,2,10,2,mg/mL','mg/mL','ok'),
 ('split','浓度,2,10,2,mg / mL','mg/mL','ok'),
 ('denominator','质量,2,10,2,mg','mg/mL','partial'),
 ('time','时间,2,10,2,min','min','ok'),
 ('mixed_bounds','温度,2 ℃,10 K,2 ℃,℃','℃','blocked'),
 ('mixed_steps','温度,2,10,2 K,℃','℃','blocked'),
 ('inline','温度 2–10 ℃，步进 2 K','℃','blocked'),
 ('equivalent','温度,2 °C,10 ℃,2 ℃,°C','℃','ok'),
 ('micro','体积,2,10,2,μL','µL','ok'),
 ('generic','压力,2,10,2,psi','psi','ok'),
 ('duplicate_names','电压,2,10,2,V','V','trace'),
 ('mixed_symbol','浓度,2 mM,10 mM,2 mM,M','M','blocked'),
 ('budget_trace','电压,2,10,2,V','V','report'),
 ('temp_rate','温度,2,10,2,℃','℃/min','partial'),
 ('rate_ok','速率,2,10,2,°C/min','°C/min','ok'),
 ('mass_prefix','质量,2,10,2,g','gallon','partial'),
 ('imperial','速度,2,10,2,rpm','rps','partial'),
 ('no_unit','指数 2–10 step 2','','ok'),
 ('typed_text','浓度 2–10 mM，步进 2 mM','mM','ok'),
]
def run(name,row,symbol,expected):
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder);inp=base/'input';out=base/'out';work=base/'work'
        (inp/'instrument').mkdir(parents=True);(inp/'request').mkdir()
        files={'instrument/record.txt':row+'\n','request/record.txt':'方案B\n'+row[:2]+'=6 '+symbol+'\n','price.md':fixture.PRICE}
        for path,content in files.items():(inp/path).write_text(content,encoding='utf-8')
        (inp/'case.json').write_text(json.dumps(dict(fixture.CASE,materials=list(files))))
        proc=subprocess.run([sys.executable,'-B',ROOT/'scripts/run_case.py','--case',inp/'case.json','--materials',inp,'--work',work,'--out',out],capture_output=True,text=True,timeout=30)
        data=json.loads((out/'result.json').read_text())
        report=(out/'optimization_report.md').read_text()
        with (out/'parameter_plan.csv').open() as stream:plan=list(csv.DictReader(stream))
        if proc.returncode or 'CHECK_FAIL' in proc.stdout:return False
        if expected=='blocked':return data['status']=='blocked' and not plan and data['search_plan']['total_runs_cap']==0
        if expected=='partial':return data['status']=='partial' and not data['recommendation']['plan_id'] and not data['candidate_evaluation'][0]['feasible']
        if data['status']!='ok' or data['recommendation']['plan_id']!='B' or len(plan)!=1:return False
        if expected=='trace':
            return (plan[0].get('assignment_evidence')=='request/record.txt:L2'
                and plan[0]['evidence']=='instrument/record.txt:L1' and 'request/record.txt:L2' in report
                and any(r['source']=='request/record.txt' and r['line']==2 and '6 V' in r['quote'] for r in data['evidence_map']))
        if expected=='report':
            # 5 grid settings -> one exploratory point + one control, both measured twice.
            return (data['search_plan']['total_runs_cap']==4 and data['cost_model']['search_cost_cap']==4*(120+1.5*200)
                    and '1680' in report and '6.0 小时' in report)
        return plan[0]['unit']==symbol and float(plan[0]['suggested'])==6
if __name__=='__main__':
    failed=[s[0] for s in samples if not run(*s)]
    print(len(samples)-len(failed),len(samples),failed)
    sys.exit(bool(failed))
