"""Synthetic cell conversion tests against the public command."""
from pathlib import Path
import json,sys,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
cases=[('3 ± 1','value_pm',3,1),('3 ± 0','value_pm',3,0),('3 +/- 1','value_pm',3,1),('3 + / - 1','value_pm',3,1),('3 ± -1','negative_uncertainty',0,0),('3 +/- -1','negative_uncertainty',0,0),('9 to 4','reversed_interval',0,0),('8-2','reversed_interval',0,0),('2 -5','range',2,5),('-5 to -2','range',-5,-2),('0-1','range',0,1),('1e-3 ± 2e-4','value_pm',0.001,0.0002)]
bad=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);out=d/'out'
 data={'case_id':'synthetic','fields':[dict(name='v',value_from='x',unit='mg',precision=6)],'rows':[dict(row_id=str(i),source_id='p'+str(i),x=x+' mg') for i,(x,*_) in enumerate(cases)]}
 (d/'case.json').write_text(json.dumps(data))
 p=subprocess.run([sys.executable,root/'scripts/main.py',d,out],capture_output=True)
 rows={r['row_id']:r['v'] for r in json.loads((out/'clean_table.json').read_text())['rows']}
 pending={(v['row_id'],v['code']) for v in json.loads((out/'pending.json').read_text())['items']}
 for i,(x,k,a,b) in enumerate(cases):
    r=rows[str(i)]
    if k in ('range','value_pm'):
        keys=('low','high') if k=='range' else ('value','uncertainty')
        ok=r['kind']==k and [float(r[key]) for key in keys]==[a,b]
    else:ok=(str(i),k) in pending and not any(y in r for y in ('value','low','high','uncertainty'))
    if not ok or r['raw']!=x+' mg':bad.append(x)
print(len(cases)-len(bad),'/ 12',bad)
sys.exit(int(bool(bad)))
