"""Exercise the CLI and re-read the exported judgement table."""
import csv,sys,subprocess,shutil,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
bad=[]
for case in ['normal','spaces','line','page','invented','wrong_line','page_zero','duplicate','other','wrong_sign','short_number','file']:
 with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp); inp=d/'in';out=d/'out'
    shutil.copytree(root/'examples/fixture',inp)
    path=inp/'appraisals.csv'
    with path.open() as f: rows=list(csv.DictReader(f))
    a=rows[0]; paper=inp/'paper.md'
    if case=='spaces':a['quote']=a['quote'].replace(' ','   ')
    if case=='line':a['evidence_locator']='line:7'
    if case=='page':a['evidence_locator']='page:4'
    if case=='invented':a['quote']='invented content'
    if case=='wrong_line':a['evidence_locator']='line:8'
    if case=='page_zero':a['evidence_locator']='page:0'
    if case=='duplicate':paper.write_text(paper.read_text()+'\n## Page 2\nAmbiguity\n')
    if case=='other':a['quote']=rows[2]['quote']
    if case in ('wrong_sign','short_number'):
        a['quote']='30%'
        paper.write_text(paper.read_text().replace('central computer','central computer '+('-30%' if case=='wrong_sign' else '130%')))
    if case=='file':a['evidence_file']='absent.md'
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=a.keys());w.writeheader();w.writerows(rows)
    p=subprocess.run([sys.executable,root/'scripts/quality_appraise.py','--input',inp,'--case',inp/'case.json','--out',out],capture_output=True)
    with (out/'appraisal.csv').open() as f: result=list(csv.DictReader(f))
    ok=case in ['normal','spaces','line']
    if len(result)!=11 or any(result[0][k]!=str(ok) for k in ('evidence_ok','included_in_summary')) or result[2]['included_in_summary']!='True':bad.append(case)
print(12-len(bad),'/ 12',bad)
sys.exit(int(bool(bad)))
