from pathlib import Path
import sys,os,tempfile,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import spec
rect=[1,2,3,4]
for val,count in [(rect,1),([rect],1),({'region':rect},1),({'x':1,'y':2,'w':3,'h':4},1),({'legend':rect},1),([[1,2],[4,6]],1),([rect,rect],2),('legend',-1),([rect,None],-1),([True,2,3,4],-1),([1,'oops',3,4],-1),([0,float('nan'),3,4],-1),([{'region':None}],-1)]:
 raw=json.loads((root/'examples/positive/case.json').read_text())
 raw['rounds'][0]['protect']=val
 try:
  p=spec.normalize(raw,'.')['rounds'][0]['protect']
  ok.append(len(p)==count and all(list(x['region'])==rect for x in p))
 except spec.LocalEditError:ok.append(count==-1)
 except Exception:ok.append(False)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
