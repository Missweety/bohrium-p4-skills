from pathlib import Path
import sys,os
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
ok=[]
import quantity as q
for a,b,e in [('不小于 5','<5',False),('不高于5','<=5',True),('at least 5','5',False),('more than 5','>5',True),('< 5','5',False),('≥5','>= 5',True),('≤5','<5',False),('约5','5',False),('5','5',True),('小于 5','<5',True),('5','>5',False),('至少 5','≤5',False),('≈ 5','约为 5',True),('不超过5','5',False)]:
 r=q.verify_numbers(b+' mg','===== FILE: source.csv =====\nitem,mass (mg)\nA,'+a+'\n')
 ok.append(len(r[2])==1 and bool(r[2][0]['match'])==e)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
