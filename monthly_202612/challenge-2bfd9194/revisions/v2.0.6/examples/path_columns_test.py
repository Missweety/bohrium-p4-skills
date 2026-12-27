import sys,os,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"))
import extract_metadata as m
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);e=dict(path=str(p/"a/paper.md"),rel="a/paper.md")
 for row,expect in [
 ({"path":"b/paper.md"},False),({"file":"paper.md"},True),
 ({"path":"a/paper.md","file":"other.md"},False),
 ({"filename":"paper.md","path":"b/paper.md"},False),
 ({"filename":"paper.md","path":"../paper.md"},False),
 ({"文件路径":"a/paper.md"},True),({"文件名":"paper.md"},True),
 ({"name":"Title","relative_path":"a/paper.md"},True),
 ({"path":"a/paper.md","relpath":"b/paper.md"},False),
 ({"file":"paper.md","path":"a/paper.md"},True),
 ({"file":"paper.md","path":"/other/paper.md"},False),
 ({"path":"./a/paper.md"},True)]:
  for wrap in ("items","records"):
   (p/"metadata.json").write_text(json.dumps({wrap:[dict(row,doi="10.1234/example")]}))
   checks.append(bool(m.lookup_sidecar(m.parse_sidecars([p],[e]),e)[1])==expect)
 (p/"metadata.json").write_text(json.dumps({"items":[None,{"path":"../escape.md"},{"path":"a/paper.md","file":"bad.md"},{"path":"a/paper.md"},{"path":"a/paper.md"}]}))
 review=m.parse_sidecars([p],[e])[0].get("review_rows",[])
 checks.append([r["record"] for r in review]==[1,2,3,5])
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
