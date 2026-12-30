"""Exercise the CLI and re-read the exported judgement table."""
import csv,sys,subprocess,shutil,tempfile
from pathlib import Path
import os
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
bad=[]
cases=[
 ("L7","were not blinded","blinded",False),
 ("L7","were not blinded","not blinded",True),
 ("L7","未实施盲法","实施盲法",False),
 ("L7","未实施盲法","未实施盲法",True),
 ("L7","no adverse events","adverse events",False),
 ("L7","no adverse events","no adverse events",True),
 ("L7-L8","central\ncomputer","central computer",True),
 ("lines:7–8","central\ncomputer","central computer",True),
 ("第7至8行","central\ncomputer","central computer",True),
 ("L8-L7","central\ncomputer","central computer",False),
 ("L7-L80","central\ncomputer","central computer",False),
 ("L7","central\ncomputer","central computer",False),
 ("L7","unblinded","blinded",False),("L7","unmasked","masked",False),
 ("L7","blindedness","blinded",False),("L7","blinded.","blinded",True),
 ("L7","n=30%","30",False),("L7","n=30%","30%",True),
 ("L7","T130","130",False),("L7","30e-5","30",False),
 ("L7","30.5","30",False),("L7","30.","30",True)]
for case,(loc,body,probe,ok) in enumerate(cases):
 with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp); inp=d/'in';out=d/'out'
    shutil.copytree(root/'examples/fixture',inp)
    path=inp/'appraisals.csv'
    with path.open() as f: rows=list(csv.DictReader(f))
    a=rows[0]; paper=inp/'paper.md'
    a["evidence_locator"]=loc;a["quote"]=probe
    paper.write_text(paper.read_text().replace("central computer",body))
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=a.keys());w.writeheader();w.writerows(rows)
    p=subprocess.run([sys.executable,root/'scripts/quality_appraise.py','--input',inp,'--case',inp/'case.json','--out',out],capture_output=True)
    with (out/'appraisal.csv').open() as f: result=list(csv.DictReader(f))

    if len(result)!=11 or any(result[0][k]!=str(ok) for k in ('evidence_ok','included_in_summary')) or result[2]['included_in_summary']!='True':bad.append(case)
print(len(cases)-len(bad),len(cases),bad)
sys.exit(int(bool(bad)))
