from pathlib import Path
import os,sys,itertools
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from rank import dedupe,records_io
a={'doi':'10.1234/a'};b={'doi':'10.1234/b'}
cases=[(list(p),3) for p in itertools.permutations([a,b,{}])]
cases.extend([([a,a],1),([a,{}],1),([{'year':2021},{'year':2024}],2),([{'authors':'Chen'},{'authors':'Kim'}],2),([dict(a,arxiv='X'),dict(b,arxiv='X')],2),([dict(a,arxiv='X'),dict(a,arxiv='Y')],2)])
bad=[]
for i,(rows,n) in enumerate(cases):
 records=[records_io.map_rec(dict(r,title='The same title'),str(j)) for j,r in enumerate(rows)]
 merged,_=dedupe(records)
 if len(merged)!=n or (i<6 and sum(x.get('identity_review')=='ambiguous_title' for x in merged)!=1):bad.append(i)
print(len(cases)-len(bad),len(cases),bad)
sys.exit(bool(bad))
