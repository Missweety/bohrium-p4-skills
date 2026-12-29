from pathlib import Path
import tempfile,sys,os,subprocess,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
checks=[]

import meta_schema as m
with tempfile.TemporaryDirectory() as td:
    f=Path(td)/'meta.json'
    for key,value,want in [('max','1e400',False),('max',float('nan'),False),('scale','sqrt',False),('scale','linear',True),('color',[-1,23,3],False),('color','rgb(120%,0,0)',False),('color','rgb(100%,0%,0%)',True),('plot_area',[1,1,0,3],False),('plot_area',[2,3,10,30],True),('plot_area',[0,0,10,float('inf')],False)]:
        raw=json.loads((root/'examples/positive/meta.json').read_text())
        if key=='color':raw['series'][0][key]=value
        elif key=='plot_area':raw[key]=value
        else:raw['x'][key]=value
        f.write_text(json.dumps(raw))
        try:m.load_meta(f);ok=True
        except m.MetaError:ok=False
        checks.append(ok==want)
import extract
cols={j:[5] for j in range(2000)}
cols[501]=[50]
cols[709]=[0]
points=extract._extract_line(cols,800)
checks.extend([points[0]==(0,5),points[-1]==(1999,5),(501,50) in points,(709,0) in points,points==sorted(set(points)),len(extract._extract_line({j:[2] for j in range(1200)},800))<=800])
series=[dict(name='a',color=(90,0,0)),dict(name='b',color=(150,0,0))]
checks.append(not any(extract._collect({(0,0):(120,0,0)},0,1,0,1,series,64).values()))
print(sum(checks),'/',len(checks),'failed',[n for n,x in enumerate(checks) if not x])
assert all(checks)
