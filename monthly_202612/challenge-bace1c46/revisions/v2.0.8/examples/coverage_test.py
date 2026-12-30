from pathlib import Path
import sys,os,tempfile,json
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import source_index as m,types
with tempfile.TemporaryDirectory() as t:
 d=Path(t)
 a=types.SimpleNamespace(index=d/'idx',claims=d/'claims',out=d/'report')
 cases=[('were not blinded','blinded',False),('were not blinded','not blinded',True),('未实施盲法','实施盲法',False),('未实施盲法','未实施盲法',True),('30%','30',False),('30%','30%',True),('130.5','30',False),('unmasked','masked',False),('normalized','normalized',True),('text','',False)]
 for body,q,want in cases:
  f=d/'paper.txt';f.write_text(body)
  a.index.write_text(json.dumps(dict(root=t,files=[dict(path=f.name,sha256=m.sha256(str(f)),kind='text',content=[dict(locator='L1',text=body)])])))
  a.claims.write_text(json.dumps([dict(file=f.name,locator='L1',quote=q)] if q else []))
  ok.append((m.cmd_verify(a)==0)==want)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
