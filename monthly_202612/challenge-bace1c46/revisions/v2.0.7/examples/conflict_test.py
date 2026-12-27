from pathlib import Path
import json,csv,sys,subprocess,tempfile,shutil
root=Path(__file__).resolve().parents[1];bad=[]
for name in ('unchanged','identical','reverse','conflict','third','invalid'):
 with tempfile.TemporaryDirectory() as t:
    inp=Path(t)/'input';out=Path(t)/'out';shutil.copytree(root/'examples/fixture',inp)
    path=inp/'appraisals.csv'
    with path.open() as f:rows=list(csv.DictReader(f))
    other=dict(rows[0],reviewer='reviewer-b',judgement='low' if name=='identical' else 'high')
    if name=='invalid':other['quote']='missing text'
    if name!='unchanged':rows.insert(0 if name=='reverse' else 1,other)
    if name=='third':rows.insert(2,dict(other))
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    subprocess.run([sys.executable,root/'scripts/quality_appraise.py','--input',inp,'--case',inp/'case.json','--overrides',inp/'overrides.csv','--out',out],capture_output=True)
    with (out/'appraisal.csv').open() as f:rs=list(csv.DictReader(f))
    study=next(x for x in json.loads((out/'appraisal.json').read_text())['studies'] if x['study_id']=='S1')
    pending=name in ('reverse','conflict','third')
    selected=[x for x in rs if x['domain']=='randomization_process' and x['included_in_summary']=='True']
    if len(rs)!=len(rows) or len(selected)!=int(not pending) or (study['overall_source']=='pending_conflict')!=pending or (pending and study['overall']!='unclear'):bad.append(name)
print(6-len(bad),'/ 6',bad)
sys.exit(int(bool(bad)))
