from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from patent_normalize import analyse
ok=[]
def families(fam='',p='',p2=None):
 items=[dict(raw=dict(number='US1012345%dB2'%i,priority=x,family_id=fam),container_file='data',container_locator=str(i),seq=i) for i,x in enumerate((p,p if p2 is None else p2))]
 return len(analyse(items,None,180)[1])
for label in ['待核实','未披露','not reported','N/A','NULL','未知','—','-','0','NA','Not available','未提供']:
 ok.append(families(label)==2)
for p in ['N/A','none','0000','EP0000000','US1','20201234','missing']:
 ok.append(families('',p)==2)
for fam,p,q in [('','EP20190007 US20215555','US20215555'),('','EP20190007, N/A','EP20190007'),('FAM-11','',''),('','EP20190007','EP 2019-0007'),('','US20221234, EP20190007','EP20190007'),('','US20221234；EP20190007','US20221234'),('','US 12,345,678','US12345678'),('', ['US20221234','EP20190007'],'EP20190007')]:
 ok.append(families(fam,p,q)==1)
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
