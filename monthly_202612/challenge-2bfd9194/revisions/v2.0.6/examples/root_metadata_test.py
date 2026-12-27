import os,sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import extract_metadata as m
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 roots=[Path(tmp)/x for x in ("data","data-old")]
 entries=[]
 for i,r in enumerate(roots):
  (r/"files").mkdir(parents=True)
  f=r/"files/paper.md";f.write_text("sample")
  entries.append(dict(path=str(f),rel="files/paper.md"))
  (r/"metadata.json").write_text(json.dumps([{"file":"paper.md","DOI":"10.1234/"+str(i),"issued":{"date-parts":[[2021+i]]},"title":["Report "+str(i)],"author":[{"given":"A","family":"Lee"},{"name":"Team"}],"container-title":["Journal"]}]))
 tables=m.parse_sidecars(roots,entries)
 for i,e in enumerate(entries):
  path,row=m.lookup_sidecar(tables,e)
  item=m.from_sidecar(row or {})
  checks.extend([item.get("doi")=="10.1234/"+str(i),item.get("title")=="Report "+str(i),item.get("authors")=="A Lee; Team",item.get("year")==str(2021+i),item.get("journal")=="Journal",m.lookup_sidecar([tables[1-i]],e)[1] is None])
 entries.append(dict(path=str(roots[0]/"more/paper.md"),rel="more/paper.md"))
 tables=m.parse_sidecars(roots,entries)
 checks.extend([m.lookup_sidecar(tables,entries[0])[1] is None,m.lookup_sidecar(tables,entries[1])[1] is not None])
print(sum(checks),len(checks));assert all(checks)
