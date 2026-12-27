import sys,json,os,tempfile,subprocess
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);quote="The observed response was stable."
 (d/"corpus").write_text("===== FILE: docs/a.md =====\n"+quote+"\n===== FILE: docs/b.md =====\n"+quote+"\n")
 for name,n,doi in [("a.md",1,False),("docs/a.md",1,False),("b.md",2,False),("b.md",1,True)]:
  rows=[dict(id=f"E0{i}",subq="Q1",source_path=src,quote=quote,locator="L1",year=2025,source_type="peer_reviewed",directness="direct",design="cohort",stance="support",doi="10.1234/test" if doi else "") for i,src in enumerate(["docs/a.md",name],1)]
  (d/"ev").write_text(json.dumps(dict(evidence=rows,subquestions=[dict(id="Q1")])))
  subprocess.run([sys.executable,"-B",root/"scripts/evidence_rank.py","--table",d/"ev","--corpus",d/"corpus","--out",d/"rank"],capture_output=True,check=True)
  r=json.loads((d/"rank").read_text());c=r["coverage"][0]
  checks.extend([c["distinct_sources"]==n,c["single_source"]==(n==1),c["evidence_count"]==2,r["ranked"][1]["source_path"].startswith("docs/")])
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
