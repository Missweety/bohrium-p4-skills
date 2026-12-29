from pathlib import Path
import os,sys,json,tempfile,subprocess,xml.etree.ElementTree as ET
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
checks=[]

import style,audit,copy
def signature(s):
    return style.geometry_signature(ET.ElementTree(ET.fromstring(s)))
src='<svg viewBox="0 0 40 40"><g transform="translate(0 0)"><ellipse cx="3" cy="3" rx="2" ry="3"/><text x="4">A</text></g></svg>'
for old,new in [('0 0 40 40','0 0 60 60'),('translate(0 0)','translate(4 5)'),('rx="2"','rx="1"'),('x="4"','x="8"')]:
    checks.append(signature(src)!=signature(src.replace(old,new)))
checks.append(signature(src)==signature(src.replace('<ellipse','<ellipse fill="blue"')))
labels='<svg><text x="5">0</text><text x="9">10</text></svg>'
checks.append(signature(labels)!=signature('<svg><text x="5">10</text><text x="9">0</text></svg>'))
with tempfile.TemporaryDirectory() as t:
    pos=root/'examples/positive'
    out=Path(t)/'out'
    subprocess.run([sys.executable,root/'scripts/main.py','--case',pos,'--out',out],check=True,capture_output=True)
    f=out/'result.json'
    original=json.loads(f.read_text())
    checks.append(audit.audit(str(pos),str(out))['ok'])
    for change in [lambda d:d['outputs'].append(d['outputs'][0]),lambda d:d['outputs'][0].pop('sha256'),lambda d:d.update(outputs=[None]),lambda d:d.update(checks=[],checks_summary=dict(total=0,passed=0,failed=[]))]:
        data=copy.deepcopy(original)
        change(data)
        f.write_text(json.dumps(data))
        checks.append(not audit.audit(str(pos),str(out))['ok'])
print(sum(checks),'/',len(checks),'failed',[n for n,x in enumerate(checks) if not x])
assert all(checks)
