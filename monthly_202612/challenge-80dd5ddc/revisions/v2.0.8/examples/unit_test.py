"""Invoke real index and verify subcommands on isolated synthetic inputs."""
from pathlib import Path
import json, subprocess, tempfile, sys
script=Path(__file__).resolve().parents[1]/'scripts/kernel.py'
cases=[('area', '10 cm²', '10 cm', False), ('vol', '10 cm³', '10 cm²', False), ('area_ascii', '10 cm^2', '10 cm²', True), ('weight', '2 mg/kg/day', '2 mg/kg', False), ('time', '2 mg/kg/day', '2 mg/kg/h', False), ('density', '3 g/cm³', '3 g/cm²', False), ('rate', '25 mL/min', '25 mL/h', False), ('csv_ratio', 'group,dose (mg/L)\nA,15', '15 mg/L', True), ('csv_area', 'group,area [cm²]\nA,12', '12 cm^2', True), ('csv_bare', 'group,dose (mg/L)\nA,15', '15', False), ('mass', '3 ng/mL', '3 ng/mL', True), ('negative', '−5 mm³', '5 mm³', False)]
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
