import sys,os,itertools
from pathlib import Path
sys.path.insert(0,str(Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import merge_records as m
ok=[]
for shared in ['doi','pmid']:
 data=[('10.1234/x','111'),('10.1234/x','222'),('10.1234/x','')] if shared=='doi' else [('10.1234/x','111'),('10.1234/y','111'),('','111')]
 for order in itertools.permutations(range(3)):
  for fuzzy in [True,False]:
   c=m.Collector()
   rows=[m.normalize_record(dict(title='A study with the same title',year='2024',doi=data[i][0],pmid=data[i][1],source_db='s',_file='r',_locator=str(i)),str(j),c,{}) for j,i in enumerate(order)]
   uf,_,_,near=m.cluster_records(rows,.9,1,fuzzy,c)
   ok.append(len({uf.find(i) for i in range(3)})==3 and any(n.get('group_type')=='ambiguous_identifier' for n in near))
 for order in [(0,1,1),(1,0,0),(0,2)]:
  c=m.Collector()
  rows=[m.normalize_record(dict(title='Title',year='2024',doi=data[i][0],pmid=data[i][1],source_db='s',_file='r',_locator=str(i)),str(j),c,{}) for j,i in enumerate(order)]
  uf,_,_,_=m.cluster_records(rows,.9,1,False,c)
  ok.append(uf.find(1)==uf.find(len(order)-1) and (uf.find(0)==uf.find(1))==(len(order)==2))
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
