from pathlib import Path
import os,sys,json,tempfile,subprocess,xml.etree.ElementTree as ET
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
checks=[]

import make_figure as m, io,csv
plan=dict(selected=dict(x="x",y="y",group="g"),recommendation=dict(chart="line"),axis=dict(x=dict(label="time"),y=dict(label="signal")),palette=dict(categorical=[["a","#123456"]]*5))
data=m.aggregate(plan,['x','y','g'],[['1','-2','A'],['2','','A'],['10','3','A'],['','1','A']])
checks.extend([data['x_labels']==['1','2','10'],data['series'][0][1]==[-2,None,3]])
with tempfile.TemporaryDirectory() as t:
    def render(d):
        m.svg_render(plan,d,t,'chart.svg')
        return ET.parse(Path(t)/'chart.svg')
    tree=render(data)
    checks.append(not tree.findall('.//{*}polyline'))
    checks.append(all(20<=float(c.get('cy'))<=340 for c in tree.findall('.//{*}circle')))
    dense=m.aggregate(plan,['x','y','g'],[['10','1','A'],['2','2','A'],['1','3','A']])
    xx=[float(c.get('cx')) for c in render(dense).findall('.//{*}circle')]
    checks.append(len(xx)==3 and abs((xx[2]-xx[1])/(xx[1]-xx[0])-8)<0.02)
    plan['recommendation']['chart']='bar'
    bars=m.aggregate(plan,['x','y','g'],[['1','-3','A'],['2','2','B']])
    rects=render(bars).findall('.//{*}rect')[1:]
    checks.append(len(rects)==2 and all(float(r.get('height'))>0 for r in rects))
    checks.append(abs(float(rects[0].get('y'))-float(rects[1].get('y'))-float(rects[1].get('height')))<0.2)
    plan['axis']['y']['label']='A < B & C'
    try:render(bars);checks.append(True)
    except ET.ParseError:checks.append(False)
row=dict(element='a,b',filter='x="a,b"',n=1,unit='a,b')
checks.append(hasattr(m,'element_csv') and next(csv.DictReader(io.StringIO(m.element_csv([row]))))['filter']==row['filter'])
print(sum(checks),'/',len(checks),'failed',[n for n,x in enumerate(checks) if not x])
assert all(checks)
