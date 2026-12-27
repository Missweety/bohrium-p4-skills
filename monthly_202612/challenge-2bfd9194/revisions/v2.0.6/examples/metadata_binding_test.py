import os,sys,tempfile,json,subprocess
from pathlib import Path
r=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(r/'scripts'))
import extract_metadata as m
tests=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);a=d/'a';b=d/'b';a.mkdir();b.mkdir()
 for root in [a,b]:
  (root/'metadata.csv').write_text('file,doi\npaper.md,10.1234/'+root.name+'\n')
 f=b/'paper.md';f.write_text('Original manuscript\n10.1234/c')
 e=dict(path=str(f),rel='paper.md',sha256='demo',readable=True,text_readable=True,ext='.md')
 tables=m.parse_sidecars([a,b],[e])
 tests.append(m.lookup_sidecar(tables,e)[1]['doi']=='10.1234/b')
 tests.append(m.lookup_sidecar(tables[:1],e)[1] is None)
 inv=d/'inv';out=d/'result'
 inv.write_text(json.dumps(dict(roots=[str(b)],entries=[e])))
 subprocess.run([sys.executable,'-B',m.__file__,'--inventory',inv,'--out',out],capture_output=True,check=True)
 tests.append(any(x['field']=='doi' for x in json.loads(out.read_text())['conflicts']))
 for key,want in [('paper.md',True),('./paper.md',True),('../paper.md',False),('/paper.md',False),('paper.md,10.1234/y\npaper.md',False)]:
  (b/'metadata.csv').write_text('file,doi\n'+key+',10.1234/z\n')
  tests.append(bool(m.lookup_sidecar(m.parse_sidecars([b],[e]),e)[1])==want)
 (b/'metadata.csv').write_text('file,doi\nother/paper.md,10.1234/z\n')
 tests.append(m.lookup_sidecar(m.parse_sidecars([b],[e,dict(e,path=str(b/'more/paper.md'))]),e)[1] is None)
 (b/'metadata.csv').write_text('file,doi\npaper.md,10.1234/z\n')
 (b/'index.csv').write_text('file,doi\npaper.md,10.1234/q\n')
 tests.append(m.lookup_sidecar(m.parse_sidecars([b],[e]),e)[1] is None)
print(sum(tests),len(tests),tests);sys.exit(not all(tests))
