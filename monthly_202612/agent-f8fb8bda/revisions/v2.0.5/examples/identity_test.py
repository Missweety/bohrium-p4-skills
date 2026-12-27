import sys,os,json,tempfile,subprocess
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/"scripts"
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)
 for attrs,want in [
  ([{},{}],2),([{"doi":"10.1234/A"},{"DOI":"https://doi.org/10.1234/a?ref=index"}],1),
  ([{"doi":"10.1234/a"},{"doi":"doi:10.1234/A"}],1),
  ([{"study_id":"S1"},{"study_id":"S1"}],1),
  ([{"source_id":"A"},{"source_id":"A"}],1),
  ([{"study_id":"NA"},{"study_id":"NA"}],2),
  ([{"sha256":"a"*64},{"sha256":"A"*64}],1),
  ([{"sha256":"unknown"},{"sha256":"unknown"}],2),
  ([{"study_id":"S1"},{"study_id":"S1","doi":"10.1234/B"},{"doi":"10.1234/b"}],1),
  ([{"doi":"10.1234/A"},{"doi":"10.1234/B"}],2)]:
  rows=[dict(id="E0"+str(i+1),subq="Q1",source_path=str(i)+".md",quote="The observation was reported.",locator="L1",year=2026,**a) for i,a in enumerate(attrs)]
  (p/"input").write_text(json.dumps(dict(subquestions=[dict(id="Q1")],evidence=rows)))
  subprocess.run([sys.executable,root/"evidence_rank.py","--table",p/"input","--out",p/"rank"],capture_output=True,check=True)
  rank=json.loads((p/"rank").read_text())
  checks.append(rank["coverage"][0]["distinct_sources"]==want)
print(sum(checks),len(checks));assert all(checks)
