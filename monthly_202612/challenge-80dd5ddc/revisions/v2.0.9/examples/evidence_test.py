"""Invoke real index and verify subcommands on isolated synthetic inputs."""
from pathlib import Path
import json, subprocess, tempfile, sys
script=Path(__file__).resolve().parents[1]/'scripts/kernel.py'
cases=[
 ('exact','30 mg','30 mg',True),('scale','30 mg','30 g',False),
 ('signed','− 30 mg','30 mg',False),('micro','10 µg','10 μg',True),
 ('pct','12.4 %','12.4‰',False),('bare','12.4','12.4%',False),
 ('tiny','1e-13 mg','2e-13 mg',False),('sci','0.002 mg','2e-3 mg',True),
 ('concentration','3 mg/L','3 mg/mL',False),('temperature','37 ℃','37 °C',True),
 ('csv_pct','group,loss_pct,n\nA,12.4,6','12.4 %',True),
 ('csv_neighbor','group,loss_pct,n\nA,12.4,6','6 %',False),
 ('csv_scale','group,dose_mg\nA,15','15 g',False),
 ('csv_ok','group,dose_mg\nA,15','15 mg',True),
 ('csv_merge','count,size\n2,300','2300',False),
 ('filename','No measurement.','931 mg',False)]
bad=[]
for name,source,claim,expected in cases:
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp); mat=d/'materials';mat.mkdir()
        path=mat/('trial_931.csv' if name.startswith('csv') else 'trial_931.md')
        path.write_text(source+'\n')
        draft=d/'draft.md'
        draft.write_text('Measured value was '+claim+'.')
        for argv in [['index','--materials',mat],['verify','--evidence-dir',d,'--text',draft]]:
            subprocess.run([sys.executable,'-B',script,*argv,'--out',d],cwd=d,capture_output=True,timeout=20,check=True)
        report=json.loads((d/'claims.json').read_text())
        ok=(report['verdict']==('pass' if expected else 'review') and bool(report['unsupported_numbers'])!=expected and report['numbers_total']>0)
        if (script.parent/'quantity.py').exists():
            checks=report['quantity_checks']
            ok=ok and len(checks)==1 and bool(checks[0]['match'])==expected
            if expected:
                hit=checks[0]['match']
                ok=ok and Path(hit['source']).name==path.name and hit['line']==(2 if name.startswith('csv') else 1)
        if not ok:bad.append(name)
print(len(cases)-len(bad),'/',len(cases),'failed:',bad)
sys.exit(int(bool(bad)))
