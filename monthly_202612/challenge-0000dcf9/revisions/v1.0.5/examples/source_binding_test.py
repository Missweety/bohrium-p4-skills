from pathlib import Path
import os,sys,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
checks=[]

import spec
def accepted(change):
    raw=json.loads((root/'examples/positive/case.json').read_text())
    change(raw)
    try:spec.normalize(raw,'.')
    except spec.LocalEditError:return False
    return True
checks.append(accepted(lambda r:None))
for name in ('v1','r1','R1','folder/item','  '):
    checks.append(not accepted(lambda r:r['rounds'][1].update(output_id=name)))
checks.append(not accepted(lambda r:r['versions'].append(dict(r['versions'][0]))))
checks.append(not accepted(lambda r:r['rounds'][1].update(round=1,output_id='other')))
for rect in [(1,1,0.1,1),(0.6,0,9.6,1),(float('nan'),0,2,2)]:
    try:spec.validate_region(rect,(10,10),'test')
    except spec.LocalEditError:checks.append(True)
    except Exception:checks.append(False)
    else:checks.append(False)
checks.append(spec.validate_region((0,0,10,10),(10,10),'test')==(0,0,10,10))
import subprocess,tempfile,shutil
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    src=tmp/'src'
    shutil.copytree(root/'examples/positive',src)
    case=json.loads((src/'case.json').read_text())
    case['versions'].append(dict(id='other',file='base_v1.svg',confirmed=True))
    case['rounds'][0]['base']='other'
    for name in ['stale','branch']:
        if name=='branch':
            case['rounds'][0]['mode']='independent'
            case['rounds'][1].update(base='v1',mode='independent')
        (src/'case.json').write_text(json.dumps(case))
        out=tmp/name
        subprocess.run([sys.executable,root/'scripts/main.py','--case',src,'--out',out],capture_output=True)
        result=json.loads((out/'result.json').read_text())
        if name=='stale':
            checks.append(result['status']=='blocked' and not list((out/'versions').glob('*.png')))
        else:
            nodes=json.loads((out/'version_chain.json').read_text())['nodes']
            checks.append({n['version']:n['parent'] for n in nodes}=={'v1':None,'other':None,'r1':'other','r2':'v1'})
            checks.append(all(c.get('pass') for c in result['checks'] if c.get('id')=='version_inheritance') and any(c.get('id')=='version_inheritance' for c in result['checks']))
print(sum(checks),'/',len(checks),'failed',[i for i,v in enumerate(checks) if not v])
assert all(checks)
