import os,json,tempfile,subprocess,sys
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
checks=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);inputs=[]
 for i in (1,2):
  r=d/str(i)/"materials";r.mkdir(parents=True)
  (r/"paper.md").write_text(f"Observation from {i}\n")
  (r/"metadata.csv").write_text(f"path,title,year,doi,project\npaper.md,Record {i},{2020+i},10.1234/ref{i},P{i}\n")
  inputs.append(str(r))
 for order in (inputs,inputs[::-1]):
  w=d/("work"+order[0][-11]);o=d/("out"+order[0][-11])
  case=dict(case_id="multiroot",task="archive",materials=order,directory_template="{project}/{year}/{doc_type}/{filename}",output_contract={"library":"list","metadata":"list","version_relations":"object","operation_evidence":"object","failures":"list","status":"string"})
  (d/"case.json").write_text(json.dumps(case))
  a=subprocess.run([sys.executable,"-B",root/"scripts/run_case.py","--case",d/"case.json","--work",w,"--out",o],capture_output=True)
  checks.append(a.returncode==0)
  docs=[v for v in json.loads((w/"plan.json").read_text())["items"] if v["source_path"].endswith("paper.md")]
  checks.extend([len(docs)==2,len({v["source"] for v in docs})==2,len({v["rel"] for v in docs})==2])
  for v in docs:
   i=int(Path(v["source_path"]).parents[1].name)
   checks.extend([v["dest"].startswith(f"P{i}/{2020+i}/"),(o/"library"/v["dest"]).read_bytes()==Path(v["source_path"]).read_bytes()])
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
